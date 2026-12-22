"""Compare Markdown report citations with a saved research source list."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from ..citation_check.core import _report_references_and_uses, _Source, _Use
from ..citation_reader.core import _anchor, _url
from ..report_evidence_reader.core import ReportEvidenceReader
from ..saved_runs import load_saved_run

_CITATION_DISPLAY = re.compile(
    r"\[(?:@?[\w][\w:.-]*|\d+)(?:\s*[,;，、]\s*@?[\w][\w:.-]*|\s*[,;，、]\s*\d+)*\]",
    re.UNICODE,
)
_MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|~$])")


@dataclass(frozen=True)
class SourceCoverageCitation:
    citation: str
    citation_key: str
    line: int
    column: int
    section: str
    context: str
    source_id: str = ""
    source_title: str = ""


@dataclass(frozen=True)
class SourceCoverageSource:
    source_id: str
    title: str
    citation_number: str = ""
    report_line: int = 0


@dataclass(frozen=True)
class SourceCoverage:
    report_path: str
    sources_path: str
    source_count: int
    used_citations: tuple[SourceCoverageCitation, ...] = field(default_factory=tuple)
    missing_citations: tuple[SourceCoverageCitation, ...] = field(default_factory=tuple)
    unreferenced_sources: tuple[SourceCoverageSource, ...] = field(default_factory=tuple)


def render_claim_source_coverage(reader: ReportEvidenceReader) -> str:
    """Render explicit saved-source associations for each report conclusion."""
    source_by_id = {source.source_id: source for source in reader.sources}
    conclusion_counts = {source.source_id: [] for source in reader.sources}
    unassociated = []
    lines = [
        "# 结论来源覆盖",
        "",
        f"项目：{_code_span(reader.path.name)}",
        f"研究主题：{_safe_text(reader.title) if reader.title else '未记录'}",
        "",
        (
            f"结论 {len(reader.conclusions)} 条；明确关联来源的结论 "
            f"{sum(bool(item.source_ids) for item in reader.conclusions)} 条；"
            f"未关联且未声明来源 ID 的结论 "
            f"{sum(not item.source_ids and not item.unresolved_source_ids for item in reader.conclusions)} 条；"
            f"含未解析来源 ID 的结论 "
            f"{sum(bool(item.unresolved_source_ids) for item in reader.conclusions)} 条。"
        ),
        "",
        "## 结论来源明细",
        "",
    ]

    if reader.conclusions:
        for item in reader.conclusions:
            lines.append(f"- 结论 {item.number}：{_safe_text(item.text)}")
            if item.source_ids:
                for source_id in item.source_ids:
                    source = source_by_id[source_id]
                    conclusion_counts[source_id].append(item.number)
                    lines.append(
                        f"  - 来源 ID {_code_span(source_id)}：{_safe_text(source.title)}。"
                    )
            if item.unresolved_source_ids:
                for source_id in item.unresolved_source_ids:
                    lines.append(
                        f"  - 未解析来源 ID {_code_span(source_id)}；项目来源清单中不存在此 ID。"
                    )
            if not item.source_ids and not item.unresolved_source_ids:
                unassociated.append(item)
                lines.append("  - 未显式关联任何来源 ID。")
    else:
        lines.append("项目尚未记录研究结论。")
    lines.append("")

    lines.extend(("## 未关联且未声明来源 ID 的结论", ""))
    if unassociated:
        lines.extend(
            f"- 结论 {item.number}：{_safe_text(item.text)}" for item in unassociated
        )
    else:
        lines.append("无。")
    lines.append("")

    lines.extend(("## 来源结论分布", ""))
    if reader.sources:
        for source in reader.sources:
            numbers = conclusion_counts[source.source_id]
            if numbers:
                conclusion_labels = "、".join(f"结论 {number}" for number in numbers)
                lines.append(
                    f"- 来源 ID {_code_span(source.source_id)}：{_safe_text(source.title)}；"
                    f"关联 {len(numbers)} 条（{conclusion_labels}）。"
                )
            else:
                lines.append(
                    f"- 来源 ID {_code_span(source.source_id)}：{_safe_text(source.title)}；"
                    "未关联任何结论。"
                )
    else:
        lines.append("项目尚未记录来源。")
    lines.append("")
    return "\n".join(lines)


def check_source_coverage(
    report_path: str | Path, sources_path: str | Path
) -> SourceCoverage:
    """Compare report targets, source IDs, and explicit saved citation numbers."""
    report_file = Path(report_path)
    sources_file = Path(sources_path)
    report_text = report_file.read_text(encoding="utf-8")
    saved_run = load_saved_run(sources_file)
    sources = saved_run["sources"]
    source_by_id = {source["id"]: source for source in sources}
    explicit_numbers_by_id = {
        source["id"]: _explicit_source_numbers(source) for source in sources
    }
    explicit_number_sources: dict[str, dict[str, dict]] = {}
    sources_by_url: dict[str, list[dict]] = {}
    sources_by_anchor: dict[str, list[dict]] = {}
    for source in sources:
        for number in explicit_numbers_by_id[source["id"]]:
            explicit_number_sources.setdefault(number, {})[source["id"]] = source
        if source["url"]:
            sources_by_url.setdefault(_url(source["url"]), []).append(source)
        sources_by_anchor.setdefault(_anchor(source["id"]), []).append(source)

    references, uses = _report_references_and_uses(report_text)
    references_by_key: dict[str, list[_Source]] = {}
    references_by_anchor: dict[str, list[_Source]] = {}
    for reference in references:
        key = _numeric_key(reference.key) or reference.key
        references_by_key.setdefault(key, []).append(reference)
        if reference.anchor:
            references_by_anchor.setdefault(_anchor(reference.anchor), []).append(reference)

    def resolve_numeric(key: str) -> dict | None:
        number = _numeric_key(key)
        if number is None:
            return None
        explicit_matches = explicit_number_sources.get(number)
        if explicit_matches is not None:
            if (
                len(explicit_matches) == 1
                and all(
                    explicit_numbers_by_id[source_id] == {number}
                    for source_id in explicit_matches
                )
            ):
                return next(iter(explicit_matches.values()))
            return None
        source = source_by_id.get(key)
        if source is not None and not explicit_numbers_by_id[source["id"]]:
            return source
        return None

    def resolve_key(key: str) -> dict | None:
        return resolve_numeric(key) if key.isdigit() else source_by_id.get(key)

    def resolve_target(url: str, anchor: str) -> dict | None:
        matches = (
            sources_by_url.get(_url(url), [])
            if url
            else sources_by_anchor.get(_anchor(anchor), [])
        )
        return matches[0] if len(matches) == 1 else None

    def resolve_reference(reference: _Source) -> dict | None:
        if reference.url or reference.anchor:
            return resolve_target(reference.url, reference.anchor)
        return resolve_key(reference.key)

    def resolve_references(candidates: list[_Source]) -> dict | None:
        matches = [resolve_reference(reference) for reference in candidates]
        if matches and matches[0] is not None and all(source is matches[0] for source in matches):
            return matches[0]
        return None

    def resolve_use(use: _Use) -> dict | None:
        if use.url:
            return resolve_target(use.url, "")
        if use.anchor:
            candidates = references_by_anchor.get(_anchor(use.anchor), [])
            if candidates:
                return resolve_references(candidates)
            return resolve_target("", use.anchor)
        candidates = references_by_key.get(_numeric_key(use.key) or use.key, [])
        if any(reference.url or reference.anchor for reference in candidates):
            return resolve_references(candidates)
        return resolve_key(use.key)

    references_by_source_id: dict[str, list[_Source]] = {}
    for reference in references:
        source = resolve_reference(reference)
        if source is not None:
            references_by_source_id.setdefault(source["id"], []).append(reference)

    used_ids: set[str] = set()
    used: list[SourceCoverageCitation] = []
    missing: list[SourceCoverageCitation] = []
    for use in uses:
        source = resolve_use(use)
        item = SourceCoverageCitation(
            citation=use.citation,
            citation_key=use.key,
            line=use.line,
            column=use.column,
            section=use.chapter,
            context=use.context,
            source_id=source["id"] if source else "",
            source_title=source["title"] if source else "",
        )
        if source is None:
            missing.append(item)
        else:
            used.append(item)
            used_ids.add(source["id"])

    unreferenced = []
    for source in sources:
        if source["id"] in used_ids:
            continue
        source_numbers = explicit_numbers_by_id[source["id"]]
        number = next(iter(source_numbers)) if len(source_numbers) == 1 else ""
        if not source_numbers and source["id"].isdigit():
            number = _numeric_key(source["id"]) or ""
        reference_line = 0
        matching_references = references_by_source_id.get(source["id"], [])
        if len(matching_references) == 1:
            reference = matching_references[0]
            number = _numeric_key(reference.key) or number
            reference_line = reference.line
        unreferenced.append(
            SourceCoverageSource(source["id"], source["title"], number, reference_line)
        )
    return SourceCoverage(
        report_path=str(report_file),
        sources_path=str(sources_file),
        source_count=len(sources),
        used_citations=tuple(used),
        missing_citations=tuple(missing),
        unreferenced_sources=tuple(unreferenced),
    )


def _numeric_key(value: str) -> str | None:
    normalized = value.strip()
    if not normalized.isascii() or not normalized.isdigit():
        return None
    return str(int(normalized))


def _explicit_source_numbers(source: dict) -> set[str]:
    numbers = set()
    for key in ("citation_number", "report_number", "source_number"):
        value = source.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            value = str(value)
        if isinstance(value, str) and (number := _numeric_key(value)) is not None:
            numbers.add(number)
    return numbers


def _code_span(value: str) -> str:
    normalized = " ".join(value.splitlines())
    longest = max((len(match.group()) for match in re.finditer(r"`+", normalized)), default=0)
    delimiter = "`" * (longest + 1)
    content = normalized
    if not content or content.startswith(("`", " ")) or content.endswith(("`", " ")):
        content = f" {content} "
    return f"{delimiter}{content}{delimiter}"


def _safe_text(value: str) -> str:
    normalized = " ".join(value.splitlines())
    escaped = escape(normalized)
    return _MARKDOWN_SPECIAL.sub(r"\\\1", escaped)


def _citation_text(value: str) -> str:
    normalized = " ".join(value.splitlines())
    if _CITATION_DISPLAY.fullmatch(normalized):
        return normalized
    return _safe_text(normalized)


def render_source_coverage_markdown(result: SourceCoverage) -> str:
    """Render a concise Markdown summary of source coverage."""
    lines = [
        "# 来源覆盖检查",
        "",
        f"报告：{_code_span(result.report_path)}",
        f"来源清单：{_code_span(result.sources_path)}",
        "",
        (
            f"保存来源 {result.source_count} 个；已匹配引用 {len(result.used_citations)} 处；"
            f"缺失引用 {len(result.missing_citations)} 处；"
            f"未引用来源 {len(result.unreferenced_sources)} 个。"
        ),
        "",
    ]

    if not result.used_citations and not result.missing_citations:
        lines.extend(("报告中没有检测到引用。", ""))
    if result.source_count == 0:
        lines.extend(("保存的研究 JSON 中没有来源。", ""))

    lines.extend(("## 已匹配引用", ""))
    if result.used_citations:
        for item in result.used_citations:
            lines.append(
                f"- {_code_span(item.citation_key)}（{_citation_text(item.citation)}）："
                f"第 {item.line} 行第 {item.column} 列，章节“{_safe_text(item.section)}”；"
                f"来源 ID {_code_span(item.source_id)}（{_safe_text(item.source_title)}）。"
            )
            if item.context:
                lines.append(f"  上下文：{_safe_text(item.context)}")
    else:
        lines.append("无。")
    lines.append("")

    lines.extend(("## 缺失来源的引用", ""))
    if result.missing_citations:
        for item in result.missing_citations:
            lines.append(
                f"- {_code_span(item.citation_key)}（{_citation_text(item.citation)}）："
                f"第 {item.line} 行第 {item.column} 列，章节“{_safe_text(item.section)}”；"
                "未匹配到保存来源。"
            )
            if item.context:
                lines.append(f"  上下文：{_safe_text(item.context)}")
    else:
        lines.append("无。")
    lines.append("")

    lines.extend(("## 未引用来源", ""))
    if result.unreferenced_sources:
        for source in result.unreferenced_sources:
            citation = f"{_code_span(f'[{source.citation_number}]')}；" if source.citation_number else ""
            location = f"；参考文献第 {source.report_line} 行" if source.report_line else ""
            lines.append(
                f"- {citation}来源 ID {_code_span(source.source_id)}："
                f"{_safe_text(source.title)}{location}。"
            )
    else:
        lines.append("无。")
    lines.append("")
    return "\n".join(lines)
