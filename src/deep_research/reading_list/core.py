"""Track reading progress for sources in saved research runs."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ..saved_runs import load_saved_run
from ..source_snapshots import list_snapshots

STATUSES = ("未读", "阅读中", "已读")
PRIORITIES = ("高", "中", "低")
_OLD_UNREAD = "待读"


def _sidecar(run_path: str | Path) -> Path:
    return Path(f"{run_path}.reading.json")


def _load_reading_list(run_path: str | Path) -> dict[str, Any]:
    path = _sidecar(run_path)
    if not path.exists():
        return {
            "selected": False,
            "order": [],
            "statuses": {},
            "notes": {},
            "priorities": {},
            "themes": {},
        }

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

    priorities = data.get("priorities", {})
    if not isinstance(priorities, dict):
        raise TypeError(f"阅读清单必须包含优先级对象：{path}")
    normalized_priorities: dict[str, str] = {}
    for source_id, priority in priorities.items():
        if not isinstance(source_id, str):
            raise TypeError(f"阅读清单来源 ID 必须是文本：{path}")
        if priority not in PRIORITIES:
            raise ValueError(f"阅读清单包含无效优先级：{path}")
        normalized_priorities[source_id] = priority

    themes = data.get("themes", {})
    if not isinstance(themes, dict) or any(
        not isinstance(source_id, str) or not isinstance(theme, str) or not theme.strip()
        for source_id, theme in themes.items()
    ):
        raise ValueError(f"阅读清单包含无效主题：{path}")
    normalized_themes = {source_id: theme.strip() for source_id, theme in themes.items()}

    return {
        "selected": data.get("selected", False) is True,
        "order": order,
        "statuses": normalized_statuses,
        "notes": notes,
        "priorities": normalized_priorities,
        "themes": normalized_themes,
    }


def _save_reading_list(run_path: str | Path, reading_list: dict[str, Any]) -> None:
    path = _sidecar(run_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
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
    raw_run = json.loads(Path(run_path).read_text(encoding="utf-8"))
    raw_sources = {
        source["id"]: source
        for source in raw_run["sources"]
        if isinstance(source, dict) and isinstance(source.get("id"), str)
    }
    sources = {
        source["id"]: {**raw_sources.get(source["id"], {}), **source} for source in run["sources"]
    }
    return run, sources


def _project_question(run: dict[str, Any]) -> str:
    for key in ("question", "topic", "query"):
        value = run.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "未命名研究项目"


def _source_topics(source: dict[str, Any], fallback: str = "未分类") -> list[str]:
    topics = source.get("topics", source.get("topic", source.get("theme")))
    if topics is None:
        return [fallback]
    if isinstance(topics, str):
        topics = [topics]
    if not isinstance(topics, list) or any(not isinstance(topic, str) for topic in topics):
        raise ValueError(f"来源 {source['id']} 的 topics 必须是字符串或字符串数组")
    cleaned = list(dict.fromkeys(topic.strip() for topic in topics if topic.strip()))
    return cleaned or [fallback]


def _normalize_topics(topics: Sequence[str] | None) -> list[str]:
    if topics is None:
        return []
    if isinstance(topics, (str, bytes)) or not isinstance(topics, Sequence):
        raise TypeError("主题必须是字符串序列")
    if any(not isinstance(topic, str) for topic in topics):
        raise TypeError("主题必须是字符串")
    return list(dict.fromkeys(topic.strip() for topic in topics if topic.strip()))


def _normalize_priorities(priorities: Sequence[str] | None) -> list[str]:
    if priorities is None:
        return []
    if isinstance(priorities, (str, bytes)) or not isinstance(priorities, Sequence):
        raise TypeError("优先级必须是字符串序列")
    if any(priority not in PRIORITIES for priority in priorities):
        raise ValueError(f"无效优先级；可选值：{'、'.join(PRIORITIES)}")
    return list(dict.fromkeys(priorities))


def _source_record(source: dict[str, Any], reading_list: dict[str, Any]) -> dict[str, Any]:
    source_id = source["id"]
    topics = _source_topics(source)
    theme = reading_list["themes"].get(source_id)
    if theme:
        topics = [theme]
    elif topics:
        theme = topics[0]
    return {
        **source,
        "status": reading_list["statuses"].get(source_id, "未读"),
        "note": reading_list["notes"].get(source_id, ""),
        "priority": reading_list["priorities"].get(source_id, ""),
        "theme": theme,
        "topics": topics,
    }


def _ordered_ids(sources: list[dict[str, Any]], reading_list: dict[str, Any]) -> list[str]:
    if not reading_list["selected"]:
        return [source["id"] for source in sources]
    valid_ids = {source["id"] for source in sources}
    return [source_id for source_id in reading_list["order"] if source_id in valid_ids]


def _require_source(source_map: dict[str, dict[str, Any]], source_id: str) -> dict[str, Any]:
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


def list_sources(run_path: str | Path, status: str | None = None) -> list[dict[str, Any]]:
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


def select_sources(
    run_path: str | Path,
    source_ids: Sequence[str] | None = None,
    *,
    topic: str | None = None,
    topics: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """Replace the curated queue with project sources matching the requested filters."""
    run, source_map = _source_map(run_path)
    requested_ids = None
    if source_ids is not None:
        if isinstance(source_ids, (str, bytes)) or not isinstance(source_ids, Sequence):
            raise TypeError("来源 ID 必须是字符串序列")
        if any(not isinstance(source_id, str) or not source_id for source_id in source_ids):
            raise ValueError("来源 ID 必须是非空字符串")
        requested_ids = list(source_ids)
        if len(requested_ids) != len(set(requested_ids)):
            raise ValueError("来源 ID 不能重复")
        for source_id in requested_ids:
            _require_source(source_map, source_id)

    requested_topics = _normalize_topics(topics)
    if topic is not None:
        if not isinstance(topic, str) or not topic.strip():
            raise ValueError("主题必须是非空字符串")
        requested_topics = list(dict.fromkeys([*requested_topics, topic.strip()]))
    reading_list = _load_reading_list(run_path)
    source_topics = {
        source_id: _source_record(source, reading_list)["topics"]
        for source_id, source in source_map.items()
    }
    known_topics = {topic.casefold() for values in source_topics.values() for topic in values}
    missing_topics = [topic for topic in requested_topics if topic.casefold() not in known_topics]
    if missing_topics:
        available = list(
            dict.fromkeys(topic for values in source_topics.values() for topic in values)
        )
        raise ValueError(
            f"未找到主题 {'、'.join(missing_topics)}。可用主题：{'、'.join(available) or '无'}"
        )

    candidates = (
        requested_ids if requested_ids is not None else [source["id"] for source in run["sources"]]
    )
    requested_topic_keys = {topic.casefold() for topic in requested_topics}
    selected_ids = [
        source_id
        for source_id in candidates
        if not requested_topic_keys
        or any(topic.casefold() in requested_topic_keys for topic in source_topics[source_id])
    ]

    reading_list["selected"] = True
    reading_list["order"] = selected_ids
    for source_id in selected_ids:
        reading_list["statuses"].setdefault(source_id, "未读")
    _save_reading_list(run_path, reading_list)
    return list_sources(run_path)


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


def update_theme(run_path: str | Path, source_id: str, theme: str | None) -> dict[str, Any]:
    """Set or clear a source's reading-list theme without changing the project."""
    if theme is not None and (not isinstance(theme, str) or not theme.strip()):
        raise ValueError("主题必须是非空文本")
    _, source_map = _source_map(run_path)
    source = _require_source(source_map, source_id)
    reading_list = _load_reading_list(run_path)
    if reading_list["selected"] and source_id not in reading_list["order"]:
        raise ValueError(f"来源 {source_id} 尚未加入阅读清单")
    if theme is None:
        reading_list["themes"].pop(source_id, None)
    else:
        reading_list["themes"][source_id] = theme.strip()
    _save_reading_list(run_path, reading_list)
    return _source_record(source, reading_list)


