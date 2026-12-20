"""Prepare saved research reports and their source links for an offline page."""

from __future__ import annotations

import json
import re
from html import escape, unescape
from pathlib import Path
from typing import Any

from ..brief_export.core import _anchor
from ..citation_check.core import (
    _ANCHOR,
    _MARKDOWN_LINK,
    _REFERENCE_HEADINGS,
    _heading_name,
    _parse_reference_line,
)
from ..report_export import compose_report
from ..report_export.core import _source_records
from ..saved_runs import load_saved_run

_SOURCE_TEXT_KEYS = ("text", "excerpt", "quote", "content", "body", "snippet", "summary")
_Chapter = tuple[str, str, str | None]


def _source_text(record: dict[str, Any]) -> str:
    for key in _SOURCE_TEXT_KEYS:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            parts = [
                item if isinstance(item, str) else item.get("text") or item.get("quote", "")
                for item in value
                if isinstance(item, (str, dict))
            ]
            text = "\n".join(part.strip() for part in parts if isinstance(part, str) and part.strip())
            if text:
                return text
    return ""


def _source_rows(
    run: dict[str, Any], raw_sources: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    records = _source_records(run)
    rows: list[dict[str, Any]] = []
    originals = raw_sources if raw_sources is not None else records
    for number, (record, original) in enumerate(zip(records, originals, strict=True), 1):
        source_id = str(record.get("id") or record.get("source_id") or f"source-{number}")
        authors = original.get("authors", original.get("author", ""))
        if isinstance(authors, list):
            authors = ", ".join(str(author).strip() for author in authors if str(author).strip())
        date = next(
            (
                str(original[key]).strip()
                for key in ("publication_date", "published_at", "published", "date", "source_date")
                if original.get(key)
            ),
            "",
        )
        rows.append(
            {
                "id": source_id,
                "number": number,
                "anchor": f"source-{number}",
                "title": str(record.get("title") or record.get("name") or source_id),
                "url": str(record.get("url") or record.get("link") or ""),
                # Keep the loader-validated canonical text; use saved aliases only
                # when the canonical field is empty.
                "text": record["text"].strip() or _source_text(original),
                "authors": str(authors).strip(),
                "date": date,
                "backlinks": [],
            }
        )
    ids = [source["id"] for source in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("研究项目中的来源 ID 必须唯一")
    return rows


def _plain_text(markdown: str) -> str:
    text = re.sub(r"<a\s+id=[\"'][^\"']+[\"']\s*>\s*</a>", "", markdown, flags=re.IGNORECASE)
    text = re.sub(r"^\s{0,3}#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = _MARKDOWN_LINK.sub(lambda link: link[1][1:-1], text)
    text = re.sub(r"\[#([^\]]+)\]", r"\1", text)
    text = re.sub(r"(?<!\\)\[(\d+)\]", r"\1", text)
    text = re.sub(r"[`*_~]", "", text)
    text = re.sub(r"^\s{0,3}>\s?", "", text, flags=re.MULTILINE)
    return unescape(text).strip()


def _fenced_code_ranges(markdown: str) -> list[tuple[int, int]]:
    """Return Markdown code-fence ranges so code samples are not treated as headings."""
    ranges: list[tuple[int, int]] = []
    offset = 0
    start: int | None = None
    fence_char = ""
    fence_size = 0
    for line in markdown.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", content)
        if start is None and marker:
            start = offset
            fence_char = marker.group(1)[0]
            fence_size = len(marker.group(1))
        elif start is not None and re.match(
            rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_size},}}[ \t]*$", content
        ):
            ranges.append((start, offset + len(line)))
            start = None
        offset += len(line)
    if start is not None:
        ranges.append((start, len(markdown)))
    return ranges


