import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = os.environ.get("DEEP_RESEARCH_CLI") or shutil.which("deep-research")


class BibliographyCliTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.run_path = self.root / "run.json"
        self.sources = [
            {
                "id": "paper-a",
                "title": "Déjà Vu: Café & AI",
                "authors": ["Zoë Chen", "Mário Silva"],
                "publication_date": "2025-02-03",
                "url": "https://example.org/paper-a",
                "access_date": "2025-04-02",
                "identifiers": {"doi": "10.1234/example.a"},
            },
            {
                "id": "paper-a-copy",
                "title": "Déjà Vu: Café & AI",
                "authors": ["Zoë Chen", "Mário Silva"],
                "publication_date": "2025-02-03",
                "url": "https://example.org/paper-a",
                "access_date": "2025-04-02",
                "identifiers": {"doi": "10.1234/example.a"},
            },
            {
                "id": "page-b",
                "title": "Project notes",
                "type": "webpage",
                "url": "https://example.org/notes",
                "accessed_at": "2025-04-03",
                "identifiers": {"arXiv ID": "2401.12345"},
            },
            {"id": "source-without-metadata", "accessed_at": "2025-04-04"},
        ]

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_run(self, sources=None):
        self.run_path.write_text(
            json.dumps(
                {
                    "run_id": "functional-check",
                    "sources": sources if sources is not None else self.sources,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def invoke(self, *args):
        command = [CLI] if CLI else [sys.executable, "-m", "deep_research.cli"]
        return subprocess.run(
            [*command, *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )

    def test_preview_and_file_exports_preserve_metadata(self):
        self.write_run()
        preview = self.invoke("bibliography", "preview", self.run_path).stdout
        self.assertIn("来源：4 条（去重后 3 条）", preview)
        self.assertIn("标识符：doi", preview)
        self.assertIn("访问日期", preview)
        self.assertIn("待补充信息", preview)
        self.assertIn("作者、发布日期、标题、网址", preview)

        for format_name, suffix in (
            ("bibtex", ".bib"),
            ("ris", ".ris"),
            ("markdown", ".md"),
        ):
            with self.subTest(format=format_name):
                output = self.root / f"sources{suffix}"
                result = self.invoke(
                    "bibliography", "export", self.run_path, "--format", format_name, "--out", output
                )
                content = output.read_text(encoding="utf-8")
                listing = Path(str(output) + ".sources.md").read_text(encoding="utf-8")
                self.assertIn("Déjà Vu: Café", content)
                self.assertEqual(content.count("10.1234/example.a"), 1)
                self.assertIn("paper-a-copy", listing)
                self.assertIn("paper-a", listing)
                self.assertNotIn("Déjà Vu", result.stdout)
                if format_name == "bibtex":
                    self.assertIn("Zoë Chen and Mário Silva", content)
                    self.assertIn("urldate = {2025-04-02}", content)
                    self.assertIn("arxivid = {2401.12345}", content)
                    self.assertIn("author = {Unknown author}", content)
                    self.assertIn("title = {Untitled source}", content)
                    self.assertIn("urldate = {2025-04-03}", content)
                if format_name == "ris":
                    self.assertEqual(content.count("TY  - JOUR"), 2)
                    self.assertEqual(content.count("TY  - ELEC"), 1)
                    self.assertEqual(content.count("ER  -"), 3)
                    self.assertIn("Y2  - 2025-04-03", content)
                if format_name == "markdown":
                    self.assertIn(
                        "[Déjà Vu: Café & AI](https://example.org/paper-a)",
                        content,
                    )

        overrides = self.root / "overrides.json"
        overrides.write_text(
            json.dumps(
                {
                    "page-b": {
                        "authors": ["Ada Researcher"],
                        "publication_date": "2024-09-18",
                        "access_date": "2025-05-01",
                    }
                }
            ),
            encoding="utf-8",
        )
        overridden_path = self.root / "overridden.md"
        self.invoke(
            "bibliography",
            "export",
            self.run_path,
            "--format",
            "markdown",
            "--out",
            overridden_path,
            "--overrides",
            overrides,
        )
        overridden = overridden_path.read_text(encoding="utf-8")
        self.assertIn("Ada Researcher", overridden)
        self.assertIn("Accessed 2025-05-01", overridden)

    def test_markdown_and_bibtex_print_to_stdout_with_stable_fallbacks(self):
        self.write_run()
        for format_name in ("markdown", "bibtex"):
            with self.subTest(format=format_name):
                output = self.invoke(
                    "bibliography", "export", self.run_path, "--format", format_name
                ).stdout
                self.assertNotIn("Exported", output)
                self.assertIn("Unknown author", output)
                self.assertIn("Untitled source", output)
                self.assertIn("2025-04-04", output)
                if format_name == "markdown":
                    self.assertIn("Zoë Chen", output)
                    self.assertIn("https://example.org/paper-a", output)
                    self.assertIn("Accessed 2025-04-02", output)
                else:
                    self.assertIn("author = {Zoë Chen and Mário Silva}", output)
                    self.assertIn("date = {2025-02-03}", output)
                    self.assertIn("urldate = {2025-04-02}", output)

    def test_markdown_escapes_link_text_and_url_delimiters(self):
        self.write_run(
            [
                {
                    "id": "special-markdown",
                    "title": r"A [title] \\ note",
                    "authors": ["Ada Researcher"],
                    "url": "https://example.org/a_(b)?query=two words",
                }
            ]
        )

        output = self.invoke(
            "bibliography", "export", self.run_path, "--format", "markdown"
        ).stdout

        self.assertIn(
            r"[A \[title\] \\\\ note](https://example.org/a_%28b%29?query=two%20words)",
            output,
        )

    def test_keys_do_not_depend_on_source_order(self):
        forward = [self.sources[0], self.sources[2]]
        reverse = list(reversed(forward))
        self.write_run(forward)
        first = self.invoke("bibliography", "preview", self.run_path).stdout
        self.write_run(reverse)
        second = self.invoke("bibliography", "preview", self.run_path).stdout

        def citation_keys(text):
            return {
                line.split(" | ")[2]: line.split(" | ")[0]
                for line in text.splitlines()
                if " | " in line and "Citation key" not in line
            }

        self.assertEqual(citation_keys(first), citation_keys(second))

    def test_preview_and_exports_use_author_year_title_order(self):
        sources = [
            {
                "id": "zoe-2020",
                "title": "Later Author",
                "authors": ["Zoë Chen"],
                "publication_date": "2020-01-01",
                "url": "https://example.org/zoe",
            },
            {
                "id": "ada-2021",
                "title": "Newer Work",
                "authors": ["Ada Researcher"],
                "publication_date": "2021-01-01",
                "url": "https://example.org/ada-2021",
            },
            {
                "id": "ada-2019-b",
                "title": "Beta Study",
                "authors": ["Ada Researcher"],
                "publication_date": "2019-01-01",
                "url": "https://example.org/beta",
            },
            {
                "id": "ada-2019-a",
                "title": "Alpha Study",
                "authors": ["Ada Researcher"],
                "publication_date": "2019-01-01",
                "url": "https://example.org/alpha",
            },
        ]
        expected_titles = ["Alpha Study", "Beta Study", "Newer Work", "Later Author"]
        exported = {}

        for input_sources in (sources, list(reversed(sources))):
            self.write_run(input_sources)
            preview = self.invoke("bibliography", "preview", self.run_path).stdout
            preview_titles = [
                line.split(" | ")[2]
                for line in preview.splitlines()
                if line.startswith("`")
            ]
            self.assertEqual(preview_titles, expected_titles)

            for format_name in ("markdown", "bibtex"):
                output = self.root / f"references-{format_name}.{format_name}"
                self.invoke(
                    "bibliography",
                    "export",
                    self.run_path,
                    "--format",
                    format_name,
                    "--out",
                    output,
                )
                exported[(format_name, len(exported))] = output.read_text(encoding="utf-8")

        markdown_exports = [value for (format_name, _), value in exported.items() if format_name == "markdown"]
        bibtex_exports = [value for (format_name, _), value in exported.items() if format_name == "bibtex"]
        self.assertEqual(markdown_exports[0], markdown_exports[1])
        self.assertEqual(bibtex_exports[0], bibtex_exports[1])
        for text in (markdown_exports[0], bibtex_exports[0]):
            positions = [text.index(title) for title in expected_titles]
            self.assertEqual(positions, sorted(positions))

    def test_markdown_file_export_creates_nested_output_directory(self):
        self.write_run([self.sources[0]])
        output = self.root / "nested" / "references" / "sources.md"

        self.invoke(
            "bibliography", "export", self.run_path, "--format", "markdown", "--out", output
        )

        self.assertTrue(output.is_file())
        self.assertTrue(Path(str(output) + ".sources.md").is_file())

    def test_historical_publication_year_is_exported(self):
        self.write_run(
            [{"id": "archive", "title": "An Older Study", "publication_date": "1650-02-08"}]
        )
        output = self.root / "archive.bib"
        self.invoke("bibliography", "export", self.run_path, "--format", "bibtex", "--out", output)
        content = output.read_text(encoding="utf-8")
        self.assertIn("year = {1650}", content)
        self.assertIn("Source1650AnOlderStudy-", content)

    def test_override_wins_after_duplicate_sources_are_merged(self):
        self.write_run(
            [
                {"id": "source-a", "title": "A much longer original title", "url": "https://example.org/shared"},
                {"id": "source-b", "title": "Short title", "url": "https://example.org/shared"},
            ]
        )
        overrides = self.root / "overrides.json"
        overrides.write_text(
            json.dumps({"source-b": {"title": "Verified title"}}), encoding="utf-8"
        )
        output = self.root / "merged.md"
        self.invoke(
            "bibliography",
            "export",
            self.run_path,
            "--format",
            "markdown",
            "--out",
            output,
            "--overrides",
            overrides,
        )
        content = output.read_text(encoding="utf-8")
        self.assertIn("Verified title", content)
        self.assertNotIn("A much longer original title", content)

    def test_export_does_not_overwrite_the_saved_run(self):
        self.write_run()
        original = self.run_path.read_text(encoding="utf-8")
        command = [CLI] if CLI else [sys.executable, "-m", "deep_research.cli"]
        result = subprocess.run(
            [
                *command,
                "bibliography",
                "export",
                str(self.run_path),
                "--format",
                "bibtex",
                "--out",
                str(self.run_path),
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must not overwrite", result.stderr)
        self.assertEqual(self.run_path.read_text(encoding="utf-8"), original)

    def test_repository_example_exports_a_checkable_bibliography(self):
        example_dir = Path(__file__).resolve().parents[1] / "examples/bibliography_export"
        run_path = example_dir / "run.json"
        overrides_path = example_dir / "overrides.json"
        output_path = self.root / "references.md"

        self.invoke(
            "bibliography",
            "export",
            run_path,
            "--format",
            "markdown",
            "--overrides",
            overrides_path,
            "--out",
            output_path,
        )

        bibliography = output_path.read_text(encoding="utf-8")
        source_listing = Path(str(output_path) + ".sources.md").read_text(encoding="utf-8")
        self.assertIn("Heat Island Reduction Solutions", bibliography)
        self.assertIn("US EPA. (2014-06-17)", bibliography)
        self.assertIn("epa-heat-islands", source_listing)
        self.assertIn("引用键与来源编号对照", source_listing)


if __name__ == "__main__":
    unittest.main()
