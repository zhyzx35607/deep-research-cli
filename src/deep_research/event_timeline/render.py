"""Render reviewed event timelines as Markdown or standalone HTML."""

from __future__ import annotations

from html import escape
import re

from .core import Event, Timeline, TimelineSource, _date_key


def _source_reference(source: TimelineSource, html_output: bool = False) -> str:
    url = source.url if source.url.lower().startswith(("https://", "http://")) else ""
    if html_output:
        title = escape(source.title)
        if not url:
            return title
        return (
            f'<a href="{escape(url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">{title}</a>'
        )
    title = source.title.replace("|", "\\|").replace("\n", " ")
    return f"[{title}](<{url}>)" if url else title


def _ordered_events(events: list[Event]) -> list[Event]:
    return sorted(
        events,
        key=lambda event: (_date_key(event.event_date_start), event.id),
    )


def _date_label(event: Event) -> str:
    if not event.event_date_start:
        return "Undated"
    if event.event_date_start == event.event_date_end:
        label = event.event_date_start
    else:
        label = f"{event.event_date_start} – {event.event_date_end}"
    if event.event_date_uncertain:
        label += " (uncertain)"
    return label


def _publication_label(source: TimelineSource) -> str:
    return f" · source published {source.publication_date}" if source.publication_date else ""


def render_markdown(timeline: Timeline) -> str:
    """Return a readable timeline with dated and undated events separated."""
    sources = {source.id: source for source in timeline.sources}
    dated = [event for event in _ordered_events(timeline.events) if event.event_date_start]
    undated = [event for event in _ordered_events(timeline.events) if not event.event_date_start]
    lines = [f"# Event timeline: {timeline.topic}", "", f"Saved run: {timeline.run_id}", ""]

    for heading, events in (("Dated events", dated), ("Undated events", undated)):
        lines.extend((f"## {heading}", ""))
        if not events:
            lines.extend(("No events.", ""))
            continue
        for event in events:
            source = sources[event.source_id]
            description = re.sub(r"\s+", " ", event.description).replace("|", "\\|")
            lines.extend(
                (
                    f"### {_date_label(event)} — {description}",
                    "",
                    f"> “{event.quote.replace(chr(10), ' ')}”",
                    "",
                    f"Source: {_source_reference(source)}{_publication_label(source)}",
                )
            )
            if event.event_date_text and event.event_date_text not in {
                event.event_date_start,
                event.event_date_end,
            }:
                lines.append(f"Source date wording: “{event.event_date_text}”")
            lines.append("")
    return "\n".join(lines)


def render_html(timeline: Timeline) -> str:
    """Return a standalone HTML timeline with expandable supporting quotations."""
    sources = {source.id: source for source in timeline.sources}
    dated = [event for event in _ordered_events(timeline.events) if event.event_date_start]
    undated = [event for event in _ordered_events(timeline.events) if not event.event_date_start]
    sections = []
    for heading, events in (("Dated events", dated), ("Undated events", undated)):
        if not events:
            body = "<p>No events.</p>"
        else:
            articles = []
            for event in events:
                source = sources[event.source_id]
                description = escape(event.description)
                date_text = (
                    f'<p class="date-wording">Source date wording: “'
                    f'{escape(event.event_date_text)}”</p>'
                    if event.event_date_text
                    and event.event_date_text
                    not in {event.event_date_start, event.event_date_end}
                    else ""
                )
                articles.append(
                    "<article><details><summary>"
                    f'<time>{escape(_date_label(event))}</time> '
                    f"<strong>{description}</strong> — "
                    f'{_source_reference(source, html_output=True)}'
                    f'{escape(_publication_label(source))}'
                    "</summary>"
                    f"<blockquote>{escape(event.quote)}</blockquote>{date_text}"
                    "</details></article>"
                )
            body = "\n".join(articles)
        sections.append(f"<section><h2>{heading}</h2>{body}</section>")

    topic = escape(timeline.topic)
    run_id = escape(timeline.run_id)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Event timeline: {topic}</title>
<style>
body {{ color: #17202a; font: 16px/1.55 system-ui, sans-serif; margin: 2rem auto; max-width: 920px; padding: 0 1rem; }}
h1 {{ font-size: 1.8rem; }} h2 {{ border-bottom: 1px solid #d8dee4; margin-top: 2.2rem; padding-bottom: .35rem; }}
.run {{ color: #57606a; font-size: .9rem; }}
article {{ border-bottom: 1px solid #e5e7eb; padding: .75rem 0; }}
summary {{ cursor: pointer; }} time {{ color: #0969da; font-variant-numeric: tabular-nums; margin-right: .35rem; }}
blockquote {{ border-left: 3px solid #8c959f; color: #3d444d; margin: .65rem 0 .3rem; padding: .25rem .8rem; }}
.date-wording {{ color: #57606a; font-size: .9rem; margin: .3rem 0 .3rem 1rem; }}
a {{ color: #0969da; }}
</style>
</head>
<body>
<h1>Event timeline: {topic}</h1>
<p class="run">Saved run: {run_id}</p>
{"".join(sections)}
</body>
</html>
"""
