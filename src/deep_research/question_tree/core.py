"""Create, edit, and render a question tree for a saved research run."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

TREE_VERSION = 1
QUESTION_STATUSES = frozenset({"todo", "in_progress", "answered"})
_STATUS_LABELS = {
    "todo": "待查",
    "in_progress": "进行中",
    "answered": "已回答",
}
_TEXT_FIELDS = ("text", "quote", "content", "body", "excerpt", "snippet", "summary")


def _nonempty_text(value: Any, description: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{description} must be a string")
    result = value.strip()
    if not result:
        raise ValueError(f"{description} must not be empty")
    return result


def _source_records(saved_run: Mapping[str, Any]) -> list[dict[str, str]]:
    if not isinstance(saved_run, Mapping):
        raise TypeError("saved research run must be a JSON object")
    raw_sources = next(
        (saved_run[name] for name in ("sources", "documents", "results") if name in saved_run),
        None,
    )
    if not isinstance(raw_sources, list):
        raise TypeError("saved research run must contain a sources array")

    sources: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for index, record in enumerate(raw_sources, 1):
        if not isinstance(record, Mapping):
            raise TypeError(f"source {index} must be a JSON object")
        source_id = str(record.get("id") or record.get("source_id") or f"source-{index}").strip()
        if not source_id:
            raise ValueError(f"source {index} must have a non-empty id")
        if source_id in seen_ids:
            raise ValueError(f"source IDs must be unique within a saved run: {source_id}")
        seen_ids.add(source_id)
        source_text = ""
        for field in _TEXT_FIELDS:
            value = record.get(field)
            if isinstance(value, str) and value.strip():
                source_text = value
                break
            if isinstance(value, list):
                parts = []
                for item in value:
                    if isinstance(item, str):
                        part = item
                    elif isinstance(item, Mapping):
                        part = str(item.get("text") or item.get("quote") or "")
                    else:
                        part = ""
                    if part.strip():
                        parts.append(part.strip())
                source_text = "\n".join(parts)
                if source_text:
                    break
        sources.append(
            {
                "id": source_id,
                "title": str(record.get("title") or record.get("name") or source_id).strip(),
                "url": str(record.get("url") or record.get("link") or "").strip(),
                "text": source_text,
            }
        )
    return sources


def source_text_for(saved_run: Mapping[str, Any], source_id: str) -> str:
    """Return a saved source's text for exact quote validation and line references."""
    for source in _source_records(saved_run):
        if source["id"] == source_id:
            return source["text"]
    raise ValueError(f"saved research run has no source with id {source_id!r}")


def create_tree(topic: str, saved_run: Mapping[str, Any]) -> dict[str, Any]:
    """Create a question tree linked to the sources in an existing saved run."""
    topic = _nonempty_text(topic, "topic")
    sources = _source_records(saved_run)
    return {
        "version": TREE_VERSION,
        "topic": topic,
        "sources": [
            {"id": source["id"], "title": source["title"], "url": source["url"]}
            for source in sources
        ],
        "questions": [],
    }


def _find_question(tree: Mapping[str, Any], question_id: str) -> dict[str, Any]:
    for question in tree.get("questions", []):
        if question.get("id") == question_id:
            return question
    raise ValueError(f"question tree has no question with id {question_id!r}")


def _question_depth(tree: Mapping[str, Any], parent_id: str | None) -> int:
    if parent_id is None:
        return 0
    parent = _find_question(tree, parent_id)
    depth = 1
    seen = {parent_id}
    while parent.get("parent_id") is not None:
        parent_id = parent["parent_id"]
        if parent_id in seen:
            raise ValueError("question tree contains a parent cycle")
        seen.add(parent_id)
        parent = _find_question(tree, parent_id)
        depth += 1
    return depth


def _next_question_id(tree: Mapping[str, Any]) -> str:
    used = {str(question.get("id")) for question in tree.get("questions", [])}
    index = 1
    while f"q{index}" in used:
        index += 1
    return f"q{index}"


def add_question(
    tree: Mapping[str, Any], text: str, *, parent_id: str | None = None
) -> dict[str, Any]:
    """Return an updated tree with a question appended among its siblings."""
    question_text = _nonempty_text(text, "question text")
    updated = deepcopy(dict(tree))
    if parent_id is not None:
        _question_depth(updated, parent_id)
    siblings = [q for q in updated.get("questions", []) if q.get("parent_id") == parent_id]
    question_id = _next_question_id(updated)
    updated.setdefault("questions", []).append(
        {
            "id": question_id,
            "text": question_text,
            "parent_id": parent_id,
            "position": len(siblings) + 1,
            "status": "todo",
            "evidence": [],
        }
    )
    return updated


