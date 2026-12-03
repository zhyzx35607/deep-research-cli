"""Exercise timeline extraction, review edits, and a cited Markdown export."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAVED_RUN = ROOT / "examples" / "event_timeline" / "saved-run.json"
EDITED_DESCRIPTION = (
    "The design team released accessible entrance plans after public review."
)


def command_prefix(installed_cli: bool) -> list[str]:
    if installed_cli:
        executable = shutil.which("deep-research")
        if executable is None:
            raise SystemExit(
                "Install deep-research-cli first so --installed-cli can exercise the real command."
            )
        return [executable]
    environment_path = str(ROOT / "src")
    os.environ["PYTHONPATH"] = os.pathsep.join(
        part for part in (environment_path, os.environ.get("PYTHONPATH", "")) if part
    )
    return [sys.executable, "-m", "deep_research"]


def run_command(prefix: list[str], arguments: list[str], live_model: bool) -> None:
    environment = os.environ.copy()
    if not live_model:
        environment.pop("OPENAI_API_KEY", None)
    subprocess.run([*prefix, *arguments], cwd=ROOT, env=environment, check=True)


def validate_review(
    review: dict[str, object], saved_run: dict[str, object]
) -> list[dict[str, object]]:
    events = review.get("events")
    if not isinstance(events, list) or not events:
        raise AssertionError("The review file has no proposed events")

    sources = {
        source["id"]: source
        for source in saved_run["sources"]
        if isinstance(source, dict) and isinstance(source.get("id"), str)
    }
    for event in events:
        if not isinstance(event, dict):
            raise AssertionError("The review file contains a malformed event")
        source = sources.get(event.get("source_id"))
        if source is None:
            raise AssertionError(f"Unknown supporting source for event {event.get('id')!r}")
        quote = event.get("quote")
        if not isinstance(quote, str) or not quote or quote not in source.get("text", ""):
            raise AssertionError(f"Event {event.get('id')!r} has no verbatim supporting quotation")

    return events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--installed-cli",
        action="store_true",
        help="invoke the installed deep-research executable instead of the source checkout",
    )
    parser.add_argument(
        "--live-model",
        action="store_true",
        help="use the configured OpenAI-compatible model for initial event extraction",
    )
    args = parser.parse_args()

    prefix = command_prefix(args.installed_cli)
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    if args.live_model and not os.getenv("OPENAI_API_KEY"):
        raise SystemExit(
            "--live-model requires OPENAI_API_KEY and accepts OPENAI_BASE_URL/OPENAI_MODEL."
        )

    saved_run = json.loads(SAVED_RUN.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="event-timeline-", dir=ROOT) as temporary_directory:
        temporary = Path(temporary_directory)
        review_path = temporary / "review.json"
        output_path = temporary / "timeline.md"

        arguments = [
            "timeline",
            str(SAVED_RUN),
            "--review",
            str(review_path),
        ]
        if args.live_model:
            arguments.extend(("--model", model))
        else:
            arguments.append("--offline")
        run_command(prefix, arguments, args.live_model)
        if not review_path.is_file():
            raise AssertionError("The timeline command did not create its review file")

        review = json.loads(review_path.read_text(encoding="utf-8"))
        events = validate_review(review, saved_run)

        target = next(
            (
                event
                for event in events
                if "accessible entrance plans" in str(event.get("quote", "")).lower()
            ),
            None,
        )
        if target is None:
            raise AssertionError("The live extraction did not propose the design-review event")
        target["description"] = EDITED_DESCRIPTION

        ranged_event = next(
            (
                event
                for event in events
                if event.get("event_date_start")
                and event.get("event_date_end")
                and event.get("event_date_start") != event.get("event_date_end")
            ),
            None,
        )
        if ranged_event is None:
            raise AssertionError(
                "The dated source range was not retained in the review"
            )
        if not ranged_event.get("event_date_uncertain"):
            raise AssertionError(
                "The source's explicitly uncertain date range lost its uncertainty"
            )
        undated_event = next(
            (
                event
                for event in events
                if event.get("event_date_start") is None
                and "temporary book-return station" in str(event.get("quote", "")).lower()
            ),
            None,
        )
        if args.live_model and undated_event is None:
            raise AssertionError("The source's undated event was not retained in the review")
        if any(str(event.get("event_date_start", "")).startswith("2024") for event in events):
            raise AssertionError("A source publication date was mistaken for an event date")

        review_path.write_text(
            json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        run_command(
            prefix,
            [
                "timeline",
                "--review",
                str(review_path),
                "--output",
                str(output_path),
                "--format",
                "markdown",
            ],
            args.live_model,
        )
        if not output_path.is_file():
            raise AssertionError("The timeline command did not export Markdown")

        exported = output_path.read_text(encoding="utf-8")
        if EDITED_DESCRIPTION not in exported:
            raise AssertionError("The corrected description is missing from the export")

        dated_events = sorted(
            (event for event in events if event.get("event_date_start") is not None),
            key=lambda event: (event["event_date_start"], event.get("event_date_end") or ""),
        )
        quote_positions = [exported.find(event["quote"]) for event in dated_events]
        if any(position < 0 for position in quote_positions):
            raise AssertionError("An event quotation is missing from the exported timeline")
        if quote_positions != sorted(quote_positions):
            raise AssertionError("Dated event quotations are not in chronological order")

        if undated_event:
            undated_quote = undated_event["quote"]
            if undated_quote not in exported:
                raise AssertionError("The undated event quotation is missing from the export")
        source_by_id = {source["id"]: source for source in saved_run["sources"]}
        for event in events:
            source = source_by_id[event["source_id"]]
            if source["url"] not in exported:
                raise AssertionError(
                    f"The source link for event {event['id']!r} is missing from the export"
                )

    extraction = "live extraction, " if args.live_model else ""
    print(
        f"Event timeline smoke passed: {extraction}review correction, ordering, "
        "quotes, and source link."
    )


if __name__ == "__main__":
    main()
