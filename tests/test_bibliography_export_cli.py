import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "examples" / "bibliography_export" / "run.json"
OVERRIDES = ROOT / "examples" / "bibliography_export" / "overrides.json"
CLI = os.environ.get("DEEP_RESEARCH_CLI") or shutil.which("deep-research")


class BibliographyExportCliTest(unittest.TestCase):
    def invoke(self, *args):
        command = [CLI] if CLI else [sys.executable, "-m", "deep_research.cli"]
        return subprocess.run(
            [*command, *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )

    def test_preview_reports_gaps_and_markdown_export_uses_overrides(self):
        preview = self.invoke("bibliography", "preview", RUN).stdout
        missing_source = next(
            line for line in preview.splitlines() if "epa-heat-islands" in line
        )
        self.assertIn("待补充信息", preview)
        self.assertIn("作者", missing_source)
        self.assertIn("发布日期", missing_source)

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "references.md"
            self.invoke(
                "bibliography",
                "export",
                RUN,
                "--format",
                "markdown",
                "--out",
                output,
                "--overrides",
                OVERRIDES,
            )
            bibliography = output.read_text(encoding="utf-8")
            source_listing = Path(str(output) + ".sources.md").read_text(encoding="utf-8")

        self.assertIn("US EPA", bibliography)
        self.assertIn("2014-06-17", bibliography)
        self.assertIn("社区降温调研记录", bibliography)
        self.assertIn("2026-11-18", bibliography)
        self.assertIn("who-heat-health", source_listing)
        self.assertIn("epa-heat-islands", source_listing)


if __name__ == "__main__":
    unittest.main()
