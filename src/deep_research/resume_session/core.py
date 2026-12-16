"""Persist resumable research projects and their question-level results."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from ..question_tree.core import add_question, create_tree, edit_question, link_evidence

SESSION_VERSION = 1


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _source_identity(source: Mapping[str, Any]) -> str:
    url = str(source.get("url") or source.get("link") or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme and parts.netloc:
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))
    return url


def _sources(project: Mapping[str, Any]) -> list[dict[str, Any]]:
    records = project.get("sources", [])
    if not isinstance(records, list) or any(not isinstance(source, Mapping) for source in records):
        raise TypeError("研究项目的 sources 必须是对象列表")
    return [dict(source) for source in records]


def _session_data(project: Mapping[str, Any]) -> dict[str, Any]:
    session = project.get("resume_session")
    if session is None:
        return {
            "version": SESSION_VERSION,
            "question_tree": None,
            "notes": [],
            "created_at": _now(),
            "updated_at": _now(),
        }
    if not isinstance(session, Mapping):
        raise TypeError("研究项目的 resume_session 必须是对象")
    if session.get("version") != SESSION_VERSION:
        raise ValueError("不支持此研究会话版本")
    tree = session.get("question_tree")
    notes = session.get("notes", [])
    if not isinstance(tree, Mapping):
        raise TypeError("研究会话必须包含 question_tree 对象")
    if not isinstance(notes, list) or any(not isinstance(note, Mapping) for note in notes):
        raise TypeError("研究会话的 notes 必须是对象列表")
    normalized = deepcopy(dict(session))
    normalized.update(
        version=SESSION_VERSION,
        question_tree=deepcopy(dict(tree)),
        notes=deepcopy(notes),
    )
    normalized.setdefault("created_at", _now())
    normalized.setdefault("updated_at", normalized["created_at"])
    return normalized


def create_session(topic: str, questions: Sequence[str]) -> dict[str, Any]:
    """Create a project whose question tree can be filled in across CLI runs."""
    topic = topic.strip()
    if not topic:
        raise ValueError("研究主题不能为空")
    if isinstance(questions, (str, bytes)) or not isinstance(questions, Sequence):
        raise TypeError("研究问题必须是文本列表")

    tree = create_tree(topic, {"sources": []})
    for question in questions:
        if not isinstance(question, str):
            raise TypeError("每个研究问题都必须是文本")
        tree = add_question(tree, question)

    created = _now()
    return {
        "question": topic,
        "topic": topic,
        "sources": [],
        "resume_session": {
            "version": SESSION_VERSION,
            "question_tree": tree,
            "notes": [],
            "created_at": created,
            "updated_at": created,
        },
    }


def _attach_project_sources(project: dict[str, Any]) -> None:
    session = _session_data(project)
    tree = session["question_tree"]
    by_id = {source.get("id"): source for source in tree.get("sources", []) if source.get("id")}
    for source in _sources(project):
        source_id = source.get("id")
        if isinstance(source_id, str) and source_id and source_id not in by_id:
            tree.setdefault("sources", []).append(
                {"id": source_id, "title": str(source.get("title") or source_id), "url": str(source.get("url") or "")}
            )
            by_id[source_id] = source
    session["question_tree"] = tree
    project["resume_session"] = session


def load_session(path: str | Path) -> dict[str, Any]:
    """Load a resumable project, upgrading a regular saved run in memory."""
    with Path(path).open(encoding="utf-8") as saved_file:
        project = json.load(saved_file)
    if not isinstance(project, dict) or not isinstance(project.get("sources", []), list):
        raise TypeError("研究项目必须是包含 sources 列表的 JSON 对象")

    topic = project.get("question") or project.get("topic") or project.get("query")
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("研究项目缺少问题或主题")
    project.setdefault("question", topic)
    project.setdefault("topic", topic)

    raw_session = project.get("resume_session")
    if raw_session is None:
        tree = create_tree(topic, project)
        project["resume_session"] = {
            "version": SESSION_VERSION,
            "question_tree": tree,
            "notes": [],
            "created_at": _now(),
            "updated_at": _now(),
        }
    else:
        session = _session_data(project)
        project["resume_session"] = session
    _attach_project_sources(project)
    return project


def save_session(path: str | Path, project: Mapping[str, Any]) -> None:
    """Atomically save session state in the same JSON project used by reports."""
    if not isinstance(project, Mapping):
        raise TypeError("研究项目必须是 JSON 对象")
    data = deepcopy(dict(project))
    _attach_project_sources(data)
    session = data["resume_session"]
    session["updated_at"] = _now()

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


def _question_order(tree: Mapping[str, Any]) -> list[dict[str, Any]]:
    questions = tree.get("questions", [])
    children: dict[str | None, list[dict[str, Any]]] = {}
    for question in questions:
        if isinstance(question, Mapping):
            children.setdefault(question.get("parent_id"), []).append(dict(question))
    for group in children.values():
        group.sort(key=lambda question: (question.get("position", 0), question.get("id", "")))

    ordered: list[dict[str, Any]] = []

    def visit(parent_id: str | None, ancestors: frozenset[str]) -> None:
        for question in children.get(parent_id, []):
            question_id = question.get("id")
            if isinstance(question_id, str) and question_id in ancestors:
                continue
            ordered.append(question)
            next_ancestors = ancestors | ({question_id} if isinstance(question_id, str) else set())
            visit(question_id, frozenset(next_ancestors))

    visit(None, frozenset())
    return ordered


def next_question(project: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return the next unanswered question in its saved tree order."""
    session = _session_data(project)
    for question in _question_order(session["question_tree"]):
        if question.get("status", "todo") != "answered":
            return question
    return None


