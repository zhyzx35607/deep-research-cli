"""Compare text changes between two Markdown research reports."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher, unified_diff
from functools import cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from .citation_check.core import (
    _ANCHOR,
    _HEADING,
    _MARKDOWN_LINK,
    _MARKDOWN_REFERENCE_DEFINITION,
    _REFERENCE_HEADINGS,
    _SETEXT_HEADING,
    _heading_name,
    _normalize_url,
    _report_references_and_uses,
)
from .citation_check.core import _LIST_ITEM as _CITATION_LIST_ITEM

ChangeKind = Literal["added", "removed", "modified"]

_CONTENTS_HEADINGS = {"contents", "table of contents", "目录", "目次"}
_SOURCE_DIGEST_HEADINGS = {"source digest"}
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ANCHOR_LINE = re.compile(
    r"^\s*<a\s+[^>]*\bid=[\"'][^\"']+[\"'][^>]*>\s*</a>\s*$", re.IGNORECASE
)
_LIST_ITEM = re.compile(r"^\s*(?:[-+*]\s+|\d+[.)、]\s+)")
_LIST_ITEM_MATCH_RATIO = 0.75
_CITATION_LINK = re.compile(
    r"\[(?P<key>@?[\w][\w:.-]*)\]\(\s*#(?:source|ref)-(?P<anchor>[^)\s]+)\s*\)",
    re.IGNORECASE,
)
_BRACKET_CITATION = re.compile(r"\[(@?[\w][\w:.-]*(?:\s*[,;，、]\s*@?[\w][\w:.-]*)*)\]")
_NUMBERED_SOURCE = re.compile(r"^\s*(?:[-*]\s*)?(?:\[\d+\]\s*|\d+[.)、:：]\s+|\[\d+\]:\s*)")
_NAMED_REFERENCE_DEFINITION = re.compile(
    r'^ {0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))'
    r'(?:\s+(?:"[^"]*"|\'[^\']*\'|\([^)]*\)))?\s*$'
)
_SOURCE_URL = re.compile(r"(?:https?://|file://)[^\s<>\"']+", re.IGNORECASE)
_INLINE_CODE = re.compile(r"(`+).*?\1")
_SECTION_OCCURRENCE = re.compile(r"\s*[（(]第\s*\d+\s*次[）)]$")


@dataclass(frozen=True)
class ParagraphChange:
    """A text paragraph added, removed, or modified within one report section."""

    kind: ChangeKind
    section: str
    before: str = ""
    after: str = ""
    before_location: tuple[int, int] | None = None
    after_location: tuple[int, int] | None = None


@dataclass(frozen=True)
class CommonParagraph:
    """A paragraph present in both reports, with its location in each file."""

    section: str
    before: str
    after: str
    before_location: tuple[int, int]
    after_location: tuple[int, int]


@dataclass(frozen=True)
class SourceChange:
    """A reference entry added, removed, or edited for a stable source identity."""

    kind: ChangeKind
    identity: str
    before: str = ""
    after: str = ""
    before_locations: tuple[int, ...] = ()
    after_locations: tuple[int, ...] = ()


@dataclass(frozen=True)
class CitationRenumbering:
    """Citation labels changed for an otherwise unchanged source entry."""

    identity: str
    before_keys: tuple[str, ...]
    after_keys: tuple[str, ...]
    before_locations: tuple[int, ...] = ()
    after_locations: tuple[int, ...] = ()


@dataclass(frozen=True)
class SectionChange:
    """A report section added, removed, or modified in content."""

    kind: ChangeKind
    before: str = ""
    after: str = ""
    unified_diff: str = field(default="", compare=False)


@dataclass(frozen=True)
class TitleChange:
    """A report title added, removed, or edited."""

    kind: ChangeKind
    before: str = ""
    after: str = ""


@dataclass(frozen=True)
class ReportComparison:
    """Text-only comparison result for two Markdown reports."""

    before: Path
    after: Path
    paragraph_changes: tuple[ParagraphChange, ...]
    source_changes: tuple[SourceChange, ...]
    section_changes: tuple[SectionChange, ...] = ()
    title_change: TitleChange | None = None
    common_paragraphs: tuple[CommonParagraph, ...] = ()
    citation_renumberings: tuple[CitationRenumbering, ...] = ()

    @property
    def has_changes(self) -> bool:
        return bool(
            self.paragraph_changes
            or self.source_changes
            or self.section_changes
            or self.title_change
        )


@dataclass(frozen=True)
class _ReportText:
    title: str
    sections: dict[str, list[str]]
    paragraph_locations: dict[str, list[tuple[int, int]]]
    title_section: str | None


@dataclass(frozen=True)
class _SourceEntry:
    identity: str
    key: str
    anchor: str
    url: str
    display: str
    line: int


def _primary_heading_level(headings: list[tuple[int, str]]) -> int | None:
    if not headings:
        return None
    levels = [level for level, _ in headings]
    minimum = min(levels)
    if minimum == 1 and levels.count(1) == 1 and 2 in levels:
        return 2
    return minimum


def _markdown_heading(lines: list[str], index: int) -> tuple[int, str, bool] | None:
    line = lines[index]
    if heading := _HEADING.match(line):
        return len(heading[1]), heading[2].strip().strip("# "), False
    if (
        not line.strip()
        or line.startswith(("    ", "\t"))
        or index + 1 >= len(lines)
        or (
            _CITATION_LIST_ITEM.match(line)
            and _heading_name(line.strip()) not in _REFERENCE_HEADINGS
        )
    ):
        return None
    if setext := _SETEXT_HEADING.match(lines[index + 1]):
        return (1 if setext[1].startswith("=") else 2), line.strip(), True
    return None


def _report_text(text: str) -> _ReportText:
    lines = text.splitlines()
    headings: list[tuple[int, str]] = []
    fence = ""
    for index, line in enumerate(lines):
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        if heading := _markdown_heading(lines, index):
            headings.append(heading[:2])

    primary_level = _primary_heading_level(headings)
    report_title = ""
    if (
        headings
        and headings[0][0] == 1
        and sum(level == 1 for level, _ in headings) == 1
        and _heading_name(headings[0][1])
        not in _CONTENTS_HEADINGS | _REFERENCE_HEADINGS | _SOURCE_DIGEST_HEADINGS
    ):
        report_title = headings[0][1]
    title_section = report_title if report_title and primary_level == 1 else None
    if not headings:
        title_section = "未分节"
    sections: dict[str, list[str]] = {}
    paragraph_locations: dict[str, list[tuple[int, int]]] = {}
    section_occurrences: dict[str, int] = {}
    used_section_names: set[str] = set()
    current_section = "未分节"
    base_section = current_section
    nested_sections: dict[int, str] = {}
    current_paragraph: list[str] = []
    current_paragraph_lines: list[int] = []
    skip_level = 0
    setext_underline_line = 0
    fence = ""

    def unique_section(base: str) -> str:
        occurrence = section_occurrences.get(base, 0)
        while True:
            occurrence += 1
            if occurrence == 1:
                section = base
            else:
                components = base.split(" / ")
                components[-1] = f"{components[-1]}（第 {occurrence} 次）"
                section = " / ".join(components)
            if section not in used_section_names:
                section_occurrences[base] = occurrence
                used_section_names.add(section)
                return section

    def flush() -> None:
        if current_paragraph:
            paragraph = "\n".join(current_paragraph).strip()
            if paragraph:
                sections.setdefault(current_section, []).append(paragraph)
                paragraph_locations.setdefault(current_section, []).append(
                    (current_paragraph_lines[0], current_paragraph_lines[-1])
                )
            current_paragraph.clear()
            current_paragraph_lines.clear()

    for line_number, line in enumerate(lines, start=1):
        if line_number == setext_underline_line:
            continue
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            if not skip_level:
                if not line.strip():
                    flush()
                else:
                    current_paragraph.append(line.rstrip())
                    current_paragraph_lines.append(line_number)
            continue
        if marker:
            fence = marker[1]
            if not skip_level:
                current_paragraph.append(line.rstrip())
                current_paragraph_lines.append(line_number)
            continue

        heading = _markdown_heading(lines, line_number - 1)
        if heading:
            flush()
            level, heading_title, is_setext = heading
            if is_setext:
                setext_underline_line = line_number + 1
            name = _heading_name(heading_title)
            if skip_level and level <= skip_level:
                skip_level = 0
            if name in _CONTENTS_HEADINGS or name in _REFERENCE_HEADINGS:
                skip_level = level
                if primary_level is None or level <= primary_level:
                    current_section = unique_section("未分节")
                    base_section = current_section
                    nested_sections.clear()
                continue
            if name in _SOURCE_DIGEST_HEADINGS:
                skip_level = 0
            if skip_level:
                continue
            if primary_level is not None and level <= primary_level:
                current_section = (
                    unique_section(heading_title)
                    if level == primary_level
                    else "未分节"
                )
                base_section = current_section
                nested_sections.clear()
                if level == primary_level:
                    sections.setdefault(current_section, [])
            elif primary_level is None:
                current_section = unique_section(heading_title)
                base_section = current_section
                sections.setdefault(current_section, [])
            else:
                nested_sections = {
                    depth: title for depth, title in nested_sections.items() if depth < level
                }
                nested_sections[level] = heading_title
                current_section = unique_section(
                    " / ".join((base_section, *nested_sections.values()))
                )
                sections.setdefault(current_section, [])
            continue

        if skip_level:
            continue
        if not line.strip() or _ANCHOR_LINE.match(line) or _MARKDOWN_REFERENCE_DEFINITION.match(line):
            flush()
            continue
        if _LIST_ITEM.match(line):
            flush()
            current_paragraph.append(line.rstrip())
            current_paragraph_lines.append(line_number)
        else:
            current_paragraph.append(line.rstrip())
            current_paragraph_lines.append(line_number)

    flush()
    if title_section and not sections.get(title_section):
        sections.pop(title_section, None)
    return _ReportText(report_title, sections, paragraph_locations, title_section)


def _source_identity(url: str, anchor: str, title: str) -> str | None:
    if url:
        parts = urlsplit(url.strip())
        if parts.scheme.casefold() == "file":
            normalized = urlunsplit(
                ("file", parts.netloc.casefold(), parts.path.rstrip("/"), parts.query, "")
            )
            return f"url:{normalized}"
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
        source_line = (
            lines[reference.line - 1]
            if 0 < reference.line <= len(lines)
            else reference.title
        )
        source_url = reference.url
        if not source_url and (file_url := _SOURCE_URL.search(source_line)):
            source_url = file_url[0].rstrip(".,;:，。；]})")
        identity = _source_identity(source_url, reference.anchor, reference.title)
        if identity is None:
            continue
        entries.append(
            _SourceEntry(
                identity=identity,
                key=reference.key,
                anchor=reference.anchor,
                url=source_url,
                display=_source_display(source_line),
                line=reference.line,
            )
        )

    known_line_identities = {(entry.line, entry.identity) for entry in entries}
    fence = ""
    for line_number, line in enumerate(lines, start=1):
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue

        definition = _NAMED_REFERENCE_DEFINITION.match(line)
        searchable = _INLINE_CODE.sub(lambda match: " " * len(match[0]), line)
        line_urls: set[str] = set()

        def add_url(raw_url: str, current_line: int, urls: set[str]) -> None:
            source_url = raw_url.rstrip(".,;:!?，。；：！？、]})")
            try:
                scheme = urlsplit(source_url).scheme.casefold()
            except ValueError:
                return
            if scheme not in {"http", "https", "file"}:
                return
            identity = _source_identity(source_url, "", "")
            if identity is None or (current_line, identity) in known_line_identities:
                return
            urls.add(source_url)

        if definition:
            add_url(definition[2] or definition[3] or "", line_number, line_urls)
        else:
            for link in _MARKDOWN_LINK.finditer(searchable):
                if link[0].startswith("!"):
                    continue
                add_url(link[2] or link[3] or "", line_number, line_urls)
            for match in _SOURCE_URL.finditer(searchable):
                add_url(match[0], line_number, line_urls)

        for source_url in sorted(line_urls):
            identity = _source_identity(source_url, "", "")
            if identity is None:
                continue
            known_line_identities.add((line_number, identity))
            entries.append(
                _SourceEntry(
                    identity=identity,
                    key="",
                    anchor="",
                    url=source_url,
                    display=_source_display(line),
                    line=line_number,
                )
            )
    return entries


def _source_groups(
    text: str,
) -> tuple[
    dict[str, dict[str, set[str]]],
    dict[str, str],
    dict[str, str],
    dict[str, tuple[int, ...]],
]:
    grouped: dict[str, dict[str, set[str]]] = {}
    key_to_identity: dict[str, str] = {}
    anchor_to_identity: dict[str, str] = {}
    locations: dict[str, set[int]] = {}
    for source in _report_sources(text):
        reference = f"[{source.key}] {source.display}" if source.key else source.display
        grouped.setdefault(source.identity, {}).setdefault(source.display, set()).add(reference)
        locations.setdefault(source.identity, set()).add(source.line)
        if source.key:
            key_to_identity[source.key] = source.identity
        if source.anchor:
            anchor_to_identity[source.anchor.casefold()] = source.identity
    return (
        grouped,
        key_to_identity,
        anchor_to_identity,
        {identity: tuple(sorted(lines)) for identity, lines in locations.items()},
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
    before_locations: dict[str, list[tuple[int, int]]],
    after_locations: dict[str, list[tuple[int, int]]],
    section_pairs: list[tuple[str | None, str | None, str]],
    before_keys: dict[str, str],
    after_keys: dict[str, str],
    before_anchors: dict[str, str],
    after_anchors: dict[str, str],
) -> tuple[tuple[ParagraphChange, ...], tuple[CommonParagraph, ...]]:
    changes: list[ParagraphChange] = []
    common: list[CommonParagraph] = []
    for before_section, after_section, display_section in section_pairs:
        before = before_sections.get(before_section, []) if before_section else []
        after = after_sections.get(after_section, []) if after_section else []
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
                common.extend(
                    CommonParagraph(
                        display_section,
                        before[index],
                        after[after_start + offset],
                        before_locations[before_section][index],
                        after_locations[after_section][after_start + offset],
                    )
                    for offset, index in enumerate(range(before_start, before_end))
                )
                continue
            before_block = before[before_start:before_end]
            after_block = after[after_start:after_end]
            if (*before_block, *after_block) and all(
                _LIST_ITEM.match(item) for item in (*before_block, *after_block)
            ):
                pairs = _reliable_list_item_pairs(
                    before_block,
                    after_block,
                    before_keys_normalized[before_start:before_end],
                    after_keys_normalized[after_start:after_end],
                    [
                        _paragraph_citation_signature(item, before_keys, before_anchors)
                        for item in before_block
                    ],
                    [
                        _paragraph_citation_signature(item, after_keys, after_anchors)
                        for item in after_block
                    ],
                )
                paired_before = {before_index for before_index, _ in pairs}
                paired_after = {after_index for _, after_index in pairs}
                changes.extend(
                    ParagraphChange(
                        "modified",
                        display_section,
                        before_block[before_index],
                        after_block[after_index],
                        before_locations[before_section][before_start + before_index],
                        after_locations[after_section][after_start + after_index],
                    )
                    for before_index, after_index in pairs
                )
                changes.extend(
                    ParagraphChange(
                        "removed",
                        display_section,
                        before=value,
                        before_location=before_locations[before_section][before_start + index],
                    )
                    for index, value in enumerate(before_block)
                    if index not in paired_before
                )
                changes.extend(
                    ParagraphChange(
                        "added",
                        display_section,
                        after=value,
                        after_location=after_locations[after_section][after_start + index],
                    )
                    for index, value in enumerate(after_block)
                    if index not in paired_after
                )
                continue
            paired = min(len(before_block), len(after_block))
            changes.extend(
                ParagraphChange(
                    "modified",
                    display_section,
                    before_block[index],
                    after_block[index],
                    before_locations[before_section][before_start + index],
                    after_locations[after_section][after_start + index],
                )
                for index in range(paired)
            )
            changes.extend(
                ParagraphChange(
                    "removed",
                    display_section,
                    before=value,
                    before_location=before_locations[before_section][before_start + index],
                )
                for index, value in enumerate(before_block[paired:], start=paired)
            )
            changes.extend(
                ParagraphChange(
                    "added",
                    display_section,
                    after=value,
                    after_location=after_locations[after_section][after_start + index],
                )
                for index, value in enumerate(after_block[paired:], start=paired)
            )
    return tuple(changes), tuple(common)


def _reliable_list_item_pairs(
    before: list[str],
    after: list[str],
    before_keys: list[str],
    after_keys: list[str],
    before_citations: list[tuple[str, ...] | None],
    after_citations: list[tuple[str, ...] | None],
) -> tuple[tuple[int, int], ...]:
    similarities = [
        [
            SequenceMatcher(
                None,
                _LIST_ITEM.sub("", before_key, count=1).strip(),
                _LIST_ITEM.sub("", after_key, count=1).strip(),
                autojunk=False,
            ).ratio()
            for after_index, after_key in enumerate(after_keys)
        ]
        for before_index, before_key in enumerate(before_keys)
    ]

    @cache
    def align(
        before_index: int, after_index: int
    ) -> tuple[int, frozenset[tuple[int, int]]]:
        if before_index == len(before) and after_index == len(after):
            return 0, frozenset()

        options = []
        if before_index < len(before):
            options.append(align(before_index + 1, after_index))
        if after_index < len(after):
            options.append(align(before_index, after_index + 1))
        if before_index < len(before) and after_index < len(after):
            similarity = similarities[before_index][after_index]
            if (
                similarity >= _LIST_ITEM_MATCH_RATIO
                and before_citations[before_index] is not None
                and before_citations[before_index] == after_citations[after_index]
            ):
                remaining_score, remaining_pairs = align(before_index + 1, after_index + 1)
                options.append(
                    (
                        remaining_score + round(similarity * 1_000_000),
                        remaining_pairs | {(before_index, after_index)},
                    )
                )

        best_score = max(score for score, _ in options)
        best_pairs = [pairs for score, pairs in options if score == best_score]
        common_pairs = set(best_pairs[0])
        for pairs in best_pairs[1:]:
            common_pairs.intersection_update(pairs)
        return best_score, frozenset(common_pairs)

    _, pairs = align(0, 0)
    return tuple(sorted(pairs))


def _paragraph_citation_signature(
    paragraph: str,
    key_to_identity: dict[str, str],
    anchor_to_identity: dict[str, str],
) -> tuple[str, ...] | None:
    identities = []

    def linked_citation(match: re.Match[str]) -> str:
        identity = anchor_to_identity.get(match.group("anchor").casefold())
        if identity is None:
            identities.append("")
        else:
            identities.append(identity)
        return " "

    text = _CITATION_LINK.sub(linked_citation, paragraph)
    if "" in identities:
        return None

    for match in _BRACKET_CITATION.finditer(text):
        for token in re.split(r"\s*[,;，、]\s*", match[1]):
            token = token.strip()
            identity = key_to_identity.get(token)
            if identity is None and not token.startswith("@") and token.isdigit():
                identity = key_to_identity.get(token.lstrip("0") or "0")
            if identity is None:
                return None
            identities.append(identity)
    return tuple(sorted(identities))


def _section_name_key(title: str) -> str:
    components = []
    for component in title.casefold().split(" / "):
        component = _SECTION_OCCURRENCE.sub("", component)
        component = re.sub(r"^\d+[.)、:：]\s*", "", component)
        components.append(" ".join(component.split()))
    return " / ".join(components)


def _match_sections(
    before_sections: dict[str, list[str]],
    after_sections: dict[str, list[str]],
    *,
    title_sections: tuple[str | None, str | None] = (None, None),
) -> tuple[list[tuple[str | None, str | None, str]], tuple[SectionChange, ...]]:
    before_names = list(before_sections)
    after_names = list(after_sections)
    before_title_section, after_title_section = title_sections

    def section_key(name: str, title_section: str | None) -> tuple[str, str]:
        if name == title_section and title_section is not None:
            return ("title", "")
        return ("section", _section_name_key(name))

    matcher = SequenceMatcher(
        None,
        [section_key(name, before_title_section) for name in before_names],
        [section_key(name, after_title_section) for name in after_names],
        autojunk=False,
    )
    matches: list[tuple[str, str]] = []
    matched_before: set[str] = set()
    matched_after: set[str] = set()
    for operation, before_start, before_end, after_start, after_end in matcher.get_opcodes():
        if operation != "equal":
            continue
        for offset in range(before_end - before_start):
            before_name = before_names[before_start + offset]
            after_name = after_names[after_start + offset]
            matches.append((before_name, after_name))
            matched_before.add(before_name)
            matched_after.add(after_name)

    section_pairs: list[tuple[str | None, str | None, str]] = []
    changes: list[SectionChange] = []
    for before_name, after_name in matches:
        section_pairs.append((before_name, after_name, before_name))

    for before_name in before_names:
        if before_name not in matched_before:
            section_pairs.append((before_name, None, before_name))
            changes.append(SectionChange("removed", before=before_name))
    for after_name in after_names:
        if after_name not in matched_after:
            section_pairs.append((None, after_name, after_name))
            changes.append(SectionChange("added", after=after_name))

    return section_pairs, tuple(changes)


def _source_changes(
    before_sources: dict[str, dict[str, set[str]]],
    after_sources: dict[str, dict[str, set[str]]],
    before_locations: dict[str, tuple[int, ...]],
    after_locations: dict[str, tuple[int, ...]],
) -> tuple[SourceChange, ...]:
    changes = []
    for identity in sorted(before_sources.keys() | after_sources.keys()):
        before_entries = before_sources.get(identity, {})
        after_entries = after_sources.get(identity, {})
        before = "\n".join(
            sorted(reference for references in before_entries.values() for reference in references)
        )
        after = "\n".join(
            sorted(reference for references in after_entries.values() for reference in references)
        )
        if not before_entries:
            changes.append(
                SourceChange(
                    "added",
                    identity,
                    after=after,
                    after_locations=after_locations.get(identity, ()),
                )
            )
        elif not after_entries:
            changes.append(
                SourceChange(
                    "removed",
                    identity,
                    before=before,
                    before_locations=before_locations.get(identity, ()),
                )
            )
        elif before_entries.keys() != after_entries.keys():
            changes.append(
                SourceChange(
                    "modified",
                    identity,
                    before=before,
                    after=after,
                    before_locations=before_locations.get(identity, ()),
                    after_locations=after_locations.get(identity, ()),
                )
            )
    return tuple(changes)


def _citation_renumberings(
    before_sources: dict[str, dict[str, set[str]]],
    after_sources: dict[str, dict[str, set[str]]],
    before_keys: dict[str, str],
    after_keys: dict[str, str],
    before_locations: dict[str, tuple[int, ...]],
    after_locations: dict[str, tuple[int, ...]],
) -> tuple[CitationRenumbering, ...]:
    before_labels: dict[str, set[str]] = {}
    after_labels: dict[str, set[str]] = {}
    for key, identity in before_keys.items():
        if key.isdigit():
            before_labels.setdefault(identity, set()).add(key)
    for key, identity in after_keys.items():
        if key.isdigit():
            after_labels.setdefault(identity, set()).add(key)
    renumberings = []
    for identity in sorted(before_sources.keys() & after_sources.keys()):
        if before_sources[identity].keys() != after_sources[identity].keys():
            continue
        previous = before_labels.get(identity, set())
        current = after_labels.get(identity, set())
        if not previous or not current or previous == current:
            continue
        renumberings.append(
            CitationRenumbering(
                identity,
                tuple(sorted(previous, key=lambda key: (int(key), key))),
                tuple(sorted(current, key=lambda key: (int(key), key))),
                before_locations.get(identity, ()),
                after_locations.get(identity, ()),
            )
        )
    return tuple(renumberings)


def _section_lines(lines: list[str], locations: list[tuple[int, int]]) -> list[str]:
    if not locations:
        return []
    return lines[locations[0][0] - 1 : locations[-1][1]]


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
    return compare_report_texts(
        before_text, after_text, before=before_path, after=after_path
    )


def compare_report_texts(
    before_text: str,
    after_text: str,
    *,
    before: Path,
    after: Path,
) -> ReportComparison:
    """Compare Markdown text with the original input paths retained as labels."""
    before_sources, before_keys, before_anchors, before_source_locations = _source_groups(
        before_text
    )
    after_sources, after_keys, after_anchors, after_source_locations = _source_groups(after_text)
    before_report = _report_text(before_text)
    after_report = _report_text(after_text)
    before_sections = before_report.sections
    after_sections = after_report.sections
    section_pairs, section_changes = _match_sections(
        before_sections,
        after_sections,
        title_sections=(before_report.title_section, after_report.title_section),
    )
    paragraph_changes, common_paragraphs = _paragraph_changes(
        before_sections,
        after_sections,
        before_report.paragraph_locations,
        after_report.paragraph_locations,
        section_pairs,
        before_keys,
        after_keys,
        before_anchors,
        after_anchors,
    )
    changed_section_names = {change.section for change in paragraph_changes}
    before_lines = before_text.splitlines()
    after_lines = after_text.splitlines()
    section_changes = section_changes + tuple(
        SectionChange(
            "modified",
            before=section,
            after=section,
            unified_diff="\n".join(
                unified_diff(
                    _section_lines(
                        before_lines,
                        before_report.paragraph_locations.get(before_section, []),
                    ),
                    _section_lines(
                        after_lines,
                        after_report.paragraph_locations.get(after_section, []),
                    ),
                    fromfile=f"{before} / {before_section}",
                    tofile=f"{after} / {after_section}",
                    lineterm="",
                )
            ),
        )
        for before_section, after_section, section in section_pairs
        if before_section is not None
        and after_section is not None
        and section in changed_section_names
    )
    title_change = None
    if " ".join(before_report.title.split()) != " ".join(after_report.title.split()):
        kind: ChangeKind = "modified"
        if not before_report.title:
            kind = "added"
        elif not after_report.title:
            kind = "removed"
        title_change = TitleChange(kind, before_report.title, after_report.title)
    return ReportComparison(
        before=Path(before),
        after=Path(after),
        paragraph_changes=paragraph_changes,
        source_changes=_source_changes(
            before_sources,
            after_sources,
            before_source_locations,
            after_source_locations,
        ),
        common_paragraphs=common_paragraphs,
        section_changes=section_changes,
        title_change=title_change,
        citation_renumberings=_citation_renumberings(
            before_sources,
            after_sources,
            before_keys,
            after_keys,
            before_source_locations,
            after_source_locations,
        ),
    )


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in text.splitlines())


def _format_paragraph_location(location: tuple[int, int]) -> str:
    start, end = location
    return f"第{start}行" if start == end else f"第{start}–{end}行"


def _format_source_locations(locations: tuple[int, ...]) -> str:
    return f"第{'、'.join(str(line) for line in locations)}行"


def _comparison_positions(
    before: tuple[int, int] | None,
    after: tuple[int, int] | None,
) -> str:
    positions = []
    if before:
        positions.append(f"对比前{_format_paragraph_location(before)}")
    if after:
        positions.append(f"对比后{_format_paragraph_location(after)}")
    return "；".join(positions)


def format_comparison_markdown(comparison: ReportComparison) -> str:
    """Format a report comparison as a Markdown text-change summary."""
    section_counts = {
        kind: sum(change.kind == kind for change in comparison.section_changes)
        for kind in ("added", "removed", "modified")
    }
    source_counts = {
        kind: sum(change.kind == kind for change in comparison.source_changes)
        for kind in ("added", "removed", "modified")
    }
    metadata = [
        "# 报告文本比较",
        "",
        f"- 对比前：`{comparison.before}`",
        f"- 对比后：`{comparison.after}`",
        "- 比较方向：对比前（较早版本） → 对比后（较新版本）",
        "",
        (
            f"变化摘要：章节新增 {section_counts['added']}、删除 {section_counts['removed']}、"
            f"修改 {section_counts['modified']}；来源新增 {source_counts['added']}、"
            f"删除 {source_counts['removed']}、修改 {source_counts['modified']}、"
            f"仅重编号 {len(comparison.citation_renumberings)}。"
        ),
        "",
        "文本变化不自动代表事实已被修正，请结合来源和上下文人工核对。",
    ]
    labels = {"added": "新增", "removed": "删除", "modified": "修改"}
    lines = [
        *metadata,
        "",
    ]
    if not comparison.has_changes and comparison.citation_renumberings:
        lines.extend(("正文与来源内容未变，仅引用编号变化。", ""))
    elif not comparison.has_changes:
        lines.extend(("未发现文本或来源变化。", ""))
    if comparison.title_change:
        change = comparison.title_change
        lines.extend(("## 标题变化", "", f"### {labels[change.kind]}", ""))
        if change.before:
            lines.extend(("**原文**", "", _quote(change.before), ""))
        if change.after:
            lines.extend(("**新文**", "", _quote(change.after), ""))
    if comparison.section_changes:
        lines.extend(("## 章节变化", ""))
        for change in comparison.section_changes:
            if change.before and change.after and change.before != change.after:
                detail = f"{change.before} → {change.after}"
            else:
                detail = change.after or change.before
            lines.extend((f"### {labels[change.kind]} · {detail}", ""))
            if change.unified_diff:
                fence = "`" * max(
                    3,
                    max(
                        (len(match[0]) for match in re.finditer(r"`+", change.unified_diff)),
                        default=0,
                    )
                    + 1,
                )
                lines.extend(("**逐行差异**", "", f"{fence}diff", change.unified_diff, fence, ""))
    if comparison.paragraph_changes:
        lines.extend(("## 段落变化", ""))
        for change in comparison.paragraph_changes:
            lines.extend((f"### {labels[change.kind]} · {change.section}", ""))
            positions = _comparison_positions(change.before_location, change.after_location)
            if positions:
                lines.extend((f"正文位置：{positions}", ""))
            if change.before:
                lines.extend(("**原文**", "", _quote(change.before), ""))
            if change.after:
                lines.extend(("**新文**", "", _quote(change.after), ""))
    if comparison.citation_renumberings:
        lines.extend(("## 仅引用编号变化", ""))
        for renumbering in comparison.citation_renumberings:
            previous = "、".join(f"[{key}]" for key in renumbering.before_keys)
            current = "、".join(f"[{key}]" for key in renumbering.after_keys)
            lines.extend(
                (
                    f"### `{renumbering.identity}`",
                    "",
                    f"引用编号：{previous} → {current}",
                    "",
                )
            )
            positions = []
            if renumbering.before_locations:
                positions.append(
                    f"对比前{_format_source_locations(renumbering.before_locations)}"
                )
            if renumbering.after_locations:
                positions.append(
                    f"对比后{_format_source_locations(renumbering.after_locations)}"
                )
            if positions:
                lines.extend((f"来源位置：{'；'.join(positions)}", ""))
    if comparison.source_changes:
        lines.extend(("## 来源变化", ""))
        for change in comparison.source_changes:
            lines.extend((f"### {labels[change.kind]} · `{change.identity}`", ""))
            positions = []
            if change.before_locations:
                positions.append(
                    f"对比前{_format_source_locations(change.before_locations)}"
                )
            if change.after_locations:
                positions.append(f"对比后{_format_source_locations(change.after_locations)}")
            if positions:
                lines.extend((f"来源位置：{'；'.join(positions)}", ""))
            if change.before:
                lines.extend(("**原文**", "", _quote(change.before), ""))
            if change.after:
                lines.extend(("**新文**", "", _quote(change.after), ""))
    if comparison.common_paragraphs:
        lines.extend(("## 共同段落", ""))
        for paragraph in comparison.common_paragraphs:
            lines.extend((f"### {paragraph.section}", ""))
            positions = _comparison_positions(
                paragraph.before_location,
                paragraph.after_location,
            )
            lines.extend((f"正文位置：{positions}", ""))
            lines.extend(("**对比前**", "", _quote(paragraph.before), ""))
            if paragraph.after != paragraph.before:
                lines.extend(("**对比后**", "", _quote(paragraph.after), ""))
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "CitationRenumbering",
    "CommonParagraph",
    "ParagraphChange",
    "ReportComparison",
    "SectionChange",
    "SourceChange",
    "TitleChange",
    "compare_report_texts",
    "compare_reports",
    "format_comparison_markdown",
]
