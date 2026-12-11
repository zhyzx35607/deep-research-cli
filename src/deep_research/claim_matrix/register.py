"""Manage researcher-authored claims and their source evidence."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .core import Source

REGISTER_VERSION = 1
_DIRECTIONS = {
    "support": "support",
    "supports": "support",
    "支持": "support",
    "支持该主张": "support",
    "oppose": "oppose",
    "opposes": "oppose",
    "反对": "oppose",
    "反驳": "oppose",
    "disputes": "oppose",
    "contradiction": "oppose",
    "contradicts": "oppose",
}


@dataclass(frozen=True)
class LinkedEvidence:
    source_id: str
    direction: str


@dataclass(frozen=True)
class TrackedClaim:
    id: str
    text: str
    evidence: tuple[LinkedEvidence, ...] = ()


@dataclass(frozen=True)
class ClaimRegister:
    run_id: str
    topic: str
    claims: list[TrackedClaim]
    sources: list[Source]


def claim_matrix_path(run_path: str | Path) -> Path:
    """Return the project-local claim matrix sidecar path."""
    path = Path(run_path)
    return path.with_name(f"{path.stem}.claim-matrix.json")


def _read_json(path: str | Path) -> dict[str, Any]:
    source_path = Path(path)
    try:
        data = json.loads(source_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"研究项目 JSON 格式错误：{source_path}") from error
    if not isinstance(data, dict):
        raise TypeError(f"研究项目必须是 JSON 对象：{source_path}")
    return data


def _source_records(run: Mapping[str, Any]) -> list[Source]:
    records = run.get("sources")
    if not isinstance(records, list):
        records = run.get("documents", run.get("results", []))
    if not isinstance(records, list):
        raise TypeError("研究项目的 sources 必须是来源列表")

    sources = []
    seen: set[str] = set()
    for index, record in enumerate(records, 1):
        if not isinstance(record, Mapping):
            raise TypeError(f"第 {index} 条来源必须是 JSON 对象")
        source_id = record.get("id") or record.get("source_id") or f"source-{index}"
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError(f"第 {index} 条来源必须有非空 ID")
        source_id = source_id.strip()
        if source_id in seen:
            raise ValueError(f"研究项目中的来源 ID 重复：{source_id}")
        seen.add(source_id)
        title = record.get("title") or record.get("name") or source_id
        url = record.get("url") or record.get("link") or ""
        sources.append(
            Source(
                source_id,
                title if isinstance(title, str) else str(title),
                url if isinstance(url, str) else str(url),
            )
        )
    return sources


def _parse_claims(raw_claims: Any, sidecar: Path) -> list[TrackedClaim]:
    if not isinstance(raw_claims, list):
        raise TypeError(f"{sidecar}: claims 必须是数组")
    claims = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_claims, 1):
        if not isinstance(raw, Mapping):
            raise TypeError(f"{sidecar}: 第 {index} 条主张必须是对象")
        claim_id = raw.get("id")
        text = raw.get("text")
        evidence = raw.get("evidence", [])
        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValueError(f"{sidecar}: 第 {index} 条主张缺少 ID")
        if claim_id in seen:
            raise ValueError(f"{sidecar}: 主张 ID 重复：{claim_id}")
        seen.add(claim_id)
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{sidecar}: 主张 {claim_id} 的文本不能为空")
        if not isinstance(evidence, list):
            raise TypeError(f"{sidecar}: 主张 {claim_id} 的 evidence 必须是数组")
        links = []
        source_ids: set[str] = set()
        for link in evidence:
            if not isinstance(link, Mapping):
                raise TypeError(f"{sidecar}: 主张 {claim_id} 的来源关联必须是对象")
            source_id = link.get("source_id")
            direction = link.get("direction")
            if not isinstance(source_id, str) or not source_id:
                raise ValueError(f"{sidecar}: 主张 {claim_id} 的来源 ID 无效")
            if source_id in source_ids:
                raise ValueError(f"{sidecar}: 主张 {claim_id} 的来源关联重复：{source_id}")
            source_ids.add(source_id)
            if not isinstance(direction, str) or direction not in {"support", "oppose"}:
                raise ValueError(f"{sidecar}: 主张 {claim_id} 的证据方向无效：{direction!r}")
            links.append(LinkedEvidence(source_id, direction))
        claims.append(TrackedClaim(claim_id, text.strip(), tuple(links)))
    return claims


def load_claim_register(run_path: str | Path) -> ClaimRegister:
    """Load claims from the sidecar and attach metadata from the research run."""
    run = _read_json(run_path)
    sources = _source_records(run)
    sidecar = claim_matrix_path(run_path)
    run_id = run.get("run_id") or run.get("id") or ""
    topic = run.get("topic") or run.get("query") or run.get("question") or "未命名研究"
    claims: list[TrackedClaim] = []
    if sidecar.exists():
        data = _read_json(sidecar)
        if data.get("version") != REGISTER_VERSION:
            raise ValueError(f"{sidecar}: 不支持的主张对照表版本")
        claims = _parse_claims(data.get("claims"), sidecar)
        known_sources = {source.id for source in sources}
        for claim in claims:
            missing = [
                link.source_id
                for link in claim.evidence
                if link.source_id not in known_sources
            ]
            if missing:
                raise ValueError(
                    f"主张 {claim.id} 引用了研究项目中不存在的来源：{', '.join(missing)}"
                )
        if data.get("run_id") and str(data["run_id"]) != str(run_id):
            raise ValueError(f"{sidecar}: 该主张表属于其他研究项目")
    return ClaimRegister(str(run_id), str(topic), claims, sources)


def _save_claims(run_path: str | Path, register: ClaimRegister) -> None:
    destination = claim_matrix_path(run_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": REGISTER_VERSION,
        "run_id": register.run_id,
        "topic": register.topic,
        "claims": [
            {
                "id": claim.id,
                "text": claim.text,
                "evidence": [
                    {"source_id": item.source_id, "direction": item.direction}
                    for item in claim.evidence
                ],
            }
            for claim in register.claims
        ],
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


def _required_text(value: str, label: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label}必须是文本")
    text = value.strip()
    if not text:
        raise ValueError(f"{label}不能为空")
    return text


def add_claim(run_path: str | Path, text: str) -> TrackedClaim:
    """Add a claim and persist it in the project sidecar."""
    text = _required_text(text, "主张")
    register = load_claim_register(run_path)
    used_numbers = [
        int(claim.id[1:])
        for claim in register.claims
        if claim.id.startswith("C") and claim.id[1:].isdigit()
    ]
    claim_id = f"C{max(used_numbers, default=0) + 1:02d}"
    claim = TrackedClaim(claim_id, text)
    updated = ClaimRegister(
        register.run_id, register.topic, [*register.claims, claim], register.sources
    )
    _save_claims(run_path, updated)
    return claim


def edit_claim(run_path: str | Path, claim_id: str, text: str) -> TrackedClaim:
    """Replace a claim's wording while preserving its linked sources."""
    claim_id = _required_text(claim_id, "主张 ID")
    text = _required_text(text, "主张")
    register = load_claim_register(run_path)
    found: TrackedClaim | None = None
    claims = []
    for claim in register.claims:
        if claim.id == claim_id:
            claim = TrackedClaim(claim.id, text, claim.evidence)
            found = claim
        claims.append(claim)
    if found is None:
        raise ValueError(f"研究项目中没有主张：{claim_id}")
    _save_claims(
        run_path, ClaimRegister(register.run_id, register.topic, claims, register.sources)
    )
    return found


