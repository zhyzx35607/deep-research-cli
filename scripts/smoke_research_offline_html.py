"""验收研究报告 HTML 导出在 Chromium 断网环境中的内容与导航。"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = Path(os.environ.get("TMPDIR", "/tmp")) / "research-offline-html-smoke"
PROJECT = {
    "run_id": "research-offline-html-smoke",
    "question": "夜间公共空间使用情况",
    "sources": [
        {
            "id": "library-record",
            "title": "项目保存的入馆记录",
            "url": "https://example.org/library-record",
            "text": "社区图书馆晚间入馆人数增加至 38 人次。",
        },
        {
            "id": "city-notice",
            "title": "项目保存的开放通知",
            "url": "https://example.org/city-notice",
            "text": "社区活动室每周五开放至 19:00，居民可免费参加。",
        },
        {
            "id": "unused-interview",
            "title": "尚未引用的访谈记录",
            "url": "https://example.org/unused-interview",
            "text": "这份访谈记录尚未纳入报告正文。",
        },
    ],
}
SCRIPT_SENTINEL = "<script>window.__offlineResearchSmokePwned = true;</script>"
IMAGE_SENTINEL = (
    '<img src="https://example.org/offline-probe.png" '
    'onerror="window.__offlineResearchSmokePwned = true">'
)
REPORT = f"""# 夜间公共空间研究

## 研究发现

社区图书馆晚间入馆增加[1]；周五活动使用[2]，并再次引用[1]；尚未登记的来源[9]。

| 观测项 | 记录 |
| --- | ---: |
| 夜间到访 | 38 人次 |
| 周五开放 | 19:00 |

```python
print("离线阅读 [99]")
```

不可信原始 HTML：{SCRIPT_SENTINEL}

{IMAGE_SENTINEL}

## 参考文献

参考条目以外的**整理说明**，保留 `原始编号`。

条目补注：该记录的采集日期仍需复核。

- 待核验来源仅有纸本记录。

### 补充说明

> 原始访谈并非完整代表社区意见。

```markdown
[1]. [代码示例](<https://example.org/code-only>)
```

## 后续工作

完成回访。
"""

NETWORK_GUARD = """\
import os
import sys
from pathlib import Path

def deny_network(event, arguments):
    if event.startswith(("socket.", "urllib.", "http.client.")):
        with Path(os.environ["RESEARCH_OFFLINE_HTML_NETWORK_LOG"]).open("a", encoding="utf-8") as log:
            log.write(event + "\\n")
        raise RuntimeError("研究报告 HTML 烟测禁止联网")

