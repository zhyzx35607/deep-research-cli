"""Render a research report as linked Markdown or standalone HTML."""

from __future__ import annotations

import re
from collections.abc import Callable
from html import escape
from urllib.parse import quote

from .core import ReportEvidence, ReportFinding, ReportSource, ResearchReport

_SECTIONS = (
    ("research-question", "研究问题"),
    ("conclusions", "研究结论"),
    ("findings", "证据与发现"),
    ("references", "参考文献"),
)


def _source_map(report: ResearchReport) -> dict[str, ReportSource]:
    return {source.id: source for source in report.sources}


def _safe_url(url: str) -> str:
    return url if url.lower().startswith(("https://", "http://")) else ""


def _citation_markdown(source: ReportSource) -> str:
    return f"[{source.number}](#{source.anchor})"


def _markdown_link_label(value: str) -> str:
    value = " ".join(value.split())
    value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_{}\[\]()])", r"\\\1", value)


def _citation_html(source: ReportSource, citation_id: str) -> str:
    return (
        f'<a class="citation" id="{citation_id}" href="#{escape(source.anchor, quote=True)}" '
        f'aria-label="来源 {source.number}">[{source.number}]</a>'
    )


def _finding_citations(finding: ReportFinding, sources: dict[str, ReportSource]) -> str:
    citations = []
    for source_id in finding.source_ids:
        source = sources.get(source_id)
        if source:
            citations.append(_citation_markdown(source))
    return " ".join(dict.fromkeys(citations))


def _markdown_evidence(evidence: ReportEvidence, sources: dict[str, ReportSource]) -> str:
    source = sources[evidence.source_id]
    lines = evidence.text.splitlines() or [evidence.text]
    lines[-1] += f" {_citation_markdown(source)}"
    if evidence.filename and evidence.physical_page is not None:
        lines.insert(0, f"来源：{evidence.filename}，第 {evidence.physical_page} 页")
    return "\n".join(f"> {line}" if line else ">" for line in lines)


def render_markdown(report: ResearchReport) -> str:
    """Render a Markdown report with a linked contents list and references."""
    sources = _source_map(report)
    lines = [f"# {report.title}", ""]
    if report.project_id:
        lines.extend((f"项目 ID：`{report.project_id}`", ""))
    lines.extend(("## 目录", ""))
    lines.extend(f"- [{label}](#{anchor})" for anchor, label in _SECTIONS)
    lines.append("")

    lines.extend((f'<a id="{_SECTIONS[0][0]}"></a>', f"## {_SECTIONS[0][1]}", "", report.question, ""))
    lines.extend((f'<a id="{_SECTIONS[1][0]}"></a>', f"## {_SECTIONS[1][1]}", ""))
    if report.conclusions:
        lines.extend(f"- {conclusion}" for conclusion in report.conclusions)
    else:
        lines.append("项目尚未记录研究结论。")
    lines.append("")

    lines.extend((f'<a id="{_SECTIONS[2][0]}"></a>', f"## {_SECTIONS[2][1]}", ""))
    if report.evidence_omitted and report.findings:
        lines.extend(("已按要求省略原始证据摘录。", ""))
    if report.findings:
        for index, finding in enumerate(report.findings, 1):
            citations = _finding_citations(finding, sources)
            line = finding.text.strip()
            if citations:
                line += f" {citations}"
            lines.extend((f"### 发现 {index}", "", line, ""))
            if report.include_evidence:
                for evidence in finding.evidence:
                    lines.extend((_markdown_evidence(evidence, sources), ""))
    else:
        message = (
            "已按要求省略原始证据摘录，项目中没有单独保存的发现。"
            if report.evidence_omitted
            else "项目来源中没有可用的证据摘录。"
        )
        lines.extend((message, ""))

    lines.extend((f'<a id="{_SECTIONS[3][0]}"></a>', f"## {_SECTIONS[3][1]}", ""))
    if report.sources:
        for source in report.sources:
            lines.append(f'<a id="{source.anchor}"></a>')
            parts = [f"[{source.number}]"]
            url = _safe_url(source.url)
            title = source.title
            if url:
                destination = quote(url, safe="/?:#@!$'()*+,;=%[]&").replace("&", "&amp;")
                title = f"[{_markdown_link_label(title)}](<{destination}>)"
            parts.append(title)
            if source.authors:
                parts.append(source.authors)
            if source.date:
                parts.append(source.date)
            if source.url and not url:
                parts.append(source.url)
            lines.append(". ".join(parts))
    else:
        lines.append("尚无参考文献。")
    lines.append("")
    return "\n".join(lines)


def _html_source(source: ReportSource, backlinks: list[str]) -> str:
    title = escape(source.title)
    url = _safe_url(source.url)
    if url:
        title = (
            f'<a href="{escape(url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">{title}</a>'
        )
    metadata = " · ".join(value for value in (source.authors, source.date) if value)
    if metadata:
        metadata = f" <span class=\"metadata\">{escape(metadata)}</span>"
    url_html = (
        f'<p class="metadata">原始网址：{escape(source.url)}（外部链接需要联网）</p>'
        if url else f'<p class="metadata">原始地址：{escape(source.url) or "未提供"}</p>'
    )
    return_links = " ".join(
        f'<a class="backlink" href="#{anchor}">↩ 返回正文（第 {index} 处）</a>'
        for index, anchor in enumerate(backlinks, 1)
    )
    return (
        f'<li id="{escape(source.anchor, quote=True)}"><span class="number">'
        f'[{source.number}]</span> {title}{metadata}{url_html}'
        f'<p class="backlinks">{return_links}</p></li>'
    )


