"""精简验证 report-site 的真实导出结果可离线阅读并保留来源回跳。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
SOURCE_URLS = {
    "https://www.iea.org/reports/renewables-2024",
    "https://www.irena.org/Publications/2024/Mar/Renewable-capacity-statistics-2024",
    "https://www.cop28.com/en/global-renewables-and-energy-efficiency-pledge",
}


class _SiteDocument(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.fragments: set[str] = set()
        self.external_links: set[str] = set()
        self.resources: list[tuple[str, str]] = []
        self.citations: list[tuple[str, str]] = []
        self.backlinks: list[str] = []
        self.source_cards: set[str] = set()
        self.text: list[str] = []
        self.search_index_json = ""
        self._hidden_text = False
        self._in_search_index = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        element_id = values.get("id") or ""
        classes = set((values.get("class") or "").split())
        href = values.get("href") or ""
        if tag in {"script", "style"}:
            self._hidden_text = True
            self._in_search_index = element_id == "search-index"
        if element_id:
            self.ids.add(element_id)
        if href.startswith("#"):
            self.fragments.add(href[1:])
        elif href.startswith(("https://", "http://")):
            self.external_links.add(href)
        if tag in {"script", "img", "iframe", "link", "source"}:
            for attr in ("src", "href"):
                if values.get(attr):
                    self.resources.append((tag, values[attr] or ""))
        if "citation" in classes:
            self.citations.append((element_id, href))
        if "backlink" in classes:
            self.backlinks.append(href.removeprefix("#"))
        if "source-card" in classes and element_id:
            self.source_cards.add(element_id)

    def handle_data(self, data: str) -> None:
        if self._in_search_index:
            self.search_index_json += data
        if not self._hidden_text:
            self.text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self._hidden_text = False
            self._in_search_index = False


def _run_cli(*args: str | Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        item for item in (source_path, env.get("PYTHONPATH", "")) if item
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


def _read_site(path: Path) -> tuple[str, _SiteDocument]:
    html = path.read_text(encoding="utf-8")
    document = _SiteDocument()
    document.feed(html)
    return html, document


def _assert_offline_and_linked(document: _SiteDocument) -> None:
    assert not document.resources
    assert document.external_links == SOURCE_URLS
    assert document.fragments <= document.ids
    assert document.source_cards == {"source-1", "source-2", "source-3"}
    assert document.citations
    citation_ids = {element_id for element_id, _ in document.citations}
    assert len(citation_ids) == len(document.citations)
    assert all(href.removeprefix("#") in document.source_cards for _, href in document.citations)
    assert set(document.backlinks) == citation_ids


def test_real_research_run_exports_self_contained_site_with_source_quotes_and_returns():
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        output = Path(directory) / "renewables.html"
        result = _run_cli("report-site", PROJECT, "--out", output)
        html, document = _read_site(output)

    assert "已导出离线阅读网页" in result.stdout
    assert 'id="search-input"' in html
    assert 'id="search-results"' in html
    assert 'id="toc"' in html
    assert 'id="report-content"' in html
    assert "全文搜索" in html
    assert "已保存的本地摘录" in "".join(document.text)
    assert "Global renewable capacity additions reached almost 510 gigawatts in 2023" in "".join(
        document.text
    )
    assert "查看联网原文（需要网络）" in "".join(document.text)
    _assert_offline_and_linked(document)
    indexed_sources = {
        item["id"]: item for item in json.loads(document.search_index_json) if item["kind"] == "source"
    }
    for number, source in enumerate(json.loads(PROJECT.read_text(encoding="utf-8"))["sources"], 1):
        indexed = indexed_sources[f"source-{number}"]
        assert indexed["title"] == f"[{number}] {source['title']}"
        assert source["url"] in indexed["text"]
        assert source["text"] in indexed["text"]


def test_missing_source_excerpt_has_a_visible_notice_and_excerpt_is_not_searchable():
    run = json.loads(PROJECT.read_text(encoding="utf-8"))
    run["sources"][1]["text"] = ""
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        project = Path(directory) / "研究项目.json"
        output = Path(directory) / "研究报告.html"
        project.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
        _run_cli("report-site", project, "--report", ROOT / "examples/offline_report_site/report.md", "--out", output)
        _, document = _read_site(output)

    visible_text = "".join(document.text)
    assert "此来源未保存正文摘录。原文链接需要联网访问。" in visible_text
    indexed_sources = {
        item["id"]: item for item in json.loads(document.search_index_json) if item["kind"] == "source"
    }
    assert "473 gigawatts" not in indexed_sources["source-2"]["text"]
    _assert_offline_and_linked(document)


def test_chinese_report_section_filter_keeps_original_citation_number_and_escapes_html():
    report = """# 可再生能源研究

