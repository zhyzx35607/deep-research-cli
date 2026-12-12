"""Load saved research runs without making network requests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_saved_run(path: str | Path) -> dict[str, Any]:
    """Load a JSON research run and normalize its source records."""
    run_path = Path(path)
    with run_path.open(encoding="utf-8") as saved_file:
        run = json.load(saved_file)

    if not isinstance(run, dict) or not isinstance(run.get("sources"), list):
        raise TypeError("saved run must be a JSON object containing a sources list")

    sources = []
    for index, source in enumerate(run["sources"], start=1):
        if not isinstance(source, dict):
            raise TypeError(f"source {index} must be a JSON object")
        required = ("id", "title", "url")
        missing = [key for key in required if not isinstance(source.get(key), str)]
        if missing:
            raise ValueError(
                f"source {index} must contain string fields: {', '.join(missing)}"
            )
        text = source.get("text", "")
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise TypeError(f"source {index} text must be a string when present")
        sources.append({**source, **{key: source[key] for key in required}, "text": text})

    source_ids = [source["id"] for source in sources]
    if len(source_ids) != len(set(source_ids)):
        raise ValueError("source IDs must be unique within a saved run")

    return {**run, "sources": sources}
