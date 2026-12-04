"""Build a sourced option-by-criterion matrix from a saved research run."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from deep_research.claim_comparison import build_comparison

_IDENTIFIER = re.compile(r"[^a-z0-9]+")
_PASSAGE_FIELDS = ("quote", "text", "passage", "content", "excerpt", "snippet", "summary")
MATRIX_VERSION = 1


def _identifier(value: Any, fallback: str) -> str:
    normalized = _IDENTIFIER.sub("-", str(value).strip().lower()).strip("-")
    return normalized or fallback


def _source_text(source: Mapping[str, Any]) -> str:
    for field in _PASSAGE_FIELDS:
        value = source.get(field)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, list):
            parts = [
                item if isinstance(item, str) else _source_text(item)
                for item in value
                if isinstance(item, (str, Mapping))
            ]
            joined = " ".join(part.strip() for part in parts if part.strip())
            if joined:
                return joined
    return ""


def _sources(run: Mapping[str, Any]) -> list[dict[str, str]]:
    records = run.get("sources")
    if not isinstance(records, list):
        records = run.get("documents", run.get("results", []))
    if not isinstance(records, list):
        raise TypeError("saved research run must contain a sources array")

    sources = []
    seen_ids: set[str] = set()
    for index, record in enumerate(records, start=1):
        if not isinstance(record, Mapping):
            continue
        source_id = str(record.get("id") or record.get("source_id") or f"source-{index}")
        if source_id in seen_ids:
            raise ValueError(f"source IDs must be unique within a saved run: {source_id}")
        seen_ids.add(source_id)
        sources.append(
            {
                "id": source_id,
                "title": str(record.get("title") or record.get("name") or source_id),
                "url": str(record.get("url") or record.get("link") or ""),
                "text": _source_text(record),
            }
        )
    if not sources:
        raise ValueError("saved research run contains no usable sources")
    return sources


def _normalize_options(options: Sequence[str | Mapping[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(options, Sequence) or isinstance(options, (str, bytes)) or not options:
        raise ValueError("at least one option is required")
    output = []
    seen_ids: set[str] = set()
    for index, option in enumerate(options, start=1):
        if isinstance(option, str):
            name = option.strip()
            identity = name
        elif isinstance(option, Mapping):
            name = str(option.get("name") or option.get("title") or "").strip()
            identity = option.get("id") or name
        else:
            raise TypeError(f"option {index} must be a string or object")
        if not name:
            raise ValueError(f"option {index} needs a name")
        option_id = _identifier(identity, f"option-{index}")
        if option_id in seen_ids:
            raise ValueError(f"option IDs must be unique: {option_id}")
        seen_ids.add(option_id)
        output.append({"id": option_id, "name": name})
    return output


def _normalize_criteria(criteria: Sequence[str | Mapping[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(criteria, Sequence) or isinstance(criteria, (str, bytes)) or not criteria:
        raise ValueError("at least one criterion is required")
    output = []
    seen_ids: set[str] = set()
    for index, item in enumerate(criteria, start=1):
        if isinstance(item, str):
            name = item.strip()
            identifier = name
            description = ""
            weight_value = 1
        elif isinstance(item, Mapping):
            name = str(item.get("name") or item.get("title") or "").strip()
            identifier = item.get("id") or name
            description = str(item.get("description") or "").strip()
            weight_value = item.get("weight", 1)
        else:
            raise TypeError(f"criterion {index} must be a string or object")
        if not name:
            raise ValueError(f"criterion {index} needs a name")
        criterion_id = _identifier(identifier, f"criterion-{index}")
        if criterion_id in seen_ids:
            raise ValueError(f"criterion IDs must be unique: {criterion_id}")
        seen_ids.add(criterion_id)
        try:
            weight = float(weight_value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"criterion weight must be a nonnegative number: {name}") from error
        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"criterion weight must be a nonnegative number: {name}")
        output.append(
            {"id": criterion_id, "name": name, "description": description, "weight": weight}
        )
    return output


def _cell_question(option: Mapping[str, str], criterion: Mapping[str, Any]) -> str:
    return (
        f"Compare option {option['name']!r} against criterion {criterion['name']!r}. "
        "Use only this source's saved text. Identify concise facts about this option that are "
        "relevant to the criterion, and cite exact supporting or disputing excerpts. "
        "If the source text does not support a comparison, mark it not_addressed."
    )


def build_matrix(
    run: Mapping[str, Any],
    options: Sequence[str | Mapping[str, Any]],
    criteria: Sequence[str | Mapping[str, Any]] | Mapping[str, Any],
    analyze_source: Callable[[str, dict[str, str]], Mapping[str, Any]],
) -> dict[str, Any]:
    """Analyze each option and criterion against saved source text.

    ``analyze_source`` follows the provider contract and returns ``label``,
    ``passages`` and optional ``notes``. Quotes are resolved to exact saved text
    by :func:`build_comparison` before they enter the matrix.
    """
    if not isinstance(run, Mapping):
        raise TypeError("saved research run must be a JSON object")
    if isinstance(criteria, Mapping):
        criteria = criteria.get("criteria")
    normalized_options = _normalize_options(options)
    normalized_criteria = _normalize_criteria(criteria)
    sources = _sources(run)

    cells = []
    next_citation = 1
    for option in normalized_options:
        for criterion in normalized_criteria:
            question = _cell_question(option, criterion)
            findings = []
            evidence = []
            for source in sources:
                if not source["text"]:
                    continue
                comparison = build_comparison(question, [source], analyze_source)
                result = comparison["sources"][0]
                if result["label"] == "not_addressed":
                    continue
                notes = result["notes"].strip()
                passages = result["passages"]
                if notes:
                    findings.append(notes)
                elif passages:
                    findings.extend(passage["quote"] for passage in passages)
                for passage in passages:
                    evidence.append(
                        {
                            "id": f"citation-{next_citation}",
                            "source_id": result["id"],
                            "title": result["title"],
                            "url": result["url"],
                            "quote": passage["quote"],
                            "reference": passage["reference"],
                            "label": result["label"],
                        }
                    )
                    next_citation += 1
            cells.append(
                {
                    "option_id": option["id"],
                    "criterion_id": criterion["id"],
                    "finding": " ".join(dict.fromkeys(findings)) if findings else "Not Found",
                    "evidence": evidence,
                    "score": None,
                    "user_note": "",
                }
            )

    return {
        "schema_version": MATRIX_VERSION,
        "title": str(run.get("topic") or run.get("title") or "Research decision matrix"),
        "run_title": str(run.get("topic") or run.get("title") or run.get("run_id") or "Saved research run"),
        "options": normalized_options,
        "criteria": normalized_criteria,
        "cells": cells,
    }


def calculate_score(
    scores: Mapping[str, int | float | None], weights: Mapping[str, int | float]
) -> float | None:
    """Return the weighted mean of 1–5 scores, excluding unrated criteria."""
    weighted_total = 0.0
    rated_weight = 0.0
    for criterion_id, raw_score in scores.items():
        if raw_score is None:
            continue
        score = _score_value(raw_score)
        weight = _weight_value(weights.get(criterion_id, 0))
        if weight == 0:
            continue
        weighted_total += score * weight
        rated_weight += weight
    return weighted_total / rated_weight if rated_weight else None


def _score_value(value: Any) -> int | float:
    if isinstance(value, bool):
        raise TypeError("score must be a number from 1 through 5")
    try:
        score = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError("score must be a number from 1 through 5") from error
    if not math.isfinite(score) or not 1 <= score <= 5:
        raise ValueError("score must be a number from 1 through 5")
    return score


def _weight_value(value: Any) -> float:
    if isinstance(value, bool):
        raise TypeError("weight must be a nonnegative number")
    try:
        weight = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError("weight must be a nonnegative number") from error
    if not math.isfinite(weight) or weight < 0:
        raise ValueError("weight must be a nonnegative number")
    return weight


def validate_matrix(matrix: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an editable matrix and normalize scores and weights in place-copy."""
    if not isinstance(matrix, Mapping) or matrix.get("schema_version") != MATRIX_VERSION:
        raise ValueError("unsupported or invalid decision matrix")
    options = matrix.get("options")
    criteria = matrix.get("criteria")
    cells = matrix.get("cells")
    if not isinstance(options, list) or not isinstance(criteria, list) or not isinstance(cells, list):
        raise TypeError("decision matrix options, criteria, and cells must be arrays")
    option_ids = {option.get("id") for option in options if isinstance(option, Mapping)}
    criterion_ids = {criterion.get("id") for criterion in criteria if isinstance(criterion, Mapping)}
    normalized_criteria = []
    for criterion in criteria:
        if not isinstance(criterion, Mapping) or not isinstance(criterion.get("id"), str):
            raise TypeError("decision matrix criterion must have an id")
        normalized = dict(criterion)
        normalized["weight"] = _weight_value(criterion.get("weight", 1))
        normalized_criteria.append(normalized)
    normalized_cells = []
    for cell in cells:
        if not isinstance(cell, Mapping):
            raise TypeError("decision matrix cell must be an object")
        if cell.get("option_id") not in option_ids or cell.get("criterion_id") not in criterion_ids:
            raise ValueError("decision matrix cell references an unknown option or criterion")
        normalized = dict(cell)
        score = cell.get("score")
        normalized["score"] = None if score is None or score == "" else _score_value(score)
        if not isinstance(cell.get("evidence", []), list):
            raise TypeError("decision matrix cell evidence must be an array")
        normalized["evidence"] = list(cell.get("evidence", []))
        normalized["finding"] = str(cell.get("finding") or "Not Found")
        normalized["user_note"] = str(cell.get("user_note") or "")
        normalized_cells.append(normalized)
    result = dict(matrix)
    result["criteria"] = normalized_criteria
    result["cells"] = normalized_cells
    return result


def load_matrix(path: str | Path) -> dict[str, Any]:
    """Load and validate a user-editable decision matrix JSON file."""
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError("decision matrix must be a JSON object")
    return validate_matrix(value)


def save_matrix(path: str | Path, matrix: Mapping[str, Any]) -> Path:
    """Write an editable matrix JSON file and return its path."""
    output = Path(path)
    validated = validate_matrix(matrix)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(validated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output
