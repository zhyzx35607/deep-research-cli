"""Persist research topics and compare later source collections with their baseline."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PARAMETERS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _slug(value: str) -> str:
    slug = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "topic"


def _topic_path(directory: str | Path, topic_id: str) -> Path:
    if not topic_id or not re.fullmatch(r"[\w-]+", topic_id, flags=re.UNICODE):
        raise ValueError("主题 ID 只能包含字母、数字、下划线和连字符")
    return Path(directory) / f"{topic_id}.json"


def normalize_source_url(url: str) -> str:
    """Normalize a source link enough to ignore fragments and common tracking tags."""
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError(f"来源必须是有效的 HTTP 或 HTTPS 链接：{url}")
    host = parts.hostname.lower().rstrip(".").removeprefix("www.")
    port = parts.port
    netloc = (
        host
        if port is None
        or (parts.scheme.lower(), port)
        in {
            ("http", 80),
            ("https", 443),
        }
        else f"{host}:{port}"
    )
    path = parts.path or "/"
    if path != "/":
        path = path.rstrip("/") or "/"
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in _TRACKING_PARAMETERS
    ]
    query.sort()
    return urlunsplit((parts.scheme.lower(), netloc, path, urlencode(query), ""))


def _source_date(source: dict[str, Any]) -> str:
    for field in ("source_date", "publication_date", "published_at", "published", "date"):
        value = source.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _normalize_source(source: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(source, dict):
        raise TypeError(f"来源 {index} 必须是 JSON 对象")
    title = source.get("title") or source.get("name")
    url = source.get("url") or source.get("link")
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"来源 {index} 缺少标题")
    if not isinstance(url, str) or not url.strip():
        raise ValueError(f"来源 {index} 缺少原文链接")
    record: dict[str, Any] = {
        "id": str(source.get("id") or source.get("source_id") or f"source-{index}"),
        "title": title.strip(),
        "url": url.strip(),
        "identity_url": normalize_source_url(url),
        "text": str(source.get("text") or source.get("content") or ""),
        "quote": str(source.get("quote") or source.get("snippet") or ""),
        "source_date": _source_date(source),
        "publication_date": _source_date(source),
    }
    if source.get("snippet") and not record["quote"]:
        record["quote"] = str(source["snippet"])
    for field in ("source_date", "published_at", "published", "date"):
        value = source.get(field)
        if isinstance(value, str) and value.strip():
            record[field] = value.strip()
    return record


def _normalize_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    used_ids: set[str] = set()
    for index, raw in enumerate(sources, start=1):
        source = _normalize_source(raw, index)
        if source["identity_url"] in seen_urls:
            continue
        seen_urls.add(source["identity_url"])
        original_id = source["id"] or f"source-{index}"
        source_id = original_id
        suffix = 2
        while source_id in used_ids:
            source_id = f"{original_id}-{suffix}"
            suffix += 1
        source["id"] = source_id
        used_ids.add(source_id)
        normalized.append(source)
    return normalized


def _read_topic(path: Path) -> dict[str, Any]:
    try:
        topic = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"主题文件格式错误：{path}") from error
    if not isinstance(topic, dict) or not isinstance(topic.get("sources"), list):
        raise TypeError(f"主题文件缺少来源列表：{path}")
    return topic


def _write_topic(path: Path, topic: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(topic, ensure_ascii=False, indent=2) + "\n"
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = temporary_file.name
            temporary_file.write(payload)
        os.replace(temporary_path, path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def _validate_date_range(since: str | None, until: str | None) -> None:
    start = date.fromisoformat(since) if since else None
    end = date.fromisoformat(until) if until else None
    if start and end and start > end:
        raise ValueError("来源日期起点不能晚于终点")


def create_topic(
    directory: str | Path,
    name: str,
    question: str,
    sources: list[dict[str, Any]],
    *,
    since: str | None = None,
    until: str | None = None,
    topic_id: str | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Save an existing research result as the initial source baseline for a topic."""
    name = name.strip()
    question = question.strip()
    if not name or not question:
        raise ValueError("主题名称和追踪问题不能为空")
    _validate_date_range(since, until)
    identifier = topic_id or _slug(name)
    path = _topic_path(directory, identifier)
    if path.exists():
        raise ValueError(f"主题 {identifier!r} 已存在")
    normalized_sources = _normalize_sources(sources)
    if not normalized_sources:
        raise ValueError("主题至少需要一个来源")
    timestamp = _now()
    topic = {
        "schema_version": 1,
        "id": identifier,
        "name": name,
        "question": question,
        "since": since,
        "until": until,
        "created_at": timestamp,
        "updated_at": timestamp,
        "last_checked_at": timestamp,
        "source_run_id": run_id,
        "sources": normalized_sources,
        "updates": [],
    }
    _write_topic(path, topic)
    return topic


