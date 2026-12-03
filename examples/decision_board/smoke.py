"""Exercise the decision command and its local HTML board in Chromium."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = Path(__file__).resolve().parent


def run_command(*arguments: str) -> None:
    environment = os.environ.copy()
    source_path = str(ROOT / "src")
    environment["PYTHONPATH"] = os.pathsep.join(
        part for part in (source_path, environment.get("PYTHONPATH", "")) if part
    )
    subprocess.run(
        [sys.executable, "-m", "deep_research", *arguments],
        cwd=ROOT,
        env=environment,
        check=True,
    )


def set_value(locator: object, value: str) -> None:
    locator.evaluate(
        """(element, nextValue) => {
          element.value = nextValue;
          element.dispatchEvent(new Event('input', { bubbles: true }));
          element.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        value,
    )


def visible_ranking(page: object) -> tuple[list[str], dict[str, float]]:
    order = []
    scores = {}
    for row in page.locator("#ranking tbody tr").all():
        alternative_id = row.get_attribute("data-alternative")
        score = row.locator("[data-total]").inner_text()
        if not alternative_id:
            raise AssertionError("Ranking row is missing its alternative ID")
        order.append(alternative_id)
        scores[alternative_id] = float(score)
    if len(scores) != 3:
        raise AssertionError(f"Expected three visible weighted totals, found {scores}")
    return order, scores


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit(
            "Playwright is required for the browser smoke. Install it in $TMPDIR/venv and "
            "install Chromium with PLAYWRIGHT_BROWSERS_PATH=$TMPDIR/venv/browsers."
        ) from error

    with tempfile.TemporaryDirectory(prefix="decision-board-", dir=ROOT) as temporary_directory:
        output = Path(temporary_directory)
        first_board = output / "board.html"
        edits_file = output / "edits.json"
        markdown_file = output / "decision.md"
        second_board = output / "reopened.html"

        run_command(
            "decision",
            str(EXAMPLE / "saved-run.json"),
            "--criteria",
            str(EXAMPLE / "criteria.json"),
            "--out",
            str(first_board),
        )
        if not first_board.is_file():
            raise AssertionError("The decision command did not create its HTML board")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.goto(first_board.as_uri())

            ratings = {
                "rooftop-solar": {"annual-savings": "5", "time-to-benefit": "4", "capital-cost": "4"},
                "community-solar": {"annual-savings": "4", "time-to-benefit": "5", "capital-cost": "4"},
                "efficiency-upgrade": {"annual-savings": "4", "time-to-benefit": "4"},
            }
            for alternative_id, criteria in ratings.items():
                for criterion_id, rating in criteria.items():
                    set_value(
                        page.locator(f'[data-rating="{alternative_id}|{criterion_id}"]'),
                        rating,
                    )
            set_value(
                page.locator('[data-notes="rooftop-solar|annual-savings"]'),
                "Strongest direct on-site generation option in this scenario.",
            )

            before_order, before_scores = visible_ranking(page)
            initial_winner = before_order[0]
            if initial_winner != "rooftop-solar":
                raise AssertionError(
                    f"Unexpected initial winner: {initial_winner} ({before_scores})"
                )

            evidence_selections = (
                (0, "rooftop-solar|annual-savings", "roof-assessment::passage-1"),
                (1, "community-solar|annual-savings", "community-solar-offer::passage-2"),
            )
            for picker_index, cell_key, passage_id in evidence_selections:
                picker = page.locator(".evidence-picker").nth(picker_index)
                picker.locator("summary").click()
                picker.locator(
                    f'[data-evidence="{cell_key}"][value="{passage_id}"]'
                ).check()

            set_value(page.locator('[data-weight="annual-savings"]'), "1")
            after_order, after_scores = visible_ranking(page)
            updated_winner = after_order[0]
            if updated_winner != "community-solar":
                raise AssertionError(f"Weight edit did not update the winner: {after_scores}")

            page.locator("#decision").select_option("community-solar")
            set_value(
                page.locator("#decision-notes"),
                "The adjusted scorecard favors the subscription on annual savings.",
            )

            with page.expect_download() as download:
                page.get_by_role("button", name="Download edits").click()
            download.value.save_as(edits_file)
            if not json.loads(edits_file.read_text(encoding="utf-8")):
                raise AssertionError("The edits download was empty")

            with page.expect_download() as download:
                page.get_by_role("button", name="Export Markdown").click()
            download.value.save_as(markdown_file)

            exported = markdown_file.read_text(encoding="utf-8")
            for expected in (
                "Library rooftop solar",
                "Community solar subscription",
                "Selected option: **Community solar subscription**",
                "Rationale: The adjusted scorecard favors the subscription on annual savings\\.",
                "Illustrative scenario values are self\\-authored",
                "Unresolved questions",
                "Judgment:",
                "Evidence:",
                "https://example.org/library/roof-assessment",
                "https://example.org/energy/community-solar-offer",
            ):
                if expected not in exported:
                    raise AssertionError(f"Markdown export is missing {expected!r}")

            browser.close()

        run_command(
            "decision",
            str(EXAMPLE / "saved-run.json"),
            "--criteria",
            str(EXAMPLE / "criteria.json"),
            "--out",
            str(second_board),
            "--edits",
            str(edits_file),
        )

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(second_board.as_uri())
            restored_weight = page.locator('[data-weight="annual-savings"]').input_value()
            restored_rating = page.locator(
                '[data-rating="rooftop-solar|annual-savings"]'
            ).input_value()
            if restored_weight != "1" or restored_rating != "5":
                raise AssertionError(
                    f"Saved edits did not reopen correctly: weight={restored_weight}, "
                    f"rating={restored_rating}"
                )
            if page.locator("#decision").input_value() != "community-solar":
                raise AssertionError("The selected decision did not reopen")
            if not page.locator("#decision-notes").input_value().startswith(
                "The adjusted scorecard favors"
            ):
                raise AssertionError("The decision rationale did not reopen")
            restored_order, restored_scores = visible_ranking(page)
            if restored_order[0] != "community-solar":
                raise AssertionError(f"Restored ranking changed unexpectedly: {restored_scores}")
            for _picker_index, cell_key, passage_id in evidence_selections:
                checkbox = page.locator(
                    f'[data-evidence="{cell_key}"][value="{passage_id}"]'
                )
                if not checkbox.is_checked():
                    raise AssertionError(f"Saved source link did not reopen: {passage_id}")
            browser.close()

    print("Decision board smoke passed: browser scoring, saved edits, and Markdown export.")


if __name__ == "__main__":
    main()
