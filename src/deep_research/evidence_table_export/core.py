"""Build Markdown and CSV evidence tables from one saved report."""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict

from ..report_evidence_reader import NO_SAVED_EXCERPT, ReportEvidenceReader

_COLUMNS = (
    "证据编号",
    "章节",
    "结论关联",
    "发现关联",
    "来源标题",
    "来源链接",
    "摘录",
    "证据状态",
)
_CSV_FORMULA = re.compile(r"^[ \t\r\n]*[=+@-]")
_CSV_NUMBER = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")


def build_evidence_table(
    reader: ReportEvidenceReader,
    *,
    section: str = "全部",
    status: str = "全部",
) -> tuple[dict[str, str], ...]:
    """Return stable, source-ordered rows filtered by report section and text status."""
    if section not in {"全部", "结论", "发现"}:
        raise ValueError(f"不支持的报告章节：{section}")
    if status not in {"全部", "已保存", "缺失原文"}:
        raise ValueError(f"不支持的证据状态：{status}")

    conclusions: dict[int, list[str]] = defaultdict(list)
    findings: dict[int, list[str]] = defaultdict(list)
    for item in reader.conclusions:
        for number in item.source_numbers:
            conclusions[number].append(item.text)
    for item in reader.findings:
        for number in item.source_numbers:
            findings[number].append(item.text)

    rows = []
    for source in reader.sources:
        conclusion_texts = conclusions[source.number]
        finding_texts = findings[source.number]
        if section == "结论" and not conclusion_texts:
            continue
        if section == "发现" and not finding_texts:
            continue

        saved = bool(source.excerpt.strip())
        evidence_status = "已保存" if saved else "缺失原文"
        if status != "全部" and status != evidence_status:
            continue

        chapters = []
        if conclusion_texts:
            chapters.append("结论")
        if finding_texts:
            chapters.append("发现")
        if not chapters:
            chapters.append("引用")

        rows.append(
            {
                "证据编号": f"E{source.number:03d}",
                "章节": "、".join(chapters),
                "结论关联": "；".join(dict.fromkeys(conclusion_texts)),
                "发现关联": "；".join(dict.fromkeys(finding_texts)),
                "来源标题": source.title,
                "来源链接": source.url,
                "摘录": source.excerpt if saved else NO_SAVED_EXCERPT,
                "证据状态": evidence_status,
            }
        )
    return tuple(rows)


def _markdown_cell(value: str) -> str:
    escaped = re.sub(r"([\\`*_{}\[\]<>|!])", r"\\\1", value)
    return escaped.replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")


def _csv_cell(value: str) -> str:
    if (_CSV_FORMULA.match(value) and not _CSV_NUMBER.fullmatch(value)) or value.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + value
    return value


def render_evidence_table(rows: tuple[dict[str, str], ...], *, format: str = "markdown") -> str:
    """Render evidence rows as a Markdown or UTF-8-compatible CSV table."""
    if format == "csv":
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {column: _csv_cell(row[column]) for column in _COLUMNS} for row in rows
        )
        return output.getvalue()
    if format != "markdown":
        raise ValueError(f"不支持的导出格式：{format}")

    lines = [
        "| " + " | ".join(_COLUMNS) + " |",
        "| " + " | ".join("---" for _ in _COLUMNS) + " |",
    ]
    lines.extend(
        "| " + " | ".join(_markdown_cell(row[column]) for column in _COLUMNS) + " |"
        for row in rows
    )
    return "\n".join(lines) + "\n"
