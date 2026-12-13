"""通过真实 CLI 导出 Markdown 示例，离线检查目录、正文引用与原文链接。"""

from __future__ import annotations

import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar
from xml.etree.ElementTree import Element, TreeBuilder

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "examples" / "html_export" / "report.md"
TITLE = "社区图书馆夜间开放试点（脱敏示例）"
CHAPTERS = ("研究问题", "证据与发现", "研究结论", "参考文献")
PARAGRAPHS = (
    ("研究问题", "首月有多少人次在晚间入馆？", None),
    ("证据与发现", "闭馆时间从 19 时延至 21 时", "[1]"),
    ("证据与发现", "入馆人次分别为 42、48、45、51", "[2]"),
    ("研究结论", "首月共有 186 人次入馆", "[2]"),
)
SOURCES = {
    "[1]": ("夜间开放试点通知", "https://example.org/library/hours"),
    "[2]": ("首月入馆统计表", "https://example.org/library/visits"),
}


class ReportParser(HTMLParser):
    void_tags: ClassVar[frozenset[str]] = frozenset(
        {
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
            "param",
            "source",
            "track",
            "wbr",
        }
    )

    def __init__(self) -> None:
        super().__init__()
        self.tree = TreeBuilder()
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        if "src" in values or "srcset" in values or (tag == "link" and "href" in values):
            raise ValueError(f"单文件报告引用了外部资源：{self.get_starttag_text()}")
        if anchor := values.get("id"):
            if anchor in self.ids:
                raise ValueError(f"页面锚点重复：#{anchor}")
            self.ids.add(anchor)
        if tag not in self.void_tags:
            self.tree.start(tag, values)

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.void_tags:
            self.tree.end(tag)

    def handle_data(self, data: str) -> None:
        self.tree.data(data)


def check_report(html: str) -> None:
    parser = ReportParser()
    parser.feed(html)
    parser.close()
    page = parser.tree.close()
    if page.tag != "html" or page.findtext("body//h1") != TITLE:
        raise ValueError(f"未生成完整 HTML 或报告标题不是“{TITLE}”")

    toc = {link.text: link.get("href") for link in page.findall(".//nav//a")}
    sections = {f"#{item.get('id')}": item for item in page.findall(".//main/section[@id]")}
    chapters: dict[str, Element] = {}
    for title in CHAPTERS:
        target = toc.get(title) or ""
        if target not in sections or sections[target].findtext("h2") != title:
            raise ValueError(f"目录“{title}”未指向对应章节：{target}")
        chapters[title] = sections[target]

    sources = {
        f"#{item.get('id')}": item for item in chapters["参考文献"].findall(".//article[@id]")
    }
    for chapter, text, number in PARAGRAPHS:
        paragraphs = chapters[chapter].iter("p")
        paragraph = next((item for item in paragraphs if text in "".join(item.itertext())), None)
        if paragraph is None:
            raise ValueError(f"“{chapter}”缺少正文：{text}")
        if number is None:
            continue
        citations = paragraph.findall(".//a[@class='citation']")
        if len(citations) != 1 or citations[0].text != number:
            raise ValueError(f"“{chapter}”中的“{text}”应引用 {number}")
        citation = citations[0]
        title, url = SOURCES[number]
        target = citation.get("href", "")
        source = sources.get(target)
        if source is None:
            raise ValueError(f"正文引用 {number} 未链接到参考文献条目：{target}")
        heading = source.find("h3")
        if heading is None or "".join(heading.itertext()).strip() != f"{number} {title}":
            raise ValueError(f"正文引用 {number} 的目标 {target} 不是“{title}”")
        links = {link.get("href") for link in source.iter("a")}
        if url not in links:
            raise ValueError(f"来源 {number} “{title}”缺少正确的原文链接：{url}")
        if not citation.get("id") or f"#{citation.get('id')}" not in links:
            raise ValueError(f"来源 {number} 缺少返回“{chapter}”中“{text}”的链接")


def main() -> None:
    with TemporaryDirectory(prefix="html-export-", dir=os.environ.get("TMPDIR")) as directory:
        output = Path(directory).resolve() / "研究报告.html"
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "deep_research",
                "report-html-export",
                REPORT,
                "--out",
                output,
            ],
            cwd=ROOT / "src",
            check=True,
            timeout=30,
            stdout=subprocess.DEVNULL,
        )
        if not output.is_file():
            raise ValueError("CLI 未在指定路径生成 HTML 文件")
        check_report(output.read_text(encoding="utf-8"))
    print("离线 HTML 冒烟验证通过：目录、正文、引用与回跳、来源标题和原文链接均匹配。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, AssertionError, subprocess.SubprocessError) as error:
        raise SystemExit(f"离线 HTML 冒烟验证失败：{error}") from error
