"""Audit citation numbering within a Markdown research report."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .core import _normalize_url, _report_references_and_uses, _Source, _valid_url

_BLOCK_START = re.compile(r"^ {0,3}(?:#{1,6}\s|[-+*]\s+|\d+[.)]\s+|>|`{3,}|~{3,})")


@dataclass(frozen=True)
class CitationAuditIssue:
    kind: str
    line: int
    citation: str
    chapter: str
    detail: str
    context: str = ""
    source_line: int = 0
    source_title: str = ""


@dataclass(frozen=True)
class CitationAudit:
    report_path: str
    issues: tuple[CitationAuditIssue, ...] = field(default_factory=tuple)


def audit_report(report_path: str | Path) -> CitationAudit:
    """Check report citations against its own numbered reference entries."""
    report_file = Path(report_path)
    report_text = report_file.read_text(encoding="utf-8")
    lines = report_text.splitlines()
    references, uses = _report_references_and_uses(report_text)
    references_by_key: dict[str, list[_Source]] = defaultdict(list)
    for reference in references:
        references_by_key[reference.key].append(reference)

    issues: list[CitationAuditIssue] = []
    used_keys: set[str] = set()
    for use in uses:
        candidates = references_by_key.get(use.key, [])
        if not candidates:
            issues.append(
                CitationAuditIssue(
                    "missing_source",
                    use.line,
                    use.citation,
                    use.chapter,
                    f"未找到编号 [{use.key}] 对应的参考文献条目",
                    _paragraph_context(lines, use.line, use.context),
                )
            )
        else:
            used_keys.add(use.key)

    for key, entries in references_by_key.items():
        for duplicate in entries[1:]:
            first = entries[0]
            issues.append(
                CitationAuditIssue(
                    "duplicate_number",
                    duplicate.line,
                    f"[{key}]",
                    "参考文献",
                    f"编号 [{key}] 重复；首次出现于第 {first.line} 行",
                    source_line=first.line,
                    source_title=duplicate.title,
                )
            )
        if key not in used_keys:
            for entry in entries[:1]:
                issues.append(
                    CitationAuditIssue(
                        "unused_source",
                        entry.line,
                        f"[{key}]",
                        "参考文献",
                        "来源条目未在正文中使用",
                        source_line=entry.line,
                        source_title=entry.title,
                    )
                )

    references_by_url: dict[str, list[_Source]] = defaultdict(list)
    for reference in references:
        if reference.url and _valid_url(reference.url):
            references_by_url[_normalize_url(reference.url)].append(reference)

    for url, entries in references_by_url.items():
        for duplicate in entries[1:]:
            first = entries[0]
            issues.append(
                CitationAuditIssue(
                    "duplicate_url",
                    duplicate.line,
                    f"[{duplicate.key}]",
                    "参考文献",
                    f"来源 [{duplicate.key}]“{duplicate.title or duplicate.key}”与第 "
                    f"{first.line} 行来源 [{first.key}]“{first.title or first.key}”"
                    f"指向同一地址：{url}",
                    source_line=first.line,
                    source_title=duplicate.title,
                )
            )

    issues.sort(key=lambda issue: (issue.line, issue.kind, issue.citation))
    return CitationAudit(str(report_file), tuple(issues))


def _paragraph_context(lines: list[str], line_number: int, fallback: str) -> str:
    index = line_number - 1
    if not 0 <= index < len(lines) or lines[index].strip() != fallback:
        return fallback
    if _BLOCK_START.match(lines[index]):
        return fallback

    start = index
    while start > 0 and lines[start - 1].strip() and not _BLOCK_START.match(lines[start - 1]):
        start -= 1
    end = index + 1
    while end < len(lines) and lines[end].strip() and not _BLOCK_START.match(lines[end]):
        end += 1
    return " ".join(line.strip() for line in lines[start:end])


def render_markdown(result: CitationAudit) -> str:
    """Render a concise Simplified Chinese audit report."""
    lines = [
        "# 报告引用编号检查",
        "",
        f"报告：`{result.report_path}`",
        "",
        "本检查只核对报告内部的引用编号与参考文献条目，不验证来源真实性或主张准确性。",
        "",
    ]
    if not result.issues:
        lines.extend(("未发现影响交付的引用编号问题。", ""))
        return "\n".join(lines)

    lines.extend((f"发现 {len(result.issues)} 项影响交付的问题：", ""))
    labels = {
        "missing_source": "无对应来源",
        "duplicate_number": "重复编号",
        "duplicate_url": "重复来源地址",
        "unused_source": "正文未使用来源",
    }
    for issue in result.issues:
        lines.append(
            f"- **{labels[issue.kind]}** `{issue.citation}`：第 {issue.line} 行，"
            f"章节“{issue.chapter}”；{issue.detail}。"
        )
        if issue.source_title:
            label = "重复条目" if issue.kind == "duplicate_url" else "对应来源"
            lines.append(f"  {label}：{issue.source_title or '（未填写标题）'}")
        if issue.context:
            lines.append(f"  段落：{issue.context}")
    lines.append("")
    return "\n".join(lines)
