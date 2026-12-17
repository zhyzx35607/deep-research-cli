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
    filename: str = ""
    physical_page: int | None = None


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
    key = next(
        (name for name in ("sources", "documents", "results") if name in project),
        None,
    )
    records = project[key] if key is not None else []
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


def _local_pdf_findings(
    project: dict[str, Any], source_records: dict[str, dict[str, Any]]
) -> list[ReportFinding]:
    citations = project.get("local_pdf_citations", [])
    if not isinstance(citations, list):
        raise TypeError("研究项目中的 local_pdf_citations 必须是列表")

    findings = []
    for index, citation in enumerate(citations, 1):
        if not isinstance(citation, dict):
            raise TypeError(f"本地 PDF 引用 {index} 必须是对象")
        source_id = citation.get("source_id")
        page_number = citation.get("page")
        quote = citation.get("quote")
        finding_text = citation.get("finding")
        if (
            not isinstance(source_id, str)
            or not isinstance(page_number, int)
            or isinstance(page_number, bool)
            or page_number < 1
            or not isinstance(quote, str)
            or not quote.strip()
            or not isinstance(finding_text, str)
            or not finding_text.strip()
        ):
            raise ValueError(f"本地 PDF 引用 {index} 缺少有效的来源、页码、摘录或发现")

        source = source_records.get(source_id)
        if source is None or source.get("source_type") != "local_pdf":
            raise ValueError(f"本地 PDF 引用 {index} 指向不存在的 PDF 来源：{source_id}")
        page = next(
            (
                item
                for item in source.get("pages", [])
                if isinstance(item, dict) and item.get("number") == page_number
            ),
            None,
        )
        if page is None or not isinstance(page.get("text"), str) or quote not in page["text"]:
            raise ValueError(
                f"本地 PDF 引用 {index} 与来源 {source_id} 第 {page_number} 页原文不一致"
            )

        filename = str(source.get("filename") or citation.get("filename") or source["title"])
        evidence = ReportEvidence(source_id, quote, filename, page_number)
        findings.append(
            ReportFinding(
                finding_text.strip(),
                (source_id,),
                (evidence,),
            )
        )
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
    source_records_by_id: dict[str, dict[str, Any]] = {}
    used_ids: set[str] = set()
    for index, source in enumerate(records, 1):
        source_id = str(source.get("id") or source.get("source_id") or f"source-{index}")
        if source_id in used_ids:
            raise ValueError(f"研究项目中的来源 ID 必须唯一：{source_id}")
        used_ids.add(source_id)
        source_records_by_id[source_id] = source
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
    local_findings = _local_pdf_findings(project, source_records_by_id)
    findings.extend(local_findings)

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
        and (any(item.quotes for item in brief.findings) or bool(local_findings)),
    )
