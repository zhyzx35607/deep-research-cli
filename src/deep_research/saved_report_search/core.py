"""Search saved report content without opening source URLs or changing files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..report_evidence_reader import load_report_evidence

_CONTEXT_RADIUS = 60


@dataclass(frozen=True)
class SavedReportMatch:
    """One matching conclusion, finding, or saved citation excerpt."""

    path: Path
    section: str
    number: int
    context: str
    title: str = ""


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


def search_saved_reports(
    directory: str | Path, keyword: str
) -> tuple[SavedReportMatch, ...]:
    """Find saved report text under ``directory`` using only locally stored data."""
    if not isinstance(keyword, str):
        raise TypeError("搜索词必须是文本")
    keyword = keyword.strip()
    if not keyword:
        raise ValueError("搜索词不能为空")

    report_directory = Path(directory)
    if not report_directory.is_dir():
        raise ValueError(f"报告目录不存在：{report_directory}")

    matches = []
    for path in _report_files(report_directory):
        try:
            report = load_report_evidence(path)
        except (OSError, UnicodeError, ValueError, TypeError, KeyError, IndexError):
            continue

        for section, items in (
            ("结论", report.conclusions),
            ("发现", report.findings),
        ):
            for item in items:
                match = _first_match(item.text, keyword)
                if match is not None:
                    matches.append(
                        SavedReportMatch(
                            path=path,
                            section=section,
                            number=item.number,
                            context=_context(item.text, *match),
                        )
                    )

        for source in report.sources:
            match = _first_match(source.excerpt, keyword)
            if match is not None:
                matches.append(
                    SavedReportMatch(
                        path=path,
                        section="引用",
                        number=source.number,
                        context=_context(source.excerpt, *match),
                        title=source.title,
                    )
                )

    return tuple(matches)
