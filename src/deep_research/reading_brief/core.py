"""Compose Markdown reading briefs from locally saved research runs."""

from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path
from typing import Any

from ..saved_runs import load_saved_run


def _project_topic(run: dict[str, Any]) -> str:
    for key in ("topic", "question", "query"):
        value = run.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "未分类"


def _source_topics(source: dict[str, Any], fallback: str) -> list[str]:
    topics = source.get("topics")
    if topics is None:
        return [fallback]
    if not isinstance(topics, list) or any(not isinstance(topic, str) for topic in topics):
        raise ValueError(f"来源 {source['id']} 的 topics 必须是字符串数组")
    cleaned = list(dict.fromkeys(topic.strip() for topic in topics if topic.strip()))
    return cleaned or [fallback]


def compose_reading_brief(
    run_path: str | Path, topics: list[str] | None = None
) -> dict[str, Any]:
    """Group saved sources by their topics, optionally selecting exact topic names."""
    path = Path(run_path)
    run = load_saved_run(path)
    original = json.loads(path.read_text(encoding="utf-8"))
    fallback_topic = _project_topic(run)
    requested_topics = {topic.strip().casefold() for topic in topics or [] if topic.strip()}

    groups: OrderedDict[str, list[dict[str, str]]] = OrderedDict()
    for original_source, source in zip(original["sources"], run["sources"], strict=True):
        source_topics = _source_topics(original_source, fallback_topic)
        summary = original_source.get("summary")
        if summary is None or summary == "":
            summary = source["text"]
        if not isinstance(summary, str):
            raise TypeError(f"来源 {source['id']} 的 summary 必须是字符串")
        entry = {
            "title": source["title"],
            "summary": summary.strip() or "暂无摘要",
            "url": source["url"],
        }
        for topic in source_topics:
            if requested_topics and topic.casefold() not in requested_topics:
                continue
            groups.setdefault(topic, []).append(entry)

    if requested_topics:
        available = {topic.casefold() for topic in groups}
        missing = [topic for topic in topics or [] if topic.strip().casefold() not in available]
        if missing:
            all_topics = []
            for source in original["sources"]:
                for topic in _source_topics(source, fallback_topic):
                    if topic not in all_topics:
                        all_topics.append(topic)
            raise ValueError(
                f"未找到主题 {', '.join(missing)}。可用主题：{'、'.join(all_topics) or '无'}"
            )

    return {
        "title": _project_topic(run),
        "groups": [{"topic": topic, "sources": sources} for topic, sources in groups.items()],
    }


def render_markdown(brief: dict[str, Any]) -> str:
    """Render a composed reading brief as Markdown with the original source URLs."""
    lines = ["# 阅读简报", "", f"研究项目：{brief['title']}", ""]
    if not brief["groups"]:
        lines.extend(["暂无来源。", ""])
        return "\n".join(lines)

    for group in brief["groups"]:
        lines.extend([f"## {group['topic']}", ""])
        for source in group["sources"]:
            title = " ".join(source["title"].splitlines()).strip()
            lines.extend(
                [
                    f"### {title}",
                    "",
                    f"摘要：{source['summary']}",
                    "",
                    f"原始链接：<{source['url']}>",
                    "",
                ]
            )
    return "\n".join(lines)
