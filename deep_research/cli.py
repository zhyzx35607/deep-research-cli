"""Command-line entry point for saved-run claim comparisons."""

from __future__ import annotations

import argparse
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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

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