sys.addaudithook(deny_network)
Path(os.environ["RESEARCH_OFFLINE_HTML_GUARD_READY"]).touch()
"""


def cli_environment() -> dict[str, str]:
    guard_directory = WORKSPACE / "network-guard"
    guard_directory.mkdir(parents=True, exist_ok=True)
    (guard_directory / "sitecustomize.py").write_text(NETWORK_GUARD, encoding="utf-8")
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        path
        for path in (str(guard_directory), str(ROOT / "src"), environment.get("PYTHONPATH", ""))
        if path
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["RESEARCH_OFFLINE_HTML_NETWORK_LOG"] = str(WORKSPACE / "cli-network-events.log")
    environment["RESEARCH_OFFLINE_HTML_GUARD_READY"] = str(WORKSPACE / "cli-guard-ready")
    return environment


def export_report(environment: dict[str, str], report: Path, project: Path, output: Path) -> str:
    command = [
        sys.executable,
        "-m",
        "deep_research",
        "导出网页报告",
        str(report),
        "--sources",
        str(project),
        "--out",
        str(output),
    ]
    ready = Path(environment["RESEARCH_OFFLINE_HTML_GUARD_READY"])
    network_log = Path(environment["RESEARCH_OFFLINE_HTML_NETWORK_LOG"])
    ready.unlink(missing_ok=True)
    network_log.unlink(missing_ok=True)
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=WORKSPACE,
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
    assert ready.is_file(), "正式 CLI 禁网审计守卫未启动"
    assert not network_log.exists(), "正式 CLI 触发了网络 API"
    assert result.returncode == 0, f"正式 CLI 执行失败，退出码：{result.returncode}"
    assert output.is_file(), f"正式 CLI 未生成 HTML：{output}"
    assert "已导出离线 HTML 研究报告" in result.stdout
    return shlex.join(command)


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


def check_page(page: Any) -> dict[str, Any]:
    from playwright.sync_api import expect

    expect(page.locator("#report-content")).to_be_visible()
    expect(page.locator("h1")).to_have_text("夜间公共空间研究")
    expect(page.locator("#report-content > .report-section > h2")).to_have_text(
        ["研究发现", "参考文献", "后续工作"]
    )
    expect(page.locator("#report-content table th")).to_have_text(["观测项", "记录"])
    expect(page.locator("#report-content table td")).to_have_text(
        ["夜间到访", "38 人次", "周五开放", "19:00"]
    )
    expect(page.locator("#report-content pre code")).to_have_text(
        ['print("离线阅读 [99]")', "[1]. [代码示例](<https://example.org/code-only>)"]
    )
    expect(page.locator("#report-content")).to_contain_text(
        "参考条目以外的整理说明，保留 原始编号。"
    )
    expect(page.locator("#report-content")).to_contain_text(
        "条目补注：该记录的采集日期仍需复核。"
    )
    expect(page.locator("#report-content")).to_contain_text("待核验来源仅有纸本记录。")
    expect(page.locator("#report-content")).to_contain_text("原始访谈并非完整代表社区意见。")
    expect(page.locator("#report-content")).to_contain_text("完成回访。")

    missing = page.locator(".missing-citation")
    expect(missing).to_have_text("[9]（缺失来源：报告未提供对应条目）")
    assert SCRIPT_SENTINEL in page.locator("#report-content").inner_text()
    assert IMAGE_SENTINEL in page.locator("#report-content").inner_text()
    assert page.locator("#report-content script").count() == 0
    assert page.evaluate("window.__offlineResearchSmokePwned") is None
    assert page.locator("script[src], link[href], img, iframe, object, embed, source[src]").count() == 0
    assert page.evaluate("navigator.onLine") is False

    ids = page.locator("[id]").evaluate_all("nodes => nodes.map(node => node.id)")
    assert len(ids) == len(set(ids)), "页面含重复锚点"
    hrefs = page.locator('a[href^="#"]').evaluate_all(
        "links => links.map(link => link.getAttribute('href'))"
    )
    assert hrefs and all(unquote(target[1:]) in ids for target in hrefs), "存在悬空内部链接"

    toc_links = page.locator("#toc a[href^='#']")
    assert toc_links.count() >= 3, "页面缺少章节目录"
    toc_round_trips = []
    for index in range(toc_links.count()):
        link = toc_links.nth(index)
        target = link.get_attribute("href")
        assert target and page.locator(target).count() == 1
        link.click()
        assert page.evaluate("location.hash") == target
        expect(page.locator(target)).to_be_in_viewport()
        toc_round_trips.append({"target": target, "label": link.inner_text()})

    citations = page.locator("#report-content a.citation")
    expected_targets = ["#source-1", "#source-2", "#source-1"]
    assert citations.evaluate_all("links => links.map(link => link.getAttribute('href'))") == (
        expected_targets
    )
    citation_ids = citations.evaluate_all("links => links.map(link => link.id)")
    assert all(citation_ids) and len(citation_ids) == len(set(citation_ids))
    backlinks = []
    for index, target in enumerate(expected_targets):
        citation = citations.nth(index)
        expect(citation).to_have_text(f"[{1 if index != 1 else 2}]")
        citation.click()
        assert page.evaluate("location.hash") == target
        source = page.locator(target)
        expect(source).to_be_in_viewport()
        expect(source.locator(".source-excerpt")).to_be_visible()
        backlink = source.locator(f'.backlink[href="#{citation_ids[index]}"]')
        expect(backlink).to_be_visible()
        backlink.click()
        assert page.evaluate("location.hash") == f"#{citation_ids[index]}"
        expect(citation).to_be_in_viewport()
        backlinks.append({"citation": f"#{citation_ids[index]}", "source": target})

    for number, source_data in enumerate(PROJECT["sources"], 1):
        source = page.locator(f"#source-{number}")
        expect(source.locator("h3")).to_contain_text(source_data["title"])
        expect(source.locator(".source-url a")).to_have_attribute("href", source_data["url"])
        expect(source.locator(".source-excerpt")).to_have_text(source_data["text"])

    unused = page.locator("#source-3")
    expect(unused.locator("h3")).to_contain_text("尚未引用的访谈记录")
    expect(unused.locator(".backlinks")).to_contain_text("此来源未在所选章节中引用。")
    assert unused.locator(".backlink").count() == 0
    assert page.locator(".source-card").count() == 3
    return {
        "标题": "夜间公共空间研究",
        "章节目录点击": toc_round_trips,
        "引用来源往返": backlinks,
        "来源数量": 3,
        "缺失来源提示": "通过",
        "原始 HTML 已转义": "通过",
        "表格与代码块": "通过",
        "资源自包含": "通过",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-dir", type=Path, default=ROOT / "evidence" / "research-offline-html",
        help="保存 HTML、截图和验收记录的目录",
    )
    evidence = parser.parse_args().evidence_dir.resolve()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit("当前 Python 环境未安装 Playwright；不会安装依赖或浏览器。") from error

    WORKSPACE.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True, exist_ok=True)
    project_path = WORKSPACE / "project.json"
    report_path = WORKSPACE / "report.md"
    output_path = evidence / "report.html"
    screenshot_path = evidence / "report.png"
    verification_path = evidence / "verification.json"
    notes_path = evidence / "browser-verification.md"
    for artifact in (output_path, screenshot_path, verification_path, notes_path):
        artifact.unlink(missing_ok=True)
    project_path.write_text(json.dumps(PROJECT, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(REPORT, encoding="utf-8")
    original_inputs = {
        project_path: project_path.read_bytes(),
        report_path: report_path.read_bytes(),
    }
    environment = cli_environment()
    export_report(environment, report_path, project_path, output_path)
    assert all(path.read_bytes() == original for path, original in original_inputs.items()), (
        "HTML 导出修改了输入项目或 Markdown 报告"
    )

    page_errors: list[str] = []
    console_errors: list[str] = []
    non_local_requests: list[str] = []
    with sync_playwright() as playwright:
        executable = cached_chromium(playwright)
        browser = playwright.chromium.launch(executable_path=str(executable))
        context = browser.new_context(offline=True, viewport={"width": 1365, "height": 1000})

        def audit_request(route: Any) -> None:
            scheme = urlsplit(route.request.url).scheme
            if scheme in {"file", "data", "about"}:
                route.continue_()
            else:
                non_local_requests.append(route.request.url)
                route.abort()

        context.route("**/*", audit_request)
        page = context.new_page()
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on(
            "console",
            lambda message: console_errors.append(message.text)
            if message.type == "error"
            else None,
        )
        page.goto(output_path.resolve().as_uri(), wait_until="load")
        page_result = check_page(page)
        page.goto(output_path.resolve().as_uri(), wait_until="load")
        page.screenshot(path=str(screenshot_path), full_page=True)
        browser_version = browser.version
        context.close()
        browser.close()

    assert not non_local_requests, f"浏览器发出非本地请求：{non_local_requests}"
    assert not page_errors, f"页面脚本异常：{page_errors}"
    assert not console_errors, f"浏览器控制台错误：{console_errors}"
    assert all(path.read_bytes() == original for path, original in original_inputs.items()), (
        "导出或浏览器阅读修改了输入项目或 Markdown 报告"
    )
    record = {
        "状态": "通过",
        "实测时间": datetime.now(timezone.utc).isoformat(),
        "模式": "真实 Chromium offline=True，通过 file:// 阅读单文件 HTML",
        "浏览器版本": browser_version,
        "浏览器可执行文件": executable.name,
        "正式 CLI 命令（路径已匿名化）": shlex.join(
            [
                "python",
                "-m",
                "deep_research",
                "导出网页报告",
                report_path.name,
                "--sources",
                project_path.name,
                "--out",
                output_path.name,
            ]
        ),
        "HTML": output_path.name,
        "截图": screenshot_path.name,
        "页面验收": page_result,
        "禁网守卫已启用": True,
        "CLI 网络事件": [],
        "浏览器非本地请求": non_local_requests,
        "页面错误": page_errors,
        "控制台错误": console_errors,
        "输入文件字节不变": True,
    }
    verification_path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    notes_path.write_text(
        "# 研究报告 HTML 真实浏览器离线验收\n\n"
        f"- 实测时间：{record['实测时间']}。\n"
        f"- 浏览器：Chromium / Chrome {browser_version}，仅复用现有浏览器，未下载。\n"
        "- 正式 CLI 启用禁网审计；浏览器 offline=True、navigator.onLine=false。\n"
        "- 通过 file:// 阅读，实际点击全部目录、三处引用和精确返回链接。\n"
        "- 全部来源标题、原始网址、本地摘录，以及表格、两段代码块均核对通过。\n"
        "- 缺失来源明确提示，原始 HTML 安全转义；外网请求及页面错误均为零。\n"
        "- 导出及阅读前后，项目 JSON 与 Markdown 输入字节完全不变。\n"
        "- HTML：`report.html`；截图：`report.png`；逐项结果：`verification.json`。\n\n"
        f"## 正式 CLI 命令（路径已匿名化）\n\n```sh\n{record['正式 CLI 命令（路径已匿名化）']}\n```\n\n"
        "演示材料及 example.org 网址均为虚构；本验收不认证来源真实性或研究结论。\n",
        encoding="utf-8",
    )
    print("研究报告离线 HTML 冒烟通过：目录、引用回链、内容安全和零外网请求均通过。")
    print(f"HTML 与截图：{evidence}")
    print(f"导航验收记录：{verification_path}")


if __name__ == "__main__":
    main()
