"""Search saved report content without opening source URLs or changing files."""

from __future__ import annotations

import json
import re
from bisect import bisect_right
from dataclasses import dataclass, replace
from pathlib import Path

from ..citation_check.core import _report_references_and_uses
from ..report_evidence_reader import ReportEvidenceReader, load_report_evidence

_CONTEXT_RADIUS = 60


@dataclass(frozen=True)
class SavedReportMatch:
    """One matching report title, conclusion, finding, or saved report passage."""

    path: Path
    section: str
    number: int
    context: str
    title: str = ""
    run_id: str = ""
    report_title: str = ""
    citation_numbers: tuple[int, ...] = ()
    line_number: int = 0
    is_markdown: bool = False
    source_clues: tuple[str, ...] = ()


def _first_match(text: str, keyword: str) -> tuple[int, int] | None:
    folded_keyword = keyword.casefold()
    folded_characters = []
    original_positions = []
    for index, character in enumerate(text):
        folded_character = character.casefold()
        folded_characters.append(folded_character)
        original_positions.extend([index] * len(folded_character))

    folded_text = "".join(folded_characters)
    search_from = 0
    while True:
        folded_start = folded_text.find(folded_keyword, search_from)
        if folded_start < 0:
            return None

        start = original_positions[folded_start]
        end = original_positions[folded_start + len(folded_keyword) - 1] + 1
        if text[start:end].casefold() == folded_keyword:
            return start, end
        search_from = folded_start + 1


def _context(text: str, start: int, end: int) -> str:
    excerpt_start = max(0, start - _CONTEXT_RADIUS)
    excerpt_end = min(len(text), end + _CONTEXT_RADIUS)
    excerpt = text[excerpt_start:excerpt_end]
    if excerpt_start:
        excerpt = "…" + excerpt
    if excerpt_end < len(text):
        excerpt += "…"
    return excerpt


def _report_files(
    directory: Path, extensions: tuple[str, ...] = (".json",)
) -> tuple[Path, ...]:
    resolved_directory = directory.resolve()
    files = []
    seen = set()
    supported_extensions = {extension.casefold() for extension in extensions}
    for path in sorted(directory.rglob("*")):
        if path.suffix.casefold() not in supported_extensions:
            continue
        try:
            resolved_path = path.resolve(strict=True)
            if not resolved_path.is_file() or not resolved_path.is_relative_to(resolved_directory):
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        if resolved_path in seen:
            continue
        seen.add(resolved_path)
        files.append(resolved_path)
    return tuple(files)


def _json_string_lines(
    path: Path,
) -> tuple[dict[str, object], tuple[tuple[str, int, tuple[str | int, ...]], ...]]:
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {}, ()

    decoder = json.JSONDecoder()
    try:
        project = json.loads(source)
    except json.JSONDecodeError:
        return {}, ()

    line_starts = [0]
    line_starts.extend(index + 1 for index, character in enumerate(source) if character == "\n")
    strings = []

    def skip_whitespace(index: int) -> int:
        while index < len(source) and source[index].isspace():
            index += 1
        return index

    def scan_value(index: int, value_path: tuple[str | int, ...]) -> int:
        index = skip_whitespace(index)
        if source[index] == '"':
            value, end = decoder.raw_decode(source, index)
            strings.append((value, bisect_right(line_starts, index), value_path))
            return end
        if source[index] == "{":
            index = skip_whitespace(index + 1)
            while source[index] != "}":
                key, end = decoder.raw_decode(source, index)
                index = skip_whitespace(end) + 1
                index = scan_value(index, (*value_path, key))
                index = skip_whitespace(index)
                if source[index] == ",":
                    index = skip_whitespace(index + 1)
                else:
                    break
            return index + 1
        if source[index] == "[":
            index = skip_whitespace(index + 1)
            item_index = 0
            while source[index] != "]":
                index = scan_value(index, (*value_path, item_index))
                index = skip_whitespace(index)
                item_index += 1
                if source[index] == ",":
                    index = skip_whitespace(index + 1)
                else:
                    break
            return index + 1
        _, end = decoder.raw_decode(source, index)
        return end

    try:
        scan_value(0, ())
    except (IndexError, json.JSONDecodeError, RecursionError):
        return project if isinstance(project, dict) else {}, ()
    return project if isinstance(project, dict) else {}, tuple(strings)


