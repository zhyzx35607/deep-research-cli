"""Command-line entry point for saved-run claim comparisons."""

from __future__ import annotations

import argparse
import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path

from deep_research.claim_comparison import (
    build_comparison,
    edit_comparison,
    export_markdown,
    load_comparison,
    resolve_passage,
    save_comparison,
)
from deep_research.saved_runs import load_saved_run
from deep_research.source_search import open_saved_match, resolve_run_paths, search_saved_runs
from deep_research.source_search.search import render_json, render_markdown


def _source_cli_main(arguments: list[str]) -> int:
    module_name = "deep_research._source_cli"
    module = sys.modules.get(module_name)
    if module is None:
        source_cli = Path(__file__).resolve().parents[1] / "src" / "deep_research" / "cli.py"
        spec = importlib.util.spec_from_file_location(module_name, source_cli)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"could not load the source-layout CLI at {source_cli}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return module.main(arguments)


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
        raise ValueError(
            "labels must be supports, disputes, mixed, or not-addressed"
        )
    return label


def _print_comparison(comparison: dict, sources: list[dict]) -> None:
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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="deep-research")
    commands = parser.add_subparsers(dest="command", required=True)
    claims = commands.add_parser(
        "claims", help="compare a claim against sources in a saved research run"
    )
    claims.add_argument("saved_run", help="path to a saved research run JSON file")
    claims.add_argument("--claim", help="claim to compare against the saved sources")
    claims.add_argument(
        "--open", metavar="COMPARISON", help="open a saved comparison for offline review"
    )
    claims.add_argument(
        "--comparison", help="path for the reviewed comparison JSON file"
    )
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
    return parser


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
    markdown = render_markdown(result)
    if args.out:
        rendered = render_json(result) if args.format == "json" else markdown
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(markdown, end="")
        print(f"Exported {args.format} to {args.out}")
    elif args.format == "json":
        print(render_json(result), end="")
    else:
        print(markdown, end="")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(argv) if argv is not None else sys.argv[1:]
    if arguments and arguments[0] in {
        "research",
        "compare",
        "bibliography",
        "decision",
        "timeline",
        "ask",
    }:
        return _source_cli_main(arguments)

    parser = _parser()
    args = parser.parse_args(arguments)

    if args.command == "search":
        try:
            return _search(args)
        except (OSError, TypeError, ValueError, KeyError) as error:
            parser.error(str(error))

    if bool(args.open) == bool(args.claim):
        parser.error("provide exactly one of --claim or --open COMPARISON")

    try:
        run = load_saved_run(args.saved_run)
        if args.open:
            comparison = load_comparison(args.open)
            output_path = Path(args.comparison) if args.comparison else Path(args.open)
        else:
            claim = args.claim.strip()
            if not claim:
                parser.error("--claim must contain text")
            from deep_research.providers import analyze_source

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
    except (OSError, TypeError, ValueError, KeyError) as error:
        parser.error(str(error))

    return 0
