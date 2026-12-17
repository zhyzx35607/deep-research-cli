"""Compare saved research runs without reading files or judging factual accuracy."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Literal

from .report_export import ResearchReport, compose_report, render_markdown

ChangeKind = Literal["added", "removed", "modified"]

_SECTIONS = (
    ("research-question", "研究问题"),
    ("conclusions", "研究结论"),
    ("findings", "证据与发现"),
    ("references", "参考文献"),
)
_CONTENT_FIELDS = (
    "text", "quote", "content", "body", "excerpt", "snippet", "summary", "pages",
)


@dataclass(frozen=True)
class SourceChange:
    """An original source record added, removed, or edited under a stable ID."""

    kind: ChangeKind
    source_id: str
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None


@dataclass(frozen=True)
class SectionChange:
    """A change to one standard research-report section."""

    kind: ChangeKind
    section: str
    before: str = ""
    after: str = ""


@dataclass(frozen=True)
class RunComparison:
    """Composed reports and independent snapshots of their original sources."""

    before: ResearchReport
    after: ResearchReport
    source_changes: tuple[SourceChange, ...]
    section_changes: tuple[SectionChange, ...]
    before_sources: tuple[dict[str, Any], ...]
    after_sources: tuple[dict[str, Any], ...]

    @property
    def has_changes(self) -> bool:
        return bool(self.source_changes or self.section_changes)


def _records(run: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    key = next((name for name in ("sources", "documents", "results") if name in run), None)
    return tuple(deepcopy(run[key])) if key else ()


def _source_map(
    report: ResearchReport, records: tuple[dict[str, Any], ...]
) -> dict[str, dict[str, Any]]:
    return {source.id: record for source, record in zip(report.sources, records)}


def _source_content(
    report: ResearchReport, records: tuple[dict[str, Any], ...]
) -> dict[str, dict[str, Any]]:
    return {
        source_id: {key: record[key] for key in _CONTENT_FIELDS if key in record}
        for source_id, record in _source_map(report, records).items()
    }


def _json_block(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=2)
    longest = max((len(match[0]) for match in re.finditer(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}json\n{text}\n{fence}"


def _report_markdown(report: ResearchReport, namespace: str) -> str:
    anchors = {anchor for anchor, _ in _SECTIONS}
    anchors.update(source.anchor for source in report.sources)
    markdown = render_markdown(report)
    markdown = re.sub(
        r'<a id="([^"]+)"></a>',
        lambda match: (
            f'<a id="{namespace}-{match[1]}"></a>' if match[1] in anchors else match[0]
        ),
        markdown,
    )
    return re.sub(
        r"\]\(#([^\s)]+)\)",
        lambda match: f"](#{namespace}-{match[1]})" if match[1] in anchors else match[0],
        markdown,
    )


def _section_texts(report: ResearchReport, namespace: str) -> dict[str, str]:
    markdown = _report_markdown(report, namespace)
    sections = {}
    for index, (anchor, label) in enumerate(_SECTIONS):
        marker = f'<a id="{namespace}-{anchor}"></a>\n## {label}\n'
        start = markdown.index(marker) + len(marker)
        end = len(markdown)
        if index + 1 < len(_SECTIONS):
            end = markdown.index(f'<a id="{namespace}-{_SECTIONS[index + 1][0]}"></a>')
        section = markdown[start:end].strip()
        sections[label] = re.sub(
            rf'<a id="{re.escape(namespace)}-[^"]+"></a>\s*', "", section
        ).strip()
    return sections


def _section_values(
    report: ResearchReport, records: tuple[dict[str, Any], ...]
) -> tuple[Any, ...]:
    findings = tuple(
        (
            finding.text,
            finding.source_ids,
            tuple(
                (
                    evidence.source_id,
                    evidence.text,
                    evidence.filename,
                    evidence.physical_page if evidence.physical_page is not None else 0,
                )
                for evidence in finding.evidence
            ),
        )
        for finding in report.findings
    )
    source_content = _source_content(report, records)
    ordered_source_content = tuple(
        (source.id, source_content[source.id]) for source in report.sources
    )
    references = tuple(
        (source.id, source.title, source.url, source.authors, source.date)
        for source in report.sources
    )
    return (
        report.question,
        report.conclusions,
        (findings, ordered_source_content),
        references,
    )


def compare_runs(before: dict[str, Any], after: dict[str, Any]) -> RunComparison:
    """Compare source IDs and report content, ignoring unrelated run metadata."""
    before_report = compose_report(before)
    after_report = compose_report(after)
    before_sources = _records(before)
    after_sources = _records(after)
    before_by_id = _source_map(before_report, before_sources)
    after_by_id = _source_map(after_report, after_sources)
    source_changes = []
    for source_id, record in before_by_id.items():
        if source_id not in after_by_id:
            source_changes.append(SourceChange("removed", source_id, before=record))
        elif record != after_by_id[source_id]:
            source_changes.append(
                SourceChange("modified", source_id, record, after_by_id[source_id])
            )
    source_changes.extend(
        SourceChange("added", source_id, after=record)
        for source_id, record in after_by_id.items()
        if source_id not in before_by_id
    )

    before_texts = _section_texts(before_report, "before")
    after_texts = _section_texts(after_report, "after")
    section_changes = []
    for (_, label), previous, current in zip(
        _SECTIONS,
        _section_values(before_report, before_sources),
        _section_values(after_report, after_sources),
    ):
        if previous != current:
            previous_text, current_text = before_texts[label], after_texts[label]
            if label == "证据与发现":
                previous_text += "\n\n原始来源内容：\n\n" + _json_block(
                    _source_content(before_report, before_sources)
                )
                current_text += "\n\n原始来源内容：\n\n" + _json_block(
                    _source_content(after_report, after_sources)
                )
            section_changes.append(SectionChange("modified", label, previous_text, current_text))
    return RunComparison(
        before_report,
        after_report,
        tuple(source_changes),
        tuple(section_changes),
        before_sources,
        after_sources,
    )


def _source_reference(report: ResearchReport, source_id: str, namespace: str) -> str:
    source = next(source for source in report.sources if source.id == source_id)
    return f"[{source.number}](#{namespace}-{source.anchor}) {source.title}\n\n{source.url}"


def _embedded_report(report: ResearchReport, namespace: str) -> str:
    markdown = _report_markdown(report, namespace)
    return re.sub(r"^(#{1,4}) ", r"##\1 ", markdown, flags=re.MULTILINE).rstrip()


def format_run_comparison_markdown(comparison: RunComparison) -> str:
    """Render changes and both complete reports with disjoint citation anchors."""
    lines = [
        "# 研究记录比较",
        "",
        "> 本报告仅描述两次保存记录的变化，不判断事实正误；变化不代表事实已被修正。",
        "",
    ]
    if not comparison.has_changes:
        lines.extend(("未发现来源或报告章节变化，两次研究结果的比较内容相同。", ""))
    for kind, label in (("added", "新增来源"), ("removed", "移除来源"), ("modified", "修改来源")):
        lines.extend((f"## {label}", ""))
        changes = [change for change in comparison.source_changes if change.kind == kind]
        if not changes:
            lines.extend((f"无{label}。", ""))
        for change in changes:
            lines.extend((f"### 来源 ID：{change.source_id}", ""))
            if change.before is not None:
                lines.extend((
                    "**之前（before）**", "",
                    _source_reference(comparison.before, change.source_id, "before"), "",
                ))
            if change.after is not None:
                lines.extend((
                    "**之后（after）**", "",
                    _source_reference(comparison.after, change.source_id, "after"), "",
                ))
            if kind == "modified":
                lines.extend((
                    "原始来源字段对照（仅说明记录变化）：", "",
                    "**之前**", "", _json_block(change.before), "",
                    "**之后**", "", _json_block(change.after), "",
                ))
    lines.extend(("## 变化章节", ""))
    if not comparison.section_changes:
        lines.extend(("未发现研究问题、研究结论、证据与发现或参考文献章节变化。", ""))
    for change in comparison.section_changes:
        lines.extend((
            f"### {change.section}（修改）", "",
            "**之前（before）**", "", change.before, "",
            "**之后（after）**", "", change.after, "",
        ))
    for namespace, label, report, records in (
        ("before", "之前研究", comparison.before, comparison.before_sources),
        ("after", "之后研究", comparison.after, comparison.after_sources),
    ):
        lines.extend((f"## {label}（{namespace}）", "", _embedded_report(report, namespace), ""))
        lines.extend(("### 完整原始来源记录", ""))
        if not records:
            lines.extend(("无原始来源记录。", ""))
        for source, record in zip(report.sources, records):
            lines.extend((
                f"#### 来源 ID：{source.id}", "",
                _source_reference(report, source.id, namespace), "", _json_block(record), "",
            ))
    return "\n".join(lines).rstrip() + "\n"
