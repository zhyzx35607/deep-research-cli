"""Render a standalone reading list with locations in the original report."""

import re
from html import escape

from ..citation_check.core import _MARKDOWN_LINK, _valid_url
from .core import CitationEntry


def _text(value: str) -> str:
    label = _MARKDOWN_LINK.sub(r"\1", value)
    return escape(" ".join(label.splitlines()), quote=False)


def render_markdown(entries: tuple[CitationEntry, ...], report_name: str) -> str:
    count = sum(len(entry.occurrences) for entry in entries)
    lines = [
        "# 引用阅读清单",
        "",
        f"报告：`{report_name}` · 共 {count} 处引用，合并为 {len(entries)} 条。",
        "",
    ]
    if not entries:
        lines.extend(("报告正文中未找到编号引用。", ""))
    for entry in entries:
        title = _text(entry.title) or "待核对"
        numbers = " ".join(dict.fromkeys(f"[{item.number}]" for item in entry.occurrences))
        lines.extend((f"## {numbers} {title}", ""))
        if _valid_url(entry.url) and not re.search(r"[\s<>]", entry.url):
            lines.append(f"[打开来源](<{entry.url}>)")
        elif entry.title:
            lines.append("未提供可用的来源链接。")
        else:
            lines.append("未找到对应来源。")
        lines.append("")
        for item in entry.occurrences:
            lines.append(
                f"- **{_text(item.chapter)}** · 第 {item.line} 行，第 {item.column} 列："
                f"{_text(item.context)}"
            )
        lines.append("")
    return "\n".join(lines)


def _bibtex_escape(value: str) -> str:
    escaped = []
    for character in " ".join(value.split()):
        if character == "\\":
            escaped.append(r"\textbackslash{}")
        elif character in "{}#$%&_":
            escaped.append("\\" + character)
        elif character == "~":
            escaped.append(r"\textasciitilde{}")
        elif character == "^":
            escaped.append(r"\textasciicircum{}")
        else:
            escaped.append(character)
    return "".join(escaped)


def _bibtex(entries: tuple[CitationEntry, ...]) -> str:
    records = []
    used_keys: set[str] = set()
    for entry in entries:
        if not entry.title and not _valid_url(entry.url):
            continue
        base_key = f"source{entry.number}"
        key = base_key
        suffix = 2
        while key in used_keys:
            key = f"{base_key}-{suffix}"
            suffix += 1
        used_keys.add(key)

        fields = {}
        if entry.title:
            fields["title"] = entry.title
        if entry.authors:
            fields["author"] = " and ".join(entry.authors)
        if entry.year:
            fields["year"] = entry.year
        if _valid_url(entry.url):
            fields["url"] = entry.url
        lines = [f"@misc{{{key},"]
        lines.extend(
            f"  {name} = {{{value if name == 'url' else _bibtex_escape(value)}}},"
            for name, value in sorted(fields.items())
        )
        lines[-1] = lines[-1].removesuffix(",")
        lines.append("}")
        records.append("\n".join(lines))
    return "\n\n".join(records) + ("\n" if records else "")


def _ris(entries: tuple[CitationEntry, ...]) -> str:
    records = []
    for entry in entries:
        if not entry.title and not _valid_url(entry.url):
            continue
        lines = ["TY  - ELEC"]
        if entry.title:
            lines.append(f"TI  - {' '.join(entry.title.split())}")
        lines.extend(f"AU  - {' '.join(author.split())}" for author in entry.authors)
        if entry.year:
            lines.append(f"PY  - {entry.year}")
        if entry.publication_date:
            lines.append(f"DA  - {entry.publication_date.replace('-', '/')}")
        if entry.doi:
            lines.append(f"DO  - {' '.join(entry.doi.split())}")
        if _valid_url(entry.url):
            lines.append(f"UR  - {entry.url}")
        numbers = " ".join(dict.fromkeys(f"[{item.number}]" for item in entry.occurrences))
        lines.append(f"N1  - 报告引用编号：{numbers}")
        lines.append("ER  -")
        records.append("\n".join(lines))
    return "\n\n".join(records) + ("\n" if records else "")


def render_export(entries: tuple[CitationEntry, ...], export_format: str) -> str:
    """Render cited sources as BibTeX or RIS, omitting unidentifiable entries."""
    formatters = {"bibtex": _bibtex, "ris": _ris}
    try:
        formatter = formatters[export_format.casefold()]
    except KeyError as error:
        raise ValueError(f"unsupported citation format: {export_format}") from error
    return formatter(entries)
