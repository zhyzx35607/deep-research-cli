"""Exercise HTML export from saved projects and standalone Markdown reports."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import pytest

from deep_research.briefing import render_briefing

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
SECTIONS = {"research-question", "conclusions", "findings", "references"}


class _ReportLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.all_ids: list[str] = []
        self.fragments: set[str] = set()
        self.toc_fragments: set[str] = set()
        self.citation_fragments: set[str] = set()
        self.toc_titles: list[str] = []
        self.citations: list[tuple[str, str, str]] = []
        self.sources: dict[str, str] = {}
        self.source_sections: dict[str, str] = {}
        self.backlinks: list[tuple[str, str]] = []
        self.external_links: set[str] = set()
        self.resources: list[tuple[str, str]] = []
        self.executable_scripts: list[str] = []
        self.text: list[str] = []
        self._in_toc = False
        self._in_executable_script = False
        self._source = ""
        self._source_tag = ""
        self._sections: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.add(values["id"] or "")
            self.all_ids.append(values["id"] or "")
        if tag == "nav" and values.get("aria-label") in {"目录", "章节目录"}:
            self._in_toc = True
        if tag == "section":
            self._sections.append(values.get("id") or "")
        if tag in {"article", "li"} and (values.get("id") or "").startswith("source-"):
            self._source = values["id"] or ""
            self._source_tag = tag
            self.source_sections[self._source] = self._sections[-1] if self._sections else ""
        if tag == "script":
            self._in_executable_script = values.get("type") != "application/json"
        if tag == "a":
            self._link = values
            self._start = len(self.text)
        href = values.get("href") or ""
        if href.startswith("#"):
            fragment = href[1:]
            self.fragments.add(fragment)
            if self._in_toc:
                self.toc_fragments.add(fragment)
        elif href.startswith(("https://", "http://")):
            self.external_links.add(href)
        if tag in {"script", "img", "iframe", "link", "source"}:
            for attr in ("src", "href"):
                if values.get(attr):
                    self.resources.append((tag, values[attr] or ""))

    def handle_endtag(self, tag: str) -> None:
        if tag == "nav":
            self._in_toc = False
        if tag == self._source_tag:
            self._source = ""
            self._source_tag = ""
        if tag == "section":
            self._sections.pop()
        if tag == "script":
            self._in_executable_script = False
        if tag == "a":
            label = "".join(self.text[self._start :])
            href = self._link.get("href") or ""
            if not href.startswith("#"):
                return
            target = href[1:]
            classes = (self._link.get("class") or "").split()
            if self._in_toc:
                self.toc_titles.append(label)
            if "citation" in classes:
                self.citation_fragments.add(target)
                self.citations.append((label, target, self._link.get("id") or ""))
            if "backlink" in classes:
                self.backlinks.append((self._source, target))

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self._source:
            self.sources[self._source] = self.sources.get(self._source, "") + data
        if self._in_executable_script:
            self.executable_scripts.append(data)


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


def test_chinese_cli_exports_real_project_with_linked_contents_and_sources(tmp_path: Path):
    original = PROJECT.read_bytes()
    project = json.loads(original)
    project_path = tmp_path / "renewables-run.json"
    project_path.write_bytes(original)
    output = tmp_path / "renewables.html"
    result = _run_cli("导出网页报告", project_path, "--out", output)
    html = output.read_text(encoding="utf-8")

    document = _ReportLinks()
    document.feed(html)
    visible_text = "".join(document.text)
    source_ids = {f"source-{source['id']}" for source in project["sources"]}
    source_urls = {source["url"] for source in project["sources"]}
    source_titles = {source["title"] for source in project["sources"]}

    assert "已导出离线 HTML 研究报告" in result.stdout
    assert "缺少作者、发布日期" in result.stderr
    assert project_path.read_bytes() == original
    assert not document.resources  # The file needs no scripts, stylesheets, or other downloads.
    assert SECTIONS <= document.ids & document.toc_fragments
    assert document.fragments <= document.ids
    assert document.citation_fragments
    assert document.citation_fragments <= source_ids
    assert source_ids <= document.ids
    assert document.external_links == source_urls
    assert project["topic"] in visible_text
    assert all(title in visible_text for title in source_titles)
    assert len(document.citations) > len(source_ids)
    assert all(anchor for _, _, anchor in document.citations)
    assert len({anchor for _, _, anchor in document.citations}) == len(document.citations)
    assert len(document.backlinks) == len(document.citations)
    for _, target, anchor in document.citations:
        assert (target, anchor) in document.backlinks
    for source in project["sources"]:
        source_text = document.sources[f"source-{source['id']}"]
        assert source["title"] in source_text
        assert source["url"] in source_text
        assert "原始网址" in source_text


def test_chinese_cli_explains_when_project_has_no_sources(tmp_path: Path):
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    project["sources"] = []
    project_path = tmp_path / "无来源研究项目.json"
    output = tmp_path / "报告.html"
    project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    result = _run_cli("导出网页报告", project_path, "--out", output, check=False)

    assert result.returncode != 0
    assert "尚未保存来源" in result.stderr
    assert not output.exists()


def test_json_export_accepts_utf8_bom_without_changing_the_project(tmp_path: Path):
    original = b"\xef\xbb\xbf" + PROJECT.read_bytes()
    project_path = tmp_path / "带字节序标记的项目.json"
    project_path.write_bytes(original)

    _run_cli("report-html-export", project_path)

    output = project_path.with_suffix(".report.html")
    document = _ReportLinks()
    document.feed(output.read_text(encoding="utf-8"))

    assert project_path.read_bytes() == original
    assert json.loads(original)["topic"] in "".join(document.text)
    assert document.citations
    assert document.fragments <= document.ids
    assert not document.resources


@pytest.mark.parametrize(
    ("payload", "expected_error"),
    [
        pytest.param(None, "无法读取研究项目", id="missing-file"),
        pytest.param(b'{"topic": "\xff"}', "无法读取研究项目", id="invalid-utf8"),
        pytest.param(
            b'{\n  "sources": [\n}\n',
            "研究项目 JSON 格式无效",
            id="invalid-json",
        ),
    ],
)
def test_json_input_errors_are_actionable_and_preserve_existing_output(
    tmp_path: Path, payload: bytes | None, expected_error: str
):
    project_path = tmp_path / "无法读取的项目.json"
    if payload is not None:
        project_path.write_bytes(payload)
    output = tmp_path / "existing.html"
    original_output = b"existing offline export\n"
    output.write_bytes(original_output)

    result = _run_cli("导出网页报告", project_path, "--out", output, check=False)

    assert result.returncode != 0
    assert expected_error in result.stderr
    assert str(project_path) in result.stderr
    assert "Traceback" not in result.stderr
    assert not result.stdout
    assert output.read_bytes() == original_output
    if payload is None:
        assert not project_path.exists()
    else:
        assert project_path.read_bytes() == payload
    if expected_error == "研究项目 JSON 格式无效":
        assert "第 3 行，第 1 列" in result.stderr
    else:
        assert "UTF-8" in result.stderr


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


def test_markdown_sources_option_preserves_report_citations_and_saved_excerpts(tmp_path: Path):
    project = {
        "topic": "社区夜间开放",
        "sources": [
            {
                "id": "library-record",
                "title": "夜间入馆记录",
                "url": "https://example.org/library-record",
                "text": "闭馆时间延长后，晚间入馆人数增加。",
            },
            {
                "id": "city-notice",
                "title": "社区开放通知",
                "url": "https://example.org/city-notice",
                "text": "开放时段调整为每周五晚间。",
            },
            {
                "id": "unused-record",
                "title": "尚未引用的访谈记录",
                "url": "https://example.org/unused-record",
                "text": "访谈尚未纳入报告正文。",
            },
        ],
    }
    project_path = tmp_path / "来源项目.json"
    project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    report = tmp_path / "研究报告.md"
    report.write_text(
        "# 夜间开放研究\n\n## 研究发现\n\n晚间入馆增加[1]，开放时段见[2]；未登记来源[99]。\n\n"
        "## 参考文献\n\n项目来源编号沿用原报告。\n",
        encoding="utf-8",
    )
    output = tmp_path / "研究报告.html"

    result = _run_cli(
        "report-html-export", report, "--sources", project_path, "--out", output
    )
    document = _ReportLinks()
    document.feed(output.read_text(encoding="utf-8"))
    visible_text = "".join(document.text)

    assert "晚间入馆增加" in visible_text
    assert [target for _, target, _ in document.citations] == [
        "source-1",
        "source-2",
    ]
    assert document.source_sections == {
        "source-1": "cited-sources",
        "source-2": "cited-sources",
        "source-3": "uncited-sources",
    }
    assert "夜间入馆记录" in document.sources["source-1"]
    assert "闭馆时间延长后，晚间入馆人数增加。" in document.sources["source-1"]
    assert "社区开放通知" in document.sources["source-2"]
    assert "开放时段调整为每周五晚间。" in document.sources["source-2"]
    assert "访谈尚未纳入报告正文。" in document.sources["source-3"]
    assert "此来源未在所选章节中引用。" in document.sources["source-3"]
    assert document.external_links == {source["url"] for source in project["sources"]}
    assert set(document.backlinks) == {
        (target, anchor) for _, target, anchor in document.citations
    }
    assert "[99]（缺失来源：报告未提供对应条目）" in visible_text
    assert "已导出离线 HTML 研究报告" in result.stdout
    assert document.fragments <= document.ids


def test_markdown_sources_cli_preserves_rich_content_and_input_bytes(tmp_path: Path):
    project = {
        "sources": [
            {
                "id": "local-record",
                "title": "本地记录",
                "url": "https://example.org/local-record",
                "text": "已保存的本地证据。",
            }
        ]
    }
    project_path = tmp_path / "来源.json"
    project_path.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    code = "## 代码内标题[1]\n| 不应成表 | [1] |\n| --- | --- |\n<script>代码示例</script>"
    raw_html = '<img src="https://example.org/probe.png" onerror="window.offlineProbe = true">'
    raw_html += "</script><script>window.offlineProbe = true</script>"
    markdown = (
        "# 富文本报告\n\n## 结果\n\n"
        "| 指标 | 数值 | 来源 |\n| :--- | ---: | :---: |\n"
        "| **夜间开放** | `a|b` | [1] |\n\n"
        "- 复核清单\n- 保留本地摘录\n\n"
        "1. 核对数据\n2. 保存记录\n\n"
        f"```markdown\n{code}\n```\n\n{raw_html}\n"
    )
    report = tmp_path / "富文本报告.md"
    report.write_bytes(markdown.replace("\n", "\r\n").encode("utf-8"))
    original_project, original_report = project_path.read_bytes(), report.read_bytes()
    output = tmp_path / "富文本报告.html"

    _run_cli("report-html-export", report, "--sources", project_path, "--out", output)
    html = output.read_text(encoding="utf-8")
    document = _ReportLinks()
    document.feed(html)

    assert project_path.read_bytes() == original_project
    assert report.read_bytes() == original_report
    assert html.count("<table>") == 1
    for heading, alignment in (("指标", "left"), ("数值", "right"), ("来源", "center")):
        assert f'<th style="text-align: {alignment}">{heading}</th>' in html
    assert '<td style="text-align: left"><strong>夜间开放</strong></td>' in html
    assert '<td style="text-align: right"><code>a|b</code></td>' in html
    assert "<ul><li>复核清单</li><li>保留本地摘录</li></ul>" in html
    assert "<ol><li>核对数据</li><li>保存记录</li></ol>" in html
    assert f"<pre><code>{escape(code)}</code></pre>" in html
    assert escape(raw_html, quote=False) in html
    assert raw_html in "".join(document.text)
    assert "window.offlineProbe" not in "".join(document.executable_scripts)
    assert not document.resources
    assert [target for _, target, _ in document.citations] == ["source-1"]
    assert document.fragments <= document.ids


def test_desensitized_chinese_sample_preserves_links_content_and_inputs(tmp_path: Path):
    samples = ROOT / "examples" / "offline_html" / "samples"
    report = samples / "report-zh.md"
    project = samples / "project-zh.json"
    original_inputs = {path: path.read_bytes() for path in (report, project)}
    output = tmp_path / "脱敏报告.html"

    result = _run_cli("report-html-export", report, "--sources", project, "--out", output)
    html = output.read_text(encoding="utf-8")
    document = _ReportLinks()
    document.feed(html)
    visible_text = "".join(document.text)

    assert "已导出离线 HTML 研究报告" in result.stdout
    assert "缺少标题、作者、发布日期、网址" in result.stderr
    assert all(path.read_bytes() == content for path, content in original_inputs.items())
    assert list(tmp_path.iterdir()) == [output]
    assert "社区图书馆夜间开放观察（脱敏示例）" in visible_text
    assert "四个周五共记录 186 人次。" in visible_text
    assert {"研究问题", "观察结果", "待补证据", "复核摘录"} <= set(document.toc_titles)
    assert html.count("<table>") == 1
    assert 'label = "晚间观察 <试点> & 记录"' in visible_text
    assert '<script>window.offlineSample = true;</script>' in visible_text
    assert "window.offlineSample" not in "".join(document.executable_scripts)
    assert not document.resources
    assert "[9]（缺失来源：报告未提供对应条目）" in visible_text
    assert "未保存原文链接。" in document.sources["source-2"]
    assert "此来源未保存正文摘录。" in document.sources["source-2"]
    assert document.external_links == {"https://example.org/offline-html/library-hours"}
    assert document.fragments <= document.ids
    assert len(document.all_ids) == len(document.ids)
    assert [target for _, target, _ in document.citations] == ["source-1"] * 7 + ["source-2"]
    assert len(document.backlinks) == len(document.citations)
    assert set(document.backlinks) == {
        (target, anchor) for _, target, anchor in document.citations
    }


def test_markdown_sources_preserves_reference_notes_and_unmapped_entries(tmp_path: Path):
    project = {
        "sources": [
            {
                "id": "library-record",
                "title": "项目保存的入馆记录",
                "url": "https://example.org/library-record",
                "text": "项目中保存的晚间入馆证据。",
            },
            {
                "id": "city-notice",
                "title": "项目保存的开放通知",
                "url": "https://example.org/city-notice",
                "text": "项目中保存的开放时段证据。",
            },
        ]
    }
    project_path = tmp_path / "来源项目.json"
    project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    report = tmp_path / "研究报告.md"
    unmapped_url = "https://example.org/unmapped-interview"
    code = "[1]. [代码示例](<https://example.org/code-only>)"
    report.write_text(
        "# 夜间开放研究\n\n## 研究发现\n\n"
        "入馆记录[1]，通知说明[2](#source-city-notice)，再次核对[1]；未登记来源[9]。\n\n"
        "## 参考文献\n\n参考条目以外的**整理说明**，保留 `原始编号`。\n\n"
        '<a id="source-library-record"></a>\n'
        "[1]. [Markdown 中的旧版书目](<https://example.org/outdated-record>)。\n\n"
        "条目补注：该记录的采集日期仍需复核。\n\n"
        f"[9]. [未收录在项目中的访谈](<{unmapped_url}>)。\n\n"
        "- 待核验来源仅有纸本记录。\n\n"
        "### 补充说明\n\n> 原始访谈并非完整代表社区意见。\n\n"
        f"```markdown\n{code}\n```\n\n"
        "## 后续工作\n\n完成回访。\n",
        encoding="utf-8",
    )
    original_project, original_report = project_path.read_bytes(), report.read_bytes()
    output = tmp_path / "研究报告.html"

    _run_cli("report-html-export", report, "--sources", project_path, "--out", output)
    html = output.read_text(encoding="utf-8")
    document = _ReportLinks()
    document.feed(html)

    assert project_path.read_bytes() == original_project
    assert report.read_bytes() == original_report
    assert "<strong>整理说明</strong>，保留 <code>原始编号</code>。" in html
    assert "<p>条目补注：该记录的采集日期仍需复核。</p>" in html
    assert "<ul><li>待核验来源仅有纸本记录。</li></ul>" in html
    assert "<h3>补充说明</h3>" in html
    assert "<blockquote><p>原始访谈并非完整代表社区意见。</p></blockquote>" in html
    assert f"<pre><code>{escape(code)}</code></pre>" in html
    assert f'href="{unmapped_url}"' in html
    assert "未收录在项目中的访谈" in "".join(document.text)
    assert "<p>完成回访。</p>" in html
    assert document.toc_titles.count("参考文献") == 1
    assert [label for label, _, _ in document.citations] == ["[1]", "[2]", "[1]"]
    assert [target for _, target, _ in document.citations] == [
        "source-1",
        "source-2",
        "source-1",
    ]
    assert set(document.sources) == {"source-1", "source-2"}
    for number, source in enumerate(project["sources"], 1):
        assert source["title"] in document.sources[f"source-{number}"]
        assert source["url"] in document.sources[f"source-{number}"]
        assert source["text"] in document.sources[f"source-{number}"]
    assert "Markdown 中的旧版书目" not in document.sources["source-1"]
    assert '<span class="missing-citation">[9]（缺失来源：报告未提供对应条目）</span>' in html
    assert len(document.backlinks) == len(document.citations) == 3
    assert set(document.backlinks) == {
        (target, anchor) for _, target, anchor in document.citations
    }
    assert len(document.all_ids) == len(document.ids)
    assert document.fragments <= document.ids
    assert not document.resources


def test_markdown_without_citations_keeps_all_sources_in_uncited_section(tmp_path: Path):
    project_path = tmp_path / "来源.json"
    project_path.write_bytes(PROJECT.read_bytes())
    report = tmp_path / "无引用报告.md"
    report.write_text("# 无引用报告\n\n## 研究方法\n\n本稿尚未建立来源引用。\n", encoding="utf-8")
    output = tmp_path / "无引用报告.html"

    _run_cli("report-html-export", report, "--sources", project_path, "--out", output)
    document = _ReportLinks()
    document.feed(output.read_text(encoding="utf-8"))

    assert document.sources
    assert set(document.source_sections) == set(document.sources)
    assert set(document.source_sections.values()) == {"uncited-sources"}
    assert "cited-sources" not in document.ids
    assert not document.citations
    assert not document.backlinks
    assert all("此来源未在所选章节中引用。" in text for text in document.sources.values())
    assert document.fragments <= document.ids


def test_markdown_sources_option_warns_when_source_has_no_saved_excerpt(tmp_path: Path):
    project = {
        "sources": [
            {
                "id": "no-excerpt",
                "title": "尚无摘录的来源",
                "url": "https://example.org/no-excerpt",
            }
        ]
    }
    project_path = tmp_path / "来源.json"
    project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    report = tmp_path / "报告.md"
    report.write_text("# 报告\n\n## 正文\n\n引文[1]。\n", encoding="utf-8")
    output = tmp_path / "报告.html"

    result = _run_cli(
        "report-html-export", report, "--sources", project_path, "--out", output
    )

    assert "尚无摘录的来源 未保存本地摘录" in result.stderr
    assert "此来源未保存正文摘录。" in output.read_text(encoding="utf-8")


def _export_markdown(report: Path, tmp_path: Path) -> _ReportLinks:
    output = tmp_path / "报告.html"
    _run_cli("report-html-export", report, "--out", output)
    document = _ReportLinks()
    document.feed(output.read_text(encoding="utf-8"))
    assert document.fragments <= document.ids
    return document


def test_markdown_literature_review_links_every_citation_and_back(tmp_path: Path):
    document = _export_markdown(ROOT / "examples/literature_review/review.md", tmp_path)
    liu, zhang = "@liu2024shadeexposure", "@zhang2023shadeequity"
    titles = {liu: "街道树荫与行人热暴露", zhang: "城市树冠覆盖与社区热暴露"}
    labels = [label for label, _, _ in document.citations]
    assert labels == [liu, liu, liu, zhang, zhang, liu, zhang]
    assert len(document.citation_fragments) == 2
    assert len({anchor for _, _, anchor in document.citations}) == 7
    assert len(document.backlinks) == 7
    for label, target, anchor in document.citations:
        assert titles[label] in document.sources[target]
        assert (target, anchor) in document.backlinks


def test_markdown_source_anchors_take_priority_over_aliases(tmp_path: Path):
    report = tmp_path / "报告.md"
    report.write_text(
        "# 报告\n\n## 正文\n\n甲[1](#source-a)，乙[2](#source-source-a)。\n\n"
        "## 参考文献\n\n按引用顺序排列。\n\n"
        '<a id="source-a"></a>\n[1]. [甲文](<https://example.org/a>)\n'
        '<a id="source-source-a"></a>\n[2]. [乙文](<https://example.org/b>)\n\n'
        "## 附录\n\n附录内容。",
        encoding="utf-8",
    )
    document = _export_markdown(report, tmp_path)
    assert [label for label, _, _ in document.citations] == ["[1]", "[2]"]
    for (_, target, _), title in zip(document.citations, ["甲文", "乙文"], strict=True):
        assert title in document.sources[target]
    assert document.toc_titles == ["正文", "参考文献", "附录"]
    assert "按引用顺序排列。" in document.text


def test_markdown_retains_reference_metadata_and_marks_missing_sources(tmp_path: Path):
    url = "https://example.org/archive/(night)?year=2025&part=2"
    report = tmp_path / "夜间开放.md"
    report.write_text(
        "# 夜间开放研究\n\n## 调研说明\n\n### 现场记录\n\n"
        "首次记录[1](#source-night-log)，再次核对[1]；未保存[9]、[1](#source-missing)、"
        "[1](#ref-unknown)、[#missing]、[@unknown](#ref-absent)与[未知来源](#source-unknown)。\n\n"
        "## 参考文献\n\n"
        '<a id="source-night-log"></a>\n'
        f"[1]. 林青（2025）。[夜间入馆记录](<{url}>)。城市档案馆，2025-02-18。\n\n"
        "## 后续工作\n\n仍需核验。\n",
        encoding="utf-8",
    )
    original = report.read_bytes()

    document = _export_markdown(report, tmp_path)
    html = (tmp_path / "报告.html").read_text(encoding="utf-8")
    visible_text = "".join(document.text)

    assert report.read_bytes() == original
    assert document.toc_titles == ["调研说明", "参考文献", "后续工作"]
    assert "<h3>现场记录</h3>" in html
    assert "仍需核验。" in visible_text
    assert [label for label, _, _ in document.citations] == ["[1]", "[1]"]
    assert len({anchor for _, _, anchor in document.citations}) == 2
    assert len(document.backlinks) == 2
    for _, target, anchor in document.citations:
        assert (target, anchor) in document.backlinks
        assert "夜间入馆记录" in document.sources[target]
        assert "林青（2025）" in document.sources[target]
        assert "城市档案馆，2025-02-18" in document.sources[target]
        assert url in document.sources[target]
    assert document.external_links == {url}
    for label in ("[9]", "1", "[#missing]", "@unknown", "未知来源"):
        assert f"{label}（缺失来源：报告未提供对应条目）" in visible_text
        assert f'<span class="missing-citation">{label}' in html
    assert "不代表来源真实性或报告结论已获认证" in visible_text


def test_explicit_heading_id_does_not_collide_with_citation_anchor(tmp_path: Path):
    report = tmp_path / "显式章节锚点.md"
    report.write_text(
        "# 研究报告\n\n<a id=\"cite-1-1\"></a>\n## 正文\n\n证据[1]。\n\n"
        "## 参考文献\n\n[1]. [中文来源](<https://example.org/source>)。\n",
        encoding="utf-8",
    )

    document = _export_markdown(report, tmp_path)

    assert len(document.all_ids) == len(document.ids)
    assert "cite-1-1" in document.ids
    assert len(document.citations) == 1
    _, target, citation_id = document.citations[0]
    assert citation_id != "cite-1-1"
    assert target == "source-1"
    assert (target, citation_id) in document.backlinks


def test_research_digest_retains_quotation_and_link_without_executing_markup(tmp_path: Path):
    url = "https://example.org/library/(evening)?year=2025&part=2"
    quote = "试点记录：<script>window.offlineReportProbe = true</script>"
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
    assert "window.offlineReportProbe" not in "".join(document.executable_scripts)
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