def _split_table_row(line: str) -> list[str]:
    value = line.strip().removeprefix("|")
    if value.endswith("|"):
        before_pipe = value[:-1]
        backslashes = len(before_pipe) - len(before_pipe.rstrip("\\"))
        if backslashes % 2 == 0:
            value = before_pipe

    cells: list[str] = []
    cell: list[str] = []
    code_ticks = 0
    index = 0
    while index < len(value):
        character = value[index]
        if character == "\\" and index + 1 < len(value):
            if value[index + 1] == "|":
                cell.append("|")
                index += 2
                continue
            cell.append(value[index : index + 2])
            index += 2
            continue
        if character == "`":
            end = index + 1
            while end < len(value) and value[end] == "`":
                end += 1
            ticks = end - index
            if not code_ticks:
                code_ticks = ticks
            elif code_ticks == ticks:
                code_ticks = 0
            cell.append(value[index:end])
            index = end
            continue
        if character == "|" and not code_ticks:
            cells.append("".join(cell).strip())
            cell.clear()
        else:
            cell.append(character)
        index += 1
    cells.append("".join(cell).strip())
    return cells


def _table_alignments(line: str) -> list[str] | None:
    cells = _split_table_row(line)
    if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
        return None
    alignments = []
    for cell in cells:
        if cell.startswith(":") and cell.endswith(":"):
            alignments.append("center")
        elif cell.endswith(":"):
            alignments.append("right")
        else:
            alignments.append("left")
    return alignments