def _text_item_paths(
    value: object,
    value_path: tuple[str | int, ...],
    object_text_keys: tuple[str, ...] = ("text", "statement", "conclusion"),
) -> tuple[tuple[str | int, ...], ...]:
    if isinstance(value, str):
        return (value_path,) if value.strip() else ()
    if isinstance(value, list):
        paths = []
        for index, item in enumerate(value):
            item_path = (*value_path, index)
            if isinstance(item, str):
                if item.strip():
                    paths.append(item_path)
            elif isinstance(item, dict):
                text_key = next(
                    (key for key in object_text_keys if item.get(key)),
                    None,
                )
                if text_key is not None and isinstance(item[text_key], str) and item[text_key].strip():
                    paths.append((*item_path, text_key))
        return tuple(paths)
    if isinstance(value, dict):
        text_key = next(
            (key for key in object_text_keys if value.get(key)),
            None,
        )
        return ((*value_path, text_key),) if text_key is not None else ()
    return ()


def _json_source_line(
    text: str,
    keyword: str,
    source_strings: tuple[tuple[str, int, tuple[str | int, ...]], ...],
    source_paths: tuple[tuple[str | int, ...], ...],
) -> int:
    for source_path in source_paths:
        for source_text, line_number, value_path in source_strings:
            if value_path[: len(source_path)] == source_path and text and text in source_text:
                return line_number
    for source_path in source_paths:
        for source_text, line_number, value_path in source_strings:
            if (
                value_path[: len(source_path)] == source_path
                and _first_match(source_text, keyword) is not None
            ):
                return line_number
    return 0


def _json_path_has_text(
    project: dict[str, object], source_paths: tuple[tuple[str | int, ...], ...]
) -> bool:
    for source_path in source_paths:
        value: object = project
        for part in source_path:
            if isinstance(value, dict) and isinstance(part, str):
                value = value.get(part)
            elif (
                isinstance(value, list)
                and isinstance(part, int)
                and 0 <= part < len(value)
            ):
                value = value[part]
            else:
                break
        else:
            if isinstance(value, str) and value.strip():
                return True
    return False


def _title_paths(project: dict[str, object]) -> tuple[tuple[str | int, ...], ...]:
    for key in ("question", "topic", "query", "name", "title"):
        value = project.get(key)
        if isinstance(value, str) and value.strip():
            return ((key,),)
    return ()


def _conclusion_paths(
    project: dict[str, object], item_index: int
) -> tuple[tuple[str | int, ...], ...]:
    key = next((key for key in ("conclusions", "conclusion", "summary") if key in project), None)
    if key is None:
        return ()
    paths = _text_item_paths(project[key], (key,))
    return (paths[item_index],) if item_index < len(paths) else ()


def _source_text_paths(
    project: dict[str, object], source_id: str
) -> tuple[tuple[str | int, ...], ...]:
    records_key = next(
        (key for key in ("sources", "documents", "results") if key in project), "sources"
    )
    records = project.get(records_key)
    if not isinstance(records, list):
        return ()
    for index, record in enumerate(records, 1):
        if not isinstance(record, dict):
            continue
        record_id = str(record.get("id") or record.get("source_id") or f"source-{index}")
        if record_id != source_id:
            continue
        record_path = (records_key, index - 1)
        for key in ("text", "quote", "content", "body", "excerpt", "snippet", "summary"):
            paths = _text_item_paths(
                record.get(key), (*record_path, key), ("text", "quote")
            )
            if paths:
                return paths
        return ()
    return ()


