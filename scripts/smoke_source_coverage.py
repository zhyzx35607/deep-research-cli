"""Exercise the source-coverage CLI against isolated local fixtures."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(
    report: Path, sources: Path, output: Path | None = None
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    command = [
        sys.executable,
        "-m",
        "deep_research",
        "source-coverage",
        str(report),
        "--sources",
        str(sources),
    ]
    if output is not None:
        command.extend(("--out", str(output)))
    return subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )


def main() -> None:
    report_text = (
        "# Source coverage smoke report\n"
        "\n"
        "Supported statement [1].\n"
        "Unresolved statement [8].\n"
        "\n"
        "## References\n"
        "\n"
        "[1] Matched source — https://example.org/coverage/matched\n"
        "[17] Unused source — https://example.org/coverage/unused\n"
        "[8] Unresolved source — https://example.org/coverage/unresolved\n"
    )
    source_data = {
        "sources": [
            {
                "id": "coverage-unused",
                "citation_number": 17,
                "title": "Unused source",
                "url": "https://example.org/coverage/unused",
                "text": "Saved evidence that the report never cites.",
            },
            {
                "id": "coverage-matched",
                "citation_number": 1,
                "title": "Matched source",
                "url": "https://example.org/coverage/matched",
                "text": "Saved evidence for the supported statement.",
            },
        ]
    }

    temp_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
    with tempfile.TemporaryDirectory(
        prefix="source-coverage-smoke-", dir=temp_root
    ) as temporary:
        workspace = Path(temporary)
        report = workspace / "report.md"
        sources = workspace / "sources.json"
        output = workspace / "coverage.md"
        report.write_text(report_text, encoding="utf-8")
        sources.write_text(
            json.dumps(source_data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        original_report = report.read_bytes()
        original_sources = sources.read_bytes()
        terminal = _run_cli(report, sources)
        exported = _run_cli(report, sources, output)
        if exported.stdout != f"已保存来源覆盖检查结果：{output}\n":
            raise AssertionError("CLI did not confirm the Markdown export path")
        if not output.is_file():
            raise AssertionError("source-coverage did not write the Markdown export")
        markdown = output.read_text(encoding="utf-8")
        expected = (
            "保存来源 2 个；已匹配引用 1 处；缺失引用 1 处；未引用来源 1 个。",
            (
                "- `1`（[1]）：第 3 行第 21 列，章节“Source coverage smoke report”；"
                "来源 ID `coverage-matched`（Matched source）。"
            ),
            (
                "- `8`（[8]）：第 4 行第 22 列，章节“Source coverage smoke report”；"
                "未匹配到保存来源。"
            ),
            "- `[17]`；来源 ID `coverage-unused`：Unused source；参考文献第 9 行。",
        )
        for label, rendered in (("terminal", terminal.stdout), ("Markdown export", markdown)):
            for snippet in expected:
                if snippet not in rendered:
                    raise AssertionError(f"{label} is missing: {snippet}")
        if markdown != terminal.stdout:
            raise AssertionError("Terminal output and Markdown export differ")
        if report.read_bytes() != original_report or sources.read_bytes() != original_sources:
            raise AssertionError("source-coverage modified an input file")

        empty_report = workspace / "empty.md"
        empty_sources = workspace / "empty.json"
        empty_report.write_text("", encoding="utf-8")
        empty_sources.write_text('{"sources": []}\n', encoding="utf-8")
        empty = _run_cli(empty_report, empty_sources)
        for snippet in (
            "保存来源 0 个；已匹配引用 0 处；缺失引用 0 处；未引用来源 0 个。",
            "报告中没有检测到引用。",
            "保存的研究 JSON 中没有来源。",
        ):
            if snippet not in empty.stdout:
                raise AssertionError(f"Empty-input output is missing: {snippet}")

        print("CLI command:", shlex.join(terminal.args))

    print(
        "Source-coverage CLI smoke passed: terminal/export counts 2/1/1/1, "
        "IDs, positions, unchanged inputs, and empty-input messages verified."
    )


if __name__ == "__main__":
    main()