def _markdown_html(
    markdown: str,
    *,
    sources_by_number: dict[int, dict[str, Any]],
    source_aliases: dict[str, int],
    citation_counts: dict[int, int],
    backlinks: bool = True,
    section_title: str = "",
    internal_anchors: set[str] | None = None,
    anchor_targets: dict[str, str] | None = None,
    heading_offset: int = 0,
    citations_enabled: bool = True,
) -> str:
    """Render the small Markdown subset used by reports, escaping all raw HTML."""

    def cite(number: int, label: str | None = None) -> str:
        source = sources_by_number.get(number)
        if not source:
            return missing_citation(label or f"[{number}]")
        citation_counts[number] = citation_counts.get(number, 0) + 1
        citation_id = f"cite-{number}-{citation_counts[number]}"
        occupied_anchors = internal_anchors if internal_anchors is not None else set()
        base_id = citation_id
        suffix = 2
        while citation_id in occupied_anchors:
            citation_id = f"{base_id}-{suffix}"
            suffix += 1
        occupied_anchors.add(citation_id)
        if backlinks:
            source["backlinks"].append({"id": citation_id, "title": section_title or "报告正文"})
        return (
            f'<a class="citation" id="{citation_id}" href="#{source["anchor"]}" '
            f'aria-label="跳转到来源 {number}">{escape(label) if label else f"[{number}]"}</a>'
        )

    def missing_citation(label: str) -> str:
        return f'<span class="missing-citation">{escape(label)}（缺失来源：报告未提供对应条目）</span>'

    def inline(value: str) -> str:
        token = re.compile(
            rf"{_MARKDOWN_LINK.pattern}|"
            r"(?P<code>`+)(?P<code_text>[^`\n]*?)(?P=code)|"
            r"\[#(?P<source_id>[^\]]+)\]|\[(?P<number>\d+)\]"
        )
        pieces: list[str] = []
        at = 0

        def literal(text: str) -> str:
            result = escape(text, quote=False)
            result = re.sub(r"`([^`]+)`", r"<code>\1</code>", result)
            result = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", result)
            result = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", result)
            return result

        for match in token.finditer(value):
            pieces.append(literal(value[at : match.start()]))
            if match.group("code") is not None:
                pieces.append(f"<code>{escape(match.group('code_text'))}</code>")
            elif not citations_enabled and (match.group("number") or match.group("source_id")):
                pieces.append(literal(match.group()))
            elif match.group("number"):
                pieces.append(cite(int(match.group("number"))))
            elif match.group("source_id"):
                source_id = match.group("source_id")
                number = source_aliases.get(source_id) or source_aliases.get(
                    source_id.removeprefix("source-")
                )
                pieces.append(cite(number) if number else missing_citation(match.group()))
            else:
                label = match[1][1:-1]
                url = (match[2] or match[3] or "").strip()
                fragment = url.removeprefix("#") if url.startswith("#") else ""
                matched_number = source_aliases.get(fragment) if fragment else None
                if not matched_number and fragment.startswith("source-"):
                    matched_number = source_aliases.get(fragment.removeprefix("source-"))
                if matched_number is not None:
                    if citations_enabled:
                        pieces.append(cite(matched_number, None if label.isdigit() else label))
                    else:
                        destination = sources_by_number[matched_number]["anchor"]
                        pieces.append(
                            f'<a href="#{escape(destination, quote=True)}">{literal(label)}</a>'
                        )
                elif fragment.startswith(("source-", "ref-")):
                    pieces.append(missing_citation(label) if citations_enabled else literal(label))
                elif url.lower().startswith(("https://", "http://")):
                    pieces.append(
                        f'<a href="{escape(url, quote=True)}" rel="noopener noreferrer">'
                        f"{literal(label)}</a>"
                    )
                elif fragment:
                    destination = (anchor_targets or {}).get(fragment, fragment)
                    if destination in (internal_anchors or set()):
                        pieces.append(f'<a href="#{escape(destination, quote=True)}">{literal(label)}</a>')
                    else:
                        pieces.append(literal(label))
                else:
                    pieces.append(literal(label))
            at = match.end()
        pieces.append(literal(value[at:]))
        return "".join(pieces).replace("\n", "<br>\n")

    lines = markdown.splitlines()
    output: list[str] = []
    paragraph: list[str] = []
    list_items: list[tuple[int, str]] = []
    quote_lines: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            output.append(f"<p>{inline(' '.join(line.strip() for line in paragraph))}</p>")
            paragraph.clear()

    def flush_list() -> None:
        if list_items:
            tag = "ol" if list_items[0][0] else "ul"
            output.append(f"<{tag}>" + "".join(f"<li>{inline(item)}</li>" for _, item in list_items) + f"</{tag}>")
            list_items.clear()

    def flush_quote() -> None:
        if quote_lines:
            quote = " ".join(quote_lines)
            rendered = escape(quote) if _heading_name(section_title) == "source digest" else inline(quote)
            output.append(f"<blockquote><p>{rendered}</p></blockquote>")
            quote_lines.clear()

    fence_char = ""
    fence_size = 0
    code_lines: list[str] = []
    line_index = 0
    while line_index < len(lines):
        line = lines[line_index]
        line_index += 1
        stripped = line.strip()
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if not fence_char and fence:
            flush_paragraph()
            flush_list()
            flush_quote()
            fence_char = fence.group(1)[0]
            fence_size = len(fence.group(1))
            code_lines = []
            continue
        if fence_char:
            if re.match(rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_size},}}[ \t]*$", line):
                output.append(f"<pre><code>{escape(chr(10).join(code_lines))}</code></pre>")
                fence_char = ""
                fence_size = 0
                code_lines = []
            else:
                code_lines.append(line)
            continue
        anchor_match = re.fullmatch(r'<a\s+id=["\']([^"\']+)["\']\s*>\s*</a>', stripped, re.IGNORECASE)
        if anchor_match:
            continue
        if line_index < len(lines) and "|" in line:
            header_cells = _split_table_row(line)
            alignments = _table_alignments(lines[line_index])
            if len(header_cells) >= 2 and alignments and len(header_cells) == len(alignments):
                flush_paragraph()
                flush_list()
                flush_quote()
                width = len(header_cells)

                def table_cells(
                    cells: list[str], tag: str, table_width: int = width,
                    table_alignments: list[str] = alignments,
                ) -> str:
                    normalized = (cells + [""] * table_width)[:table_width]
                    return "".join(
                        f'<{tag} style="text-align: {alignment}">{inline(cell)}</{tag}>'
                        for cell, alignment in zip(normalized, table_alignments, strict=True)
                    )

                table_rows = [f"<thead><tr>{table_cells(header_cells, 'th')}</tr></thead><tbody>"]
                line_index += 1
                while line_index < len(lines):
                    row = lines[line_index]
                    if (
                        not row.strip()
                        or "|" not in row
                        or re.match(r"^ {0,3}(`{3,}|~{3,})", row)
                    ):
                        break
                    table_rows.append(f"<tr>{table_cells(_split_table_row(row), 'td')}</tr>")
                    line_index += 1
                table_rows.append("</tbody>")
                output.append("<table>" + "".join(table_rows) + "</table>")
                continue
        heading = re.match(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
        item = re.match(r"^\s{0,3}([-*+] |\d+\. )(.*)$", line)
        quote = re.match(r"^\s{0,3}>\s?(.*)$", line)
        if not stripped:
            flush_paragraph()
            flush_list()
            flush_quote()
        elif heading:
            flush_paragraph()
            flush_list()
            flush_quote()
            level = min(len(heading.group(1)) + heading_offset, 6)
            output.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif item:
            flush_paragraph()
            flush_quote()
            list_items.append((1 if item.group(1)[0].isdigit() else 0, item.group(2)))
        elif quote:
            flush_paragraph()
            flush_list()
            quote_lines.append(quote.group(1))
        else:
            flush_list()
            flush_quote()
            paragraph.append(line)
    flush_paragraph()
    flush_list()
    flush_quote()
    if fence_char:
        output.append(f"<pre><code>{escape(chr(10).join(code_lines))}</code></pre>")
    return "\n".join(output)


def _section_id(title: str, number: int, explicit_id: str | None = None) -> str:
    if explicit_id and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]*", explicit_id):
        return explicit_id
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return f"section-{base or number}"


