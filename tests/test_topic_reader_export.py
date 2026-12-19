"""Exercise a topic reader built from independent, saved Markdown reports."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import pytest

from deep_research.topic_reader import export_topic_reader

ROOT = Path(__file__).resolve().parents[1]
VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}


@dataclass
class _Element:
    tag: str
    attrs: dict[str, str | None]
    parents: tuple[_Element, ...]
    text: list[str] = field(default_factory=list)

    @property
    def content(self) -> str:
        return "".join(self.text).strip()


class _ReaderDocument(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.elements: list[_Element] = []
        self._stack: list[_Element] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = _Element(tag, dict(attrs), tuple(self._stack))
        self.elements.append(element)
        if tag not in VOID_TAGS:
            self._stack.append(element)

    def handle_endtag(self, tag: str) -> None:
        for position in range(len(self._stack) - 1, -1, -1):
            if self._stack[position].tag == tag:
                del self._stack[position:]
                break

    def handle_data(self, data: str) -> None:
        for element in self._stack:
            element.text.append(data)

    @property
    def links(self) -> list[_Element]:
        return [element for element in self.elements if element.tag == "a"]

    @property
    def targets(self) -> dict[str, _Element]:
        return {
            element.attrs["id"]: element for element in self.elements if element.attrs.get("id")
        }

    @property
    def toc_links(self) -> list[_Element]:
        return [link for link in self.links if any(parent.tag == "nav" for parent in link.parents)]


def _run_cli(*args: str | Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if item
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def _reports(tmp_path: Path) -> tuple[Path, Path]:
    reports = []
    for label, url in (("甲", "first"), ("乙", "second")):
        report = tmp_path / label / "报告.md"
        report.parent.mkdir()
        report.write_text(
            f"# {label}报告\n\n## 共同章节\n\n{label}独有正文[1](#source-shared)。\n\n"
            f"## 共同章节\n\n{label}补充正文[1]。\n\n## 参考文献\n\n"
            '<a id="source-shared"></a>\n'
            f"[1]. [{label}来源](<https://example.org/{url}?year=2026&part=1>)；"
            f"作者：{label}资料组；发布日期：2026-04-01。\n",
            encoding="utf-8",
        )
        reports.append(report)
    return reports[0], reports[1]


def _assert_link_targets_are_unique_and_resolved(document: _ReaderDocument) -> None:
    identifiers = [element.attrs["id"] for element in document.elements if element.attrs.get("id")]
    fragments = [
        link.attrs["href"][1:]
        for link in document.links
        if (link.attrs.get("href") or "").startswith("#")
    ]
    assert identifiers
    assert len(identifiers) == len(set(identifiers))
    assert fragments
    assert all(fragment in document.targets for fragment in fragments)


def test_cli_preserves_report_order_and_scopes_repeated_headings_and_citations(tmp_path: Path):
    first, second = _reports(tmp_path)
    originals = {report: report.read_bytes() for report in (first, second)}
    output = tmp_path / "分享" / "专题.html"

    result = _run_cli(
        "topic-reader-export", second, first, "--title", "社区服务专题", "--out", output
    )
    document = _ReaderDocument(output.read_text(encoding="utf-8"))

    assert str(output) in result.stdout
    assert any(
        element.tag == "h1" and element.content == "社区服务专题" for element in document.elements
    )
    toc_titles = [link.content for link in document.toc_links]
    assert toc_titles.index("乙报告") < toc_titles.index("甲报告")
    repeated_headings = [link for link in document.toc_links if link.content == "共同章节"]
    assert len(repeated_headings) == 4
    assert len({link.attrs["href"] for link in repeated_headings}) == 4
    body = next(element for element in document.elements if element.tag == "body").content
    assert body.index("乙独有正文") < body.index("甲独有正文")
    _assert_link_targets_are_unique_and_resolved(document)

    citations = [
        link for link in document.links if "citation" in (link.attrs.get("class") or "").split()
    ]
    assert len(citations) == 4
    targets_by_report = {}
    for label, url in (("甲", "first"), ("乙", "second")):
        report_citations = [
            link
            for link in citations
            if any(
                parent.tag == "p"
                and any(f"{label}{marker}" in parent.content for marker in ("独有正文", "补充正文"))
                for parent in link.parents
            )
        ]
        assert len(report_citations) == 2
        assert {link.attrs["href"] for link in report_citations} == {
            report_citations[0].attrs["href"]
        }
        citation = report_citations[0]
        assert citation.content == "[1]"
        source_id = citation.attrs["href"][1:]
        targets_by_report[label] = source_id
        source = document.targets[source_id]
        source_links = [
            link.attrs.get("href")
            for link in document.links
            if any(parent is source for parent in link.parents)
        ]
        assert f"https://example.org/{url}?year=2026&part=1" in source_links
        assert f"{label}来源" in source.content
    assert targets_by_report["甲"] != targets_by_report["乙"]
    assert all(report.read_bytes() == original for report, original in originals.items())


def test_api_accepts_real_saved_markdown_reports_and_returns_output_path(tmp_path: Path):
    originals = (
        ROOT / "examples" / "html_export" / "report.md",
        ROOT / "examples" / "report_comparison" / "new.md",
    )
    reports = []
    for number, original in enumerate(originals):
        report = tmp_path / f"报告{number}.md"
        report.write_bytes(original.read_bytes())
        reports.append(report)
    output = tmp_path / "真实报告专题.html"

    exported = export_topic_reader(reports, output, title="夜间开放专题")
    document = _ReaderDocument(output.read_text(encoding="utf-8"))

    assert exported == output
    external_links = {link.attrs.get("href") for link in document.links}
    assert {
        "https://example.org/library/hours",
        "https://example.org/library/visits",
        "https://example.org/library/transit-last-service",
        "https://example.org/library/night-visit-summary",
        "https://example.org/library/evening-staffing-note",
    } <= external_links
    body = next(element for element in document.elements if element.tag == "body").content
    assert all(
        text in body
        for text in (
            "整理单位：示例社区阅读服务组（化名）",
            "本报告中的机构、统计和网址均为演示资料，不对应真实调查，也未经真实性认证。",
            "社区图书馆延长开放后，首月有多少人次在晚间入馆？",
            "试点期间，图书馆每周五的闭馆时间从 19 时延至 21 时，少儿阅览室仍于 19 时关闭。",
            "首月四个周五，19 时后入馆人次分别为 42、48、45、51。",
            "晚间读者满意度调查尚未附来源，相关结论暂缓采用。",
            "统计按人次计算，无法据此判断有多少位不同的读者到访。",
            "西侧线路 20:40 收车，建议继续核对闭馆后的返程选择。",
            "新一轮人工复核补录了两次团体到访，因此高于初稿记录的 42 人。",
            "试点期间，前台与巡查岗位均由两人轮值；闭馆前完成一次读者提醒和场地巡查。",
        )
    )
    toc_titles = [link.content for link in document.toc_links]
    assert {"研究问题", "证据与发现", "开放时段", "入馆记录", "末班接驳"} <= set(toc_titles)
    _assert_link_targets_are_unique_and_resolved(document)
    assert all(
        report.read_bytes() == original.read_bytes() for report, original in zip(reports, originals)
    )


def test_api_keeps_repeated_input_paths_as_independent_report_occurrences(tmp_path: Path):
    report, _ = _reports(tmp_path)
    original = report.read_bytes()
    output = tmp_path / "重复输入专题.html"

    export_topic_reader([report, report], output, title="同一报告的两次收录")
    document = _ReaderDocument(output.read_text(encoding="utf-8"))

    reports = [link for link in document.toc_links if link.content == "甲报告"]
    assert len(reports) == 2
    assert len({link.attrs["href"] for link in reports}) == 2
    body = next(element for element in document.elements if element.tag == "body").content
    assert body.count("甲独有正文") == 2
    assert body.count("甲补充正文") == 2
    citations = [
        link for link in document.links if "citation" in (link.attrs.get("class") or "").split()
    ]
    assert len(citations) == 4
    source_targets = [link.attrs["href"][1:] for link in citations]
    assert len(set(source_targets)) == 2
    assert all(source_targets.count(target) == 2 for target in source_targets)
    assert all("甲来源" in document.targets[target].content for target in source_targets)
    _assert_link_targets_are_unique_and_resolved(document)
    assert report.read_bytes() == original


def test_reader_escapes_title_report_markup_and_unsafe_links_without_remote_resources(
    tmp_path: Path,
):
    report = tmp_path / "不可信报告.md"
    payload = "window.topicReaderProbe = true"
    report.write_text(
        "# 原稿 <标题>\n\n## 证据\n\n"
        f"<script>{payload}</script>\n\n"
        '<img src="https://example.org/tracker" onerror="alert(1)">\n\n'
        "[危险链接](javascript:alert(1))。\n\n"
        "> 保留的引文 <em>原样文字</em>。\n",
        encoding="utf-8",
    )
    original = report.read_bytes()
    title = '专题 <img src=x onerror=alert(2)> & "合集"'
    output = tmp_path / "安全专题.html"

    export_topic_reader([report], output, title=title)
    html = output.read_text(encoding="utf-8")
    document = _ReaderDocument(html)

    assert any(element.tag == "title" and element.content == title for element in document.elements)
    assert any(element.tag == "h1" and element.content == title for element in document.elements)
    assert "&lt;script&gt;" in html
    assert "&lt;img" in html
    assert not any(
        element.tag in {"img", "iframe", "object", "embed"} for element in document.elements
    )
    assert not any(
        attribute.lower().startswith("on")
        for element in document.elements
        for attribute in element.attrs
    )
    assert not any(
        payload in element.content for element in document.elements if element.tag == "script"
    )
    assert not any(
        (link.attrs.get("href") or "").lower().startswith("javascript:") for link in document.links
    )
    assert not any(
        element.attrs.get(attribute)
        for element in document.elements
        if element.tag in {"script", "link", "source", "audio", "video"}
        for attribute in ("src", "href")
    )
    assert any(
        "保留的引文" in element.content
        for element in document.elements
        if element.tag == "blockquote"
    )
    assert report.read_bytes() == original


@pytest.mark.parametrize("alias_kind", ["same-path", "relative-path", "symlink", "hardlink"])
def test_api_and_cli_refuse_to_overwrite_any_input_report(tmp_path: Path, alias_kind: str):
    first, second = _reports(tmp_path)
    originals = {report: report.read_bytes() for report in (first, second)}
    output = tmp_path / "专题.html"
    if alias_kind == "same-path":
        output = second
    elif alias_kind == "relative-path":
        directory = second.parent / "子目录"
        directory.mkdir()
        output = directory / ".." / second.name
    elif alias_kind == "symlink":
        output.symlink_to(second)
    else:
        output.hardlink_to(second)

    with pytest.raises(ValueError, match="覆盖"):
        export_topic_reader([first, second], output, title="不得覆盖原稿")
    result = _run_cli(
        "topic-reader-export",
        first,
        second,
        "--title",
        "不得覆盖原稿",
        "--out",
        output,
        check=False,
    )

    assert result.returncode != 0
    assert "覆盖" in result.stderr
    assert "Traceback" not in result.stderr
    assert all(report.read_bytes() == original for report, original in originals.items())


@pytest.mark.parametrize("invalid_kind", ["missing", "directory", "invalid-utf8"])
def test_invalid_report_leaves_an_existing_export_and_good_input_untouched(
    tmp_path: Path, invalid_kind: str
):
    first, _ = _reports(tmp_path)
    original = first.read_bytes()
    invalid = tmp_path / "无效报告.md"
    if invalid_kind == "directory":
        invalid.mkdir()
    elif invalid_kind == "invalid-utf8":
        invalid.write_bytes(b"\xff\xfe\x80")
    output = tmp_path / "已有专题.html"
    previous_export = b"previous export must survive"
    output.write_bytes(previous_export)

    with pytest.raises((OSError, ValueError)):
        export_topic_reader([first, invalid], output, title="输入失败")
    result = _run_cli(
        "topic-reader-export", first, invalid, "--title", "输入失败", "--out", output, check=False
    )

    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert output.read_bytes() == previous_export
    assert first.read_bytes() == original


def test_api_and_cli_reject_an_empty_report_selection_without_creating_output(tmp_path: Path):
    output = tmp_path / "空专题.html"

    with pytest.raises(ValueError):
        export_topic_reader([], output, title="空专题")
    result = _run_cli("topic-reader-export", "--title", "空专题", "--out", output, check=False)

    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert not output.exists()
