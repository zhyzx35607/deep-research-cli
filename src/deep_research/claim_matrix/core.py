"""Extract and compare claim-sized statements from saved research runs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    url: str


@dataclass(frozen=True)
class Evidence:
    source_id: str
    source_title: str
    source_url: str
    quote: str
    status: str


@dataclass
class Cell:
    status: str
    evidence: list[Evidence] = field(default_factory=list)


@dataclass
class Claim:
    id: str
    text: str
    normalized: str
    cells: dict[str, Cell] = field(default_factory=dict)


@dataclass
class ClaimMatrix:
    query: str
    sources: list[Source]
    claims: list[Claim]


_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_STOP_WORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "for", "from", "had", "has", "have", "in", "into", "is", "it", "its", "of", "on", "or", "that", "the", "their", "this", "to", "was", "were", "will", "with", "would"]
)
_UNCERTAINTY = frozenset(
    ["could", "may", "might", "possible", "possibly", "perhaps", "uncertain", "unclear", "estimate", "estimates", "estimated", "forecast", "forecasts", "forecasted", "projected", "projects", "likely", "unlikely", "expect", "expected", "potentially", "reportedly", "appears", "suggest", "suggests", "indicate", "indicates", "risk", "risks", "ambition", "depends", "depend"]
)
_NEGATION = frozenset(["no", "not", "never", "neither", "without", "lack", "lacks", "failed", "fail"])
_TERM_ALIASES = {
    "addition": "growth",
    "additions": "growth",
    "added": "growth",
    "add": "growth",
    "increase": "growth",
    "increases": "growth",
    "increased": "growth",
    "increasing": "growth",
    "growth": "growth",
    "grow": "growth",
    "grew": "growth",
    "photovoltaic": "solar",
    "power": "energy",
    "electricity": "energy",
}
_GENERIC_TERMS = frozenset(["global", "renewable", "capacity", "energy", "2022", "2023", "2030", "year", "level"])
_OPPOSITES = {
    "increase": "decrease",
    "decrease": "increase",
    "rise": "fall",
    "fall": "rise",
    "grow": "shrink",
    "shrink": "grow",
    "higher": "lower",
    "lower": "higher",
    "more": "less",
    "less": "more",
    "expand": "contract",
    "contract": "expand",
    "accelerate": "slow",
    "slow": "accelerate",
    "improve": "worsen",
    "worsen": "improve",
    "support": "oppose",
    "oppose": "support",
}


def _stem(word: str) -> str:
    """A small suffix normalizer is enough for matching ordinary prose."""
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 5 and word.endswith("ing"):
        stem = word[:-3]
        return stem[:-1] if len(stem) > 2 and stem[-1:] == stem[-2:-1] else stem
    if len(word) > 4 and word.endswith("ed"):
        return word[:-2]
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def _tokens(text: str) -> list[str]:
    return [_stem(word.lower()) for word in _WORD.findall(text)]


def _topic_terms(text: str) -> frozenset[str]:
    return frozenset(
        _TERM_ALIASES.get(token, token)
        for token in _tokens(text)
        if token not in _STOP_WORDS and token not in _NEGATION and token not in _UNCERTAINTY
    )


def _sentence_claims(text: str) -> list[str]:
    # Keep the original sentence text for citations; only trim surrounding markup.
    text = re.sub(r"\r\n?", "\n", text)
    sentences = _SENTENCE_SPLIT.split(text.replace("\n", " "))
    claims: list[str] = []
    for sentence in sentences:
        quote = re.sub(r"^\s*(?:[-*#>]\s*)+", "", sentence).strip().strip("\"'“”‘’ ")
        words = _WORD.findall(quote)
        if len(words) < 6 or len(words) > 75 or not quote.endswith((".", "!", "?")):
            continue
        if quote.endswith("?"):
            continue
        if len(_topic_terms(quote)) < 3:
            continue
        claims.append(quote)
    return claims


def _source_text(record: dict[str, Any]) -> str:
    for key in ("text", "quote", "content", "body", "excerpt", "snippet", "summary"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            parts = [
                item if isinstance(item, str) else item.get("text", "")
                for item in value
                if isinstance(item, (str, dict))
            ]
            joined = " ".join(part.strip() for part in parts if part.strip())
            if joined:
                return joined
    return ""


def _read_sources(run: dict[str, Any]) -> list[tuple[Source, str]]:
    records = run.get("sources")
    if not isinstance(records, list):
        records = run.get("documents", run.get("results", []))
    if not isinstance(records, list):
        raise TypeError("research run must contain a sources array")

    output: list[tuple[Source, str]] = []
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            continue
        source_id = str(record.get("id") or record.get("source_id") or f"source-{index}")
        title = str(record.get("title") or record.get("name") or source_id)
        url = str(record.get("url") or record.get("link") or "")
        output.append((Source(source_id, title, url), _source_text(record)))
    if not output:
        raise ValueError("research run contains no usable sources")
    return output


def _similarity(left: frozenset[str], right: frozenset[str]) -> float:
    if not left or not right:
        return 0.0
    shared = left & right

    def weight(term: str) -> float:
        return 0.25 if term in _GENERIC_TERMS else 1.0

    overlap = sum(weight(term) for term in shared)
    left_weight = sum(weight(term) for term in left)
    right_weight = sum(weight(term) for term in right)
    union_weight = left_weight + right_weight - overlap
    return max(overlap / union_weight, overlap / min(left_weight, right_weight) * 0.78)


def _is_uncertain(text: str) -> bool:
    tokens = set(_tokens(text))
    return (
        bool(tokens & _UNCERTAINTY)
        or "remain uncertain" in text.lower()
        or "depends on" in text.lower()
    )


def _is_contradiction(left: str, right: str) -> bool:
    left_tokens = set(_tokens(left))
    right_tokens = set(_tokens(right))
    left_negated = bool(left_tokens & _NEGATION)
    right_negated = bool(right_tokens & _NEGATION)
    if left_negated != right_negated:
        return True
    for word, opposite in _OPPOSITES.items():
        if (word in left_tokens and opposite in right_tokens) or (
            opposite in left_tokens and word in right_tokens
        ):
            return True
    # Mismatched quantities in closely grouped claims often expose genuine source disagreement.
    numbers_left = set(re.findall(r"\b\d+(?:\.\d+)?\b", left.replace(",", "")))
    numbers_right = set(re.findall(r"\b\d+(?:\.\d+)?\b", right.replace(",", "")))
    return bool(numbers_left and numbers_right and numbers_left != numbers_right)


def _stance(reference: str, quote: str) -> str:
    if _is_uncertain(quote):
        return "uncertain"
    if reference != quote and _is_contradiction(reference, quote):
        return "contradiction"
    return "support"


def compare_run(run: dict[str, Any]) -> ClaimMatrix:
    """Extract sentence claims and create a source-by-claim comparison matrix."""
    if not isinstance(run, dict):
        raise TypeError("research run must be a JSON object")
    sources_with_text = _read_sources(run)
    sources = [source for source, _ in sources_with_text]
    groups: list[dict[str, Any]] = []

    for source, text in sources_with_text:
        for quote in _sentence_claims(text):
            terms = _topic_terms(quote)
            best_group: dict[str, Any] | None = None
            best_score = 0.0
            for group in groups:
                score = max(_similarity(terms, member_terms) for member_terms in group["terms"])
                if score > best_score:
                    best_group, best_score = group, score
            if best_group is None or best_score < 0.28:
                groups.append({"quote": quote, "terms": [terms], "items": [(source, quote)]})
            else:
                best_group["items"].append((source, quote))
                best_group["terms"].append(terms)

    claims: list[Claim] = []
    for index, group in enumerate(groups, start=1):
        reference = group["quote"]
        evidence_by_source: dict[str, list[Evidence]] = {source.id: [] for source in sources}
        for source, quote in group["items"]:
            evidence_by_source[source.id].append(
                Evidence(
                    source_id=source.id,
                    source_title=source.title,
                    source_url=source.url,
                    quote=quote,
                    status=_stance(reference, quote),
                )
            )
        cells: dict[str, Cell] = {}
        for source in sources:
            evidence = evidence_by_source[source.id]
            if not evidence:
                status = "unanswered"
            else:
                statuses = {item.status for item in evidence}
                status = next(iter(statuses)) if len(statuses) == 1 else "mixed"
            cells[source.id] = Cell(status, evidence)
        claims.append(
            Claim(
                id=f"C{index:02d}",
                text=reference,
                normalized=" ".join(sorted(group["terms"][0])),
                cells=cells,
            )
        )

    query = run.get("query") or run.get("topic") or "Research claims"
    return ClaimMatrix(str(query), sources, claims)
