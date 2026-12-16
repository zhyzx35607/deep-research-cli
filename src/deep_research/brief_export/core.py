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
    quote: Quote | None = None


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
_UNRESOLVED_MARKERS = (
    "待核实",
    "待确认",
    "尚未确认",
    "尚未回答",
    "待补充",
    "需要进一步",
    "仍需",
    "不确定",
    "无法确认",
    "未知",
    "有待",
    "未解决",
    "没有给出",
    "未给出",
    "没有记载",
    "未记载",
    "没有说明",
    "未说明",
    "没有提供",
    "未提供",
    "缺少",
    "缺乏",
    # Saved projects may contain English source excerpts even when the brief
    # itself is rendered in Chinese.
    "TBD",
    "to be confirmed",
    "needs verification",
    "requires further",
    "unresolved",
    "unknown",
)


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


def _anchor_slug(source_id: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", source_id.lower()).strip("-")


def _anchor(source_id: str, index: int, used: set[str]) -> str:
    slug = _anchor_slug(source_id)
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


def _has_cjk(text: str) -> bool:
    return any("\u3400" <= char <= "\u9fff" for char in text)


def _split_source_sentences(text: str) -> list[str]:
    """Split saved excerpts for languages unsupported by claim_matrix's tokenizer."""
    normalized = re.sub(r"\r\n?", "\n", text).strip()
    if not normalized:
        return []
    # Include Chinese full stops, question/exclamation marks and line breaks.  A
    # semicolon is useful for concise notes but avoid splitting ordinary English
    # prose on every semicolon when claim_matrix already handles it.
    parts = re.split(r"(?<=[。！？!?])\s*|\n+", normalized)
    cleaned: list[str] = []
    for part in parts:
        candidate = re.sub(r"^\s*(?:[-*#>]\s*)+", "", part).strip().strip('"\'“”‘’ ')
        if not candidate:
            continue
        # A CJK sentence can be a single regex word, so use visible character
        # count instead of claim_matrix's English word threshold.
        if _has_cjk(candidate):
            if len(re.sub(r"\s+", "", candidate)) < 6 or candidate.endswith(("？", "?")):
                continue
            cleaned.append(candidate)
    return cleaned


def _fallback_findings(records: list[dict[str, Any]], source_ids: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for source_id, record in zip(source_ids, records):
        text = _source_text(record)
        if not text:
            continue
        sentences = _split_source_sentences(text)
        if not sentences:
            # English excerpts are already handled by claim_matrix.  Keep a
            # paragraph without sentence punctuation only when it is CJK, for
            # which claim_matrix cannot currently produce a claim.
            if _has_cjk(text):
                sentences = [text]
            else:
                continue
        for sentence in sentences:
            findings.append(Finding(statement=sentence, quotes=[_make_quote(source_id, sentence)]))
    return findings


def _normalise_statement(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).rstrip("。.!?！？")


def _unresolved_marker(text: str) -> str | None:
    """Return the first explicit unresolved marker in a saved excerpt."""
    lowered = text.lower()
    for marker in _UNRESOLVED_MARKERS:
        if marker in text or marker.lower() in lowered:
            return marker
    return None


def _resume_findings(
    run: dict[str, Any],
    source_ids: set[str],
    source_text_by_id: dict[str, str],
) -> tuple[list[Finding], list[Caveat]]:
    """Turn saved question-tree notes into findings with source-linked quotes."""
    session = run.get("resume_session")
    if not isinstance(session, dict):
        return [], []
    tree = session.get("question_tree")
    notes = session.get("notes")
    if not isinstance(tree, dict) or not isinstance(notes, list):
        return [], []

    questions = tree.get("questions", [])
    if not isinstance(questions, list):
        questions = []
    by_question = {
        str(question.get("id")): question
        for question in questions
        if isinstance(question, dict) and question.get("id")
    }
    saved_notes: list[dict[str, Any]] = []
    for note in notes:
        if not isinstance(note, dict):
            continue
        question_id = note.get("question_id")
        if isinstance(question_id, str) and isinstance(note.get("text"), str) and note["text"].strip():
            saved_notes.append(note)

    findings: list[Finding] = []
    caveats: list[Caveat] = []
    for note in saved_notes:
        question_id = note["question_id"]
        question = by_question.get(question_id, {})
        question_text = question.get("text") if isinstance(question, dict) else ""
        answer = str(note.get("text", "")).strip()
        statement = f"{question_text.strip()}：{answer}" if isinstance(question_text, str) and question_text.strip() else answer
        if note.get("is_addition") is True:
            statement = f"本次新增：{statement}"
        note_source_ids = note.get("source_ids", [])
        if not isinstance(note_source_ids, list):
            note_source_ids = []
        evidence_items = question.get("evidence", []) if isinstance(question, dict) else []
        evidence_by_source = {
            str(item.get("source_id")): item
            for item in evidence_items
            if isinstance(item, dict) and item.get("source_id")
        } if isinstance(evidence_items, list) else {}
        quotes: list[Quote] = []
        for source_id in note_source_ids:
            if not isinstance(source_id, str) or source_id not in source_ids:
                continue
            evidence = evidence_by_source.get(source_id, {})
            quote_text = evidence.get("quote") or evidence.get("summary") or source_text_by_id.get(source_id, "")
            if isinstance(quote_text, str) and quote_text.strip():
                quotes.append(_make_quote(source_id, quote_text))
        if not quotes:
            # Keep the note visible even when it was saved without linked evidence.
            fallback_source = next((item for item in note_source_ids if isinstance(item, str) and item in source_ids), None)
            if fallback_source and answer:
                quotes.append(_make_quote(fallback_source, answer))
        findings.append(Finding(statement=statement, quotes=quotes))
        if any(marker in answer for marker in _UNRESOLVED_MARKERS):
            quote = quotes[0] if quotes else None
            caveats.append(Caveat(reason="笔记标记为待核实", quote=quote))

    for question in questions:
        if not isinstance(question, dict):
            continue
        status = str(question.get("status") or "todo")
        if status == "answered":
            continue
        question_text = str(question.get("text") or "").strip()
        if not question_text:
            continue
        evidence_items = question.get("evidence", [])
        quote = None
        if isinstance(evidence_items, list):
            for evidence in evidence_items:
                if not isinstance(evidence, dict):
                    continue
                source_id = str(evidence.get("source_id") or "")
                text = evidence.get("quote") or evidence.get("summary") or ""
                if source_id in source_ids and isinstance(text, str) and text.strip():
                    quote = _make_quote(source_id, text)
                    break
        caveats.append(Caveat(reason=f"尚未回答的问题：{question_text}", quote=quote))
    return findings, caveats


def compose_brief(
    run: dict[str, Any],
    *,
    title: str | None = None,
    sections: list[str] | None = None,
    source_ids: list[str] | None = None,
) -> Brief:
    """Group source excerpts and saved session notes into a source-linked brief."""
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
    if not selected_records and source_ids is not None:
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

    findings: list[Finding] = []
    caveats: list[Caveat] = []
    seen_caveats: set[tuple[str, str]] = set()
    if selected_records:
        selected_run = dict(run)
        selected_run[records_key] = selected_records
        matrix = compare_run(selected_run)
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
                                    "来源表述存在不确定性"
                                    if evidence.status == "uncertain"
                                    else "来源之间的证据存在冲突"
                                )
                                caveats.append(Caveat(reason=reason, quote=quote))
                                seen_caveats.add(key)
            if quotes:
                findings.append(Finding(statement=claim.text, quotes=quotes))

    # claim_matrix currently tokenizes English prose. Add CJK sentences and
    # preserve unpunctuated excerpts so existing projects remain useful.
    selected_source_ids = [source.id for source in sources]
    fallback = _fallback_findings(selected_records, selected_source_ids)
    if not findings and not fallback:
        # Keep useful excerpts even when a run has one long English paragraph
        # or short fragments that do not satisfy claim_matrix's thresholds.
        fallback = [
            Finding(statement=text, quotes=[_make_quote(source_id, text)])
            for source_id, record in zip(selected_source_ids, selected_records)
            if (text := _source_text(record))
        ]
    seen_statements = {_normalise_statement(item.statement) for item in findings}
    for item in fallback:
        if _normalise_statement(item.statement) not in seen_statements:
            findings.append(item)
            seen_statements.add(_normalise_statement(item.statement))

    source_text_by_id = {
        source_id: _source_text(record)
        for source_id, record in zip(selected_source_ids, selected_records)
    }
    resume_findings, resume_caveats = _resume_findings(run, set(selected_source_ids), source_text_by_id)
    for item in resume_findings:
        if _normalise_statement(item.statement) not in seen_statements:
            findings.append(item)
            seen_statements.add(_normalise_statement(item.statement))
    caveats.extend(resume_caveats)

    # Preserve explicit uncertainty markers from saved excerpts.  The claim
    # matrix only creates caveats for its own uncertainty/contradiction status;
    # a project may instead contain a literal marker such as ``待核实`` in a
    # source quote or in a resume note.  Keep one caveat per cited quote so the
    # brief points back to the exact source text that needs follow-up.
    seen_caveats = {
        (caveat.quote.source_id, caveat.quote.text)
        for caveat in caveats
        if caveat.quote is not None
    }
    for finding in findings:
        quote_marker_found = False
        for quote in finding.quotes:
            marker = _unresolved_marker(quote.text)
            if marker is None:
                continue
            quote_marker_found = True
            key = (quote.source_id, quote.text)
            if key in seen_caveats:
                continue
            caveats.append(Caveat(reason=f"待核实：来源内容包含“{marker}”", quote=quote))
            seen_caveats.add(key)

        # Some saved findings are notes without a source quote.  Retain those
        # markers as uncited caveats rather than dropping an unresolved item.
        if not quote_marker_found:
            marker = _unresolved_marker(finding.statement)
            if marker is not None:
                key = ("", finding.statement)
                if key not in seen_caveats:
                    caveats.append(
                        Caveat(reason=f"待核实：来源内容包含“{marker}”", quote=None)
                    )
                    seen_caveats.add(key)

    question = str(
        run.get("question") or run.get("topic") or run.get("query") or "未记录研究问题"
    ).strip()
    run_id = str(run.get("run_id") or run.get("id") or "")
    heading = title.strip() if title and title.strip() else f"研究简报：{question}"
    return Brief(
        title=heading,
        question=question,
        run_id=run_id,
        sources=sources,
        findings=findings,
        caveats=caveats,
        sections=section_set,
    )