def edit_question(
    tree: Mapping[str, Any],
    question_id: str,
    *,
    text: str | None = None,
    status: str | None = None,
    parent_id: str | None = None,
    move_to_root: bool = False,
) -> dict[str, Any]:
    """Return an edited tree, optionally changing text, status, or parent."""
    if text is not None:
        text = _nonempty_text(text, "question text")
    if status is not None and status not in QUESTION_STATUSES:
        raise ValueError(f"invalid status {status!r}; expected one of {', '.join(sorted(QUESTION_STATUSES))}")

    updated = deepcopy(dict(tree))
    question = _find_question(updated, question_id)
    if parent_id is not None or move_to_root:
        target_parent = None if move_to_root else parent_id
        if target_parent == question_id:
            raise ValueError("a question cannot be its own parent")
        if target_parent is not None:
            _question_depth(updated, target_parent)
        if target_parent is not None and _is_descendant(updated, target_parent, question_id):
            raise ValueError("a question cannot be moved under one of its descendants")
        question["parent_id"] = target_parent
        _normalize_sibling_positions(updated)
    if text is not None:
        question["text"] = text
    if status is not None:
        question["status"] = status
    return updated


def _is_descendant(tree: Mapping[str, Any], candidate_id: str, ancestor_id: str) -> bool:
    candidate = _find_question(tree, candidate_id)
    while candidate.get("parent_id") is not None:
        parent_id = candidate["parent_id"]
        if parent_id == ancestor_id:
            return True
        candidate = _find_question(tree, parent_id)
    return False


def _normalize_sibling_positions(tree: dict[str, Any]) -> None:
    parents = {question.get("parent_id") for question in tree.get("questions", [])}
    for parent_id in parents:
        siblings = sorted(
            (q for q in tree["questions"] if q.get("parent_id") == parent_id),
            key=lambda q: (q.get("position", 0), q.get("id", "")),
        )
        for position, question in enumerate(siblings, 1):
            question["position"] = position


def reorder_question(
    tree: Mapping[str, Any],
    question_id: str,
    position: int,
    *,
    parent_id: str | None = None,
    move_to_root: bool = False,
) -> dict[str, Any]:
    """Move a question to a one-based sibling position, optionally reparenting it."""
    if not isinstance(position, int) or isinstance(position, bool) or position < 1:
        raise ValueError("position must be a positive one-based integer")
    updated = deepcopy(dict(tree))
    question = _find_question(updated, question_id)
    if move_to_root:
        target_parent = None
    elif parent_id is None:
        target_parent = question.get("parent_id")
    else:
        target_parent = parent_id
    if target_parent == question_id:
        raise ValueError("a question cannot be its own parent")
    if target_parent is not None:
        _question_depth(updated, target_parent)
        if _is_descendant(updated, target_parent, question_id):
            raise ValueError("a question cannot be moved under one of its descendants")

    old_parent = question.get("parent_id")
    question["parent_id"] = target_parent
    siblings = sorted(
        (q for q in updated["questions"] if q.get("parent_id") == target_parent and q is not question),
        key=lambda q: (q.get("position", 0), q.get("id", "")),
    )
    siblings.insert(min(position - 1, len(siblings)), question)
    for sibling_position, sibling in enumerate(siblings, 1):
        sibling["position"] = sibling_position
    if old_parent != target_parent:
        old_siblings = sorted(
            (q for q in updated["questions"] if q.get("parent_id") == old_parent),
            key=lambda q: (q.get("position", 0), q.get("id", "")),
        )
        for sibling_position, sibling in enumerate(old_siblings, 1):
            sibling["position"] = sibling_position
    return updated


def link_evidence(
    tree: Mapping[str, Any],
    question_id: str,
    source_id: str,
    summary: str,
    *,
    quote: str | None = None,
    source_text: str | None = None,
) -> dict[str, Any]:
    """Link a source and summary to a question, with an optional exact text locator."""
    summary = _nonempty_text(summary, "evidence summary")
    updated = deepcopy(dict(tree))
    question = _find_question(updated, question_id)
    source = next((item for item in updated.get("sources", []) if item.get("id") == source_id), None)
    if source is None:
        raise ValueError(f"question tree has no source with id {source_id!r}")

    evidence: dict[str, Any] = {
        "source_id": source_id,
        "summary": summary,
    }
    if quote is not None:
        quote = _nonempty_text(quote, "evidence quote")
        if not isinstance(source_text, str):
            raise TypeError("source_text is required when adding an exact quote")
        start = source_text.find(quote)
        if start < 0:
            raise ValueError(f"quoted passage is not present in source {source_id!r}")
        end = start + len(quote)
        evidence.update(
            {
                "quote": quote,
                "reference": {
                    "start": start,
                    "end": end,
                    "line_start": source_text.count("\n", 0, start) + 1,
                    "line_end": source_text.count("\n", 0, end - 1) + 1,
                },
            }
        )
    question.setdefault("evidence", []).append(evidence)
    return updated


