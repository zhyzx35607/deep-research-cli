"""Researcher-authored event dates for sources in a saved research run."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from ..saved_runs import load_saved_run

TIMELINE_VERSION = 1


@dataclass(frozen=True)
class TimelineSource:
    id: str
    title: str
    url: str
    event_date: str
    event_note: str = ""


@dataclass(frozen=True)
class SourceTimeline:
    run_id: str
    topic: str
    sources: list[TimelineSource]


def timeline_path(run_path: str | Path) -> Path:
    """Return the editable timeline sidecar path next to a saved research run."""
    path = Path(run_path)
    return path.with_name(f"{path.stem}.source-timeline.json")


def _date_key(value: str) -> tuple[int, int, int]:
    parts = value.split("-")
    if len(parts) not in (1, 2, 3) or any(not part.isdigit() for part in parts):
        raise ValueError(f"事件日期无效：{value!r}，请使用 YYYY、YYYY-MM 或 YYYY-MM-DD")
    if len(parts[0]) != 4 or any(len(part) != 2 for part in parts[1:]):
        raise ValueError(f"事件日期无效：{value!r}，请使用 YYYY、YYYY-MM 或 YYYY-MM-DD")
    year = int(parts[0])
    month = int(parts[1]) if len(parts) > 1 else 1
    day = int(parts[2]) if len(parts) > 2 else 1
    try:
        date(year, month, day)
    except ValueError as error:
        raise ValueError(
            f"事件日期无效：{value!r}，请使用 YYYY、YYYY-MM 或 YYYY-MM-DD"
        ) from error
    return year, month, day


def _load_annotations(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"时间线文件格式错误：{path}") from error
    if not isinstance(data, dict) or data.get("version") != TIMELINE_VERSION:
        raise ValueError(f"时间线文件版本无效：{path}")
    records = data.get("sources")
    if not isinstance(records, dict):
        raise TypeError(f"时间线文件必须包含 sources 对象：{path}")
    annotations: dict[str, dict[str, str]] = {}
    for source_id, raw in records.items():
        if not isinstance(source_id, str) or not isinstance(raw, dict):
            raise TypeError(f"时间线文件中的来源记录无效：{path}")
        event_date = raw.get("event_date", "")
        event_note = raw.get("event_note", "")
        if not isinstance(event_date, str) or not isinstance(event_note, str):
            raise TypeError(f"时间线文件中的事件日期和说明必须是文本：{source_id}")
        if event_date:
            _date_key(event_date)
        annotations[source_id] = {"event_date": event_date, "event_note": event_note}
    return annotations


def _write_annotations(
    path: Path, run_id: str, topic: str, annotations: dict[str, dict[str, str]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "version": TIMELINE_VERSION,
        "run_id": run_id,
        "topic": topic,
        "sources": annotations,
    }
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as temporary:
        temporary.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary.name, path)


def load_timeline(run_path: str | Path) -> SourceTimeline:
    """Join saved source metadata with annotations and return dated entries in order."""
    run = load_saved_run(run_path)
    sidecar = timeline_path(run_path)
    annotations = _load_annotations(sidecar)
    sources = []
    for source in run["sources"]:
        annotation = annotations.get(source["id"], {})
        event_date = annotation.get("event_date", "")
        if not event_date:
            continue
        sources.append(
            TimelineSource(
                id=source["id"],
                title=source["title"],
                url=source["url"],
                event_date=event_date,
                event_note=annotation.get("event_note", ""),
            )
        )
    sources.sort(key=lambda source: _date_key(source.event_date))
    return SourceTimeline(
        run_id=str(run.get("run_id") or Path(run_path).stem),
        topic=str(run.get("topic") or run.get("query") or run.get("question") or "未命名研究"),
        sources=sources,
    )


def edit_source(
    run_path: str | Path,
    source_id: str,
    *,
    event_date: str | None = None,
    event_note: str | None = None,
) -> TimelineSource:
    """Edit a source's event date or note while retaining its other annotation."""
    if event_date is not None and not isinstance(event_date, str):
        raise TypeError("事件日期必须是文本")
    if event_note is not None and not isinstance(event_note, str):
        raise TypeError("事件说明必须是文本")
    if event_date is not None:
        event_date = event_date.strip()
        if event_date:
            _date_key(event_date)

    run = load_saved_run(run_path)
    source = next((item for item in run["sources"] if item["id"] == source_id), None)
    if source is None:
        raise ValueError(f"研究项目中未找到来源：{source_id}")

    sidecar = timeline_path(run_path)
    annotations = _load_annotations(sidecar)
    current = annotations.get(source_id, {"event_date": "", "event_note": ""})
    if event_date is not None:
        current["event_date"] = event_date
    if event_note is not None:
        current["event_note"] = event_note.strip()
    annotations[source_id] = current
    _write_annotations(
        sidecar,
        str(run.get("run_id") or Path(run_path).stem),
        str(run.get("topic") or run.get("query") or run.get("question") or "未命名研究"),
        annotations,
    )
    return TimelineSource(
        id=source["id"],
        title=source["title"],
        url=source["url"],
        event_date=current["event_date"],
        event_note=current["event_note"],
    )
