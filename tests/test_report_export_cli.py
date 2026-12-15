import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from deep_research.citation_index import build_citation_index
from deep_research.report_export import compose_report, render_markdown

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
    project = output.parent / PROJECT.name
    project.write_bytes(PROJECT.read_bytes())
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
            str(project),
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


def test_markdown_reference_preserves_special_characters_in_title_and_url():
    title = r"Report [draft]\sources <img src=x onerror=alert(1)> **bold** &copy; A ](https://evil.example) title"
    url = "https://example.org/notes and data?filter=2>1&copy;tail&encoded=%E4%B8%AD&amp;"
    project = {
        "question": "城市资料有哪些？",
        "sources": [
            {
                "id": "city-data",
                "title": title,
                "url": url,
                "text": "该来源记录了城市资料。",
            }
        ],
    }

    report = render_markdown(compose_report(project))

    assert (
        r"[Report \[draft\]\\sources &lt;img src=x onerror=alert\(1\)&gt; \*\*bold\*\* &amp;copy; A \]\(https://evil.example\) title]"
        "(<https://example.org/notes%20and%20data?filter=2%3E1&amp;copy;tail&amp;encoded=%E4%B8%AD&amp;amp;>)"
    ) in report
    assert "[1](#source-city-data)" in report

    entries = build_citation_index(report)
    assert len(entries) == 1
    assert entries[0].title == title
    assert entries[0].url == "https://example.org/notes%20and%20data?filter=2%3E1&copy;tail&encoded=%E4%B8%AD&amp;"


def test_citation_index_preserves_literal_and_decodes_encoded_entities():
    report = r"""## Findings

[1](#source-plain) [2](#source-escaped)

## References

<a id="source-plain"></a>
[1]. [Plain &notit;](<https://example.org/data?a=1&copy=2&not=3&reg=4&unknown=&notit;>)

<a id="source-escaped"></a>
[2]. [Literal \&copy; &amp; text](<https://example.org/encoded?a=1&amp;b=2>)
"""

    entries = build_citation_index(report)

    assert [(entry.number, entry.title, entry.url) for entry in entries] == [
        (
            "1",
            "Plain &notit;",
            "https://example.org/data?a=1&copy=2&not=3&reg=4&unknown=&notit;",
        ),
        ("2", "Literal &copy; & text", "https://example.org/encoded?a=1&b=2"),
    ]


def test_markdown_reference_normalizes_multiline_source_title():
    project = {
        "question": "城市资料有哪些？",
        "sources": [
            {
                "id": "city-data",
                "title": "First line\r\nSecond\tline",
                "url": "https://example.org/city-data",
                "text": "城市数据记录显示公共交通使用量持续增长。",
            }
        ],
    }

    report = render_markdown(compose_report(project))

    assert "[First line Second line](<https://example.org/city-data>)" in report
    entries = build_citation_index(report)
    assert len(entries) == 1
    assert entries[0].title == "First line Second line"
