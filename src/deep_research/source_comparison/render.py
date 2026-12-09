"""Render a source comparison as a Chinese Markdown matrix."""

from __future__ import annotations

import re
from urllib.parse import quote, urlsplit

from ..claim_matrix import Cell, ClaimMatrix

_STATUS_LABELS = {
    "support": "支持",
    "contradiction": "反驳",
    "uncertain": "不确定",
    "mixed": "观点不一",
    "unanswered": "未提及",
}


def _safe_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return ""
    return quote(value, safe=":/?#[]@!$&'()*+,;=%")


def _escape_markdown(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|>])", r"\\\1", value)


def _source_link(label: str, title: str, url: str) -> str:
    safe_url = _safe_url(url)
    marker = f"[{label}]"
    if safe_url:
        marker = f"[{marker}](<{safe_url}>)"
        title = f"[{_escape_markdown(title)}](<{safe_url}>)"
    else:
        title = _escape_markdown(title)
    return f"{marker} {title}"


def _render_cell(cell: Cell, source_label: str, source_url: str) -> str:
    if cell.status == "unanswered":
        return "**未提及**"

    marker = f"[{source_label}]"
    safe_url = _safe_url(source_url)
    if safe_url:
        marker = f"[{marker}](<{safe_url}>)"

    evidence = []
    for item in cell.evidence:
        status = _STATUS_LABELS.get(item.status, item.status)
        quote_text = re.sub(r"\s+", " ", item.quote).strip()
        evidence.append(f"{marker} **{status}**：“{_escape_markdown(quote_text)}”")
    return "<br>".join(evidence)


def render_markdown(matrix: ClaimMatrix) -> str:
    """Return a Chinese comparison matrix with linked source markers."""
    source_labels = {
        source.id: f"S{index}"
        for index, source in enumerate(matrix.sources, start=1)
    }
    headers = ["主题观点"]
    for source in matrix.sources:
        label = source_labels[source.id]
        headers.append(_source_link(label, source.title, source.url))

    lines = [f"# 来源观点对照：{_escape_markdown(matrix.query)}", ""]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join("---" for _ in headers) + " |")

    for claim in matrix.claims:
        row = [f"**{_escape_markdown(claim.id)}** {_escape_markdown(claim.text)}"]
        for source in matrix.sources:
            row.append(
                _render_cell(
                    claim.cells[source.id],
                    source_labels[source.id],
                    source.url,
                )
            )
        lines.append("| " + " | ".join(row) + " |")

    if not matrix.claims:
        empty_cells = " | ".join("—" for _ in matrix.sources)
        lines.append(
            "| 暂未从所选来源中提取出可对照的观点 | " + empty_cells + " |"
        )

    lines.extend(("", "状态表示该来源对主题观点的支持、反驳、不确定或未提及。", ""))
    return "\n".join(lines)