def _saved_evidence_paths(
    project: dict[str, object], source_id: str
) -> tuple[tuple[str | int, ...], ...]:
    paths = []
    citations = project.get("local_pdf_citations")
    if isinstance(citations, list):
        paths.extend(
            ("local_pdf_citations", index, field)
            for index, citation in enumerate(citations)
            if isinstance(citation, dict) and citation.get("source_id") == source_id
            for field in ("quote",)
            if isinstance(citation.get(field), str)
        )

    resume_session = project.get("resume_session")
    tree = resume_session.get("question_tree") if isinstance(resume_session, dict) else None
    questions = tree.get("questions") if isinstance(tree, dict) else None
    notes = resume_session.get("notes") if isinstance(resume_session, dict) else None
    records_key = next(
        (key for key in ("sources", "documents", "results") if key in project), "sources"
    )
    records = project.get(records_key)
    source_ids = {
        str(record.get("id") or record.get("source_id") or f"source-{index}")
        for index, record in enumerate(records, 1)
        if isinstance(records, list) and isinstance(record, dict)
    }
    if isinstance(questions, list):
        for question_index, question in enumerate(questions):
            evidence_items = question.get("evidence") if isinstance(question, dict) else None
            if not isinstance(evidence_items, list):
                continue
            for evidence_index, evidence in enumerate(evidence_items):
                if not isinstance(evidence, dict) or evidence.get("source_id") != source_id:
                    continue
                field = "quote" if evidence.get("quote") else "summary"
                if isinstance(evidence.get(field), str):
                    paths.append(
                        (
                            "resume_session",
                            "question_tree",
                            "questions",
                            question_index,
                            "evidence",
                            evidence_index,
                            field,
                        )
                    )
    if isinstance(questions, list) and isinstance(notes, list):
        questions_by_id = {
            str(question.get("id")): question
            for question in questions
            if isinstance(question, dict) and question.get("id")
        }
        for note_index, note in enumerate(notes):
            if not isinstance(note, dict) or not isinstance(note.get("text"), str):
                continue
            note_source_ids = note.get("source_ids")
            if not isinstance(note_source_ids, list):
                continue
            valid_source_ids = [
                item for item in note_source_ids if isinstance(item, str) and item in source_ids
            ]
            if not valid_source_ids or valid_source_ids[0] != source_id:
                continue

            question = questions_by_id.get(str(note.get("question_id")), {})
            evidence_items = question.get("evidence", []) if isinstance(question, dict) else []
            evidence_by_source = {
                str(item.get("source_id")): item
                for item in evidence_items
                if isinstance(item, dict) and item.get("source_id")
            } if isinstance(evidence_items, list) else {}
            has_quote = False
            for linked_source_id in valid_source_ids:
                evidence = evidence_by_source.get(linked_source_id, {})
                quote = evidence.get("quote") or evidence.get("summary")
                if isinstance(quote, str) and quote.strip():
                    has_quote = True
                    break
                source_paths = _source_text_paths(project, linked_source_id)
                if _json_path_has_text(project, source_paths):
                    has_quote = True
                    break
            if not has_quote and note["text"].strip():
                paths.append(("resume_session", "notes", note_index, "text"))
                break
    return tuple(paths)


def _finding_source_paths(
    project: dict[str, object], source_ids: tuple[str, ...], finding_text: str
) -> tuple[tuple[str | int, ...], ...]:
    paths = []
    for source_id in source_ids:
        citations = project.get("local_pdf_citations")
        if isinstance(citations, list):
            paths.extend(
                ("local_pdf_citations", index, "finding")
                for index, citation in enumerate(citations)
                if isinstance(citation, dict)
                and citation.get("source_id") == source_id
                and isinstance(citation.get("finding"), str)
            )
        paths.extend(_source_text_paths(project, source_id))
        paths.extend(_saved_evidence_paths(project, source_id))
    paths.extend(_resume_finding_paths(project, finding_text))
    return tuple(paths)


