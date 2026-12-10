"""Markdown output for researcher-authored source timelines."""

from __future__ import annotations

import re
from urllib.parse import quote

from .core import SourceTimeline


def _markdown(value: str) -> str:
    value = re.sub(r"([\\|*_`{}\[\]<>!#])", r"\\\1", value)
    return re.sub(r"\s*\n\s*", "<br>", value)


def render_markdown(timeline: SourceTimeline) -> str:
    """Render a chronological Markdown list with source citations."""
    lines = [f"# 来源时间线：{_markdown(timeline.topic)}", ""]
    for source in timeline.sources:
        note = _markdown(source.event_note)
        title = _markdown(source.title)
        if source.url.lower().startswith(("https://", "http://", "file://")):
            url = quote(source.url, safe=":/?#[]@!$&'()*+,;=%")
            citation = f"[{title}](<{url}>)（来源 ID：{_markdown(source.id)}）"
        else:
            citation = f"{title}（来源 ID：{_markdown(source.id)}）"
        lines.append(f"## {source.event_date}")
        if note:
            lines.extend(("", note))
        lines.extend(("", f"- {citation}", ""))
    return "\n".join(lines).rstrip() + "\n"
