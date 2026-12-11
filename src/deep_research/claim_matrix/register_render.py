"""Render a researcher-maintained claim and evidence table."""

from __future__ import annotations

import re

from .register import ClaimRegister, load_claim_register


def _cell(value: str) -> str:
    value = re.sub(r"\s*\n\s*", "<br>", value.strip())
    value = value.replace("|", r"\|")
    return re.sub(r"([\\`*_{}\[\]])", r"\\\1", value)


def _linked_title(title: str, url: str) -> str:
    escaped_title = _cell(title)
    escaped_url = re.sub(r"[\r\n]+", " ", url).replace("|", r"\|")
    if url.lower().startswith(("https://", "http://")):
        return f"[{escaped_title}](<{escaped_url}>)"
    return escaped_title


def _url_cell(url: str) -> str:
    """Keep the source URL readable and clickable without escaping underscores."""
    if not url:
        return "—"
    if url.lower().startswith(("https://", "http://")):
        escaped = url.replace("|", r"\|")
        return f"<{escaped}>"
    return url.replace("|", r"\|")


def render_claim_register(register: ClaimRegister) -> str:
    """Render claims, evidence directions, source titles and original links."""
    lines = [
        f"# 主张证据对照表：{_cell(register.topic)}",
        "",
        "| 主张 | 证据方向 | 来源标题 | 原始链接 | 核查提示 |",
        "| --- | --- | --- | --- | --- |",
    ]
    sources = {source.id: source for source in register.sources}
    for claim in register.claims:
        directions = {item.direction for item in claim.evidence}
        conflict = directions == {"support", "oppose"}
        hint = "存在相反观点" if conflict else ""
        if not claim.evidence:
            lines.append(
                f"| {_cell(claim.text)} | 缺少来源 | — | — | 请补充出处 |"
            )
            continue
        for evidence in claim.evidence:
            source = sources[evidence.source_id]
            direction = "支持" if evidence.direction == "support" else "反对"
            raw_url = source.url.strip()
            url_cell = _url_cell(raw_url)
            title = _linked_title(source.title, raw_url) if raw_url else _cell(source.title)
            lines.append(
                f"| {_cell(claim.text)} | {direction} | {title} | {url_cell} | {hint} |"
            )
    if not register.claims:
        lines.append("| 暂无主张 | — | — | — | 使用 add 命令新增主张 |")
    lines.extend(("", "证据方向为研究者标注；“存在相反观点”表示同一主张同时关联支持与反对来源。", ""))
    return "\n".join(lines)


def render_saved_claim_matrix(run_path: str) -> str:
    """Load a saved research project and render its manual claim matrix."""
    return render_claim_register(load_claim_register(run_path))
