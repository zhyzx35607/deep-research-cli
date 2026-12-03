"""Render a claim matrix as portable Markdown or standalone HTML."""

from __future__ import annotations

import re
from html import escape

from .core import Cell, ClaimMatrix


def _safe_url(url: str) -> str:
    return url if url.lower().startswith(("https://", "http://")) else ""


def _markdown_cell(cell: Cell) -> str:
    if cell.status == "unanswered":
        return "**Unanswered**"
    pieces = []
    for evidence in cell.evidence:
        quote = re.sub(r"\s+", " ", evidence.quote).replace("|", "\\|")
        url = _safe_url(evidence.source_url)
        source = f"[{evidence.source_title}](<{url}>)" if url else evidence.source_title
        pieces.append(f"**{evidence.status.title()}** — {source}: “{quote}”")
    return "<br>".join(pieces)


def render_markdown(matrix: ClaimMatrix) -> str:
    """Return a compact Markdown matrix with citations and source excerpts."""
    source_headers = []
    for source in matrix.sources:
        url = _safe_url(source.url)
        source_headers.append(f"[{source.title}](<{url}>)" if url else source.title)
    header = "| Claim | " + " | ".join(source_headers) + " |"
    separator = "| --- | " + " | ".join("---" for _ in source_headers) + " |"
    rows = [f"# Claim comparison: {matrix.query}", "", header, separator]
    for claim in matrix.claims:
        text = re.sub(r"\s+", " ", claim.text).replace("|", "\\|")
        cells = [_markdown_cell(claim.cells[source.id]) for source in matrix.sources]
        rows.append(f"| **{claim.id}** {text} | " + " | ".join(cells) + " |")
    if not matrix.claims:
        rows.append("| No claims extracted | " + " | ".join("—" for _ in source_headers) + " |")
    rows.extend(("", "Statuses: support, contradiction, uncertain, mixed, or unanswered.", ""))
    return "\n".join(rows)


def render_html(matrix: ClaimMatrix) -> str:
    """Return a self-contained HTML report with expandable source excerpts."""
    headers = ['<th scope="col">Claim</th>']
    for source in matrix.sources:
        title = escape(source.title)
        url = _safe_url(source.url)
        label = (
            f'<a href="{escape(url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">{title}</a>'
            if url
            else title
        )
        headers.append(f'<th scope="col">{label}</th>')

    rows = []
    for claim in matrix.claims:
        cells = [
            (f'<th scope="row"><span class="claim-id">{escape(claim.id)}</span> '
             f"{escape(claim.text)}</th>")
        ]
        for source in matrix.sources:
            cell = claim.cells[source.id]
            if cell.status == "unanswered":
                content = '<span class="status unanswered">Unanswered</span>'
            else:
                excerpts = []
                for evidence in cell.evidence:
                    status = escape(evidence.status.title())
                    quote = escape(evidence.quote)
                    url = _safe_url(evidence.source_url)
                    title = escape(evidence.source_title)
                    link = (
                        f'<a href="{escape(url, quote=True)}" target="_blank" '
                        f'rel="noopener noreferrer">{title}</a>'
                        if url
                        else title
                    )
                    excerpts.append(
                        f'<details><summary><span class="status '
                        f'{escape(evidence.status)}">{status}</span> · {link}</summary>'
                        f"<blockquote>{quote}</blockquote></details>"
                    )
                content = "".join(excerpts)
            cells.append(f"<td>{content}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    if not rows:
        rows.append(
            f'<tr><td colspan="{len(headers)}">No claims extracted from this run.</td></tr>'
        )

    query = escape(matrix.query)
    table = "\n".join(
        (
            "<table>",
            "<thead><tr>" + "".join(headers) + "</tr></thead>",
            "<tbody>" + "\n".join(rows) + "</tbody>",
            "</table>",
        )
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claim comparison: {query}</title>
<style>
body {{ font: 15px/1.5 system-ui, sans-serif; margin: 2rem auto;
  max-width: 1500px; padding: 0 1rem; color: #17202a; }}
h1 {{ font-size: 1.5rem; }}
.table-wrap {{ overflow-x: auto; }}
table {{ border-collapse: collapse; min-width: 100%; }}
th, td {{ border: 1px solid #d8dee4; padding: .7rem; text-align: left;
  vertical-align: top; min-width: 13rem; }}
thead th {{ background: #f6f8fa; position: sticky; top: 0; }}
tbody th {{ min-width: 20rem; font-weight: 500; }}
.claim-id {{ color: #57606a; font-size: .8rem; margin-right: .3rem; white-space: nowrap; }}
.status {{ display: inline-block; border-radius: 1rem; padding: .08rem .55rem;
  font-size: .8rem; font-weight: 650; background: #ddf4ff; }}
.contradiction {{ background: #ffebe9; }}
.uncertain, .mixed {{ background: #fff8c5; }}
.unanswered {{ background: #f6f8fa; color: #57606a; }}
details {{ margin-bottom: .35rem; }} summary {{ cursor: pointer; }}
blockquote {{ border-left: 3px solid #d8dee4; margin: .5rem 0 .7rem;
  padding: .2rem .7rem; color: #3d444d; }}
a {{ color: #0969da; }}
</style>
</head>
<body>
<h1>Claim comparison: {query}</h1>
<p>Open a source cell to inspect its quote. Empty coverage is marked unanswered.</p>
<div class="table-wrap">{table}</div>
</body>
</html>
"""