def _html_evidence(
    evidence: ReportEvidence,
    sources: dict[str, ReportSource],
    cite: Callable[[ReportSource], str],
) -> str:
    source = sources[evidence.source_id]
    location = ""
    if evidence.filename and evidence.physical_page is not None:
        location = (
            f'<p class="metadata">{escape(evidence.filename)}，'
            f'第 {evidence.physical_page} 页</p>'
        )
    return (
        f"<blockquote>{location}<p>{escape(evidence.text)} "
        f"{cite(source)}</p></blockquote>"
    )


def render_html(report: ResearchReport) -> str:
    """Render a standalone HTML report with a linked contents list."""
    sources = _source_map(report)
    backlinks: dict[str, list[str]] = {source.id: [] for source in report.sources}

    def cite(source: ReportSource) -> str:
        targets = backlinks[source.id]
        citation_id = f"cite-{source.number}-{len(targets) + 1}"
        targets.append(citation_id)
        return _citation_html(source, citation_id)

    toc = "".join(
        f'<li><a href="#{anchor}">{label}</a></li>'
        for anchor, label in _SECTIONS
    )
    conclusions = (
        "".join(f"<li>{escape(item)}</li>" for item in report.conclusions)
        if report.conclusions
        else "<p>项目尚未记录研究结论。</p>"
    )

    evidence_notice = (
        "<p>已按要求省略原始证据摘录。</p>" if report.evidence_omitted else ""
    )
    if report.findings:
        finding_blocks = []
        for index, finding in enumerate(report.findings, 1):
            citations = " ".join(
                cite(sources[source_id])
                for source_id in finding.source_ids
                if source_id in sources
            )
            evidence = "".join(
                _html_evidence(item, sources, cite)
                for item in finding.evidence
                if report.include_evidence
            )
            finding_blocks.append(
                f"<article><h3>发现 {index}</h3><p>{escape(finding.text)} {citations}</p>{evidence}</article>"
            )
        findings = evidence_notice + "".join(finding_blocks)
    else:
        message = (
            "已按要求省略原始证据摘录，项目中没有单独保存的发现。"
            if report.evidence_omitted
            else "项目来源中没有可用的证据摘录。"
        )
        findings = f"<p>{message}</p>"

    reference_items = "".join(_html_source(source, backlinks[source.id]) for source in report.sources)
    references = f"<ol>{reference_items}</ol>" if reference_items else "<p>尚无参考文献。</p>"
    project_id = (
        f'<p class="project-id">项目 ID：<code>{escape(report.project_id)}</code></p>'
        if report.project_id
        else ""
    )
    title = escape(report.title)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{ color-scheme: light; font: 16px/1.7 system-ui, sans-serif; color: #202b33; background: #f6f7f5; }}
body {{ max-width: 850px; margin: 2rem auto; padding: 0 1.25rem; }}
main {{ background: #fff; padding: 2.5rem clamp(1.25rem, 5vw, 3.5rem); border: 1px solid #e3e7e4; }}
h1 {{ line-height: 1.25; }}
h2 {{ margin-top: 2.5rem; padding-bottom: .35rem; border-bottom: 1px solid #d8dfda; }}
h3 {{ margin-bottom: .25rem; }}
nav {{ padding: .5rem 1rem; background: #f2f6f3; }}
blockquote {{ margin: .8rem 0 1.25rem; padding: .3rem 1rem; border-left: 3px solid #6b8c76; background: #f6f8f6; }}
.citation {{ font-size: .82em; vertical-align: super; }}
.citation:target, li:target {{ outline: 2px solid #a36b12; outline-offset: .25rem; }}
.backlink {{ display: inline-block; margin-right: .75rem; }}
ol {{ padding-left: 1.75rem; }}
ol li {{ padding: .3rem 0; scroll-margin-top: 1rem; }}
.number, .metadata, .project-id {{ color: #5f6f65; }}
a {{ color: #1c6544; }}
</style>
</head>
<body>
<main>
<h1>{title}</h1>
{project_id}
<p>本页正文、目录与引用跳转均可离线使用，外部原文链接需要联网。引用跳转仅对应已保存条目，不代表来源真实性或报告结论已获认证。</p>
<nav aria-label="目录"><strong>目录</strong><ol>{toc}</ol></nav>
<section id="{_SECTIONS[0][0]}"><h2>{_SECTIONS[0][1]}</h2><p>{escape(report.question)}</p></section>
<section id="{_SECTIONS[1][0]}"><h2>{_SECTIONS[1][1]}</h2>{f'<ul>{conclusions}</ul>' if report.conclusions else conclusions}</section>
<section id="{_SECTIONS[2][0]}"><h2>{_SECTIONS[2][1]}</h2>{findings}</section>
<section id="{_SECTIONS[3][0]}"><h2>{_SECTIONS[3][1]}</h2>{references}</section>
</main>
</body>
</html>
"""
