"""Exercise HTML export from saved projects and standalone Markdown reports."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

from deep_research.briefing import render_briefing

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
SECTIONS = {"research-question", "conclusions", "findings", "references"}


class _ReportLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.fragments: set[str] = set()
        self.toc_fragments: set[str] = set()
        self.citation_fragments: set[str] = set()
        self.external_links: set[str] = set()
        self.resources: list[tuple[str, str]] = []
        self.text: list[str] = []
        self._in_toc = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.add(values["id"] or "")
        if tag == "nav" and values.get("aria-label") in {"目录", "章节目录"}:
            self._in_toc = True
        href = values.get("href") or ""
        if href.startswith("#"):
            fragment = href[1:]
            self.fragments.add(fragment)
            if self._in_toc:
                self.toc_fragments.add(fragment)
            if "citation" in (values.get("class") or "").split():
                self.citation_fragments.add(fragment)
        elif href.startswith(("https://", "http://")):
            self.external_links.add(href)
        if tag in {"script", "img", "iframe", "link", "source"}:
            for attr in ("src", "href"):
                if values.get(attr):
                    self.resources.append((tag, values[attr] or ""))

    def handle_endtag(self, tag: str) -> None:
        if tag == "nav":
            self._in_toc = False

    def handle_data(self, data: str) -> None:
        self.text.append(data)


def _run_cli(*args: str | Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if item
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=env,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def test_chinese_cli_exports_real_project_with_linked_contents_and_sources():
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix=".report-html-export-test-", dir=ROOT) as directory:
        output = Path(directory) / "renewables.html"
        result = _run_cli("导出网页报告", PROJECT, "--out", output)
        html = output.read_text(encoding="utf-8")

    document = _ReportLinks()
    document.feed(html)
    visible_text = "".join(document.text)
    source_ids = {f"source-{source['id']}" for source in project["sources"]}
    source_urls = {source["url"] for source in project["sources"]}
    source_titles = {source["title"] for source in project["sources"]}

    assert "已导出离线 HTML 研究报告" in result.stdout
    assert "缺少作者、发布日期" in result.stderr
    assert not document.resources  # The file needs no scripts, stylesheets, or other downloads.
    assert SECTIONS <= document.ids & document.toc_fragments
    assert document.fragments <= document.ids
    assert document.citation_fragments
    assert document.citation_fragments <= source_ids
    assert source_ids <= document.ids
    assert document.external_links == source_urls
    assert project["topic"] in visible_text
    assert all(title in visible_text for title in source_titles)


def test_chinese_cli_explains_when_project_has_no_sources():
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    project["sources"] = []
    with TemporaryDirectory(prefix=".report-html-export-test-", dir=ROOT) as directory:
        project_path = Path(directory) / "无来源研究项目.json"
        output = Path(directory) / "报告.html"
        project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
        result = _run_cli("导出网页报告", project_path, "--out", output, check=False)

    assert result.returncode != 0
    assert "尚未保存来源" in result.stderr
    assert not output.exists()


def test_saved_markdown_round_trip_needs_no_project(tmp_path: Path):
    project = tmp_path / "项目.json"
    project.write_bytes(PROJECT.read_bytes())
    report = tmp_path / "研究报告.md"
    _run_cli("report-export", project, "--out", report)
    project.unlink()
    original = report.read_bytes()

    _run_cli("report-html-export", report)
    html = report.with_suffix(".html").read_text(encoding="utf-8")
    document = _ReportLinks()
    document.feed(html)

    assert report.read_bytes() == original
    assert "<h2>证据与发现</h2>" in html and "<h3>发现 1</h3>" in html
    assert SECTIONS <= document.toc_fragments
    assert document.fragments <= document.ids
    sources = json.loads(PROJECT.read_text(encoding="utf-8"))["sources"]
    assert len(document.citation_fragments) == len(sources)
    assert document.external_links == {source["url"] for source in sources}
    assert not document.resources


def test_research_digest_retains_quotation_and_link_without_executing_markup(tmp_path: Path):
    url = "https://example.org/library/(evening)?year=2025&part=2"
    quote = "试点记录：<script>未核实</script>"
    report = tmp_path / "简报.markdown"
    report.write_text(
        render_briefing("夜间开放", [{"title": "入馆记录", "url": url, "quote": quote}]),
        encoding="utf-8",
    )
    output = tmp_path / "分享" / "简报.html"
    _run_cli("导出网页报告", report, "--title", "开放 <试点>", "--out", output)
    html = output.read_text(encoding="utf-8")
    document = _ReportLinks()
    document.feed(html)

    assert "<title>开放 &lt;试点&gt;</title>" in html
    assert quote not in html and quote in "".join(document.text)
    assert len(document.citation_fragments) == 1
    assert document.fragments <= document.ids
    assert document.external_links == {url}


def test_markdown_export_cannot_overwrite_its_input(tmp_path: Path):
    report = tmp_path / "报告.md"
    original = "# 研究报告\n\n仍需保留的原稿。"
    report.write_text(original, encoding="utf-8")
    alias = tmp_path / "报告.html"
    alias.hardlink_to(report)

    result = _run_cli("导出网页报告", report, check=False)

    assert result.returncode != 0
    assert "不能覆盖" in result.stderr
    assert report.read_text(encoding="utf-8") == original
