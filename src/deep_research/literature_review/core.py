"""BibTeX import and source-grounded literature review generation."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


def _skip_space(text: str, position: int) -> int:
    while position < len(text) and (text[position].isspace() or text[position] == ","):
        position += 1
    return position


def _read_delimited(text: str, position: int) -> tuple[str, int]:
    opening = text[position]
    closing = "}" if opening == "{" else '"'
    depth = 1
    start = position + 1
    position += 1
    while position < len(text):
        char = text[position]
        if char == "\\":
            position += 2
            continue
        if opening == "{" and char == "{":
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return text[start:position], position + 1
        position += 1
    raise ValueError("BibTeX contains an unterminated field value")


def _read_value(text: str, position: int) -> tuple[str, int]:
    chunks = []
    while True:
        position = _skip_space(text, position)
        if position >= len(text):
            break
        if text[position] in '{"':
            chunk, position = _read_delimited(text, position)
        else:
            start = position
            while position < len(text) and text[position] not in ",#})\n\r":
                position += 1
            chunk = text[start:position].strip()
        if chunk:
            chunks.append(chunk)
        position = _skip_space(text, position)
        if position >= len(text) or text[position] != "#":
            break
        position += 1
    return "".join(chunks).strip(), position


def _parse_fields(body: str) -> tuple[str, dict[str, str]]:
    first_comma = body.find(",")
    if first_comma < 0:
        raise ValueError("BibTeX entry is missing its citation key")
    key = body[:first_comma].strip()
    if not key:
        raise ValueError("BibTeX entry has an empty citation key")
    fields = {}
    position = first_comma + 1
    while position < len(body):
        position = _skip_space(body, position)
        if position >= len(body):
            break
        name_match = re.match(r"[A-Za-z][A-Za-z0-9_:-]*", body[position:])
        if not name_match:
            raise ValueError(f"BibTeX entry {key!r} has an invalid field near {body[position:position + 20]!r}")
        name = name_match.group().casefold()
        position += len(name_match.group())
        position = _skip_space(body, position)
        if position >= len(body) or body[position] != "=":
            raise ValueError(f"BibTeX field {name!r} in {key!r} is missing '='")
        value, position = _read_value(body, position + 1)
        fields[name] = value
        while position < len(body) and body[position].isspace():
            position += 1
        if position < len(body) and body[position] == ",":
            position += 1
    return key, fields


def _entries(source: str) -> list[tuple[str, str, dict[str, str]]]:
    parsed = []
    position = 0
    while True:
        start = source.find("@", position)
        if start < 0:
            return parsed
        type_match = re.match(r"@\s*([A-Za-z]+)\s*([({])", source[start:])
        if not type_match:
            position = start + 1
            continue
        entry_type = type_match.group(1).casefold()
        opening = type_match.group(2)
        closing = "}" if opening == "{" else ")"
        body_start = start + type_match.end()
        depth = 1
        cursor = body_start
        in_quote = False
        brace_depth = 0
        while cursor < len(source) and depth:
            char = source[cursor]
            if char == "\\":
                cursor += 2
                continue
            if opening == "{":
                if char == '"' and depth == 1:
                    in_quote = not in_quote
                elif not in_quote and char == "{":
                    depth += 1
                elif not in_quote and char == "}":
                    depth -= 1
            elif char == '"' and brace_depth == 0:
                in_quote = not in_quote
            elif not in_quote and char == "{":
                brace_depth += 1
            elif not in_quote and char == "}" and brace_depth:
                brace_depth -= 1
            elif not in_quote and brace_depth == 0 and char == opening:
                depth += 1
            elif not in_quote and brace_depth == 0 and char == closing:
                depth -= 1
            cursor += 1
        if depth:
            raise ValueError(f"BibTeX @{entry_type} entry is unterminated")
        if entry_type not in {"comment", "preamble", "string"}:
            key, fields = _parse_fields(source[body_start:cursor - 1])
            parsed.append((key, entry_type, fields))
        position = cursor


def _split_authors(value: str) -> list[str]:
    authors = []
    start = 0
    position = 0
    brace_depth = 0
    while position < len(value):
        char = value[position]
        if char == "\\":
            position += 2
            continue
        if char == "{":
            brace_depth += 1
        elif char == "}" and brace_depth:
            brace_depth -= 1
        elif (
            brace_depth == 0
            and value[position : position + 3].casefold() == "and"
            and (position == 0 or value[position - 1].isspace())
            and (position + 3 == len(value) or value[position + 3].isspace())
        ):
            authors.append(value[start:position].strip())
            position += 3
            while position < len(value) and value[position].isspace():
                position += 1
            start = position
            continue
        position += 1
    final_author = value[start:].strip()
    if final_author:
        authors.append(final_author)
    return [
        author[1:-1].strip()
        if author.startswith("{") and author.endswith("}")
        else author
        for author in authors
    ]


def load_library(
    bibtex_path: str | Path,
    attachments: Mapping[str, str | Path] | None = None,
) -> list[dict]:
    """Load BibTeX metadata and only the attachment text explicitly supplied by key."""
    source = Path(bibtex_path).read_text(encoding="utf-8-sig")
    parsed = _entries(source)
    seen = set()
    attachment_paths = attachments or {}
    unknown_keys = set(attachment_paths) - {key for key, _, _ in parsed}
    if unknown_keys:
        raise ValueError(f"Attachment citation key(s) not found in BibTeX: {', '.join(sorted(unknown_keys))}")

    records = []
    for key, entry_type, fields in parsed:
        if key in seen:
            raise ValueError(f"Duplicate BibTeX citation key: {key}")
        seen.add(key)
        title = fields.get("title", "").strip()
        author_value = fields.get("author", fields.get("editor", "")).strip()
        authors = _split_authors(author_value)
        abstract = fields.get("abstract", "").strip()
        attachment_text = ""
        if key in attachment_paths:
            attachment_text = Path(attachment_paths[key]).read_text(encoding="utf-8-sig").strip()
        content_level = "local_text" if attachment_text else "abstract" if abstract else "metadata_only"
        records.append(
            {
                "key": key,
                "entry_type": entry_type,
                "fields": fields,
                "title": title or key,
                "authors": authors,
                "year": fields.get("year", fields.get("date", "")).strip(),
                "abstract": abstract,
                "attachment_text": attachment_text,
                "content_level": content_level,
            }
        )
    return records


def preview_library(entries: list[dict]) -> dict:
    """Describe available material per record without implying full-text review."""
    preview = []
    for entry in entries:
        level = entry["content_level"]
        available = []
        missing = []
        if entry["abstract"]:
            available.append("abstract")
        else:
            missing.append("abstract")
        if entry["attachment_text"]:
            available.append("local_text")
            missing.append("full_text_completeness_unverified")
        else:
            missing.append("full_text")
        preview.append(
            {
                "key": entry["key"],
                "title": entry["title"],
                "authors": entry["authors"],
                "year": entry["year"],
                "content_level": level,
                "available_content": available,
                "missing_content": missing,
                "completeness_verified": False if entry["attachment_text"] else None,
            }
        )
    return {
        "entries": preview,
        "counts": {
            "total": len(preview),
            "with_abstract": sum("abstract" in item["available_content"] for item in preview),
            "with_local_text": sum("local_text" in item["available_content"] for item in preview),
            "metadata_only": sum(item["content_level"] == "metadata_only" for item in preview),
        },
    }


def _evidence_sources(entries: list[dict]) -> list[dict]:
    sources = []
    for entry in entries:
        if entry["abstract"]:
            sources.append(
                {"key": entry["key"], "title": entry["title"], "content_level": "abstract", "text": entry["abstract"]}
            )
        if entry["attachment_text"]:
            sources.append(
                {"key": entry["key"], "title": entry["title"], "content_level": "local_text", "text": entry["attachment_text"]}
            )
    return sources


def _validate_item(item: dict, sources: dict[str, list[dict]]) -> dict:
    if not isinstance(item, dict) or not isinstance(item.get("claim"), str) or not item["claim"].strip():
        fields = sorted(item) if isinstance(item, dict) else type(item).__name__
        raise ValueError(f"The model returned a review item without a claim (received {fields})")
    evidence = item.get("evidence")
    citations = item.get("citations")
    if not isinstance(evidence, list) or not evidence or not isinstance(citations, list):
        raise ValueError("Every review claim must include citations and exact supporting excerpts")
    validated = []
    cited = set()
    for item_evidence in evidence:
        key = item_evidence.get("key") if isinstance(item_evidence, dict) else None
        quote = item_evidence.get("quote") if isinstance(item_evidence, dict) else None
        if not isinstance(key, str) or not isinstance(quote, str) or not quote.strip():
            raise ValueError("Review evidence must contain a citation key and non-empty quote")
        matches = [source for source in sources.get(key, []) if quote in source["text"]]
        if not matches:
            raise ValueError(f"Invalid evidence quote or unreadable citation key: {key}")
        chosen = next((source for source in matches if source["content_level"] == "local_text"), matches[0])
        validated.append({"key": key, "quote": quote, "content_level": chosen["content_level"]})
        cited.add(key)
    if not all(isinstance(key, str) for key in citations) or set(citations) != cited:
        raise ValueError("Review claim citations must exactly match keys in its evidence excerpts")
    return {"claim": item["claim"].strip(), "citations": sorted(cited), "evidence": validated}


def _validate_review(result: dict, entries: list[dict], question: str) -> dict:
    sources_by_key = {}
    for source in _evidence_sources(entries):
        sources_by_key.setdefault(source["key"], []).append(source)
    themes = result.get("themes")
    consensus = result.get("consensus")
    disagreements = result.get("disagreements")
    if not isinstance(themes, list) or not isinstance(consensus, list) or not isinstance(disagreements, list):
        raise TypeError("The model response must include themes, consensus, and disagreements arrays")
    clean_consensus = [_validate_item(item, sources_by_key) for item in consensus]
    clean_disagreements = [_validate_item(item, sources_by_key) for item in disagreements]
    clean_themes = []
    for theme in themes:
        if not isinstance(theme, dict) or not isinstance(theme.get("name"), str):
            raise TypeError("Each review theme must have a name")
        claims = theme.get("claims")
        if not isinstance(claims, list):
            raise TypeError("Each review theme must include a claims array")
        clean_themes.append(
            {
                "name": theme["name"].strip(),
                "summary": _validate_item(theme.get("summary"), sources_by_key),
                "claims": [_validate_item(item, sources_by_key) for item in claims],
            }
        )
    missing = [
        {
            "key": entry["key"],
            "title": entry["title"],
            "needed": "摘要或正文" if entry["content_level"] == "metadata_only" else "完整正文",
            "reason": (
                "只有题录，没有可分析的摘要或正文内容"
                if entry["content_level"] == "metadata_only"
                else "当前只有摘要，无法核对全文内容"
            ),
        }
        for entry in entries
        if entry["content_level"] in {"metadata_only", "abstract"}
    ]
    missing.extend(
        {
            "key": entry["key"],
            "title": entry["title"],
            "needed": "确认附件是否包含完整论文",
            "reason": "本地文本附件的内容完整性尚未核实",
        }
        for entry in entries
        if entry["attachment_text"]
    )
    cited_keys = set()
    for theme in clean_themes:
        cited_keys.update(theme["summary"]["citations"])
        for item in theme["claims"]:
            cited_keys.update(item["citations"])
    for item in [*clean_consensus, *clean_disagreements]:
        cited_keys.update(item["citations"])
    references = [
        {
            "key": entry["key"],
            "title": entry["title"],
            "authors": entry["authors"],
            "year": entry["year"],
            "content_level": entry["content_level"],
        }
        for entry in entries
        if entry["key"] in cited_keys
    ]
    return {
        "question": question,
        "themes": clean_themes,
        "consensus": clean_consensus,
        "disagreements": clean_disagreements,
        "missing_materials": missing,
        "references": references,
    }


def generate_review(question: str, entries: list[dict]) -> dict:
    """Generate and validate a review using abstracts and explicitly supplied local text."""
    question = question.strip()
    if not question:
        raise ValueError("Research question cannot be empty")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("请设置 OPENAI_API_KEY 后生成综述")
    sources = _evidence_sources(entries)
    if not sources:
        raise ValueError("没有可用于综述的摘要或本地正文附件，请先补充文献内容")
    payload_sources = [
        {
            "key": source["key"],
            "content_level": source["content_level"],
            "text": source["text"],
        }
        for source in sources
    ]
    system = (
        "请使用简体中文，根据用户问题生成文献综述，只能使用提供的摘要或本地文本附件，题名和题录不构成研究结果。"
        "摘要证据只能描述为摘要所报告的内容。用户提供的本地文本附件是否覆盖全文未核实，"
        "只能描述附件中的内容，不得声称已阅读全文。每条事实或综合结论必须附上"
        "至少一个引文键和逐字、连续的原文证据。没有支持时省略该结论。按主题分组，并分别整理共识与分歧。"
        "输出严格 JSON 对象，结构必须与此示例一致："
        "{themes:[{name:主题名,summary:{claim:结论,citations:[key],evidence:[{key:key,quote:逐字摘录}]},claims:[]}],"
        "consensus:[],disagreements:[]}。summary、claims、consensus 和 disagreements 中的每个 item "
        "都必须是包含 claim、citations、evidence 的对象，不得用字符串代替。引文键必须来自输入，"
        "quote 必须逐字取自对应摘要或正文。不得补写研究发现、作者、数据或全文内容。"
    )
    request_body = {
        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps({"question": question, "sources": payload_sources}, ensure_ascii=False)},
        ],
    }
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    request = Request(
        f"{base_url}/chat/completions",
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "deep-research-cli/0.1",
        },
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        result = json.loads(response.read().decode("utf-8"))
    content = result["choices"][0]["message"]["content"]
    return _validate_review(json.loads(content), entries, question)


def render_review_markdown(review: dict) -> str:
    """Render a validated review with stable BibTeX citation keys and excerpt links."""
    lines = ["# 文献综述", "", f"研究问题 {review['question']}", "", "## 主题分组", ""]

    reference_anchors = {item["key"]: quote(item["key"], safe="-_.") for item in review["references"]}

    def render_item(item: dict, heading: str = "") -> None:
        if heading:
            lines.extend([f"### {heading}", ""])
        citations = ", ".join(
            f"[@{key}](#ref-{reference_anchors[key]})" for key in item["citations"]
        )
        lines.extend([f"{item['claim']} {citations}", ""])
        for evidence in item["evidence"]:
            source_type = "摘要" if evidence["content_level"] == "abstract" else "本地文本附件"
            lines.append(
                f"> “{evidence['quote']}” — `[{evidence['key']}]`（{source_type}）"
            )
        lines.append("")

    for theme in review["themes"]:
        lines.extend([f"### {theme['name']}", ""])
        render_item(theme["summary"])
        for claim in theme["claims"]:
            render_item(claim)
    for heading, name in (("共识", "consensus"), ("分歧", "disagreements")):
        lines.extend([f"## {heading}", ""])
        for item in review[name]:
            render_item(item)
        if not review[name]:
            lines.extend(["暂无可核对的内容。", ""])
    lines.extend(["## 待补充资料", ""])
    for item in review["missing_materials"]:
        lines.append(
            f"- `{item['key']}` {item['title']} — {item['reason']}。需补充{item['needed']}。"
        )
    if not review["missing_materials"]:
        lines.append("- 暂无待补充资料。")
    lines.extend(["", "## 引用文献", ""])
    for item in review["references"]:
        anchor = reference_anchors[item["key"]]
        authors = ", ".join(item["authors"])
        metadata = "，".join(part for part in (authors, item["year"]) if part)
        if metadata:
            metadata += "。"
        lines.append(f"<a id=\"ref-{anchor}\"></a> `@{item['key']}` — {item['title']}。{metadata}")
    lines.extend(
        [
            "",
            (
                "> 摘要结论仅依据摘要。用户提供的本地文本附件是否涵盖全文未核实。"
                "仅有题录的文献不作为研究结论的证据。"
            ),
            "",
        ]
    )
    return "\n".join(lines)


def review_citation_keys(review: dict) -> list[str]:
    """Return cited keys in stable first-use order for selected bibliography export."""
    keys = []
    for theme in review["themes"]:
        items = [theme["summary"], *theme["claims"]]
        for item in items:
            keys.extend(item["citations"])
    for section in (review["consensus"], review["disagreements"]):
        for item in section:
            keys.extend(item["citations"])
    return list(dict.fromkeys(keys))


def export_bibtex(entries: list[dict], citation_keys: Iterable[str]) -> str:
    """Export selected original BibTeX entries in input order."""
    selected = set(citation_keys)
    missing = selected - {entry["key"] for entry in entries}
    if missing:
        raise ValueError(f"Unknown citation key(s): {', '.join(sorted(missing))}")
    rendered = []
    for entry in entries:
        if entry["key"] not in selected:
            continue
        fields = ",\n".join(f"  {name} = {{{value}}}" for name, value in entry["fields"].items())
        rendered.append(f"@{entry['entry_type']}{{{entry['key']},\n{fields}\n}}")
    return "\n\n".join(rendered) + ("\n" if rendered else "")