def _resume_finding_paths(
    project: dict[str, object], finding_text: str
) -> tuple[tuple[str | int, ...], ...]:
    resume_session = project.get("resume_session")
    if not isinstance(resume_session, dict):
        return ()
    tree = resume_session.get("question_tree")
    questions = tree.get("questions") if isinstance(tree, dict) else None
    notes = resume_session.get("notes")
    if not isinstance(questions, list) or not isinstance(notes, list):
        return ()
    questions_by_id = {
        str(question.get("id")): (index, question)
        for index, question in enumerate(questions)
        if isinstance(question, dict) and question.get("id")
    }
    paths = []
    for note_index, note in enumerate(notes):
        if not isinstance(note, dict) or not isinstance(note.get("text"), str):
            continue
        answer = note["text"].strip()
        question_entry = questions_by_id.get(str(note.get("question_id")))
        question_text = ""
        question_index = None
        if question_entry is not None:
            question_index, question = question_entry
            value = question.get("text")
            if isinstance(value, str):
                question_text = value.strip()
        statement = f"{question_text}：{answer}" if question_text else answer
        if note.get("is_addition") is True:
            statement = f"本次新增：{statement}"
        if statement != finding_text:
            continue
        if question_index is not None and question_text:
            paths.append(
                (
                    "resume_session",
                    "question_tree",
                    "questions",
                    question_index,
                    "text",
                )
            )
        paths.append(("resume_session", "notes", note_index, "text"))
    return tuple(paths)


def _markdown_heading(line: str) -> str | None:
    heading = re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
    if heading is None:
        return None
    return heading.group(2).strip()


def _source_clue(key: str, title: str, url: str) -> str:
    if not url:
        return f"引用 [{key}] 的来源未保存链接"
    label = title or "未命名来源"
    label = label.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
    return f"[{key}] [{label}](<{url}>)"


def _report_source_clues(
    report: ReportEvidenceReader, numbers: tuple[int, ...]
) -> tuple[str, ...]:
    return tuple(
        _source_clue(str(number), source.title, source.url)
        for number in numbers
        for source in (report.citation(number),)
    )


def _markdown_source_clues(text: str, blocks: dict[int, int]) -> dict[int, tuple[str, ...]]:
    references, uses = _report_references_and_uses(text)
    sources_by_key = {}
    sources_by_anchor = {}
    for source in references:
        sources_by_key.setdefault(source.key, []).append(source)
        if source.anchor:
            sources_by_anchor.setdefault(source.anchor.casefold(), []).append(source)

    clues_by_block: dict[int, list[str]] = {}
    for use in uses:
        if use.line not in blocks:
            continue
        numbered = sources_by_key.get(use.key, [])
        anchored = sources_by_anchor.get(use.anchor, []) if use.anchor else []
        if (
            len(numbered) > 1
            or len(anchored) > 1
            or (anchored and anchored[0].key != use.key)
        ):
            clue = f"引用 [{use.key}] 存在冲突，无法唯一关联来源链接"
        elif use.url:
            title = numbered[0].title if numbered and numbered[0].url == use.url else ""
            clue = _source_clue(use.key, title, use.url)
        elif (use.anchor and not anchored) or (not use.anchor and not numbered):
            clue = f"引用 [{use.key}] 未找到对应来源，无法关联来源链接"
        else:
            source = anchored[0] if use.anchor else numbered[0]
            clue = _source_clue(use.key, source.title, source.url)
        block_clues = clues_by_block.setdefault(blocks[use.line], [])
        if clue not in block_clues:
            block_clues.append(clue)
    return {block: tuple(clues) for block, clues in clues_by_block.items()}


