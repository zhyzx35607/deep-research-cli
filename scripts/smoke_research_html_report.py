"""使用真实研究数据及正式 CLI，验证可直接打开的离线中文 HTML 报告。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
REPORT = ROOT / "examples" / "offline_report_site" / "report.md"
TITLE = "可再生能源增长与 2030 年三倍目标"


class ReportPage(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.headings: list[tuple[str, str]] = []
        self.text: list[str] = []
        self.ids: set[str] = set()
        self.duplicate_ids: set[str] = set()
        self.links: set[str] = set()
        self.resources: list[str] = []
        self.citations = 0
        self.backlinks = 0
        self._hidden = False
        self._heading: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag in {"script", "style"}:
            self._hidden = True
        if tag in {"h1", "h2"}:
            self._heading = (tag, [])
        if element_id := values.get("id"):
            if element_id in self.ids:
                self.duplicate_ids.add(element_id)
            self.ids.add(element_id)
        if href := values.get("href"):
            self.links.add(href)
        classes = (values.get("class") or "").split()
        self.citations += "citation" in classes
        self.backlinks += "backlink" in classes
        if any(values.get(name) for name in ("src", "srcset", "poster", "data")) or (
            tag == "link" and values.get("href")
        ):
            self.resources.append(self.get_starttag_text())

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self.text.append(data)
        if self._heading:
            self._heading[1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self._hidden = False
        if self._heading and tag == self._heading[0]:
            heading_tag, parts = self._heading
            self.headings.append((heading_tag, "".join(parts).strip()))
            self._heading = None


def export_report(command: str, source: Path, output: Path, extra_args: list[str]) -> ReportPage:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if value
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            command,
            str(source),
            "--out",
            str(output),
            "--title",
            TITLE,
            *extra_args,
        ],
        cwd=source.parent,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    assert "已导出离线 HTML 研究报告" in result.stdout, result.stdout
    with urlopen(output.resolve().as_uri(), timeout=10) as response:
        html = response.read().decode("utf-8")
    assert "<!doctype html>" in html.lower(), "输出不是完整 HTML 文档"
    assert 'lang="zh-CN"' in html, "页面未声明简体中文"
    page = ReportPage()
    page.feed(html)
    page.close()
    print(result.stdout.strip())
    return page


def main() -> None:
    project_bytes = PROJECT.read_bytes()
    report_bytes = REPORT.read_bytes()
    sources = json.loads(project_bytes)["sources"]
    with TemporaryDirectory(
        prefix="research-html-report-", dir=os.environ.get("TMPDIR")
    ) as directory:
        workspace = Path(directory)
        project = workspace / "研究项目.json"
        report = workspace / "研究报告.md"
        project.write_bytes(project_bytes)
        report.write_bytes(report_bytes)
        cases = [
            (
                "report-html-export",
                report,
                ["--sources", str(project)],
                {"新增装机", "三倍目标", "阅读与核对"},
            ),
            ("导出网页报告", project, [], {"研究问题", "研究结论", "证据与发现", "参考文献"}),
        ]
        for index, (command, source, extra_args, chapters) in enumerate(cases, start=1):
            output = workspace / "导出结果" / f"研究报告 {index}.html"
            page = export_report(command, source, output, extra_args)
            visible_text = "".join(page.text)
            assert ("h1", TITLE) in page.headings, "缺少中文报告标题"
            assert chapters <= {text for tag, text in page.headings if tag == "h2"}
            for entry in sources:
                assert entry["url"] in page.links, f"缺少可点击来源：{entry['url']}"
                assert entry["title"] in visible_text, f"缺少来源标题：{entry['title']}"
            fragments = {href[1:] for href in page.links if href.startswith("#")}
            assert fragments and fragments <= page.ids, f"存在失效跳转：{fragments - page.ids}"
            assert page.citations and page.backlinks, "缺少引用跳转或来源返回链接"
            assert not page.duplicate_ids, f"重复锚点：{page.duplicate_ids}"
            assert not page.resources, f"离线报告依赖额外资源：{page.resources}"
            if source == report:
                assert "两条新增装机记录应分别保留来源与统计口径" in visible_text
        assert project.read_bytes() == project_bytes, "CLI 修改了项目输入"
        assert report.read_bytes() == report_bytes, "CLI 修改了 Markdown 输入"
    print("冒烟验证通过：真实 CLI、双格式输入、本地 HTML 阅读、简体中文章节与来源链接。")


if __name__ == "__main__":
    main()
