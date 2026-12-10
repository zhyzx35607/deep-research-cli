"""Build a ZIP archive containing offline source pages and citation records."""

from __future__ import annotations

import html
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from ..reading_list import list_sources
from ..saved_runs import load_saved_run


def _authors(value: Any) -> list[str]:
    if isinstance(value, str):
        return [author.strip() for author in re.split(r"\s*;\s*|\s+and\s+", value) if author.strip()]
    if not isinstance(value, list):
        return []
    authors = []
    for author in value:
        if isinstance(author, dict):
            name = " ".join(
                part.strip()
                for part in (author.get("given", ""), author.get("family", ""))
                if isinstance(part, str) and part.strip()
            ) or author.get("name", "")
        else:
            name = author
        if isinstance(name, str) and name.strip() and name.strip() not in authors:
            authors.append(name.strip())
    return authors


def _identifiers(source: dict[str, Any]) -> dict[str, str]:
    identifiers = source.get("identifiers", {})
    result = {
        str(name).strip().upper(): str(value).strip()
        for name, value in identifiers.items()
        if isinstance(identifiers, dict) and value not in (None, "")
    } if isinstance(identifiers, dict) else {}
    for name in ("doi", "isbn", "issn", "pmid", "arxiv"):
        value = source.get(name)
        if isinstance(value, (str, int, float)) and str(value).strip():
            result.setdefault(name.upper(), str(value).strip())
    return result


def _web_url(value: str) -> str:
    parsed = urlsplit(value)
    return value if parsed.scheme in {"http", "https"} and parsed.netloc else ""


def _safe_name(index: int) -> str:
    return f"{index:02d}.html"


def _citation_key(source: dict[str, Any]) -> str:
    doi = _identifiers(source).get("DOI", "")
    if doi:
        return f"doi:{doi}"
    return f"source:{source['id']}"


def _citation_fields(source: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": source["id"],
        "title": source["title"],
        "authors": _authors(source.get("authors")),
        "publication_date": source.get("publication_date")
        or source.get("published_at")
        or source.get("date")
        or source.get("published")
        or "",
        "access_date": source.get("access_date") or source.get("accessed_at") or "",
        "type": source.get("type") or source.get("source_type") or "",
        "url": source["url"],
        "identifiers": _identifiers(source),
    }


def _html_page(title: str, body: str) -> str:
    return (
        "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        f"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>{html.escape(title)}</title>"
        "<style>body{max-width:900px;margin:2rem auto;padding:0 1rem;font:16px/1.65 system-ui,sans-serif;color:#222}"
        "a{color:#075985}li{margin:.8rem 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f5f4;padding:1rem;border-radius:.4rem}"
        "dl{display:grid;grid-template-columns:max-content 1fr;gap:.3rem 1rem}dt{font-weight:700}dd{margin:0;overflow-wrap:anywhere}</style>"
        f"</head><body>{body}</body></html>\n"
    )


def _details(source: dict[str, Any], note: str, citation_key: str) -> str:
    fields = _citation_fields(source)
    values = [
        ("来源 ID", fields["id"]),
        ("作者", "；".join(fields["authors"])),
        ("发布日期", fields["publication_date"]),
        ("访问日期", fields["access_date"]),
        ("类型", fields["type"]),
        ("引用键", citation_key),
        ("标识符", "；".join(f"{name}：{value}" for name, value in fields["identifiers"].items())),
        ("阅读备注", note),
    ]
    items = "".join(
        f"<dt>{html.escape(str(label))}</dt><dd>{html.escape(str(value)) or '—'}</dd>"
        for label, value in values
    )
    url = fields["url"]
    safe_url = _web_url(url)
    url_value = (
        f'<a href="{html.escape(safe_url, quote=True)}">{html.escape(url)}</a>'
        if safe_url
        else html.escape(url)
    )
    return f"<dl>{items}<dt>网址</dt><dd>{url_value}</dd></dl>"


def _ris_record(source: dict[str, Any], note: str, citation_key: str) -> str:
    fields = _citation_fields(source)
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
    reference_type = str(fields["type"]).strip().lower()
    lines = [
        f"TY  - {ris_types.get(reference_type, 'JOUR')}",
        f"ID  - {fields['id']}",
        f"TI  - {fields['title']}",
    ]
    lines.extend(f"AU  - {author}" for author in fields["authors"])
    if fields["publication_date"]:
        lines.append(f"DA  - {fields['publication_date']}")
    if fields["url"]:
        lines.append(f"UR  - {fields['url']}")
    if fields["access_date"]:
        lines.append(f"Y2  - {fields['access_date']}")
    for name, value in fields["identifiers"].items():
        lines.append(f"DO  - {value}" if name == "DOI" else f"N1  - {name}: {value}")
    lines.append(f"N1  - Citation key: {citation_key}")
    if note:
        lines.append(f"N1  - 阅读备注: {note}")
    lines.append("ER  -")
    return "\n".join(lines)


def _snapshot_path(run_path: Path, raw_source: dict[str, Any]) -> Path | None:
    metadata = raw_source.get("snapshot")
    if not isinstance(metadata, dict):
        return None
    source_id = raw_source.get("id")
    if not isinstance(source_id, str):
        return None
    snapshot_root = run_path.with_name(run_path.name + ".snapshots")
    path = snapshot_root / f"{quote(source_id, safe='')}.md"
    recorded_path = metadata.get("path")
    if isinstance(recorded_path, str) and recorded_path:
        recorded = Path(recorded_path)
        if not recorded.is_absolute():
            recorded = run_path.parent / recorded
        if recorded.resolve() != path.resolve():
            return None
    if snapshot_root.is_symlink() or path.is_symlink() or not path.is_file():
        return None
    return path


