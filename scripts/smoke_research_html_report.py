"""用真实 Chromium 断网打开正式 CLI 导出的脱敏研究报告。"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "examples" / "offline_report_site" / "report.md"
PROJECT = ROOT / "examples" / "renewables-run.json"


def cached_chromium(playwright: Any) -> Path:
    expected = Path(playwright.chromium.executable_path)
    if expected.is_file():
        return expected
    cache = Path(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))
    )
    candidates = sorted(
        cache.glob("chromium-*/chrome-linux*/chrome"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if candidates:
        return candidates[0]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if executable := shutil.which(name):
            return Path(executable)
    raise AssertionError(f"未找到现有 Chromium/Chrome；不会下载浏览器：{cache}")


def export_report(project_path: Path, output: Path) -> None:
    command = [
        sys.executable,
        "-m",
        "deep_research",
        "导出网页报告",
        str(REPORT),
        "--sources",
        str(project_path),
        "--out",
        str(output),
    ]
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path
        for path in (str(ROOT / "src"), environment.get("PYTHONPATH", ""))
        if path
    )
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    if result.stdout.strip():
        print(result.stdout.strip(), flush=True)
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr, flush=True)
    assert result.returncode == 0, f"正式 CLI 执行失败，退出码：{result.returncode}"
    assert "已导出离线 HTML 研究报告" in result.stdout
    assert output.is_file(), f"正式 CLI 未生成 HTML：{output}"


def check_page(page: Any, sources: list[dict[str, Any]]) -> None:
    from playwright.sync_api import expect

    expect(page.locator("#report-content")).to_be_visible()
    expect(page.locator("h1")).to_have_text("可再生能源增长与 2030 年三倍目标")
    expect(page.locator("#report-content > .report-section > h2")).to_have_text(
        ["报告正文", "新增装机", "三倍目标", "阅读与核对"]
    )
    expect(page.locator("#report-content")).to_contain_text("两条新增装机记录应分别保留来源与统计口径")
    assert page.evaluate("location.protocol") == "file:"
    assert page.evaluate("navigator.onLine") is False
    assert page.locator("script[src], link[href], img, iframe, object, embed, source[src]").count() == 0

    ids = page.locator("[id]").evaluate_all("nodes => nodes.map(node => node.id)")
    assert len(ids) == len(set(ids)), "页面含重复锚点"
    toc_links = page.locator("#toc a[href^='#']")
    expected_toc = ["报告正文", "新增装机", "三倍目标", "阅读与核对", "来源与本地摘录"]
    assert toc_links.all_text_contents() == expected_toc, "页面章节目录与报告章节不匹配"
    for index in range(toc_links.count()):
        link = toc_links.nth(index)
        target = link.get_attribute("href")
        assert target and page.locator(target).count() == 1, f"目录链接无目标：{target}"
        link.click()
        assert page.evaluate("location.hash") == target
        expect(page.locator(target)).to_be_in_viewport()

    citations = page.locator("#report-content a.citation")
    assert citations.count() == 7, "报告引用数量与样例不匹配"
    for index in range(citations.count()):
        citation = citations.nth(index)
        citation_id = citation.get_attribute("id")
        target = citation.get_attribute("href")
        assert citation_id and target and target.startswith("#source-")
        source = page.locator(target)
        expect(source).to_be_visible()
        backlink = source.locator(f'.backlink[href="#{citation_id}"]')
        expect(backlink).to_be_visible()
        citation.click()
        assert page.evaluate("location.hash") == target
        expect(source).to_be_in_viewport()
        backlink.click()
        assert page.evaluate("location.hash") == f"#{citation_id}"
        expect(citation).to_be_in_viewport()

    assert page.locator(".source-card").count() == len(sources)
    for number, source_data in enumerate(sources, 1):
        source = page.locator(f"#source-{number}")
        expect(source.locator("h3")).to_contain_text(source_data["title"])
        expect(source.locator(".source-url a")).to_have_attribute("href", source_data["url"])
        expect(source.locator(".source-excerpt")).to_have_text(source_data["text"])


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit("当前 Python 环境未安装 Playwright；不会安装依赖或浏览器。") from error

    original_inputs = {path: path.read_bytes() for path in (REPORT, PROJECT)}
    with TemporaryDirectory(
        prefix="research-html-report-", dir=os.environ.get("TMPDIR")
    ) as directory:
        workspace = Path(directory)
        project_path = workspace / PROJECT.name
        output = workspace / "research-report.html"
        shutil.copy2(PROJECT, project_path)
        project = json.loads(project_path.read_text(encoding="utf-8"))
        export_report(project_path, output)

        page_errors: list[str] = []
        console_errors: list[str] = []
        non_local_requests: list[str] = []
        with sync_playwright() as playwright:
            executable = cached_chromium(playwright)
            browser = playwright.chromium.launch(executable_path=str(executable))
            context = browser.new_context(offline=True, viewport={"width": 1365, "height": 1000})

            def allow_local_files(route: Any) -> None:
                scheme = urlsplit(route.request.url).scheme
                if scheme in {"file", "data", "about"}:
                    route.continue_()
                else:
                    non_local_requests.append(route.request.url)
                    route.abort()

            context.route("**/*", allow_local_files)
            page = context.new_page()
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )
            page.goto(output.resolve().as_uri(), wait_until="load")
            check_page(page, project["sources"])
            browser_version = browser.version
            context.close()
            browser.close()

        assert not non_local_requests, f"离线页面发出非本地请求：{non_local_requests}"
        assert not page_errors, f"页面脚本异常：{page_errors}"
        assert not console_errors, f"浏览器控制台错误：{console_errors}"
        assert all(path.read_bytes() == original for path, original in original_inputs.items()), (
            "导出或阅读过程修改了输入项目或报告"
        )

    print(
        "研究报告 HTML 离线烟测通过：正式 CLI 导出、Chromium file:// 打开、"
        "章节导航、引用回链和来源摘录均通过；未发生外网请求。"
    )
    print(f"浏览器：Chromium {browser_version}（复用现有可执行文件 {executable.name}）")


if __name__ == "__main__":
    main()
