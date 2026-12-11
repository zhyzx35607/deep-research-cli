"""Build a chronological activity log for a saved research project."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def record_event(
    project: dict[str, Any],
    event_type: str,
    summary: str,
    source_ids: Sequence[str] = (),
    artifact: str | None = None,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    """Append one timestamped research activity to a project object."""
    event: dict[str, Any] = {
        "occurred_at": occurred_at or _now(),
        "event_type": event_type,
        "summary": summary,
        "source_ids": list(dict.fromkeys(str(source_id) for source_id in source_ids if source_id)),
    }
    if artifact:
        event["artifact"] = artifact
    records = project.get("research_timeline")
    if not isinstance(records, list):
        records = []
        project["research_timeline"] = records
    records.append(event)
    return event


def record_project_event(
    path: str | Path,
    event_type: str,
    summary: str,
    source_ids: Sequence[str] = (),
    artifact: str | None = None,
) -> dict[str, Any]:
    """Append and atomically save an activity on an existing project file."""
    destination = Path(path)
    with destination.open(encoding="utf-8") as saved_file:
        project = json.load(saved_file)
    if not isinstance(project, dict):
        raise TypeError("研究项目必须是 JSON 对象")
    event = record_event(project, event_type, summary, source_ids, artifact)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(project, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temporary_name, destination)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return event


def _event_day(value: Any) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None


def _normalize_bound(value: date | str | None) -> date | None:
    if value is None:
        return None
    return value if isinstance(value, date) else date.fromisoformat(value)


def _source_ids(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return list(dict.fromkeys(str(item) for item in value if item))
    return []


def _markdown_text(value: Any) -> str:
    text = " ".join(str(value or "").split())
    return re.sub(r"([\\`*_{}\[\]<>()#+.!|])", r"\\\1", text)


def _markdown_code(value: Any) -> str:
    text = " ".join(str(value or "").split())
    delimiter = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    if text.startswith("`") or text.endswith("`"):
        text = f" {text} "
    return f"{delimiter}{text}{delimiter}"


def _note_events(project: Mapping[str, Any]) -> list[dict[str, Any]]:
    session = project.get("resume_session")
    notes = session.get("notes", []) if isinstance(session, Mapping) else []
    if not isinstance(notes, list):
        return []
    events = []
    for index, note in enumerate(notes, 1):
        if not isinstance(note, Mapping):
            continue
        saved_at = note.get("saved_at")
        if not _event_day(saved_at):
            continue
        text = str(note.get("text") or "").strip()
        question = str(note.get("question_id") or "").strip()
        description = f"更新研究笔记（{question}）" if question else "更新研究笔记"
        if text:
            excerpt = " ".join(text.split())
            if len(excerpt) > 240:
                excerpt = excerpt[:239].rstrip() + "…"
            description += f"：{excerpt}"
        events.append(
            {
                "occurred_at": str(saved_at),
                "event_type": "笔记更新",
                "summary": description,
                "source_ids": _source_ids(note.get("source_ids")),
                "_order": index,
            }
        )
    return events


def build_timeline(
    project: Mapping[str, Any],
    since: date | str | None = None,
    until: date | str | None = None,
) -> list[dict[str, Any]]:
    """Return project activity and saved-note records in chronological order."""
    start = _normalize_bound(since)
    end = _normalize_bound(until)
    if start and end and start > end:
        raise ValueError("起始日期不能晚于结束日期")

    records = project.get("research_timeline", [])
    events = [dict(event) for event in records if isinstance(event, Mapping)] if isinstance(records, list) else []
    events.extend(_note_events(project))
    selected = []
    for index, event in enumerate(events):
        occurred_at = event.get("occurred_at")
        event_day = _event_day(occurred_at)
        if event_day is None or (start and event_day < start) or (end and event_day > end):
            continue
        event["source_ids"] = _source_ids(event.get("source_ids"))
        event.setdefault("event_type", "项目活动")
        event.setdefault("summary", "")
        try:
            timestamp = datetime.fromisoformat(str(occurred_at).replace("Z", "+00:00"))
        except ValueError:
            timestamp = datetime.combine(event_day, datetime.min.time(), tzinfo=timezone.utc)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        event["_sort_key"] = timestamp.astimezone(timezone.utc).timestamp()
        event["_input_order"] = index
        selected.append(event)
    selected.sort(key=lambda event: (event["_sort_key"], event["_input_order"]))
    for event in selected:
        event.pop("_sort_key", None)
        event.pop("_input_order", None)
        event.pop("_order", None)
    return selected


def render_markdown(events: Sequence[Mapping[str, Any]], project: Mapping[str, Any] | None = None) -> str:
    """Render project activity as UTF-8 friendly Simplified Chinese Markdown."""
    topic = "研究项目"
    if isinstance(project, Mapping):
        topic = _markdown_text(project.get("topic") or project.get("question") or topic)
    lines = [f"# 研究项目时间线：{topic}", "", f"共 {len(events)} 条记录。", ""]
    source_records = project.get("sources", []) if isinstance(project, Mapping) else []
    sources = {
        str(source.get("id")): source
        for source in (source_records if isinstance(source_records, list) else [])
        if isinstance(source, Mapping) and source.get("id")
    }
    for event in events:
        occurred_at = str(event.get("occurred_at") or "")
        day = occurred_at[:10]
        event_type = _markdown_text(event.get("event_type") or "项目活动")
        lines.append(f"## {day} · {event_type}")
        if len(occurred_at) > 10:
            lines.append(f"- 时间：{_markdown_text(occurred_at)}")
        summary = _markdown_text(event.get("summary"))
        if summary:
            lines.append(f"- 记录：{summary}")
        linked_sources = []
        for source_id in _source_ids(event.get("source_ids")):
            source = sources.get(source_id)
            if not source:
                linked_sources.append(_markdown_text(source_id))
                continue
            title = _markdown_text(source.get("title") or source_id)
            url = str(source.get("url") or "")
            if url.lower().startswith(("http://", "https://", "file://")):
                safe_url = quote(url, safe=":/?#[]@!$&'()*+,;=%")
                linked_sources.append(f"[{title}](<{safe_url}>)")
            else:
                linked_sources.append(title)
        if linked_sources:
            lines.append(f"- 来源：{'、'.join(linked_sources)}")
        artifact = event.get("artifact")
        if artifact:
            lines.append(f"- 文件：{_markdown_code(artifact)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
