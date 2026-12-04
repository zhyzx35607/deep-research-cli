import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from deep_research.brief_export import compose_brief, render_html, render_markdown

EXAMPLE_RUN = Path(__file__).resolve().parents[1] / "examples" / "brief_export" / "run.json"


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.targets: set[str] = set()
        self.fragments: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.targets.add(values["id"])
        href = values.get("href", "")
        if href.startswith("#"):
            self.fragments.add(href[1:])


def _export(format_name: str, output: Path) -> str:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "brief-export",
            str(EXAMPLE_RUN),
            "--format",
            format_name,
            "--output",
            str(output),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return output.read_text(encoding="utf-8")


def test_cli_exports_markdown_and_html_with_resolving_citations(tmp_path):
    for format_name, suffix in (("markdown", ".md"), ("html", ".html")):
        content = _export(format_name, tmp_path / f"brief{suffix}")

        assert "How do home batteries affect household electricity costs" in content
        assert "Household batteries can shift electricity use away from peak hours" in content
        assert "total savings depend on battery costs" in content
        assert "Household Battery Economics Under Time-of-Use Rates" in content
        assert "https://example.org/research/battery-tariffs" in content
        assert "2025-03-14" in content

        if format_name == "markdown":
            references = set(re.findall(r"\]\(#([^)]*)\)", content))
            targets = set(re.findall(r'<a\s+id="([^"]+)"', content))
        else:
            links = _Links()
            links.feed(content)
            references = links.fragments
            targets = links.targets

        assert references
        assert references <= targets


def test_composer_groups_excerpts_and_respects_brief_options():
    run = json.loads(EXAMPLE_RUN.read_text(encoding="utf-8"))
    grouped = compose_brief(run)
    cross_source_findings = [
        finding for finding in grouped.findings
        if {quote.source_id for quote in finding.quotes}
        == {"utility-tariff-study", "grid-flexibility-report"}
    ]
    assert len(cross_source_findings) == 1

    selected = compose_brief(
        run,
        title="Household battery costs",
        sections=["findings", "sources"],
        source_ids=["utility-tariff-study"],
    )
    assert selected.title == "Household battery costs"
    assert {source.id for source in selected.sources} == {"utility-tariff-study"}
    assert selected.sections == {"findings", "sources"}

    markdown = render_markdown(selected)
    assert "## Findings" in markdown
    assert "## Research question" not in markdown
    assert "## Caveats" not in markdown
    markdown_refs = set(re.findall(r"\]\(#([^)]*)\)", markdown))
    markdown_targets = set(re.findall(r'<a\s+id="([^"]+)"', markdown))
    assert markdown_refs == markdown_targets == {"source-utility-tariff-study"}

    html = render_html(selected)
    links = _Links()
    links.feed(html)
    assert links.fragments == links.targets == {"source-utility-tariff-study"}