def _markdown_source_matches(
    path: Path, keyword: str, context_lines: int
) -> tuple[SavedReportMatch, ...]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ()
    lines = text.splitlines()

    setext_headings: dict[int, str] = {}
    for index, line in enumerate(lines):
        if re.fullmatch(r" {0,3}(?:=+|-+)\s*", line) and index:
            previous = index - 1
            if lines[previous].strip() and _markdown_heading(lines[previous]) is None:
                setext_headings[previous] = lines[previous].strip()

    current_heading = "正文"
    report_title = ""
    matches = []
    fenced = False
    fence_marker = ""
    fence_length = 0
    blocks = {}
    block_number = 0
    previous_quote = False
    for index, line in enumerate(lines):
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fenced:
            if (
                fence is not None
                and fence.group(1)[0] == fence_marker
                and len(fence.group(1)) >= fence_length
                and not fence.group(2).strip()
            ):
                fenced = False
            continue
        if fence is not None and not (
            fence.group(1)[0] == "`" and "`" in fence.group(2)
        ):
            fenced = True
            fence_marker = fence.group(1)[0]
            fence_length = len(fence.group(1))
            block_number += 1
            continue

        heading = None if fenced else _markdown_heading(line)
        if heading is None and not fenced and index in setext_headings:
            heading = setext_headings[index]
        if heading is not None:
            current_heading = heading
            if not report_title:
                report_title = heading

        quote = line.lstrip().startswith(">")
        isolated = (
            heading is not None
            or not line.strip()
            or index - 1 in setext_headings
            or re.fullmatch(r" {0,3}(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,})", line)
            is not None
            or line.startswith(("    ", "\t"))
        )
        if isolated or quote != previous_quote or re.match(r"^\s*(?:[-+*]|\d+[.)])\s+", line):
            block_number += 1
        blocks[index + 1] = block_number
        previous_quote = quote
        if isolated:
            block_number += 1

        match = _first_match(line, keyword)
        if match is None:
            continue
        excerpt_lines = [
            *lines[max(0, index - context_lines) : index],
            _context(line, *match),
            *lines[index + 1 : index + context_lines + 1],
        ]
        matches.append(
            SavedReportMatch(
                path=path,
                section=current_heading,
                number=0,
                context="\n".join(excerpt_lines),
                report_title=report_title,
                line_number=index + 1,
                is_markdown=True,
            )
        )
    clues = _markdown_source_clues(text, blocks) if matches else {}
    return tuple(
        replace(
            match,
            report_title=report_title,
            source_clues=clues.get(blocks[match.line_number], ()),
        )
        for match in matches
    )


def load_saved_reports(
    directory: str | Path, run: str | Path | None = None
) -> tuple[ReportEvidenceReader, ...]:
    """Load valid local reports, optionally selecting one exact path or saved run ID."""
    report_directory = Path(directory)
    if not report_directory.is_dir():
        raise ValueError(f"报告目录不存在：{report_directory}")

    reports = []
    for path in _report_files(report_directory):
        try:
            report = load_report_evidence(path)
        except (OSError, UnicodeError, ValueError, TypeError, KeyError, IndexError):
            continue
        reports.append(report)

    if run is None:
        return tuple(reports)

    for candidate in (Path(run), report_directory / run):
        try:
            resolved_path = candidate.resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        for report in reports:
            if report.path == resolved_path:
                return (report,)

    selected_reports = tuple(report for report in reports if report.run_id == str(run))
    if len(selected_reports) > 1:
        raise ValueError(f"研究记录 ID 不唯一，请使用 JSON 文件路径：{run}")
    if not selected_reports:
        raise ValueError(f"未找到研究记录：{run}")
    return selected_reports


