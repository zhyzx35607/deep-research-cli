"""用真实项目和断网 Chromium 检查网页报告导出。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"


def _normalise(text: str) -> str:
    return " ".join(text.split())


def main() -> None:
    temp_root = ROOT / ".factory-tmp"
    temp_root.mkdir(exist_ok=True)
    browser_cache = temp_root / "browsers"
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_cache)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit(
            "请在当前 Python 环境安装 playwright，并运行 "
            "PLAYWRIGHT_BROWSERS_PATH=.factory-tmp/browsers "
            "python -m playwright install chromium。"
        ) from error

    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if item
    )
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_cache)

    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    sources = project.get("sources", [])
    if not sources:
        raise SystemExit(f"真实研究项目没有来源数据：{PROJECT}")

    with TemporaryDirectory(prefix="report-html-export-", dir=temp_root) as directory:
        output = Path(directory) / "研究报告.html"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "deep_research",
                "导出网页报告",
                str(PROJECT),
                "--out",
                str(output),
            ],
            cwd=ROOT,
            env=env,
            check=True,
            timeout=30,
        )
        if not output.is_file():
            raise SystemExit("中文 CLI 未生成 HTML 报告。")

        errors: list[str] = []
        remote_requests: list[str] = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(offline=True)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "request",
                lambda request: remote_requests.append(request.url)
                if request.url.startswith(("http:", "https:"))
                else None,
            )
            page.goto(output.as_uri(), wait_until="load")

            body_text = _normalise(page.locator("body").inner_text())
            assert _normalise(project.get("topic", "")) in body_text
            for source in sources:
                assert _normalise(source["title"]) in body_text

            toc_links = page.locator('nav[aria-label="目录"] a[href^="#"]')
            toc_targets = {
                toc_links.nth(index).get_attribute("href")
                for index in range(toc_links.count())
            }
            assert toc_targets == {
                "#research-question",
                "#conclusions",
                "#findings",
                "#references",
            }, "目录缺少预期章节或链接目标。"
            for index in range(toc_links.count()):
                link = toc_links.nth(index)
                target = link.get_attribute("href")
                assert target and page.locator(target).count() == 1
                link.click()
                assert page.evaluate("location.hash") == target

            source_ids = set(
                page.locator("#references li[id]").evaluate_all(
                    "items => items.map(item => item.id)"
                )
            )
            citation_links = page.locator("a.citation[href^='#']")
            assert citation_links.count() > 0, "报告正文没有可点击的引用。"
            for index in range(citation_links.count()):
                citation = citation_links.nth(index)
                target = citation.get_attribute("href")
                assert target and target[1:] in source_ids
                citation.click()
                assert page.evaluate("location.hash") == target

            external_links = set(
                page.locator("#references li a[href^='http']").evaluate_all(
                    "items => items.map(item => item.href)"
                )
            )
            assert external_links == {source["url"] for source in sources}
            assert page.locator("script[src], link[rel='stylesheet'][href], img[src], iframe[src]").count() == 0
            assert not remote_requests, remote_requests
            assert not errors, errors
            context.close()
            browser.close()

    print("离线 HTML 冒烟验证通过：中文 CLI 使用真实项目生成报告，目录与引用均可跳转，来源标题和 URL 匹配，且无外部资源请求。")


if __name__ == "__main__":
    main()
