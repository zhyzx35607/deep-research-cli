"""Command-line entry point for source-linked research briefings."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .bibliography import export_run, preview_run
from .briefing import render_briefing
from .claim_comparison import (
    build_comparison,
    edit_comparison,
    export_markdown,
    load_comparison,
    resolve_passage,
    save_comparison,
)
from .claim_matrix import compare_run, render_html, render_markdown
from .decision_board import build_board
from .followup import Answer, load_followup_session, load_followup_transcript, render_answer
from .local_import import discover_files, import_folder
from .retrieval import fetch_source, search_wikipedia
from .saved_runs import load_saved_run
from .source_search import open_saved_match, resolve_run_paths, search_saved_runs
from .source_search.search import render_json as render_search_json
from .source_search.search import render_markdown as render_search_markdown
from .synthesis import configured, synthesize


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="deep-research", description="Fetch sources and write a cited research briefing.")
    commands = parser.add_subparsers(dest="command", required=True)
    research = commands.add_parser("research", help="research a question from source URLs or Wikipedia")
    research.add_argument("topic", help="research question or topic")
    research.add_argument("--source", action="append", default=[], metavar="URL", help="source URL (repeat for multiple sources); Wikipedia is searched when omitted")
    research.add_argument("--out", default="briefing.md", help="briefing output path (default: briefing.md)")
    research.add_argument("--format", choices=("markdown", "html"), help="output format (defaults from --out extension)")
    research.add_argument("--bundle", help="source bundle JSON path (default: <out>.sources.json)")

    compare = commands.add_parser(
        "compare",
        help="compare claims across sources in a saved research run",
        description="Build a cited claim matrix from a saved research-run JSON file.",
    )
    compare.add_argument("run", type=Path, help="saved research-run JSON file")
    compare.add_argument(
        "--format",
        choices=("markdown", "md", "html"),
        default="markdown",
        help="report format (default: markdown)",
    )
    compare.add_argument(
        "--out", type=Path, help="write the report to this path (otherwise write it to stdout)"
    )

    bibliography = commands.add_parser(
        "bibliography", help="preview and export citations from a saved research run"
    )
    bibliography_actions = bibliography.add_subparsers(dest="bibliography_action", required=True)
    preview = bibliography_actions.add_parser("preview", help="show available source metadata")
    preview.add_argument("run", type=Path, help="saved research-run JSON file")
    preview.add_argument("--overrides", type=Path, help="metadata overrides JSON keyed by source ID")

    export = bibliography_actions.add_parser("export", help="export source citations")
    export.add_argument("run", type=Path, help="saved research-run JSON file")
    export.add_argument("--format", choices=("bibtex", "ris", "markdown"), required=True)
    export.add_argument(
        "--out", type=Path, help="write to this file (otherwise print the bibliography to stdout)"
    )
    export.add_argument("--overrides", type=Path, help="metadata overrides JSON keyed by source ID")

    decision = commands.add_parser(
        "decision",
        help="build an editable decision board from a saved research run",
        description="Create a local scorecard with weighted criteria and linked research evidence.",
    )
    decision.add_argument("run", type=Path, help="saved research-run JSON file")
    decision.add_argument(
        "--criteria", type=Path, required=True, help="decision criteria JSON file"
    )
    decision.add_argument(
        "--out",
        type=Path,
        default=Path("decision-board.html"),
        help="HTML board path (default: decision-board.html)",
    )
    decision.add_argument(
        "--edits", type=Path, help="previously downloaded decision edits JSON to restore"
    )

    matrix = commands.add_parser(
        "decision-matrix",
        help="compare named options against criteria using cited saved-run evidence",
    )
    matrix_actions = matrix.add_subparsers(dest="decision_matrix_action", required=True)
    matrix_create = matrix_actions.add_parser(
        "create", help="create an editable cited decision matrix from a saved run"
    )
    matrix_create.add_argument("run", type=Path, help="saved research-run JSON file")
    matrix_create.add_argument(
        "--criteria", type=Path, required=True, help="JSON file containing a criteria array"
    )
    matrix_create.add_argument(
        "--option",
        action="append",
        required=True,
        metavar="NAME",
        help="option to compare (repeat for each option)",
    )
    matrix_create.add_argument(
        "--matrix", type=Path, help="editable matrix JSON path (defaults beside the saved run)"
    )
    matrix_create.add_argument(
        "--markdown", type=Path, help="Markdown table path (defaults beside the matrix JSON)"
    )
    matrix_create.add_argument(
        "--html", type=Path, help="HTML view path (defaults beside the matrix JSON)"
    )

    matrix_render = matrix_actions.add_parser(
        "render", help="render an edited matrix JSON file as Markdown and HTML"
    )
    matrix_render.add_argument("matrix", type=Path, help="editable matrix JSON file")
    matrix_render.add_argument(
        "--markdown", type=Path, help="Markdown output path (defaults beside the matrix JSON)"
    )
    matrix_render.add_argument(
        "--html", type=Path, help="HTML output path (defaults beside the matrix JSON)"
    )

    timeline = commands.add_parser(
        "timeline",
        help="review and export a cited event timeline from a saved research run",
        description=(
            "Create or resume an editable timeline review file. Edit that file, then run "
            "the command again with --out to export Markdown or HTML."
        ),
    )
    timeline.add_argument(
        "run_path",
        nargs="?",
        type=Path,
        help="saved research-run JSON file, omitted when resuming a review",
    )
    timeline.add_argument(
        "--review",
        dest="review_path",
        type=Path,
        required=True,
        help="editable review JSON file to create or resume",
    )
    timeline.add_argument(
        "--model",
        help="model name used for event extraction",
    )
    timeline.add_argument(
        "--offline",
        action="store_true",
        help="extract dated source sentences locally without a model API call",
    )
    timeline.add_argument(
        "--out",
        "--output",
        dest="output_path",
        type=Path,
        help="export the reviewed timeline to this HTML or Markdown file",
    )
    timeline.add_argument(
        "--format",
        choices=("markdown", "html"),
        help="export format, inferred from --out when omitted",
    )

    ask = commands.add_parser(
        "ask",
        help="ask follow-up questions using only sources in a saved research run",
        description=(
            "Answer from saved source text without refreshing research. Omit --question to "
            "start an interactive session."
        ),
    )
    ask.add_argument("run", type=Path, help="saved research-run JSON file")
    ask.add_argument("--question", help="question to answer (omit for interactive mode)")
    ask.add_argument("--resume", type=Path, help="resume a Markdown transcript for this saved run")
    ask.add_argument("--export", type=Path, help="write the Markdown transcript to this path")

    local_import = commands.add_parser(
        "import", help="import local documents into a saved source collection"
    )
    local_import.add_argument("path", help="folder containing local documents")
    local_import.add_argument("--name", required=True, help="saved collection name")
    local_import.add_argument(
        "--recursive", action="store_true", help="discover supported files in subfolders"
    )
    local_import.add_argument(
        "--output", type=Path, help="saved JSON path (default: <name>.json)"
    )

    search = commands.add_parser(
        "search", help="search source text saved in previous research runs"
    )
    search.add_argument("query", nargs="?", help="phrase to find in saved source text")
    run_selection = search.add_mutually_exclusive_group()
    run_selection.add_argument("--run", help="saved-run ID or JSON file path")
    run_selection.add_argument(
        "--all-runs", action="store_true", help="search every JSON run in --runs-dir"
    )
    search.add_argument(
        "--runs-dir",
        type=Path,
        default=Path("runs"),
        help="directory used to resolve run IDs and --all-runs (default: runs)",
    )
    search.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="SOURCE_ID",
        help="source ID filter, repeatable",
    )
    search.add_argument(
        "--domain",
        action="append",
        default=[],
        metavar="DOMAIN",
        help="domain filter, repeatable",
    )
    search.add_argument(
        "--limit",
        type=int,
        default=50,
        help="maximum ranked hits to display or export (default: 50)",
    )
    search.add_argument(
        "--format", choices=("markdown", "json"), default="markdown", help="output format"
    )
    search.add_argument("--out", type=Path, help="write selected hits to this file")
    search.add_argument(
        "--open", metavar="REFERENCE", help="open a full saved source at a search-hit reference"
    )

    claims = commands.add_parser(
        "claims", help="compare a claim against sources in a saved research run"
    )
    claims.add_argument("saved_run", help="path to a saved research run JSON file")
    claims.add_argument("--claim", help="claim to compare against the saved sources")
    claims.add_argument(
        "--open", metavar="COMPARISON", help="open a saved comparison for offline review"
    )
    claims.add_argument("--comparison", help="path for the reviewed comparison JSON file")
    claims.add_argument(
        "--label",
        action="append",
        default=[],
        metavar="SOURCE_ID=LABEL",
        help="correct a source label, repeatable",
    )
    claims.add_argument(
        "--note",
        action="append",
        default=[],
        metavar="SOURCE_ID=TEXT",
        help="set a source note, repeatable",
    )
    claims.add_argument("--export", metavar="MARKDOWN", help="export reviewed Markdown")

    brief_export = commands.add_parser(
        "brief-export",
        help="turn a saved research run into a cited Markdown or HTML brief",
    )
    brief_export.add_argument("run", type=Path, help="saved research-run JSON file")
    brief_export.add_argument(
        "--format",
        choices=("markdown", "html"),
        default="markdown",
        help="brief format (default: markdown)",
    )
    brief_export.add_argument(
        "--output",
        "--out",
        dest="output",
        type=Path,
        help="write the brief to this path (otherwise write it to stdout)",
    )
    brief_export.add_argument(
        "--title", help="brief title (defaults to the saved research question)"
    )
    brief_export.add_argument(
        "--section",
        action="append",
        choices=("question", "findings", "caveats", "sources"),
        help="include a brief section (repeatable; defaults to all sections)",
    )
    brief_export.add_argument(
        "--source",
        "--source-id",
        dest="source_ids",
        action="append",
        metavar="ID",
        help="include only this saved source (repeatable; defaults to all sources)",
    )
    return parser


def _assignments(values: list[str], option: str) -> list[tuple[str, str]]:
    assignments = []
    for value in values:
        source_id, separator, content = value.partition("=")
        if not separator or not source_id:
            raise ValueError(f"{option} must use SOURCE_ID=VALUE")
        assignments.append((source_id, content))
    return assignments


def _canonical_label(label: str) -> str:
    if label == "not-addressed":
        return "not_addressed"
    if label not in {"supports", "disputes", "mixed", "not_addressed"}:
        raise ValueError("labels must be supports, disputes, mixed, or not-addressed")
    return label


def _print_comparison(comparison: dict[str, Any], sources: list[dict[str, str]]) -> None:
    source_text = {source["id"]: source["text"] for source in sources}
    print(f"Claim: {comparison['claim']}\n")

    for item in comparison["sources"]:
        label = item["label"].replace("_", "-")
        print(f"[{label}] {item['title']} (source id: {item['id']})")
        print(f"  {item['url']}")
        if item.get("notes"):
            print(f"  Note: {item['notes']}")
        for passage in item["passages"]:
            excerpt = resolve_passage(source_text[item["id"]], passage)
            reference = passage["reference"]
            lines = f"lines {reference['line_start']}-{reference['line_end']}"
            characters = f"characters [{reference['start']}, {reference['end']})"
            print(f"  {passage['stance']} | {lines} | {characters}")
            print(f"    {excerpt}")
        if not item["passages"]:
            print("  No passage addresses the claim.")
        print()


def _claims(args: argparse.Namespace) -> int:
    if bool(args.open) == bool(args.claim):
        raise ValueError("provide exactly one of --claim or --open COMPARISON")

    run = load_saved_run(args.saved_run)
    if args.open:
        comparison = load_comparison(args.open)
        output_path = Path(args.comparison) if args.comparison else Path(args.open)
    else:
        claim = args.claim.strip()
        if not claim:
            raise ValueError("--claim must contain text")
        from .providers import analyze_source

        comparison = build_comparison(
            claim,
            run["sources"],
            lambda user_claim, source: analyze_source(user_claim, source),
        )
        default_name = Path(args.saved_run).stem + ".claims.json"
        output_path = (
            Path(args.comparison)
            if args.comparison
            else Path(args.saved_run).with_name(default_name)
        )

    for source_id, label in _assignments(args.label, "--label"):
        comparison = edit_comparison(
            comparison, source_id, label=_canonical_label(label)
        )
    for source_id, notes in _assignments(args.note, "--note"):
        comparison = edit_comparison(comparison, source_id, notes=notes)

    _print_comparison(comparison, run["sources"])
    save_comparison(output_path, comparison)
    print(f"Saved comparison: {output_path}")

    if args.export:
        export_path = Path(args.export)
        export_path.write_text(export_markdown(comparison), encoding="utf-8")
        print(f"Exported Markdown: {export_path}")
    return 0


def _search(args: argparse.Namespace) -> int:
    if args.open:
        if args.query:
            raise ValueError("provide a query or --open, not both")
        if not args.run:
            raise ValueError("--open requires --run")
        if args.out:
            raise ValueError("--out cannot be used with --open")
        run_path = resolve_run_paths(args.run, False, args.runs_dir)[0]
        opened = open_saved_match(run_path, args.open)
        source_label = opened["title"]
        if opened["url"]:
            source_label += f" — {opened['url']}"
        print(source_label)
        print(f"Run `{opened['run_id']}` · source `{opened['source_id']}`")
        print(f"Reference `{opened['reference']}` · match shown in bold")
        print()
        print(opened["highlighted_text"])
        return 0

    if not args.query:
        raise ValueError("provide a search phrase or --open REFERENCE")
    if bool(args.run) == args.all_runs:
        raise ValueError("provide exactly one of --run RUN or --all-runs")

    run_paths = resolve_run_paths(args.run, args.all_runs, args.runs_dir)
    result = search_saved_runs(
        args.query,
        run_paths,
        source_ids=args.source,
        domains=args.domain,
        limit=args.limit,
    )
    markdown = render_search_markdown(result)
    if args.out:
        rendered = render_search_json(result) if args.format == "json" else markdown
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(markdown, end="")
        print(f"Exported {args.format} to {args.out}")
    elif args.format == "json":
        print(render_search_json(result), end="")
    else:
        print(markdown, end="")
    return 0


def _import_documents(args: argparse.Namespace) -> int:
    folder = Path(args.path)
    files = discover_files(folder, recursive=args.recursive)
    print(f"Supported files ({len(files)}):")
    for file_path in files:
        print(f"  {file_path.relative_to(folder)}")

    saved_run, summary = import_folder(folder, args.name, recursive=args.recursive)
    output_path = args.output or Path(f"{args.name}.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(saved_run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    readable = summary["readable"]
    skipped = summary["skipped"]
    print(f"\nImported {len(readable)} readable file(s), skipped {len(skipped)}.")
    for relative_name in readable:
        print(f"  Read: {relative_name}")
    for item in skipped:
        print(f"  Skipped: {item['path']} ({item['reason']})")
    print(f"Saved collection: {output_path}")
    return 0


def _research(args: argparse.Namespace) -> int:
    sources: list[dict[str, str]] = []
    if args.source:
        for index, url in enumerate(args.source, 1):
            print(f"Fetching source {index}/{len(args.source)}: {url}")
            sources.append(fetch_source(url))
    else:
        print(f"Searching Wikipedia and fetching article extracts for: {args.topic}")
        sources = search_wikipedia(args.topic)
        print(f"Found {len(sources)} Wikipedia source(s).")

    for index, source in enumerate(sources, 1):
        preview = source["quote"][:180]
        if len(source["quote"]) > 180:
            preview += "…"
        print(f"  [{index}] {source['title']} — {source['url']}\n      {preview}")

    if configured():
        print("Synthesizing with configured OpenAI-compatible endpoint…")
        synthesis = synthesize(args.topic, sources)
    else:
        print("No OPENAI_API_KEY configured; writing source-digest mode with verbatim evidence.")
        synthesis = None

    output = Path(args.out)
    output_format = args.format or ("html" if output.suffix.lower() in {".html", ".htm"} else "markdown")
    rendered = render_briefing(args.topic, sources, synthesis=synthesis, output_format=output_format)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")

    bundle_path = Path(args.bundle) if args.bundle else output.with_name(output.name + ".sources.json")
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    bundle_path.write_text(json.dumps({"topic": args.topic, "sources": sources}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved briefing: {output}")
    print(f"Saved source bundle: {bundle_path}")
    return 0


def _compare(args: argparse.Namespace) -> int:
    run_data = json.loads(args.run.read_text(encoding="utf-8"))
    matrix = compare_run(run_data)
    report = render_html(matrix) if args.format == "html" else render_markdown(matrix)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
        print(f"Wrote {args.format} claim matrix to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(report)
        if report and not report.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _bibliography(args: argparse.Namespace) -> int:
    if args.bibliography_action == "preview":
        print(preview_run(args.run, args.overrides))
        return 0
    result = export_run(args.run, args.format, args.out, args.overrides)
    if args.out is None:
        sys.stdout.write(result)
        if result and not result.endswith("\n"):
            sys.stdout.write("\n")
        return 0

    print(f"Exported {args.format} to {args.out}")
    print(f"Citation key listing: {result}")
    return 0


def _decision(args: argparse.Namespace) -> int:
    output = build_board(args.run, args.criteria, args.out, args.edits)
    print(f"Created decision board: {output}")
    return 0


def _decision_matrix(args: argparse.Namespace) -> int:
    from . import decision_matrix
    from .providers import analyze_source

    if args.decision_matrix_action == "create":
        if not configured():
            raise ValueError("Set OPENAI_API_KEY to use the configured research provider")

        criteria_value = json.loads(args.criteria.read_text(encoding="utf-8"))
        criteria = (
            criteria_value.get("criteria")
            if isinstance(criteria_value, dict)
            else criteria_value
        )
        if not isinstance(criteria, list) or not criteria:
            raise ValueError("criteria file must contain a non-empty criteria array")
        options = [option.strip() for option in args.option]
        if any(not option for option in options):
            raise ValueError("option names must contain text")

        run = load_saved_run(args.run)
        matrix = decision_matrix.build_matrix(run, options, criteria, analyze_source)
        matrix_path = args.matrix or args.run.with_name(
            f"{args.run.stem}.decision-matrix.json"
        )
        markdown_path = args.markdown or matrix_path.with_suffix(".md")
        html_path = args.html or matrix_path.with_suffix(".html")
        output_paths = {matrix_path.resolve(), markdown_path.resolve(), html_path.resolve()}
        if len(output_paths) != 3:
            raise ValueError("matrix, Markdown, and HTML paths must be different files")
        if output_paths & {args.run.resolve(), args.criteria.resolve()}:
            raise ValueError("output paths must not overwrite the saved run or criteria file")

        decision_matrix.save_matrix(matrix_path, matrix)
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(decision_matrix.render_markdown(matrix), encoding="utf-8")
        html_path.write_text(decision_matrix.render_html(matrix), encoding="utf-8")
        print(f"Saved editable matrix: {matrix_path}")
        print(f"Wrote Markdown table: {markdown_path}")
        print(f"Wrote HTML view: {html_path}")
        return 0

    matrix_path = args.matrix
    matrix = decision_matrix.load_matrix(matrix_path)
    markdown_path = args.markdown or matrix_path.with_suffix(".md")
    html_path = args.html or matrix_path.with_suffix(".html")
    output_paths = {matrix_path.resolve(), markdown_path.resolve(), html_path.resolve()}
    if len(output_paths) != 3:
        raise ValueError("matrix, Markdown, and HTML paths must be different files")
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(decision_matrix.render_markdown(matrix), encoding="utf-8")
    html_path.write_text(decision_matrix.render_html(matrix), encoding="utf-8")
    print(f"Wrote Markdown table: {markdown_path}")
    print(f"Wrote HTML view: {html_path}")
    return 0


def _show_answer(answer: Answer) -> None:
    print(render_answer(answer))


def _ask(args: argparse.Namespace) -> int:
    session = (
        load_followup_transcript(args.run, args.resume)
        if args.resume
        else load_followup_session(args.run)
    )
    if args.question:
        _show_answer(session.ask(args.question))
    else:
        print("Ask a follow-up question, use 'open N' to reopen a cited passage, or 'quit' to finish.")
        while True:
            command = input("ask> ").strip()
            if command.lower() in {"quit", "exit"}:
                break
            if command.lower().startswith("open "):
                number = int(command.split(maxsplit=1)[1])
                for passage in session.open_source(number):
                    print(
                        f"\n[{passage.source_number}:p{passage.passage_number}] "
                        f"{passage.title} — {passage.url}"
                    )
                    print(f"> {passage.text}")
                continue
            if command.lower().startswith("export "):
                output = session.export_markdown(Path(command.split(maxsplit=1)[1]))
                print(f"Exported Markdown transcript: {output}")
                continue
            if command:
                _show_answer(session.ask(command))
    if args.export:
        output = session.export_markdown(args.export)
        print(f"Exported Markdown transcript: {output}")
    return 0


def _brief_export(args: argparse.Namespace) -> int:
    from .brief_export import compose_brief, render_html, render_markdown

    run_data = json.loads(args.run.read_text(encoding="utf-8"))
    brief = compose_brief(
        run_data,
        title=args.title,
        sections=args.section,
        source_ids=args.source_ids,
    )
    rendered = render_html(brief) if args.format == "html" else render_markdown(brief)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"Wrote {args.format} research brief to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "research":
            return _research(args)
        if args.command == "compare":
            return _compare(args)
        if args.command == "bibliography":
            return _bibliography(args)
        if args.command == "decision":
            return _decision(args)
        if args.command == "decision-matrix":
            return _decision_matrix(args)
        if args.command == "timeline":
            from .event_timeline.cli import run_timeline

            return run_timeline(args)
        if args.command == "ask":
            return _ask(args)
        if args.command == "import":
            if not args.name.strip():
                raise ValueError("--name must contain text")
            return _import_documents(args)
        if args.command == "search":
            return _search(args)
        if args.command == "claims":
            return _claims(args)
        if args.command == "brief-export":
            return _brief_export(args)
        return 2
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RuntimeError,
        EOFError,
    ) as error:
        print(f"deep-research: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
