"""Combine local research reports into a Markdown reading pack."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

from ..source_bookmarks import extract_markdown_bookmarks

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ATX_H1 = re.compile(r"^ {0,3}#(?!#)[ \t]+(.+?)(?:[ \t]+#+[ \t]*)?$")
_SETEXT_H1 = re.compile(r"^ {0,3}=+[ \t]*$")
_MARKDOWN_LINK_SAFE = ":/?#[]@!$&'()*+,;=%-._~"


def _report_title(markdown: str) -> str | None:
    lines = markdown.splitlines()
    fence_character = ""
    fence_length = 0
    for index, line in enumerate(lines):
        marker = _FENCE.match(line)
        if fence_character:
            if (
                marker
                and marker[1][0] == fence_character
                and len(marker[1]) >= fence_length
                and not line[marker.end() :].strip()
            ):
                fence_character = ""
                fence_length = 0
            continue
        if marker:
            fence_character = marker[1][0]
            fence_length = len(marker[1])
            continue
        heading = _ATX_H1.match(line)
        if heading and heading[1].strip():
            return heading[1].strip()
        if index + 1 < len(lines) and _SETEXT_H1.match(lines[index + 1]):
            title = line.strip()
            if title:
                return title
    return None


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def _render_sources(markdown: str) -> tuple[str, ...]:
    bookmarks = extract_markdown_bookmarks(markdown)
    return tuple(
        f"- [{_escape_label(bookmark.title)}](<{quote(bookmark.url, safe=_MARKDOWN_LINK_SAFE)}>)"
        for bookmark in bookmarks
    )


def render_reading_pack(inputs: Sequence[Path]) -> str:
    """Combine reports in order and append a grouped index of their source links."""
    if isinstance(inputs, (str, bytes)) or not isinstance(inputs, Sequence):
        raise TypeError("输入报告必须是 Path 序列")
    if not inputs:
        raise ValueError("至少需要一份输入报告")

    reports: list[tuple[str, str, tuple[str, ...]]] = []
    resolved_reports: list[tuple[Path, Path]] = []
    for path in inputs:
        if not isinstance(path, Path):
            raise TypeError("输入报告路径必须是 Path")
        if not path.exists():
            raise FileNotFoundError(f"未找到输入报告：{path}")
        if not path.is_file():
            raise ValueError(f"输入报告不是文件：{path}")
        resolved_path = path.resolve(strict=True)
        for previous_path, previous_resolved in resolved_reports:
            if resolved_path == previous_resolved or path.samefile(previous_path):
                raise ValueError(f"输入报告重复：{path} 与 {previous_path} 指向同一文件")

        markdown = path.read_text(encoding="utf-8-sig")
        title = _report_title(markdown)
        if title is None:
            raise ValueError(f"输入报告缺少一级标题：{path}")
        reports.append((title, markdown, _render_sources(markdown)))
        resolved_reports.append((path, resolved_path))

    content_parts: list[str] = []
    for index, (_, markdown, _) in enumerate(reports):
        if index:
            content_parts.append("\n\n---\n\n")
        content_parts.append(markdown)
    content = "".join(content_parts)
    if not content.endswith("\n\n"):
        content += "\n" if content.endswith("\n") else "\n\n"

    index_lines = ["# 来源链接索引"]
    for title, _, sources in reports:
        index_lines.extend(("", f"## {title}", ""))
        index_lines.extend(sources or ("- 未发现有效 HTTP(S) 来源链接。",))
    source_index = "\n".join(index_lines)
    return f"{content}{source_index}\n"


__all__ = ["render_reading_pack"]
