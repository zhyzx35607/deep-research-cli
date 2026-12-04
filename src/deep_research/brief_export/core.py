"""Compose cited findings and caveats from a saved research run."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..claim_matrix.core import compare_run


@dataclass(frozen=True)
class BriefSource:
    id: str
    title: str
    url: str
    date: str
    number: int
    anchor: str


@dataclass(frozen=True)
class Quote:
    source_id: str
    text: str


@dataclass(frozen=True)
class Finding:
    statement: str
    quotes: list[Quote]


@dataclass(frozen=True)
class Caveat:
    reason: str
    quote: Quote


@dataclass(frozen=True)
class Brief:
    title: str
    question: str
    run_id: str
    sources: list[BriefSource]
    findings: list[Finding]
    caveats: list[Caveat]
    sections: frozenset[str]


_SECTIONS = frozenset({"question", "findings", "caveats", "sources"})
_TEXT_KEYS = ("text", "quote", "content", "body", "excerpt", "snippet", "summary")


def _source_text(record: dict[str, Any]) -> str:
    for key in _TEXT_KEYS:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            parts = [
                item if isinstance(item, str) else item.get("text") or item.get("quote", "")
                for item in value
                if isinstance(item, (str, dict))
            ]
            text = "\n".join(part.strip() for part in parts if part.strip())
            if text:
                return text
    return ""


def _source_records(run: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    key = next((name for name in ("sources", "documents", "results") if name in run), "sources")
    records = run.get(key, [])
    if not isinstance(records, list):
        raise TypeError("research run must contain a sources array")
    return key, [record for record in records if isinstance(record, dict)]


def _anchor(source_id: str, index: int, used: set[str]) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", source_id.lower()).strip("-")
    base = f"source-{slug or index}"
    anchor = base
    suffix = 2
    while anchor in used:
        anchor = f"{base}-{suffix}"
        suffix += 1
    used.add(anchor)
    return anchor


def _make_quote(source_id: str, text: str) -> Quote:
    return Quote(source_id=source_id, text=text.strip())


def compose_brief(
    run: dict[str, Any],
    *,
    title: str | None = None,
    sections: list[str] | None = None,
    source_ids: list[str] | None = None,
) -> Brief:
    """Group source excerpts into a brief without adding claims beyond the saved text."""
    if not isinstance(run, dict):
        raise TypeError("research run must be a JSON object")

    section_set = _SECTIONS if sections is None else frozenset(sections)
    unknown_sections = section_set - _SECTIONS
    if unknown_sections:
        raise ValueError(f"unknown brief section(s): {', '.join(sorted(unknown_sections))}")

    records_key, all_records = _source_records(run)
    source_ids_in_run = [
        str(record.get("id") or record.get("source_id") or f"source-{index}")
        for index, record in enumerate(all_records, 1)
    ]
    if len(set(source_ids_in_run)) != len(source_ids_in_run):
        raise ValueError("source IDs in the saved run must be unique")

    wanted = set(source_ids) if source_ids is not None else set(source_ids_in_run)
    unknown_sources = wanted - set(source_ids_in_run)
    if unknown_sources:
        raise ValueError(f"unknown source ID(s): {', '.join(sorted(unknown_sources))}")
    selected_records = [
        record for record, source_id in zip(all_records, source_ids_in_run) if source_id in wanted
    ]
    if not selected_records:
        raise ValueError("source selection contains no sources")

    sources: list[BriefSource] = []
    used_anchors: set[str] = set()
    for index, record in enumerate(selected_records, 1):
        source_id = str(record.get("id") or record.get("source_id") or f"source-{index}")
        anchor = _anchor(source_id, index, used_anchors)
        sources.append(
            BriefSource(
                id=source_id,
                title=str(record.get("title") or record.get("name") or source_id),
                url=str(record.get("url") or record.get("link") or ""),
                date=str(
                    record.get("publication_date")
                    or record.get("published_at")
                    or record.get("published")
                    or record.get("date")
                    or ""
                ),
                number=index,
                anchor=anchor,
            )
        )

    selected_run = dict(run)
    selected_run[records_key] = selected_records
    matrix = compare_run(selected_run)
    findings: list[Finding] = []
    caveats: list[Caveat] = []
    seen_caveats: set[tuple[str, str]] = set()
    for claim in matrix.claims:
        quotes: list[Quote] = []
        for source in matrix.sources:
            for evidence in claim.cells[source.id].evidence:
                quote = _make_quote(evidence.source_id, evidence.quote)
                if quote.text:
                    quotes.append(quote)
                    if evidence.status in {"uncertain", "contradiction"}:
                        key = (quote.source_id, quote.text)
                        if key not in seen_caveats:
                            reason = (
                                "Source language is uncertain"
                                if evidence.status == "uncertain"
                                else "Sources present conflicting evidence"
                            )
                            caveats.append(Caveat(reason=reason, quote=quote))
                            seen_caveats.add(key)
        if quotes:
            findings.append(Finding(statement=claim.text, quotes=quotes))

    # Keep useful excerpts even when a run has only a long paragraph or non-sentence fragments.
    if not findings:
        for source_id, record in zip(
            (source.id for source in sources), selected_records
        ):
            text = _source_text(record)
            if text:
                quote = _make_quote(source_id, text)
                findings.append(Finding(statement=text, quotes=[quote]))

    question = str(
        run.get("question") or run.get("topic") or run.get("query") or "Research question not recorded"
    ).strip()
    run_id = str(run.get("run_id") or run.get("id") or "")
    heading = title.strip() if title and title.strip() else f"Research brief: {question}"
    return Brief(
        title=heading,
        question=question,
        run_id=run_id,
        sources=sources,
        findings=findings,
        caveats=caveats,
        sections=section_set,
    )
