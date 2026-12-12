"""Phrase search over source text already stored in research-run JSON files."""

from __future__ import annotations

import json
import shlex
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from ..local_pdf_sources import pdf_pages_for_match
from ..saved_runs import load_saved_run


def _run_id(run: dict, path: Path) -> str:
    return str(run.get("run_id") or run.get("id") or path.stem)


def _load_run(path: Path) -> dict:
    run = load_saved_run(path)
    run["run_id"] = _run_id(run, path)
    run["run_path"] = str(path.resolve())
    return run


def _saved_run_files(directory: Path) -> list[Path]:
    paths = []
    for path in sorted(directory.glob("*.json")):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and isinstance(data.get("sources"), list):
            paths.append(path)
    return paths


def resolve_run_paths(
    run_identifier: str | None, all_runs: bool, runs_dir: Path
) -> list[Path]:
    """Resolve a saved-run path or ID, or list JSON runs from a directory."""
    if all_runs:
        if not runs_dir.is_dir():
            raise ValueError(f"saved-runs directory does not exist: {runs_dir}")
        paths = _saved_run_files(runs_dir)
        if not paths:
            raise ValueError(f"no saved-run JSON files found in {runs_dir}")
        return paths

    if not run_identifier:
        raise ValueError("provide --run RUN or --all-runs")

    candidate = Path(run_identifier)
    if candidate.is_file():
        return [candidate]

    run_directory_candidate = runs_dir / run_identifier
    if run_directory_candidate.is_file():
        return [run_directory_candidate]
    if not run_directory_candidate.suffix:
        json_candidate = run_directory_candidate.with_suffix(".json")
        if json_candidate.is_file():
            return [json_candidate]

    if not runs_dir.is_dir():
        raise ValueError(f"saved run {run_identifier!r} was not found")

    matches = []
    for path in _saved_run_files(runs_dir):
        run = _load_run(path)
        if _run_id(run, path) == run_identifier or path.stem == run_identifier:
            matches.append(path)
    if len(matches) == 1:
        return matches
    if len(matches) > 1:
        raise ValueError(f"saved run ID {run_identifier!r} is ambiguous in {runs_dir}")
    raise ValueError(f"saved run {run_identifier!r} was not found in {runs_dir}")


def _domain(url: str) -> str:
    return (urlsplit(url).hostname or "").casefold().rstrip(".")


def _domain_filter_matches(host: str, requested: str) -> bool:
    value = requested.strip().casefold().rstrip(".")
    if "://" in value:
        value = (urlsplit(value).hostname or "").casefold().rstrip(".")
    else:
        value = (urlsplit("//" + value).hostname or "").casefold().rstrip(".")
    return bool(value) and (host == value or host.endswith("." + value))


def _phrase_matches(text: str, phrase: str) -> list[tuple[int, int]]:
    folded_parts = []
    original_positions = []
    for index, character in enumerate(text):
        folded = character.casefold()
        folded_parts.append(folded)
        original_positions.extend([index] * len(folded))

    folded_text = "".join(folded_parts)
    folded_phrase = phrase.casefold()
    matches = []
    search_from = 0
    while True:
        match_start = folded_text.find(folded_phrase, search_from)
        if match_start < 0:
            return matches
        start = original_positions[match_start]
        end = original_positions[match_start + len(folded_phrase) - 1] + 1
        if text[start:end].casefold() == folded_phrase:
            matches.append((start, end))
        search_from = match_start + 1


def _reference(run_id: str, source_id: str, start: int, end: int) -> str:
    return f"{quote(run_id, safe='')}/{quote(source_id, safe='')}@{start}-{end}"


def _excerpt(text: str, start: int, end: int, context: int = 100) -> tuple[int, str, str]:
    excerpt_start = max(0, start - context)
    excerpt_end = min(len(text), end + context)
    excerpt = text[excerpt_start:excerpt_end]
    match_start = start - excerpt_start
    match_end = end - excerpt_start
    highlighted = (
        excerpt[:match_start]
        + "**"
        + excerpt[match_start:match_end]
        + "**"
        + excerpt[match_end:]
    )
    if excerpt_start:
        excerpt = "…" + excerpt
        highlighted = "…" + highlighted
    if excerpt_end < len(text):
        excerpt += "…"
        highlighted += "…"
    return excerpt_start, excerpt, highlighted


