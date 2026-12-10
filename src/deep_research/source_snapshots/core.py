"""Save readable source snapshots beside a research run."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ..retrieval import fetch_source


def _load_run(run_path: str | Path) -> tuple[Path, dict[str, Any]]:
    path = Path(run_path).resolve()
    with path.open(encoding="utf-8") as saved_file:
        run = json.load(saved_file)
    if not isinstance(run, dict) or not isinstance(run.get("sources"), list):
        raise TypeError("研究项目必须是包含 sources 列表的 JSON 对象")
    for index, source in enumerate(run["sources"], start=1):
        if not isinstance(source, dict):
            raise TypeError(f"第 {index} 条来源必须是 JSON 对象")
        if not isinstance(source.get("id"), str) or not isinstance(source.get("url"), str):
            raise TypeError(f"第 {index} 条来源必须包含字符串 id 和 url")
    return path, run


def _source_by_id(run: dict[str, Any], source_id: str) -> dict[str, Any]:
    source = next(
        (record for record in run["sources"] if record["id"] == source_id), None
    )
    if source is None:
        raise ValueError(f"研究项目中没有 ID 为 {source_id!r} 的来源")
    return source


def _snapshot_path(run_path: Path, source_id: str) -> Path:
    filename = quote(source_id, safe="") + ".md"
    return run_path.with_name(run_path.name + ".snapshots") / filename


def _recorded_snapshot_path(
    run_path: Path, source_id: str, metadata: dict[str, Any]
) -> Path:
    recorded_path = metadata.get("path")
    if isinstance(recorded_path, str) and recorded_path:
        path = Path(recorded_path)
        return path if path.is_absolute() else run_path.parent / path
    return _snapshot_path(run_path, source_id)


def _saved_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.",
            suffix=".tmp", delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)
            json.dump(data, temp_file, ensure_ascii=False, indent=2)
            temp_file.write("\n")
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def _snapshot_markdown(source: dict[str, Any], saved_at: str, text: str) -> str:
    title = str(source.get("title") or source["id"]).strip()
    url = source["url"]
    return f"# {title}\n\n原始链接：<{url}>\n\n保存时间：{saved_at}\n\n---\n\n{text.rstrip()}\n"


def _save_source_snapshot(
    run_path: Path,
    run: dict[str, Any],
    source: dict[str, Any],
    text: str,
) -> dict[str, Any]:
    if not text.strip():
        raise ValueError(f"来源 {source['id']!r} 没有可保存的正文")
    saved_at = _saved_at()
    snapshot_path = _snapshot_path(run_path, source["id"])
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot_path.write_text(
        _snapshot_markdown(source, saved_at, text), encoding="utf-8"
    )
    relative_path = snapshot_path.relative_to(run_path.parent).as_posix()
    source["snapshot"] = {
        "path": relative_path,
        "saved_at": saved_at,
        "url": source["url"],
        "title": str(source.get("title") or source["id"]),
    }
    _write_json(run_path, run)
    return source["snapshot"]


def add_web_source(run_path: str | Path, url: str) -> dict[str, Any]:
    """Fetch a public web page, add it to a saved run, and save its text snapshot."""
    path, run = _load_run(run_path)
    fetched = fetch_source(url)
    existing_ids = {source["id"] for source in run["sources"]}
    source_number = len(run["sources"]) + 1
    source_id = f"source-{source_number}"
    while source_id in existing_ids:
        source_number += 1
        source_id = f"source-{source_number}"
    source = {"id": source_id, **fetched}
    run["sources"].append(source)
    _save_source_snapshot(path, run, source, fetched["text"])
    return source


def save_snapshot(run_path: str | Path, source_id: str) -> dict[str, Any]:
    """Save the readable text already stored in a source record, without networking."""
    path, run = _load_run(run_path)
    source = _source_by_id(run, source_id)
    text = source.get("text")
    if not isinstance(text, str):
        raise TypeError(f"来源 {source_id!r} 必须包含字符串正文")
    return _save_source_snapshot(path, run, source, text)


def list_snapshots(run_path: str | Path) -> list[dict[str, Any]]:
    """Return source records with an existing local snapshot."""
    path, run = _load_run(run_path)
    snapshots = []
    for source in run["sources"]:
        metadata = source.get("snapshot")
        if isinstance(metadata, dict) and _recorded_snapshot_path(
            path, source["id"], metadata
        ).is_file():
            snapshots.append(
                {
                    "id": source["id"],
                    "title": str(metadata.get("title") or source.get("title") or source["id"]),
                    "url": str(metadata.get("url") or source["url"]),
                    "saved_at": str(metadata.get("saved_at") or ""),
                    "path": str(metadata.get("path") or ""),
                }
            )
    return snapshots


def open_snapshot(run_path: str | Path, source_id: str) -> str:
    """Read a source's local snapshot as Markdown."""
    path, run = _load_run(run_path)
    source = _source_by_id(run, source_id)
    metadata = source.get("snapshot")
    if metadata is None:
        raise ValueError(f"来源 {source_id!r} 尚未保存快照")
    if not isinstance(metadata, dict):
        raise TypeError(f"来源 {source_id!r} 的快照元数据必须是 JSON 对象")
    snapshot_path = _recorded_snapshot_path(path, source_id, metadata)
    try:
        return snapshot_path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ValueError(f"来源 {source_id!r} 的本地快照文件不存在") from error


def export_snapshot(
    run_path: str | Path, source_id: str, output: str | Path
) -> Path:
    """Export one local snapshot as a standalone Markdown reading copy."""
    rendered = open_snapshot(run_path, source_id)
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    return output_path