def search_saved_reports(
    directory: str | Path,
    keyword: str,
    run: str | Path | None = None,
    limit: int | None = None,
    context_lines: int = 1,
) -> tuple[SavedReportMatch, ...]:
    """Find saved report text under ``directory`` using only locally stored data."""
    if not isinstance(keyword, str):
        raise TypeError("搜索词必须是文本")
    keyword = keyword.strip()
    if not keyword:
        raise ValueError("搜索词不能为空")
    if limit is not None and (
        isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
    ):
        raise ValueError("结果上限必须是正整数")
    if isinstance(context_lines, bool) or not isinstance(context_lines, int) or context_lines < 0:
        raise ValueError("上下文行数必须是非负整数")

    report_directory = Path(directory)
    json_reports = load_saved_reports(report_directory)
    markdown_paths = _report_files(report_directory, (".md", ".markdown"))
    markdown_set = set(markdown_paths)

    if run is not None:
        selected_json = None
        for candidate in (Path(run), report_directory / run):
            try:
                resolved_path = candidate.resolve()
            except (OSError, RuntimeError, ValueError):
                continue
            selected_json = next(
                (report for report in json_reports if report.path == resolved_path), None
            )
            if selected_json is not None:
                break

        if selected_json is not None:
            json_reports = (selected_json,)
            markdown_paths = ()
        else:
            selected_by_id = tuple(report for report in json_reports if report.run_id == str(run))
            if len(selected_by_id) > 1:
                raise ValueError(f"研究记录 ID 不唯一，请使用 JSON 文件路径：{run}")
            if selected_by_id:
                json_reports = selected_by_id
                markdown_paths = ()
            else:
                selected_markdown = None
                for candidate in (Path(run), report_directory / run):
                    try:
                        resolved_path = candidate.resolve()
                    except (OSError, RuntimeError, ValueError):
                        continue
                    if resolved_path in markdown_set:
                        selected_markdown = resolved_path
                        break
                if selected_markdown is None:
                    raise ValueError(f"未找到研究记录：{run}")
                json_reports = ()
                markdown_paths = (selected_markdown,)

    matches = []
    for report in json_reports:
        project, source_strings = _json_string_lines(report.path)
        if _first_match(report.title, keyword) is not None:
            matches.append(
                SavedReportMatch(
                    path=report.path,
                    section="标题",
                    number=0,
                    context=report.title,
                    run_id=report.run_id,
                    report_title=report.title,
                    line_number=_json_source_line(
                        report.title,
                        keyword,
                        source_strings,
                        _title_paths(project),
                    ),
                )
            )

        for section, items in (("结论", report.conclusions), ("发现", report.findings)):
            for item in items:
                match = _first_match(item.text, keyword)
                if match is not None:
                    source_paths = (
                        _conclusion_paths(project, item.number - 1)
                        if section == "结论"
                        else _finding_source_paths(project, item.source_ids, item.text)
                    )
                    matches.append(
                        SavedReportMatch(
                            path=report.path,
                            section=section,
                            number=item.number,
                            context=_context(item.text, *match),
                            run_id=report.run_id,
                            report_title=report.title,
                            citation_numbers=item.source_numbers,
                            source_clues=_report_source_clues(report, item.source_numbers),
                            line_number=_json_source_line(
                                item.text,
                                keyword,
                                source_strings,
                                source_paths,
                            ),
                        )
                    )

        for source in report.sources:
            matching_excerpt = next(
                (
                    (excerpt, match)
                    for excerpt in (source.excerpt, *(item.text for item in source.saved_evidence))
                    if (match := _first_match(excerpt, keyword)) is not None
                ),
                None,
            )
            if matching_excerpt is not None:
                excerpt, match = matching_excerpt
                matches.append(
                    SavedReportMatch(
                        path=report.path,
                        section="引用",
                        number=source.number,
                        context=_context(excerpt, *match),
                        title=source.title,
                        run_id=report.run_id,
                        report_title=report.title,
                        citation_numbers=(source.number,),
                        source_clues=_report_source_clues(report, (source.number,)),
                        line_number=_json_source_line(
                            excerpt,
                            keyword,
                            source_strings,
                            (
                                *_source_text_paths(project, source.source_id),
                                *_saved_evidence_paths(project, source.source_id),
                            ),
                        ),
                    )
                )

    for path in markdown_paths:
        matches.extend(_markdown_source_matches(path, keyword, context_lines))

    return tuple(matches[:limit])
