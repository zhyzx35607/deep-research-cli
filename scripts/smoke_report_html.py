"""用已安装的 deep-research 命令验证离线 HTML，不导入项目内部函数。"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar
from xml.etree.ElementTree import Element, TreeBuilder

TITLE = "社区图书馆夜间开放试点（脱敏冒烟示例）"
QUESTION = "首月有多少人次在晚间入馆？"
MARKUP = '<script>window.脱敏冒烟 = "只作文本";</script>'
SOURCES = {
    1: ("夜间开放试点通知", "https://example.org/library/(hours)?year=2025&part=2"),
    2: ("首月入馆统计表", "https://example.org/library/visits?month=2025-03"),
}
MARKDOWN = f"""# {TITLE}

## 研究问题

社区图书馆延长开放后，{QUESTION}

## 证据与发现

### 开放时段

闭馆时间从 19 时延至 21 时，少儿阅览室仍于 19 时关闭。[1]

同一通知再次核对开放时间。[1](#source-hours)

### 入馆记录

首月四个周五，晚间入馆人次分别为 42、48、45、51。[2](#source-visits)

审阅原样保留：{MARKUP}

## 研究结论

首月共有 186 人次入馆，但不能据此判断不同读者人数。[2]

未保存的访谈不能作为有效来源。[9]

## 参考文献

<a id="source-hours"></a>
[1]. [{SOURCES[1][0]}](<{SOURCES[1][1]}>) 示例图书馆；2025-03-01；访问日期：2025-04-01。

<a id="source-visits"></a>
[2]. [{SOURCES[2][0]}](<{SOURCES[2][1]}>) 统计小组；2025-04-01。
"""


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
            raise ValueError(f"单文件报告依赖外部资源：{self.get_starttag_text()}")
        if any(key.startswith("on") for key in values):
            raise ValueError(f"报告包含可执行事件属性：{self.get_starttag_text()}")
        if "id" in values:
            anchor = values["id"]
            if not anchor or anchor in self.ids:
                raise ValueError(f"页面锚点为空或重复：#{anchor}")
            self.ids.add(anchor)
        if tag not in self.void_tags:
            self.tree.start(tag, values)

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.void_tags:
            self.tree.end(tag)

    def handle_data(self, data: str) -> None:
        self.tree.data(data)


def text(element: Element) -> str:
    return "".join(element.itertext()).strip()


def check_report(html: str, *, markdown: bool) -> None:
    parser = ReportParser()
    parser.feed(html)
    parser.close()
    page = parser.tree.close()
    if page.tag != "html" or page.findtext(".//h1") != TITLE:
        raise ValueError("未生成完整 HTML 或中文报告标题丢失")
    main = page.find(".//main")
    if main is None or QUESTION not in text(main):
        raise ValueError("报告未保留中文研究问题")

    targets = {item.get("id"): item for item in page.iter() if item.get("id")}
    links = list(page.iter("a"))
    for link in links:
        href = link.get("href", "")
        if href.startswith("#") and href[1:] not in parser.ids:
            raise ValueError(f"页面内部链接没有目标：{href}")
    toc = {text(link): link.get("href", "")[1:] for link in page.findall(".//nav//a")}
    for title in ("研究问题", "证据与发现", "研究结论", "参考文献"):
        section = targets.get(toc.get(title, ""))
        if section is None or section.tag != "section" or section.findtext("h2") != title:
            raise ValueError(f"目录“{title}”未指向对应章节")

    citations = [link for link in links if "citation" in link.get("class", "").split()]
    if not citations:
        raise ValueError("报告没有可跳转的有效引用")
    seen_numbers: set[int] = set()
    for citation in citations:
        anchor = citation.get("id", "")
        match = re.fullmatch(r"cite-(\d+)-(\d+)", anchor)
        if match is None:
            raise ValueError(f"正文引用缺少独立定位锚点：{anchor}")
        number = int(match[1])
        target = f"source-{number}"
        source = targets.get(target)
        if number not in SOURCES or citation.get("href") != f"#{target}" or source is None:
            raise ValueError(f"正文引用 {anchor} 未指向对应来源：#{target}")
        title, url = SOURCES[number]
        source_links = list(source.iter("a"))
        if title not in text(source) or not any(link.get("href") == url for link in source_links):
            raise ValueError(f"来源 [{number}] 未保留中文标题或原始网址")
        if url not in text(source):
            raise ValueError(f"来源 [{number}] 未将原始网址保留为可读文本")
        if not any(
            "backlink" in link.get("class", "").split() and link.get("href") == f"#{anchor}"
            for link in source_links
        ):
            raise ValueError(f"来源 [{number}] 缺少返回正文引用 {anchor} 的链接")
        seen_numbers.add(number)
    if seen_numbers != set(SOURCES):
        raise ValueError("部分保存的来源没有对应正文引用")
    if "示例图书馆" not in text(targets["source-1"]) or "2025-03-01" not in text(
        targets["source-1"]
    ):
        raise ValueError("来源作者或发布日期丢失")

    if markdown:
        expected = ["cite-1-1", "cite-1-2", "cite-2-1", "cite-2-2"]
        if [citation.get("id") for citation in citations] != expected:
            raise ValueError("重复引用的编号、顺序或独立回跳锚点不正确")
        for title, phrase in (
            ("证据与发现", "晚间入馆人次分别为 42、48、45、51"),
            ("研究结论", "首月共有 186 人次入馆"),
        ):
            if phrase not in text(targets[toc[title]]):
                raise ValueError(f"“{title}”未保留中文正文：{phrase}")
        missing = [
            item for item in main.iter("span") if "missing-citation" in item.get("class", "").split()
        ]
        if len(missing) != 1 or "[9]" not in text(missing[0]) or "缺失来源" not in text(missing[0]):
            raise ValueError("未保存的 [9] 引用没有显示缺失来源提示")
        if "source-9" in parser.ids or MARKUP not in text(main):
            raise ValueError("缺失来源被伪造，或嵌入脚本未保留为安全文本")
        if "访问日期：2025-04-01" not in text(targets["source-1"]):
            raise ValueError("Markdown 来源未保留访问日期元数据")
        for script in page.iter("script"):
            if script.get("type") != "application/json" and "脱敏冒烟" in text(script):
                raise ValueError("Markdown 内嵌脚本进入了可执行脚本元素")


def export_report(executable: str, command: str, source: Path, output: Path) -> str:
    original = source.read_bytes()
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    arguments = [executable, command, str(source), "--title", TITLE, "--out", str(output)]
    print(f"执行正式 CLI：{shlex.join(arguments)}")
    result = subprocess.run(
        arguments,
        cwd=source.parent,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    print(f"正式 CLI 退出码：{result.returncode}")
    if source.read_bytes() != original:
        raise ValueError(f"CLI 修改了输入文件的原始字节：{source.name}")
    if result.returncode:
        raise ValueError(f"命令“{command}”执行失败：{result.stderr or result.stdout}")
    if "已导出离线 HTML 研究报告" not in result.stdout or not output.is_file():
        raise ValueError(f"命令“{command}”未确认并生成指定的 HTML 文件")
    return output.read_text(encoding="utf-8")


def main() -> None:
    executable = shutil.which("deep-research", path=str(Path(sys.executable).parent)) or shutil.which(
        "deep-research"
    )
    if not executable:
        raise ValueError("找不到已安装的 deep-research 命令，请先在当前环境安装此项目")
    with TemporaryDirectory(prefix="report-html-smoke-", dir=os.environ.get("TMPDIR")) as directory:
        workspace = Path(directory).resolve()
        report = workspace / "脱敏研究报告.md"
        report.write_bytes(("\ufeff" + MARKDOWN.replace("\n", "\r\n")).encode("utf-8"))
        check_report(
            export_report(executable, "导出网页报告", report, workspace / "分享" / "报告.html"),
            markdown=True,
        )
        project = workspace / "脱敏研究项目.json"
        project.write_text(
            json.dumps(
                {
                    "id": "脱敏夜间开放试点",
                    "topic": QUESTION,
                    "conclusions": ["首月共有 186 人次入馆，不能据此判断不同读者人数。"],
                    "sources": [
                        {
                            "id": str(number),
                            "title": title,
                            "url": url,
                            "author": "示例图书馆",
                            "publication_date": "2025-03-01",
                            "text": f"{title}记录了晚间开放情况，中文证据保留供离线阅读。",
                        }
                        for number, (title, url) in SOURCES.items()
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        check_report(
            export_report(executable, "report-html-export", project, workspace / "项目报告.html"),
            markdown=False,
        )
    print("离线 HTML 冒烟验证通过：已安装 CLI、目录、引用往返、中文来源、安全文本及输入字节均正确。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, AssertionError, subprocess.SubprocessError) as error:
        raise SystemExit(f"离线 HTML 冒烟验证失败：{error}") from error
