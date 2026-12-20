"""Smoke-test saved-source citation matching through the real CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    temp_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
    report_text = """# Neighborhood cooling study

## Findings

Street trees reduced afternoon heat exposure [1].
The report also includes an unsupported claim [9].

## References

[1] City shade survey — https://example.org/studies/city-shade
"""
    project_data = {
        "id": "neighborhood-cooling",
        "topic": "Neighborhood cooling",
        "sources": [
            {
                "id": "source-city-shade",
                "citation_number": 1,
                "title": "City shade survey",
                "url": "https://example.org/studies/city-shade",
                "text": "Street-tree observations document lower afternoon heat exposure.",
            }
        ],
    }

    with tempfile.TemporaryDirectory(prefix="research-citation-audit-", dir=temp_root) as directory:
        workspace = Path(directory)
        report = workspace / "neighborhood-cooling.md"
        project = workspace / "saved-project.json"
        output = workspace / "exports" / "citation-checklist.md"
        report.write_text(report_text, encoding="utf-8")
        project.write_text(
            json.dumps(project_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        original_report = report.read_bytes()
        original_project = project.read_bytes()

        environment = os.environ.copy()
        environment["PYTHONPATH"] = os.pathsep.join(
            item for item in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if item
        )
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "deep_research",
                "source-coverage",
                str(report),
                "--sources",
                str(project),
                "--out",
                str(output),
            ],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )

        if result.returncode != 0 or result.stderr:
            raise AssertionError(
                f"source-coverage failed ({result.returncode}): {result.stderr.strip()}"
            )
        if not output.is_file():
            raise AssertionError("source-coverage did not export its checklist")
        checklist = output.read_text(encoding="utf-8")
        expected = (
            "已匹配引用 1 处",
            "缺失引用 1 处",
            "第 5 行第 46 列",
            "来源 ID `source-city-shade`（City shade survey）",
            "`9`（[9]）",
            "未匹配到保存来源",
        )
        for snippet in expected:
            if snippet not in checklist:
                raise AssertionError(f"exported checklist is missing: {snippet}")
        if report.read_bytes() != original_report:
            raise AssertionError("source-coverage modified the report bytes")
        if project.read_bytes() != original_project:
            raise AssertionError("source-coverage modified the saved project bytes")

    print(
        "Research citation audit smoke passed: matched source, unmatched citation, export, and unchanged inputs."
    )


if __name__ == "__main__":
    main()
