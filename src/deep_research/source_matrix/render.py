"""Render a source matrix for reading or spreadsheet use."""

from __future__ import annotations

import csv
import io
import re
from urllib.parse import quote

from .core import SourceMatrix


def _markdown(value: str) -> str:
    value = re.sub(r"([\\|*_`{}\[\]<>!#])", r"\\\1", value)
    return re.sub(r"\s*\n\s*", "<br>", value)


def render_markdown(matrix: SourceMatrix) -> str:
    """Render a compact Markdown table with one row per saved source."""
    lines = [
        f"# 来源对照表：{_markdown(matrix.topic)}",
        "",
        "| 来源 | 观点 | 证据摘要 | 备注 |",
        "| --- | --- | --- | --- |",
    ]
    for source in matrix.sources:
        title = _markdown(source.title)
        if source.url.lower().startswith(("https://", "http://", "file://")):
            url = quote(source.url, safe=":/?#[]@!$&'()*+,;=%")
            title = f"[{title}](<{url}>)"
        lines.append(
            "| "
            + " | ".join(
                (
                    f"{title}（{_markdown(source.id)}）",
                    _markdown(source.viewpoint),
                    _markdown(source.evidence),
                    _markdown(source.notes),
                )
            )
            + " |"
        )
    return "\n".join(lines) + "\n"


def render_csv(matrix: SourceMatrix) -> str:
    """Render matrix rows as UTF-8-friendly CSV with Chinese column names."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("来源 ID", "来源", "来源链接", "观点", "证据摘要", "备注"))
    for source in matrix.sources:
        writer.writerow(
            (
                source.id,
                source.title,
                source.url,
                source.viewpoint,
                source.evidence,
                source.notes,
            )
        )
    return output.getvalue()
