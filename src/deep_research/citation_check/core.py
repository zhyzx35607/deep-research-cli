"""Check citations in a Markdown research report against its saved source list."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from html import unescape
from html.entities import html5
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class CitationIssue:
    kind: str
    chapter: str
    citation: str
    detail: str
    url: str = ""


@dataclass(frozen=True)
class CheckedSource:
    citation: str
    title: str
    url: str


@dataclass(frozen=True)
class CitationCheck:
    report_path: str
    citation_count: int
    issues: tuple[CitationIssue, ...] = field(default_factory=tuple)
    valid_sources: tuple[CheckedSource, ...] = field(default_factory=tuple)


@dataclass
class _Source:
    key: str
    title: str
    url: str
    anchor: str = ""
    line: int = 0


@dataclass(frozen=True)
class _Use:
    key: str
    citation: str
    chapter: str
    url: str = ""
    line: int = 0
    column: int = 0
    context: str = ""
    anchor: str = ""


_CITATION = re.compile(
    r"\[((?:@?[\w][\w:.-]*|\d+)(?:\s*[,;，、]\s*@?[\w][\w:.-]*|\s*[,;，、]\s*\d+)*)\]",
    re.UNICODE,
)
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_SETEXT_HEADING = re.compile(r"^ {0,3}(=+|-+)\s*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LIST_ITEM = re.compile(r"^( *)(?:[-+*]|\d+[.)])(?:[ \t]+|$)")
_PLAIN_DESTINATION = r"(?:[^\s<>()]|\((?:[^\s<>()]|\([^\s<>()]*\))*\))+"
_URL = re.compile(rf"https?://{_PLAIN_DESTINATION}", re.IGNORECASE)
_LINK_TITLE = r'''(?:"[^"]*"|'[^']*'|\([^)]*\))'''
_MARKDOWN_LINK_DESTINATION = re.compile(
    rf"\(\s*(?:<([^>]*)>|({_PLAIN_DESTINATION}))(?:\s+{_LINK_TITLE})?\s*\)"
)
_MARKDOWN_LINK_LABEL = r"\[(?:\\.|[^\[\]\\]|\[(?:\\.|[^\[\]\\])*\])*\]"
_MARKDOWN_LINK = re.compile(
    rf"!?({_MARKDOWN_LINK_LABEL}){_MARKDOWN_LINK_DESTINATION.pattern}"
)
_MARKDOWN_REFERENCE_DEFINITION = re.compile(
    r"^\s{0,3}\[(\d+)\]:\s*(<https?://[^\s<>]+>|https?://[^\s<>]+)"
    rf"(?:\s+({_LINK_TITLE}))?\s*$",
    re.IGNORECASE,
)
_ANCHOR = re.compile(r"<a\s+[^>]*id=[\"'](?:ref|source)-([^\"']+)[\"'][^>]*>", re.IGNORECASE)
_REFERENCE_HEADINGS = {
    "bibliography",
    "references",
    "references and notes",
    "sources",
    "works cited",
    "来源",
    "来源与本地摘录",
    "参考资料",
    "参考文献",
    "文献",
    "引用文献",
    "资料来源",
}
_NUMBERED_REFERENCE = re.compile(r"^\s*(?:[-*]\s*)?(?:\[(\d+)\]\s*|(\d+)[.)、:：]\s+)(.*)$")
_MARKDOWN_ESCAPE = re.compile(
    r"\\([!-/:-@\[-`{-~])|&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});"
)


def _unescape_markdown(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        if match[1] is not None:
            return match[1]
        entity = match[0]
        return unescape(entity) if entity.startswith("&#") else html5.get(entity[1:], entity)

    return _MARKDOWN_ESCAPE.sub(replace, value)


def _heading_name(title: str) -> str:
    normalized = title.casefold().strip().strip("：:")
    normalized = re.sub(r"^\d+\s*[.)、:：]?\s*", "", normalized)
    return re.sub(r"\s*[（(][^（）()]*[）)]\s*$", "", normalized).strip()


def _split_citation_tokens(value: str) -> list[str]:
    return [part.strip().lstrip("@") for part in re.split(r"\s*[,;，、]\s*", value) if part.strip()]


def _report_references_and_uses(text: str) -> tuple[list[_Source], list[_Use]]:
    references: list[_Source] = []
    uses: list[_Use] = []
    chapter = "正文"
    section_level = 0
    section = ""
    pending_anchor = ""
    fence = ""
    list_indents: list[int] = []
    setext_underline_line = 0
    lines = text.splitlines()

    for line_number, line in enumerate(lines, 1):
        if line_number == setext_underline_line:
            continue
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        if line.startswith("\t"):
            continue

        heading = _HEADING.match(line)
        title = heading[2] if heading else ""
        title_start = heading.start(2) if heading else 0
        level = len(heading[1]) if heading else 0
        if (
            not heading
            and line.strip()
            and not line.startswith("    ")
            and (
                not _LIST_ITEM.match(line)
                or _heading_name(line.strip()) in _REFERENCE_HEADINGS
            )
            and line_number < len(lines)
        ):
            setext = _SETEXT_HEADING.match(lines[line_number])
            if setext:
                level = 1 if setext[1].startswith("=") else 2
                title = line.strip()
                title_start = len(line) - len(line.lstrip())
                setext_underline_line = line_number + 1

        if title:
            list_indents.clear()
            if level <= section_level:
                section, section_level = "", 0
            if section == "contents":
                continue
            if section == "references":
                if reference := _parse_reference_line(title, pending_anchor, line_number):
                    references.append(reference)
                pending_anchor = ""
                continue
            if (
                section == "digest"
                and title.startswith("[")
                and (reference := _parse_reference_line(title, "", line_number))
            ):
                references.append(reference)
                following = line_number
                while following < len(lines) and not lines[following].strip():
                    following += 1
                quote = lines[following].strip() if following < len(lines) else ""
                uses.append(
                    _Use(
                        reference.key,
                        f"[{reference.key}]",
                        chapter,
                        line=line_number,
                        column=title_start + 1,
                        context=quote[1:].strip() if quote.startswith(">") else line.strip(),
                    )
                )
                continue
            chapter = title
            name = _heading_name(title)
            if name in _REFERENCE_HEADINGS:
                section, section_level = "references", level
            elif name in {"contents", "table of contents", "目录", "目次"}:
                section, section_level = "contents", level
            elif name == "source digest":
                section, section_level = "digest", level
            pending_anchor = ""
            if section in {"contents", "references", "digest"}:
                continue
        else:
            list_item = _LIST_ITEM.match(line)
            if line.startswith("    "):
                if list_item is None:
                    continue
                indent = len(list_item[1])
                if not any(parent_indent < indent for parent_indent in list_indents):
                    continue
                while list_indents and list_indents[-1] >= indent:
                    list_indents.pop()
                list_indents.append(indent)
            elif list_item:
                indent = len(list_item[1])
                while list_indents and list_indents[-1] >= indent:
                    list_indents.pop()
                list_indents.append(indent)
            elif line.strip() and not line.startswith(" "):
                list_indents.clear()

        if section == "contents":
            continue
        if section == "references":
            anchor_match = _ANCHOR.search(line)
            if anchor_match:
                pending_anchor = anchor_match.group(1).strip()
            reference = _parse_reference_line(line, pending_anchor, line_number)
            if reference is not None:
                references.append(reference)
                pending_anchor = ""
            continue

        if section == "digest" and line.lstrip().startswith(">"):
            continue

        if _MARKDOWN_REFERENCE_DEFINITION.match(line):
            if reference := _parse_reference_line(line, "", line_number):
                references.append(reference)
            continue

        citation_text = re.sub(r"(`+).*?\1", lambda match: " " * len(match.group(0)), line)
        citation_text = _MARKDOWN_LINK.sub(
            lambda link: link[0] if _CITATION.fullmatch(link[1]) else " " * len(link[0]),
            citation_text,
        )
        for match in _CITATION.finditer(citation_text):
            if match.start() and citation_text[match.start() - 1] in ("!", "\\"):
                continue
            link_tail = citation_text[match.end() :].lstrip()
            raw_tokens = re.split(r"\s*[,;，、]\s*", match.group(1))
            is_numeric_or_at_label = all(
                token.strip().isdigit() or token.strip().startswith("@")
                for token in raw_tokens
            )
            if (
                link_tail.startswith("(")
                and not link_tail.startswith("(#")
                and not is_numeric_or_at_label
            ):
                continue
            link = _MARKDOWN_LINK_DESTINATION.match(link_tail)
            link_url = ""
            anchor = ""
            if link:
                link_url = link.group(1) or link.group(2) or ""
                if link_url.startswith("#"):
                    fragment = link_url.casefold()
                    if fragment.startswith(("#source-", "#ref-")):
                        anchor = fragment.split("-", 1)[1]
                    link_url = ""
            for key in _split_citation_tokens(match.group(1)):
                uses.append(
                    _Use(
                        key,
                        match.group(0),
                        chapter,
                        link_url,
                        line_number,
                        match.start() + 1,
                        line.strip(),
                        anchor,
                    )
                )

    return references, uses


def _parse_reference_line(line: str, anchor: str, line_number: int = 0) -> _Source | None:
    line = _ANCHOR.sub("", line).replace("</a>", "").strip()
    if definition := _MARKDOWN_REFERENCE_DEFINITION.match(line):
        return _Source(
            definition[1],
            (definition[3] or "")[1:-1],
            definition[2].strip("<>"),
            anchor,
            line_number,
        )

    numbered = _NUMBERED_REFERENCE.match(line)
    key = (numbered.group(1) or numbered.group(2)) if numbered else anchor
    if not key:
        return None

    content = numbered.group(3) if numbered else line
    if anchor and not content:
        return None
    if link := _MARKDOWN_LINK.match(content.lstrip(".。:： \t")):
        title = _unescape_markdown(link[1][1:-1]).strip()
        url = _unescape_markdown(link[2] or link[3] or "")
    else:
        found = _URL.search(line)
        url = found[0].rstrip(".,;:，。；]}") if found else ""
        title = re.sub(r"\s*(?:\(`[^`]+`\)|（ID：`[^`]+`）)\s*$", "", content)
        title = re.sub(r"https?://[^\s<>]+", "", title).strip()
        title = re.sub(r"<\s*>", "", title).strip()
        title = re.sub(r"`@?[^`]+`", "", title).strip(" \t.。—–-:：；;")
    return _Source(key=key, title=title, url=url, anchor=anchor, line=line_number)


def _load_run_sources(path: str | Path | None) -> list[_Source]:
    if path is None:
        return []
    run_path = Path(path)
    try:
        run = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"研究项目 JSON 格式错误：{run_path}：{error.msg}") from error
    if not isinstance(run, dict) or not isinstance(run.get("sources"), list):
        raise TypeError(f"研究项目必须包含 sources 数组：{run_path}")

    sources = []
    for index, raw in enumerate(run["sources"], 1):
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("id") or raw.get("source_id") or index).strip()
        title = str(raw.get("title") or key).strip()
        url = str(raw.get("url") or raw.get("source_url") or "").strip()
        sources.append(_Source(key=key, title=title, url=url))
    return sources


def _valid_url(url: str) -> bool:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    return parts.scheme.casefold() in {"http", "https"} and bool(parts.netloc)


def _normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return url.strip().rstrip("/")
    return urlunsplit(
        (parts.scheme.casefold(), parts.netloc.casefold(), parts.path.rstrip("/"), parts.query, "")
    )


def _check_url(url: str, timeout: float) -> tuple[bool, str]:
    request = Request(
        url,
        headers={"User-Agent": "deep-research-citation-check/1.0", "Range": "bytes=0-0"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            response.read(1)
            status = response.getcode()
            if status is not None and status >= 400:
                return False, f"HTTP {status}"
            return True, ""
    except HTTPError as error:
        return False, f"HTTP {error.code}"
    except (URLError, TimeoutError, OSError, ValueError) as error:
        reason = getattr(error, "reason", error)
        return False, str(reason).strip() or "连接失败"


def _merge_sources(run_sources: list[_Source], report_sources: list[_Source]) -> list[_Source]:
    merged = list(run_sources)
    by_key = {source.key: source for source in merged}
    for reference in report_sources:
        source = by_key.get(reference.key)
        if source is None and reference.key.isdigit():
            reference_number = int(reference.key)
            if 1 <= reference_number <= len(run_sources):
                source = run_sources[reference_number - 1]
        if source is None:
            source = _Source(reference.key, reference.title or reference.key, reference.url)
            merged.append(source)
            by_key[reference.key] = source
        else:
            if source.title == source.key and reference.title:
                source.title = reference.title
            if not source.url:
                source.url = reference.url
    return merged


def _source_indexes(sources: list[_Source]) -> tuple[dict[str, _Source], dict[str, _Source]]:
    by_key = {source.key: source for source in sources}
    by_number = {str(index): source for index, source in enumerate(sources, 1)}
    by_key.update(by_number)
    return by_key, by_number


def check_report(
    report_path: str | Path,
    run_path: str | Path | None = None,
    timeout: float = 5.0,
) -> CitationCheck:
    """Check Markdown citations against a saved run and report bibliography."""
    report_file = Path(report_path)
    report_text = report_file.read_text(encoding="utf-8")
    report_sources, uses = _report_references_and_uses(report_text)
    run_sources = _load_run_sources(run_path)
    sources = _merge_sources(run_sources, report_sources)
    by_key, by_number = _source_indexes(sources)

    if not run_sources:
        by_number = {source.key: source for source in report_sources if source.key.isdigit()}

    issues: list[CitationIssue] = []
    source_uses: dict[str, list[_Use]] = defaultdict(list)
    relevant_source_keys: set[str] = set()
    linked_url_uses: dict[str, list[_Use]] = defaultdict(list)
    for use in uses:
        if use.url:
            if _valid_url(use.url):
                linked_url_uses[_normalize_url(use.url)].append(use)
            else:
                issues.append(
                    CitationIssue(
                        "missing_url", use.chapter, use.citation, "引用链接格式无效", use.url
                    )
                )
        source = by_number.get(use.key) if use.key.isdigit() else by_key.get(use.key)
        if source is None:
            issues.append(
                CitationIssue("missing_source", use.chapter, use.citation, f"未找到来源“{use.key}”")
            )
        else:
            source_uses[source.key].append(use)
            relevant_source_keys.add(source.key)

    for reference in report_sources:
        source = by_number.get(reference.key) if reference.key.isdigit() else by_key.get(reference.key)
        if source is not None:
            relevant_source_keys.add(source.key)

    for source in sources:
        if source.key not in relevant_source_keys:
            continue
        related_uses = source_uses.get(source.key) or [
            _Use(source.key, f"[{source.key}]", "参考文献")
        ]
        for use in related_uses:
            # A report-level link is sufficient for this citation even when
            # the saved project source has no URL of its own.
            if use.url:
                continue
            if not source.url:
                issues.append(
                    CitationIssue(
                        "missing_url", use.chapter, use.citation, f"来源“{source.title}”缺少链接"
                    )
                )
            elif not _valid_url(source.url):
                issues.append(
                    CitationIssue(
                        "missing_url",
                        use.chapter,
                        use.citation,
                        f"来源“{source.title}”的链接格式无效",
                        source.url,
                    )
                )

    url_groups: dict[str, list[_Source]] = defaultdict(list)
    for source in sources:
        if source.key in relevant_source_keys and _valid_url(source.url):
            url_groups[_normalize_url(source.url)].append(source)

    checked_urls: dict[str, tuple[bool, str, str]] = {}
    urls_to_check = dict.fromkeys((*url_groups, *linked_url_uses))
    for normalized_url in urls_to_check:
        group = url_groups.get(normalized_url, [])
        url = group[0].url if group else linked_url_uses[normalized_url][0].url
        reachable, detail = _check_url(url, timeout)
        checked_urls[normalized_url] = (reachable, detail, url)
        if not group:
            continue
        first = group[0]
        for duplicate in group[1:]:
            related_uses = source_uses.get(duplicate.key) or [
                _Use(duplicate.key, f"[{duplicate.key}]", "参考文献")
            ]
            for use in related_uses:
                issues.append(
                    CitationIssue(
                        "duplicate_url",
                        use.chapter,
                        use.citation,
                        f"与来源“{first.title}”重复使用同一链接",
                        duplicate.url,
                    )
                )

    valid_sources: list[CheckedSource] = []
    for source in sources:
        if source.key not in relevant_source_keys or not _valid_url(source.url):
            continue
        reachable, detail, _ = checked_urls[_normalize_url(source.url)]
        related_uses = source_uses.get(source.key) or [
            _Use(source.key, f"[{source.key}]", "参考文献")
        ]
        if reachable:
            valid_sources.append(CheckedSource(source.key, source.title, source.url))
        else:
            for use in related_uses:
                issues.append(
                    CitationIssue(
                        "unreachable_url",
                        use.chapter,
                        use.citation,
                        f"网页无法打开：{detail}",
                        source.url,
                    )
                )

    for normalized_url, linked_uses in linked_url_uses.items():
        reachable, detail, url = checked_urls[normalized_url]
        for use in linked_uses:
            if reachable:
                title = use.citation.strip("[]")
                valid_sources.append(CheckedSource(title, title, url))
                continue
            issue = CitationIssue(
                "unreachable_url",
                use.chapter,
                use.citation,
                f"网页无法打开：{detail}",
                url,
            )
            if issue not in issues:
                issues.append(issue)

    return CitationCheck(str(report_file), len(uses), tuple(issues), tuple(valid_sources))


def render_markdown(result: CitationCheck) -> str:
    """Render a Simplified Chinese, section-grouped citation checklist."""
    lines = [
        "# 引用核对清单",
        "",
        f"报告：`{result.report_path}`",
        "",
        f"共检查 {result.citation_count} 处引用，发现 {len(result.issues)} 项待核对。",
        "",
    ]
    if result.issues:
        grouped: dict[str, list[CitationIssue]] = {}
        for issue in result.issues:
            grouped.setdefault(issue.chapter, []).append(issue)
        for chapter, chapter_issues in grouped.items():
            lines.extend((f"## {chapter}", ""))
            for issue in chapter_issues:
                label = {
                    "missing_source": "缺失来源",
                    "missing_url": "缺少链接",
                    "duplicate_url": "重复链接",
                    "unreachable_url": "无法打开",
                }.get(issue.kind, "待核对")
                citation = f"`{issue.citation}`"
                if issue.url and issue.kind == "unreachable_url":
                    detail = f"{issue.detail}：[打开网页](<{issue.url}>)"
                else:
                    detail = issue.detail
                lines.append(f"- **{label}** {citation}：{detail}")
            lines.append("")
    else:
        lines.extend(("## 检查结果", "", "未发现待核对问题。", ""))

    lines.extend(("## 可访问来源", ""))
    if result.valid_sources:
        seen: set[str] = set()
        for source in result.valid_sources:
            normalized = _normalize_url(source.url)
            if normalized in seen:
                continue
            seen.add(normalized)
            lines.append(f"- [{source.title}](<{source.url}>)（来源 `{source.citation}`）")
    else:
        lines.append("没有确认可访问的来源链接。")
    lines.append("")
    return "\n".join(lines)
