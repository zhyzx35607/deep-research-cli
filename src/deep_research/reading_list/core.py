"""Track reading progress for sources in saved research runs."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ..saved_runs import load_saved_run
from ..source_snapshots import list_snapshots

STATUSES = ("未读", "阅读中", "已读")
_OLD_UNREAD = "待读"


def _sidecar(run_path: str | Path) -> Path:
    return Path(f"{run_path}.reading.json")


def _load_reading_list(run_path: str | Path) -> dict[str, Any]:
    path = _sidecar(run_path)
    if not path.exists():
        return {"selected": False, "order": [], "statuses": {}, "notes": {}}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"阅读清单格式错误：{path}") from error
    if not isinstance(data, dict):
        raise TypeError(f"阅读清单必须是 JSON 对象：{path}")

    # Sidecars created by earlier releases contained only a statuses object.
    statuses = data.get("statuses", {})
    if not isinstance(statuses, dict):
        raise TypeError(f"阅读清单必须包含状态对象：{path}")
    normalized_statuses: dict[str, str] = {}
    for source_id, status in statuses.items():
        if not isinstance(source_id, str):
            raise TypeError(f"阅读清单来源 ID 必须是文本：{path}")
        if status == _OLD_UNREAD:
            status = "未读"
        if status not in STATUSES:
            raise ValueError(f"阅读清单包含无效状态：{path}")
        normalized_statuses[source_id] = status

    order = data.get("order", [])
    if not isinstance(order, list) or any(not isinstance(source_id, str) for source_id in order):
        raise ValueError(f"阅读清单包含无效排序：{path}")
    # Ignore duplicate IDs in a hand-edited sidecar while retaining their first position.
    order = list(dict.fromkeys(order))

    notes = data.get("notes", {})
    if not isinstance(notes, dict) or any(
        not isinstance(source_id, str) or not isinstance(note, str)
        for source_id, note in notes.items()
    ):
        raise ValueError(f"阅读清单包含无效备注：{path}")

    return {
        "selected": data.get("selected", False) is True,
        "order": order,
        "statuses": normalized_statuses,
        "notes": notes,
    }


def _save_reading_list(run_path: str | Path, reading_list: dict[str, Any]) -> None:
    path = _sidecar(run_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(reading_list, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _source_map(run_path: str | Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    run = load_saved_run(run_path)
    return run, {source["id"]: source for source in run["sources"]}


def _source_record(
    source: dict[str, Any], reading_list: dict[str, Any]
) -> dict[str, Any]:
    source_id = source["id"]
    return {
        **source,
        "status": reading_list["statuses"].get(source_id, "未读"),
        "note": reading_list["notes"].get(source_id, ""),
    }


def _ordered_ids(sources: list[dict[str, Any]], reading_list: dict[str, Any]) -> list[str]:
    if not reading_list["selected"]:
        return [source["id"] for source in sources]
    valid_ids = {source["id"] for source in sources}
    return [source_id for source_id in reading_list["order"] if source_id in valid_ids]


def _require_source(
    source_map: dict[str, dict[str, Any]], source_id: str
) -> dict[str, Any]:
    source = source_map.get(source_id)
    if source is None:
        raise ValueError(f"研究项目中未找到来源：{source_id}")
    return source


def add_source(
    run_path: str | Path, source_id: str, *, before: str | None = None
) -> dict[str, Any]:
    """Add an existing project source to the reading queue."""
    _, source_map = _source_map(run_path)
    source = _require_source(source_map, source_id)
    reading_list = _load_reading_list(run_path)

    if not reading_list["selected"]:
        # Explicitly adding the first source starts a curated queue.
        reading_list["selected"] = True
        reading_list["order"] = []
    order = reading_list["order"]
    if source_id in order and before is None:
        return _source_record(source, reading_list)
    if source_id in order:
        order.remove(source_id)
    if before is None:
        order.append(source_id)
    else:
        if before not in order:
            raise ValueError(f"阅读清单中未找到排序参考来源：{before}")
        order.insert(order.index(before), source_id)
    reading_list["statuses"].setdefault(source_id, "未读")
    _save_reading_list(run_path, reading_list)
    return _source_record(source, reading_list)


def list_sources(
    run_path: str | Path, status: str | None = None
) -> list[dict[str, Any]]:
    """Return queued sources in reading order, optionally filtered by status."""
    if status is not None:
        status = _normalize_status(status)
    run, source_map = _source_map(run_path)
    reading_list = _load_reading_list(run_path)
    ordered_ids = _ordered_ids(run["sources"], reading_list)
    sources = [_source_record(source_map[source_id], reading_list) for source_id in ordered_ids]
    if status is not None:
        sources = [source for source in sources if source["status"] == status]
    return sources


def _normalize_status(status: str) -> str:
    if status == _OLD_UNREAD:
        return "未读"
    if status not in STATUSES:
        raise ValueError(f"无效阅读状态：{status}；可选值：{'、'.join(STATUSES)}")
    return status


def update_status(run_path: str | Path, source_id: str, status: str) -> dict[str, Any]:
    """Set one project's source status and return its updated reading-list record."""
    status = _normalize_status(status)
    _, source_map = _source_map(run_path)
    source = _require_source(source_map, source_id)
    reading_list = _load_reading_list(run_path)
    if reading_list["selected"] and source_id not in reading_list["order"]:
        raise ValueError(f"来源 {source_id} 尚未加入阅读清单")
    reading_list["statuses"][source_id] = status
    _save_reading_list(run_path, reading_list)
    return _source_record(source, reading_list)


