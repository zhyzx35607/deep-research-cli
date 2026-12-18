"""Build an offline matrix of Markdown report sections and their citations."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ..citation_check.core import (
    _FENCE,
    _HEADING,
    _MARKDOWN_REFERENCE_DEFINITION,
    _REFERENCE_HEADINGS,
    _SETEXT_HEADING,
    _heading_name,
    _report_references_and_uses,
)

_CONTENTS_HEADINGS = {"contents", "table of contents", "目录", "目次"}
_REFERENCE_SECTION_HEADINGS = _REFERENCE_HEADINGS | {
    "reference",
    "reference list",
    "citation",
    "citations",
    "文献列表",
}
_ANCHOR_LINE = re.compile(
    r"^\s*<a\s+[^>]*\bid=[\"'][^\"']+[\"'][^>]*>\s*</a>\s*$",
    re.IGNORECASE,
)
_LIST_ITEM = re.compile(r"^\s*(?:[-+*]\s+|\d+[.)、]\s+)")


@dataclass(frozen=True)
class _Report:
    path: Path
    sections: dict[str, tuple[str, ...]]
    section_uses: dict[str, tuple[str, ...]]
    references: dict[str, tuple[str, ...]]


def _heading_map(lines: list[str]) -> tuple[dict[int, tuple[int, str]], set[int]]:
    headings: dict[int, tuple[int, str]] = {}
    underline_lines: set[int] = set()
    fence = ""
    for index, line in enumerate(lines):
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        heading = _HEADING.match(line)
        if heading:
            headings[index] = (len(heading[1]), heading[2].strip().strip("# "))
            continue
        if index + 1 < len(lines) and _SETEXT_HEADING.match(lines[index + 1]):
            underline = _SETEXT_HEADING.match(lines[index + 1])
            if underline:
                headings[index] = (1 if underline[1].startswith("=") else 2, line.strip())
                underline_lines.add(index + 1)
    return headings, underline_lines


def _primary_heading_level(headings: list[tuple[int, str]]) -> int | None:
    if not headings:
        return None
    levels = [level for level, _ in headings]
    minimum = min(levels)
    if minimum == 1 and levels.count(1) == 1 and 2 in levels:
        return 2
    return minimum


def _parse_sections(text: str) -> tuple[dict[str, tuple[str, ...]], dict[int, str]]:
    lines = text.splitlines()
    heading_map, underline_lines = _heading_map(lines)
    headings = list(heading_map.values())
    primary_level = _primary_heading_level(headings)
    sections: dict[str, list[str]] = {}
    current_section = "未分节"
    base_section = current_section
    nested_sections: dict[int, str] = {}
    current_paragraph: list[str] = []
    line_sections: dict[int, str] = {}
    skip_level = 0
    fence = ""

    def ensure_section(name: str) -> None:
        sections.setdefault(name, [])

    def flush() -> None:
        if current_paragraph:
            paragraph = "\n".join(current_paragraph).strip()
            if paragraph:
                ensure_section(current_section)
                sections[current_section].append(paragraph)
            current_paragraph.clear()

    for index, line in enumerate(lines):
        if index in underline_lines:
            continue
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            if not skip_level:
                line_sections[index + 1] = current_section
                if not line.strip():
                    flush()
                else:
                    current_paragraph.append(line.rstrip())
            continue
        if marker:
            fence = marker[1]
            if not skip_level:
                line_sections[index + 1] = current_section
                current_paragraph.append(line.rstrip())
            continue

        if index in heading_map:
            flush()
            level, heading_title = heading_map[index]
            name = _heading_name(heading_title)
            if skip_level and level <= skip_level:
                skip_level = 0
            if name in _CONTENTS_HEADINGS | _REFERENCE_SECTION_HEADINGS:
                skip_level = level
                if primary_level is None or level <= primary_level:
                    current_section = "未分节"
                    base_section = current_section
                    nested_sections.clear()
                continue
            if skip_level:
                continue
            if primary_level is not None and level <= primary_level:
                current_section = heading_title if level == primary_level else "未分节"
                base_section = current_section
                nested_sections.clear()
                if level == primary_level:
                    ensure_section(current_section)
            elif primary_level is None:
                current_section = heading_title
                base_section = current_section
                ensure_section(current_section)
            else:
                nested_sections = {
                    depth: title for depth, title in nested_sections.items() if depth < level
                }
                nested_sections[level] = heading_title
                current_section = " / ".join((base_section, *nested_sections.values()))
                ensure_section(current_section)
            continue

        if skip_level:
            continue
        line_sections[index + 1] = current_section
        if (
            not line.strip()
            or _ANCHOR_LINE.match(line)
            or _MARKDOWN_REFERENCE_DEFINITION.match(line)
        ):
            flush()
        elif _LIST_ITEM.match(line):
            flush()
            current_paragraph.append(line.rstrip())
        else:
            current_paragraph.append(line.rstrip())

    flush()
    return {name: tuple(paragraphs) for name, paragraphs in sections.items()}, line_sections


def _read_report(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise ValueError(f"无法读取 Markdown 报告：{path}：{error}") from error


def _parse_report(path: Path) -> _Report:
    text = _read_report(path)
    sections, line_sections = _parse_sections(text)
    reference_entries, uses = _report_references_and_uses(text)
    lines = text.splitlines()
    references: dict[str, list[str]] = defaultdict(list)
    for entry in reference_entries:
        if 1 <= entry.line <= len(lines):
            references[entry.key].append(lines[entry.line - 1].strip())

    section_uses: dict[str, list[str]] = defaultdict(list)
    for use in uses:
        section = line_sections.get(use.line, use.chapter or "未分节")
        if use.key not in section_uses[section]:
            section_uses[section].append(use.key)

    return _Report(
        path,
        sections,
        {name: tuple(keys) for name, keys in section_uses.items()},
        {key: tuple(dict.fromkeys(entries)) for key, entries in references.items()},
    )


def _report_label(path: Path) -> str:
    return str(path).replace("`", r"\`")


def _table_cell(value: str) -> str:
    return value.replace("|", "&#124;").replace("\n", "<br>")


def _topic_cell(report: _Report, topic: str) -> str:
    paragraphs = report.sections.get(topic)
    if paragraphs is None:
        return "本报告未设此主题。"
    if not paragraphs:
        return "本报告设有此主题，但未找到正文内容。"

    content = ["**正文结论**：" + "<br><br>".join(paragraphs)]
    citation_keys = report.section_uses.get(topic, ())
    if not citation_keys:
        content.append("**来源线索**：正文未标引用。")
    else:
        source_clues = []
        for key in citation_keys:
            reference_lines = report.references.get(key, ())
            if not reference_lines:
                source_clues.append(f"正文引用 [{key}]，但未找到对应参考文献条目。")
                continue
            for reference_line in reference_lines:
                source_clues.append(f"正文引用 [{key}]；参考文献原文：{reference_line}")
        content.append("**来源线索**：" + "<br>".join(source_clues))
    return _table_cell("<br><br>".join(content))


def generate_report_matrix(report_paths: Sequence[str | Path]) -> str:
    """Render a horizontal Markdown table with report text and citation clues."""
    if isinstance(report_paths, (str, bytes)) or not isinstance(report_paths, Sequence):
        raise TypeError("报告路径必须是路径序列")
    if not report_paths:
        raise ValueError("至少需要一份 Markdown 报告")

    reports = []
    for value in report_paths:
        if not isinstance(value, (str, Path)):
            raise TypeError("报告路径必须是字符串或 Path")
        if not str(value).strip():
            raise ValueError("报告路径不能为空")
        reports.append(_parse_report(Path(value)))

    topics = list(dict.fromkeys(topic for report in reports for topic in report.sections))
    if not topics:
        topics = ["未分节"]

    lines = [
        "# 多报告主题矩阵",
        "",
        "以下内容按 Markdown 主题汇总；原文和参考文献线索均照录，不补写缺失结论。",
        "",
        "| 主题 | "
        + " | ".join(f"报告：`{_table_cell(_report_label(report.path))}`" for report in reports)
        + " |",
        "| --- | " + " | ".join("---" for _ in reports) + " |",
    ]
    for topic in topics:
        topic_cell = _table_cell(topic)
        report_cells = [
            _topic_cell(report, topic)
            for report in reports
        ]
        lines.append(f"| {topic_cell} | " + " | ".join(report_cells) + " |")
    lines.append("")

    return "\n".join(lines).rstrip() + "\n"
