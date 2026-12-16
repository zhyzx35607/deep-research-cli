"""Join numbered report passages to locally saved source material."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from ..citation_check.core import (
    _CITATION,
    _FENCE,
    _HEADING,
    _MARKDOWN_LINK,
    _normalize_url,
    _report_references_and_uses,
)


@dataclass(frozen=True)
class ReportPassage:
    chapter: str
    line: int
    end_line: int
    text: str
    before: str
    after: str


@dataclass(frozen=True)
class SavedPassage:
    text: str
    before: str
    after: str
    origin: str
    matched: bool


@dataclass(frozen=True)
class CitationReading:
    number: str
    title: str
    url: str
    source_id: str
    status: str
    passages: tuple[ReportPassage, ...]
    evidence: tuple[SavedPassage, ...]


@dataclass(frozen=True)
class CitationReader:
    path: Path
    run_path: Path | None
    citations: tuple[CitationReading, ...]

    def citation(self, number: int | str) -> CitationReading:
        value = str(number).strip()
        if not value.isascii() or not value.isdigit() or int(value) < 1:
            raise ValueError(f"引用编号必须是正整数：{number}")
        value = str(int(value))
        for citation in self.citations:
            if citation.number == value:
                return citation
        available = "、".join(f"[{citation.number}]" for citation in self.citations) or "无"
        raise KeyError(f"报告中不存在引用 [{value}]；可用引用编号：{available}")


def _text(record: dict, *names: str) -> str:
    for name in names:
        value = record.get(name)
        if (
            isinstance(value, (str, int, float))
            and not isinstance(value, bool)
            and str(value).strip()
        ):
            return str(value).strip()
    return ""


def _read_text(path: Path, label: str) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise ValueError(f"无法读取{label}：{path}：{error}") from error


def _load_sources(path: Path | None) -> list[dict]:
    if path is None:
        return []
    try:
        project = json.loads(_read_text(path, "关联研究文件"))
    except json.JSONDecodeError as error:
        raise ValueError(f"关联研究文件 JSON 格式错误：{path}：{error.msg}") from error
    if not isinstance(project, dict):
        raise TypeError(f"关联研究文件必须是 JSON 对象：{path}")
    records = None
    for name in ("sources", "documents", "results"):
        if name in project:
            records = project[name]
            break
    if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
        raise ValueError(f"关联研究文件必须包含来源对象数组 sources：{path}")
    for record in records:
        for name in ("text", "quote", "snippet", "summary"):
            if record.get(name) is not None and not isinstance(record[name], str):
                raise ValueError(f"保存来源的 {name} 字段必须是文本：{path}")
    return records


def _anchor(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def _record_anchor(record: dict) -> str:
    return _anchor(_text(record, "id", "source_id"))


def _record_number(record: dict) -> str:
    value = _text(record, "citation_number", "report_number", "source_number")
    if not value:
        value = _text(record, "id", "source_id")
    return str(int(value)) if value.isascii() and value.isdigit() else ""


def _url(value: str) -> str:
    try:
        return _normalize_url(value)
    except ValueError:
        return value.strip()


def _resolve(number: str, uses: list, references: list, records: list[dict]):
    urls = {_url(use.url) for use in uses if use.url}
    anchors = {_anchor(use.anchor) for use in uses if use.anchor}
    explicit = bool(urls or anchors)
    candidates = [reference for reference in references if reference.key == number]
    if explicit:
        candidates = [
            reference
            for reference in references
            if (not urls or _url(reference.url) in urls)
            and (not anchors or _anchor(reference.anchor or reference.key) in anchors)
        ]
    conflicting = len(urls) > 1 or len(anchors) > 1
    reference_urls = {_url(reference.url) for reference in candidates if reference.url}
    reference_anchors = {_anchor(reference.anchor) for reference in candidates if reference.anchor}
    if not urls:
        urls = reference_urls
    if not anchors:
        anchors = reference_anchors
    conflicting = conflicting or len(urls) > 1 or (not urls and len(anchors) > 1)
    reference = candidates[0] if candidates else None
    matched = []
    for record in records:
        if urls and _url(_text(record, "url", "source_url")) not in urls:
            continue
        if anchors and _record_anchor(record) not in anchors:
            continue
        if not urls and not anchors and _record_number(record) != number:
            continue
        if record not in matched:
            matched.append(record)
    conflicting = conflicting or len(matched) > 1
    record = matched[0] if len(matched) == 1 and not conflicting else None
    title = _text(record or {}, "title", "name") or (reference.title if reference else "")
    url = next((use.url for use in uses if use.url), "")
    url = url or (reference.url if reference else "") or _text(record or {}, "url", "source_url")
    source_id = _text(record or {}, "id", "source_id")
    resolved = not conflicting and bool(record is not None or reference is not None)
    return record, title or f"引用 [{number}]", url, source_id, resolved


_LIST = re.compile(r"^\s*(?:[-+*]|\d+[.)])\s+")


def _report_passages(lines: list[str], uses: list) -> tuple[ReportPassage, ...]:
    excluded = set()
    fence = ""
    for position, line in enumerate(lines):
        marker = _FENCE.match(line)
        if fence:
            excluded.add(position)
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
        elif marker:
            fence = marker[1]
            excluded.add(position)
        elif line.startswith(("    ", "\t")):
            excluded.add(position)

    def boundary(position: int) -> bool:
        return (
            position < 0
            or position >= len(lines)
            or not lines[position].strip()
            or position in excluded
            or bool(_HEADING.match(lines[position]))
        )

    passages = []
    seen = set()
    for use in uses:
        start = end = use.line - 1
        while not boundary(start - 1) and not _LIST.match(lines[start]):
            if lines[start].lstrip().startswith(">") != lines[start - 1].lstrip().startswith(">"):
                break
            start -= 1
        while not boundary(end + 1) and not _LIST.match(lines[end + 1]):
            if lines[end].lstrip().startswith(">") != lines[end + 1].lstrip().startswith(">"):
                break
            end += 1
        if (start, end) in seen:
            continue
        seen.add((start, end))
        before = start - 1
        after = end + 1
        while before >= 0 and not lines[before].strip():
            before -= 1
        while after < len(lines) and not lines[after].strip():
            after += 1
        passages.append(
            ReportPassage(
                use.chapter,
                start + 1,
                end + 1,
                "\n".join(lines[start : end + 1]),
                lines[before].strip() if not boundary(before) else "",
                lines[after].strip() if not boundary(after) else "",
            )
        )
    return tuple(passages)


def _snapshot(record: dict, run_path: Path | None) -> str:
    source_id = _text(record, "id", "source_id")
    if run_path is None or not source_id:
        return ""
    root = run_path.with_name(run_path.name + ".snapshots")
    path = root / f"{quote(source_id, safe='')}.md"
    metadata = record.get("snapshot")
    try:
        if root.is_symlink():
            return ""
        if isinstance(metadata, dict) and metadata.get("path"):
            if not isinstance(metadata["path"], str):
                return ""
            path = run_path.parent / metadata["path"]
        resolved_root = root.resolve()
        resolved_path = path.resolve()
        if not resolved_path.is_relative_to(resolved_root):
            return ""
        current = path
        while current != root and current != current.parent:
            if current.is_symlink():
                return ""
            current = current.parent
        if path.is_symlink() or not path.is_file():
            return ""
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError, ValueError):
        return ""
    header, separator, body = content.partition("\n---\n")
    if separator and "原始链接：" in header and "保存时间：" in header:
        return body.strip()
    return content.strip()


def _queries(record: dict, passages: tuple[ReportPassage, ...]) -> list[str]:
    candidates = [_text(record, "quote"), _text(record, "snippet")]
    for passage in passages:
        plain = _MARKDOWN_LINK.sub(lambda match: match[1][1:-1], passage.text)
        plain = _CITATION.sub("", plain)
        plain = re.sub(r"[*_`]+", "", plain)
        candidates.extend(plain.splitlines())
        candidates.extend(re.split(r"(?<=[。！？!?;；])\s*", plain))
    result = []
    for candidate in candidates:
        candidate = candidate.strip().strip('“”"「」『』')
        if len(re.sub(r"\s+", "", candidate)) >= 8 and candidate not in result:
            result.append(candidate)
    return result


def _locate(content: str, query: str) -> tuple[int, int] | None:
    position = content.find(query)
    if position >= 0:
        return position, position + len(query)
    compact = []
    offsets = []
    for position, character in enumerate(content):
        if not character.isspace():
            compact.append(character)
            offsets.append(position)
    query = re.sub(r"\s+", "", query)
    position = "".join(compact).find(query)
    if position < 0:
        return None
    return offsets[position], offsets[position + len(query) - 1] + 1


def _evidence(record: dict, run_path: Path | None, passages: tuple[ReportPassage, ...]):
    content = _text(record, "text", "full_text", "content")
    origin = "保存原文"
    if not content:
        content = _snapshot(record, run_path)
        origin = "本地快照原文"
    if not content and isinstance(record.get("pages"), list):
        content = "\n\n".join(
            _text(page, "text") for page in record["pages"] if isinstance(page, dict)
        ).strip()
        origin = "保存的分页原文"
    if content:
        matches = []
        for query in _queries(record, passages):
            location = _locate(content, query)
            if location is None or location in matches:
                continue
            matches.append(location)
        if matches:
            evidence = tuple(
                SavedPassage(
                    content[start:end],
                    content[max(0, start - 180) : start].strip(),
                    content[end : end + 180].strip(),
                    origin,
                    True,
                )
                for start, end in matches
            )
            return "saved", evidence
        return "saved", (SavedPassage(content[:600], "", "", origin, False),)
    excerpt = _text(record, "quote", "snippet")
    if excerpt:
        return "saved", (SavedPassage(excerpt, "", "", "保存摘录（未定位到原文）", False),)
    summary = _text(record, "summary", "abstract")
    if summary:
        return "summary_only", (SavedPassage(summary, "", "", "摘要（非原文）", False),)
    return "missing", ()


def load_citation_reader(
    report_path: str | Path, *, run_path: str | Path | None = None
) -> CitationReader:
    path = Path(report_path)
    markdown = _read_text(path, "报告")
    associated = Path(run_path) if run_path is not None else None
    if associated is None:
        for candidate in (path.with_suffix(".json"), path.with_name(path.name + ".sources.json")):
            if candidate.exists():
                associated = candidate
                break
    records = _load_sources(associated)
    references, uses = _report_references_and_uses(markdown)
    groups: dict[str, list] = {}
    for use in uses:
        if use.key.isascii() and use.key.isdigit() and int(use.key) > 0:
            groups.setdefault(str(int(use.key)), []).append(use)
    citations = []
    lines = markdown.splitlines()
    for number, number_uses in groups.items():
        passages = _report_passages(lines, number_uses)
        record, title, url, source_id, resolved = _resolve(number, number_uses, references, records)
        status, evidence = "unresolved", ()
        if record is not None:
            status, evidence = _evidence(record, associated, passages)
        elif resolved:
            status = "missing"
        citations.append(CitationReading(number, title, url, source_id, status, passages, evidence))
    return CitationReader(path, associated, tuple(citations))
