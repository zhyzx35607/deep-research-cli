"""Render a question-oriented source evidence matrix as Markdown."""

from __future__ import annotations

import re
from urllib.parse import quote, urlsplit

from .core import Evidence, EvidenceMatrix, MatrixSource


def _escape_markdown(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>|])", r"\\\1", value)


def _cell_text(value: str) -> str:
    return _escape_markdown(re.sub(r"\s+", " ", value).strip())


def _safe_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    scheme = parsed.scheme.lower()
    if scheme in {"http", "https"} and parsed.hostname:
        return quote(value, safe=":/?#[]@!$&'()*+,;=%")
    if scheme == "file" and parsed.path and parsed.netloc.lower() in {"", "localhost"}:
        return quote(value, safe=":/@!$&'()*+,;=%")
    return ""


def _source_reference(source: MatrixSource, label: str) -> str:
    title = _cell_text(source.title)
    url = _safe_url(source.url)
    if url:
        title = f"[{title}](<{url}>)"
    return f"[{label}] {title}（来源 ID：{_cell_text(source.id)}）"


def _render_evidence(
    evidence: Evidence, sources: dict[str, MatrixSource], labels: dict[str, str]
) -> str:
    source = sources.get(evidence.source_id)
    label = labels.get(evidence.source_id, "来源")
    reference = (
        _source_reference(source, label)
        if source is not None
        else f"{label}（来源 ID：{_cell_text(evidence.source_id)}）"
    )
    summary = _cell_text(evidence.summary) or "—"
    quote = f"“{_cell_text(evidence.quote)}”" if evidence.quote else "—"
    return f"| {reference} | {summary} | {quote} |"


def _render_disagreement(
    disagreement, sources: dict[str, MatrixSource], labels: dict[str, str]
) -> str:
    observations: list[str] = []
    for item in disagreement.observations:
        source = sources.get(item.source_id)
        label = labels.get(item.source_id, "来源")
        title = _cell_text(source.title) if source is not None else _cell_text(item.source_id)
        approximate = "约 " if item.approximate else ""
        observations.append(
            f"{label}（{title}）：{approximate}{_cell_text(item.value)} "
            f"{_cell_text(item.unit)}"
        )
    values = "；".join(observations)
    return (
        f"- 同一问题中，“{_cell_text(disagreement.metric)}”（{disagreement.year} 年）"
        f"的来源数值不同，需核对统计口径与范围：{values}。"
    )


def render_markdown(matrix: EvidenceMatrix) -> str:
    """Render evidence by question, preserving links from the saved project."""
    source_by_id = {source.id: source for source in matrix.sources}
    source_labels = {source.id: f"S{index}" for index, source in enumerate(matrix.sources, start=1)}
    lines = [f"# 来源证据矩阵：{_cell_text(matrix.topic)}", ""]

    if not matrix.questions:
        lines.extend(("暂无问题。", ""))

    for index, question in enumerate(matrix.questions, start=1):
        lines.extend(
            (
                f"## {index}. {_cell_text(question.text)}",
                "",
                f"问题 ID：{_cell_text(question.id)}",
            )
        )
        if question.parent_id is not None:
            lines.append(f"上级问题 ID：{_cell_text(question.parent_id)}")
        lines.append("")

        if not question.evidence:
            lines.extend(("暂无关联来源证据。", ""))
            continue

        lines.extend(("| 来源 | 摘要 | 证据摘录 |", "| --- | --- | --- |"))
        lines.extend(
            _render_evidence(item, source_by_id, source_labels)
            for item in question.evidence
        )
        lines.append("")
        lines.extend(
            _render_disagreement(item, source_by_id, source_labels)
            for item in question.disagreements
        )
        if question.disagreements:
            lines.extend(("", "以上为待复核的数值差异提示，不代表已确认冲突。", ""))

    lines.extend(("注：不同来源的证据按问题并列展示；未列出数值差异时，也不代表来源结论一致。", ""))
    return "\n".join(lines)