def list_topics(directory: str | Path) -> list[dict[str, Any]]:
    """Load all topic records in stable name order."""
    topic_dir = Path(directory)
    if not topic_dir.is_dir():
        return []
    topics = [_read_topic(path) for path in sorted(topic_dir.glob("*.json")) if path.is_file()]
    return sorted(topics, key=lambda topic: (str(topic.get("name", "")).casefold(), topic["id"]))


def load_topic(directory: str | Path, topic_id: str) -> dict[str, Any]:
    """Load one topic by its ID."""
    path = _topic_path(directory, topic_id)
    if not path.is_file():
        raise ValueError(f"未找到主题：{topic_id}")
    topic = _read_topic(path)
    if topic.get("id") != topic_id:
        raise ValueError(f"主题文件 ID 不匹配：{topic_id}")
    return topic


def compare_sources(
    topic: dict[str, Any], sources: list[dict[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    """Partition a fetched source batch into known sources and newly discovered sources."""
    known = {
        source.get("identity_url") or normalize_source_url(str(source.get("url", "")))
        for source in topic.get("sources", [])
    }
    new_sources: list[dict[str, Any]] = []
    duplicate_sources: list[dict[str, Any]] = []
    seen_in_batch: set[str] = set()
    for index, raw in enumerate(sources, start=1):
        source = _normalize_source(raw, index)
        key = source["identity_url"]
        if key in known or key in seen_in_batch:
            duplicate_sources.append(source)
        else:
            new_sources.append(source)
            seen_in_batch.add(key)
    return {"new_sources": new_sources, "duplicate_sources": duplicate_sources}


def update_topic(
    directory: str | Path,
    topic_id: str,
    sources: list[dict[str, Any]],
    *,
    checked_at: str | None = None,
    since: str | None = None,
    until: str | None = None,
    question: str | None = None,
    findings: str | None = None,
    watch: str | None = None,
    briefing_path: str | None = None,
) -> dict[str, Any]:
    """Compare a fresh search batch, append new sources, and save the check record."""
    topic = load_topic(directory, topic_id)
    effective_since = since if since is not None else topic.get("since")
    effective_until = until if until is not None else topic.get("until")
    _validate_date_range(effective_since, effective_until)
    comparison = compare_sources(topic, sources)
    timestamp = checked_at or _now()
    used_ids = {str(source.get("id", "")) for source in topic["sources"]}
    for source in comparison["new_sources"]:
        original_id = str(source.get("id") or "source")
        source_id = original_id
        suffix = 2
        while source_id in used_ids:
            source_id = f"{original_id}-{suffix}"
            suffix += 1
        source["id"] = source_id
        used_ids.add(source_id)
        topic["sources"].append(source)
    topic["since"] = effective_since or None
    topic["until"] = effective_until or None
    if question is not None:
        if not question.strip():
            raise ValueError("追踪问题不能为空")
        topic["question"] = question.strip()
    topic["last_checked_at"] = timestamp
    topic["updated_at"] = timestamp
    update = {
        "checked_at": timestamp,
        "since": topic.get("since"),
        "until": topic.get("until"),
        "new_source_ids": [source["id"] for source in comparison["new_sources"]],
        "duplicate_count": len(comparison["duplicate_sources"]),
        "findings": findings or "",
        "watch": watch or "",
        "briefing_path": briefing_path or "",
    }
    topic.setdefault("updates", []).append(update)
    _write_topic(_topic_path(directory, topic_id), topic)
    return {"topic": topic, **comparison, "update": update}