## 摘要
摘要独有词语。

## 分析
2023 年太阳能新增装机持续增长，中文搜索短语能离线检索。[2](#source-irena-statistics-2024)
危险样例：<img src=x onerror=alert(1)>，</script><script>网页转义</script>。

## 结论
结论独有词语。
"""
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        report_path = Path(directory) / "研究报告.md"
        output = Path(directory) / "研究报告.html"
        report_path.write_text(report, encoding="utf-8")
        _run_cli(
            "report-site",
            PROJECT,
            "--report",
            report_path,
            "--out",
            output,
            "--section",
            "分析",
            "--title",
            "离线测试报告",
        )
        html, document = _read_site(output)

    visible_text = "".join(document.text)
    assert "离线测试报告" in visible_text
    assert "中文搜索短语能离线检索" in visible_text
    assert "摘要独有词语" not in html
    assert "结论独有词语" not in html
    assert "&lt;img" in html
    assert "&lt;script&gt;网页转义&lt;/script&gt;" in html
    assert not any(tag == "img" for tag, _ in document.resources)
    index = json.loads(document.search_index_json)
    assert any("中文搜索短语能离线检索" in item["text"] for item in index)
    assert all("摘要独有词语" not in item["text"] for item in index)
    assert "分析" in html
    _assert_offline_and_linked(document)
    assert {href for _, href in document.citations} == {"#source-2"}
    assert any("[2]" in part for part in document.text)


def test_markdown_report_tables_render_cells_with_safe_inline_content():
    report = """# 表格报告

## 指标
| Metric | Estimate | Source |
| :--- | ---: | :---: |
| **Solar** | `a|b` | [2](#source-irena-statistics-2024) |
| Storage | <img src=x onerror=alert(1)> | [unsafe](javascript:alert(1)) |

```markdown
| Not a table | Still code |
| --- | --- |
```
"""
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        project = Path(directory) / "研究项目.json"
        report_path = Path(directory) / "表格报告.md"
        output = Path(directory) / "表格报告.html"
        project.write_bytes(PROJECT.read_bytes())
        report_path.write_text(report, encoding="utf-8")
        _run_cli("report-site", project, "--report", report_path, "--out", output)
        html, document = _read_site(output)

    assert html.count("<table>") == 1
    assert '<th style="text-align: left">Metric</th>' in html
    assert '<th style="text-align: right">Estimate</th>' in html
    assert '<th style="text-align: center">Source</th>' in html
    assert "<code>a|b</code>" in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert '<img src="x"' not in html
    assert 'href="javascript:' not in html
    assert "Not a table" in html
    assert {href for _, href in document.citations} == {"#source-2"}


def test_markdown_tables_preserve_escaped_pipes_code_spans_and_adjacent_fences():
    report = r"""# 表格边界报告

## 指标
| Scenario | Value |
| --- | --- |
| escaped | left\|right |
| terminal | value\|
| even\\| split |
| odd\\\|pipe | kept |
| code | `single|pipe[1]` |
| code-run | ``double|pipe[2]`` |
```markdown|example
| Fenced | [1] |
| --- | --- |
```
~~~text|example
| Tilde | [3] |
| --- | --- |
~~~
| Final | Value |
| --- | --- |
| after | normal |
"""
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        project = Path(directory) / "研究项目.json"
        report_path = Path(directory) / "表格边界报告.md"
        output = Path(directory) / "表格边界报告.html"
        project.write_bytes(PROJECT.read_bytes())
        report_path.write_text(report, encoding="utf-8")
        _run_cli("report-site", project, "--report", report_path, "--out", output)
        html, document = _read_site(output)

    assert html.count("<table>") == 2
    assert '<td style="text-align: left">left|right</td>' in html
    assert '<td style="text-align: left">value|</td>' in html
    assert r'<td style="text-align: left">even\\</td>' in html
    assert '<td style="text-align: left">split</td>' in html
    assert r'<td style="text-align: left">odd\\|pipe</td>' in html
    assert '<td style="text-align: left">kept</td>' in html
    assert "<code>single|pipe[1]</code>" in html
    assert "<code>double|pipe[2]</code>" in html
    assert "<pre><code>| Fenced | [1] |\n| --- | --- |</code></pre>" in html
    assert "<pre><code>| Tilde | [3] |\n| --- | --- |</code></pre>" in html
    assert '<td style="text-align: left">normal</td>' in html
    assert not document.citations


def test_report_section_anchors_do_not_collide_with_source_group_ids():
    source_group_ids = (
        "cited-sources",
        "cited-sources-heading",
        "uncited-sources",
        "uncited-sources-heading",
    )
    report = "# 来源分区锚点报告\n" + "".join(
        f'\n<a id="{anchor}"></a>\n## {anchor}\n\n[跳转](#{anchor})\n'
        for anchor in source_group_ids
    )
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        project = Path(directory) / "研究项目.json"
        report_path = Path(directory) / "来源分区锚点报告.md"
        output = Path(directory) / "来源分区锚点报告.html"
        project.write_bytes(PROJECT.read_bytes())
        report_path.write_text(report, encoding="utf-8")
        _run_cli("report-site", project, "--report", report_path, "--out", output)
        html, document = _read_site(output)

    for anchor in source_group_ids:
        assert f"{anchor}-2" in document.ids
        assert f'href="#{anchor}-2"' in html
        assert html.count(f'id="{anchor}"') <= 1
    assert document.fragments <= document.ids


def test_saved_markdown_export_retains_citations_when_source_anchors_collide():
    run = json.loads(PROJECT.read_text(encoding="utf-8"))
    run["sources"][0]["id"] = "renewables_key"
    run["sources"][1]["id"] = "renewables-key"
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        project = Path(directory) / "研究项目.json"
        report = Path(directory) / "研究报告.md"
        output = Path(directory) / "研究报告.html"
        project.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
        _run_cli("report-export", project, "--format", "markdown", "--out", report)
        markdown = report.read_text(encoding="utf-8")
        assert "[2](#source-renewables-key-2)" in markdown
        report.write_text(
            markdown.replace("[2](#source-renewables-key-2)", "[统计来源](#source-renewables-key-2)"),
            encoding="utf-8",
        )
        _run_cli("report-site", project, "--report", report, "--out", output)
        _, document = _read_site(output)

    _assert_offline_and_linked(document)
    assert {href for _, href in document.citations} == {"#source-1", "#source-2", "#source-3"}


def test_unknown_section_reports_chinese_error_without_creating_a_misleading_export():
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        output = Path(directory) / "invalid.html"
        help_result = _run_cli("report-site", "--help")
        assert "将已有研究报告与保存的来源导出为单个 HTML" in help_result.stdout
        assert "位置参数：" in help_result.stdout
        assert "章节标题" in help_result.stdout
        result = _run_cli(
            "report-site", PROJECT, "--out", output, "--section", "不存在的章节", check=False
        )
        assert result.returncode != 0
        assert "章节" in result.stderr
        assert "不存在的章节" in result.stderr
        assert not output.exists()


@pytest.mark.parametrize("output_kind", ["project", "report"])
def test_export_refuses_to_overwrite_project_or_markdown_inputs(output_kind: str):
    with TemporaryDirectory(prefix=".report-site-test-", dir=ROOT) as directory:
        project = Path(directory) / "研究项目.json"
        report = Path(directory) / "研究报告.md"
        project.write_bytes(PROJECT.read_bytes())
        report.write_text("# 研究报告\n\n保留原稿。\n", encoding="utf-8")
        original_project = project.read_bytes()
        original_report = report.read_bytes()
        output = project if output_kind == "project" else report

        result = _run_cli(
            "report-site",
            project,
            "--report",
            report,
            "--out",
            output,
            check=False,
        )
        assert result.returncode != 0
        assert "不能覆盖" in result.stderr
        assert project.read_bytes() == original_project
        assert report.read_bytes() == original_report