def update_priority(run_path: str | Path, source_id: str, priority: str | None) -> dict[str, Any]:
    """Set or clear one source's reading priority."""
    if priority is not None and priority not in PRIORITIES:
        raise ValueError(f"无效优先级；可选值：{'、'.join(PRIORITIES)}")
    _, source_map = _source_map(run_path)
    source = _require_source(source_map, source_id)
    reading_list = _load_reading_list(run_path)
    if reading_list["selected"] and source_id not in reading_list["order"]:
        raise ValueError(f"来源 {source_id} 尚未加入阅读清单")
    if priority is None:
        reading_list["priorities"].pop(source_id, None)
    else:
        reading_list["priorities"][source_id] = priority
    _save_reading_list(run_path, reading_list)
    return _source_record(source, reading_list)


def export_markdown(
    run_path: str | Path,
    *,
    source_ids: Sequence[str] | None = None,
    topics: Sequence[str] | None = None,
    priorities: Sequence[str] | None = None,
    group_by: str = "topic",
) -> str:
    """Export queued sources as a topic- or priority-grouped Markdown checklist."""
    if group_by not in {"topic", "priority"}:
        raise ValueError("分组方式必须是 topic 或 priority")
    run, source_map = _source_map(run_path)
    requested_ids = None
    if source_ids is not None:
        if isinstance(source_ids, (str, bytes)) or not isinstance(source_ids, Sequence):
            raise TypeError("来源 ID 必须是字符串序列")
        if any(not isinstance(source_id, str) or not source_id for source_id in source_ids):
            raise ValueError("来源 ID 必须是非空字符串")
        requested_ids = list(source_ids)
        if len(requested_ids) != len(set(requested_ids)):
            raise ValueError("来源 ID 不能重复")
        for source_id in requested_ids:
            _require_source(source_map, source_id)

    requested_topics = _normalize_topics(topics)
    requested_priorities = _normalize_priorities(priorities)
    reading_list = _load_reading_list(run_path)
    all_sources = list_sources(run_path)
    if requested_ids is not None:
        available_ids = {source["id"] for source in all_sources}
        excluded_ids = [source_id for source_id in requested_ids if source_id not in available_ids]
        if excluded_ids:
            if reading_list["selected"]:
                raise ValueError(f"来源 {', '.join(excluded_ids)} 尚未加入阅读清单，无法导出")
            raise ValueError(f"研究项目中未找到来源：{', '.join(excluded_ids)}")
        requested_id_set = set(requested_ids)
        all_sources = [source for source in all_sources if source["id"] in requested_id_set]

    requested_topic_keys = {topic.casefold() for topic in requested_topics}
    requested_priority_values = set(requested_priorities)
    sources = [
        source
        for source in all_sources
        if (
            not requested_topic_keys
            or any(topic.casefold() in requested_topic_keys for topic in source["topics"])
        )
        and (not requested_priority_values or source["priority"] in requested_priority_values)
    ]

    question = " ".join(_project_question(run).splitlines())
    lines = ["# 阅读清单", "", f"研究问题：{question}", ""]
    if not sources:
        lines.extend(["暂无符合条件的来源。", ""])
        return "\n".join(lines)

    groups: dict[str, list[dict[str, Any]]] = {}
    if group_by == "priority":
        for priority in (*PRIORITIES, "未设置"):
            matches = [source for source in sources if (source["priority"] or "未设置") == priority]
            if matches:
                groups[priority] = matches
    else:
        for source in sources:
            matches = [
                topic
                for topic in source["topics"]
                if not requested_topic_keys or topic.casefold() in requested_topic_keys
            ]
            for topic in matches:
                groups.setdefault(topic, []).append(source)

    for label, entries in groups.items():
        lines.extend([f"## {label}", ""])
        for source in entries:
            title = " ".join(source["title"].splitlines()).strip() or "未命名来源"
            title = title.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
            url = quote(source["url"], safe=":/?#[]@!$&'()*+,;=%-._~")
            lines.extend([f"- [{title}](<{url}>)"])
            lines.append(f"  - 优先级：{source['priority'] or '未设置'}")
            if source["note"]:
                note = " ".join(source["note"].splitlines()).strip()
                lines.append(f"  - 阅读备注：{note}")
    return "\n".join([*lines, ""])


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
