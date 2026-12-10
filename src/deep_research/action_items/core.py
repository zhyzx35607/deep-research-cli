"""Editable, source-linked actions saved with a research project."""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import quote

_STATUSES = {"open", "in_progress", "done"}
_STATUS_ALIASES = {
    "待办": "open",
    "未完成": "open",
    "todo": "open",
    "pending": "open",
    "进行中": "in_progress",
    "已完成": "done",
    "完成": "done",
    "completed": "done",
    "complete": "done",
}
_PRIORITIES = {"low", "medium", "high"}
_PRIORITY_ALIASES = {"低": "low", "中": "medium", "高": "high"}


@dataclass(frozen=True)
class ActionSource:
    id: str
    title: str
    url: str = ""


@dataclass(frozen=True)
class ActionItem:
    id: str
    title: str
    conclusion: str = ""
    description: str = ""
    status: str = "open"
    priority: str = "medium"
    assignee: str = ""
    due_date: str = ""
    source_ids: tuple[str, ...] = ()
    sources: tuple[ActionSource, ...] = ()


@dataclass(frozen=True)
class ActionPlan:
    run_id: str
    topic: str
    items: list[ActionItem]
    sources: list[ActionSource]


def _project(path: str | Path) -> dict[str, Any]:
    run_path = Path(path)
    try:
        data = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"研究项目 JSON 格式错误：{run_path}") from error
    if not isinstance(data, dict):
        raise TypeError(f"研究项目必须是 JSON 对象：{run_path}")
    return data


