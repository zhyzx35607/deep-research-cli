"""Build a question-oriented evidence matrix from saved research sources."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MatrixSource:
    id: str
    title: str
    url: str


@dataclass(frozen=True)
class Evidence:
    source_id: str
    summary: str
    quote: str


@dataclass(frozen=True)
class ValueObservation:
    source_id: str
    value: str
    unit: str
    approximate: bool


@dataclass(frozen=True)
class EvidenceDisagreement:
    metric: str
    year: str
    observations: tuple[ValueObservation, ...]


@dataclass(frozen=True)
class MatrixQuestion:
    id: str
    text: str
    parent_id: str | None
    position: int
    evidence: list[Evidence]
    disagreements: list[EvidenceDisagreement]


@dataclass(frozen=True)
class EvidenceMatrix:
    topic: str
    sources: list[MatrixSource]
    questions: list[MatrixQuestion]


_SENTENCE_END = re.compile(r"(?<=[.!?。！？])\s+")
_MEASUREMENT = re.compile(
    r"(?P<approx>almost|nearly|about|approximately|around|roughly|约|近|将近|接近)?\s*"
    r"(?P<value>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*"
    r"(?P<unit>gigawatts?|GW|吉瓦)(?![A-Za-z])",
    re.IGNORECASE,
)
_YEAR = re.compile(r"(?<!\d)(?:19|20|21)\d{2}(?!\d)")
_CAPACITY_ADDITIONS = re.compile(
    r"\bcapacity\s+additions?\b|\bcapacity\s+(?:was\s+)?added\b|"
    r"\bcapacity\s+(?:increased|grew|rose|expanded)\s+by\b|"
    r"新增[^，。；;.!?！？\n]{0,20}(?:容量|装机)|"
    r"(?:容量|装机)[^，。；;.!?！？\n]{0,20}(?:新增|增加|增长)",
    re.IGNORECASE,
)
_TOTAL_CAPACITY = re.compile(
    r"\btotal\b[^.!?\n]{0,50}\bcapacity\b|"
    r"\bcapacity\b[^.!?\n]{0,35}\b(?:stood|totaled|totalling|totaling)\b|"
    r"(?:总装机|装机总量|总容量)",
    re.IGNORECASE,
)
_CAPACITY_QUESTION = re.compile(
    r"\b(?:capacity|growth|additions?|added|increase|increased|grew)\b|"
    r"(?:容量|装机|新增|增长|增加)",
    re.IGNORECASE,
)


def _measurement_year(text: str) -> str | None:
    measurements = list(_MEASUREMENT.finditer(text))
    years = list(_YEAR.finditer(text))
    if len(measurements) != 1 or not years:
        return None

    measurement = measurements[0]

    def distance(year: re.Match[str]) -> int:
        if year.end() < measurement.start():
            return measurement.start() - year.end()
        if measurement.end() < year.start():
            return year.start() - measurement.end()
        return 0

    distances: dict[str, int] = {}
    for year in years:
        distances[year.group()] = min(
            distances.get(year.group(), distance(year)), distance(year)
        )
    closest_distance = min(distances.values())
    closest_years = [year for year, gap in distances.items() if gap == closest_distance]
    return closest_years[0] if len(closest_years) == 1 else None


def _sentence_excerpt(text: str, question: str) -> str:
    sentences = [sentence.strip() for sentence in _SENTENCE_END.split(text.strip()) if sentence.strip()]
    if not sentences:
        return text.strip()
    question_terms = {
        term.casefold()
        for term in re.findall(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2,}", question)
    }
    if not question_terms:
        return sentences[0]

    def relevance(sentence: str) -> int:
        sentence_terms = {
            term.casefold()
            for term in re.findall(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2,}", sentence)
        }
        return len(question_terms & sentence_terms)

    prioritize_capacity = bool(_CAPACITY_QUESTION.search(question))

    def has_comparable_capacity(sentence: str) -> bool:
        return (
            prioritize_capacity
            and not _TOTAL_CAPACITY.search(sentence)
            and _CAPACITY_ADDITIONS.search(sentence) is not None
            and _measurement_year(sentence) is not None
        )

    return max(
        enumerate(sentences),
        key=lambda item: (
            has_comparable_capacity(item[1]),
            relevance(item[1]),
            -item[0],
        ),
    )[1]


def _observation(evidence: Evidence) -> tuple[str, str, ValueObservation] | None:
    quote = evidence.quote
    if not quote or _TOTAL_CAPACITY.search(quote) or not _CAPACITY_ADDITIONS.search(quote):
        return None
    matches = list(_MEASUREMENT.finditer(quote))
    if len(matches) != 1:
        return None
    year = _measurement_year(quote)
    if year is None:
        return None
    match = matches[0]
    value = match.group("value").replace(",", "")
    normalized_unit = "GW"
    observation = ValueObservation(
        evidence.source_id,
        value,
        normalized_unit,
        bool(match.group("approx")),
    )
    return "可再生能源新增装机容量", year, observation


def _find_disagreements(evidence: list[Evidence]) -> list[EvidenceDisagreement]:
    grouped: dict[tuple[str, str, str], dict[str, ValueObservation]] = {}
    for item in evidence:
        parsed = _observation(item)
        if parsed is None:
            continue
        metric, year, observation = parsed
        group = grouped.setdefault((metric, year, observation.unit), {})
        group.setdefault(observation.source_id, observation)

    disagreements: list[EvidenceDisagreement] = []
    for (metric, year, _unit), source_values in grouped.items():
        if len(source_values) < 2:
            continue
        observations = tuple(source_values.values())
        if len({float(item.value) for item in observations}) < 2:
            continue
        disagreements.append(EvidenceDisagreement(metric, year, observations))
    return disagreements


def _project_sources(run: Mapping[str, Any]) -> list[MatrixSource]:
    records = run.get("sources")
    if not isinstance(records, list):
        records = run.get("documents")
    if not isinstance(records, list):
        records = run.get("results")
    if not isinstance(records, list):
        raise TypeError("研究项目必须包含 sources、documents 或 results 来源列表")

    sources: list[MatrixSource] = []
    seen_ids: set[str] = set()
    for index, record in enumerate(records, 1):
        if not isinstance(record, Mapping):
            raise TypeError(f"第 {index} 条来源必须是 JSON 对象")
        raw_id = record.get("id") or record.get("source_id") or f"source-{index}"
        if not isinstance(raw_id, str) or not raw_id.strip():
            raise ValueError(f"第 {index} 条来源必须有非空 ID")
        source_id = raw_id.strip()
        if source_id in seen_ids:
            raise ValueError(f"研究项目中的来源 ID 重复：{source_id}")
        seen_ids.add(source_id)

        raw_title = record.get("title") or record.get("name") or source_id
        raw_url = record.get("url") or record.get("link") or ""
        sources.append(
            MatrixSource(
                source_id,
                raw_title if isinstance(raw_title, str) else str(raw_title),
                raw_url if isinstance(raw_url, str) else str(raw_url),
            )
        )
    return sources


def _source_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping):
        for key in ("summary", "text", "quote", "excerpt", "snippet", "content", "body"):
            text = _source_text(value.get(key))
            if text:
                return text
        return ""
    if isinstance(value, list):
        parts = [_source_text(item) for item in value]
        return "\n".join(part for part in parts if part)
    return ""


def _first_source_text(record: Mapping[str, Any], fields: tuple[str, ...]) -> str:
    for field in fields:
        text = _source_text(record.get(field))
        if text:
            return text
    return ""


def _source_quote(record: Mapping[str, Any], question: str) -> str:
    excerpt = _first_source_text(record, ("excerpt", "quote", "snippet"))
    if excerpt:
        return excerpt
    body = _first_source_text(record, ("text", "body", "content"))
    return _sentence_excerpt(body, question) if body else ""


def _topic(run: Mapping[str, Any], question_tree: Mapping[str, Any] | None = None) -> str:
    for record in (run, question_tree or {}):
        for field in ("topic", "question", "query"):
            value = record.get(field)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return "未命名研究"


def _select_question_tree(
    run: Mapping[str, Any], question_tree: Mapping[str, Any] | None
) -> Mapping[str, Any] | None:
    if question_tree is not None:
        if not isinstance(question_tree, Mapping):
            raise TypeError("问题树必须是 JSON 对象")
        return question_tree

    session = run.get("resume_session")
    if session is None:
        return None
    if not isinstance(session, Mapping):
        raise TypeError("研究项目的 resume_session 必须是对象")
    embedded = session.get("question_tree")
    if embedded is None:
        return None
    if not isinstance(embedded, Mapping):
        raise TypeError("研究会话的 question_tree 必须是对象")
    return embedded


def _tree_questions(
    tree: Mapping[str, Any], sources: list[MatrixSource], source_records: list[Mapping[str, Any]]
) -> list[MatrixQuestion]:
    raw_questions = tree.get("questions")
    if not isinstance(raw_questions, list):
        raise TypeError("问题树必须包含 questions 问题列表")

    source_by_id = {source.id: source for source in sources}
    source_record_by_id = {source.id: record for source, record in zip(sources, source_records)}

    raw_tree_sources = tree.get("sources")
    if raw_tree_sources is not None:
        if not isinstance(raw_tree_sources, list):
            raise TypeError("问题树的 sources 必须是来源列表")
        tree_source_ids: set[str] = set()
        for index, record in enumerate(raw_tree_sources, 1):
            if not isinstance(record, Mapping):
                raise TypeError(f"问题树第 {index} 条来源必须是 JSON 对象")
            source_id = record.get("id") or record.get("source_id")
            if not isinstance(source_id, str) or not source_id.strip():
                raise ValueError(f"问题树第 {index} 条来源必须有非空 ID")
            source_id = source_id.strip()
            if source_id in tree_source_ids:
                raise ValueError(f"问题树中的来源 ID 重复：{source_id}")
            tree_source_ids.add(source_id)
            if source_id not in source_by_id:
                raise ValueError(f"问题树引用了研究项目中不存在的来源 ID：{source_id}")

    normalized: list[MatrixQuestion] = []
    seen_ids: set[str] = set()
    for index, raw_question in enumerate(raw_questions, 1):
        if not isinstance(raw_question, Mapping):
            raise TypeError(f"问题树第 {index} 个问题必须是 JSON 对象")
        question_id = raw_question.get("id")
        if not isinstance(question_id, str) or not question_id.strip():
            raise ValueError(f"问题树第 {index} 个问题必须有非空 ID")
        question_id = question_id.strip()
        if question_id in seen_ids:
            raise ValueError(f"问题树中的问题 ID 重复：{question_id}")
        seen_ids.add(question_id)

        text = raw_question.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"问题 {question_id} 必须包含非空文本")
        parent_id = raw_question.get("parent_id")
        if parent_id is not None and (not isinstance(parent_id, str) or not parent_id.strip()):
            raise ValueError(f"问题 {question_id} 的 parent_id 必须是非空 ID 或 null")
        parent_id = parent_id.strip() if isinstance(parent_id, str) else None

        position = raw_question.get("position", index)
        if not isinstance(position, int) or isinstance(position, bool) or position < 1:
            raise ValueError(f"问题 {question_id} 的 position 必须是正整数")

        raw_evidence = raw_question.get("evidence", [])
        if not isinstance(raw_evidence, list):
            raise TypeError(f"问题 {question_id} 的 evidence 必须是列表")
        evidence_items: list[Evidence] = []
        for evidence_index, raw_evidence_item in enumerate(raw_evidence, 1):
            if not isinstance(raw_evidence_item, Mapping):
                raise TypeError(f"问题 {question_id} 的第 {evidence_index} 条证据必须是 JSON 对象")
            raw_source_id = raw_evidence_item.get("source_id")
            if not isinstance(raw_source_id, str) or not raw_source_id.strip():
                raise ValueError(f"问题 {question_id} 的第 {evidence_index} 条证据必须有来源 ID")
            source_id = raw_source_id.strip()
            if source_id not in source_by_id:
                raise ValueError(f"证据引用了研究项目中不存在的来源 ID：{source_id}")

            source_record = source_record_by_id[source_id]
            quote = _source_text(raw_evidence_item.get("quote")) or _source_quote(
                source_record, text
            )
            summary = _source_text(raw_evidence_item.get("summary")) or _first_source_text(
                source_record, ("summary", "evidence")
            )
            evidence_items.append(Evidence(source_id, summary, quote))

        normalized.append(
            MatrixQuestion(
                question_id,
                text.strip(),
                parent_id,
                position,
                evidence_items,
                _find_disagreements(evidence_items),
            )
        )

    by_id = {question.id: question for question in normalized}
    children: dict[str | None, list[MatrixQuestion]] = {}
    for question in normalized:
        if question.parent_id is not None and question.parent_id not in by_id:
            raise ValueError(f"问题 {question.id} 的父问题不存在：{question.parent_id}")
        children.setdefault(question.parent_id, []).append(question)
    for siblings in children.values():
        siblings.sort(key=lambda question: (question.position, question.id))

    ordered: list[MatrixQuestion] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(parent_id: str | None) -> None:
        for question in children.get(parent_id, []):
            if question.id in visiting:
                raise ValueError("问题树包含父子循环")
            if question.id in visited:
                continue
            visiting.add(question.id)
            ordered.append(question)
            visit(question.id)
            visiting.remove(question.id)
            visited.add(question.id)

    visit(None)
    if len(visited) != len(normalized):
        raise ValueError("问题树包含无法从根问题访问的问题或父子循环")
    return ordered


def _fallback_question(
    topic: str, sources: list[MatrixSource], source_records: list[Mapping[str, Any]]
) -> list[MatrixQuestion]:
    evidence: list[Evidence] = []
    for source, record in zip(sources, source_records):
        summary = _first_source_text(record, ("summary", "evidence"))
        quote = _source_quote(record, topic)
        evidence.append(Evidence(source.id, summary, quote))
    return [MatrixQuestion("q1", topic, None, 1, evidence, _find_disagreements(evidence))]


def build_matrix(
    run: Mapping[str, Any], question_tree: Mapping[str, Any] | None = None
) -> EvidenceMatrix:
    """Create a source evidence matrix from a run and its question tree, if present."""
    if not isinstance(run, Mapping):
        raise TypeError("研究项目必须是 JSON 对象")

    sources = _project_sources(run)
    raw_sources = run.get("sources")
    if not isinstance(raw_sources, list):
        raw_sources = run.get("documents")
    if not isinstance(raw_sources, list):
        raw_sources = run.get("results")
    source_records = [record for record in raw_sources if isinstance(record, Mapping)]

    selected_tree = _select_question_tree(run, question_tree)
    topic = _topic(run, selected_tree)
    questions = (
        _tree_questions(selected_tree, sources, source_records)
        if selected_tree is not None
        else _fallback_question(topic, sources, source_records)
    )
    return EvidenceMatrix(topic, sources, questions)
