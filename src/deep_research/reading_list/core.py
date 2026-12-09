"""Reading status for sources in saved research runs."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ..saved_runs import load_saved_run

STATUSES = ("待读", "阅读中", "已读")


def _sidecar(run_path: str | Path) -> Path:
    return Path(f"{run_path}.reading.json")


def _load_statuses(run_path: str | Path) -> dict[str, str]:
    path = _sidecar(run_path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"阅读清单格式错误：{path}") from error
    statuses = data.get("statuses") if isinstance(data, dict) else None
    if not isinstance(statuses, dict):
        raise TypeError(f"阅读清单必须包含状态对象：{path}")
    if any(not isinstance(key, str) or value not in STATUSES for key, value in statuses.items()):
        raise ValueError(f"阅读清单包含无效状态：{path}")
    return statuses


def _save_statuses(run_path: str | Path, statuses: dict[str, str]) -> None:
    path = _sidecar(run_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as temporary:
        temporary.write(json.dumps({"statuses": statuses}, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary.name, path)


def list_sources(run_path: str | Path, status: str | None = None) -> list[dict[str, Any]]:
    """Return a saved run's sources with their reading status, optionally filtered."""
    if status is not None and status not in STATUSES:
        raise ValueError(f"无效阅读状态：{status}；可选值：{'、'.join(STATUSES)}")
    run = load_saved_run(run_path)
    statuses = _load_statuses(run_path)
    sources = [
        {**source, "status": statuses.get(source["id"], "待读")} for source in run["sources"]
    ]
    return (
        sources if status is None else [source for source in sources if source["status"] == status]
    )


def update_status(run_path: str | Path, source_id: str, status: str) -> dict[str, Any]:
    """Set one source's status and return the updated source record."""
    if status not in STATUSES:
        raise ValueError(f"无效阅读状态：{status}；可选值：{'、'.join(STATUSES)}")
    run = load_saved_run(run_path)
    source = next((item for item in run["sources"] if item["id"] == source_id), None)
    if source is None:
        raise ValueError(f"研究项目中未找到来源：{source_id}")
    statuses = _load_statuses(run_path)
    statuses[source_id] = status
    _save_statuses(run_path, statuses)
    return {**source, "status": status}
