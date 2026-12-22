"""Build a read-only catalog of locally saved research reports."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ReportCatalogEntry:
    """Metadata for one saved report or research project."""

    title: str
    report_date: str
    tags: tuple[str, ...]
    summary: str
    source_count: int
    path: Path


_TITLE_KEYS = ("title", "question", "topic", "query", "name")
_DATE_KEYS = ("report_date", "date", "recorded_on", "created_at")
_SUMMARY_KEYS = ("summary", "description", "abstract")


def _metadata(project: dict[str, Any]) -> dict[str, Any]:
    value = project.get("metadata")
    return value if isinstance(value, dict) else {}


def _first_text(objects: tuple[dict[str, Any], ...], keys: tuple[str, ...]) -> str:
    for obj in objects:
        for key in keys:
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def _normalize_tags(objects: tuple[dict[str, Any], ...]) -> tuple[str, ...]:
    tags: list[str] = []
    seen: set[str] = set()
    for obj in objects:
        value = obj.get("tags")
        if isinstance(value, str):
            candidates = value.split(",")
        elif isinstance(value, (list, tuple)):
            candidates = value
        else:
            continue
        for candidate in candidates:
            if not isinstance(candidate, str):
                continue
            tag = candidate.strip()
            folded = tag.casefold()
            if tag and folded not in seen:
                tags.append(tag)
                seen.add(folded)
    return tuple(tags)


def _normalize_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str) or not value.strip():
        return ""
    raw = value.strip()
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return ""


def _report_date(objects: tuple[dict[str, Any], ...]) -> str:
    for obj in objects:
        for key in _DATE_KEYS:
            normalized = _normalize_date(obj.get(key))
            if normalized:
                return normalized
    return ""


def _summary(project: dict[str, Any], metadata: dict[str, Any]) -> str:
    summary = _first_text((metadata, project), _SUMMARY_KEYS)
    if summary:
        return summary

    for key in ("conclusions", "conclusion", "findings"):
        value = project.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str) and item.strip():
                    return item.strip()
                if isinstance(item, dict):
                    text = _first_text((item,), ("text", "statement", "conclusion"))
                    if text:
                        return text
    return ""


def _is_report(project: dict[str, Any]) -> bool:
    metadata = _metadata(project)
    if _summary(project, metadata):
        return True
    return bool(_first_text((metadata, project), _TITLE_KEYS)) and isinstance(
        project.get("sources"), list
    )


def _load_entry(path: Path) -> ReportCatalogEntry | None:
    try:
        project = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(project, dict) or not _is_report(project):
        return None

    metadata = _metadata(project)
    objects = (metadata, project)
    title = _first_text(objects, _TITLE_KEYS) or path.stem
    raw_sources = project.get("sources")
    source_count = len(raw_sources) if isinstance(raw_sources, list) else 0
    return ReportCatalogEntry(
        title=title,
        report_date=_report_date(objects),
        tags=_normalize_tags(objects),
        summary=_summary(project, metadata),
        source_count=source_count,
        path=path,
    )


def _report_files(directory: Path) -> tuple[Path, ...]:
    try:
        root = directory.resolve(strict=True)
        if not root.is_dir():
            return ()
    except (OSError, RuntimeError, ValueError):
        return ()

    files = []
    for candidate in sorted(root.rglob("*.json")):
        try:
            resolved = candidate.resolve(strict=True)
            if resolved.is_file() and resolved.is_relative_to(root):
                files.append(resolved)
        except (OSError, RuntimeError, ValueError):
            continue
    return tuple(files)


def _parse_filter_date(value: str | date | None, name: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    normalized = _normalize_date(value)
    if not normalized:
        raise ValueError(f"{name} must be an ISO date or datetime")
    return normalized


def list_reports(
    directory: Path,
    *,
    start_date: str | date | None = None,
    end_date: str | date | None = None,
    tags: tuple[str, ...] = (),
    keyword: str | None = None,
) -> tuple[ReportCatalogEntry, ...]:
    """List saved JSON reports, applying all supplied metadata filters."""
    start = _parse_filter_date(start_date, "start_date")
    end = _parse_filter_date(end_date, "end_date")
    if start is not None and end is not None and start > end:
        raise ValueError("start_date must not be after end_date")

    requested_tags = tuple(
        dict.fromkeys(tag.strip().casefold() for tag in tags if isinstance(tag, str) and tag.strip())
    )
    folded_keyword = keyword.strip().casefold() if isinstance(keyword, str) else ""

    entries = []
    for path in _report_files(Path(directory)):
        entry = _load_entry(path)
        if entry is None:
            continue
        if start is not None and (not entry.report_date or entry.report_date < start):
            continue
        if end is not None and (not entry.report_date or entry.report_date > end):
            continue
        entry_tags = {tag.casefold() for tag in entry.tags}
        if any(tag not in entry_tags for tag in requested_tags):
            continue
        if folded_keyword:
            searchable = "\n".join((entry.title, entry.summary, *entry.tags, entry.path.name))
            if folded_keyword not in searchable.casefold():
                continue
        entries.append(entry)
    return tuple(entries)


def format_report_catalog(entries: tuple[ReportCatalogEntry, ...]) -> str:
    """Render a concise Markdown report catalog."""
    lines = ["# 报告目录", "", f"报告数量：{len(entries)}", ""]
    if not entries:
        lines.append("未找到符合条件的报告。")
        return "\n".join(lines)

    lines.extend(("| 日期 | 标题 | 标签 | 来源数 | 摘要 | 路径 |", "| --- | --- | --- | ---: | --- | --- |"))
    for entry in entries:
        report_date = entry.report_date or "未记录"
        tags = "、".join(entry.tags) or "—"
        summary = entry.summary.replace("|", "\\|").replace("\n", " ")
        title = entry.title.replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {report_date} | {title} | {tags} | {entry.source_count} | "
            f"{summary} | `{entry.path}` |"
        )
    return "\n".join(lines)