def _heading_anchor(title: str) -> str:
    """Return a stable, Unicode-aware fragment for a Markdown heading."""
    text = re.sub(r"`([^`]+)`", r"\1", title)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[^\w\- ]", "", text.lower(), flags=re.UNICODE)
    return re.sub(r"[\s-]+", "-", text).strip("-")


def _remove_broken_fragment_links(sections: list[dict[str, Any]], page_ids: set[str]) -> None:
    link = re.compile(r'<a href="#([^"<>]+)">(.*?)</a>', re.DOTALL)
    for section in sections:
        section["html"] = link.sub(
            lambda match: match.group(0)
            if unescape(match.group(1)) in page_ids
            else match.group(2),
            section["html"],
        )


def _markdown_chapters(markdown: str, title: str | None) -> tuple[str, int, list[_Chapter]]:
    code_ranges = _fenced_code_ranges(markdown)
    heading_lines = [
        heading
        for heading in re.finditer(r"(?m)^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*\r?$", markdown)
        if not any(start <= heading.start() < end for start, end in code_ranges)
    ]
    report_title = title or "研究报告"
    body_start = 0
    if (
        heading_lines
        and len(heading_lines[0].group(1)) == 1
        and not _plain_text(markdown[: heading_lines[0].start()])
    ):
        report_title = title or heading_lines[0].group(2).strip()
        body_start = heading_lines[0].end()
        heading_lines = heading_lines[1:]
    chapter_level = min((len(heading.group(1)) for heading in heading_lines), default=2)
    chapters = [heading for heading in heading_lines if len(heading.group(1)) == chapter_level]
    chunks: list[_Chapter] = []
    if not chapters:
        chunks.append(("报告正文", markdown[body_start:].strip(), None))
    else:
        intro = markdown[body_start : chapters[0].start()].strip()
        if _plain_text(intro):
            chunks.append(("报告正文", intro, None))
        for index, heading in enumerate(chapters):
            heading_title = heading.group(2).strip().rstrip("# ")
            end = chapters[index + 1].start() if index + 1 < len(chapters) else len(markdown)
            body = markdown[heading.end() : end].strip()
            if heading_title.casefold() in {"目录", "contents", "table of contents"}:
                body = re.sub(
                    r"(?m)^[ \t]*[-*+] \[[^\]\n]+\]\(#[^)\n]+\)[ \t]*$",
                    "",
                    body,
                ).strip()
                if not _plain_text(body):
                    continue
            before_heading = markdown[max(0, heading.start() - 160) : heading.start()]
            anchor = re.search(
                r'<a\s+id=["\']([^"\']+)["\']\s*>\s*</a>\s*$',
                before_heading,
                flags=re.IGNORECASE,
            )
            chunks.append((heading_title, body, anchor.group(1) if anchor else None))
    return report_title, chapter_level, chunks