def progress_summary(tree: Mapping[str, Any]) -> dict[str, int]:
    """Count questions by status, including nested questions."""
    counts = {"total": 0, **{status: 0 for status in sorted(QUESTION_STATUSES)}}
    for question in tree.get("questions", []):
        counts["total"] += 1
        status = question.get("status", "todo")
        if status in QUESTION_STATUSES:
            counts[status] += 1
    return counts


def _escape_markdown(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]#+.!|>])", r"\\\1", value)


def _source_link(source: Mapping[str, Any]) -> str:
    title = _escape_markdown(str(source.get("title") or source.get("id") or "来源"))
    source_id = _escape_markdown(str(source.get("id", "")))
    url = str(source.get("url") or "").strip()
    if url and urlsplit(url).scheme.lower() in {"http", "https", "file"}:
        safe_url = quote(url, safe=":/?#[]@!$&'*,;=%-._~")
        return f"[{title}](<{safe_url}>)（来源 ID：`{source_id}`）"
    return f"{title}（来源 ID：`{source_id}`）"


def render_markdown(tree: Mapping[str, Any]) -> str:
    """Render a nested research outline with statuses and linked evidence."""
    source_by_id = {source["id"]: source for source in tree.get("sources", [])}
    questions = tree.get("questions", [])
    children: dict[str | None, list[dict[str, Any]]] = {}
    for question in questions:
        children.setdefault(question.get("parent_id"), []).append(question)
    for group in children.values():
        group.sort(key=lambda question: (question.get("position", 0), question.get("id", "")))

    lines = [f"# {_escape_markdown(str(tree.get('topic', '研究提纲')))}", ""]

    def render_children(parent_id: str | None, prefix: str, depth: int) -> None:
        for index, question in enumerate(children.get(parent_id, []), 1):
            number = f"{prefix}.{index}" if prefix else str(index)
            status = _STATUS_LABELS.get(question.get("status", "todo"), "待查")
            heading = min(depth + 2, 6)
            lines.extend(
                [
                    f"{'#' * heading} {number} {_escape_markdown(str(question['text']))}",
                    "",
                    f"状态：**{status}**",
                    "",
                ]
            )
            evidence_items = question.get("evidence", [])
            if not evidence_items:
                lines.extend(["证据：待补充", ""])
            else:
                for evidence in evidence_items:
                    source = source_by_id.get(evidence.get("source_id"))
                    if source is None:
                        continue
                    lines.append(f"证据摘要：{_escape_markdown(str(evidence.get('summary', '')))}")
                    reference = evidence.get("reference")
                    if reference:
                        lines.append(
                            f"出处：{_source_link(source)}，第 {reference['line_start']}–{reference['line_end']} 行，"
                            f"字符偏移 [{reference['start']}, {reference['end']})。"
                        )
                    else:
                        lines.append(f"出处：{_source_link(source)}。")
                    if evidence.get("quote"):
                        lines.extend(["", *[f"> {part}" if part else ">" for part in evidence["quote"].split("\n")]])
                    lines.append("")
            render_children(question["id"], number, depth + 1)

    render_children(None, "", 0)
    if not questions:
        lines.extend(["尚未添加研究问题。", ""])
    return "\n".join(lines).rstrip() + "\n"


def save_tree(path: str | Path, tree: Mapping[str, Any]) -> None:
    """Save a question tree atomically as UTF-8 JSON."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(tree, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temporary_name, destination)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def load_tree(path: str | Path) -> dict[str, Any]:
    """Load a saved question tree and check its top-level schema."""
    with Path(path).open(encoding="utf-8") as saved_file:
        tree = json.load(saved_file)
    if not isinstance(tree, dict):
        raise TypeError("question tree must be a JSON object")
    if tree.get("version") != TREE_VERSION:
        raise ValueError("unsupported question tree version")
    if not isinstance(tree.get("topic"), str):
        raise TypeError("question tree topic must be a string")
    if not isinstance(tree.get("sources"), list) or not isinstance(tree.get("questions"), list):
        raise TypeError("question tree must contain sources and questions arrays")
    return tree
