"""Search locally saved reports and source text without fetching the originals."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

from ..local_import.core import _read_html
from ..local_pdf_sources import pdf_pages_for_match
from ..source_search.search import _excerpt, _phrase_matches, _reference, _run_id


def _read_project(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise ValueError(f"无法读取研究项目：{path}") from error
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise TypeError(f"研究项目缺少来源列表：{path}")
    return data


def _projects(directory: Path, project: str | Path | None) -> Iterator[tuple[Path, dict]]:
    if project is not None:
        for path in (Path(project), directory / project):
            if path.is_file():
                yield path, _read_project(path)
                return
    elif not directory.is_dir():
        raise ValueError(f"研究项目目录不存在：{directory}")

    selected = None
    for path in sorted(directory.glob("*.json")):
        if not path.is_file():
            continue
        try:
            data = _read_project(path)
        except (TypeError, ValueError):
            continue
        if project is None:
            yield path, data
        elif str(project) in {path.stem, _run_id(data, path)}:
            if selected is not None:
                raise ValueError(f"项目 ID 不唯一，请使用 JSON 文件路径：{project}")
            selected = path, data
    if project is not None:
        if selected is None:
            raise ValueError(f"未找到研究项目：{project}")
        yield selected


def _report_paths(path: Path, data: dict) -> Iterator[Path]:
    directory = path.parent.resolve()
    names = [f"{path.stem}.report.md", f"{path.stem}.report.html"]
    if path.name.endswith(".sources.json"):
        names.append(path.name.removesuffix(".sources.json"))
    timeline = data.get("research_timeline")
    if isinstance(timeline, list):
        names.extend(
            event["artifact"]
            for event in timeline
            if isinstance(event, dict)
            and event.get("event_type") == "报告生成"
            and isinstance(event.get("artifact"), str)
        )

    seen = set()
    for name in names:
        try:
            report = (directory / name).resolve()
            if not report.is_relative_to(directory) or report in seen or not report.is_file():
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        if report.suffix.lower() in {".md", ".markdown", ".html", ".htm"}:
            seen.add(report)
            yield report


def _report_text(path: Path) -> tuple[str, str]:
    if path.suffix.lower() in {".html", ".htm"}:
        return _read_html(path)
    text = path.read_text(encoding="utf-8-sig")
    title = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    return (title.group(1).strip() if title else path.name), text


def _pdf_source(source: dict, url: str) -> dict | None:
    if source.get("source_type") == "local_pdf":
        return source
    if not url.startswith("file:") or not url.lower().endswith(".pdf"):
        return None
    text = source["text"]
    pages = []
    for marker in re.finditer(r"^\[PDF page (\d+): file:[^\n]+\]$", text, re.MULTILINE):
        if pages:
            pages[-1]["end"] = marker.start()
        pages.append({"number": int(marker[1]), "start": marker.end(), "end": len(text)})
    return {"text": text, "filename": Path(unquote(url)).name, "pages": pages}


def _documents(
    path: Path, data: dict, kind: str, output: Path | None
) -> Iterator[tuple[dict, str, dict | None]]:
    reports = list(_report_paths(path, data)) if kind != "source" or output else []
    if output and any(output.samefile(original) for original in (path, *reports)):
        raise ValueError("搜索清单不能覆盖研究项目或关联报告")
    if kind != "source":
        for report in reports:
            try:
                title, text = _report_text(report)
            except (OSError, ValueError):
                continue
            yield {"kind": "report", "title": title, "report_path": str(report)}, text, None

    if kind != "report":
        for index, source in enumerate(data["sources"], start=1):
            if not isinstance(source, dict):
                continue
            text = source.get("text")
            if not isinstance(text, str) or not text.strip():
                continue
            source_id = str(source.get("id") or f"source-{index}")
            url = str(source.get("url") or "")
            yield (
                {
                    "kind": "source",
                    "source_id": source_id,
                    "title": str(source.get("title") or source_id),
                    "url": url,
                },
                text,
                _pdf_source(source, url),
            )


def search_projects(
    query: str,
    runs_dir: str | Path = "runs",
    project: str | Path | None = None,
    kind: str = "all",
    context: int = 100,
    limit: int = 50,
    show: int | None = None,
    output: Path | None = None,
) -> dict:
    """Find occurrences in project, report/source and character order."""
    query = query.strip()
    if not query:
        raise ValueError("搜索词不能为空")
    if kind not in {"all", "report", "source"}:
        raise ValueError("--type 必须是 all、report 或 source")
    if context < 0:
        raise ValueError("上下文长度不能小于零")
    if limit < 1:
        raise ValueError("--limit 必须是正整数")
    if show is not None and show < 1:
        raise ValueError("--show 编号必须从 1 开始")

    existing_output = output if output and output.exists() else None
    hits = []
    projects = []
    counts = {"report": 0, "source": 0}
    total_hits = 0
    for path, data in _projects(Path(runs_dir), project):
        run_id = _run_id(data, path)
        projects.append(run_id)
        name = data.get("topic") or data.get("question") or data.get("name") or run_id
        run_path = str(path.resolve())
        for document, text, pdf in _documents(path, data, kind, existing_output):
            counts[document["kind"]] += 1
            matches = _phrase_matches(text, query)
            for rank, (start, end) in enumerate(matches, start=total_hits + 1):
                if rank > (show or limit):
                    break
                if show is not None and rank != show:
                    continue
                offset, excerpt, highlighted = _excerpt(
                    text, start, end, len(text) if show else context
                )
                hit = {
                    **document,
                    "rank": rank,
                    "project": str(name),
                    "run_id": run_id,
                    "run_path": run_path,
                    "start": start,
                    "end": end,
                    "match": text[start:end],
                    "excerpt_start": offset,
                    "excerpt": excerpt,
                    "highlighted_excerpt": highlighted,
                }
                if show:
                    hit["full_text"] = text
                if document["kind"] == "report":
                    if not document["report_path"].lower().endswith((".htm", ".html")):
                        hit["line"] = text.count("\n", 0, start) + 1
                else:
                    hit["reference"] = _reference(run_id, document["source_id"], start, end)
                if pdf is not None:
                    hit["filename"] = pdf.get("filename") or pdf.get("file_name") or hit["title"]
                    try:
                        hit["physical_pages"] = pdf_pages_for_match(pdf, start, end)
                    except (KeyError, TypeError):
                        hit["physical_pages"] = []
                hits.append(hit)
            total_hits += len(matches)

    if show is not None and not hits:
        raise ValueError(f"搜索结果中不存在编号 {show}，共找到 {total_hits} 条命中")
    return {
        "query": query,
        "summary": {
            "projects": projects,
            "searched_reports": counts["report"],
            "searched_sources": counts["source"],
            "total_hits": total_hits,
        },
        "hits": hits,
        "truncated": show is None and total_hits > limit,
    }
