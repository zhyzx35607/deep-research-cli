import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
QUESTION = "What do recent sources report about renewable energy growth and the 2030 tripling goal?"
QUOTE = "Global renewable capacity additions reached almost 510 gigawatts in 2023, nearly 50% higher than in 2022."
SOURCE_URLS = (
    "https://www.iea.org/reports/renewables-2024",
    "https://www.irena.org/Publications/2024/Mar/Renewable-capacity-statistics-2024",
    "https://www.cop28.com/en/global-renewables-and-energy-efficiency-pledge",
)
SECTION_TARGETS = {"research-question", "conclusions", "findings", "references"}
SOURCE_TARGETS = {
    "source-iea-renewables-2024",
    "source-irena-statistics-2024",
    "source-cop28-tripling-pledge",
}


class _ReportLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.targets: set[str] = set()
        self.fragments: set[str] = set()
        self.external_links: set[str] = set()
        self.citation_fragments: set[str] = set()
        self.blockquote_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.targets.add(values["id"])
        if tag == "blockquote":
            self.blockquote_count += 1
        href = values.get("href", "")
        if href.startswith("#"):
            self.fragments.add(href[1:])
            if "citation" in values.get("class", "").split():
                self.citation_fragments.add(href[1:])
        elif href.startswith(("https://", "http://")):
            self.external_links.add(href)

def _export(format_name: str, evidence: str, output: Path) -> tuple[str, str]:
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, env.get("PYTHONPATH", "")) if path
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "report-export",
            str(PROJECT),
            "--format",
            format_name,
            "--out",
            str(output),
            "--evidence",
            evidence,
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )
    return output.read_text(encoding="utf-8"), completed.stderr


def _assert_markdown_links(report: str) -> None:
    targets = set(re.findall(r'<a\s+id="([^"]+)"', report))
    fragments = set(re.findall(r"\]\(#([^)]*)\)", report))
    urls = set(re.findall(r"\]\(<([^>]+)>\)", report))
    assert SECTION_TARGETS | SOURCE_TARGETS <= targets
    assert SECTION_TARGETS | SOURCE_TARGETS <= fragments
    assert fragments <= targets
    assert set(SOURCE_URLS) <= urls
    assert "[1](#source-iea-renewables-2024)" in report


def _assert_html_links(report: str) -> _ReportLinks:
    links = _ReportLinks()
    links.feed(report)
    assert SECTION_TARGETS | SOURCE_TARGETS <= links.targets
    assert SECTION_TARGETS | SOURCE_TARGETS <= links.fragments
    assert links.fragments <= links.targets
    assert set(SOURCE_URLS) <= links.external_links
    assert links.citation_fragments
    assert links.citation_fragments <= SOURCE_TARGETS
    return links


def test_cli_exports_linked_markdown_and_html_with_optional_evidence(tmp_path):
    outputs = {}
    warnings = {}
    for format_name in ("markdown", "html"):
        for evidence in ("include", "omit"):
            suffix = ".md" if format_name == "markdown" else ".html"
            outputs[format_name, evidence], warnings[format_name, evidence] = _export(
                format_name, evidence, tmp_path / f"report-{evidence}{suffix}"
            )

    for (format_name, evidence), report in outputs.items():
        assert QUESTION in report
        assert "参考文献" in report
        assert "Renewables 2024" in report
        assert "缺少作者、发布日期" in warnings[format_name, evidence]
        if format_name == "markdown":
            _assert_markdown_links(report)
        else:
            links = _assert_html_links(report)
            assert '<nav aria-label="目录">' in report
            assert '<a class="citation"' in report

        if evidence == "include":
            assert QUOTE in report
            if format_name == "markdown":
                assert f"> {QUOTE}" in report
            else:
                assert "<blockquote>" in report
        else:
            assert "已按要求省略原始证据摘录" in report
            if format_name == "markdown":
                assert not re.search(r"(?m)^> ?", report)
            else:
                assert links.blockquote_count == 0
