"""Read report conclusions, findings, and saved evidence from one local project."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..report_export import ReportEvidence, compose_report
from ..saved_runs import load_saved_run
from ..source_search.search import _run_id

NO_SAVED_EXCERPT = "未保存原文，仅可查看来源链接"


@dataclass(frozen=True)
class EvidenceSource:
    """A source and the evidence already saved with the current project."""

    number: int
    source_id: str
    title: str
    url: str
    excerpt: str
    status: str
    filename: str = ""
    physical_page: int | None = None
    saved_evidence: tuple[ReportEvidence, ...] = ()


@dataclass(frozen=True)
class ReportItem:
    """One conclusion or finding and sources explicitly associated with it."""

    kind: str
    number: int
    text: str
    source_numbers: tuple[int, ...]
    source_ids: tuple[str, ...]
    unresolved_source_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReportEvidenceReader:
    """Offline evidence view scoped to exactly one saved project file."""

    path: Path
    conclusions: tuple[ReportItem, ...]
    findings: tuple[ReportItem, ...]
    sources: tuple[EvidenceSource, ...]
    title: str = ""
    run_id: str = ""

    def conclusion(self, number: int) -> ReportItem:
        return _numbered_item(self.conclusions, number, "结论")

    def finding(self, number: int) -> ReportItem:
        return _numbered_item(self.findings, number, "发现")

    def citation(self, number: int) -> EvidenceSource:
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise ValueError("引用编号必须是正整数")
        try:
            return self.sources[number - 1]
        except IndexError as exc:
            raise KeyError(f"当前项目不存在引用编号：{number}") from exc

    def source(self, source_id: str) -> EvidenceSource:
        for source in self.sources:
            if source.source_id == source_id:
                return source
        raise KeyError(f"当前项目不存在来源 ID：{source_id}")

    def evidence_for_conclusion(self, number: int) -> tuple[EvidenceSource, ...]:
        item = self.conclusion(number)
        return tuple(self.citation(source_number) for source_number in item.source_numbers)

    def evidence_for_finding(self, number: int) -> tuple[EvidenceSource, ...]:
        item = self.finding(number)
        return tuple(self.citation(source_number) for source_number in item.source_numbers)


def _numbered_item(items: tuple[ReportItem, ...], number: int, label: str) -> ReportItem:
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ValueError(f"{label}编号必须是正整数")
    try:
        return items[number - 1]
    except IndexError as exc:
        raise KeyError(f"当前项目不存在{label}编号：{number}") from exc


def _source_ids(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if not isinstance(value, list):
        return ()
    result = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(item.strip())
        elif isinstance(item, dict):
            source_id = item.get("source_id") or item.get("id")
            if isinstance(source_id, str) and source_id.strip():
                result.append(source_id.strip())
    return tuple(dict.fromkeys(result))


def _conclusion_source_associations(project: dict[str, Any]) -> list[tuple[str, ...]]:
    raw = next(
        (project[key] for key in ("conclusions", "conclusion", "summary") if key in project),
        [],
    )
    values = raw if isinstance(raw, list) else [raw]
    associations: list[tuple[str, ...]] = []
    for item in values:
        if isinstance(item, str):
            if item.strip():
                associations.append(())
            continue
        if not isinstance(item, dict):
            continue
        text = next(
            (item[key] for key in ("text", "statement", "conclusion") if item.get(key)),
            None,
        )
        if isinstance(raw, list):
            if not isinstance(text, str) or not text.strip():
                continue
        elif not text:
            continue
        if not isinstance(text, str):
            if isinstance(raw, list):
                continue
            text = str(text).strip()
        if not text and (isinstance(raw, list) or not isinstance(item, dict)):
            continue
        ids = _source_ids(item.get("source_ids"))
        if not ids:
            ids = _source_ids(item.get("sources"))
        if not ids:
            ids = _source_ids(item.get("source_id"))
        associations.append(ids)
    return associations


def _saved_excerpt(source: dict[str, Any]) -> str:
    value = source.get("text", "")
    return value if isinstance(value, str) else ""


def _source_position(
    source_id: str, finding_evidence: Iterable[Any]
) -> tuple[str, int | None]:
    for evidence in finding_evidence:
        if evidence.source_id == source_id and (evidence.filename or evidence.physical_page):
            return evidence.filename, evidence.physical_page
    return "", None


def load_report_evidence(path: str | Path) -> ReportEvidenceReader:
    """Load one saved project and expose only evidence already stored in that file."""
    project_path = Path(path)
    project = load_saved_run(project_path)
    report = compose_report(project)
    report_title = next(
        (
            project[key].strip()
            for key in ("question", "topic", "query", "name", "title")
            if isinstance(project.get(key), str) and project[key].strip()
        ),
        "",
    )

    number_by_id = {source.id: source.number for source in report.sources}
    raw_by_id = {source["id"]: source for source in project["sources"]}
    all_finding_evidence = tuple(
        evidence for finding in report.findings for evidence in finding.evidence
    )
    evidence_by_source: dict[str, list[ReportEvidence]] = {}
    seen_evidence: set[tuple[str, str, int | None]] = set()
    for evidence in all_finding_evidence:
        key = (evidence.source_id, evidence.text, evidence.physical_page)
        if evidence.source_id not in number_by_id or key in seen_evidence:
            continue
        seen_evidence.add(key)
        evidence_by_source.setdefault(evidence.source_id, []).append(evidence)

    sources = []
    for source in report.sources:
        excerpt = _saved_excerpt(raw_by_id[source.id])
        saved_evidence = tuple(evidence_by_source.get(source.id, ()))
        filename, physical_page = _source_position(source.id, all_finding_evidence)
        sources.append(
            EvidenceSource(
                number=source.number,
                source_id=source.id,
                title=source.title,
                url=source.url,
                excerpt=excerpt,
                status="saved" if excerpt.strip() or saved_evidence else NO_SAVED_EXCERPT,
                filename=filename,
                physical_page=physical_page,
                saved_evidence=saved_evidence,
            )
        )

    explicit_conclusion_sources = _conclusion_source_associations(project)
    conclusions = []
    for index, text in enumerate(report.conclusions, 1):
        ids = (
            explicit_conclusion_sources[index - 1]
            if index <= len(explicit_conclusion_sources)
            else ()
        )
        valid_ids = tuple(source_id for source_id in ids if source_id in number_by_id)
        conclusions.append(
            ReportItem(
                kind="conclusion",
                number=index,
                text=text,
                source_numbers=tuple(number_by_id[source_id] for source_id in valid_ids),
                source_ids=valid_ids,
                unresolved_source_ids=tuple(
                    source_id for source_id in ids if source_id not in number_by_id
                ),
            )
        )

    findings = []
    for index, finding in enumerate(report.findings, 1):
        valid_ids = tuple(
            source_id for source_id in finding.source_ids if source_id in number_by_id
        )
        findings.append(
            ReportItem(
                kind="finding",
                number=index,
                text=finding.text,
                source_numbers=tuple(number_by_id[source_id] for source_id in valid_ids),
                source_ids=valid_ids,
                unresolved_source_ids=tuple(
                    source_id
                    for source_id in finding.source_ids
                    if source_id not in number_by_id
                ),
            )
        )

    return ReportEvidenceReader(
        path=project_path,
        conclusions=tuple(conclusions),
        findings=tuple(findings),
        sources=tuple(sources),
        title=report_title,
        run_id=_run_id(project, project_path),
    )
