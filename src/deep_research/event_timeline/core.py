"""Extract, review, and validate cited events from saved research text."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any


@dataclass
class SavedSource:
    id: str
    title: str
    url: str
    publication_date: str
    text: str


@dataclass
class SavedRun:
    run_id: str
    topic: str
    sources: list[SavedSource]


@dataclass
class TimelineSource:
    id: str
    title: str
    url: str
    publication_date: str = ""


@dataclass
class Event:
    id: str
    description: str
    event_date_start: str | None
    event_date_end: str | None
    event_date_text: str
    event_date_uncertain: bool
    quote: str
    source_id: str
    event_date_conflict: bool = False


@dataclass
class Timeline:
    run_id: str
    topic: str
    sources: list[TimelineSource]
    events: list[Event]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "run_id": self.run_id,
            "topic": self.topic,
            "sources": [asdict(source) for source in self.sources],
            "events": [asdict(event) for event in self.events],
        }


def _source_text(raw: dict[str, Any]) -> str:
    for key in ("text", "content", "body", "excerpt", "quote", "snippet", "summary"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            parts = [
                item if isinstance(item, str) else item.get("text", "")
                for item in value
                if isinstance(item, (str, dict))
            ]
            text = "\n".join(part.strip() for part in parts if part.strip())
            if text:
                return text
    return ""


def load_saved_run(path: str | Path) -> SavedRun:
    """Load source text and metadata from an existing saved research run."""
    run_path = Path(path)
    try:
        data = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{run_path}: invalid JSON: {error.msg}") from error
    if not isinstance(data, dict):
        raise TypeError(f"{run_path}: expected a JSON object")
    records = data.get("sources", data.get("documents", data.get("results", [])))
    if not isinstance(records, list):
        raise TypeError(f"{run_path}: expected a sources array")

    sources = []
    for index, raw in enumerate(records, 1):
        if not isinstance(raw, dict):
            continue
        text = _source_text(raw)
        if not text:
            continue
        source_id = str(raw.get("id") or raw.get("source_id") or f"source-{index}")
        sources.append(
            SavedSource(
                id=source_id,
                title=str(raw.get("title") or raw.get("name") or source_id),
                url=str(raw.get("url") or raw.get("link") or ""),
                publication_date=str(
                    raw.get("source_date")
                    or raw.get("publication_date")
                    or raw.get("published_at")
                    or raw.get("published")
                    or raw.get("date")
                    or ""
                ),
                text=text,
            )
        )
    if not sources:
        raise ValueError(f"{run_path}: saved run contains no source text")
    source_ids = [source.id for source in sources]
    if len(source_ids) != len(set(source_ids)):
        raise ValueError(f"{run_path}: source IDs must be unique")
    return SavedRun(
        run_id=str(data.get("run_id") or data.get("id") or run_path.stem),
        topic=str(data.get("topic") or data.get("query") or data.get("question") or "Research timeline"),
        sources=sources,
    )


def _date_key(value: str | None) -> tuple[int, int, int]:
    if not value:
        return (9999, 12, 31)
    match = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", value)
    if not match:
        raise ValueError(f"Invalid event date {value!r}. Use YYYY, YYYY-MM, or YYYY-MM-DD.")
    year, month, day = (int(part) if part else None for part in match.groups())
    try:
        date(year, month or 1, day or 1)
    except ValueError as error:
        raise ValueError(f"Invalid event date {value!r}. Use YYYY, YYYY-MM, or YYYY-MM-DD.") from error
    return year, month or 1, day or 1


def _normalized_quote(value: str) -> str:
    return " ".join(value.split())


def _event_from_data(raw: dict[str, Any], index: int, source_ids: set[str]) -> Event:
    source_id = str(raw.get("source_id") or "")
    if source_id not in source_ids:
        raise ValueError(f"Event {index} references missing source {source_id!r}")
    quote = str(raw.get("quote") or "").strip()
    description = str(raw.get("description") or "").strip()
    if not quote:
        raise ValueError(f"Event {index} must include a supporting quotation")
    if not description:
        raise ValueError(f"Event {index} must include a description")

    start = raw.get("event_date_start")
    end = raw.get("event_date_end")
    start = str(start).strip() if start is not None and str(start).strip() else None
    end = str(end).strip() if end is not None and str(end).strip() else None
    if start and not end:
        end = start
    if end and not start:
        start = end
    if start:
        start_key = _date_key(start)
        end_key = _date_key(end)
        if start_key > end_key:
            raise ValueError(f"Event {index} starts after it ends")
    uncertain = raw.get("event_date_uncertain", False)
    if not isinstance(uncertain, bool):
        raise TypeError(f"Event {index} event_date_uncertain must be true or false")
    conflict = raw.get("event_date_conflict", False)
    if not isinstance(conflict, bool):
        raise TypeError(f"Event {index} event_date_conflict must be true or false")
    return Event(
        id=str(raw.get("id") or f"event-{index}"),
        description=description,
        event_date_start=start,
        event_date_end=end,
        event_date_text=str(raw.get("event_date_text") or "").strip(),
        event_date_uncertain=uncertain,
        quote=quote,
        source_id=source_id,
        event_date_conflict=conflict,
    )


def timeline_from_dict(data: Any) -> Timeline:
    """Validate and load a self-contained editable timeline review file."""
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("Review file must be a timeline JSON object with schema_version 1")
    raw_sources = data.get("sources")
    raw_events = data.get("events")
    if not isinstance(raw_sources, list) or not isinstance(raw_events, list):
        raise TypeError("Review file must contain sources and events arrays")
    sources = [
        TimelineSource(
            id=str(raw.get("id") or ""),
            title=str(raw.get("title") or raw.get("id") or "Source"),
            url=str(raw.get("url") or ""),
            publication_date=str(raw.get("publication_date") or ""),
        )
        for raw in raw_sources
        if isinstance(raw, dict)
    ]
    source_ids = {source.id for source in sources}
    events = [
        _event_from_data(raw, index, source_ids)
        for index, raw in enumerate(raw_events, 1)
        if isinstance(raw, dict)
    ]
    ids = [event.id for event in events]
    if len(ids) != len(set(ids)):
        raise ValueError("Event IDs must be unique")
    return Timeline(
        run_id=str(data.get("run_id") or ""),
        topic=str(data.get("topic") or "Research timeline"),
        sources=sources,
        events=events,
    )


_MONTHS = {
    name.lower(): index
    for index, name in enumerate(
        (
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ),
        1,
    )
}
_MONTH_PATTERN = "|".join(_MONTHS)
_DATE_VALUE = (
    rf"(?:{_MONTH_PATTERN})\s+\d{{1,2}},?\s+\d{{4}}|"
    rf"(?:{_MONTH_PATTERN})\s+\d{{4}}|"
    rf"\d{{4}}年(?:\d{{1,2}}月(?:\d{{1,2}}[日号]?)?)?|"
    rf"\d{{4}}(?:-\d{{2}}(?:-\d{{2}})?)?"
)
_DATE_RANGE = re.compile(
    rf"(?P<whole>(?:(?:between|from)\s+)?(?P<start>{_DATE_VALUE})\s*"
    rf"(?:to|through|until|and|至|到|[-–—])\s*(?P<end>{_DATE_VALUE}))",
    re.IGNORECASE,
)
_DATE_SINGLE = re.compile(rf"(?P<date>{_DATE_VALUE})", re.IGNORECASE)
_SENTENCES = re.compile(r"(?<=[.!?。！？])\s*|\n+")
_STATIC_BACKGROUND = re.compile(
    r"\b(?:is|are|was|were)\s+"
    r"(?:overseen|managed|operated|governed|administered|located|situated|based|led|owned)\b",
    re.IGNORECASE,
)


def _date_value(value: str) -> str:
    value = re.sub(r"\s+", " ", value.strip().rstrip(","))
    chinese_date = re.fullmatch(r"(\d{4})年(?:(\d{1,2})月(?:(\d{1,2})[日号]?)?)?", value)
    if chinese_date:
        year, month, day = chinese_date.groups()
        normalized = year
        if month:
            normalized += f"-{int(month):02d}"
        if day:
            normalized += f"-{int(day):02d}"
        _date_key(normalized)
        return normalized
    month_day = re.fullmatch(rf"({_MONTH_PATTERN})\s+(\d{{1,2}}),?\s+(\d{{4}})", value, re.IGNORECASE)
    if month_day:
        month = _MONTHS[month_day.group(1).lower()]
        normalized = f"{month_day.group(3)}-{month:02d}-{int(month_day.group(2)):02d}"
        _date_key(normalized)
        return normalized
    month_year = re.fullmatch(rf"({_MONTH_PATTERN})\s+(\d{{4}})", value, re.IGNORECASE)
    if month_year:
        month = _MONTHS[month_year.group(1).lower()]
        return f"{month_year.group(2)}-{month:02d}"
    _date_key(value)
    return value


def _dates_in_quote(quote: str) -> set[str]:
    dates = set()
    for match in _DATE_SINGLE.finditer(quote):
        try:
            dates.add(_date_value(match.group("date")))
        except ValueError:
            continue
    return dates


def _validate_event_date_evidence(event: Event) -> None:
    if not event.event_date_start:
        return
    supported_dates = _dates_in_quote(event.quote)
    if event.event_date_start not in supported_dates or event.event_date_end not in supported_dates:
        raise ValueError(
            f"Event {event.id} dates are not supported by its quoted source text"
        )


def _event_wording_key(value: str) -> str:
    value = _DATE_RANGE.sub(" ", value)
    value = _DATE_SINGLE.sub(" ", value)
    return re.sub(r"[^\w]+", "", value.casefold())


def _mark_date_conflicts(events: list[Event]) -> None:
    by_wording: dict[str, list[Event]] = {}
    for event in events:
        if not event.event_date_start:
            continue
        for wording in {event.description, event.quote}:
            key = _event_wording_key(wording)
            if key:
                by_wording.setdefault(key, []).append(event)
    for matching_events in by_wording.values():
        source_ids = {event.source_id for event in matching_events}
        dates = {(event.event_date_start, event.event_date_end) for event in matching_events}
        if len(source_ids) > 1 and len(dates) > 1:
            for event in matching_events:
                event.event_date_conflict = True


def _local_events(run: SavedRun) -> list[Event]:
    """Extract date-bearing source sentences when no model endpoint is configured."""
    events: list[Event] = []
    for source in run.sources:
        for sentence in _SENTENCES.split(source.text):
            sentence = sentence.strip()
            if not sentence:
                continue
            range_match = _DATE_RANGE.search(sentence)
            if range_match:
                date_text = range_match.group("whole")
                start = _date_value(range_match.group("start"))
                end = _date_value(range_match.group("end"))
                uncertain = bool(
                    re.search(
                        r"\b(?:about|around|circa|approximately|possibly|perhaps|uncertain|estimated)\b"
                        r"|约|大约|大致|左右|上下|前后|上旬|中旬|下旬|月初|月底|年初|年末|"
                        r"可能|或许|不确定|估计|预计|暂定",
                        sentence,
                        re.IGNORECASE,
                    )
                )
            else:
                date_match = _DATE_SINGLE.search(sentence)
                if not date_match:
                    if _STATIC_BACKGROUND.search(sentence):
                        continue
                    events.append(
                        Event(
                            id=f"event-{len(events) + 1}",
                            description=sentence,
                            event_date_start=None,
                            event_date_end=None,
                            event_date_text="",
                            event_date_uncertain=False,
                            quote=sentence,
                            source_id=source.id,
                        )
                    )
                    continue
                date_text = date_match.group("date")
                start = end = _date_value(date_text)
                uncertain = bool(
                    re.search(
                        r"\b(?:about|around|circa|approximately|possibly|perhaps|uncertain|estimated)\b"
                        r"|约|大约|大致|左右|上下|前后|上旬|中旬|下旬|月初|月底|年初|年末|"
                        r"可能|或许|不确定|估计|预计|暂定",
                        sentence,
                        re.IGNORECASE,
                    )
                )
            events.append(
                Event(
                    id=f"event-{len(events) + 1}",
                    description=sentence,
                    event_date_start=start,
                    event_date_end=end,
                    event_date_text=date_text,
                    event_date_uncertain=uncertain,
                    quote=sentence,
                    source_id=source.id,
                )
            )
    _mark_date_conflicts(events)
    return events


def _model_events(run: SavedRun, model: str | None) -> list[Event]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("Set OPENAI_API_KEY to extract events with a model")
    sources = [
        {
            "id": source.id,
            "title": source.title,
            "url": source.url,
            "publication_date": source.publication_date,
            "text": source.text,
        }
        for source in run.sources
    ]
    prompt = {
        "topic": run.topic,
        "sources": sources,
        "required_event_fields": [
            "id", "description", "event_date_start", "event_date_end",
            "event_date_text", "event_date_uncertain", "event_date_conflict",
            "quote", "source_id",
        ],
    }
    payload = {
        "model": model or os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Extract meaningful historical events relevant to the topic from the supplied saved source text. "
                    "Use only these texts. Never infer event dates from source publication_date metadata. "
                    "Include dated and undated events when the text supports them. Every event must have one exact, "
                    "verbatim supporting quote from its source and that source's id. Preserve explicitly uncertain "
                    "date ranges in event_date_start and event_date_end, with the exact wording in event_date_text "
                    "and event_date_uncertain true. If sources give different dates for the same event, keep the "
                    "source-specific date and wording in separate events and set event_date_conflict true for each; "
                    "do not choose, average, or silently reconcile the dates. Use date precision available in the source, as YYYY, YYYY-MM, "
                    "or YYYY-MM-DD. For one date use the same start and end. For undated events use null start/end "
                    "and an empty event_date_text. Return only a JSON object with an events array."
                ),
            },
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
    }
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.loads(response.read().decode("utf-8"))
    content = result["choices"][0]["message"]["content"]
    extracted = json.loads(content)
    raw_events = extracted.get("events") if isinstance(extracted, dict) else None
    if not isinstance(raw_events, list):
        raise TypeError("The model response must be a JSON object with an events array")
    source_ids = {source.id for source in run.sources}
    events = [
        _event_from_data(event, index, source_ids)
        for index, event in enumerate(raw_events, 1)
        if isinstance(event, dict)
    ]
    for event in events:
        _validate_event_date_evidence(event)
    _mark_date_conflicts(events)
    return events


def extract_timeline(
    run: SavedRun, model: str | None = None, *, use_model: bool = True
) -> Timeline:
    """Extract source-grounded events, using the configured model or local date parsing."""
    if use_model and (model or os.getenv("OPENAI_API_KEY")):
        events = _model_events(run, model)
        source_texts = {source.id: source.text for source in run.sources}
        for event in events:
            if _normalized_quote(event.quote) not in _normalized_quote(source_texts[event.source_id]):
                raise ValueError(f"Event {event.id} quotation is not present in its saved source text")
    else:
        events = _local_events(run)
    sources = [
        TimelineSource(source.id, source.title, source.url, source.publication_date)
        for source in run.sources
    ]
    return Timeline(run.run_id, run.topic, sources, events)


def write_review(timeline: Timeline, path: str | Path) -> Path:
    """Write the editable, self-contained review file."""
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(timeline.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output


def load_review(path: str | Path) -> Timeline:
    """Load corrected entries without reopening or refreshing the source run."""
    review_path = Path(path)
    try:
        data = json.loads(review_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{review_path}: invalid JSON: {error.msg}") from error
    return timeline_from_dict(data)
