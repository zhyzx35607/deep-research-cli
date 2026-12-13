"""Build a location-aware index of cited sources in a Markdown report."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from ..brief_export.core import _anchor_slug
from ..citation_check.core import _report_references_and_uses, _Source, _valid_url
from ..citation_export.core import _first_text
from ..report_export.core import _source_records


@dataclass(frozen=True)
class CitationOccurrence:
    chapter: str
    line: int
    column: int
    context: str
    number: str


@dataclass(frozen=True)
class CitationEntry:
    number: str
    title: str
    url: str
    occurrences: tuple[CitationOccurrence, ...]


def _project_sources(project: dict[str, Any]) -> list[_Source]:
    return [
        _Source(
            _first_text(record, "citation_number", "report_number", "source_number"),
            _first_text(record, "title", "name"),
            _first_text(record, "url", "link", "source_url"),
            _anchor_slug(_first_text(record, "id", "source_id")),
        )
        for record in _source_records(project)
    ]


def _unique(matches: list[_Source]) -> _Source | None:
    """Keep the most complete compatible record, never blend conflicting sources."""
    urls = {item.url for item in matches if _valid_url(item.url)}
    anchors = {item.anchor.casefold() for item in matches if item.anchor}
    titles = {item.title for item in matches if item.title}
    if len(urls) > 1 or len(anchors) > 1 or len(titles) > 1:
        return None
    return max(matches, key=lambda item: (bool(item.url), bool(item.title), bool(item.anchor)))


def _index(sources: list[_Source]) -> dict[str, _Source | None]:
    matches: dict[str, list[_Source]] = defaultdict(list)
    for source in sources:
        if source.key.isdigit():
            matches[source.key].append(source)
        if source.anchor:
            matches["#" + source.anchor.casefold()].append(source)
        if _valid_url(source.url):
            matches[source.url].append(source)
    return {key: _unique(items) for key, items in matches.items()}


def _target(source: _Source) -> str:
    if source.anchor:
        return "#" + source.anchor.casefold()
    return source.url if _valid_url(source.url) else source.key


def _resolve(source: _Source, lookup: dict[str, _Source | None]) -> _Source:
    match = lookup.get(_target(source))
    if not match or (source.title and match.title and source.title != match.title):
        return source
    if source.url and match.url and source.url != match.url:
        return source
    return _Source(
        source.key, source.title or match.title, source.url or match.url, source.anchor or match.anchor
    )


def build_citation_index(
    markdown: str, project: dict[str, Any] | None = None
) -> tuple[CitationEntry, ...]:
    """Resolve explicit links first, then group in first-use order without renumbering."""
    references, uses = _report_references_and_uses(markdown)
    saved = _index(_project_sources(project)) if project is not None else {}
    references = [_resolve(reference, saved) for reference in references]
    lookup = saved | _index(references)

    linked = {
        use: _resolve(_Source(use.key, "", use.url, use.anchor), lookup)
        for use in uses
        if use.key.isdigit() and (use.anchor or _valid_url(use.url))
    }
    numbers = saved | _index([*references, *linked.values()])
    grouped: dict[str, list[CitationOccurrence]] = defaultdict(list)
    sources: dict[str, _Source] = {}
    for use in uses:
        if not use.key.isdigit():
            continue
        source = linked.get(use) or numbers.get(use.key) or _Source(use.key, "", "")
        identity = source.url if _valid_url(source.url) else _target(source)
        grouped[identity].append(
            CitationOccurrence(use.chapter, use.line, use.column, use.context, use.key)
        )
        if identity not in sources or not sources[identity].title:
            sources[identity] = source

    return tuple(
        CitationEntry(items[0].number, sources[key].title, sources[key].url, tuple(items))
        for key, items in grouped.items()
    )
