from __future__ import annotations

import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class _Bookmarks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.bookmarks: list[tuple[str, str]] = []
        self._in_title = False
        self._href: str | None = None
        self._label: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
        elif tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._label = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._href is not None:
            self.bookmarks.append(("".join(self._label), self._href))
            self._href = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._href is not None:
            self._label.append(data)


def _run_cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if item
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def test_report_bookmarks_exports_ordered_unique_http_links_without_changing_report(
    tmp_path: Path,
):
    report = tmp_path / "研究报告.md"
    original = (
        "# 城市环境研究\n\n"
        "[城市热岛研究数据](<https://example.org/research?region=上海&year=2026>)\n"
        "[能源监测资料][能源数据]\n"
        "[重复链接](<https://example.org/research?region=上海&year=2026>)\n"
        "[危险脚本](javascript:alert(1)) [非网页协议](ftp://example.org/data.csv)\n\n"
        "[能源数据]: <https://example.org/energy-2026>\n"
    )
    report.write_text(original, encoding="utf-8")
    output = tmp_path / "nested" / "研究来源.html"

    result = _run_cli(
        "report-bookmarks",
        report,
        "--title",
        "研究来源书签",
        "--out",
        output,
    )

    assert result.returncode == 0, result.stderr
    assert "已导出浏览器来源书签" in result.stdout
    assert report.read_text(encoding="utf-8") == original
    document = _Bookmarks()
    document.feed(output.read_text(encoding="utf-8"))
    assert document.title == "研究来源书签"
    assert document.bookmarks == [
        ("城市热岛研究数据", "https://example.org/research?region=上海&year=2026"),
        ("能源监测资料", "https://example.org/energy-2026"),
    ]


def test_report_bookmarks_defaults_to_a_sibling_output_file(tmp_path: Path):
    report = tmp_path / "研究.md"
    report.write_text("[来源](https://example.org/source)\n", encoding="utf-8")

    result = _run_cli("report-bookmarks", report)

    output = tmp_path / "研究.bookmarks.html"
    assert result.returncode == 0, result.stderr
    assert output.is_file()
    document = _Bookmarks()
    document.feed(output.read_text(encoding="utf-8"))
    assert document.title == "Bookmarks"
    assert document.bookmarks == [("来源", "https://example.org/source")]


def test_report_bookmarks_refuses_to_overwrite_report(tmp_path: Path):
    report = tmp_path / "研究.md"
    original = "[来源](https://example.org/source)\n"
    report.write_text(original, encoding="utf-8")

    result = _run_cli("report-bookmarks", report, "--out", report)

    assert result.returncode == 1
    assert "不能覆盖原始 Markdown 报告" in result.stderr
    assert report.read_text(encoding="utf-8") == original


def test_report_bookmarks_reports_missing_and_invalid_utf8_reports(tmp_path: Path):
    missing = _run_cli("report-bookmarks", tmp_path / "missing.md")
    invalid = tmp_path / "invalid.md"
    invalid.write_bytes(b"\xff")
    malformed = _run_cli("report-bookmarks", invalid)

    assert missing.returncode == 1
    assert "无法读取 Markdown 报告" in missing.stderr
    assert malformed.returncode == 1
    assert "UTF-8 编码" in malformed.stderr