def _custom_sections(
    chunks: list[_Chapter],
    *,
    chapter_level: int,
    sources_by_number: dict[int, dict[str, Any]],
    source_aliases: dict[str, int],
    citation_counts: dict[int, int],
    references_title: str | None = None,
) -> list[dict[str, Any]]:
    used_ids = {
        "report-content", "toc", "search-input",
        "search-index", "search-results", "search-status", "search-clear",
        "cited-sources", "cited-sources-heading",
        "uncited-sources", "uncited-sources-heading",
    }
    if references_title:
        used_ids.update(("references", "sources-heading"))
    used_ids.update(source["anchor"] for source in sources_by_number.values())

    def allocate_section_id(heading_title: str, number: int, explicit_id: str | None = None) -> str:
        section_id = _section_id(heading_title, number, explicit_id)
        base_id = section_id
        suffix = 2
        while section_id in used_ids:
            section_id = f"{base_id}-{suffix}"
            suffix += 1
        used_ids.add(section_id)
        return section_id

    allocated = [
        allocate_section_id(heading_title, index + 1, explicit_id)
        for index, (heading_title, _, explicit_id) in enumerate(chunks)
    ]
    anchor_targets: dict[str, str] = {}
    if references_title:
        anchor_targets[_heading_anchor(references_title)] = "references"
    for (heading_title, _, explicit_id), section_id in zip(chunks, allocated, strict=True):
        slug = _heading_anchor(heading_title)
        if slug:
            anchor_targets.setdefault(slug, section_id)
        if explicit_id and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]*", explicit_id):
            anchor_targets[explicit_id] = section_id
    internal_anchors = used_ids

    sections: list[dict[str, Any]] = []
    for (heading_title, body, _), section_id in zip(chunks, allocated, strict=True):
        sections.append(
            {
                "id": section_id,
                "title": heading_title,
                "level": 2,
                "html": _markdown_html(
                    body,
                    sources_by_number=sources_by_number,
                    source_aliases=source_aliases,
                    citation_counts=citation_counts,
                    section_title=heading_title,
                    internal_anchors=internal_anchors,
                    anchor_targets=anchor_targets,
                    heading_offset=2 - chapter_level,
                    citations_enabled=not (
                        references_title and _heading_name(heading_title) in _REFERENCE_HEADINGS
                    ),
                ),
                "text": _plain_text(body),
            }
        )
    return sections


