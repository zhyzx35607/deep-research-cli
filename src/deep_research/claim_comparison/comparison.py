"""Build and review source-by-source claim comparisons."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LABELS = frozenset({"supports", "disputes", "mixed", "not_addressed"})
STANCES = frozenset({"supports", "disputes"})
COMPARISON_VERSION = 1


def build_comparison(
    claim: str,
    sources: Sequence[Mapping[str, Any]],
    analyze_source: Callable[[str, Mapping[str, Any]], Mapping[str, Any]],
) -> dict[str, Any]:
    """Analyze each saved source and attach exact, resolvable passage references.

    ``analyze_source`` receives the claim and a source mapping with ``id``,
    ``title``, ``url`` and ``text`` keys. It returns ``label``, optional
    ``notes``, and passages containing a ``stance`` and verbatim ``quote``.
    """
    if not isinstance(claim, str):
        raise TypeError("claim must be a string")
    if not claim.strip():
        raise ValueError("claim must be a non-empty string")

    compared_sources = []
    source_ids = set()
    for source in sources:
        source_id = source.get("id")
        source_text = source.get("text")
        if not isinstance(source_id, str):
            raise TypeError("every source id must be a string")
        if not source_id:
            raise ValueError("every source must have a non-empty id")
        if source_id in source_ids:
            raise ValueError(f"duplicate source id: {source_id}")
        if not isinstance(source_text, str):
            raise TypeError(f"source {source_id} text must be a string")
        source_ids.add(source_id)

        analysis = analyze_source(claim, source)
        label = analysis.get("label")
        passages = analysis.get("passages", [])
        notes = analysis.get("notes", "")
        if label not in LABELS:
            raise ValueError(f"source {source_id} has invalid label: {label!r}")
        if not isinstance(passages, list):
            raise TypeError(f"source {source_id} passages must be a list")
        if not isinstance(notes, str):
            raise TypeError(f"source {source_id} notes must be a string")
        if label == "not_addressed" and passages:
            raise ValueError(f"source {source_id} is not_addressed and cannot have passages")
        if label in {"supports", "disputes"} and not passages:
            raise ValueError(f"source {source_id} needs a passage for label {label}")

        resolved_passages = []
        next_occurrence: dict[str, int] = {}
        found_stances = set()
        for passage in passages:
            stance = passage.get("stance")
            quote = passage.get("quote")
            if stance not in STANCES:
                raise ValueError(f"source {source_id} has invalid passage stance: {stance!r}")
            if not isinstance(quote, str) or not quote:
                raise ValueError(f"source {source_id} passage quote must be a non-empty string")
            requested_quote = quote
            search_from = next_occurrence.get(requested_quote, 0)
            start = source_text.find(quote, search_from)
            if start < 0:
                match = re.compile(re.escape(quote), re.IGNORECASE).search(
                    source_text, search_from
                )
                if match:
                    start = match.start()
                    quote = source_text[match.start() : match.end()]
            if start < 0:
                raise ValueError(f"quoted passage is not present in source {source_id}: {quote!r}")
            end = start + len(quote)
            next_occurrence[requested_quote] = end
            found_stances.add(stance)
            resolved_passages.append(
                {
                    "stance": stance,
                    "quote": quote,
                    "reference": {
                        "start": start,
                        "end": end,
                        "line_start": source_text.count("\n", 0, start) + 1,
                        "line_end": source_text.count("\n", 0, end - 1) + 1,
                    },
                }
            )

        if label == "mixed" and found_stances != STANCES:
            raise ValueError(f"source {source_id} needs supporting and disputing passages for label mixed")
        if label in STANCES and found_stances != {label}:
            raise ValueError(f"source {source_id} passage stances do not match label {label}")

        compared_sources.append(
            {
                "id": source_id,
                "title": source.get("title") or source_id,
                "url": source.get("url") or "",
                "label": label,
                "notes": notes,
                "passages": resolved_passages,
            }
        )

    return {
        "version": COMPARISON_VERSION,
        "claim": claim,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "sources": compared_sources,
    }


def edit_comparison(
    comparison: Mapping[str, Any],
    source_id: str,
    *,
    label: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Return a reviewed copy with a corrected source label and/or notes."""
    if label is not None and label not in LABELS:
        raise ValueError(f"invalid label: {label!r}")
    if notes is not None and not isinstance(notes, str):
        raise TypeError("notes must be a string")

    updated = deepcopy(comparison)
    for source in updated.get("sources", []):
        if source.get("id") == source_id:
            if label is not None:
                source["label"] = label
            if notes is not None:
                source["notes"] = notes
            source["reviewed_at"] = datetime.now(timezone.utc).isoformat()
            return updated
    raise ValueError(f"comparison has no source with id {source_id!r}")


def save_comparison(path: str | Path, comparison: Mapping[str, Any]) -> None:
    """Write a comparison atomically as JSON."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(comparison, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temporary_name, destination)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def load_comparison(path: str | Path) -> dict[str, Any]:
    """Load a comparison saved by :func:`save_comparison`."""
    with Path(path).open(encoding="utf-8") as saved_file:
        comparison = json.load(saved_file)
    if not isinstance(comparison, dict):
        raise TypeError("claim comparison must be a JSON object")
    if comparison.get("version") != COMPARISON_VERSION:
        raise ValueError("unsupported claim comparison version")
    if not isinstance(comparison.get("sources"), list):
        raise TypeError("claim comparison sources must be a list")
    return comparison


def resolve_passage(source_text: str, passage: Mapping[str, Any]) -> str:
    """Return the excerpt at its stored offsets, checking it still matches."""
    if not isinstance(source_text, str):
        raise TypeError("source text must be a string")
    reference = passage.get("reference", {})
    start = reference.get("start")
    end = reference.get("end")
    quote = passage.get("quote")
    if not isinstance(start, int) or not isinstance(end, int) or not isinstance(quote, str):
        raise TypeError("passage has an invalid reference")
    if start < 0 or end < start or source_text[start:end] != quote:
        raise ValueError("passage reference does not match source text")
    return source_text[start:end]


def export_markdown(comparison: Mapping[str, Any]) -> str:
    """Render a reviewed comparison with exact excerpts and source locations."""
    lines = ["# Claim comparison", "", f"**Claim:** {_escape_markdown(str(comparison['claim']))}", ""]
    for source in comparison.get("sources", []):
        title = _escape_markdown(str(source.get("title") or source.get("id", "Source")))
        lines.extend([f"## {title}", "", f"**Assessment:** `{source['label']}`"])
        if source.get("url"):
            lines.append(f"**Source:** {source['url']}")
        if source.get("notes"):
            lines.append(f"**Notes:** {_escape_markdown(source['notes'])}")
        passages = source.get("passages", [])
        if not passages:
            lines.extend(["", "No relevant passage was identified in this source."])
        else:
            lines.append("")
            for passage in passages:
                reference = passage["reference"]
                lines.append(
                    f"**{passage['stance']}** · lines {reference['line_start']}–{reference['line_end']} "
                    f"· character offsets [{reference['start']}, {reference['end']})"
                )
                lines.extend(f"> {part}" if part else ">" for part in passage["quote"].split("\n"))
                lines.append("")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _escape_markdown(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|>])", r"\\\1", value)
