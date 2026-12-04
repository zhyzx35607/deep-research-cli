"""Command-line entry point for saved-run claim comparisons."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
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

_PDF_PAGE_REFERENCE = re.compile(r"\[PDF page (\d+): ([^\]]+)\]")
_SOURCE_TREE_COMMANDS = {
    "research",
    "compare",
    "bibliography",
    "decision",
    "timeline",
    "ask",
}
_SOURCE_TREE_CLI = Path(__file__).resolve().parent.parent / "src" / "deep_research" / "cli.py"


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


def _import_documents(args: argparse.Namespace) -> int:
    from deep_research.local_import import discover_files, import_folder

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


def _collection_path(collection: str) -> Path:
    path = Path(collection)
    if path.is_file() or path.suffix.lower() == ".json":
        return path
    named_path = path.with_suffix(".json")
    return named_path if named_path.is_file() else path


def _search_saved_run(args: argparse.Namespace) -> int:
    query = args.query.strip()
    if not query:
        raise ValueError("search query must contain text")

    run = load_saved_run(_collection_path(args.collection))
    folded_query = query.casefold()
    matches = 0
    for source in run["sources"]:
        text = source["text"]
        position = text.casefold().find(folded_query)
        if position < 0:
            continue

        matches += 1
        print(f"{source['title']} (source id: {source['id']})")
        print(f"  Source: {source['url']}")

        page_match = None
        for candidate in _PDF_PAGE_REFERENCE.finditer(text, 0, position):
            page_match = candidate
        if page_match is not None:
            print(f"  Reference: PDF page {page_match.group(1)} — {page_match.group(2)}")

        start = max(0, position - 90)
        end = min(len(text), position + len(query) + 90)
        excerpt = " ".join(text[start:end].split())
        if start:
            excerpt = "…" + excerpt
        if end < len(text):
            excerpt += "…"
        print(f"  {excerpt}\n")

    if not matches:
        print(f"No matches for {query!r}.")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="deep-research")
    commands = parser.add_subparsers(dest="command", required=True)
    import_command = commands.add_parser(
        "import", help="import local documents into a saved source collection"
    )
    import_command.add_argument("path", help="folder containing local documents")
    import_command.add_argument("--name", required=True, help="saved collection name")
    import_command.add_argument(
        "--recursive", action="store_true", help="discover supported files in subfolders"
    )
    import_command.add_argument(
        "--output", type=Path, help="saved JSON path (default: <name>.json)"
    )

    search = commands.add_parser(
        "search", help="search source text in an existing saved research run"
    )
    search.add_argument(
        "collection", help="saved run JSON path or collection name from import"
    )
    search.add_argument("query", help="case-insensitive phrase to find in source text")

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
    return parser


def _source_tree_cli(arguments: Sequence[str]) -> int:
    module_name = "deep_research._source_tree_cli"
    module = sys.modules.get(module_name)
    if module is None:
        spec = importlib.util.spec_from_file_location(module_name, _SOURCE_TREE_CLI)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load source-tree CLI from {_SOURCE_TREE_CLI}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return module.main(list(arguments))


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(argv) if argv is not None else sys.argv[1:]
    if arguments and arguments[0] in _SOURCE_TREE_COMMANDS:
        if _SOURCE_TREE_CLI.is_file():
            return _source_tree_cli(arguments)

    parser = _parser()
    args = parser.parse_args(arguments)

    try:
        if args.command == "import":
            if not args.name.strip():
                raise ValueError("--name must contain text")
            return _import_documents(args)
        if args.command == "search":
            return _search_saved_run(args)

        if bool(args.open) == bool(args.claim):
            parser.error("provide exactly one of --claim or --open COMPARISON")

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
