"""Find HTTP(S) sources and unsourced paragraphs in local Markdown reports."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from ..citation_check.core import (
    _FENCE,
    _HEADING,
    _LIST_ITEM,
    _MARKDOWN_LINK,
    _MARKDOWN_LINK_LABEL,
    _SETEXT_HEADING,
    _report_references_and_uses,
    _unescape_markdown,
)

_REFERENCE_DEFINITION = re.compile(
    r'^ {0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))(?:\s+["\'()].*)?\s*$'
)
_REFERENCE_LINK = re.compile(rf"({_MARKDOWN_LINK_LABEL})(?:\[([^\]]*)\])?")
_BARE_URL = re.compile(
    r"https?://[^\s<>\u3001\u3002\uff0c\uff1b\uff1a\uff01\uff1f]+", re.IGNORECASE
)
_THEMATIC_BREAK = re.compile(r"^ {0,3}(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,})$")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")


@dataclass(frozen=True)
class SourceLink:
    report_path: str
    line: int
    title: str
    url: str
    section: str = "正文"
    context: str = ""


@dataclass(frozen=True)
class ReportParagraph:
    report_path: str
    line: int
    section: str
    text: str


@dataclass(frozen=True)
class DuplicateSource:
    url: str
    links: tuple[SourceLink, ...]


@dataclass(frozen=True)
class SourceAudit:
    report_paths: tuple[str, ...]
    links: tuple[SourceLink, ...]
    duplicate_sources: tuple[DuplicateSource, ...]
    unlinked_paragraphs: tuple[ReportParagraph, ...]

    @property
    def report_count(self) -> int:
        return len(self.report_paths)

    @property
    def link_count(self) -> int:
        return len(self.links)

    @property
    def source_count(self) -> int:
        return len({_normalized_source_url(link.url) for link in self.links})

    @property
    def duplicate_count(self) -> int:
        return len(self.duplicate_sources)

    @property
    def unlinked_paragraph_count(self) -> int:
        return len(self.unlinked_paragraphs)


def _normalized_source_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        if parts.scheme.casefold() not in {"http", "https"} or not parts.hostname:
            return ""
        port = parts.port
        hostname = parts.hostname.casefold()
        if ":" in hostname:
            hostname = f"[{hostname}]"
        if port is not None and (parts.scheme.casefold(), port) not in {
            ("http", 80),
            ("https", 443),
        }:
            hostname = f"{hostname}:{port}"
        if "@" in parts.netloc:
            hostname = parts.netloc.rsplit("@", 1)[0] + "@" + hostname
    except ValueError:
        return ""
    if re.search(r"\s", url):
        return ""
    return urlunsplit(
        (parts.scheme.casefold(), hostname, parts.path.rstrip("/"), parts.query, "")
    )


def _blank_text(value: str) -> str:
    return re.sub(r"[^\n]", " ", value)


def _blockquote_content(line: str) -> tuple[str, int]:
    content = line
    depth = 0
    while match := re.match(r"^ {0,3}>[ \t]?", content):
        content = content[match.end() :]
        depth += 1
    return content, depth


def _fence_marker(line: str) -> tuple[str, int, int] | None:
    content, depth = _blockquote_content(line)
    marker = _FENCE.match(content)
    if marker is None:
        return None
    return marker[1], depth, marker.end()


def _mask_inline_code(line: str, inline_ticks: int | None) -> tuple[str, int | None]:
    result = list(line)
    cursor = 0

    def mask(start: int, end: int) -> None:
        for index in range(start, end):
            result[index] = " "

    def next_run(start: int) -> tuple[int, int] | None:
        while start < len(line) and line[start] != "`":
            start += 1
        if start == len(line):
            return None
        end = start + 1
        while end < len(line) and line[end] == "`":
            end += 1
        return start, end

    if inline_ticks is not None:
        run = next_run(cursor)
        while run is not None:
            start, end = run
            if end - start == inline_ticks:
                mask(0, end)
                cursor = end
                inline_ticks = None
                break
            cursor = end
            run = next_run(cursor)
        else:
            mask(0, len(line))
            return "".join(result), inline_ticks

    while cursor < len(line):
        opening = next_run(cursor)
        if opening is None:
            break
        start, opening_end = opening
        ticks = opening_end - start
        closing = next_run(opening_end)
        while closing is not None and closing[1] - closing[0] != ticks:
            closing = next_run(closing[1])
        if closing is None:
            mask(start, len(line))
            return "".join(result), ticks
        mask(start, closing[1])
        cursor = closing[1]
    return "".join(result), inline_ticks


def _visible_lines(text: str) -> list[str]:
    text = re.sub(r"<!--[\s\S]*?(?:-->|$)", lambda match: _blank_text(match[0]), text)
    result = []
    fence: tuple[str, int] | None = None
    inline_ticks: int | None = None
    paragraph_has_content = False
    for line in text.splitlines():
        content, _blockquote_depth = _blockquote_content(line)
        marker = _fence_marker(line)
        if fence:
            if (
                marker
                and marker[1] == fence[1]
                and marker[0][0] == fence[0][0]
                and len(marker[0]) >= len(fence[0])
                and not content[marker[2] :].strip()
            ):
                fence = None
            inline_ticks = None
            result.append("")
            paragraph_has_content = False
        elif marker:
            fence = (marker[0], marker[1])
            inline_ticks = None
            result.append("")
            paragraph_has_content = False
        elif line.startswith("\t") or (line.startswith("    ") and not paragraph_has_content):
            result.append("")
            inline_ticks = None
        else:
            visible, inline_ticks = _mask_inline_code(line, inline_ticks)
            result.append(visible)
            if (
                not visible.strip()
                or _HEADING.match(line)
                or _SETEXT_HEADING.match(line)
                or _THEMATIC_BREAK.match(line)
            ):
                paragraph_has_content = False
            else:
                paragraph_has_content = True
    return result


def _reference_key(label: str) -> str:
    return " ".join(_unescape_markdown(label).split()).casefold()


def _escaped(text: str, position: int) -> bool:
    prefix = text[:position]
    return (len(prefix) - len(prefix.rstrip("\\"))) % 2 == 1


def _line_links(
    line: str,
    report_path: str,
    line_number: int,
    section: str,
    context: str,
    definitions: dict[str, str],
    numeric_use_lines: set[int],
) -> tuple[list[SourceLink], bool]:
    links = []

    def add_link(title: str, url: str) -> None:
        url = _unescape_markdown(url)
        if _normalized_source_url(url):
            links.append(SourceLink(report_path, line_number, title or url, url, section, context))

    if definition := _REFERENCE_DEFINITION.match(line):
        add_link(_unescape_markdown(definition[1]), definition[2] or definition[3])
        return links, False

    remaining = list(line)
    for match in _MARKDOWN_LINK.finditer(line):
        if _escaped(line, match.start()):
            continue
        remaining[match.start() : match.end()] = " " * len(match[0])
        if not match[0].startswith("!"):
            add_link(_unescape_markdown(match[1][1:-1]), match[2] or match[3] or "")

    text = "".join(remaining)
    reference_link = False
    for match in _REFERENCE_LINK.finditer(text):
        if _escaped(text, match.start()) or (match.start() and text[match.start() - 1] == "!"):
            continue
        key = _reference_key(match[2] or match[1][1:-1])
        if key in definitions:
            reference_link = True

    for match in _BARE_URL.finditer(text):
        url = match[0].rstrip(".,;:!?，。；：！？、]}")
        add_link(url, url)
    return links, reference_link or line_number in numeric_use_lines


def _audit_report(report_path: str) -> tuple[list[SourceLink], list[ReportParagraph]]:
    text = Path(report_path).read_text(encoding="utf-8-sig")
    original_lines = text.splitlines()
    lines = _visible_lines(text)
    references, uses = _report_references_and_uses(text)
    resolved_reference_keys = {
        _reference_key(reference.key)
        for reference in references
        if _normalized_source_url(reference.url)
    }
    numeric_use_lines = {
        use.line
        for use in uses
        if use.key.isdigit() and _reference_key(use.key) in resolved_reference_keys
    }
    definitions = {}
    for line in lines:
        definition = _REFERENCE_DEFINITION.match(line)
        if definition:
            url = _unescape_markdown(definition[2] or definition[3])
            if _normalized_source_url(url):
                definitions.setdefault(_reference_key(definition[1]), url)

    links = []
    unlinked = []
    paragraph_lines: list[str] = []
    paragraph_line = 0
    paragraph_linked = False
    section = "正文"
    underline_line = 0

    def finish_paragraph() -> None:
        nonlocal paragraph_line, paragraph_linked
        if paragraph_lines and not paragraph_linked:
            unlinked.append(
                ReportParagraph(report_path, paragraph_line, section, " ".join(paragraph_lines))
            )
        paragraph_lines.clear()
        paragraph_line = 0
        paragraph_linked = False

    for line_number, line in enumerate(lines, 1):
        if line_number == underline_line:
            continue
        if not line.strip():
            finish_paragraph()
            continue

        heading = _HEADING.match(line)
        heading_title = heading[2] if heading else ""
        if not heading and line_number < len(lines) and _SETEXT_HEADING.match(lines[line_number]):
            heading_title = line.strip()
            underline_line = line_number + 1
        if heading_title:
            finish_paragraph()
            section = heading_title

        context = original_lines[line_number - 1].strip()
        found, reference_link = _line_links(
            line,
            report_path,
            line_number,
            section,
            context,
            definitions,
            numeric_use_lines,
        )
        links.extend(found)
        if heading_title or _REFERENCE_DEFINITION.match(line):
            finish_paragraph()
            continue
        if _THEMATIC_BREAK.match(line) or _TABLE_SEPARATOR.match(line):
            finish_paragraph()
            continue

        plain = _MARKDOWN_LINK.sub(lambda match: "" if match[0].startswith("!") else match[1], line)
        plain = re.sub(r"<[^>]*>", "", plain)
        if not re.search(r"[^\W_]", plain, re.UNICODE):
            finish_paragraph()
            continue
        if _LIST_ITEM.match(line):
            finish_paragraph()
        if not paragraph_lines:
            paragraph_line = line_number
        paragraph_lines.append(context)
        paragraph_linked = paragraph_linked or bool(found) or reference_link

    finish_paragraph()
    return links, unlinked


def audit_reports(report_paths: Iterable[str | Path] | str | Path) -> SourceAudit:
    """Audit local Markdown files; never fetch URLs or modify input files.

    Inline links, bare HTTP(S) URLs, autolinks, and reference definitions are
    listed in document order. Resolved reference-style uses also supply their
    paragraphs, but do not count as additional URL declarations. Duplicate
    sources are grouped across all reports by URL, ignoring host case, default
    ports, fragments, and trailing slashes while retaining query strings.
    """
    if isinstance(report_paths, (str, Path)):
        report_paths = (report_paths,)
    paths = tuple(str(Path(path)) for path in report_paths)
    if not paths:
        raise ValueError("至少需要一份 Markdown 报告")

    links = []
    unlinked = []
    groups: dict[str, list[SourceLink]] = {}
    for path in paths:
        report_links, paragraphs = _audit_report(path)
        links.extend(report_links)
        unlinked.extend(paragraphs)
        for link in report_links:
            groups.setdefault(_normalized_source_url(link.url), []).append(link)
    duplicates = tuple(
        DuplicateSource(url, tuple(occurrences))
        for url, occurrences in groups.items()
        if len(occurrences) > 1
    )
    return SourceAudit(paths, tuple(links), duplicates, tuple(unlinked))


def _safe_text(value: str) -> str:
    value = " ".join(value.split())
    return re.sub(r"([\\`*_{}\[\]<>|])", r"\\\1", value)


def _location(report_path: str, line: int, section: str) -> str:
    return f"{_safe_text(report_path)}，第 {line} 行，章节“{_safe_text(section)}”"


def render_markdown(result: SourceAudit) -> str:
    """Render a Chinese, offline-only source checklist suitable for CLI output."""
    lines = [
        "# 研究报告来源核对",
        "",
        (
            "本核对仅在本地分析 Markdown，不联网、不访问来源链接、不改写原始报告，"
            "也不判断来源的真实性或研究主张是否准确。"
        ),
        "",
        (
            f"共核对 {result.report_count} 份 Markdown 报告，发现 {result.link_count} 条 HTTP(S) "
            f"来源链接、{result.source_count} 个不同来源、{result.duplicate_count} 组重复来源、"
            f"{result.unlinked_paragraph_count} 个无链接段落。"
        ),
        "",
        "## 报告清单",
        "",
    ]
    lines.extend(f"- {_safe_text(path)}" for path in result.report_paths)
    lines.extend(("", "## 来源链接", ""))
    if not result.links:
        lines.append("未找到 HTTP(S) 来源链接。")
    for link in result.links:
        lines.append(
            f"- {_safe_text(link.title)}：{_safe_text(link.url)}；"
            f"{_location(link.report_path, link.line, link.section)}。"
        )
    lines.extend(("", "## 重复来源", ""))
    if not result.duplicate_sources:
        lines.append("未发现重复来源。")
    for duplicate in result.duplicate_sources:
        lines.append(f"- **重复来源** {_safe_text(duplicate.url)}（{len(duplicate.links)} 处）：")
        for link in duplicate.links:
            lines.append(f"  - {_location(link.report_path, link.line, link.section)}。")
    lines.extend(("", "## 无链接段落", ""))
    lines.extend(
        (
            (
                "以下段落缺少可解析的 HTTP(S) 来源链接，仅供人工补充或确认；"
                "并非每个段落都必须引用来源。"
            ),
            "",
        )
    )
    if not result.unlinked_paragraphs:
        lines.append("未发现缺少来源链接的正文段落。")
    for paragraph in result.unlinked_paragraphs:
        lines.append(
            f"- **缺少来源链接** {_location(paragraph.report_path, paragraph.line, paragraph.section)}"
            f"：{_safe_text(paragraph.text)}"
        )
    lines.append("")
    return "\n".join(lines)


render_source_audit = render_markdown
