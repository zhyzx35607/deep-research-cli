"""端到端验证报告来源书签的浏览器导出与输入完整性。"""

from __future__ import annotations

import hashlib
import os
import shlex
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TITLE = "研究来源书签"
CITY_URL = "https://example.org/research?region=上海&year=2026"
ENERGY_URL = "https://example.org/energy-2026"
REPORT = (
    "# 城市环境研究\n\n"
    f"[城市热岛研究数据](<{CITY_URL}>)\n"
    "[能源监测资料][能源数据]\n"
    f"[重复链接](<{CITY_URL}>)\n"
    "[危险脚本](javascript:alert(1))\n"
    "[非网页协议](ftp://files.example.org/data.csv)\n\n"
    f"[能源数据]: <{ENERGY_URL}>\n"
)


class BookmarkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.document_title = ""
        self.bookmarks: list[tuple[str, str]] = []
        self._in_title = False
        self._current_href: str | None = None
        self._current_title: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "a":
            self._current_href = attributes.get("href") or ""
            self._current_title = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._current_href is not None:
            self.bookmarks.append(("".join(self._current_title), self._current_href))
            self._current_href = None
            self._current_title = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.document_title += data
        if self._current_href is not None:
            self._current_title.append(data)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_cli(report: Path, output: Path, workspace: Path) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "-m",
        "deep_research",
        "report-bookmarks",
        str(report),
        "--title",
        TITLE,
        "--out",
        str(output),
    ]
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    source_path = str(ROOT / "src")
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, environment.get("PYTHONPATH", "")) if path
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        command,
        cwd=workspace,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _assert_bookmark_export(output: Path) -> None:
    if not output.is_file():
        raise AssertionError("report-bookmarks 没有生成 --out 指定的书签文件")
    html = output.read_text(encoding="utf-8")
    if "<!DOCTYPE NETSCAPE-Bookmark-file-1>" not in html:
        raise AssertionError("导出文件缺少 Netscape Bookmark HTML 文档类型")

    parser = BookmarkParser()
    parser.feed(html)
    parser.close()
    expected = [
        ("城市热岛研究数据", CITY_URL),
        ("能源监测资料", ENERGY_URL),
    ]
    if parser.document_title != TITLE:
        raise AssertionError("书签 HTML 没有保留中文文档标题")
    if parser.bookmarks != expected:
        raise AssertionError(f"书签内容、顺序、去重或参考式链接错误：{parser.bookmarks}")
    if any(not url.startswith(("http://", "https://")) for _, url in parser.bookmarks):
        raise AssertionError("导出结果包含非 HTTP(S) 书签网址")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="report-source-bookmarks-") as temporary:
        workspace = Path(temporary)
        report = workspace / "城市环境研究.md"
        output = workspace / "导入浏览器的来源书签.html"
        report.write_text(REPORT, encoding="utf-8")
        original_hash = _sha256(report)

        result = _run_cli(report, output, workspace)
        if not report.is_file() or _sha256(report) != original_hash:
            raise AssertionError("书签导出修改了输入 Markdown 报告")
        if result.returncode != 0:
            raise AssertionError(
                f"report-bookmarks CLI 失败（退出码 {result.returncode}）："
                f"{result.stderr or result.stdout}"
            )
        _assert_bookmark_export(output)

    print("报告来源书签冒烟验证通过：中文标题、参考式链接、URL 去重、协议过滤和 SHA-256 输入完整性均符合预期。")


if __name__ == "__main__":
    main()
