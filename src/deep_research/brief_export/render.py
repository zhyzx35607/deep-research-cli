"""Render a brief as Markdown or a self-contained HTML document."""

from __future__ import annotations

from html import escape

from .core import Brief, BriefSource, Quote


def _source_map(brief: Brief) -> dict[str, BriefSource]:
    return {source.id: source for source in brief.sources}


def _safe_url(url: str) -> str:
    return url if url.lower().startswith(("https://", "http://")) else ""


def _markdown_citation(source: BriefSource) -> str:
    return f"[{source.number}](#{source.anchor})"


def _html_citation(source: BriefSource) -> str:
    return (
        f'<a class="citation" href="#{escape(source.anchor, quote=True)}" '
        f'aria-label="来源 {source.number}">[{source.number}]</a>'
    )


def _markdown_quote(quote: Quote | None, sources: dict[str, BriefSource]) -> str:
    """Render a cited quote, or an empty string for an uncited caveat.

    Unanswered questions in a saved project do not always have evidence yet.
    They still belong in the caveat list, but there is no source anchor to
    attach.  Keeping this case explicit prevents the export command from
    failing while preserving citations whenever evidence exists.
    """
    if quote is None:
        return ""
    source = sources[quote.source_id]
    lines = quote.text.splitlines() or [quote.text]
    lines[-1] += f" {_markdown_citation(source)}"
    return "\n".join(f"> {line}" if line else ">" for line in lines)


def render_markdown(brief: Brief) -> str:
    """Render linked inline citations and a source appendix in Markdown."""
    sources = _source_map(brief)
    lines = [f"# {brief.title}", ""]
    if brief.run_id:
        lines.extend((f"研究项目：`{brief.run_id}`", ""))
    if "question" in brief.sections:
        lines.extend(("## 研究问题", "", brief.question, ""))
    if "findings" in brief.sections:
        lines.extend(("## 重点发现", ""))
        if not brief.findings:
            lines.extend(("暂无可引用的来源摘录。", ""))
        for index, finding in enumerate(brief.findings, 1):
            statement = " ".join(finding.statement.split())
            lines.extend((f"### 发现 {index}：{statement}", ""))
            lines.extend(_markdown_quote(quote, sources) for quote in finding.quotes)
            lines.append("")
    if "caveats" in brief.sections:
        lines.extend(("## 待核实事项", ""))
        if brief.caveats:
            for caveat in brief.caveats:
                lines.extend((f"- {caveat.reason}", ""))
                quote = _markdown_quote(caveat.quote, sources)
                if quote:
                    lines.extend((quote, ""))
        else:
            lines.extend(("暂未识别出明确的不确定表述或相互冲突的证据。", ""))
    # This appendix is structural: citation links must always resolve inside the artifact.
    lines.extend(("## 来源", ""))
    if not brief.sources:
        lines.extend(("项目尚未记录来源。", ""))
    for source in brief.sources:
        lines.append(f'<a id="{source.anchor}"></a>')
        title = source.title
        url = _safe_url(source.url)
        citation = f"[{source.number}]"
        if url:
            title = f"[{title}](<{url}>)"
        metadata = f" — {source.date}" if source.date else ""
        raw_url = f" — {source.url}" if source.url and not url else ""
        lines.append(f"{citation}. {title}{metadata}{raw_url} (`{source.id}`)")
    lines.append("")
    return "\n".join(lines)


def _html_quote(quote: Quote | None, sources: dict[str, BriefSource]) -> str:
    if quote is None:
        return ""
    source = sources[quote.source_id]
    return (
        f"<blockquote><p>{escape(quote.text)} "
        f"{_html_citation(source)}</p></blockquote>"
    )


def _html_source(source: BriefSource) -> str:
    title = escape(source.title)
    url = _safe_url(source.url)
    if url:
        title = (
            f'<a href="{escape(url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">{title}</a>'
        )
    date = f' <time>{escape(source.date)}</time>' if source.date else ""
    raw_url = (
        f' <span class="source-url">{escape(source.url)}</span>'
        if source.url and not url
        else ""
    )
    return (
        f'<li id="{escape(source.anchor, quote=True)}"><span class="number">'
        f'[{source.number}]</span> {title}{date}{raw_url} '
        f'<code>{escape(source.id)}</code></li>'
    )


def render_html(brief: Brief) -> str:
    """Render a standalone HTML brief with local citation links."""
    sources = _source_map(brief)
    blocks = []
    if brief.run_id:
        blocks.append(f'<p class="run-id">研究项目：<code>{escape(brief.run_id)}</code></p>')
    if "question" in brief.sections:
        blocks.append(
            f'<section><h2>研究问题</h2><p>{escape(brief.question)}</p></section>'
        )
    if "findings" in brief.sections:
        findings = []
        if brief.findings:
            for index, finding in enumerate(brief.findings, 1):
                statement = escape(" ".join(finding.statement.split()))
                quotes = "".join(_html_quote(quote, sources) for quote in finding.quotes)
                findings.append(
                    f"<article><h3>发现 {index}：{statement}</h3>{quotes}</article>"
                )
        else:
            findings.append("<p>暂无可引用的来源摘录。</p>")
        blocks.append(f'<section><h2>重点发现</h2>{"".join(findings)}</section>')
    if "caveats" in brief.sections:
        if brief.caveats:
            caveats = "".join(
                f'<article><p>{escape(item.reason)}</p>{_html_quote(item.quote, sources)}</article>'
                for item in brief.caveats
            )
        else:
            caveats = "<p>暂未识别出明确的不确定表述或相互冲突的证据。</p>"
        blocks.append(f'<section><h2>待核实事项</h2>{caveats}</section>')
    items = "".join(_html_source(source) for source in brief.sources)
    if not items:
        items = "<li>项目尚未记录来源。</li>"
    blocks.append(f'<section><h2>来源</h2><ol class="sources">{items}</ol></section>')

    title = escape(brief.title)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{ color-scheme: light; font: 16px/1.6 system-ui, sans-serif; color: #17202a; }}
body {{ max-width: 850px; margin: 2.5rem auto; padding: 0 1.25rem; }}
h1 {{ line-height: 1.2; }}
h2 {{ margin-top: 2rem; border-bottom: 1px solid #d8dee4; padding-bottom: .35rem; }}
h3 {{ margin-bottom: .6rem; }}
blockquote {{ border-left: 3px solid #8c959f; margin: .8rem 0 1.2rem; padding: .2rem 1rem;
  background: #f6f8fa; color: #24292f; }}
.citation {{ font-size: .82em; vertical-align: super; }}
.sources {{ padding-left: 2rem; }}
.sources li {{ padding: .35rem 0; scroll-margin-top: 1rem; }}
.number {{ color: #57606a; font-weight: 650; }}
.source-url {{ overflow-wrap: anywhere; }}
.run-id {{ color: #57606a; font-size: .9rem; }}
a {{ color: #0969da; }}
</style>
</head>
<body>
<main>
<h1>{title}</h1>
{"".join(blocks)}
</main>
</body>
</html>
"""
