"""Compare text changes between two Markdown research reports."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

from .citation_check.core import (
    _ANCHOR,
    _HEADING,
    _MARKDOWN_REFERENCE_DEFINITION,
    _REFERENCE_HEADINGS,
    _normalize_url,
    _heading_name,
    _report_references_and_uses,
)

ChangeKind = Literal["added", "removed", "modified"]

_CONTENTS_HEADINGS = {"contents", "table of contents", "目录", "目次"}
_SOURCE_DIGEST_HEADINGS = {"source digest"}
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ANCHOR_LINE = re.compile(
    r"^\s*<a\s+[^>]*\bid=[\"'][^\"']+[\"'][^>]*>\s*</a>\s*$", re.IGNORECASE
)
_LIST_ITEM = re.compile(r"^\s*(?:[-+*]\s+|\d+[.)、]\s+)")
_CITATION_LINK = re.compile(
    r"\[(?P<key>@?[\w][\w:.-]*)\]\(\s*#(?:source|ref)-(?P<anchor>[^)\s]+)\s*\)",
    re.IGNORECASE,
)
_BRACKET_CITATION = re.compile(r"\[(@?[\w][\w:.-]*(?:\s*[,;，、]\s*@?[\w][\w:.-]*)*)\]")
_NUMBERED_SOURCE = re.compile(r"^\s*(?:[-*]\s*)?(?:\[\d+\]\s*|\d+[.)、:：]\s+|\[\d+\]:\s*)")


@dataclass(frozen=True)
class ParagraphChange:
    """A text paragraph added, removed, or modified within one report section."""

    kind: ChangeKind
    section: str
    before: str = ""
    after: str = ""


@dataclass(frozen=True)
class SourceChange:
    """A reference entry added, removed, or edited for a stable source identity."""

    kind: ChangeKind
    identity: str
    before: str = ""
    after: str = ""


@dataclass(frozen=True)
class ReportComparison:
    """Text-only comparison result for two Markdown reports."""

    before: Path
    after: Path
    paragraph_changes: tuple[ParagraphChange, ...]
    source_changes: tuple[SourceChange, ...]

    @property
    def has_changes(self) -> bool:
        return bool(self.paragraph_changes or self.source_changes)


@dataclass(frozen=True)
class _SourceEntry:
    identity: str
    key: str
    anchor: str
    url: str
    display: str


def _primary_heading_level(headings: list[tuple[int, str]]) -> int | None:
    if not headings:
        return None
    levels = [level for level, _ in headings]
    minimum = min(levels)
    if minimum == 1 and levels.count(1) == 1 and 2 in levels:
        return 2
    return minimum


def _report_paragraphs(text: str) -> dict[str, list[str]]:
    lines = text.splitlines()
    headings: list[tuple[int, str]] = []
    fence = ""
    for line in lines:
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        if heading := _HEADING.match(line):
            headings.append((len(heading[1]), heading[2].strip().strip("# ")))

    primary_level = _primary_heading_level(headings)
    sections: dict[str, list[str]] = {}
    current_section = "未分节"
    current_paragraph: list[str] = []
    skip_level = 0
    fence = ""

    def flush() -> None:
        if current_paragraph:
            paragraph = "\n".join(current_paragraph).strip()
            if paragraph:
                sections.setdefault(current_section, []).append(paragraph)
            current_paragraph.clear()

    for line in lines:
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            if not skip_level:
                if not line.strip():
                    flush()
                else:
                    current_paragraph.append(line.rstrip())
            continue
        if marker:
            fence = marker[1]
            if not skip_level:
                current_paragraph.append(line.rstrip())
            continue

        heading = _HEADING.match(line)
        if heading:
            flush()
            level, title = len(heading[1]), heading[2].strip().strip("# ")
            name = _heading_name(title)
            if skip_level and level <= skip_level:
                skip_level = 0
            if name in _CONTENTS_HEADINGS or name in _REFERENCE_HEADINGS:
                skip_level = level
                if primary_level is None or level <= primary_level:
                    current_section = "未分节"
                continue
            if name in _SOURCE_DIGEST_HEADINGS:
                skip_level = 0
            if skip_level:
                continue
            if primary_level is not None and level <= primary_level:
                current_section = title if level == primary_level else "未分节"
            elif primary_level is None:
                current_section = title
            continue

        if skip_level:
            continue
        if not line.strip() or _ANCHOR_LINE.match(line) or _MARKDOWN_REFERENCE_DEFINITION.match(line):
            flush()
            continue
        if _LIST_ITEM.match(line):
            flush()
            current_paragraph.append(line.rstrip())
        else:
            current_paragraph.append(line.rstrip())

    flush()
    return sections


def _source_identity(url: str, anchor: str, title: str) -> str | None:
    if url:
        return f"url:{_normalize_url(url)}"
    if anchor:
        return f"id:{anchor.casefold()}"
    normalized_title = " ".join(title.casefold().split())
    if normalized_title:
        return f"title:{normalized_title}"
    return None


def _source_display(source_line: str) -> str:
    display = _ANCHOR.sub("", source_line).replace("</a>", "").strip()
    display = re.sub(r"^\s{0,3}#{1,6}\s+", "", display)
    display = _NUMBERED_SOURCE.sub("", display)
    return display.strip(" \t.:：、")


def _report_sources(text: str) -> list[_SourceEntry]:
    lines = text.splitlines()
    references, _ = _report_references_and_uses(text)
    entries: list[_SourceEntry] = []
    for reference in references:
        identity = _source_identity(reference.url, reference.anchor, reference.title)
        if identity is None:
            continue
        source_line = (
            lines[reference.line - 1]
            if 0 < reference.line <= len(lines)
            else reference.title
        )
        entries.append(
            _SourceEntry(
                identity=identity,
                key=reference.key,
                anchor=reference.anchor,
                url=reference.url,
                display=_source_display(source_line),
            )
        )
    return entries


def _source_groups(text: str) -> tuple[dict[str, tuple[str, ...]], dict[str, str], dict[str, str]]:
    grouped: dict[str, set[str]] = {}
    key_to_identity: dict[str, str] = {}
    anchor_to_identity: dict[str, str] = {}
    for source in _report_sources(text):
        grouped.setdefault(source.identity, set()).add(source.display)
        key_to_identity[source.key] = source.identity
        if source.anchor:
            anchor_to_identity[source.anchor.casefold()] = source.identity
    return (
        {identity: tuple(sorted(displays)) for identity, displays in grouped.items()},
        key_to_identity,
        anchor_to_identity,
    )


def _paragraph_key(
    paragraph: str,
    key_to_identity: dict[str, str],
    anchor_to_identity: dict[str, str],
) -> str:
    text = " ".join(paragraph.split())

    def linked_citation(match: re.Match[str]) -> str:
        identity = anchor_to_identity.get(match.group("anchor").casefold())
        if identity is None:
            return "[citation]"
        return f"[source:{identity}]"

    text = _CITATION_LINK.sub(linked_citation, text)

    def citation(match: re.Match[str]) -> str:
        tokens = re.split(r"\s*[,;，、]\s*", match[1])
        identities = []
        for token in tokens:
            token = token.strip()
            identity = key_to_identity.get(token)
            if identity is None and not token.startswith("@"):
                identity = key_to_identity.get(token.lstrip("0") or "0")
            if identity:
                identities.append(f"source:{identity}")
            elif token.startswith("@"):
                identities.append(f"key:{token[1:].casefold()}")
            elif token.isdigit():
                identities.append("citation")
            else:
                identities.append(f"key:{token.casefold()}")
        return "[" + ",".join(sorted(identities)) + "]"

    return _BRACKET_CITATION.sub(citation, text)


def _paragraph_changes(
    before_sections: dict[str, list[str]],
    after_sections: dict[str, list[str]],
    before_keys: dict[str, str],
    after_keys: dict[str, str],
    before_anchors: dict[str, str],
    after_anchors: dict[str, str],
) -> tuple[ParagraphChange, ...]:
    changes: list[ParagraphChange] = []
    for section in dict.fromkeys((*before_sections, *after_sections)):
        before = before_sections.get(section, [])
        after = after_sections.get(section, [])
        before_keys_normalized = [
            _paragraph_key(item, before_keys, before_anchors) for item in before
        ]
        after_keys_normalized = [
            _paragraph_key(item, after_keys, after_anchors) for item in after
        ]
        matcher = SequenceMatcher(
            None,
            before_keys_normalized,
            after_keys_normalized,
            autojunk=False,
        )
        for operation, before_start, before_end, after_start, after_end in matcher.get_opcodes():
            if operation == "equal":
                continue
            before_block = before[before_start:before_end]
            after_block = after[after_start:after_end]
            paired = min(len(before_block), len(after_block))
            changes.extend(
                ParagraphChange("modified", section, before_block[index], after_block[index])
                for index in range(paired)
            )
            changes.extend(
                ParagraphChange("removed", section, before=value)
                for value in before_block[paired:]
            )
            changes.extend(
                ParagraphChange("added", section, after=value)
                for value in after_block[paired:]
            )
    return tuple(changes)


def _source_changes(
    before_sources: dict[str, tuple[str, ...]], after_sources: dict[str, tuple[str, ...]]
) -> tuple[SourceChange, ...]:
    changes = []
    for identity in sorted(before_sources.keys() | after_sources.keys()):
        before = "\n".join(before_sources.get(identity, ()))
        after = "\n".join(after_sources.get(identity, ()))
        if not before:
            changes.append(SourceChange("added", identity, after=after))
        elif not after:
            changes.append(SourceChange("removed", identity, before=before))
        elif before != after:
            changes.append(SourceChange("modified", identity, before=before, after=after))
    return tuple(changes)


def compare_reports(before: Path, after: Path) -> ReportComparison:
    """Compare Markdown paragraph and reference text between two report files.

    Citation labels are resolved against stable source URLs or reference anchors before
    matching, so renumbering a bibliography does not create paragraph or source changes.
    This function reports textual differences only; it does not evaluate factual accuracy.
    """
    before_path = Path(before)
    after_path = Path(after)
    before_text = before_path.read_text(encoding="utf-8")
    after_text = after_path.read_text(encoding="utf-8")
    before_sources, before_keys, before_anchors = _source_groups(before_text)
    after_sources, after_keys, after_anchors = _source_groups(after_text)
    return ReportComparison(
        before=before_path,
        after=after_path,
        paragraph_changes=_paragraph_changes(
            _report_paragraphs(before_text),
            _report_paragraphs(after_text),
            before_keys,
            after_keys,
            before_anchors,
            after_anchors,
        ),
        source_changes=_source_changes(before_sources, after_sources),
    )


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in text.splitlines())


def format_comparison_markdown(comparison: ReportComparison) -> str:
    """Format a report comparison as a Markdown text-change summary."""
    metadata = [
        "# 报告文本比较",
        "",
        f"- 对比前：`{comparison.before}`",
        f"- 对比后：`{comparison.after}`",
    ]
    if not comparison.has_changes:
        return "\n".join((*metadata, "", "未发现文本变化。", ""))

    labels = {"added": "新增", "removed": "删除", "modified": "修改"}
    lines = [
        *metadata,
        "",
        "仅列出文本变化；不判断内容的事实正确性。",
        "",
    ]
    if comparison.paragraph_changes:
        lines.extend(("## 段落变化", ""))
        for change in comparison.paragraph_changes:
            lines.extend((f"### {labels[change.kind]} · {change.section}", ""))
            if change.before:
                lines.extend(("**原文**", "", _quote(change.before), ""))
            if change.after:
                lines.extend(("**新文**", "", _quote(change.after), ""))
    if comparison.source_changes:
        lines.extend(("## 来源变化", ""))
        for change in comparison.source_changes:
            lines.extend((f"### {labels[change.kind]} · `{change.identity}`", ""))
            if change.before:
                lines.extend(("**原文**", "", _quote(change.before), ""))
            if change.after:
                lines.extend(("**新文**", "", _quote(change.after), ""))
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ParagraphChange",
    "ReportComparison",
    "SourceChange",
    "compare_reports",
    "format_comparison_markdown",
]