def link_evidence(
    run_path: str | Path,
    claim_id: str,
    source_id: str,
    direction: str,
) -> TrackedClaim:
    """Link an existing project source as support or opposition for a claim."""
    claim_id = _required_text(claim_id, "主张 ID")
    source_id = _required_text(source_id, "来源 ID")
    if not isinstance(direction, str):
        raise TypeError("证据方向必须是文本")
    normalized_direction = _DIRECTIONS.get(direction.strip().casefold())
    if normalized_direction is None:
        raise ValueError("证据方向必须是“支持”或“反对”")

    register = load_claim_register(run_path)
    if source_id not in {source.id for source in register.sources}:
        raise ValueError(f"研究项目中没有来源：{source_id}")
    found: TrackedClaim | None = None
    claims = []
    for claim in register.claims:
        if claim.id == claim_id:
            evidence = [item for item in claim.evidence if item.source_id != source_id]
            evidence.append(LinkedEvidence(source_id, normalized_direction))
            claim = TrackedClaim(claim.id, claim.text, tuple(evidence))
            found = claim
        claims.append(claim)
    if found is None:
        raise ValueError(f"研究项目中没有主张：{claim_id}")
    _save_claims(
        run_path, ClaimRegister(register.run_id, register.topic, claims, register.sources)
    )
    return found
