"""通过真实 CLI 和断网 Chromium 验证单文件离线报告。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ".offline-report-site-demo" / "browser-report.html"
MISSING_OUTPUT = ROOT / ".offline-report-site-demo" / "missing-excerpt.html"


def main() -> None:
    try:
        from playwright.sync_api import expect, sync_playwright
    except ImportError as error:
        raise SystemExit("请先安装 playwright 并运行 python -m playwright install chromium。") from error

    run_path = ROOT / "examples" / "renewables-run.json"
    report = ROOT / "examples" / "offline_report_site" / "report.md"
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        item for item in (source_path, env.get("PYTHONPATH", "")) if item
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "report-site",
            str(run_path),
            "--report",
            str(report),
            "--out",
            str(OUTPUT),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    run_without_excerpt = json.loads(run_path.read_text(encoding="utf-8"))
    run_without_excerpt["sources"][1]["text"] = ""
    missing_run = OUTPUT.parent / "missing-excerpt-run.json"
    missing_run.parent.mkdir(parents=True, exist_ok=True)
    missing_run.write_text(json.dumps(run_without_excerpt, ensure_ascii=False), encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "report-site",
            str(missing_run),
            "--report",
            str(report),
            "--out",
            str(MISSING_OUTPUT),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    sources = json.loads(run_path.read_text(encoding="utf-8"))["sources"]
    errors: list[str] = []
    remote_requests: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=playwright.chromium.executable_path)
        context = browser.new_context(offline=True, viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "request",
            lambda request: remote_requests.append(request.url)
            if request.url.startswith(("http:", "https:"))
            else None,
        )
        page.goto(OUTPUT.as_uri(), wait_until="load")
        expect(page.locator("#search-input")).to_be_visible()
        expect(page.locator(".source-card")).to_have_count(len(sources))

        # 来源编号与已保存项目逐条对照，原文链接保持原地址，本地摘录完整可读。
        for number, source in enumerate(sources, 1):
            card = page.locator(f"#source-{number}")
            expect(card.locator("a").filter(has_text="联网原文")).to_have_attribute(
                "href", source["url"]
            )
            excerpt = card.locator(".source-excerpt").inner_text()
            assert " ".join(excerpt.split()) == " ".join(source["text"].split())
            citation = page.locator(f'.citation[href="#source-{number}"]').first
            citation.click()
            assert page.evaluate("location.hash") == f"#source-{number}"
            backlink = card.locator(".backlink").first
            target = backlink.get_attribute("href")
            backlink.click()
            assert page.evaluate("location.hash") == target

        chapter = page.locator('#toc a[href]:not([href="#references"])').first
        chapter_target = chapter.get_attribute("href")
        chapter.click()
        assert page.evaluate("location.hash") == chapter_target

        page.locator("#search-input").fill("新增装机")
        expect(page.locator("#search-results a").first).to_be_visible()
        expect(page.locator("#report-content mark.search-hit").first).to_have_text("新增装机")
        result = page.locator("#search-results a").first
        result_target = result.get_attribute("href")
        result.click()
        assert page.evaluate("location.hash") == result_target
        page.locator("#search-clear").click()
        expect(page.locator("mark.search-hit")).to_have_count(0)

        # 保存的英文来源摘录也在索引中，搜索结果可直接跳往本地来源条目。
        page.locator("#search-input").fill("473 gigawatts")
        expect(page.locator('#search-results a[href="#source-2"]')).to_be_visible()
        expect(page.locator("#source-2 mark.search-hit")).to_have_text("473 gigawatts")
        page.locator("#search-clear").click()
        page.screenshot(path=str(OUTPUT.with_suffix(".png")), full_page=True)

        assert not page.locator("script[src], link[rel=stylesheet][href], img[src], iframe[src]").count()
        page.goto(MISSING_OUTPUT.as_uri(), wait_until="load")
        expect(page.locator("#source-2 .source-empty")).to_have_text(
            "此来源未保存正文摘录。原文链接需要联网访问。"
        )
        page.locator('.citation[href="#source-2"]').first.click()
        assert page.evaluate("location.hash") == "#source-2"
        page.locator("#source-2 .backlink").first.click()
        assert page.evaluate("location.hash").startswith("#cite-")
        assert not page.locator("script[src], link[rel=stylesheet][href], img[src], iframe[src]").count()
        assert not remote_requests, remote_requests
        assert not errors, errors
        context.close()
        browser.close()

    print("离线报告浏览器验证通过：真实 CLI、file:// 断网中文搜索、目录与来源往返、缺失摘录提示、零外部请求。")


if __name__ == "__main__":
    main()
