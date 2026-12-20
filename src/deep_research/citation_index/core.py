"""Build a location-aware index of cited sources in a Markdown report."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from ..brief_export.core import _anchor_slug
from ..citation_check.core import (
    _MARKDOWN_LINK,
    _report_references_and_uses,
    _valid_url,
)
from ..citation_export.core import _author_name, _authors, _first_text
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
    authors: tuple[str, ...] = ()
    year: str = ""


@dataclass(frozen=True)
class _SourceMetadata:
    authors: tuple[str, ...] = ()
    year: str = ""


@dataclass(frozen=True)
class _IndexedSource:
    key: str
    title: str
    url: str
    anchor: str = ""
    authors: tuple[str, ...] = ()
    year: str = ""


_REPORT_ANCHOR = re.compile(r'<a\s+[^>]*id=["\']source-([^"\']+)["\'][^>]*>', re.IGNORECASE)
_REPORT_REFERENCE = re.compile(r"^\[(\d+)\]\.\s+(.+)$")
_REPORT_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
_ISO_DATE_TIME = re.compile(
    r"^(\d{4}-\d{2}-\d{2})(?:[Tt ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[Zz]|[+-]\d{2}:\d{2})?)?$"
)


def _project_source(record: dict[str, Any]) -> _IndexedSource:
    metadata = _record_metadata(record)
    return _IndexedSource(
        _first_text(record, "citation_number", "report_number", "source_number"),
        _first_text(record, "title", "name"),
        _first_text(record, "url", "link", "source_url"),
        _anchor_slug(_first_text(record, "id", "source_id")),
        metadata.authors,
        metadata.year,
    )


def _project_sources(project: dict[str, Any]) -> list[_IndexedSource]:
    return [_project_source(record) for record in _source_records(project)]


def _record_metadata(record: dict[str, Any]) -> _SourceMetadata:
    author_values = []
    for field in ("authors", "author"):
        authors = tuple(
            name
            for name in (_author_name(author) for author in _authors(record.get(field)))
            if name
        )
        if authors and authors not in author_values:
            author_values.append(authors)
    authors = author_values[0] if len(author_values) == 1 else ()

    years = {
        year
        for field in (
            "year",
            "publication_year",
            "publication_date",
            "published_at",
            "published",
            "date",
            "source_date",
        )
        if (value := record.get(field)) is not None
        if (year := _year_from_value(value))
    }
    year = next(iter(years)) if len(years) == 1 else ""
    return _SourceMetadata(authors, year)


def _year_from_value(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int, date, datetime)):
        return ""
    text = value.isoformat() if isinstance(value, (date, datetime)) else str(value).strip()
    if year := _report_year(text):
        return year
    match = _ISO_DATE_TIME.fullmatch(text)
    if not match:
        return ""
    date_text = match.group(1)
    try:
        date.fromisoformat(date_text)
        if "T" in text.upper() or " " in text:
            datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        return ""
    return date_text[:4]


def _report_year(value: str) -> str:
    match = _REPORT_DATE.fullmatch(value)
    if not match:
        return ""
    year, month, day = match.groups()
    if month is None:
        return year
    try:
        if day is None:
            date(int(year), int(month), 1)
        else:
            date(int(year), int(month), int(day))
    except ValueError:
        return ""
    return year


def _report_metadata(text: str) -> dict[str, _SourceMetadata]:
    candidates: dict[str, list[_SourceMetadata]] = defaultdict(list)
    lines = text.splitlines()
    for index, line in enumerate(lines[:-1]):
        anchor = _REPORT_ANCHOR.search(line)
        if not anchor:
            continue
        reference = _REPORT_REFERENCE.fullmatch(lines[index + 1].strip())
        if not reference:
            continue
        body = reference.group(2)
        link = _MARKDOWN_LINK.match(body)
        if not link or not _valid_url(link.group(2) or link.group(3) or ""):
            continue
        suffix = body[link.end() :]
        if suffix and not suffix.startswith(". "):
            continue
        suffix = suffix[2:] if suffix else ""
        authors = suffix
        year = ""
        if suffix:
            last_separator = suffix.rfind(". ")
            date_text = suffix[last_separator + 2 :] if last_separator >= 0 else suffix
            parsed_year = _report_year(date_text)
            if parsed_year:
                year = parsed_year
                authors = suffix[:last_separator] if last_separator >= 0 else ""
        candidates[anchor.group(1).casefold()].append(
            _SourceMetadata((authors,) if authors else (), year)
        )

    result = {}
    for anchor, items in candidates.items():
        authors = {item.authors for item in items if item.authors}
        years = {item.year for item in items if item.year}
        result[anchor] = _SourceMetadata(
            next(iter(authors)) if len(authors) == 1 else (),
            next(iter(years)) if len(years) == 1 else "",
        )
    return result


def _report_sources(markdown: str) -> list[_IndexedSource]:
    references, _ = _report_references_and_uses(markdown)
    metadata = _report_metadata(markdown)
    return [
        _IndexedSource(
            reference.key,
            reference.title,
            reference.url,
            reference.anchor,
            metadata.get(reference.anchor.casefold(), _SourceMetadata()).authors,
            metadata.get(reference.anchor.casefold(), _SourceMetadata()).year,
        )
        for reference in references
    ]


def _unique(matches: list[_IndexedSource]) -> _IndexedSource | None:
    """Keep the most complete compatible record, never blend conflicting sources."""
    urls = {item.url for item in matches if _valid_url(item.url)}
    anchors = {item.anchor.casefold() for item in matches if item.anchor}
    titles = {item.title for item in matches if item.title}
    shared_url = len(urls) == 1 and all(_valid_url(item.url) for item in matches)
    if len(urls) > 1 or (len(anchors) > 1 and not shared_url) or len(titles) > 1:
        return None
    chosen = max(matches, key=lambda item: (bool(item.url), bool(item.title), bool(item.anchor)))
    author_values = {item.authors for item in matches if item.authors}
    year_values = {item.year for item in matches if item.year}
    return _IndexedSource(
        chosen.key,
        next(iter(titles)) if titles else "",
        next(iter(urls)) if urls else chosen.url,
        next((item.anchor for item in matches if item.anchor), ""),
        next(iter(author_values)) if len(author_values) == 1 else (),
        next(iter(year_values)) if len(year_values) == 1 else "",
    )


def _index(sources: list[_IndexedSource]) -> dict[str, _IndexedSource | None]:
    matches: dict[str, list[_IndexedSource]] = defaultdict(list)
    for source in sources:
        if source.key.isdigit():
            matches[source.key].append(source)
        if source.anchor:
            matches["#" + source.anchor.casefold()].append(source)
        if _valid_url(source.url):
            matches[source.url].append(source)
    result = {}
    for key, items in matches.items():
        if key.isdigit() and len(items) > 1:
            shared_anchor = len({item.anchor.casefold() for item in items if item.anchor}) == 1 and all(
                item.anchor for item in items
            )
            shared_url = len({item.url for item in items if _valid_url(item.url)}) == 1 and all(
                _valid_url(item.url) for item in items
            )
            shared_title = len({item.title for item in items if item.title}) == 1 and all(
                item.title for item in items
            )
            if not (shared_anchor or shared_url or shared_title):
                result[key] = None
                continue
        result[key] = _unique(items)
    return result


def _target(source: _IndexedSource) -> str:
    if source.anchor:
        return "#" + source.anchor.casefold()
    return source.url if _valid_url(source.url) else source.key


def _resolve(source: _IndexedSource, lookup: dict[str, _IndexedSource | None]) -> _IndexedSource:
    match = lookup.get(_target(source))
    if not match or (source.title and match.title and source.title != match.title):
        return source
    if source.url and match.url and source.url != match.url:
        return source
    authors = source.authors or match.authors
    if source.authors and match.authors and source.authors != match.authors:
        authors = (
            match.authors
            if source.authors == (", ".join(match.authors),)
            else ()
        )
    year = source.year or match.year
    if source.year and match.year and source.year != match.year:
        year = ""
    return _IndexedSource(
        source.key,
        source.title or match.title,
        source.url or match.url,
        source.anchor or match.anchor,
        authors,
        year,
    )


def build_citation_index(
    markdown: str, project: dict[str, Any] | None = None
) -> tuple[CitationEntry, ...]:
    """Resolve explicit links first, then group in first-use order without renumbering."""
    references = _report_sources(markdown)
    _, uses = _report_references_and_uses(markdown)
    saved = _index(_project_sources(project)) if project is not None else {}
    references = [
        _resolve(reference, saved)
        for reference in references
    ]
    lookup = saved | _index(references)

    linked = {
        use: _resolve(_IndexedSource(use.key, "", use.url, use.anchor), lookup)
        for use in uses
        if use.key.isdigit() and (use.anchor or _valid_url(use.url))
    }
    numbers = saved | _index([*references, *linked.values()])
    grouped: dict[str, list[CitationOccurrence]] = defaultdict(list)
    sources: dict[str, list[_IndexedSource]] = defaultdict(list)
    for use in uses:
        if not use.key.isdigit():
            continue
        source = linked.get(use) or numbers.get(use.key) or _IndexedSource(use.key, "", "")
        identity = source.url if _valid_url(source.url) else _target(source)
        grouped[identity].append(
            CitationOccurrence(use.chapter, use.line, use.column, use.context, use.key)
        )
        sources[identity].append(source)

    entries = []
    for key, items in grouped.items():
        matches = sources[key]
        source = next((item for item in matches if item.title), matches[0])
        authors = {item.authors for item in matches if item.authors}
        years = {item.year for item in matches if item.year}
        entries.append(
            CitationEntry(
                items[0].number,
                source.title,
                source.url,
                tuple(items),
                next(iter(authors)) if len(authors) == 1 else (),
                next(iter(years)) if len(years) == 1 else "",
            )
        )
    return tuple(entries)
