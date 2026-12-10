"""Store researcher-authored notes alongside existing saved source records."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

MATRIX_VERSION = 1


@dataclass(frozen=True)
class MatrixSource:
    id: str
    title: str
    url: str
    viewpoint: str = ""
    evidence: str = ""
    notes: str = ""


@dataclass(frozen=True)
class SourceMatrix:
    run_id: str
    topic: str
    sources: list[MatrixSource]


def matrix_path(run_path: str | Path) -> Path:
    """Return the annotation sidecar path for a saved research project."""
    path = Path(run_path)
    return path.with_name(f"{path.stem}.source-matrix.json")


def _source_records(run: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    records = run.get("sources")
    if not isinstance(records, list):
        records = run.get("documents", run.get("results"))
    if not isinstance(records, list):
        raise TypeError("研究项目必须包含 sources 来源列表")

    output = []
    for index, record in enumerate(records, 1):
        if not isinstance(record, Mapping):
            raise TypeError(f"第 {index} 条来源必须是 JSON 对象")
        output.append(record)
    if not output:
        raise ValueError("研究项目中没有可对照的来源")
    return output


def build_matrix(
    run: Mapping[str, Any], source_ids: Sequence[str] | None = None
) -> SourceMatrix:
    """Create a matrix from the sources already stored in a research project."""
    if not isinstance(run, Mapping):
        raise TypeError("研究项目必须是 JSON 对象")

    sources = []
    seen: set[str] = set()
    for index, record in enumerate(_source_records(run), 1):
        source_id = record.get("id") or record.get("source_id") or f"source-{index}"
        if not isinstance(source_id, str) or not source_id:
            raise ValueError(f"第 {index} 条来源必须有非空 ID")
        if source_id in seen:
            raise ValueError(f"研究项目中的来源 ID 重复：{source_id}")
        seen.add(source_id)
        title = record.get("title") or record.get("name") or source_id
        url = record.get("url") or record.get("link") or ""
        sources.append(
            MatrixSource(
                source_id,
                title if isinstance(title, str) else str(title),
                url if isinstance(url, str) else str(url),
            )
        )

    if source_ids is not None:
        if isinstance(source_ids, (str, bytes)) or not isinstance(source_ids, Sequence):
            raise TypeError("来源筛选条件必须是来源 ID 列表")
        selected = list(source_ids)
        if not selected or any(not isinstance(value, str) or not value for value in selected):
            raise ValueError("来源筛选条件必须包含非空来源 ID")
        if len(selected) != len(set(selected)):
            raise ValueError("来源筛选条件中不能有重复 ID")
        by_id = {source.id: source for source in sources}
        missing = [source_id for source_id in selected if source_id not in by_id]
        if missing:
            raise ValueError(f"研究项目中没有这些来源：{', '.join(missing)}")
        sources = [by_id[source_id] for source_id in selected]

    run_id = run.get("run_id") or run.get("id") or ""
    topic = run.get("topic") or run.get("query") or run.get("question") or "未命名研究"
    return SourceMatrix(str(run_id), str(topic), sources)


def load_matrix(
    run_path: str | Path,
    run: Mapping[str, Any],
    source_ids: Sequence[str] | None = None,
) -> SourceMatrix:
    """Load sidecar annotations and join them to current source metadata."""
    matrix = build_matrix(run)
    sidecar = matrix_path(run_path)
    annotations: dict[str, Any] = {}
    if sidecar.exists():
        with sidecar.open(encoding="utf-8") as saved_file:
            data = json.load(saved_file)
        if not isinstance(data, dict):
            raise TypeError(f"{sidecar}: 来源矩阵必须是 JSON 对象")
        if data.get("version") != MATRIX_VERSION:
            raise ValueError(f"{sidecar}: 不支持的来源矩阵版本")
        annotations = data.get("sources")
        if not isinstance(annotations, dict):
            raise TypeError(f"{sidecar}: sources 必须是对象")

    populated = []
    for source in matrix.sources:
        raw = annotations.get(source.id, {})
        if not isinstance(raw, dict):
            raise TypeError(f"{sidecar}: 来源 {source.id} 的备注必须是对象")
        fields: dict[str, str] = {}
        for field_name in ("viewpoint", "evidence", "notes"):
            value = raw.get(field_name, "")
            if not isinstance(value, str):
                raise TypeError(f"{sidecar}: 来源 {source.id} 的 {field_name} 必须是文本")
            fields[field_name] = value
        populated.append(replace(source, **fields))

    if source_ids is not None:
        selected = build_matrix(run, source_ids).sources
        by_id = {source.id: source for source in populated}
        populated = [by_id[source.id] for source in selected]
    return replace(matrix, sources=populated)


def edit_source(
    matrix: SourceMatrix,
    source_id: str,
    *,
    viewpoint: str | None = None,
    evidence: str | None = None,
    notes: str | None = None,
) -> SourceMatrix:
    """Return a copy with the supplied source fields updated."""
    updates = {"viewpoint": viewpoint, "evidence": evidence, "notes": notes}
    for field_name, value in updates.items():
        if value is not None and not isinstance(value, str):
            raise TypeError(f"{field_name} 必须是文本")
    found = False
    sources = []
    for source in matrix.sources:
        if source.id == source_id:
            source = replace(
                source,
                **{name: value for name, value in updates.items() if value is not None},
            )
            found = True
        sources.append(source)
    if not found:
        raise ValueError(f"来源矩阵中没有来源：{source_id}")
    return replace(matrix, sources=sources)


def filter_matrix(
    matrix: SourceMatrix, *, viewpoint: str | None = None
) -> SourceMatrix:
    """Return matrix rows whose viewpoint contains the requested text.

    Matching is case-insensitive and treats the supplied value as a literal
    substring, so callers can quickly narrow a table without requiring exact
    wording from the researcher-authored annotations.
    """
    if viewpoint is None:
        return matrix
    if not isinstance(viewpoint, str):
        raise TypeError("观点筛选条件必须是文本")
    needle = viewpoint.strip().casefold()
    if not needle:
        raise ValueError("观点筛选条件不能为空")
    return replace(
        matrix,
        sources=[source for source in matrix.sources if needle in source.viewpoint.casefold()],
    )


def save_matrix(run_path: str | Path, matrix: SourceMatrix) -> None:
    """Save only researcher-authored fields in a sidecar next to the run JSON."""
    destination = matrix_path(run_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": MATRIX_VERSION,
        "run_id": matrix.run_id,
        "topic": matrix.topic,
        "sources": {
            source.id: {
                "viewpoint": source.viewpoint,
                "evidence": source.evidence,
                "notes": source.notes,
            }
            for source in matrix.sources
        },
    }
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(payload, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temporary_name, destination)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
