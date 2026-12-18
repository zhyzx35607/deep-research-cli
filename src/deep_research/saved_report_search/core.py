"""Search saved report content without opening source URLs or changing files."""

from __future__ import annotations

import json
import re
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from ..report_evidence_reader import ReportEvidenceReader, load_report_evidence

_CONTEXT_RADIUS = 60


@dataclass(frozen=True)
class SavedReportMatch:
    """One matching report title, conclusion, finding, or saved report passage."""

    path: Path
    section: str
    number: int
    context: str
    title: str = ""
    run_id: str = ""
    report_title: str = ""
    citation_numbers: tuple[int, ...] = ()
    line_number: int = 0
    is_markdown: bool = False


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


def _report_files(
    directory: Path, extensions: tuple[str, ...] = (".json",)
) -> tuple[Path, ...]:
    resolved_directory = directory.resolve()
    files = []
    seen = set()
    supported_extensions = {extension.casefold() for extension in extensions}
    for path in sorted(directory.rglob("*")):
        if path.suffix.casefold() not in supported_extensions:
            continue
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


def _json_string_lines(path: Path) -> tuple[tuple[str, int], ...]:
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ()

    decoder = json.JSONDecoder()
    line_starts = [0]
    line_starts.extend(index + 1 for index, character in enumerate(source) if character == "\n")
    strings = []
    index = 0
    while index < len(source):
        if source[index] != '"':
            index += 1
            continue
        try:
            value, end = decoder.raw_decode(source, index)
        except json.JSONDecodeError:
            index += 1
            continue
        if isinstance(value, str):
            following = end
            while following < len(source) and source[following].isspace():
                following += 1
            if following >= len(source) or source[following] != ":":
                line_number = bisect_right(line_starts, index)
                strings.append((value, line_number))
        index = end
    return tuple(strings)


def _json_source_line(
    path: Path,
    text: str,
    keyword: str,
    source_strings: tuple[tuple[str, int], ...] | None = None,
) -> int:
    if source_strings is None:
        source_strings = _json_string_lines(path)
    matching_lines = [line_number for source_text, line_number in source_strings if text in source_text]
    return matching_lines[0] if matching_lines else 0


def _markdown_heading(line: str) -> str | None:
    heading = re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
    if heading is None:
        return None
    return heading.group(2).strip()


def _markdown_source_matches(path: Path, keyword: str) -> tuple[SavedReportMatch, ...]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return ()

    setext_headings: dict[int, str] = {}
    for index, line in enumerate(lines):
        if re.fullmatch(r" {0,3}(?:=+|-+)\s*", line) and index:
            previous = index - 1
            if lines[previous].strip() and _markdown_heading(lines[previous]) is None:
                setext_headings[previous] = lines[previous].strip()

    current_heading = "正文"
    report_title = ""
    matches = []
    fenced = False
    fence_marker = ""
    fence_length = 0
    for index, line in enumerate(lines):
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fenced:
            if (
                fence is not None
                and fence.group(1)[0] == fence_marker
                and len(fence.group(1)) >= fence_length
                and not fence.group(2).strip()
            ):
                fenced = False
            continue
        if fence is not None and not (
            fence.group(1)[0] == "`" and "`" in fence.group(2)
        ):
            fenced = True
            fence_marker = fence.group(1)[0]
            fence_length = len(fence.group(1))
            continue

        heading = None if fenced else _markdown_heading(line)
        if heading is None and not fenced and index in setext_headings:
            heading = setext_headings[index]
        if heading is not None:
            current_heading = heading
            if not report_title:
                report_title = heading

        match = _first_match(line, keyword)
        if match is None:
            continue
        matches.append(
            SavedReportMatch(
                path=path,
                section=current_heading,
                number=0,
                context=_context(line, *match),
                report_title=report_title,
                line_number=index + 1,
                is_markdown=True,
            )
        )
    return tuple(matches)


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

    report_directory = Path(directory)
    json_reports = load_saved_reports(report_directory)
    markdown_paths = _report_files(report_directory, (".md", ".markdown"))
    markdown_set = set(markdown_paths)

    if run is not None:
        selected_json = None
        for candidate in (Path(run), report_directory / run):
            try:
                resolved_path = candidate.resolve()
            except (OSError, RuntimeError, ValueError):
                continue
            selected_json = next(
                (report for report in json_reports if report.path == resolved_path), None
            )
            if selected_json is not None:
                break

        if selected_json is not None:
            json_reports = (selected_json,)
            markdown_paths = ()
        else:
            selected_by_id = tuple(report for report in json_reports if report.run_id == str(run))
            if len(selected_by_id) > 1:
                raise ValueError(f"研究记录 ID 不唯一，请使用 JSON 文件路径：{run}")
            if selected_by_id:
                json_reports = selected_by_id
                markdown_paths = ()
            else:
                selected_markdown = None
                for candidate in (Path(run), report_directory / run):
                    try:
                        resolved_path = candidate.resolve()
                    except (OSError, RuntimeError, ValueError):
                        continue
                    if resolved_path in markdown_set:
                        selected_markdown = resolved_path
                        break
                if selected_markdown is None:
                    raise ValueError(f"未找到研究记录：{run}")
                json_reports = ()
                markdown_paths = (selected_markdown,)

    matches = []
    for report in json_reports:
        source_strings = _json_string_lines(report.path)
        if _first_match(report.title, keyword) is not None:
            matches.append(
                SavedReportMatch(
                    path=report.path,
                    section="标题",
                    number=0,
                    context=report.title,
                    run_id=report.run_id,
                    report_title=report.title,
                    line_number=_json_source_line(
                        report.path, report.title, keyword, source_strings
                    ),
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
                            line_number=_json_source_line(
                                report.path, item.text, keyword, source_strings
                            ),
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
                        line_number=_json_source_line(
                            report.path, excerpt, keyword, source_strings
                        ),
                    )
                )

    for path in markdown_paths:
        matches.extend(_markdown_source_matches(path, keyword))

    return tuple(matches[:limit])
