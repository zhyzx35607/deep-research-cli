"""Compose a readable report from a saved research project."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..brief_export.core import compose_brief


@dataclass(frozen=True)
class ReportSource:
    id: str
    title: str
    url: str
    authors: str
    date: str
    number: int
    anchor: str


@dataclass(frozen=True)
class ReportEvidence:
    source_id: str
    text: str


@dataclass(frozen=True)
class ReportFinding:
    text: str
    source_ids: tuple[str, ...]
    evidence: tuple[ReportEvidence, ...]


@dataclass(frozen=True)
class ResearchReport:
    title: str
    project_id: str
    question: str
    conclusions: tuple[str, ...]
    findings: tuple[ReportFinding, ...]
    sources: tuple[ReportSource, ...]
    include_evidence: bool
    evidence_omitted: bool = False


_MISSING_SOURCE_FIELDS = (
    ("title", ("title", "name"), "标题"),
    ("authors", ("authors", "author"), "作者"),
    ("date", ("publication_date", "published_at", "published", "date", "source_date"), "发布日期"),
    ("url", ("url", "link"), "网址"),
)


def _source_records(project: dict[str, Any]) -> list[dict[str, Any]]:
    records = project.get("sources")
    if not isinstance(records, list):
        records = project.get("documents", project.get("results"))
    if not isinstance(records, list):
        raise TypeError("研究项目必须包含 sources 列表")
    if not all(isinstance(source, dict) for source in records):
        raise TypeError("研究项目中的每条来源都必须是对象")
    return records


def _field(record: dict[str, Any], names: tuple[str, ...]) -> Any:
    return next((record[name] for name in names if record.get(name)), None)


def _display_authors(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(author).strip() for author in value if str(author).strip())
    return str(value).strip() if value else ""


def _text_items(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        items = []
        for item in value:
            if isinstance(item, str):
                text = item
            elif isinstance(item, dict):
                text = _field(item, ("text", "statement", "conclusion"))
            else:
                text = None
            if isinstance(text, str) and text.strip():
                items.append(text.strip())
        return items
    if isinstance(value, dict):
        text = _field(value, ("text", "statement", "conclusion"))
        return [str(text).strip()] if text else []
    return []


def missing_source_fields(project: dict[str, Any]) -> list[dict[str, Any]]:
    """List source metadata gaps that should be reviewed before sharing a report."""
    if not isinstance(project, dict):
        raise TypeError("研究项目必须是 JSON 对象")

    missing_sources = []
    for index, source in enumerate(_source_records(project), 1):
        missing = [
            label
            for _, names, label in _MISSING_SOURCE_FIELDS
            if not _field(source, names)
        ]
        if missing:
            source_id = str(source.get("id") or source.get("source_id") or f"source-{index}")
            title = str(_field(source, ("title", "name")) or source_id)
            missing_sources.append({"id": source_id, "title": title, "missing": missing})
    return missing_sources


def _project_items(project: dict[str, Any], keys: tuple[str, ...]) -> list[str]:
    for key in keys:
        if key in project:
            return _text_items(project[key])
    return []


def _resume_findings(
    project: dict[str, Any], source_ids: set[str]
) -> list[ReportFinding]:
    session = project.get("resume_session")
    if not isinstance(session, dict):
        return []
    tree = session.get("question_tree")
    notes = session.get("notes")
    if not isinstance(tree, dict) or not isinstance(notes, list):
        return []

    questions = tree.get("questions", [])
    if not isinstance(questions, list):
        return []
    latest_notes: dict[str, dict[str, Any]] = {}
    for note in notes:
        if not isinstance(note, dict):
            continue
        question_id = note.get("question_id")
        text = note.get("text")
        if isinstance(question_id, str) and isinstance(text, str) and text.strip():
            latest_notes[question_id] = note

    findings = []
    for question in questions:
        if not isinstance(question, dict):
            continue
        question_id = question.get("id")
        note = latest_notes.get(question_id)
        if note is None:
            continue

        note_source_ids = note.get("source_ids", [])
        if not isinstance(note_source_ids, list):
            note_source_ids = []
        question_evidence = question.get("evidence", [])
        if not isinstance(question_evidence, list):
            question_evidence = []
        evidence_by_source = {
            evidence.get("source_id"): evidence
            for evidence in question_evidence
            if isinstance(evidence, dict)
            and isinstance(evidence.get("source_id"), str)
            and evidence.get("source_id") in source_ids
        }
        cited_ids = tuple(
            dict.fromkeys(
                source_id
                for source_id in note_source_ids
                if isinstance(source_id, str) and source_id in evidence_by_source
            )
        )
        evidence = tuple(
            ReportEvidence(source_id, evidence_by_source[source_id]["quote"])
            for source_id in cited_ids
            if isinstance(evidence_by_source[source_id].get("quote"), str)
            and evidence_by_source[source_id]["quote"].strip()
        )

        question_text = question.get("text")
        answer = note["text"].strip()
        finding_text = (
            f"{question_text.strip()}：{answer}"
            if isinstance(question_text, str) and question_text.strip()
            else answer
        )
        findings.append(ReportFinding(finding_text, cited_ids, evidence))
    return findings


def compose_report(
    project: dict[str, Any],
    *,
    title: str | None = None,
    include_evidence: bool = True,
) -> ResearchReport:
    """Build sections and source-linked evidence without inventing conclusions."""
    if not isinstance(project, dict):
        raise TypeError("研究项目必须是 JSON 对象")

    records = _source_records(project)
    brief = compose_brief(project)
    sources: list[ReportSource] = []
    used_ids: set[str] = set()
    for index, source in enumerate(records, 1):
        source_id = str(source.get("id") or source.get("source_id") or f"source-{index}")
        if source_id in used_ids:
            raise ValueError(f"研究项目中的来源 ID 必须唯一：{source_id}")
        used_ids.add(source_id)
        source_brief = next((item for item in brief.sources if item.id == source_id), None)
        sources.append(
            ReportSource(
                id=source_id,
                title=str(_field(source, ("title", "name")) or source_id),
                url=str(_field(source, ("url", "link")) or ""),
                authors=_display_authors(_field(source, ("authors", "author"))),
                date=str(_field(source, ("publication_date", "published_at", "published", "date", "source_date")) or ""),
                number=index,
                anchor=source_brief.anchor if source_brief else f"source-{index}",
            )
        )

    source_ids = {source.id for source in sources}
    findings: list[ReportFinding] = []
    for item in brief.findings:
        evidence = tuple(
            ReportEvidence(quote.source_id, quote.text)
            for quote in item.quotes
            if quote.text and quote.source_id in source_ids
        )
        cited_ids = tuple(dict.fromkeys(quote.source_id for quote in evidence))
        findings.append(ReportFinding(item.statement, cited_ids, evidence))
    findings.extend(_resume_findings(project, source_ids))

    conclusions = _project_items(project, ("conclusions", "conclusion", "summary"))
    question = str(project.get("question") or project.get("topic") or project.get("query") or "未记录研究问题").strip()
    project_id = str(project.get("run_id") or project.get("id") or "")
    report_title = title.strip() if title and title.strip() else f"研究报告：{question}"
    return ResearchReport(
        title=report_title,
        project_id=project_id,
        question=question,
        conclusions=tuple(conclusions),
        findings=tuple(findings),
        sources=tuple(sources),
        include_evidence=include_evidence,
        evidence_omitted=not include_evidence
        and any(item.quotes for item in brief.findings),
    )
