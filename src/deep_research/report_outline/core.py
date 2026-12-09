"""Build editable, source-linked outlines from saved research evidence."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_TEXT_FIELDS = ("text", "passages", "quote", "evidence", "content", "body", "excerpt", "snippet", "summary")
_PASSAGE_FIELDS = ("text", "quote", "content", "body", "excerpt", "snippet", "summary")
_DEFAULT_SECTION_ORDER = (
    "背景与目标",
    "主要发现",
    "实施进展",
    "挑战与资料局限",
)
_CHALLENGE_CUES = (
    "uncertain", "uncertainty", "could slow", "delay", "delays", "barrier", "risk",
    "not record", "no exact", "depends", "没有记载", "没有给出", "未记载", "不确定",
    "可能减缓", "延误", "障碍", "风险", "不足",
)
_BACKGROUND_CUES = ("approved", "endorsed", "budget", "objective", "批准", "预算", "目标")
_IMPLEMENTATION_CUES = (
    "requires", "require", "need to", "must", "expanding", "maintain", "during construction",
    "需要", "必须", "扩大", "维持", "施工期间", "要求",
)
_FINDING_CUES = (
    "reached", "increased", "accounted for", "represented", "stood at", "增加", "达到", "占",
)
_PROGRESS_CUES = ("reopened", "released", "established", "开放", "发布", "设立")


def _passage_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        passages = []
        for item in value:
            if isinstance(item, str) and item.strip():
                passages.append(item.strip())
            elif isinstance(item, dict):
                passage = next(
                    (
                        item.get(key).strip()
                        for key in _PASSAGE_FIELDS
                        if isinstance(item.get(key), str) and item[key].strip()
                    ),
                    "",
                )
                if passage:
                    passages.append(passage)
        return "\n\n".join(passages)
    return ""


def _source_text(record: dict[str, Any]) -> str:
    for key in _TEXT_FIELDS:
        text = _passage_text(record.get(key))
        if text:
            return text
    return ""


def _sentences(text: str) -> list[tuple[str | None, str]]:
    """Keep source wording intact and retain explicit Markdown section headings."""
    paragraphs = []
    heading = None
    for line in text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        heading_match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if heading_match:
            heading = heading_match.group(1).strip()
            continue
        line = re.sub(r"^\s*(?:#{1,6}\s+|[-*+]\s+|>\s*)+", "", line).strip()
        if line:
            paragraphs.append((heading, line))

    result = []
    for heading, paragraph in paragraphs:
        pieces = re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+(?=[A-Z0-9“\"'])", paragraph)
        for piece in pieces:
            sentence = piece.strip().strip("\"'“”‘’ ")
            if sentence:
                result.append((heading, sentence))
    return result


def _suggested_section(sentence: str) -> str:
    """Group evidence by its role in a report without rewriting source claims."""
    text = sentence.casefold()
    if any(cue in text for cue in _CHALLENGE_CUES):
        return "挑战与资料局限"
    if any(cue in text for cue in _BACKGROUND_CUES):
        return "背景与目标"
    if any(cue in text for cue in _FINDING_CUES):
        return "主要发现"
    if any(cue in text for cue in (*_IMPLEMENTATION_CUES, *_PROGRESS_CUES)):
        return "实施进展"
    return "主要发现"


def generate_outline(run: dict[str, Any], *, title: str | None = None) -> dict[str, Any]:
    """Create an editable outline from the saved source text and evidence excerpts.

    Source sentences are grouped into shared report themes, or into headings already
    present in the source text. Wording stays verbatim and each point keeps its source.
    """
    if not isinstance(run, dict):
        raise TypeError("research run must be a JSON object")
    records = next(
        (run.get(key) for key in ("sources", "documents", "results") if key in run),
        None,
    )
    if not isinstance(records, list):
        raise TypeError("research run must contain a sources array")

    question = str(run.get("question") or run.get("topic") or run.get("query") or "").strip()
    outline_title = title.strip() if title and title.strip() else str(
        run.get("title") or (f"报告大纲：{question}" if question else "研究报告大纲")
    ).strip()
    sources: list[dict[str, str]] = []
    section_items: dict[str, list[dict[str, Any]]] = {}
    explicit_sections: list[str] = []
    source_ids: set[str] = set()
    item_number = 0

    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            continue
        raw_id = record.get("id") or record.get("source_id") or f"source-{index:03d}"
        source_id = str(raw_id)
        if source_id in source_ids:
            raise ValueError(f"source IDs must be unique: {source_id}")
        source_text = _source_text(record)
        passages = _sentences(source_text)
        if not passages:
            continue

        source_ids.add(source_id)
        source = {
            "id": source_id,
            "title": str(record.get("title") or record.get("name") or source_id),
            "url": str(record.get("url") or record.get("link") or ""),
        }
        sources.append(source)
        for heading, sentence in passages:
            item_number += 1
            section_title = heading or _suggested_section(sentence)
            if section_title not in section_items:
                section_items[section_title] = []
                if section_title not in _DEFAULT_SECTION_ORDER:
                    explicit_sections.append(section_title)
            section_items[section_title].append(
                {"id": f"item-{item_number:03d}", "text": sentence, "source_ids": [source_id]}
            )

    if not section_items:
        raise ValueError("研究项目没有可用于大纲的来源正文或证据摘录")

    section_order = [
        title for title in _DEFAULT_SECTION_ORDER if title in section_items
    ] + explicit_sections
    sections = [
        {"id": f"section-{index:03d}", "title": title, "items": section_items[title]}
        for index, title in enumerate(section_order, start=1)
    ]

    return {
        "title": outline_title,
        "question": question,
        "run_id": str(run.get("run_id") or run.get("id") or ""),
        "sources": sources,
        "sections": sections,
    }


def _validate_outline(outline: dict[str, Any]) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    if not isinstance(outline, dict):
        raise TypeError("outline must be a JSON object")
    sources = outline.get("sources")
    sections = outline.get("sections")
    if not isinstance(sources, list) or not isinstance(sections, list):
        raise TypeError("outline must contain sources and sections arrays")
    source_by_id = {}
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("id"), str):
            raise TypeError("each outline source must contain a string ID")
        source_by_id[source["id"]] = source

    seen_item_ids = set()
    for section in sections:
        if not isinstance(section, dict) or not isinstance(section.get("items"), list):
            raise TypeError("each outline section must contain an items array")
        for item in section["items"]:
            if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                raise TypeError("each outline item must contain string text")
            item_id = item.get("id")
            if not isinstance(item_id, str) or item_id in seen_item_ids:
                raise ValueError("outline item IDs must be unique strings")
            seen_item_ids.add(item_id)
            citations = item.get("source_ids")
            if not isinstance(citations, list) or not citations:
                raise ValueError(f"outline item {item_id} must cite at least one source")
            missing = set(citations) - source_by_id.keys()
            if missing:
                raise ValueError(f"outline item {item_id} references unknown source IDs: {', '.join(sorted(missing))}")
    return sources, sections


def render_outline_markdown(outline: dict[str, Any]) -> str:
    """Render an editable outline with inline source links and a reference list."""
    sources, sections = _validate_outline(outline)
    source_numbers = {source["id"]: number for number, source in enumerate(sources, start=1)}
    lines = [f"# {str(outline.get('title') or '研究报告大纲').strip()}", ""]
    if outline.get("question"):
        lines.extend((f"研究问题：{str(outline['question']).strip()}", ""))
    if outline.get("run_id"):
        lines.extend((f"研究项目：`{outline['run_id']}`", ""))

    for section_number, section in enumerate(sections, start=1):
        lines.extend((f"## {section_number}. {str(section.get('title') or '未命名章节').strip()}", ""))
        for item in section["items"]:
            citations = []
            for source_id in item["source_ids"]:
                source = next(source for source in sources if source["id"] == source_id)
                number = source_numbers[source_id]
                url = str(source.get("url") or "")
                if url.lower().startswith(("https://", "http://")):
                    citations.append(f"[{number}](<{url}>)")
                else:
                    citations.append(f"[{number}]")
            lines.append(f"- {item['text'].strip()} {' '.join(citations)}")
        lines.append("")

    lines.extend(("## 来源", ""))
    for number, source in enumerate(sources, start=1):
        title_text = str(source.get("title") or source["id"])
        url = str(source.get("url") or "")
        if url.lower().startswith(("https://", "http://")):
            title_text = f"[{title_text}](<{url}>)"
        lines.append(f"[{number}] {title_text}（ID：`{source['id']}`）")
    lines.append("")
    return "\n".join(lines)


def load_outline(path: str | Path) -> dict[str, Any]:
    """Load a user-editable outline JSON file."""
    with Path(path).open(encoding="utf-8") as outline_file:
        outline = json.load(outline_file)
    _validate_outline(outline)
    return outline


def save_outline(outline: dict[str, Any], path: str | Path) -> None:
    """Save an outline as readable UTF-8 JSON for later editing or export."""
    _validate_outline(outline)
    Path(path).write_text(json.dumps(outline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
