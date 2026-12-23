"""Render saved research sources as BibTeX or CSL JSON citations."""

from __future__ import annotations

import json
import re
from typing import Any


def _text(value: Any) -> str:
    if isinstance(value, (str, int, float)):
        return " ".join(str(value).split())
    return ""


def _authors(value: Any) -> list[Any]:
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"\s*;\s*|\s+and\s+", value) if part.strip()]
    if isinstance(value, dict):
        return [value] if _author_name(value) else []
    if not isinstance(value, list):
        return []
    return [author for author in value if _author_name(author)]


def _author_name(author: Any) -> str:
    if isinstance(author, dict):
        if literal := _text(author.get("literal")):
            return literal
        return " ".join(
            part for part in (_text(author.get("given")), _text(author.get("family"))) if part
        ) or _text(author.get("name"))
    return _text(author)


def _first_text(source: dict[str, Any], *keys: str) -> str:
    return next((_text(source.get(key)) for key in keys if _text(source.get(key))), "")


def _source_authors(source: dict[str, Any]) -> list[Any]:
    return _authors(source.get("authors")) or _authors(source.get("author"))


def _publication_date(source: dict[str, Any]) -> str:
    return _first_text(
        source, "source_date", "publication_date", "published_at", "published_date", "published", "date"
    )


def _publication_year(source: dict[str, Any]) -> str:
    return _year(_publication_date(source)) or _year(
        _first_text(source, "year", "publication_year")
    )


def missing_citation_fields(source: dict[str, Any]) -> list[str]:
    """List omitted BibTeX author/year fields using the renderer's metadata rules."""
    missing = []
    if not _source_authors(source):
        missing.append("author")
    if not _publication_year(source):
        missing.append("year")
    return missing


def _date_parts(value: str) -> list[list[int]] | None:
    match = re.match(r"^(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?", value)
    if not match:
        year = re.search(r"(?<!\d)(\d{4})(?!\d)", value)
        return [[int(year.group(1))]] if year else None
    parts = [int(match.group(1))]
    if match.group(2):
        parts.append(int(match.group(2)))
    if match.group(3):
        parts.append(int(match.group(3)))
    return [parts]


def _source_number(source: dict[str, Any], index: int) -> int | str:
    number = next(
        (
            source[key]
            for key in ("citation_number", "report_number", "source_number")
            if isinstance(source.get(key), (int, str))
        ),
        index,
    )
    return number if isinstance(number, (int, str)) else index


def _source_id(source: dict[str, Any], number: int | str) -> str:
    return _first_text(source, "id", "source_id") or f"source-{number}"


def _citation_key(number: int | str, used: set[str]) -> str:
    suffix = re.sub(r"[^A-Za-z0-9:_-]+", "-", str(number)).strip("-:_") or "source"
    base = f"source{suffix}"
    key = base
    sequence = 2
    while key in used:
        key = f"{base}-{sequence}"
        sequence += 1
    used.add(key)
    return key


def _year(value: str) -> str:
    match = re.search(r"(?<!\d)(\d{4})(?!\d)", value)
    return match.group(1) if match else ""


def _bibtex_escape(value: str) -> str:
    escaped = []
    for character in value:
        if character == "\\":
            escaped.append(r"\textbackslash{}")
        elif character in "{}#$%&_":
            escaped.append("\\" + character)
        elif character == "~":
            escaped.append(r"\textasciitilde{}")
        elif character == "^":
            escaped.append(r"\textasciicircum{}")
        else:
            escaped.append(character)
    return "".join(escaped)


def _bibtex_author(author: Any) -> str:
    if isinstance(author, dict):
        literal = _text(author.get("literal"))
        given = _text(author.get("given"))
        family = _text(author.get("family"))
        if literal or not (given or family):
            return "{" + _bibtex_escape(literal or _author_name(author)) + "}"
        if given and family:
            return _bibtex_escape(f"{family}, {given}")
    return _bibtex_escape(_author_name(author))


def _bibtex(sources: list[dict[str, Any]]) -> str:
    entries = []
    used_keys: set[str] = set()
    for index, source in enumerate(sources, 1):
        number = _source_number(source, index)
        source_id = _source_id(source, number)
        title = _first_text(source, "title", "name")
        authors = _source_authors(source)
        published = _publication_date(source)
        accessed = _first_text(source, "access_date", "accessed_at", "accessed")
        url = _first_text(source, "url", "link")
        fields = {
            "note": f"报告来源编号：[{number}]（来源 ID：{source_id}）",
        }
        if title:
            fields["title"] = title
        if authors:
            fields["author"] = " and ".join(_bibtex_author(author) for author in authors)
        if published:
            fields["date"] = published
        if year := _publication_year(source):
            fields["year"] = year
        if accessed:
            fields["urldate"] = accessed
        if url:
            fields["url"] = url.replace("\\", "%5C").replace("{", "%7B").replace("}", "%7D")
        key = _citation_key(number, used_keys)
        lines = [f"@misc{{{key},"]
        lines.extend(
            f"  {name} = {{{value if name in {'author', 'url'} else _bibtex_escape(value)}}},"
            for name, value in sorted(fields.items())
        )
        lines[-1] = lines[-1].removesuffix(",")
        lines.append("}")
        entries.append("\n".join(lines))
    return "\n\n".join(entries) + ("\n" if entries else "")


_CSL_TYPES = {
    "article": "article-journal",
    "journal article": "article-journal",
    "web": "webpage",
    "web page": "webpage",
    "website": "webpage",
    "webpage": "webpage",
    "book": "book",
    "report": "report",
    "conference paper": "paper-conference",
    "paper-conference": "paper-conference",
}


def _csl_json(sources: list[dict[str, Any]]) -> str:
    citations = []
    for index, source in enumerate(sources, 1):
        number = _source_number(source, index)
        source_id = _source_id(source, number)
        citation: dict[str, Any] = {
            "id": source_id,
            "type": _CSL_TYPES.get(_first_text(source, "type", "source_type").casefold(), "webpage"),
            "citation-number": number,
            "note": f"报告来源编号：[{number}]（来源 ID：{source_id}）",
        }
        title = _first_text(source, "title", "name")
        if title:
            citation["title"] = title
        authors = _source_authors(source)
        if authors:
            citation["author"] = [
                {
                    "given": _text(author.get("given")),
                    "family": _text(author.get("family")),
                }
                if isinstance(author, dict)
                and not author.get("literal")
                and (author.get("given") or author.get("family"))
                else {"literal": _author_name(author)}
                for author in authors
            ]
        published = _publication_date(source) or _publication_year(source)
        if published and (date_parts := _date_parts(published)):
            citation["issued"] = {"date-parts": date_parts}
        accessed = _first_text(source, "access_date", "accessed_at", "accessed")
        if accessed and (date_parts := _date_parts(accessed)):
            citation["accessed"] = {"date-parts": date_parts}
        url = _first_text(source, "url", "link")
        if url:
            citation["URL"] = url
        citations.append(citation)
    return json.dumps(citations, ensure_ascii=False, indent=2) + ("\n" if citations else "")


def render_citations(sources: list[dict[str, Any]], export_format: str) -> str:
    """Render source records, retaining their report citation numbers and URLs."""
    formatters = {"bibtex": _bibtex, "csl-json": _csl_json, "csl_json": _csl_json}
    try:
        formatter = formatters[export_format.casefold()]
    except KeyError as error:
        raise ValueError(f"unsupported citation format: {export_format}") from error
    return formatter(sources)
