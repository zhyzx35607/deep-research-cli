"""Build a location-aware index of cited sources in a Markdown report."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..brief_export.core import _anchor
from ..citation_check.core import _report_references_and_uses, _Source, _valid_url
from ..citation_export.core import _first_text, _source_id
from ..report_export.core import _source_records


@dataclass(frozen=True)
class CitationOccurrence:
    chapter: str
    line: int
    column: int
    context: str


@dataclass(frozen=True)
class CitationEntry:
    number: str
    title: str
    url: str
    occurrences: tuple[CitationOccurrence, ...] = field(default_factory=tuple)


def build_citation_index(
    markdown: str, project: dict[str, Any] | None = None
) -> tuple[CitationEntry, ...]:
    """Collect cited numbers in first-use order and retain each source location."""
    references, uses = _report_references_and_uses(markdown)

    source_by_number: dict[str, _Source] = {}
    numbered_sources: dict[str, list[_Source]] = {}
    source_by_anchor: dict[str, _Source] = {}
    number_by_anchor: dict[str, str] = {}
    used_anchors: set[str] = set()
    if project is not None:
        for index, source in enumerate(_source_records(project), 1):
            anchor = _anchor(_source_id(source, index), index, used_anchors).removeprefix("source-")
            info = _Source(
                "",
                _first_text(source, "title", "name"),
                _first_text(source, "url", "link", "source_url"),
                anchor,
            )
            source_by_anchor[anchor] = info
            explicit_number = next(
                (
                    source[key]
                    for key in ("citation_number", "report_number", "source_number")
                    if isinstance(source.get(key), (str, int))
                    and not isinstance(source.get(key), bool)
                    and str(source[key]).strip()
                ),
                None,
            )
            if explicit_number is not None:
                number = str(explicit_number).strip()
                numbered_sources.setdefault(number, []).append(info)

    source_by_number = {
        number: matches[0]
        for number, matches in numbered_sources.items()
        if len(matches) == 1
    }

    report_by_number: dict[str, _Source] = {}
    for reference in references:
        if not reference.key.isdigit():
            continue
        entry = report_by_number.setdefault(reference.key, _Source(reference.key, "", ""))
        entry.title = entry.title or reference.title
        if not entry.url and _valid_url(reference.url):
            entry.url = reference.url
        if reference.anchor:
            entry.anchor = reference.anchor.casefold()
            number_by_anchor[entry.anchor] = reference.key

    for use in uses:
        if use.key.isdigit() and use.anchor:
            number_by_anchor[use.anchor] = use.key

    grouped: dict[str, list[CitationOccurrence]] = {}
    linked_anchors: dict[str, str] = {}
    linked_urls: dict[str, str] = {}
    for use in uses:
        number = use.key if use.key.isdigit() else number_by_anchor.get(use.anchor, "")
        if not number.isdigit():
            continue
        if use.anchor:
            linked_anchors.setdefault(number, use.anchor)
        if _valid_url(use.url):
            linked_urls.setdefault(number, use.url)
        grouped.setdefault(number, []).append(
            CitationOccurrence(use.chapter, use.line, use.column, use.context)
        )

    entries = []
    for number, occurrences in grouped.items():
        reference = report_by_number.get(number, _Source(number, "", ""))
        anchor = linked_anchors.get(number, reference.anchor)
        source = source_by_anchor.get(anchor) if anchor else source_by_number.get(number)
        title = reference.title or (source.title if source else "")
        url = reference.url or linked_urls.get(number, "") or (source.url if source else "")
        entries.append(CitationEntry(number, title, url, tuple(occurrences)))

    return tuple(entries)
