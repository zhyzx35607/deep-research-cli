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
RUN_WITH_UNDERSCORE_URL = ROOT / "examples" / "saved-run.json"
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
        self.assertIn("访问日期", missing_source)

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "references.md"
            bibtex_output = Path(temp_dir) / "references.bib"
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
            self.invoke(
                "bibliography",
                "export",
                RUN,
                "--format",
                "bibtex",
                "--out",
                bibtex_output,
                "--overrides",
                OVERRIDES,
            )
            bibliography = output.read_text(encoding="utf-8")
            bibtex = bibtex_output.read_text(encoding="utf-8")
            source_listing = Path(str(output) + ".sources.md").read_text(encoding="utf-8")

        self.assertIn("US EPA", bibliography)
        self.assertIn("2014-06-17", bibliography)
        self.assertIn("社区降温调研记录", bibliography)
        self.assertIn("2026-11-18", bibliography)
        self.assertIn(
            "https://www.who.int/news-room/fact-sheets/detail/climate-change-heat-and-health",
            bibliography,
        )
        self.assertIn(
            "https://www.epa.gov/heatislands/heat-island-reduction-solutions",
            bibliography,
        )
        self.assertIn(
            "[Heat Island Reduction Solutions](https://www.epa.gov/heatislands/heat-island-reduction-solutions)",
            bibliography,
        )
        self.assertIn("https://example.org/community-cooling-notes", bibliography)
        self.assertIn("note = {研究项目来源 ID: who-heat-health}", bibtex)
        self.assertIn("note = {研究项目来源 ID: epa-heat-islands}", bibtex)
        self.assertIn("note = {研究项目来源 ID: local-cooling-notes}", bibtex)
        self.assertIn(
            "url = {https://www.who.int/news-room/fact-sheets/detail/climate-change-heat-and-health}",
            bibtex,
        )
        self.assertIn(
            "url = {https://www.epa.gov/heatislands/heat-island-reduction-solutions}",
            bibtex,
        )
        self.assertIn("url = {https://example.org/community-cooling-notes}", bibtex)
        self.assertIn("who-heat-health", source_listing)
        self.assertIn("epa-heat-islands", source_listing)

    def test_exports_mark_missing_fields_for_each_format(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            markdown_output = Path(temp_dir) / "missing.md"
            bibtex_output = Path(temp_dir) / "missing.bib"
            for export_format, output in (
                ("markdown", markdown_output),
                ("bibtex", bibtex_output),
            ):
                self.invoke(
                    "bibliography",
                    "export",
                    RUN,
                    "--format",
                    export_format,
                    "--out",
                    output,
                )

            markdown_lines = markdown_output.read_text(encoding="utf-8").splitlines()
            epa_citation = next(
                index
                for index, line in enumerate(markdown_lines)
                if "Heat Island Reduction Solutions" in line
            )
            self.assertIn("待补充字段：作者、发布日期、访问日期", markdown_lines[epa_citation + 1])

            bibtex_blocks = bibtex_output.read_text(encoding="utf-8").strip().split("\n\n")
            epa_entry = next(
                index
                for index, block in enumerate(bibtex_blocks)
                if "title = {Heat Island Reduction Solutions}" in block
            )
            self.assertIn("% 待补充字段", bibtex_blocks[epa_entry + 1])
            self.assertIn("作者、发布日期、访问日期", bibtex_blocks[epa_entry + 1])

    def test_bibtex_preserves_raw_source_urls(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "references.bib"
            self.invoke(
                "bibliography",
                "export",
                RUN_WITH_UNDERSCORE_URL,
                "--format",
                "bibtex",
                "--out",
                output,
            )
            bibliography = output.read_text(encoding="utf-8")

        self.assertIn("url = {https://doi.org/10.1162/tacl_a_00276}", bibliography)


if __name__ == "__main__":
    unittest.main()
