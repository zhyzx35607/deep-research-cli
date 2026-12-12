"""BibTeX, RIS, and Markdown exports for saved research sources."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit


@dataclass
class Source:
    source_id: str
    identity_id: str = ""
    reference_type: str = ""
    title: str = ""
    authors: list[str] = field(default_factory=list)
    publication_date: str = ""
    url: str = ""
    identifiers: dict[str, str] = field(default_factory=dict)
    citation_key: str = ""
    source_refs: list[str] = field(default_factory=list)
    access_date: str = ""


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float)):
        return " ".join(str(value).split())
    return ""


def _authors(value: Any) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"\s*;\s*|\s+and\s+", value) if part.strip()]
    if not isinstance(value, list):
        return []
    result = []
    for author in value:
        if isinstance(author, dict):
            name = " ".join(filter(None, (_text(author.get("given")), _text(author.get("family")))))
            if not name:
                name = _text(author.get("name"))
        else:
            name = _text(author)
        if name and name not in result:
            result.append(name)
    return result


def _source_from_dict(raw: dict[str, Any], index: int) -> Source:
    source_id = _text(raw.get("id") or raw.get("source_id")) or f"source-{index}"
    identifiers: dict[str, str] = {}
    values = raw.get("identifiers", {})
    if isinstance(values, dict):
        identifiers.update({str(k).strip().lower(): _text(v) for k, v in values.items() if _text(v)})
    for field_name in ("doi", "isbn", "issn", "pmid", "arxiv"):
        value = _text(raw.get(field_name))
        if value:
            identifiers.setdefault(field_name, value)
    return Source(
        source_id=source_id,
        identity_id=_text(raw.get("id") or raw.get("source_id")) or source_id,
        reference_type=_text(raw.get("type") or raw.get("source_type")).lower(),
        title=_text(raw.get("title")),
        authors=_authors(raw.get("authors")),
        publication_date=_text(
            raw.get("publication_date")
            or raw.get("published_at")
            or raw.get("date")
            or raw.get("published")
        ),
        access_date=_text(raw.get("access_date") or raw.get("accessed_at")),
        url=_text(raw.get("url")),
        identifiers=identifiers,
        source_refs=[source_id],
    )


def _apply_overrides(source: Source, override: dict[str, Any]) -> None:
    if "title" in override:
        source.title = _text(override["title"])
    if "authors" in override:
        source.authors = _authors(override["authors"])
    if "publication_date" in override or "date" in override:
        source.publication_date = _text(override.get("publication_date") or override.get("date"))
    if "access_date" in override or "accessed_at" in override:
        source.access_date = _text(override.get("access_date") or override.get("accessed_at"))
    if "url" in override:
        source.url = _text(override["url"])
    if isinstance(override.get("identifiers"), dict):
        for key, value in override["identifiers"].items():
            if _text(value):
                source.identifiers[str(key).strip().lower()] = _text(value)


def _load_run(path: Path, overrides_path: Path | None = None) -> tuple[str, list[Source]]:
    try:
        run_data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: invalid JSON: {error.msg}") from error
    if not isinstance(run_data, dict) or not isinstance(run_data.get("sources"), list):
        raise TypeError(f"{path}: expected a JSON object with a 'sources' array")

    overrides: dict[str, dict[str, Any]] = {}
    if overrides_path:
        try:
            data = json.loads(overrides_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"{overrides_path}: invalid JSON: {error.msg}") from error
        if not isinstance(data, dict):
            raise ValueError(f"{overrides_path}: expected an object keyed by source ID")
        overrides = {str(key): val for key, val in data.items() if isinstance(val, dict)}

    sources = []
    for index, raw in enumerate(run_data["sources"], 1):
        if not isinstance(raw, dict):
            continue
        source = _source_from_dict(raw, index)
        _apply_overrides(source, overrides.get(source.source_id, {}))
        sources.append(source)

    sources = _deduplicate(sources)
    for source in sources:
        for source_id in source.source_refs:
            _apply_overrides(source, overrides.get(source_id, {}))

    return _text(run_data.get("run_id") or run_data.get("id")) or path.stem, sources


def _normalize_url(url: str) -> str:
    if not url:
        return ""
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return url.strip().rstrip("/")
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def _identity(source: Source) -> str:
    for name in ("doi", "pmid", "arxiv", "isbn", "issn"):
        if source.identifiers.get(name):
            value = source.identifiers[name].strip().lower()
            if name == "doi":
                value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
            return f"{name}:{value}"
    if source.url:
        return f"url:{_normalize_url(source.url)}"
    if source.identity_id:
        return f"source:{source.identity_id}"
    details = "|".join((source.title.casefold(), ";".join(a.casefold() for a in source.authors), source.publication_date.casefold()))
    return "metadata:" + details


def _deduplicate(sources: list[Source]) -> list[Source]:
    grouped: dict[str, list[Source]] = {}
    order: list[str] = []
    for source in sources:
        identity = _identity(source)
        if identity not in grouped:
            grouped[identity] = []
            order.append(identity)
        grouped[identity].append(source)

    unique = []
    for identity in order:
        duplicates = grouped[identity]
        reference_types = sorted({source.reference_type for source in duplicates if source.reference_type})
        merged = Source(
            source_id=duplicates[0].source_id,
            identity_id=duplicates[0].identity_id,
            reference_type=reference_types[0] if reference_types else "",
        )
        merged.source_refs = list(dict.fromkeys(ref for source in duplicates for ref in source.source_refs))
        for attr in ("title", "publication_date", "access_date", "url"):
            values = sorted({getattr(source, attr) for source in duplicates if getattr(source, attr)}, key=lambda value: (-len(value), value.casefold(), value))
            setattr(merged, attr, values[0] if values else "")
        author_lists = sorted(
            {tuple(source.authors) for source in duplicates if source.authors},
            key=lambda authors: (-len(authors), tuple(author.casefold() for author in authors)),
        )
        merged.authors = []
        for authors in author_lists:
            for author in authors:
                if author not in merged.authors:
                    merged.authors.append(author)
        for source in duplicates:
            for name, value in source.identifiers.items():
                merged.identifiers.setdefault(name, value)
        if len(duplicates) > 1:
            for name in merged.identifiers:
                values = sorted({source.identifiers[name] for source in duplicates if name in source.identifiers}, key=str.casefold)
                if values:
                    merged.identifiers[name] = values[0]
        unique.append(merged)
    return unique


def _slug(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9]+", "", ascii_text)


def _year(date: str) -> str:
    match = re.search(r"(?<!\d)\d{4}(?!\d)", date)
    return match.group(0) if match else ""


def _sort_sources(sources: list[Source]) -> list[Source]:
    def sort_key(source: Source) -> tuple[str, bool, str, str, str]:
        author = source.authors[0].casefold() if source.authors else source.title.casefold()
        year = _year(source.publication_date)
        return (
            author,
            not bool(year),
            year,
            source.title.casefold(),
            source.citation_key.casefold(),
        )

    return sorted(sources, key=sort_key)


def _citation_base(source: Source) -> str:
    author = _slug(source.authors[0].split()[-1]) if source.authors else ""
    title = _slug(source.title)[:24]
    return (author or "Source") + (_year(source.publication_date)) + (title or "Work")


def _assign_keys(sources: list[Source]) -> None:
    for source in sources:
        digest = hashlib.sha256(_identity(source).encode("utf-8")).hexdigest()[:8]
        source.citation_key = f"{_citation_base(source)}-{digest}"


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


def _bibtex_identifier_fields(identifiers: dict[str, str]) -> dict[str, str]:
    fields = {}
    for name, value in sorted(identifiers.items()):
        field_name = re.sub(r"[^a-z0-9]", "", name.casefold())
        if not field_name:
            continue
        if not field_name[0].isalpha() or field_name in {"author", "title", "date", "year", "url"}:
            field_name = "identifier_" + field_name
        fields[field_name] = value
    return fields


def _date_fields(date: str) -> dict[str, str]:
    if not date:
        return {}
    fields = {"date": date}
    year = _year(date)
    if year:
        fields["year"] = year
    return fields


def _bibtex(sources: list[Source]) -> str:
    entries = []
    for source in sources:
        fields: dict[str, str] = {}
        fields["title"] = source.title or "Untitled source"
        fields["author"] = " and ".join(source.authors) if source.authors else "Unknown author"
        fields.update(_date_fields(source.publication_date))
        if source.access_date:
            fields["urldate"] = source.access_date
        if source.url:
            fields["url"] = source.url
        if source.source_refs:
            fields["note"] = _bibtex_escape(
                "研究项目来源 ID: " + ", ".join(source.source_refs)
            )
        fields.update(_bibtex_identifier_fields(source.identifiers))
        lines = [f"@misc{{{source.citation_key},"]
        lines.extend(
            f"  {name} = {{{value if name == 'url' else _bibtex_escape(value)}}},"
            for name, value in sorted(fields.items())
        )
        if len(lines) > 1:
            lines[-1] = lines[-1].removesuffix(",")
        lines.append("}")
        entries.append("\n".join(lines))
    return "\n\n".join(entries) + ("\n" if entries else "")


def _ris(sources: list[Source]) -> str:
    records = []
    for source in sources:
        ris_types = {
            "article": "JOUR",
            "journal article": "JOUR",
            "book": "BOOK",
            "conference": "CONF",
            "conference paper": "CONF",
            "report": "RPRT",
            "web": "ELEC",
            "web page": "ELEC",
            "webpage": "ELEC",
            "website": "ELEC",
        }
        lines = [f"TY  - {ris_types.get(source.reference_type, 'JOUR')}"]
        if source.title:
            lines.append(f"TI  - {source.title}")
        lines.extend(f"AU  - {author}" for author in source.authors)
        if source.publication_date:
            lines.append(f"DA  - {source.publication_date}")
            year = _year(source.publication_date)
            if year:
                lines.append(f"PY  - {year}")
        if source.url:
            lines.append(f"UR  - {source.url}")
        if source.access_date:
            lines.append(f"Y2  - {source.access_date}")
        tag_names = {"doi": "DO", "isbn": "SN", "issn": "SN", "pmid": "AN"}
        for name, value in sorted(source.identifiers.items()):
            tag = tag_names.get(name, "N1")
            lines.append(f"{tag}  - {name}: {value}" if tag == "N1" else f"{tag}  - {value}")
        lines.append(f"N1  - Citation key: {source.citation_key}")
        lines.append("ER  -")
        records.append("\n".join(lines))
    return "\n\n".join(records) + ("\n" if records else "")


def _markdown(sources: list[Source]) -> str:
    lines = ["# 参考文献", ""]
    for source in sources:
        title = source.title or "Untitled source"
        if source.url:
            link_text = "".join("\\" + character if character in "\\[]" else character for character in title)
            url = quote(source.url, safe=":/?#[]@!$&'*+,;=%")
            title_text = f"[{link_text}]({url})"
        else:
            title_text = title
        authors = ", ".join(source.authors) if source.authors else "Unknown author"
        citation = f"{authors}."
        if source.publication_date:
            citation += f" ({source.publication_date})."
        citation += f" {title_text}."
        if source.access_date:
            citation += f" Accessed {source.access_date}."
        if source.identifiers:
            identifiers = ", ".join(
                f"{name.upper()}: {value}" for name, value in sorted(source.identifiers.items())
            )
            citation += f" {identifiers}."
        lines.append(f"- {citation} [@{source.citation_key}]")
    return "\n".join(lines) + "\n"


def _source_listing(run_id: str, sources: list[Source]) -> str:
    lines = [f"# 引用键与来源编号对照：{run_id}", "", "| 引用键 | 来源编号 | 标题 | URL / 标识符 |", "| --- | --- | --- | --- |"]
    for source in sources:
        refs = ", ".join(source.source_refs)
        title = source.title.replace("|", "\\|")
        references = [source.url] if source.url else []
        references.extend(f"{name.upper()}: {value}" for name, value in sorted(source.identifiers.items()))
        ref_text = "; ".join(references).replace("|", "\\|")
        lines.append(f"| `{source.citation_key}` | {refs} | {title} | {ref_text} |")
    return "\n".join(lines) + "\n"


def preview_run(run_path: Path, overrides_path: Path | None = None) -> str:
    run_id, sources = _load_run(run_path, overrides_path)
    _assign_keys(sources)
    sources = _sort_sources(sources)
    lines = [
        f"研究运行：{run_id}",
        f"来源数：{sum(len(source.source_refs) for source in sources)}（{len(sources)} 条独立来源）",
        "",
    ]
    lines.append("引用键 | 来源编号 | 标题 | 已有元数据 | 缺失待核对")
    lines.append("--- | --- | --- | --- | ---")
    for source in sources:
        available = ["标题"] if source.title else []
        available += ["作者"] if source.authors else []
        available += ["出版日期"] if source.publication_date else []
        available += ["访问日期"] if source.access_date else []
        available += ["URL"] if source.url else []
        available += ["类型"] if source.reference_type else []
        available += ["标识符：" + ", ".join(sorted(source.identifiers))] if source.identifiers else []
        missing = []
        if not source.authors:
            missing.append("作者")
        if not source.publication_date:
            missing.append("出版日期")
        if not source.title:
            missing.append("标题")
        if not source.url:
            missing.append("URL")
        title = source.title.replace("|", "\\|")
        lines.append(
            f"`{source.citation_key}` | {', '.join(source.source_refs)} | {title} | "
            f"{', '.join(available) or '无'} | {'、'.join(missing) or '无'}"
        )
    return "\n".join(lines)


def export_run(
    run_path: Path,
    export_format: str,
    output_path: Path | None = None,
    overrides_path: Path | None = None,
) -> Path | str:
    run_id, sources = _load_run(run_path, overrides_path)
    _assign_keys(sources)
    sources = _sort_sources(sources)
    formatters = {"bibtex": _bibtex, "ris": _ris, "markdown": _markdown}
    if export_format not in formatters:
        raise ValueError(f"unsupported export format: {export_format}")
    rendered = formatters[export_format](sources)
    if output_path is None:
        return rendered
    run_path = Path(run_path)
    output_path = Path(output_path)
    companion = Path(str(output_path) + ".sources.md")
    protected_paths = {run_path.resolve()}
    if overrides_path:
        protected_paths.add(Path(overrides_path).resolve())
    if output_path.resolve() in protected_paths or companion.resolve() in protected_paths:
        raise ValueError("bibliography outputs must not overwrite the saved run or overrides file")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    companion.write_text(_source_listing(run_id, sources), encoding="utf-8")
    return companion
