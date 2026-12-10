"""Check citations in a Markdown research report against its saved source list."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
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


@dataclass(frozen=True)
class _Use:
    key: str
    citation: str
    chapter: str


_CITATION = re.compile(
    r"\[((?:@?[\w][\w:.-]*|\d+)(?:\s*[,;，、]\s*@?[\w][\w:.-]*|\s*[,;，、]\s*\d+)*)\]",
    re.UNICODE,
)
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_URL = re.compile(r"https?://[^\s<>\])}]+", re.IGNORECASE)
_ANCHOR = re.compile(r"<a\s+[^>]*id=[\"'](?:ref|source)-([^\"']+)[\"'][^>]*>", re.IGNORECASE)
_REFERENCE_HEADINGS = {
    "bibliography",
    "references",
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


def _is_reference_heading(title: str) -> bool:
    normalized = title.casefold().strip().strip("：:")
    return normalized in _REFERENCE_HEADINGS


def _split_citation_tokens(value: str) -> list[str]:
    return [part.strip().lstrip("@") for part in re.split(r"\s*[,;，、]\s*", value) if part.strip()]


def _report_references_and_uses(text: str) -> tuple[list[_Source], list[_Use]]:
    references: list[_Source] = []
    uses: list[_Use] = []
    chapter = "正文"
    in_references = False
    pending_anchor = ""
    in_code_fence = False

    for line in text.splitlines():
        if line.lstrip().startswith("```") or line.lstrip().startswith("~~~"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue

        heading = _HEADING.match(line)
        if heading:
            chapter = heading.group(1).strip()
            in_references = _is_reference_heading(chapter)
            pending_anchor = ""
            continue

        if in_references:
            anchor_match = _ANCHOR.search(line)
            if anchor_match:
                pending_anchor = anchor_match.group(1).strip()
            reference = _parse_reference_line(line, pending_anchor)
            if reference is not None:
                references.append(reference)
                pending_anchor = ""
            continue

        for match in _CITATION.finditer(line):
            link_tail = line[match.end() :].lstrip()
            if link_tail.startswith("(") and not link_tail.startswith("(#"):
                continue
            for key in _split_citation_tokens(match.group(1)):
                uses.append(_Use(key, match.group(0), chapter))

    return references, uses


def _parse_reference_line(line: str, anchor: str) -> _Source | None:
    numbered = _NUMBERED_REFERENCE.match(line)
    key = (numbered.group(1) or numbered.group(2)) if numbered else anchor
    if not key:
        return None

    urls = _URL.findall(line)
    url = urls[0].rstrip(".,;:，。；") if urls else ""
    content = numbered.group(3) if numbered else line
    content = _ANCHOR.sub("", content).strip()
    content = content.replace("</a>", "").strip()
    if anchor and not content and not url:
        return None
    content = re.sub(
        r"\[[^\]]*\]\((?:<)?https?://[^)]+\)",
        lambda match: match.group(0).split("](", 1)[0].lstrip("["),
        content,
    )
    content = re.sub(r"https?://[^\s<>]+", "", content).strip()
    content = re.sub(r"`@?[^`]+`", "", content).strip(" \t—–-:：。；;")
    return _Source(key=key, title=content or key, url=url)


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
            source = _Source(reference.key, reference.title, reference.url)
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
    for use in uses:
        source = by_number.get(use.key) if use.key.isdigit() else by_key.get(use.key)
        if source is None:
            issues.append(
                CitationIssue("missing_source", use.chapter, use.citation, f"未找到来源“{use.key}”")
            )
        else:
            source_uses[source.key].append(use)

    for source in sources:
        related_uses = source_uses.get(source.key) or [
            _Use(source.key, f"[{source.key}]", "参考文献")
        ]
        if not source.url:
            for use in related_uses:
                issues.append(
                    CitationIssue(
                        "missing_url", use.chapter, use.citation, f"来源“{source.title}”缺少链接"
                    )
                )
        elif not _valid_url(source.url):
            for use in related_uses:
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
        if _valid_url(source.url):
            url_groups[_normalize_url(source.url)].append(source)

    checked_urls: dict[str, tuple[bool, str]] = {}
    for normalized_url, group in url_groups.items():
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
        checked_urls[normalized_url] = _check_url(first.url, timeout)

    valid_sources: list[CheckedSource] = []
    for source in sources:
        if not _valid_url(source.url):
            continue
        reachable, detail = checked_urls[_normalize_url(source.url)]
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
