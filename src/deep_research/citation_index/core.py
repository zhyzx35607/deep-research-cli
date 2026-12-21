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
    publication_date: str = ""
    doi: str = ""


@dataclass(frozen=True)
class _SourceMetadata:
    authors: tuple[str, ...] = ()
    year: str = ""
    publication_date: str = ""
    doi: str = ""
    conflicts: frozenset[str] = frozenset()


@dataclass(frozen=True)
class _IndexedSource:
    key: str
    title: str
    url: str
    anchor: str = ""
    authors: tuple[str, ...] = ()
    year: str = ""
    publication_date: str = ""
    doi: str = ""
    conflicts: frozenset[str] = frozenset()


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
        metadata.publication_date,
        metadata.doi,
        metadata.conflicts,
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
    dates = {
        parsed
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
        if (parsed := _date_from_value(value))
    }
    return _merge_metadata([
        _SourceMetadata(doi=_doi_value(record)),
        _SourceMetadata(doi=_doi_value(record.get("identifiers"))),
        *(_SourceMetadata(authors=authors) for authors in author_values),
        *(
            _SourceMetadata(year=value[:4], publication_date=value if len(value) > 4 else "")
            for value in dates
        ),
    ])


def _date_from_value(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int, date, datetime)):
        return ""
    text = value.isoformat() if isinstance(value, (date, datetime)) else str(value).strip()
    if _REPORT_DATE.fullmatch(text) and _report_year(text):
        return text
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
    return date_text


def _doi_value(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    for key, item in value.items():
        if isinstance(key, str) and key.strip().casefold() == "doi":
            doi = _first_text({"doi": item}, "doi")
            if doi:
                return doi
    return ""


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


def _merge_metadata(items: list[_SourceMetadata | _IndexedSource]) -> _SourceMetadata:
    conflicts = {field for item in items for field in item.conflicts}
    authors = {item.authors for item in items if item.authors}
    years = {item.year for item in items if item.year}
    dates = {item.publication_date for item in items if item.publication_date}
    dois = {item.doi for item in items if item.doi}
    publication_date = max(dates, key=len, default="")
    if len(authors) > 1:
        conflicts.add("authors")
    if len(years) > 1:
        conflicts.add("year")
    if any(not publication_date.startswith(value) for value in dates):
        conflicts.add("publication_date")
    if publication_date and years and any(not publication_date.startswith(value) for value in years):
        conflicts.add("publication_date")
    if len(dois) > 1:
        conflicts.add("doi")
    if "year" in conflicts:
        conflicts.add("publication_date")
    if "publication_date" in conflicts:
        publication_date = ""
    return _SourceMetadata(
        next(iter(authors)) if len(authors) == 1 and "authors" not in conflicts else (),
        next(iter(years)) if len(years) == 1 and "year" not in conflicts else "",
        publication_date,
        next(iter(dois)) if len(dois) == 1 and "doi" not in conflicts else "",
        frozenset(conflicts),
    )


def _report_metadata(text: str) -> dict[int, _SourceMetadata]:
    metadata = {}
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
        publication_date = ""
        if suffix:
            last_separator = suffix.rfind(". ")
            date_text = suffix[last_separator + 2 :] if last_separator >= 0 else suffix
            parsed_year = _report_year(date_text)
            if parsed_year:
                year = parsed_year
                publication_date = date_text if len(date_text) > 4 else ""
                authors = suffix[:last_separator] if last_separator >= 0 else ""
        metadata[index + 2] = _SourceMetadata(
            (authors,) if authors else (), year, publication_date
        )
    return metadata


def _report_sources(markdown: str) -> list[_IndexedSource]:
    references, _ = _report_references_and_uses(markdown)
    metadata = _report_metadata(markdown)
    sources = []
    for reference in references:
        fields = metadata.get(reference.line, _SourceMetadata())
        sources.append(_IndexedSource(
            reference.key,
            reference.title,
            reference.url,
            reference.anchor,
            fields.authors,
            fields.year,
            fields.publication_date,
            fields.doi,
            fields.conflicts,
        ))
    return sources


def _unique(matches: list[_IndexedSource]) -> _IndexedSource | None:
    """Keep the most complete compatible record, never blend conflicting sources."""
    urls = {item.url for item in matches if _valid_url(item.url)}
    anchors = {item.anchor.casefold() for item in matches if item.anchor}
    titles = {item.title for item in matches if item.title}
    shared_url = len(urls) == 1 and all(item.url in urls for item in matches)
    if len(urls) > 1 or (len(anchors) > 1 and not shared_url) or len(titles) > 1:
        return None
    chosen = max(matches, key=lambda item: (bool(item.url), bool(item.title), bool(item.anchor)))
    metadata = _merge_metadata(matches)
    return _IndexedSource(
        chosen.key,
        chosen.title,
        chosen.url,
        chosen.anchor,
        metadata.authors,
        metadata.year,
        metadata.publication_date,
        metadata.doi,
        metadata.conflicts,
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
    for key, source in result.items():
        if source and key != source.url and (canonical := result.get(source.url)):
            result[key] = _unique([source, canonical])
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
    merge_source = source
    if source.authors == (", ".join(match.authors),) and match.authors:
        merge_source = _IndexedSource(
            source.key,
            source.title,
            source.url,
            source.anchor,
            match.authors,
            source.year,
            source.publication_date,
            source.doi,
            source.conflicts,
        )
    metadata = _merge_metadata([merge_source, match])
    return _IndexedSource(
        source.key,
        source.title or match.title,
        source.url or match.url,
        source.anchor or match.anchor,
        metadata.authors,
        metadata.year,
        metadata.publication_date,
        metadata.doi,
        metadata.conflicts,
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
        candidates = sources[key]
        source = next((candidate for candidate in candidates if candidate.title), candidates[0])
        metadata = _merge_metadata(candidates)
        entries.append(
            CitationEntry(
                items[0].number,
                source.title,
                source.url,
                tuple(items),
                metadata.authors,
                metadata.year,
                metadata.publication_date,
                metadata.doi,
            )
        )
    return tuple(entries)
