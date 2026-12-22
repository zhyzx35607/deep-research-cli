"""Smoke-test citation-export BibTeX output with sanitized repository data."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "bibtex_export"
PROJECT = EXAMPLE / "run.json"
REPORT = EXAMPLE / "report.md"


def _run_cli(*arguments: str | Path) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "deep_research", "citation-export", *map(str, arguments)],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _export(*arguments: str | Path, output: Path, count: int) -> str:
    result = _run_cli(*arguments, "--format", "bibtex", "--out", output)
    if result.returncode != 0:
        raise AssertionError(
            f"citation-export failed ({result.returncode}): {result.stderr.strip()}"
        )
    expected = f"已导出引用：{output}（{count} 条来源）"
    if expected not in result.stdout:
        raise AssertionError(f"CLI output is missing {expected!r}: {result.stdout!r}")
    if not output.is_file():
        raise AssertionError(f"citation-export did not create {output}")
    return output.read_text(encoding="utf-8")


def _parse_bibtex(document: str) -> dict[str, dict[str, str]]:
    """Parse the flat one-line fields emitted by the citation exporter."""
    entries: dict[str, dict[str, str]] = {}
    for match in re.finditer(
        r"@(?P<kind>[A-Za-z]+)\{(?P<key>[^,]+),(?P<body>.*?)\n\}", document, re.DOTALL
    ):
        if match.group("kind").casefold() != "misc":
            raise AssertionError(f"unexpected BibTeX entry type: {match.group('kind')}")
        key = match.group("key").strip()
        if key in entries:
            raise AssertionError(f"duplicate BibTeX key: {key}")
        fields: dict[str, str] = {}
        for line in match.group("body").splitlines():
            field = re.fullmatch(r"\s*([A-Za-z][A-Za-z0-9_-]*)\s*=\s*\{(.*)\},?", line)
            if field:
                fields[field.group(1)] = field.group(2)
        entries[key] = fields
    if len(entries) != document.count("@misc{"):
        raise AssertionError("BibTeX output contains an entry that could not be parsed")
    return entries


def _assert_field(entry: dict[str, str], field: str, expected: str) -> None:
    actual = entry.get(field)
    if actual != expected:
        raise AssertionError(f"BibTeX field {field!r}: expected {expected!r}, got {actual!r}")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    project_before = _sha256(PROJECT)
    report_before = _sha256(REPORT)
    project_data: dict[str, Any] = json.loads(PROJECT.read_text(encoding="utf-8"))
    source_ids = [source["id"] for source in project_data["sources"]]

    with tempfile.TemporaryDirectory(prefix="research-bibtex-export-") as temporary:
        directory = Path(temporary)
        all_output = directory / "all.bib"
        all_document = _export(PROJECT, output=all_output, count=4)
        all_entries = _parse_bibtex(all_document)
        expected_keys = ["source1", "source2", "source3", "source4"]
        if list(all_entries) != expected_keys:
            raise AssertionError(f"unexpected complete-export order: {list(all_entries)}")

        _assert_field(all_entries["source1"], "title", r"Street-tree shade \& cooling survey")
        _assert_field(all_entries["source1"], "author", "Mina Chen and Noah Ibrahim")
        _assert_field(all_entries["source1"], "date", "2025-04-12")
        _assert_field(all_entries["source1"], "urldate", "2026-12-20")
        _assert_field(all_entries["source1"], "url", "https://example.org/research/street-tree-shade")
        _assert_field(
            all_entries["source1"], "note", "报告来源编号：[1]（来源 ID：street-tree-shade）"
        )
        _assert_field(all_entries["source4"], "title", "Transit access notes")
        if set(all_entries["source4"]) != {"note", "title", "url"}:
            raise AssertionError("sparse source unexpectedly gained missing BibTeX metadata")

        section_output = directory / "shade-evidence.bib"
        section_document = _export(
            PROJECT,
            "--report",
            REPORT,
            "--section",
            "遮荫证据",
            output=section_output,
            count=2,
        )
        section_entries = _parse_bibtex(section_document)
        if set(section_entries) != {"source1", "source2"}:
            raise AssertionError(f"section export selected the wrong entries: {sorted(section_entries)}")

        source_output = directory / "cool-roof.bib"
        source_document = _export(
            PROJECT,
            "--source",
            "cool-roof-pilot",
            output=source_output,
            count=1,
        )
        source_entries = _parse_bibtex(source_document)
        if set(source_entries) != {"source2"}:
            raise AssertionError(f"source export selected the wrong entry: {sorted(source_entries)}")
        _assert_field(
            source_entries["source2"], "note", "报告来源编号：[2]（来源 ID：cool-roof-pilot）"
        )
        _assert_field(source_entries["source2"], "author", "Avery Patel")

        report_output = directory / "report.bib"
        report_document = _export(PROJECT, "--report", REPORT, output=report_output, count=4)
        if set(_parse_bibtex(report_document)) != set(all_entries):
            raise AssertionError("report-wide export did not include every cited source")

    if _sha256(PROJECT) != project_before:
        raise AssertionError("citation-export modified the example project input")
    if _sha256(REPORT) != report_before:
        raise AssertionError("citation-export modified the example report input")
    if source_ids != ["street-tree-shade", "cool-roof-pilot", "evening-library-study", "transit-access-notes"]:
        raise AssertionError("sanitized source IDs changed unexpectedly")

    print("Research BibTeX export smoke passed: full, section, source, and report filters verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
