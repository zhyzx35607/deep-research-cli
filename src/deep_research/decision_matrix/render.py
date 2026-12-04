"""Render decision matrices as cited Markdown tables or standalone HTML."""

from __future__ import annotations

import html
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from .core import calculate_score, validate_matrix


def _safe_url(value: Any) -> str:
    if not isinstance(value, str) or any(character.isspace() for character in value):
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ""
    return value if not any(character in value for character in "<>\"'") else ""


def _markdown(value: Any) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+.!|>])", r"\\\1", str(value))


def _score_summary(data: Mapping[str, Any]) -> dict[str, float | None]:
    weights = {criterion["id"]: criterion["weight"] for criterion in data["criteria"]}
    scores = {}
    for option in data["options"]:
        ratings = {
            cell["criterion_id"]: cell["score"]
            for cell in data["cells"]
            if cell["option_id"] == option["id"]
        }
        scores[option["id"]] = calculate_score(ratings, weights)
    return scores


def _citation_list(data: Mapping[str, Any]) -> tuple[dict[str, int], list[Mapping[str, Any]]]:
    numbers: dict[str, int] = {}
    evidence: list[Mapping[str, Any]] = []
    for cell in data["cells"]:
        for item in cell["evidence"]:
            numbers[item["id"]] = len(evidence) + 1
            evidence.append(item)
    return numbers, evidence


def render_markdown(matrix: Mapping[str, Any]) -> str:
    """Render a Markdown comparison table with links to exact source excerpts."""
    data = validate_matrix(matrix)
    criteria = {criterion["id"]: criterion for criterion in data["criteria"]}
    options = {option["id"]: option for option in data["options"]}
    citation_numbers, evidence_items = _citation_list(data)
    lines = [f"# {_markdown(data.get('title') or 'Research decision matrix')}", ""]
    if data.get("run_title"):
        lines.extend([f"Research run: {_markdown(data['run_title'])}", ""])
    lines.extend(
        [
            "Factual findings cite saved source excerpts. Weights and scores are user-entered decision inputs.",
            "",
            "| Option | Criterion | Sourced finding | Weight | Score (1–5) |",
            "| --- | --- | --- | ---: | ---: |",
        ]
    )
    for cell in data["cells"]:
        option = options[cell["option_id"]]
        criterion = criteria[cell["criterion_id"]]
        finding = _markdown(cell["finding"])
        references = [
            f"[{citation_numbers[item['id']]}](#{item['id']})" for item in cell["evidence"]
        ]
        if references:
            finding += " " + ", ".join(references)
        score = "" if cell["score"] is None else f"{cell['score']:g}"
        lines.append(
            "| "
            + " | ".join(
                [
                    _markdown(option["name"]),
                    _markdown(criterion["name"]),
                    finding,
                    f"{criterion['weight']:g}",
                    score,
                ]
            )
            + " |"
        )
        if cell["user_note"].strip():
            lines.append(
                f"\nUser note for {_markdown(option['name'])} / "
                f"{_markdown(criterion['name'])}: {_markdown(cell['user_note'])}\n"
            )

    summaries = _score_summary(data)
    lines.extend(["", "## Weighted scores", ""])
    for option in data["options"]:
        score = summaries[option["id"]]
        label = "Not scored" if score is None else f"{score:.2f} / 5"
        lines.append(f"- **{_markdown(option['name'])}** — {label}")

    lines.extend(["", "## Sources", ""])
    for index, item in enumerate(evidence_items, start=1):
        source_title = _markdown(item.get("title") or item.get("source_id") or "Source")
        url = _safe_url(item.get("url"))
        source = f"[{source_title}](<{url}>)" if url else source_title
        quote = _markdown(item.get("quote", ""))
        reference = item.get("reference", {})
        lines.append(
            f'<a id="{html.escape(str(item["id"]), quote=True)}"></a> '
            f"{index}. {source} — “{quote}”"
        )
        if isinstance(reference, Mapping) and isinstance(reference.get("line_start"), int):
            end_line = reference.get("line_end", reference["line_start"])
            lines.append(f"   Lines {reference['line_start']}–{end_line}.")
    lines.append("")
    return "\n".join(lines)