def _markdown_references(
    body: str,
    sources: dict[int, dict[str, Any]],
    aliases: dict[str, int],
) -> str:
    """Collect numbered references and keep any unstructured notes for display."""
    remaining = []
    pending_anchor = ""
    code_ranges = _fenced_code_ranges(body)
    reserved_numbers = {
        int(match.group(1) or match.group(2))
        for line in body.splitlines()
        if (match := re.match(r"^\s*(?:[-*]\s*)?(?:\[(\d+)\]\s*|(\d+)[.)、:：]\s+)", line))
    }
    next_number = max(reserved_numbers, default=0) + 1
    offset = 0
    for line in body.splitlines(keepends=True):
        in_code = any(start <= offset < end for start, end in code_ranges)
        offset += len(line)
        if in_code:
            remaining.append(line)
            continue
        if anchor := _ANCHOR.search(line):
            pending_anchor = anchor[1].strip()
        reference = _parse_reference_line(line, pending_anchor)
        if not reference:
            remaining.append(line)
            continue
        if reference.key.isdecimal():
            number = int(reference.key)
        else:
            while next_number in sources or next_number in reserved_numbers:
                next_number += 1
            number = next_number
            next_number += 1
        pending_anchor = ""
        if number in sources:
            remaining.append(line)
            continue
        link = _MARKDOWN_LINK.search(line)
        metadata = ""
        if link:
            prefix = _ANCHOR.sub("", line[:link.start()]).replace("</a>", "")
            prefix = re.sub(r"^\s*(?:[-*]\s*)?(?:\[\d+\]|\d+[.)、:：])\s*[.。]?\s*", "", prefix)
            metadata = (prefix + " " + line[link.end():]).strip().strip(". ")
        sources[number] = {
            "number": number,
            "anchor": f"source-{number}",
            "title": link[1][1:-1] if link else reference.title,
            "url": reference.url,
            "authors": metadata,
            "date": "",
            "text": "",
            "backlinks": [],
        }
        aliases.setdefault(f"source-{number}", number)
        aliases.setdefault(f"ref-{number}", number)
        if reference.anchor:
            aliases.setdefault(reference.anchor, number)
            aliases[f"source-{reference.anchor}"] = number
            aliases[f"ref-{reference.anchor}"] = number
    return "".join(remaining).strip()


def render_markdown_html(markdown: str, *, title: str | None = None) -> str:
    """Render a self-contained offline report using only its Markdown content."""
    from .render import render_html

    if not markdown.strip():
        raise ValueError("Markdown 报告不能为空")
    report_title, chapter_level, chapters = _markdown_chapters(markdown, title)
    sources: dict[int, dict[str, Any]] = {}
    aliases: dict[str, int] = {}
    body_chapters = []
    chapter_sources: dict[int, list[dict[str, Any]]] = {}
    for heading, body, anchor in chapters:
        if _heading_name(heading) in _REFERENCE_HEADINGS:
            source_count = len(sources)
            body = _markdown_references(body, sources, aliases)
            if len(sources) > source_count:
                anchor = anchor or "references"
                chapter_sources[len(body_chapters)] = list(sources.values())[source_count:]
        body_chapters.append((heading, body, anchor))
    sections = _custom_sections(
        body_chapters,
        chapter_level=chapter_level,
        sources_by_number=sources,
        source_aliases=aliases,
        citation_counts={},
    )
    for index, rows in chapter_sources.items():
        sections[index]["sources"] = rows
    rows = list(sources.values())
    return render_html({
        "title": report_title,
        "sections": sections,
        "sources": rows,
        "references_title": "",
        "sources_in_sections": True,
        "warnings": [],
        "search_index": _search_index(sections, rows),
    })


def _filter_sections(sections: list[dict[str, Any]], wanted: list[str] | None) -> list[dict[str, Any]]:
    if not wanted:
        return sections
    by_key = {key: section for section in sections for key in (section["id"], section["title"])}
    selected: list[dict[str, Any]] = []
    unknown = []
    for name in wanted:
        section = by_key.get(name) or by_key.get(name.strip())
        if not section:
            section = next(
                (item for item in sections if item["title"].casefold() == name.strip().casefold()),
                None,
            )
        if section:
            if section not in selected:
                selected.append(section)
        else:
            unknown.append(name)
    if unknown:
        available = "、".join(section["title"] for section in sections)
        raise ValueError(f"找不到章节：{'、'.join(unknown)}。可选章节：{available}")
    return selected


