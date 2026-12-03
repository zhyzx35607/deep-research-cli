"""Compose source-linked research briefings as Markdown or HTML."""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence
from typing import Any


_MAX_QUOTE_LENGTH = 420


def _get(source: Any, *names: str, default: str = "") -> str:
    for name in names:
        value = source.get(name) if isinstance(source, Mapping) else getattr(source, name, None)
        if value is not None and str(value).strip():
            return str(value).strip()
    return default


def _quote_from(source: Any) -> str:
    """Return a verbatim excerpt, preferring a provided quote and otherwise source text."""
    body = _get(source, "content", "text", "body", "markdown")
    quote = _get(source, "quote", "excerpt", "snippet")
    if quote and (not body or quote in body):
        return _shorten(quote)
    if body:
        return _shorten(body)
    return _shorten(quote)


def _shorten(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= _MAX_QUOTE_LENGTH:
        return text
    # Keep the excerpt literal: the ellipsis marks a direct truncation.
    return text[:_MAX_QUOTE_LENGTH].rstrip() + "…"


def _sources(sources: Sequence[Any]) -> list[tuple[int, str, str, str]]:
    result: list[tuple[int, str, str, str]] = []
    for index, source in enumerate(sources, 1):
        title = _get(source, "title", "name", default=f"Source {index}")
        url = _get(source, "url", "link")
        quote = _quote_from(source)
        result.append((index, title, url, quote))
    return result


def render_briefing(
    topic: str,
    sources: Sequence[Any],
    synthesis: str | None = None,
    output_format: str = "markdown",
) -> str:
    """Render a briefing with stable numbered citations.

    Without ``synthesis``, each evidence note is a verbatim excerpt from a fetched
    source. With ``synthesis``, the supplied model text is shown with the same
    numbered source list so its ``[n]`` citations resolve directly.
    """
    entries = _sources(sources)
    if not entries:
        raise ValueError("A briefing needs at least one fetched source")
    if output_format not in {"markdown", "md", "html"}:
        raise ValueError("output_format must be 'markdown' or 'html'")
    if synthesis is None and any(not quote for _, _, _, quote in entries):
        raise ValueError("A source digest requires a verbatim quotation from every source")
    if output_format == "html":
        return _render_html(topic, entries, synthesis)
    return _render_markdown(topic, entries, synthesis)


def _render_markdown(
    topic: str, entries: list[tuple[int, str, str, str]], synthesis: str | None
) -> str:
    mode = "LLM synthesis" if synthesis else "Source digest (no LLM configured)"
    lines = [f"# Research briefing: {topic.strip()}", "", f"_Mode: {mode}_", ""]
    if synthesis:
        lines.extend(["## Briefing", "", synthesis.strip(), ""])
    else:
        lines.extend(["## Source digest", ""])
        for number, title, _, quote in entries:
            lines.extend([f"### [{number}] {title}", ""])
            lines.append(f"> {quote}" if quote else "> No readable quotation was extracted from this source.")
            lines.append("")
    lines.extend(["## Sources", ""])
    for number, title, url, _ in entries:
        lines.append(f"[{number}] [{title}]({url})" if url else f"[{number}] {title}")
    lines.append("")
    return "\n".join(lines)


def _render_html(
    topic: str, entries: list[tuple[int, str, str, str]], synthesis: str | None
) -> str:
    esc = html.escape
    mode = "LLM synthesis" if synthesis else "Source digest (no LLM configured)"
    parts = [
        "<!doctype html>",
        '<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">',
        f"<title>Research briefing: {esc(topic.strip())}</title><body>",
        f"<h1>Research briefing: {esc(topic.strip())}</h1>",
        f"<p><em>Mode: {esc(mode)}</em></p>",
    ]
    if synthesis:
        parts.append("<h2>Briefing</h2>")
        for paragraph in re.split(r"\n\s*\n", synthesis.strip()):
            if paragraph.strip():
                parts.append(f"<p>{esc(paragraph.strip()).replace(chr(10), '<br>')}</p>")
    else:
        parts.append("<h2>Source digest</h2>")
        for number, title, _, quote in entries:
            excerpt = quote or "No readable quotation was extracted from this source."
            parts.extend([f"<h3>[{number}] {esc(title)}</h3>", f"<blockquote>{esc(excerpt)}</blockquote>"])
    parts.append("<h2>Sources</h2><ol>")
    for _, title, url, _ in entries:
        label = esc(title)
        parts.append(f'<li><a href="{esc(url, quote=True)}">{label}</a></li>' if url else f"<li>{label}</li>")
    parts.append("</ol></body></html>")
    return "\n".join(parts) + "\n"
