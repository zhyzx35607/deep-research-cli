"""Exercise report-site with the repository's saved report and research run."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
REPORT = ROOT / "examples" / "offline_report_site" / "report.md"
MISSING_SOURCE_NOTICE = "缺失来源：报告未提供对应条目"


class _ReportPage(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.fragments: set[str] = set()
        self.external_links: set[str] = set()
        self.resources: list[tuple[str, str]] = []
        self.citations: list[tuple[str, str]] = []
        self.backlinks: dict[str, set[str]] = {}
        self.source_cards: set[str] = set()
        self.text: list[str] = []
        self._hidden = False
        self._current_card: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        element_id = values.get("id") or ""
        classes = set((values.get("class") or "").split())
        href = values.get("href") or ""

        if tag in {"script", "style"}:
            self._hidden = True
        if element_id:
            self.ids.add(element_id)
        if href.startswith("#"):
            self.fragments.add(href[1:])
        elif href.startswith(("https://", "http://")):
            self.external_links.add(href)
        if tag in {"script", "img", "iframe", "link", "source", "video", "audio", "embed", "object"}:
            for attribute in ("src", "href", "data", "srcset", "poster"):
                if values.get(attribute):
                    self.resources.append((tag, values[attribute] or ""))
        if "citation" in classes:
            self.citations.append((element_id, href))
        if "source-card" in classes and element_id:
            self.source_cards.add(element_id)
            self._current_card = element_id
            self.backlinks[element_id] = set()
        if self._current_card and "backlink" in classes:
            self.backlinks[self._current_card].add(href.removeprefix("#"))

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self.text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self._hidden = False
        if tag == "article":
            self._current_card = None


def _run_cli(project: Path, report: Path, output: Path) -> str:
    command = [
        sys.executable,
        "-m",
        "deep_research",
        "report-site",
        str(project),
        "--report",
        str(report),
        "--out",
        str(output),
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if item
    )
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    print(f"$ {shlex.join(command)}")
    print(result.stdout.strip())
    return result.stdout


def _open_local_html(path: Path) -> tuple[str, _ReportPage]:
    with urlopen(path.resolve().as_uri(), timeout=10) as response:
        html = response.read().decode("utf-8")
    page = _ReportPage()
    page.feed(html)
    return html, page


def _check_real_report(page: _ReportPage, sources: list[dict[str, object]]) -> None:
    text = "".join(page.text)
    assert "可再生能源增长与 2030 年三倍目标" in text
    assert "这是一份为演示离线阅读而撰写的中文编辑稿" in text
    assert "两条新增装机记录应分别保留来源与统计口径" in text
    assert "来源区提供返回引用位置的入口" in text
    assert not page.resources, f"HTML contains linked resources: {page.resources}"
    assert page.fragments <= page.ids, f"Dangling in-document links: {page.fragments - page.ids}"

    expected_card_ids = {f"source-{index}" for index in range(1, len(sources) + 1)}
    expected_urls = {str(source["url"]) for source in sources}
    assert page.source_cards == expected_card_ids
    assert page.external_links == expected_urls
    for source in sources:
        assert str(source["title"]) in text
        assert str(source["url"]) in text
        assert str(source["text"]) in text

    citation_targets: dict[str, str] = {}
    for citation_id, href in page.citations:
        assert citation_id and href.startswith("#") and href[1:] in expected_card_ids
        source_number = href.removeprefix("#source-")
        assert citation_id.startswith(f"cite-{source_number}-"), (citation_id, href)
        assert citation_id not in citation_targets, f"Duplicate citation anchor: {citation_id}"
        citation_targets[citation_id] = href[1:]
    assert citation_targets, "The report contains no citation links."
    expected_backlinks = {
        (target, citation_id) for citation_id, target in citation_targets.items()
    }
    actual_backlinks = {
        (card_id, citation_id)
        for card_id, citation_ids in page.backlinks.items()
        for citation_id in citation_ids
    }
    assert actual_backlinks == expected_backlinks, "Citation links are missing source backlinks."


def main() -> None:
    run = json.loads(PROJECT.read_text(encoding="utf-8"))
    sources = run["sources"]
    report_markdown = REPORT.read_text(encoding="utf-8")

    with TemporaryDirectory(
        prefix="html-report-export-", dir=os.environ.get("TMPDIR")
    ) as directory:
        workspace = Path(directory)
        project = workspace / PROJECT.name
        shutil.copyfile(PROJECT, project)
        output = workspace / "report.html"
        stdout = _run_cli(project, REPORT, output)
        assert "已导出离线阅读网页" in stdout
        _, page = _open_local_html(output)
        _check_real_report(page, sources)

        missing_report = workspace / "report-with-missing-source.md"
        missing_report.write_text(
            report_markdown + "\n\n此结论引用了报告中不存在的来源 [99]。\n",
            encoding="utf-8",
        )
        missing_output = workspace / "report-with-missing-source.html"
        _run_cli(project, missing_report, missing_output)
        _, missing_page = _open_local_html(missing_output)
        assert MISSING_SOURCE_NOTICE in "".join(missing_page.text)

    print("HTML report export smoke test passed: real inputs, file:// reading, citation links, and missing-source notice.")


if __name__ == "__main__":
    main()