def build_report_site(
    run_path: str | Path,
    *,
    report_path: str | Path | None = None,
    sections: list[str] | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Build serializable reading-page data from a saved run and optional Markdown report."""
    run_path = Path(run_path)
    try:
        run = load_saved_run(run_path)
    except FileNotFoundError:
        raise ValueError(f"找不到研究项目文件：{run_path}") from None
    except json.JSONDecodeError as error:
        raise ValueError(f"研究项目 JSON 格式无效：第 {error.lineno} 行，第 {error.colno} 列") from None
    except (TypeError, ValueError) as error:
        message = str(error)
        message = message.replace(
            "saved run must be a JSON object containing a sources list",
            "研究项目必须是包含 sources 列表的 JSON 对象",
        ).replace("source IDs must be unique within a saved run", "研究项目中的来源 ID 必须唯一")
        message = re.sub(r"source (\d+) must be a JSON object", r"第 \1 条来源必须是 JSON 对象", message)
        message = re.sub(
            r"source (\d+) must contain string fields: (.*)",
            r"第 \1 条来源的以下字段必须是字符串：\2",
            message,
        )
        message = re.sub(r"source (\d+) text must be a string when present", r"第 \1 条来源的 text 摘录必须是字符串", message)
        raise ValueError(message) from None
    raw_run = json.loads(run_path.read_text(encoding="utf-8"))
    if report_path is not None and Path(report_path).resolve() == run_path.resolve():
        raise ValueError("报告 Markdown 不能与研究项目 JSON 是同一个文件")
    if not _source_records(run):
        raise ValueError("研究项目至少需要一条来源才能导出阅读网页")

    sources = _source_rows(run, raw_run["sources"])
    sources_by_number = {source["number"]: source for source in sources}
    sources_by_id = {source["id"]: source for source in sources}
    aliases: dict[str, int] = {}
    used_source_anchors: set[str] = set()
    for source in sources:
        number = source["number"]
        aliases[source["id"]] = number
        aliases[f"source-{source['id']}"] = number
        aliases[f"source-{number}"] = number
    # Actual exported report anchors take precedence over shorthand aliases.
    for source in sources:
        number = source["number"]
        aliases[_anchor(source["id"], number, used_source_anchors)] = number

    citation_counts: dict[int, int] = {}
    warnings: list[str] = []
    if report_path is not None:
        report_file = Path(report_path)
        try:
            markdown = report_file.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise ValueError(f"找不到报告 Markdown 文件：{report_file}") from None
        report_title, chapter_level, chapters = _markdown_chapters(markdown, title)
        report_sections = _custom_sections(
            chapters,
            chapter_level=chapter_level,
            sources_by_number=sources_by_number,
            source_aliases=aliases,
            citation_counts=citation_counts,
            references_title="来源与本地摘录",
        )
    else:
        report = compose_report(run, title=title)
        report_title = report.title
        question_html = f"<p>{escape(report.question)}</p>"
        report_sections = [
            {
                "id": "research-question",
                "title": "研究问题",
                "level": 1,
                "html": question_html,
                "text": report.question,
            }
        ]
        conclusions = list(report.conclusions)
        if conclusions:
            conclusion_html = "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in conclusions) + "</ul>"
            conclusion_text = "\n".join(conclusions)
        else:
            conclusion_text = "项目尚未记录研究结论。"
            conclusion_html = f"<p>{escape(conclusion_text)}</p>"
        report_sections.append(
            {
                "id": "conclusions",
                "title": "研究结论",
                "level": 1,
                "html": conclusion_html,
                "text": conclusion_text,
            }
        )
        findings_html: list[str] = []
        findings_text: list[str] = []
        for finding_index, finding in enumerate(report.findings, 1):
            citations = " ".join(
                _markdown_html(
                    f"[{sources_by_id[source_id]['number']}]",
                    sources_by_number=sources_by_number,
                    source_aliases=aliases,
                    citation_counts=citation_counts,
                    section_title="证据与发现",
                )
                for source_id in finding.source_ids
                if source_id in sources_by_id
            )
            findings_html.append(
                f"<article><h3>发现 {finding_index}</h3><p>{escape(finding.text)} {citations}</p>"
            )
            findings_text.append(finding.text)
            for evidence in finding.evidence:
                source = sources_by_id.get(evidence.source_id)
                if source:
                    evidence_link = _markdown_html(
                        f"[{source['number']}]",
                        sources_by_number=sources_by_number,
                        source_aliases=aliases,
                        citation_counts=citation_counts,
                        section_title="证据与发现",
                    )
                    findings_html.append(f"<blockquote><p>{escape(evidence.text)} {evidence_link}</p></blockquote>")
                    findings_text.append(evidence.text)
            findings_html.append("</article>")
        if not report.findings:
            findings_html.append("<p>项目来源中没有可用的证据摘录。</p>")
            findings_text.append("项目来源中没有可用的证据摘录。")
        report_sections.append(
            {
                "id": "findings",
                "title": "证据与发现",
                "level": 1,
                "html": "\n".join(findings_html),
                "text": "\n".join(findings_text),
            }
        )

    for source in sources:
        if not source["text"]:
            note = f"来源 [{source['number']}] {source['title']} 未保存本地摘录。"
            if source["url"]:
                note += "离线页面将保留原始链接。"
            warnings.append(note)

    report_sections = _filter_sections(report_sections, sections)
    available_ids = {
        "references",
        "report-content",
        "sources-heading",
        "toc",
        "search-input",
        "search-results",
        "search-index",
        *(source["anchor"] for source in sources),
        *(section["id"] for section in report_sections),
    }
    for section in report_sections:
        available_ids.update(
            unescape(value)
            for value in re.findall(r'\bid="([^"<>]+)"', section["html"])
        )
    _remove_broken_fragment_links(report_sections, available_ids)
    included_citations = {
        citation_id
        for section in report_sections
        for citation_id in re.findall(r'\bid="(cite-\d+-\d+)"', section["html"])
    }
    for source in sources:
        source["backlinks"] = [
            backlink for backlink in source["backlinks"] if backlink["id"] in included_citations
        ]
    return {
        "title": report_title,
        "project_id": str(run.get("run_id") or run.get("id") or ""),
        "question": str(run.get("question") or run.get("topic") or run.get("query") or ""),
        "sections": report_sections,
        "sources": sources,
        "warnings": warnings,
        "search_index": _search_index(report_sections, sources),
    }


def _search_index(
    report_sections: list[dict[str, Any]], sources: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    search_index = [
        {"id": section["id"], "title": section["title"], "text": section["text"], "kind": "section"}
        for section in report_sections
    ]
    search_index.extend(
        {
            "id": source["anchor"],
            "title": f"[{source['number']}] {source['title']}",
            "text": "\n".join(
                value for value in (source["authors"], source["date"], source["url"], source["text"]) if value
            ),
            "kind": "source",
        }
        for source in sources
    )
    return search_index


def export_report_site(
    run_path: str | Path,
    out_path: str | Path,
    *,
    report_path: str | Path | None = None,
    sections: list[str] | None = None,
    title: str | None = None,
) -> Path:
    """Write a self-contained offline reading page for a saved research run."""
    run_file = Path(run_path).resolve()
    output = Path(out_path)
    output_resolved = output.resolve()
    if output_resolved == run_file or (
        report_path is not None and output_resolved == Path(report_path).resolve()
    ):
        raise ValueError("网页输出路径不能覆盖研究项目或报告 Markdown")
    data = build_report_site(run_file, report_path=report_path, sections=sections, title=title)
    from .render import render_html as render_page

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_page(data), encoding="utf-8")
    return output