def export_source_bundle(
    run_path: str | Path,
    output_path: str | Path,
    source_ids: list[str] | tuple[str, ...] | None = None,
) -> Path:
    """Write an offline ZIP archive for the reading-list sources or selected IDs."""
    run_path = Path(run_path).resolve()
    output_path = Path(output_path).resolve()
    protected_paths = {
        run_path,
        Path(f"{run_path}.reading.json").resolve(),
    }
    if output_path in protected_paths:
        raise ValueError("资料包输出路径不能覆盖研究项目或阅读清单")

    run = load_saved_run(run_path)
    raw_run = json.loads(run_path.read_text(encoding="utf-8"))
    if isinstance(raw_run, dict) and isinstance(raw_run.get("sources"), list):
        snapshot_root = run_path.with_name(run_path.name + ".snapshots")
        for raw_source in raw_run["sources"]:
            if isinstance(raw_source, dict) and isinstance(raw_source.get("id"), str):
                protected_paths.add(
                    (snapshot_root / f"{quote(raw_source['id'], safe='')}.md").resolve()
                )
    if output_path in protected_paths:
        raise ValueError("资料包输出路径不能覆盖研究项目、阅读清单或来源快照")

    raw_sources = {source["id"]: source for source in raw_run["sources"] if isinstance(source, dict)}
    selected = list_sources(run_path)
    available = {source["id"]: source for source in run["sources"]}
    if source_ids is None:
        sources = selected
    else:
        requested = list(dict.fromkeys(source_ids))
        missing = [source_id for source_id in requested if source_id not in available]
        if missing:
            raise ValueError(f"研究项目中未找到来源：{'、'.join(missing)}")
        selected_by_id = {source["id"]: source for source in selected}
        sources = [
            {
                **available[source_id],
                "note": selected_by_id.get(source_id, {}).get("note", ""),
            }
            for source_id in requested
        ]
    if not sources:
        raise ValueError("没有可打包的来源")

    title = str(run.get("topic") or run.get("title") or run_path.stem)
    page_entries = []
    citation_entries = []
    ris_entries = []
    source_files: list[tuple[str, str]] = []
    for index, source in enumerate(sources, 1):
        raw = raw_sources[source["id"]]
        citation = _citation_fields({**raw, **source})
        citation_key = _citation_key(citation)
        note = source.get("note", "")
        page_name = _safe_name(index)
        source_href = f"sources/{page_name}"
        original_url = _web_url(citation["url"])
        link = (
            f'<a href="{html.escape(original_url, quote=True)}">打开原始网页</a>'
            if original_url
            else ""
        )
        snapshot = _snapshot_path(run_path, raw)
        snapshot_link = ""
        if snapshot:
            snapshot_href = f"sources/{index:02d}.md"
            snapshot_link = f'<p><a href="{snapshot_href}">打开本地 Markdown 快照</a></p>'
            source_files.append((snapshot_href, snapshot.read_text(encoding="utf-8")))
        text = source.get("text", "")
        if not text and snapshot:
            text = snapshot.read_text(encoding="utf-8")
        body_text = html.escape(text) if text.strip() else "本项目未保存来源正文，请使用上方原始网页链接。"
        body = (
            f'<p><a href="../来源目录.html">返回来源目录</a> · '
            f'<a href="../引用信息.html">引用信息</a></p><h1>{html.escape(citation["title"])}</h1>'
            f"{_details(citation, note, citation_key)}<p>{link}</p>{snapshot_link}"
            f"<h2>来源正文</h2><pre>{body_text}</pre>"
        )
        source_files.append((source_href, _html_page(citation["title"], body)))
        page_entries.append(
            f'<li><a href="{source_href}">{html.escape(citation["title"])}</a>'
            f' <small>（{html.escape(citation["id"])}）</small>'
            f"<br>{html.escape(citation['url'])}<br>备注：{html.escape(note) or '无'}</li>"
        )
        citation_entries.append(
            f"<section><h2>{index}. {html.escape(citation['title'])}</h2>"
            f"{_details(citation, note, citation_key)}"
            f'<p><a href="{source_href}">离线来源正文</a></p></section>'
        )
        ris_entries.append(_ris_record(citation, note, citation_key))

    index_body = (
        f"<h1>{html.escape(title)} · 来源目录</h1>"
        f"<p><a href=\"引用信息.html\">查看引用信息</a></p><ol>{''.join(page_entries)}</ol>"
    )
    citations_body = (
        f"<p><a href=\"来源目录.html\">返回来源目录</a></p><h1>{html.escape(title)} · 引用信息</h1>"
        f"{''.join(citation_entries)}<p><a href=\"引用信息.ris\">下载 RIS 引用文件</a></p>"
    )
    archive_files = [
        ("来源目录.html", _html_page(f"{title} · 来源目录", index_body)),
        ("引用信息.html", _html_page(f"{title} · 引用信息", citations_body)),
        ("引用信息.ris", "\n\n".join(ris_entries) + "\n"),
        *source_files,
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=output_path.parent, prefix=f".{output_path.name}.", suffix=".tmp", delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
        with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in archive_files:
                archive.writestr(name, content)
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
    return output_path
