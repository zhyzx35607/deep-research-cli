"""Ask follow-up questions using only text in an existing research run."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..event_timeline.core import SavedRun, SavedSource, load_saved_run

_PASSAGE_LENGTH = 1800


@dataclass(frozen=True)
class Passage:
    """An exact, locatable excerpt from a saved source."""

    citation_id: str
    source_id: str
    source_number: int
    passage_number: int
    title: str
    url: str
    text: str


@dataclass(frozen=True)
class Answer:
    question: str
    text: str
    unanswered: str
    citations: tuple[Passage, ...]


def _paragraph_passages(source: SavedSource, source_number: int) -> list[Passage]:
    passages: list[Passage] = []
    paragraphs = re.split(r"\n\s*\n", source.text.strip())
    for paragraph in paragraphs:
        start = 0
        while start < len(paragraph):
            end = min(start + _PASSAGE_LENGTH, len(paragraph))
            if end < len(paragraph):
                boundary = paragraph.rfind(" ", start, end)
                if boundary > start:
                    end = boundary
            excerpt = paragraph[start:end].strip()
            if excerpt:
                number = len(passages) + 1
                passages.append(
                    Passage(
                        citation_id=f"{source_number}:p{number}",
                        source_id=source.id,
                        source_number=source_number,
                        passage_number=number,
                        title=source.title,
                        url=source.url,
                        text=excerpt,
                    )
                )
            start = end
            while start < len(paragraph) and paragraph[start].isspace():
                start += 1
    return passages


def passages_for_run(run: SavedRun) -> tuple[Passage, ...]:
    """Split saved source text into verbatim citation passages."""
    passages = tuple(
        passage
        for source_number, source in enumerate(run.sources, 1)
        for passage in _paragraph_passages(source, source_number)
    )
    if not passages:
        raise ValueError("The saved run contains no passages to cite")
    return passages


def _call_model(run: SavedRun, question: str, passages: tuple[Passage, ...]) -> dict[str, object]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("Set OPENAI_API_KEY to answer follow-up questions with the configured model")

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    source_text = "\n\n".join(
        f"[{passage.citation_id}] source_id={passage.source_id} "
        f"{passage.title} ({passage.url})\n{passage.text}"
        for passage in passages
    )
    payload = {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Answer the question using only the supplied saved-source passages. "
                    "Return a JSON object with string fields 'answer' and 'unanswered'. "
                    "Put exact passage citation markers such as [1:p1] directly "
                    "after every factual statement in answer. Use only markers supplied "
                    "with passages. The unanswered field must explicitly say which part "
                    "of the question the saved material does not answer. If no material "
                    "answers the question, say so in both fields. Never invent a fact or quote."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Saved research topic: {run.topic}\n"
                    f"Follow-up question: {question}\n\n"
                    f"Saved-source passages:\n{source_text}"
                ),
            },
        ],
    }
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.loads(response.read().decode("utf-8"))
    content = result["choices"][0]["message"]["content"]
    if not isinstance(content, str):
        raise TypeError("The configured model returned no follow-up answer")
    decoded = json.loads(content)
    if not isinstance(decoded, dict):
        raise TypeError("The configured model returned an invalid follow-up answer")
    return decoded


def answer_question(run: SavedRun, question: str) -> Answer:
    """Answer from saved passages and resolve every citation to its exact passage."""
    question = question.strip()
    if not question:
        raise ValueError("A follow-up question cannot be empty")
    passages = passages_for_run(run)
    result = _call_model(run, question, passages)
    answer_text = result.get("answer")
    unanswered = result.get("unanswered")
    if not isinstance(answer_text, str) or not answer_text.strip():
        raise ValueError("The configured model returned an empty answer")
    if not isinstance(unanswered, str) or not unanswered.strip():
        raise ValueError("The configured model must identify what the saved material does not answer")

    passage_by_id = {passage.citation_id: passage for passage in passages}
    references = re.findall(r"\[([^\]]+)\]", answer_text)
    unknown = sorted(set(references) - passage_by_id.keys())
    if unknown:
        raise ValueError(f"The configured model cited unavailable passage(s): {', '.join(unknown)}")
    citations = tuple(dict.fromkeys(passage_by_id[reference] for reference in references))
    for passage in citations:
        source = run.sources[passage.source_number - 1]
        if passage.text not in source.text:
            raise ValueError(f"Citation {passage.citation_id} does not map to its saved source text")
    if not citations and not re.search(r"does not answer|not answered|cannot answer|no saved", answer_text, re.IGNORECASE):
        raise ValueError("The configured model returned an answer without supporting passage citations")
    return Answer(question, answer_text.strip(), unanswered.strip(), citations)


class FollowupSession:
    """Keep follow-up answers and citations together for opening and export."""

    def __init__(self, run: SavedRun) -> None:
        self.run = run
        self.passages = passages_for_run(run)
        self.turns: list[Answer] = []

    def ask(self, question: str) -> Answer:
        answer = answer_question(self.run, question)
        self.turns.append(answer)
        return answer

    def open_source(self, number: int) -> list[Passage]:
        """Return the last answer's cited passages for a numbered source."""
        if number < 1 or number > len(self.run.sources):
            raise ValueError(f"Source number must be between 1 and {len(self.run.sources)}")
        source = self.run.sources[number - 1]
        if self.turns:
            relevant = [
                passage
                for passage in self.turns[-1].citations
                if passage.source_id == source.id
            ]
            if relevant:
                return relevant
        return [passage for passage in self.passages if passage.source_id == source.id]

    def transcript_markdown(self) -> str:
        lines = [f"# Follow-up research: {self.run.topic}", ""]
        if not self.turns:
            lines.extend(["No follow-up questions have been asked.", ""])
        for index, answer in enumerate(self.turns, 1):
            metadata = json.dumps(
                {
                    "version": 1,
                    "question": answer.question,
                    "answer": answer.text,
                    "unanswered": answer.unanswered,
                    "citations": [passage.citation_id for passage in answer.citations],
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
            lines.extend(
                [
                    f"<!-- deep-research-followup {metadata} -->",
                    f"## Question {index}",
                    "",
                    answer.question,
                    "",
                    answer.text,
                    "",
                ]
            )
            lines.extend(["**Not answered by the saved material**", "", answer.unanswered, ""])
            if answer.citations:
                lines.extend(["### Supporting passages", ""])
                for passage in answer.citations:
                    citation = _citation_markdown(passage)
                    lines.extend(
                        [
                            f"#### {citation} {passage.title}",
                            "",
                            *[f"> {line}" for line in passage.text.splitlines()],
                            "",
                        ]
                    )
        return "\n".join(lines)

    def export_markdown(self, path: str | Path) -> Path:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(self.transcript_markdown(), encoding="utf-8")
        return output


def load_followup_session(path: str | Path) -> FollowupSession:
    """Load source text and citation IDs with the shared saved-run reader."""
    return FollowupSession(load_saved_run(path))


def load_followup_transcript(
    run_path: str | Path, transcript_path: str | Path
) -> FollowupSession:
    """Reopen a Markdown transcript and resolve its citations to the saved run."""
    session = load_followup_session(run_path)
    transcript = Path(transcript_path).read_text(encoding="utf-8")
    passage_by_id = {passage.citation_id: passage for passage in session.passages}
    records = re.findall(r"^<!-- deep-research-followup (\{.*\}) -->$", transcript, re.MULTILINE)
    for record in records:
        item = json.loads(record)
        if not isinstance(item, dict) or item.get("version") != 1:
            raise ValueError("Transcript has an unsupported follow-up format")
        question = item.get("question")
        answer_text = item.get("answer")
        unanswered = item.get("unanswered")
        citation_ids = item.get("citations")
        if not all(isinstance(value, str) and value.strip() for value in (question, answer_text, unanswered)):
            raise ValueError("Transcript contains an incomplete follow-up turn")
        if not isinstance(citation_ids, list) or any(not isinstance(value, str) for value in citation_ids):
            raise ValueError("Transcript contains invalid citation references")
        unknown = sorted(set(citation_ids) - passage_by_id.keys())
        if unknown:
            raise ValueError(f"Transcript cites unavailable passage(s): {', '.join(unknown)}")
        cited_in_answer = set(re.findall(r"\[([^\]]+)\]", answer_text))
        if cited_in_answer != set(citation_ids):
            raise ValueError("Transcript citation markers do not match its citation mapping")
        citations = tuple(passage_by_id[citation_id] for citation_id in citation_ids)
        session.turns.append(Answer(question, answer_text, unanswered, citations))
    if not records:
        raise ValueError("Transcript contains no reopenable follow-up turns")
    return session


def _citation_markdown(passage: Passage) -> str:
    label = f"[{passage.citation_id}]"
    return f"{label}({passage.url})" if passage.url else label


def render_answer(answer: Answer) -> str:
    """Render an answer with linked citations and their exact saved passages."""
    passage_by_id = {passage.citation_id: passage for passage in answer.citations}

    def link(match: re.Match[str]) -> str:
        citation_id = match.group(1)
        passage = passage_by_id.get(citation_id)
        return _citation_markdown(passage) if passage else match.group(0)

    lines = [re.sub(r"\[([^\]]+)\]", link, answer.text), ""]
    lines.extend(["**Not answered by the saved material**", "", answer.unanswered, ""])
    if answer.citations:
        lines.extend(["**Supporting passages**", ""])
        for passage in answer.citations:
            lines.extend(
                [
                    f"- {_citation_markdown(passage)} {passage.title}",
                    *[f"  > {line}" for line in passage.text.splitlines()],
                ]
            )
    return "\n".join(lines).rstrip()
