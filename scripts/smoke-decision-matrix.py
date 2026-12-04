"""Run, edit, and render a cited decision matrix through the installed CLI."""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "decision_matrix"
OPTIONS = (
    "Rooftop solar",
    "Community solar subscription",
)


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.targets: set[str] = set()
        self.references: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        target = attributes.get("id")
        reference = attributes.get("href")
        if target:
            self.targets.add(target)
        if reference:
            self.references.append(reference)


def load_provider_config(path: Path) -> dict[str, str]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or not isinstance(config.get("OPENAI_API_KEY"), str):
        raise TypeError("provider config must be a JSON object with OPENAI_API_KEY")
    values = {}
    for key in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"):
        value = config.get(key)
        if value is not None:
            if not isinstance(value, str):
                raise ValueError(f"provider config {key} must be a string")
            values[key] = value
    return values


def run_command(executable: str, arguments: list[str], environment: dict[str, str]) -> None:
    result = subprocess.run(
        [executable, *arguments],
        cwd=ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())


def validate_matrix(matrix: dict[str, Any], saved_run: dict[str, Any]) -> None:
    cells = matrix.get("cells")
    if not isinstance(cells, list) or not cells:
        raise AssertionError("The decision matrix contains no cells")
    sources = {source["id"]: source for source in saved_run["sources"]}
    checked = 0
    missing = 0
    for cell in cells:
        finding = str(cell.get("finding") or "")
        evidence = cell.get("evidence")
        if finding.strip().casefold() == "not found":
            missing += 1
            if evidence:
                raise AssertionError("A Not Found cell unexpectedly cites supporting evidence")
            continue
        if not isinstance(evidence, list) or not evidence:
            raise AssertionError(f"Factual cell {cell!r} has no source excerpt")
        for citation in evidence:
            source = sources.get(citation.get("source_id"))
            quote = citation.get("quote")
            if source is None or not isinstance(quote, str) or quote not in source["text"]:
                raise AssertionError(f"Citation does not resolve to a saved source excerpt: {citation!r}")
            citation_url = citation.get("url", citation.get("source_url"))
            if citation_url != source["url"]:
                raise AssertionError(f"Citation URL does not match its saved source: {citation!r}")
            checked += 1
    if checked == 0:
        raise AssertionError("The matrix contains no source-backed factual cells")
    if missing == 0:
        raise AssertionError("The matrix did not mark unsupported comparisons Not Found")


def verify_html_links(path: Path, matrix: dict[str, Any]) -> None:
    document = path.read_text(encoding="utf-8")
    if '<td class="number">2</td><td class="number">4</td>' not in document:
        raise AssertionError("The edited weight and subjective score are missing from HTML")
    parser = Links()
    parser.feed(document)
    internal_links = [link[1:] for link in parser.references if link.startswith("#")]
    if not any(link.startswith("citation-") for link in internal_links):
        raise AssertionError("The HTML view has no links to its source excerpts")
    if any(target not in parser.targets for target in internal_links):
        raise AssertionError("An HTML citation link does not resolve to an excerpt anchor")
    for cell in matrix["cells"]:
        if str(cell.get("finding") or "").strip().casefold() == "not found":
            continue
        for evidence in cell["evidence"]:
            if html.escape(evidence["quote"]) not in document:
                raise AssertionError("The HTML source excerpt is missing from its citation target")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--provider-config",
        default="",
        help="optional JSON file with OPENAI_* settings; otherwise use the current environment",
    )
    args = parser.parse_args()

    executable = shutil.which("deep-research")
    if executable is None:
        raise SystemExit("Install deep-research-cli first to run this installed-CLI smoke check.")

    environment = os.environ.copy()
    if args.provider_config:
        environment.update(load_provider_config(Path(args.provider_config)))
    if not environment.get("OPENAI_API_KEY"):
        raise SystemExit("Set OPENAI_API_KEY or provide --provider-config.")
    saved_run = json.loads((EXAMPLE / "saved-run.json").read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="decision-matrix-", dir=ROOT) as temporary_directory:
        output = Path(temporary_directory)
        matrix_path = output / "matrix.json"
        initial_markdown = output / "matrix.md"
        initial_html = output / "matrix.html"
        edited_markdown = output / "edited-matrix.md"
        edited_html = output / "edited-matrix.html"

        create_arguments = [
            "decision-matrix",
            "create",
            str(EXAMPLE / "saved-run.json"),
            "--criteria",
            str(EXAMPLE / "criteria.json"),
        ]
        for option in OPTIONS:
            create_arguments.extend(("--option", option))
        create_arguments.extend(
            (
                "--matrix",
                str(matrix_path),
                "--markdown",
                str(initial_markdown),
                "--html",
                str(initial_html),
            )
        )
        run_command(executable, create_arguments, environment)

        for path in (matrix_path, initial_markdown, initial_html):
            if not path.is_file():
                raise AssertionError(f"The decision-matrix command did not create {path.name}")
        matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
        validate_matrix(matrix, saved_run)
        table = initial_markdown.read_text(encoding="utf-8")
        for option in OPTIONS:
            if option not in table:
                raise AssertionError(f"The Markdown matrix is missing option {option!r}")
        if "Not Found" not in table:
            raise AssertionError("The Markdown matrix does not show unsupported evidence")
        if "#citation-" not in table:
            raise AssertionError("The Markdown matrix has no links to cited source excerpts")

        criterion = next(
            criterion for criterion in matrix["criteria"] if criterion["id"] == "annual-savings"
        )
        criterion["weight"] = 2
        cell = next(
            cell
            for cell in matrix["cells"]
            if cell["option_id"] == "rooftop-solar"
            and cell["criterion_id"] == "annual-savings"
        )
        cell["score"] = 4
        matrix_path.write_text(
            json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        run_command(
            executable,
            [
                "decision-matrix",
                "render",
                str(matrix_path),
                "--markdown",
                str(edited_markdown),
                "--html",
                str(edited_html),
            ],
            environment,
        )
        if not edited_markdown.is_file() or not edited_html.is_file():
            raise AssertionError("The edited matrix did not rerender to Markdown and HTML")
        edited_table = edited_markdown.read_text(encoding="utf-8")
        if "| 2 | 4 |" not in edited_table:
            raise AssertionError("The edited weight and subjective score are missing from Markdown")
        verify_html_links(edited_html, matrix)

    print("Decision matrix smoke passed: cited facts, missing evidence, edits, and HTML links.")


if __name__ == "__main__":
    main()