def update_note(run_path: str | Path, source_id: str, note: str) -> dict[str, Any]:
    """Set the one-sentence note for a source in the reading list."""
    if not isinstance(note, str):
        raise TypeError("阅读备注必须是文本")
    _, source_map = _source_map(run_path)
    source = _require_source(source_map, source_id)
    reading_list = _load_reading_list(run_path)
    if reading_list["selected"] and source_id not in reading_list["order"]:
        raise ValueError(f"来源 {source_id} 尚未加入阅读清单")
    reading_list["notes"][source_id] = note.strip()
    _save_reading_list(run_path, reading_list)
    return _source_record(source, reading_list)


def reorder(run_path: str | Path, source_id: str, position: int) -> list[dict[str, Any]]:
    """Move a queued source to a one-based position in the reading order."""
    run, source_map = _source_map(run_path)
    _require_source(source_map, source_id)
    reading_list = _load_reading_list(run_path)
    if not reading_list["selected"]:
        reading_list["selected"] = True
        reading_list["order"] = [source["id"] for source in run["sources"]]
    order = reading_list["order"]
    if source_id not in order:
        raise ValueError(f"来源 {source_id} 尚未加入阅读清单")
    if not isinstance(position, int) or position < 1 or position > len(order):
        raise ValueError(f"排序位置必须是 1 到 {len(order)} 之间的整数")
    order.remove(source_id)
    order.insert(position - 1, source_id)
    _save_reading_list(run_path, reading_list)
    return list_sources(run_path)


def next_source(run_path: str | Path) -> dict[str, Any] | None:
    """Return the first unread source and its existing local snapshot path when available."""
    sources = list_sources(run_path, status="未读")
    if not sources:
        return None
    source = sources[0]
    snapshot = next(
        (record for record in list_snapshots(run_path) if record["id"] == source["id"]),
        None,
    )
    if snapshot is not None and snapshot.get("path"):
        snapshot_path = Path(snapshot["path"])
        if not snapshot_path.is_absolute():
            snapshot_path = Path(run_path).resolve().parent / snapshot_path
        if snapshot_path.is_file():
            source["snapshot_path"] = str(snapshot_path)
    return source