def _source_records(run: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    records = run.get("sources")
    if not isinstance(records, list):
        records = run.get("documents", run.get("results"))
    if not isinstance(records, list):
        if not any(key in run for key in ("sources", "documents", "results")):
            return []
        raise TypeError("研究项目的 sources 必须是来源列表")

    sources = []
    seen: set[str] = set()
    for index, record in enumerate(records, 1):
        if not isinstance(record, Mapping):
            raise TypeError(f"第 {index} 条来源必须是 JSON 对象")
        source_id = record.get("id") or record.get("source_id") or f"source-{index}"
        if not isinstance(source_id, str) or not source_id:
            raise ValueError(f"第 {index} 条来源必须有非空 ID")
        if source_id in seen:
            raise ValueError(f"研究项目中的来源 ID 重复：{source_id}")
        seen.add(source_id)
        title = record.get("title") or record.get("name") or source_id
        url = record.get("url") or record.get("link") or ""
        sources.append(
            ActionSource(
                source_id,
                title if isinstance(title, str) else str(title),
                url if isinstance(url, str) else str(url),
            )
        )
    return sources


def _status(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("状态必须是文本")
    normalized = _STATUS_ALIASES.get(value.strip().casefold(), value.strip().casefold())
    if normalized not in _STATUSES:
        raise ValueError("状态必须是 open、in_progress 或 done")
    return normalized


def _priority(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("优先级必须是文本")
    normalized = _PRIORITY_ALIASES.get(value.strip().casefold(), value.strip().casefold())
    if normalized not in _PRIORITIES:
        raise ValueError("优先级必须是 low、medium 或 high")
    return normalized


def _text(value: str, name: str, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name}必须是文本")
    result = value.strip()
    if required and not result:
        raise ValueError(f"{name}不能为空")
    return result


def _due_date(value: str) -> str:
    result = _text(value, "截止日期")
    if result:
        if (
            len(result) != 10
            or result[4] != "-"
            or result[7] != "-"
            or not (result[:4] + result[5:7] + result[8:]).isdigit()
        ):
            raise ValueError("截止日期必须使用 YYYY-MM-DD 格式")
        try:
            date.fromisoformat(result)
        except ValueError as error:
            raise ValueError("截止日期必须使用 YYYY-MM-DD 格式") from error
    return result


def _source_ids(value: Sequence[str], source_map: Mapping[str, ActionSource]) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise TypeError("来源引用必须是来源 ID 列表")
    ids = tuple(value)
    if not ids or any(not isinstance(source_id, str) or not source_id for source_id in ids):
        raise ValueError("每条行动至少需要一个有效来源 ID")
    if len(set(ids)) != len(ids):
        raise ValueError("来源引用中不能有重复 ID")
    missing = [source_id for source_id in ids if source_id not in source_map]
    if missing:
        raise ValueError(f"研究项目中没有这些来源：{', '.join(missing)}")
    return ids


def _attach_sources(item: ActionItem, source_map: Mapping[str, ActionSource]) -> ActionItem:
    missing = [source_id for source_id in item.source_ids if source_id not in source_map]
    if missing:
        raise ValueError(f"行动引用的来源已不在研究项目中：{', '.join(missing)}")
    return replace(item, sources=tuple(source_map[source_id] for source_id in item.source_ids))


def _read_items(raw_items: Any, source_map: Mapping[str, ActionSource]) -> list[ActionItem]:
    if not isinstance(raw_items, list):
        raise TypeError("研究项目的 action_items 必须是数组")
    output = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_items, 1):
        if not isinstance(raw, dict):
            raise TypeError(f"第 {index} 条行动必须是 JSON 对象")
        action_id = _text(raw.get("id", ""), "行动 ID", required=True)
        if action_id in seen:
            raise ValueError(f"行动 ID 重复：{action_id}")
        seen.add(action_id)
        ids = _source_ids(raw.get("source_ids", []), source_map)
        output.append(
            _attach_sources(
                ActionItem(
                    id=action_id,
                    title=_text(raw.get("title", ""), "行动标题", required=True),
                    conclusion=_text(raw.get("conclusion", ""), "结论"),
                    description=_text(raw.get("description", ""), "行动说明"),
                    status=_status(raw.get("status", "open")),
                    priority=_priority(raw.get("priority", "medium")),
                    assignee=_text(raw.get("assignee", ""), "负责人"),
                    due_date=_due_date(raw.get("due_date", "")),
                    source_ids=ids,
                ),
                source_map,
            )
        )
    return output


def build_action_plan(run: Mapping[str, Any]) -> ActionPlan:
    """Build a read-only action plan from saved project data."""
    sources = _source_records(run)
    source_map = {source.id: source for source in sources}
    items = _read_items(run.get("action_items", []), source_map)
    run_id = run.get("run_id") or run.get("id") or ""
    topic = run.get("topic") or run.get("query") or run.get("question") or "未命名研究"
    return ActionPlan(str(run_id), str(topic), items, sources)


def load_action_plan(run_path: str | Path) -> ActionPlan:
    """Load action items from the project JSON and attach current source metadata."""
    return build_action_plan(_project(run_path))


def _save(path: str | Path, data: dict[str, Any]) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(data, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temporary_name, destination)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def save_action_plan(run_path: str | Path, plan: ActionPlan) -> None:
    """Save the action list while preserving all other project data."""
    data = _project(run_path)
    data["action_items"] = [
        {
            "id": item.id,
            "title": item.title,
            "conclusion": item.conclusion,
            "description": item.description,
            "status": item.status,
            "priority": item.priority,
            "assignee": item.assignee,
            "due_date": item.due_date,
            "source_ids": list(item.source_ids),
        }
        for item in plan.items
    ]
    _save(run_path, data)


def add_action_item(
    run_path: str | Path,
    title: str,
    *,
    conclusion: str = "",
    description: str = "",
    priority: str = "medium",
    assignee: str = "",
    due_date: str = "",
    source_ids: Sequence[str] = (),
) -> ActionItem:
    """Create and persist an action with at least one saved-source citation."""
    plan = load_action_plan(run_path)
    source_map = {source.id: source for source in plan.sources}
    item = ActionItem(
        id=f"act-{uuid.uuid4().hex[:10]}",
        title=_text(title, "行动标题", required=True),
        conclusion=_text(conclusion, "结论"),
        description=_text(description, "行动说明"),
        status="open",
        priority=_priority(priority),
        assignee=_text(assignee, "负责人"),
        due_date=_due_date(due_date),
        source_ids=_source_ids(source_ids, source_map),
    )
    item = _attach_sources(item, source_map)
    save_action_plan(run_path, replace(plan, items=[*plan.items, item]))
    return item


def edit_action_item(
    run_path: str | Path,
    action_id: str,
    *,
    title: str | None = None,
    conclusion: str | None = None,
    description: str | None = None,
    priority: str | None = None,
    assignee: str | None = None,
    due_date: str | None = None,
    source_ids: Sequence[str] | None = None,
) -> ActionItem:
    """Update selected fields on an existing project action."""
    plan = load_action_plan(run_path)
    source_map = {source.id: source for source in plan.sources}
    updates: dict[str, Any] = {}
    if title is not None:
        updates["title"] = _text(title, "行动标题", required=True)
    if conclusion is not None:
        updates["conclusion"] = _text(conclusion, "结论")
    if description is not None:
        updates["description"] = _text(description, "行动说明")
    if priority is not None:
        updates["priority"] = _priority(priority)
    if assignee is not None:
        updates["assignee"] = _text(assignee, "负责人")
    if due_date is not None:
        updates["due_date"] = _due_date(due_date)
    if source_ids is not None:
        updates["source_ids"] = _source_ids(source_ids, source_map)

    found = False
    items = []
    edited = None
    for item in plan.items:
        if item.id == action_id:
            item = _attach_sources(replace(item, **updates), source_map)
            edited = item
            found = True
        items.append(item)
    if not found or edited is None:
        raise ValueError(f"研究项目中没有行动：{action_id}")
    save_action_plan(run_path, replace(plan, items=items))
    return edited


def update_action_status(run_path: str | Path, action_id: str, status: str) -> ActionItem:
    """Set an action's completion state and persist it in the project."""
    normalized = _status(status)
    plan = load_action_plan(run_path)
    found = False
    items = []
    updated = None
    for item in plan.items:
        if item.id == action_id:
            item = replace(item, status=normalized)
            updated = item
            found = True
        items.append(item)
    if not found or updated is None:
        raise ValueError(f"研究项目中没有行动：{action_id}")
    save_action_plan(run_path, replace(plan, items=items))
    return updated


def filter_action_items(
    plan_or_items: ActionPlan | Sequence[ActionItem],
    status: str | None = None,
    priority: str | None = None,
) -> list[ActionItem]:
    """Filter actions by status and/or priority."""
    items = plan_or_items.items if isinstance(plan_or_items, ActionPlan) else plan_or_items
    normalized_status = _status(status) if status is not None else None
    normalized_priority = _priority(priority) if priority is not None else None
    return [
        item
        for item in items
        if (normalized_status is None or item.status == normalized_status)
        and (normalized_priority is None or item.priority == normalized_priority)
    ]


def _status_label(status: str) -> str:
    return {"open": "待办", "in_progress": "进行中", "done": "已完成"}[status]


def _priority_label(priority: str) -> str:
    return {"low": "低", "medium": "中", "high": "高"}[priority]


def _anchor(source_id: str) -> str:
    return "source-" + quote(source_id, safe="-_.")


def _markdown_url(url: str) -> str:
    return quote(url, safe=":/?#[]@!$&'()*+,;=%-._~")


def render_markdown(
    plan_or_items: ActionPlan | Sequence[ActionItem],
    status: str | None = None,
    priority: str | None = None,
) -> str:
    """Render an action plan with internal citation links and source URLs."""
    plan = plan_or_items if isinstance(plan_or_items, ActionPlan) else None
    items = filter_action_items(plan_or_items, status, priority)
    lines = [f"# 行动清单：{plan.topic}" if plan else "# 行动清单", ""]
    if status is not None or priority is not None:
        filters = []
        if status is not None:
            filters.append(f"状态：{_status_label(_status(status))}")
        if priority is not None:
            filters.append(f"优先级：{_priority_label(_priority(priority))}")
        lines.extend([f"筛选条件：{'；'.join(filters)}", ""])
    if not items:
        lines.extend(["暂无符合条件的行动项。", ""])
    for item in items:
        lines.extend([f"## {item.title}", ""])
        if item.conclusion:
            lines.append(f"- **研究结论：** {item.conclusion}")
        if item.description:
            lines.append(f"- **下一步：** {item.description}")
        lines.append(
            f"- **状态：** {_status_label(item.status)}　"
            f"**优先级：** {_priority_label(item.priority)}"
        )
        lines.append(f"- **负责人：** {item.assignee or '未指定'}")
        lines.append(f"- **截止日期：** {item.due_date or '未设置'}")
        refs = [f"[`{source.id}`](#{_anchor(source.id)})" for source in item.sources]
        lines.append(f"- **来源：** {'、'.join(refs)}")
        lines.append("")

    sources: dict[str, ActionSource] = {}
    if plan:
        sources.update({source.id: source for source in plan.sources})
    for item in items:
        sources.update({source.id: source for source in item.sources})
    if sources:
        lines.extend(["## 来源", ""])
        for source in sources.values():
            title = source.title.replace("[", "\\[").replace("]", "\\]")
            if source.url:
                citation = f"[{title}]({_markdown_url(source.url)})"
            else:
                citation = title
            lines.append(f'<a id="{_anchor(source.id)}"></a>')
            lines.append(f"- `{source.id}` {citation}")
        lines.append("")
    return "\n".join(lines)


def export_markdown(
    run_path: str | Path,
    output_path: str | Path,
    status: str | None = None,
    priority: str | None = None,
) -> Path:
    """Export a filtered action plan as Markdown."""
    plan = load_action_plan(run_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(render_markdown(plan, status, priority), encoding="utf-8")
    return destination