def session_summary(project: Mapping[str, Any]) -> dict[str, Any]:
    """Return question, source, note, and next-step counts for a user-facing summary."""
    session = _session_data(project)
    questions = _question_order(session["question_tree"])
    counts = {"todo": 0, "in_progress": 0, "answered": 0}
    for question in questions:
        status = question.get("status", "todo")
        if status not in counts:
            status = "todo"
        counts[status] += 1
    following = next_question(project)
    return {
        "total": len(questions),
        **counts,
        "sources": len(_sources(project)),
        "notes": len(session["notes"]),
        "next_question": following,
    }


def set_question_status(
    project: Mapping[str, Any], question_id: str, status: str
) -> dict[str, Any]:
    """Return a project with one question status changed."""
    updated = deepcopy(dict(project))
    session = _session_data(updated)
    session["question_tree"] = edit_question(session["question_tree"], question_id, status=status)
    updated["resume_session"] = session
    return updated


def reset_question(project: Mapping[str, Any], question_id: str) -> dict[str, Any]:
    """Mark a question pending again while retaining previous notes and sources."""
    return set_question_status(project, question_id, "todo")


def record_result(
    project: Mapping[str, Any],
    question_id: str,
    note: str,
    sources: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Add a question result, attach its sources, and retain a dated note entry."""
    if not isinstance(note, str) or not note.strip():
        raise ValueError("阶段性笔记不能为空")
    if isinstance(sources, (str, bytes)) or not isinstance(sources, Sequence):
        raise TypeError("来源必须是对象列表")

    updated = deepcopy(dict(project))
    session = _session_data(updated)
    tree = session["question_tree"]
    question = next(
        (item for item in tree.get("questions", []) if item.get("id") == question_id), None
    )
    if question is None:
        raise ValueError(f"研究项目中没有问题 ID {question_id!r}")

    project_sources = _sources(updated)
    by_identity = {_source_identity(source): source for source in project_sources if _source_identity(source)}
    by_id = {str(source.get("id")): source for source in project_sources if source.get("id")}
    added_sources: list[dict[str, Any]] = []
    used_ids = set(by_id)
    note_source_ids: list[str] = []
    linked_source_ids = {
        str(evidence.get("source_id"))
        for evidence in question.get("evidence", [])
        if isinstance(evidence, Mapping) and evidence.get("source_id")
    }
    for raw in sources:
        if not isinstance(raw, Mapping):
            raise TypeError("每条来源都必须是对象")
        source = deepcopy(dict(raw))
        identity = _source_identity(source)
        existing = by_identity.get(identity) if identity else None
        source_id = str(source.get("id") or "").strip()
        if existing is None and source_id:
            existing = by_id.get(source_id)
        if existing is not None:
            source_id = str(existing.get("id") or "")
            source = existing
        else:
            if not source_id:
                source_id = f"source-{len(project_sources) + 1}"
            base_id = source_id
            suffix = 2
            while source_id in used_ids:
                source_id = f"{base_id}-{suffix}"
                suffix += 1
            source["id"] = source_id
            source.setdefault("title", source_id)
            source.setdefault("url", "")
            source.setdefault("text", "")
            project_sources.append(source)
            added_sources.append(source)
            used_ids.add(source_id)
            by_id[source_id] = source
            if identity:
                by_identity[identity] = source

        if source_id not in note_source_ids:
            note_source_ids.append(source_id)
        tree_sources = {item.get("id") for item in tree.get("sources", []) if isinstance(item, Mapping)}
        if source_id not in tree_sources:
            tree.setdefault("sources", []).append(
                {
                    "id": source_id,
                    "title": str(source.get("title") or source_id),
                    "url": str(source.get("url") or ""),
                }
            )
        if source_id in linked_source_ids:
            continue
        summary = str(source.get("summary") or source.get("quote") or note.strip())
        source_text = source.get("text")
        try:
            tree = link_evidence(
                tree,
                question_id,
                source_id,
                summary,
                quote=source.get("quote") if isinstance(source.get("quote"), str) and source.get("quote") else None,
                source_text=source_text if isinstance(source_text, str) else None,
            )
        except ValueError as error:
            # A fetched excerpt may not be an exact substring of a normalized source body.
            if "quoted passage is not present" not in str(error):
                raise
            tree = link_evidence(tree, question_id, source_id, summary)
        linked_source_ids.add(source_id)

    note_entry = {
        "question_id": question_id,
        "text": note.strip(),
        "saved_at": _now(),
        "source_ids": note_source_ids,
        "is_addition": True,
    }
    session["question_tree"] = edit_question(tree, question_id, status="answered")
    session.setdefault("notes", []).append(note_entry)
    updated["sources"] = project_sources
    updated["resume_session"] = session
    return updated

