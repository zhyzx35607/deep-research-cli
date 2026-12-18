"""Search saved report content without opening source URLs or changing files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..report_evidence_reader import ReportEvidenceReader, load_report_evidence

_CONTEXT_RADIUS = 60


@dataclass(frozen=True)
class SavedReportMatch:
    """One matching report title, conclusion, finding, or saved citation excerpt."""

    path: Path
    section: str
    number: int
    context: str
    title: str = ""
    run_id: str = ""
    report_title: str = ""
    citation_numbers: tuple[int, ...] = ()


def _first_match(text: str, keyword: str) -> tuple[int, int] | None:
    folded_keyword = keyword.casefold()
    folded_characters = []
    original_positions = []
    for index, character in enumerate(text):
        folded_character = character.casefold()
        folded_characters.append(folded_character)
        original_positions.extend([index] * len(folded_character))

    folded_text = "".join(folded_characters)
    search_from = 0
    while True:
        folded_start = folded_text.find(folded_keyword, search_from)
        if folded_start < 0:
            return None

        start = original_positions[folded_start]
        end = original_positions[folded_start + len(folded_keyword) - 1] + 1
        if text[start:end].casefold() == folded_keyword:
            return start, end
        search_from = folded_start + 1


def _context(text: str, start: int, end: int) -> str:
    excerpt_start = max(0, start - _CONTEXT_RADIUS)
    excerpt_end = min(len(text), end + _CONTEXT_RADIUS)
    excerpt = text[excerpt_start:excerpt_end]
    if excerpt_start:
        excerpt = "…" + excerpt
    if excerpt_end < len(text):
        excerpt += "…"
    return excerpt


def _report_files(directory: Path) -> tuple[Path, ...]:
    resolved_directory = directory.resolve()
    files = []
    seen = set()
    for path in sorted(directory.rglob("*.json")):
        try:
            resolved_path = path.resolve(strict=True)
            if not resolved_path.is_file() or not resolved_path.is_relative_to(resolved_directory):
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        if resolved_path in seen:
            continue
        seen.add(resolved_path)
        files.append(resolved_path)
    return tuple(files)


def load_saved_reports(
    directory: str | Path, run: str | Path | None = None
) -> tuple[ReportEvidenceReader, ...]:
    """Load valid local reports, optionally selecting one exact path or saved run ID."""
    report_directory = Path(directory)
    if not report_directory.is_dir():
        raise ValueError(f"报告目录不存在：{report_directory}")

    reports = []
    for path in _report_files(report_directory):
        try:
            report = load_report_evidence(path)
        except (OSError, UnicodeError, ValueError, TypeError, KeyError, IndexError):
            continue
        reports.append(report)

    if run is None:
        return tuple(reports)

    for candidate in (Path(run), report_directory / run):
        try:
            resolved_path = candidate.resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        for report in reports:
            if report.path == resolved_path:
                return (report,)

    selected_reports = tuple(report for report in reports if report.run_id == str(run))
    if len(selected_reports) > 1:
        raise ValueError(f"研究记录 ID 不唯一，请使用 JSON 文件路径：{run}")
    if not selected_reports:
        raise ValueError(f"未找到研究记录：{run}")
    return selected_reports


def search_saved_reports(
    directory: str | Path,
    keyword: str,
    run: str | Path | None = None,
    limit: int | None = None,
) -> tuple[SavedReportMatch, ...]:
    """Find saved report text under ``directory`` using only locally stored data."""
    if not isinstance(keyword, str):
        raise TypeError("搜索词必须是文本")
    keyword = keyword.strip()
    if not keyword:
        raise ValueError("搜索词不能为空")
    if limit is not None and (
        isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
    ):
        raise ValueError("结果上限必须是正整数")

    matches = []
    for report in load_saved_reports(directory, run=run):
        if _first_match(report.title, keyword) is not None:
            matches.append(
                SavedReportMatch(
                    path=report.path,
                    section="标题",
                    number=0,
                    context=report.title,
                    run_id=report.run_id,
                    report_title=report.title,
                )
            )

        for section, items in (
            ("结论", report.conclusions),
            ("发现", report.findings),
        ):
            for item in items:
                match = _first_match(item.text, keyword)
                if match is not None:
                    matches.append(
                        SavedReportMatch(
                            path=report.path,
                            section=section,
                            number=item.number,
                            context=_context(item.text, *match),
                            run_id=report.run_id,
                            report_title=report.title,
                            citation_numbers=item.source_numbers,
                        )
                    )

        for source in report.sources:
            matching_excerpt = next(
                (
                    (excerpt, match)
                    for excerpt in (source.excerpt, *(item.text for item in source.saved_evidence))
                    if (match := _first_match(excerpt, keyword)) is not None
                ),
                None,
            )
            if matching_excerpt is not None:
                excerpt, match = matching_excerpt
                matches.append(
                    SavedReportMatch(
                        path=report.path,
                        section="引用",
                        number=source.number,
                        context=_context(excerpt, *match),
                        title=source.title,
                        run_id=report.run_id,
                        report_title=report.title,
                        citation_numbers=(source.number,),
                    )
                )

    return tuple(matches[:limit])
