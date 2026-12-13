"""Render a standalone reading list with locations in the original report."""

import re
from html import escape

from ..citation_check.core import _MARKDOWN_LINK, _valid_url
from .core import CitationEntry


def _text(value: str) -> str:
    label = _MARKDOWN_LINK.sub(r"\1", value)
    return escape(" ".join(label.splitlines()), quote=False)


def render_markdown(entries: tuple[CitationEntry, ...], report_name: str) -> str:
    count = sum(len(entry.occurrences) for entry in entries)
    lines = [
        "# 引用阅读清单",
        "",
        f"报告：`{report_name}` · 共 {count} 处引用，合并为 {len(entries)} 条。",
        "",
    ]
    if not entries:
        lines.extend(("报告正文中未找到编号引用。", ""))
    for entry in entries:
        title = _text(entry.title) or "待核对"
        numbers = " ".join(dict.fromkeys(f"[{item.number}]" for item in entry.occurrences))
        lines.extend((f"## {numbers} {title}", ""))
        if _valid_url(entry.url) and not re.search(r"[\s<>]", entry.url):
            lines.append(f"[打开来源](<{entry.url}>)")
        elif entry.title:
            lines.append("未提供可用的来源链接。")
        else:
            lines.append("未找到对应来源。")
        lines.append("")
        for item in entry.occurrences:
            lines.append(
                f"- **{_text(item.chapter)}** · 第 {item.line} 行，第 {item.column} 列："
                f"{_text(item.context)}"
            )
        lines.append("")
    return "\n".join(lines)
