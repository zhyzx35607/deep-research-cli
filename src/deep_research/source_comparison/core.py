"""Compare selected sources from one saved research project."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ..claim_matrix import ClaimMatrix, compare_run


def compare_selected_sources(
    run: Mapping[str, Any], source_ids: Sequence[str]
) -> ClaimMatrix:
    """Build a topic-grouped comparison for selected sources in a saved run."""
    if not isinstance(run, Mapping):
        raise TypeError("research project must be a JSON object")
    if isinstance(source_ids, (str, bytes)) or not isinstance(source_ids, Sequence):
        raise TypeError("source IDs must be a sequence of strings")

    selected_ids = list(source_ids)
    if len(selected_ids) < 2:
        raise ValueError("select at least two source IDs")
    if any(not isinstance(source_id, str) or not source_id for source_id in selected_ids):
        raise ValueError("source IDs must be non-empty strings")
    if len(selected_ids) != len(set(selected_ids)):
        raise ValueError("source IDs must be unique")

    records = run.get("sources")
    if not isinstance(records, list):
        records = run.get("documents", run.get("results"))
    if not isinstance(records, list):
        raise TypeError("research project must contain a sources list")

    sources_by_id: dict[str, dict[str, Any]] = {}
    for index, source in enumerate(records, start=1):
        if not isinstance(source, dict):
            raise TypeError(f"source {index} must be a JSON object")
        source_id = source.get("id") or source.get("source_id")
        if not isinstance(source_id, str) or not source_id:
            continue
        if source_id in sources_by_id:
            raise ValueError(f"duplicate source ID in research project: {source_id}")
        sources_by_id[source_id] = source

    missing_ids = [source_id for source_id in selected_ids if source_id not in sources_by_id]
    if missing_ids:
        raise ValueError(f"unknown source IDs: {', '.join(missing_ids)}")

    selected_run = {
        **run,
        "sources": [sources_by_id[source_id] for source_id in selected_ids],
    }
    return compare_run(selected_run)