def render_html(matrix: Mapping[str, Any]) -> str:
    """Render a standalone HTML matrix with citations linking to excerpts."""
    data = validate_matrix(matrix)
    criteria = {criterion["id"]: criterion for criterion in data["criteria"]}
    options = {option["id"]: option for option in data["options"]}
    summary_scores = _score_summary(data)
    citation_numbers, evidence_items = _citation_list(data)

    rows = []
    for cell in data["cells"]:
        option = options[cell["option_id"]]
        criterion = criteria[cell["criterion_id"]]
        citations = " ".join(
            f'<a class="citation" href="#{html.escape(str(item["id"]), quote=True)}">'
            f'[{citation_numbers[item["id"]]}]</a>'
            for item in cell["evidence"]
        )
        score = "—" if cell["score"] is None else f"{cell['score']:g}"
        rows.append(
            "<tr>"
            f"<th scope=\"row\">{html.escape(option['name'])}</th>"
            f"<td>{html.escape(criterion['name'])}</td>"
            f"<td>{html.escape(cell['finding'])} {citations}</td>"
            f"<td class=\"number\">{criterion['weight']:g}</td>"
            f"<td class=\"number\">{score}</td>"
            "</tr>"
        )
        if cell["user_note"].strip():
            rows.append(
                '<tr class="note"><td colspan="5"><strong>User note</strong> '
                f"{html.escape(cell['user_note'])}</td></tr>"
            )

    ranking = []
    for option in data["options"]:
        score = summary_scores[option["id"]]
        label = "Not scored" if score is None else f"{score:.2f} / 5"
        ranking.append(f"<li><strong>{html.escape(option['name'])}</strong> {label}</li>")

    source_items = []
    for item in evidence_items:
        title = html.escape(str(item.get("title") or item.get("source_id") or "Source"))
        url = _safe_url(item.get("url"))
        source = (
            f'<a href="{html.escape(url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">{title}</a>'
            if url
            else title
        )
        quote = html.escape(str(item.get("quote", "")))
        reference = item.get("reference", {})
        line_note = ""
        if isinstance(reference, Mapping) and isinstance(reference.get("line_start"), int):
            line_note = (
                f'<small>Lines {reference["line_start"]}–'
                f'{reference.get("line_end", reference["line_start"])}</small>'
            )
        source_items.append(
            f'<li id="{html.escape(str(item["id"]), quote=True)}">{source} {line_note}'
            f"<blockquote>{quote}</blockquote></li>"
        )

    title = html.escape(str(data.get("title") or "Research decision matrix"))
    run_title = html.escape(str(data.get("run_title") or "Saved research run"))
    body_rows = "\n".join(rows) or '<tr><td colspan="5">No matrix cells.</td></tr>'
    evidence_list = "\n".join(source_items) or "<li>No source excerpts were found.</li>"
    ranking_list = "\n".join(ranking)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Decision matrix</title>
<style>
:root {{ color-scheme: light; --ink: #17202a; --muted: #596579; --line: #d9dee7;
  --paper: #fbfaf7; --panel: #fff; --accent: #175c54; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--paper); color: var(--ink); font: 15px/1.5 system-ui, sans-serif; }}
main {{ max-width: 1440px; margin: 0 auto; padding: 2rem 1.2rem 4rem; }}
h1, h2 {{ font-family: Georgia, serif; }}
h1 {{ font-size: clamp(1.8rem, 4vw, 2.8rem); margin-bottom: .3rem; }}
h2 {{ font-size: 1.35rem; }}
.muted, small {{ color: var(--muted); }}
.panel {{ background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
  padding: 1rem; margin: 1rem 0 1.4rem; }}
.table-wrap {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; min-width: 760px; }}
th, td {{ border: 1px solid var(--line); padding: .7rem; text-align: left; vertical-align: top; }}
thead th {{ background: #f2f4f1; position: sticky; top: 0; }}
.number {{ text-align: right; font-variant-numeric: tabular-nums; }}
.citation {{ color: var(--accent); font-weight: 700; margin-left: .15rem; }}
.note td {{ background: #fffaf0; color: #714b13; }}
blockquote {{ border-left: 3px solid #bdcfc7; margin: .45rem 0 .2rem; padding-left: .7rem; }}
li {{ margin: .8rem 0; }}
a {{ color: #155d78; }}
</style>
</head>
<body><main>
<h1>{title}</h1>
<p class="muted">Evidence from {run_title}. Weights and scores are user-entered decision inputs.</p>
<section class="panel"><h2>Weighted scores</h2><ul>{ranking_list}</ul>
<p class="muted">Scores are weighted means from 1 to 5. Unrated and zero-weight criteria are excluded.</p></section>
<section class="panel"><div class="table-wrap"><table>
<thead><tr><th scope="col">Option</th><th scope="col">Criterion</th>
<th scope="col">Sourced finding</th><th scope="col">Weight</th><th scope="col">Score (1–5)</th></tr></thead>
<tbody>{body_rows}</tbody></table></div></section>
<section class="panel"><h2>Source excerpts</h2><ol>{evidence_list}</ol></section>
</main></body></html>
"""
