"""Build a portable, editable decision board from a saved research run.

Criteria files are JSON objects with ``alternatives`` and ``criteria`` arrays.
Each criterion has an ``id``, ``name``, and nonnegative ``weight``. Alternatives
can be strings or objects with ``id`` and ``name``. Research source ``quote`` or
``text`` fields become selectable evidence passages.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from html import escape
from pathlib import Path
from typing import Any

_PASSAGE_FIELDS = ("quote", "text", "passage", "content", "excerpt", "snippet", "summary")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_IDENTIFIER = re.compile(r"[^a-z0-9]+")


def _read_json(path: str | Path, description: str) -> dict[str, Any]:
    input_path = Path(path)
    try:
        value = json.loads(input_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{description} must contain valid JSON: {input_path}") from error
    if not isinstance(value, dict):
        raise TypeError(f"{description} must be a JSON object: {input_path}")
    return value


def load_saved_run(path: str | Path) -> dict[str, Any]:
    """Load a saved run and confirm that it contains a source list."""
    run = _read_json(path, "saved research run")
    sources = run.get("sources")
    if not isinstance(sources, list):
        sources = run.get("documents", run.get("results"))
    if not isinstance(sources, list):
        raise TypeError("saved research run must contain a sources array")
    return run


def load_criteria(path: str | Path) -> dict[str, Any]:
    """Load a criteria file containing alternatives and weighted criteria."""
    return _read_json(path, "criteria file")


def calculate_score(
    ratings: Mapping[str, int | None], weights: Mapping[str, float]
) -> float | None:
    """Return the weighted mean for ratings from 1 through 5, excluding missing values."""
    weighted_total = 0.0
    rated_weight = 0.0
    for criterion_id, rating in ratings.items():
        weight = float(weights.get(criterion_id, 0))
        if rating is None or weight <= 0:
            continue
        weighted_total += int(rating) * weight
        rated_weight += weight
    if rated_weight == 0:
        return None
    return weighted_total / rated_weight


def _identifier(value: Any, fallback: str) -> str:
    normalized = _IDENTIFIER.sub("-", str(value).strip().lower()).strip("-")
    return normalized or fallback


def _records(value: Any, description: str) -> list[Any]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"criteria file must contain a non-empty {description} array")
    return value


def _normalize_alternatives(criteria: dict[str, Any], run: dict[str, Any]) -> list[dict[str, str]]:
    raw = criteria.get("alternatives") or criteria.get("options") or run.get("alternatives")
    alternatives = []
    seen_ids: set[str] = set()
    for index, item in enumerate(_records(raw, "alternatives"), 1):
        if isinstance(item, str):
            name = item.strip()
            description = ""
            identifier_value = name
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("title") or "").strip()
            description = str(item.get("description") or "").strip()
            identifier_value = item.get("id") or name
        else:
            raise TypeError(f"alternative {index} must be a string or object")
        if not name:
            raise ValueError(f"alternative {index} needs a name")
        alternative_id = _identifier(identifier_value, f"alternative-{index}")
        if alternative_id in seen_ids:
            raise ValueError(f"alternative IDs must be unique: {alternative_id}")
        seen_ids.add(alternative_id)
        alternatives.append({"id": alternative_id, "name": name, "description": description})
    return alternatives


def _normalize_criteria(criteria: dict[str, Any]) -> list[dict[str, Any]]:
    output = []
    seen_ids: set[str] = set()
    for index, item in enumerate(_records(criteria.get("criteria"), "criteria"), 1):
        if not isinstance(item, dict):
            raise TypeError(f"criterion {index} must be an object")
        name = str(item.get("name") or item.get("title") or "").strip()
        if not name:
            raise ValueError(f"criterion {index} needs a name")
        criterion_id = _identifier(item.get("id") or name, f"criterion-{index}")
        if criterion_id in seen_ids:
            raise ValueError(f"criterion IDs must be unique: {criterion_id}")
        seen_ids.add(criterion_id)
        try:
            weight = float(item.get("weight", 1))
        except (TypeError, ValueError) as error:
            raise ValueError(f"criterion weight must be a nonnegative number: {name}") from error
        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"criterion weight must be a nonnegative number: {name}")
        output.append(
            {
                "id": criterion_id,
                "name": name,
                "description": str(item.get("description") or "").strip(),
                "weight": weight,
            }
        )
    return output


def _passage_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for field in _PASSAGE_FIELDS:
            passage = value.get(field)
            if isinstance(passage, str) and passage.strip():
                return passage.strip()
    return ""


def _normalize_passages(run: dict[str, Any]) -> list[dict[str, str]]:
    raw_sources = run.get("sources")
    if not isinstance(raw_sources, list):
        raw_sources = run.get("documents", run.get("results", []))
    passages = []
    for source_index, source in enumerate(raw_sources, 1):
        if not isinstance(source, dict):
            continue
        source_id = str(source.get("id") or source.get("source_id") or f"source-{source_index}")
        title = str(source.get("title") or source.get("name") or source_id).strip()
        url = str(source.get("url") or source.get("link") or "").strip()
        explicit_passages = source.get("passages")
        source_passages: list[tuple[str, str]] = []
        if isinstance(explicit_passages, list):
            for passage_index, value in enumerate(explicit_passages, 1):
                text = _passage_text(value)
                if not text:
                    continue
                passage_id = (
                    str(value.get("id") or value.get("passage_id") or f"passage-{passage_index}")
                    if isinstance(value, dict)
                    else f"passage-{passage_index}"
                )
                source_passages.append((passage_id, text))
        else:
            source_text = ""
            for field in _PASSAGE_FIELDS:
                value = source.get(field)
                if isinstance(value, str) and value.strip():
                    source_text = value.strip()
                    break
                if isinstance(value, list):
                    source_text = " ".join(
                        text for text in (_passage_text(item) for item in value) if text
                    )
                    if source_text:
                        break
            for passage_index, text in enumerate(_SENTENCE_BOUNDARY.split(source_text), 1):
                text = text.strip()
                if text:
                    source_passages.append((f"passage-{passage_index}", text))

        for passage_id, text in source_passages:
            passages.append(
                {
                    "id": f"{source_id}::{passage_id}",
                    "source_id": source_id,
                    "title": title,
                    "url": url,
                    "text": text,
                }
            )
    return passages


def _normalize_lines(value: Any) -> str:
    if isinstance(value, list):
        return "\n".join(str(item).strip() for item in value if str(item).strip())
    return str(value or "")


def _board_data(
    run: dict[str, Any],
    criteria: dict[str, Any],
    board_identity: str,
) -> dict[str, Any]:
    alternatives = _normalize_alternatives(criteria, run)
    decision_criteria = _normalize_criteria(criteria)
    cells = {
        f"{alternative['id']}|{criterion['id']}": {
            "rating": None,
            "notes": "",
            "evidence": [],
        }
        for alternative in alternatives
        for criterion in decision_criteria
    }
    board_id = hashlib.sha256(board_identity.encode("utf-8")).hexdigest()[:16]
    return {
        "schema_version": 1,
        "board_id": board_id,
        "title": str(criteria.get("title") or run.get("topic") or run.get("title") or "Decision board"),
        "run_title": str(run.get("topic") or run.get("title") or run.get("run_id") or "Saved research run"),
        "alternatives": alternatives,
        "criteria": decision_criteria,
        "passages": _normalize_passages(run),
        "cells": cells,
        "assumptions": _normalize_lines(criteria.get("assumptions")),
        "unresolved_questions": _normalize_lines(criteria.get("unresolved_questions")),
    }


def _html_data(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")


def _safe_url(url: str) -> str:
    return url if url.lower().startswith(("https://", "http://")) else ""


def _render_board(data: dict[str, Any], edits: dict[str, Any] | None) -> str:
    script_data = _html_data(data)
    initial_edits = _html_data(edits or {})
    title = escape(data["title"])
    source_passages = []
    for passage in data["passages"]:
        safe_url = _safe_url(passage["url"])
        source_title = escape(passage["title"])
        source_link = (
            f'<a href="{escape(safe_url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f"{source_title}</a>"
            if safe_url
            else source_title
        )
        source_passages.append(
            f'<details class="passage"><summary>{source_link} · {escape(passage["id"])}</summary>'
            f'<blockquote>{escape(passage["text"])}</blockquote></details>'
        )
    source_library = "".join(source_passages) or '<p class="muted">No saved source passages in this run.</p>'
    html = _PAGE.replace("__BOARD_DATA__", script_data).replace("__INITIAL_EDITS__", initial_edits)
    html = html.replace("__PAGE_TITLE__", title).replace("__SOURCE_LIBRARY__", source_library)
    return html


def render_board(
    run: dict[str, Any], criteria: dict[str, Any], edits: dict[str, Any] | None = None
) -> str:
    """Render a board from in-memory saved-run and criteria data."""
    board_identity = json.dumps([run, criteria], ensure_ascii=False, sort_keys=True)
    return _render_board(_board_data(run, criteria, board_identity), edits)


def build_board(
    run_path: str | Path,
    criteria_path: str | Path,
    output_path: str | Path,
    edits_path: str | Path | None = None,
) -> Path:
    """Write a standalone editable HTML board and return its path.

    ``edits_path`` accepts JSON previously downloaded from a board. Browser-side
    autosave keeps edits between visits, while the JSON download can be moved to
    another browser or loaded again from the board.
    """
    run_file = Path(run_path)
    criteria_file = Path(criteria_path)
    output_file = Path(output_path)
    run = load_saved_run(run_file)
    criteria = load_criteria(criteria_file)
    board_identity = f"{run_file.resolve()}\n{criteria_file.resolve()}"
    data = _board_data(run, criteria, board_identity)
    edits = _read_json(edits_path, "decision edits") if edits_path else None
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(_render_board(data, edits), encoding="utf-8")
    return output_file


_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__PAGE_TITLE__ · Decision board</title>
<style>
:root { color-scheme: light; --ink: #17202a; --muted: #596579; --line: #d9dee7;
  --paper: #fbfaf7; --panel: #fff; --accent: #175c54; --highlight: #e8f2ee; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink);
  font: 15px/1.5 "DM Sans", "Segoe UI", sans-serif; }
main { max-width: 1440px; margin: 0 auto; padding: 2rem 1.2rem 4rem; }
h1, h2, h3, p { margin-top: 0; }
h1 { font: 600 clamp(1.8rem, 4vw, 2.8rem)/1.1 Georgia, serif; margin-bottom: .4rem; }
h2 { font: 600 1.3rem Georgia, serif; margin-bottom: .7rem; }
h3 { font-size: 1rem; margin-bottom: .4rem; }
.eyebrow { color: var(--accent); text-transform: uppercase; letter-spacing: .12em;
  font-size: .73rem; font-weight: 700; margin-bottom: .6rem; }
.intro, .muted { color: var(--muted); }
.toolbar { display: flex; flex-wrap: wrap; gap: .6rem; align-items: center; margin: 1.4rem 0 1.8rem; }
button, .file-button { background: var(--accent); border: 1px solid var(--accent); color: white;
  border-radius: 5px; cursor: pointer; font: inherit; font-weight: 650; padding: .55rem .85rem; }
button.secondary, .file-button.secondary { color: var(--ink); background: white; border-color: var(--line); }
button:hover, .file-button:hover { filter: brightness(.95); }
input[type=file] { display: none; }
.save-state { color: var(--muted); font-size: .85rem; margin-left: auto; }
.panel { background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
  padding: 1rem; margin: 1rem 0 1.4rem; }
.summary-grid { display: grid; grid-template-columns: minmax(250px, .65fr) minmax(400px, 1.35fr); gap: 1rem; }
.summary-table, .scorecard { border-collapse: collapse; width: 100%; }
.summary-table th, .summary-table td { border-bottom: 1px solid var(--line); padding: .55rem .6rem; text-align: left; }
.summary-table th { font-size: .78rem; color: var(--muted); font-weight: 650; }
.summary-table tr:first-child td { font-weight: 700; }
.score { font-variant-numeric: tabular-nums; font-weight: 700; }
.coverage { color: var(--muted); font-size: .82rem; }
.table-wrap { overflow-x: auto; }
.scorecard { min-width: 850px; }
.scorecard th, .scorecard td { border: 1px solid var(--line); padding: .65rem; vertical-align: top; text-align: left; }
.scorecard thead th { background: #f2f4f1; position: sticky; top: 0; z-index: 1; }
.scorecard thead th:first-child { min-width: 180px; }
.scorecard thead th:not(:first-child) { min-width: 230px; }
.criterion-name { font-weight: 700; }
.criterion-description { display: block; color: var(--muted); font-size: .82rem; margin-top: .2rem; }
.alternative-description { display: block; color: var(--muted); font-size: .82rem; font-weight: 400; margin-top: .2rem; }
.weight-control, .rating-control { display: flex; gap: .45rem; align-items: center; margin-top: .65rem; }
input[type=number], select, textarea { border: 1px solid #bdc6d3; border-radius: 4px; color: var(--ink);
  font: inherit; padding: .35rem .45rem; background: white; }
.weight-control input { width: 5rem; }
.rating-control select { width: 100%; max-width: 150px; }
.judgment-label, .evidence-label { display: block; font-size: .71rem; text-transform: uppercase;
  letter-spacing: .07em; font-weight: 750; margin-top: .8rem; }
.judgment-label { color: #714b13; }
.evidence-label { color: var(--accent); }
textarea { display: block; width: 100%; min-height: 4.2rem; resize: vertical; }
.cell textarea { margin-top: .25rem; }
.evidence-picker { margin-top: .3rem; }
.evidence-picker summary, details summary { cursor: pointer; }
.evidence-options { max-height: 12rem; overflow: auto; border: 1px solid var(--line); border-radius: 4px;
  margin-top: .35rem; padding: .35rem; background: #fff; }
.evidence-option { display: flex; gap: .4rem; padding: .3rem .15rem; align-items: flex-start; font-size: .82rem; }
.evidence-option input { margin-top: .25rem; flex: 0 0 auto; }
.evidence-option span { min-width: 0; }
.evidence-option small { color: var(--muted); display: block; }
.linked-evidence { margin: .4rem 0 0; padding-left: 1.1rem; font-size: .82rem; }
.linked-evidence li { margin: .3rem 0; }
blockquote { margin: .2rem 0 0; border-left: 2px solid #bdcfc7; padding-left: .55rem; color: #3e4c50; }
.source-panel { columns: 2 360px; }
.passage { break-inside: avoid; margin: 0 0 .65rem; font-size: .88rem; }
.passage summary { font-weight: 650; }
a { color: #155d78; }
.assumption-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
.assumption-grid textarea { min-height: 8rem; }
.footer-note { font-size: .82rem; color: var(--muted); }
@media (max-width: 800px) { .summary-grid, .assumption-grid { grid-template-columns: 1fr; }
  .save-state { width: 100%; margin-left: 0; } main { padding: 1.2rem .8rem 3rem; } }
</style>
</head>
<body>
<main>
  <p class="eyebrow">Research decision board</p>
  <h1>__PAGE_TITLE__</h1>
  <p class="intro">Evidence from <strong id="run-title"></strong>. Change weights and your 1–5 ratings to update the weighted score. Unrated criteria are excluded.</p>
  <div class="toolbar">
    <button id="export-markdown">Export Markdown</button>
    <button class="secondary" id="download-edits">Download edits</button>
    <label class="file-button secondary" for="load-edits">Load edits</label>
    <input id="load-edits" type="file" accept="application/json,.json">
    <span class="save-state" id="save-state" aria-live="polite">Edits save in this browser.</span>
  </div>
  <div class="summary-grid">
    <section class="panel"><h2>Current ranking</h2><div id="ranking"></div>
      <p class="footer-note">Weighted score is the mean of rated criteria, scaled from 1 to 5. Ties keep the original option order.</p>
    </section>
    <section class="panel"><h2>How to score</h2><p class="muted">Use your judgment for each option and criterion. Link one or more passages as evidence for that judgment. Ratings and notes are your decision inputs. Quotes and source links remain attributed to the saved research.</p></section>
  </div>
  <section class="panel"><h2>Decision scorecard</h2><div class="table-wrap"><table class="scorecard" id="scorecard"></table></div></section>
  <section class="panel"><h2>Decision</h2>
    <label for="decision">Selected option</label>
    <select id="decision" aria-label="Selected decision"><option value="">No final decision yet</option></select>
    <label class="judgment-label" for="decision-notes">Decision rationale</label>
    <textarea id="decision-notes" aria-label="Decision rationale"></textarea>
  </section>
  <section class="panel"><h2>Assumptions and open questions</h2>
    <div class="assumption-grid"><label>Assumptions<textarea id="assumptions" aria-label="Assumptions"></textarea></label>
      <label>Unresolved questions<textarea id="unresolved-questions" aria-label="Unresolved questions"></textarea></label></div>
  </section>
  <section class="panel"><h2>Saved source passages</h2><p class="muted">These source excerpts are available to link to a specific option and criterion.</p>
    <div class="source-panel">__SOURCE_LIBRARY__</div>
  </section>
</main>
<script>
const board = __BOARD_DATA__;
const suppliedEdits = __INITIAL_EDITS__;
const storageKey = `decision-board:${board.board_id}`;
const saveStatus = document.getElementById("save-state");
const passageById = new Map(board.passages.map((passage) => [passage.id, passage]));

function blankState() {
  return {
    weights: Object.fromEntries(board.criteria.map((criterion) => [criterion.id, criterion.weight])),
    cells: structuredClone(board.cells),
    decision: "",
    decision_notes: "",
    assumptions: board.assumptions,
    unresolved_questions: board.unresolved_questions,
  };
}

function usableState(value) {
  const state = blankState();
  if (!value || typeof value !== "object") return state;
  for (const criterion of board.criteria) {
    const weight = Number(value.weights?.[criterion.id]);
    if (Number.isFinite(weight) && weight >= 0) state.weights[criterion.id] = weight;
  }
  for (const [key, cell] of Object.entries(state.cells)) {
    const saved = value.cells?.[key];
    if (!saved || typeof saved !== "object") continue;
    const rating = saved.rating === null || saved.rating === "" ? null : Number(saved.rating);
    if (rating === null || (Number.isInteger(rating) && rating >= 1 && rating <= 5)) cell.rating = rating;
    if (typeof saved.notes === "string") cell.notes = saved.notes;
    if (Array.isArray(saved.evidence)) cell.evidence = saved.evidence.filter((id) => passageById.has(id));
  }
  if (typeof value.decision === "string" && board.alternatives.some((item) => item.id === value.decision)) {
    state.decision = value.decision;
  }
  if (typeof value.decision_notes === "string") state.decision_notes = value.decision_notes;
  if (typeof value.assumptions === "string") state.assumptions = value.assumptions;
  if (typeof value.unresolved_questions === "string") state.unresolved_questions = value.unresolved_questions;
  return state;
}

function storedState() {
  try { return usableState(JSON.parse(localStorage.getItem(storageKey) || "null")); }
  catch { return blankState(); }
}

const state = usableState(suppliedEdits?.board_id === board.board_id ? suppliedEdits : null);
if (!suppliedEdits?.board_id || suppliedEdits.board_id !== board.board_id) Object.assign(state, storedState());

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function cellKey(alternativeId, criterionId) { return `${alternativeId}|${criterionId}`; }

function renderScorecard() {
  const headers = board.alternatives.map((alternative) => `<th scope="col">${escapeHtml(alternative.name)}${alternative.description ? `<span class="alternative-description">${escapeHtml(alternative.description)}</span>` : ""}</th>`).join("");
  const rows = board.criteria.map((criterion) => {
    const cells = board.alternatives.map((alternative) => {
      const key = cellKey(alternative.id, criterion.id);
      const cell = state.cells[key];
      const choices = board.passages.map((passage) => {
        const checked = cell.evidence.includes(passage.id) ? " checked" : "";
        const snippet = passage.text.length > 180 ? `${passage.text.slice(0, 177)}…` : passage.text;
        return `<label class="evidence-option"><input type="checkbox" data-evidence="${escapeHtml(key)}" value="${escapeHtml(passage.id)}"${checked}><span>${escapeHtml(passage.title)}<small>${escapeHtml(snippet)}</small></span></label>`;
      }).join("") || '<p class="muted">No saved passages to link.</p>';
      return `<td class="cell">
        <label class="judgment-label" for="rating-${escapeHtml(key)}">Your rating</label>
        <div class="rating-control"><select id="rating-${escapeHtml(key)}" data-rating="${escapeHtml(key)}" aria-label="Rate ${escapeHtml(alternative.name)} for ${escapeHtml(criterion.name)}">
          <option value="">Unrated</option>${[1, 2, 3, 4, 5].map((rating) => `<option value="${rating}"${cell.rating === rating ? " selected" : ""}>${rating} / 5</option>`).join("")}
        </select></div>
        <label class="judgment-label" for="notes-${escapeHtml(key)}">Your notes</label>
        <textarea id="notes-${escapeHtml(key)}" data-notes="${escapeHtml(key)}" aria-label="Your notes for ${escapeHtml(alternative.name)} on ${escapeHtml(criterion.name)}">${escapeHtml(cell.notes)}</textarea>
        <span class="evidence-label">Research evidence</span>
        <details class="evidence-picker"><summary>Link passage (${cell.evidence.length} selected)</summary><div class="evidence-options">${choices}</div></details>
        ${renderLinkedEvidence(cell.evidence)}
      </td>`;
    }).join("");
    const weight = state.weights[criterion.id];
    return `<tr><th scope="row"><span class="criterion-name">${escapeHtml(criterion.name)}</span>
      ${criterion.description ? `<span class="criterion-description">${escapeHtml(criterion.description)}</span>` : ""}
      <label class="judgment-label" for="weight-${escapeHtml(criterion.id)}">Your weight</label>
      <div class="weight-control"><input id="weight-${escapeHtml(criterion.id)}" type="number" min="0" step="0.1" value="${escapeHtml(weight)}" data-weight="${escapeHtml(criterion.id)}" aria-label="Weight: ${escapeHtml(criterion.name)}"><span class="muted">weight</span></div></th>${cells}</tr>`;
  }).join("");
  document.getElementById("scorecard").innerHTML = `<thead><tr><th scope="col">Criterion</th>${headers}</tr></thead><tbody>${rows}</tbody>`;
}

function renderLinkedEvidence(evidenceIds) {
  if (!evidenceIds.length) return "";
  const items = evidenceIds.map((id) => {
    const passage = passageById.get(id);
    const url = /^https?:\/\//i.test(passage.url)
      ? `<a href="${escapeHtml(passage.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(passage.title)}</a>`
      : escapeHtml(passage.title);
    return `<li>${url}<blockquote>${escapeHtml(passage.text)}</blockquote></li>`;
  }).join("");
  return `<ul class="linked-evidence">${items}</ul>`;
}

function scoreFor(alternative) {
  let total = 0;
  let ratedWeight = 0;
  let ratedCount = 0;
  for (const criterion of board.criteria) {
    const rating = state.cells[cellKey(alternative.id, criterion.id)].rating;
    const weight = Number(state.weights[criterion.id]) || 0;
    if (rating === null) continue;
    ratedCount += 1;
    if (weight > 0) {
      total += rating * weight;
      ratedWeight += weight;
    }
  }
  return { score: ratedWeight ? total / ratedWeight : null, ratedCount };
}

function renderRanking() {
  const ranked = board.alternatives.map((alternative, index) => ({
    alternative, index, ...scoreFor(alternative),
  })).sort((left, right) => {
    if (left.score === null && right.score === null) return left.index - right.index;
    if (left.score === null) return 1;
    if (right.score === null) return -1;
    return right.score - left.score || left.index - right.index;
  });
  const rows = ranked.map(({ alternative, score, ratedCount }, index) => `<tr data-alternative="${escapeHtml(alternative.id)}">
    <td>${index + 1}. ${escapeHtml(alternative.name)}</td>
    <td class="score" data-total="${escapeHtml(alternative.id)}">${score === null ? "—" : score.toFixed(2)}</td>
    <td class="coverage">${ratedCount} / ${board.criteria.length} rated</td></tr>`).join("");
  document.getElementById("ranking").innerHTML = `<table class="summary-table"><thead><tr><th>Option</th><th>Weighted score</th><th>Coverage</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function persist() {
  try {
    localStorage.setItem(storageKey, JSON.stringify({ board_id: board.board_id, ...state }));
    saveStatus.textContent = "Edits saved in this browser.";
  } catch {
    saveStatus.textContent = "Download edits to save a portable copy.";
  }
}

function refresh() {
  const openPickers = [...document.querySelectorAll(".evidence-picker")].map((picker) => picker.open);
  renderScorecard();
  document.querySelectorAll(".evidence-picker").forEach((picker, index) => {
    picker.open = openPickers[index] || false;
  });
  renderRanking();
  persist();
}

function stateForDownload() {
  return { schema_version: 1, board_id: board.board_id, ...state };
}

function downloadFile(filename, content, mimeType) {
  const link = document.createElement("a");
  const fileUrl = URL.createObjectURL(new Blob([content], { type: mimeType }));
  link.href = fileUrl;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(fileUrl), 1000);
}

function markdownEscape(value) { return String(value).replace(/([\\`*_{}[\]()#+.!|>-])/g, "\\$1"); }

function markdownLink(passage) {
  const title = markdownEscape(passage.title);
  const url = /^https?:\/\//i.test(passage.url) ? passage.url : "";
  return url ? `[${title}](<${url}>)` : title;
}

function exportMarkdown() {
  const chosen = board.alternatives.find((alternative) => alternative.id === state.decision);
  const output = [`# Decision: ${markdownEscape(board.title)}`, "", `Research run: ${markdownEscape(board.run_title)}`, "", "## Decision", "",
    `Selected option: ${chosen ? `**${markdownEscape(chosen.name)}**` : "No final decision recorded"}`];
  if (state.decision_notes.trim()) output.push("", `Rationale: ${markdownEscape(state.decision_notes.trim())}`);
  output.push("", "## Ranking", "");
  const ranked = board.alternatives.map((alternative, index) => ({ alternative, index, ...scoreFor(alternative) }))
    .sort((left, right) => {
      if (left.score === null && right.score === null) return left.index - right.index;
      if (left.score === null) return 1;
      if (right.score === null) return -1;
      return right.score - left.score || left.index - right.index;
    });
  ranked.forEach(({ alternative, score, ratedCount }, index) => {
    output.push(`${index + 1}. **${markdownEscape(alternative.name)}** — ${score === null ? "unscored" : `${score.toFixed(2)} / 5`} (${ratedCount} / ${board.criteria.length} criteria rated)`);
  });
  output.push("", "## Decision inputs", "");
  for (const alternative of board.alternatives) {
    output.push(`### ${markdownEscape(alternative.name)}`, "");
    if (alternative.description) output.push(markdownEscape(alternative.description), "");
    for (const criterion of board.criteria) {
      const cell = state.cells[cellKey(alternative.id, criterion.id)];
      const rating = cell.rating === null ? "Unrated (excluded from the weighted score)" : `${cell.rating} / 5`;
      output.push(`- **${markdownEscape(criterion.name)}** (weight ${state.weights[criterion.id]}) — ${rating}`);
      if (cell.notes.trim()) output.push(`  - Judgment: ${markdownEscape(cell.notes.trim())}`);
      for (const id of cell.evidence) {
        const passage = passageById.get(id);
        output.push(`  - Evidence: ${markdownLink(passage)} — “${markdownEscape(passage.text)}”`);
      }
    }
    output.push("");
  }
  output.push("## Assumptions", "");
  const assumptions = state.assumptions.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  output.push(...(assumptions.length ? assumptions.map((line) => `- ${markdownEscape(line)}`) : ["- None recorded"]), "");
  output.push("## Unresolved questions", "");
  const questions = state.unresolved_questions.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  output.push(...(questions.length ? questions.map((line) => `- ${markdownEscape(line)}`) : ["- None recorded"]), "");
  output.push("## Sources", "");
  for (const passage of board.passages) {
    const quote = markdownEscape(passage.text);
    output.push(`- ${markdownLink(passage)} — “${quote}”`);
  }
  downloadFile("decision.md", `${output.join("\n")}\n`, "text/markdown;charset=utf-8");
}

document.getElementById("scorecard").addEventListener("input", (event) => {
  const target = event.target;
  if (target.matches("[data-weight]")) {
    const weight = Number(target.value);
    if (Number.isFinite(weight) && weight >= 0) state.weights[target.dataset.weight] = weight;
    else if (target.value === "") state.weights[target.dataset.weight] = 0;
    else return;
    renderRanking();
    persist();
  } else if (target.matches("[data-notes]")) {
    state.cells[target.dataset.notes].notes = target.value;
    persist();
  }
});
document.getElementById("scorecard").addEventListener("change", (event) => {
  const target = event.target;
  if (target.matches("[data-rating]")) {
    state.cells[target.dataset.rating].rating = target.value === "" ? null : Number(target.value);
    refresh();
  } else if (target.matches("[data-evidence]")) {
    const evidence = state.cells[target.dataset.evidence].evidence;
    state.cells[target.dataset.evidence].evidence = target.checked
      ? [...new Set([...evidence, target.value])] : evidence.filter((id) => id !== target.value);
    refresh();
  }
});
for (const [elementId, stateKey] of [["assumptions", "assumptions"], ["unresolved-questions", "unresolved_questions"]]) {
  const element = document.getElementById(elementId);
  element.value = state[stateKey];
  element.addEventListener("input", () => { state[stateKey] = element.value; persist(); });
}
const decisionElement = document.getElementById("decision");
decisionElement.insertAdjacentHTML("beforeend", board.alternatives.map((alternative) =>
  `<option value="${escapeHtml(alternative.id)}">${escapeHtml(alternative.name)}</option>`).join(""));
decisionElement.value = state.decision;
decisionElement.addEventListener("change", () => { state.decision = decisionElement.value; persist(); });
const decisionNotesElement = document.getElementById("decision-notes");
decisionNotesElement.value = state.decision_notes;
decisionNotesElement.addEventListener("input", () => { state.decision_notes = decisionNotesElement.value; persist(); });
document.getElementById("download-edits").addEventListener("click", () => {
  downloadFile("decision-edits.json", `${JSON.stringify(stateForDownload(), null, 2)}\n`, "application/json");
});
document.getElementById("load-edits").addEventListener("change", async (event) => {
  const [file] = event.target.files;
  if (!file) return;
  try {
    const imported = JSON.parse(await file.text());
    if (imported.board_id && imported.board_id !== board.board_id) throw new Error("These edits belong to a different board.");
    Object.assign(state, usableState(imported));
    document.getElementById("assumptions").value = state.assumptions;
    document.getElementById("unresolved-questions").value = state.unresolved_questions;
    decisionElement.value = state.decision;
    decisionNotesElement.value = state.decision_notes;
    refresh();
    saveStatus.textContent = "Edits loaded and saved in this browser.";
  } catch (error) {
    saveStatus.textContent = error.message || "Could not load edits.";
  }
  event.target.value = "";
});
document.getElementById("export-markdown").addEventListener("click", exportMarkdown);
document.getElementById("run-title").textContent = board.run_title;
refresh();
</script>
</body>
</html>
"""