def search_saved_runs(
    phrase: str,
    run_paths: list[Path],
    source_ids: list[str] | None = None,
    domains: list[str] | None = None,
    limit: int = 50,
) -> dict:
    """Return ranked phrase hits and source-text availability for saved runs."""
    phrase = phrase.strip()
    if not phrase:
        raise ValueError("search phrase cannot be empty")
    if limit < 1:
        raise ValueError("--limit must be a positive integer")

    selected_ids = {source_id.casefold() for source_id in source_ids or []}
    source_domains = domains or []
    loaded_runs = [_load_run(path) for path in run_paths]
    available_sources = []
    sources_without_text = []

    for run in loaded_runs:
        for source_index, source in enumerate(run["sources"], start=1):
            host = _domain(source["url"])
            if selected_ids and source["id"].casefold() not in selected_ids:
                continue
            if source_domains and not any(
                _domain_filter_matches(host, domain) for domain in source_domains
            ):
                continue

            source_ref = {
                "run_id": run["run_id"],
                "run_path": run["run_path"],
                "source_index": source_index,
                "source_id": source["id"],
                "title": source["title"],
                "url": source["url"],
                "domain": host,
            }
            if source.get("source_type") == "local_pdf":
                source_ref["filename"] = source.get("filename", source["title"])
            if not source["text"].strip():
                sources_without_text.append(
                    {
                        "run_id": run["run_id"],
                        "source_id": source["id"],
                        "title": source["title"],
                    }
                )
                continue
            available_sources.append((run, source, source_ref))

    hits = []
    for run, source, source_ref in available_sources:
        text = source["text"]
        title_match = phrase.casefold() in source["title"].casefold()
        for start, end in _phrase_matches(text, phrase):
            excerpt_start, excerpt, highlighted_excerpt = _excerpt(text, start, end)
            reference = _reference(run["run_id"], source["id"], start, end)
            hit = {
                **source_ref,
                "reference": reference,
                "start": start,
                "end": end,
                "excerpt_start": excerpt_start,
                "excerpt": excerpt,
                "highlighted_excerpt": highlighted_excerpt,
                "match": text[start:end],
                "_title_match": title_match,
                "_exact_case": text[start:end] == phrase,
            }
            if source.get("source_type") == "local_pdf":
                hit["physical_pages"] = pdf_pages_for_match(source, start, end)
            hits.append(hit)

    hits.sort(
        key=lambda hit: (
            not hit["_title_match"],
            not hit["_exact_case"],
            hit["run_id"].casefold(),
            hit["source_index"],
            hit["start"],
        )
    )
    total_hits = len(hits)
    selected_hits = hits[:limit]
    for rank, hit in enumerate(selected_hits, start=1):
        hit["rank"] = rank
        run_argument = hit["run_path"]
        hit["open_command"] = (
            f"deep-research search --run {shlex.quote(run_argument)} "
            f"--open {shlex.quote(hit['reference'])}"
        )
        del hit["_title_match"]
        del hit["_exact_case"]

    return {
        "query": phrase,
        "summary": {
            "runs": list(dict.fromkeys(run["run_id"] for run in loaded_runs)),
            "searched_sources": len(available_sources),
            "sources_without_text": sources_without_text,
            "total_hits": total_hits,
        },
        "hits": selected_hits,
        "truncated": total_hits > limit,
    }


def open_saved_match(run_path: Path, reference: str) -> dict:
    """Resolve a stable hit reference and return the full saved source text."""
    left, separator, location = reference.rpartition("@")
    if not separator:
        raise ValueError("source reference must end with @START-END")
    try:
        start_text, end_text = location.split("-", 1)
        start, end = int(start_text), int(end_text)
        encoded_run_id, encoded_source_id = left.split("/", 1)
    except ValueError as error:
        raise ValueError("invalid source reference") from error

    run = _load_run(run_path)
    run_id = unquote(encoded_run_id)
    source_id = unquote(encoded_source_id)
    if run["run_id"] != run_id:
        raise ValueError(f"reference belongs to run {run_id!r}, not {run['run_id']!r}")
    source_by_id = {source["id"]: source for source in run["sources"]}
    if source_id not in source_by_id:
        raise ValueError(f"source {source_id!r} is not present in run {run_id!r}")
    source = source_by_id[source_id]
    if not source["text"].strip():
        raise ValueError(f"source {source_id!r} has no saved text")
    if start < 0 or end <= start or end > len(source["text"]):
        raise ValueError("source reference points outside the saved source text")

    text = source["text"]
    highlighted = text[:start] + "**" + text[start:end] + "**" + text[end:]
    return {
        "run_id": run_id,
        "source_id": source_id,
        "title": source["title"],
        "url": source["url"],
        "text": text,
        "highlighted_text": highlighted,
        "reference": reference,
        **(
            {
                "filename": source.get("filename", source["title"]),
                "physical_pages": pdf_pages_for_match(source, start, end),
            }
            if source.get("source_type") == "local_pdf"
            else {}
        ),
    }


def render_markdown(result: dict) -> str:
    """Render ranked matches and saved-text availability as Markdown."""
    summary = result["summary"]
    run_names = ", ".join(summary["runs"]) or "none"
    lines = [
        f"# Search results for {result['query']}",
        "",
        f"Runs searched: {run_names}",
        f"Sources with saved text searched: {summary['searched_sources']}",
        f"Matching excerpts: {summary['total_hits']}",
        "",
    ]
    if summary["sources_without_text"]:
        lines.extend(["## Sources without saved text", ""])
        for source in summary["sources_without_text"]:
            lines.append(
                f"- {source['title']} (run `{source['run_id']}`, source `{source['source_id']}`)"
            )
        lines.append("")
    if not result["hits"]:
        if summary["searched_sources"]:
            lines.append("No matches found in searched source text.")
        else:
            lines.append("No sources with saved text matched the selected filters.")
    for hit in result["hits"]:
        source_reference = f"Run `{hit['run_id']}` · source `{hit['source_id']}`"
        if hit["url"]:
            source_reference += f" · [{hit['url']}]({hit['url']})"
        lines.extend(
            [
                f"## {hit['rank']}. {hit['title']}",
                "",
                source_reference,
                f"Reference `{hit['reference']}` · characters [{hit['start']}, {hit['end']})",
                "",
                hit["highlighted_excerpt"],
                "",
                f"Open full saved source: `{hit['open_command']}`",
                "",
            ]
        )
    if result["truncated"]:
        lines.append(f"Showing {len(result['hits'])} of {summary['total_hits']} hits.")
    return "\n".join(lines).rstrip() + "\n"


def render_json(result: dict) -> str:
    """Serialize selected search hits with source references and status."""
    return json.dumps(result, ensure_ascii=False, indent=2) + "\n"
