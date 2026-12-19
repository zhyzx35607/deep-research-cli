"""通过正式 CLI 导出报告，并检查实际生成的离线 HTML。"""

from __future__ import annotations

import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "examples" / "html_export" / "report.md"
TITLE = "社区图书馆夜间开放试点（脱敏示例）"
CHAPTERS = {"研究问题", "证据与发现", "研究结论", "参考文献"}
SOURCE_URLS = {
    "https://example.org/library/hours",
    "https://example.org/library/visits",
}


class ReportHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.headings: list[tuple[str, str]] = []
        self.links: set[str] = set()
        self.resources: list[str] = []
        self._heading: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag in {"h1", "h2", "h3"}:
            self._heading = (tag, [])
        if href := values.get("href"):
            self.links.add(href)
        if any(values.get(name) for name in ("src", "srcset")) or (
            tag == "link" and values.get("href")
        ):
            self.resources.append(self.get_starttag_text())

    def handle_data(self, data: str) -> None:
        if self._heading:
            self._heading[1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._heading and tag == self._heading[0]:
            heading_tag, parts = self._heading
            self.headings.append((heading_tag, "".join(parts).strip()))
            self._heading = None


def main() -> None:
    with TemporaryDirectory(
        prefix="report-html-export-", dir=os.environ.get("TMPDIR")
    ) as directory:
        output = Path(directory) / "研究报告.html"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "deep_research",
                "report-html-export",
                str(REPORT),
                "--out",
                str(output),
            ],
            cwd=ROOT / "src",
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        print(result.stdout.strip())
        if not output.is_file():
            raise ValueError("正式 CLI 未在指定路径生成 HTML 文件")

        page = ReportHTMLParser()
        page.feed(output.read_text(encoding="utf-8"))
        headings = set(page.headings)
        if ("h1", TITLE) not in headings:
            raise ValueError("生成的 HTML 缺少报告标题")
        missing_chapters = CHAPTERS - {text for tag, text in headings if tag == "h2"}
        if missing_chapters:
            raise ValueError(f"生成的 HTML 缺少章节：{'、'.join(sorted(missing_chapters))}")
        missing_urls = SOURCE_URLS - page.links
        if missing_urls:
            raise ValueError(f"来源链接不可点击：{'、'.join(sorted(missing_urls))}")
        if not any(link.startswith("#") for link in page.links):
            raise ValueError("生成的 HTML 缺少章节或引用跳转")
        if page.resources:
            raise ValueError(f"离线 HTML 引用了外部资源：{page.resources}")

    print("离线 HTML 冒烟验证通过：标题、章节、可点击来源和单文件资源均匹配。")


if __name__ == "__main__":
    main()
