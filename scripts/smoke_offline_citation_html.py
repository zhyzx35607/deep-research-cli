"""通过正式导入与导出入口，断网验证单文件 HTML 及引用往返导航。"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = Path(os.environ.get("TMPDIR", "/tmp")) / "offline-citation-html-smoke"

SOURCE_TEXTS = {
    "01-library-record.txt": "晚间开放后，社区图书馆周三入馆人数增加至 38 人次。\n",
    "02-community-notice.txt": "社区活动室每周五开放至 19:00，居民可免费参加。\n",
    "03-unused-interview.txt": "这份访谈记录尚未纳入报告正文。\n",
}
SCRIPT_SENTINEL = "<script>window.__offlineCitationSmokePwned = true;</script>"
IMAGE_SENTINEL = (
    '<img src="https://example.org/offline-probe.png" '
    'onerror="window.__offlineCitationSmokePwned = true">'
)
CITED_REPORT = f"""# 夜间公共空间研究

## 研究发现

社区图书馆晚间入馆增加 [1]；周五活动使用 [2]，并再次引用 [1]。

| 观测项 | 记录 |
| --- | ---: |
| 夜间到访 | 38 人次 |
| 周五开放 | 19:00 |

## 复核方法

- 核对本地记录
- 保留未引用资料

```python
print("离线阅读 [99]")
```

不可信原始 HTML：{SCRIPT_SENTINEL}

{IMAGE_SENTINEL}
"""
NO_CITATIONS_REPORT = f"""# 夜间公共空间研究（无引用）

## 未引用的观察

本节没有引用标记，但 Markdown 表格和代码仍应正常呈现。

| 项目 | 状态 |
| --- | --- |
| 离线阅读 | 可用 |

```text
无引用示例 [99]
```

不可信原始 HTML：{SCRIPT_SENTINEL}

{IMAGE_SENTINEL}
"""
_NETWORK_GUARD = """\
import os
import sys
from pathlib import Path

def deny_network(event, arguments):
    if event.startswith("socket."):
        with Path(os.environ["OFFLINE_HTML_NETWORK_LOG"]).open("a", encoding="utf-8") as log:
            log.write(event + "\\n")
        raise RuntimeError("离线导出烟测禁止联网")

sys.addaudithook(deny_network)
Path(os.environ["OFFLINE_HTML_GUARD_READY"]).touch()
"""


def _write_fixtures() -> tuple[Path, Path, Path, Path]:
    source_dir = WORKSPACE / "sources"
    source_dir.mkdir(parents=True, exist_ok=True)
    for filename, text in SOURCE_TEXTS.items():
        (source_dir / filename).write_text(text, encoding="utf-8")
    project_path = WORKSPACE / "imported-project.json"
    cited_path = WORKSPACE / "cited-report.md"
    no_citations_path = WORKSPACE / "no-citations-report.md"
    cited_path.write_text(CITED_REPORT, encoding="utf-8")
    no_citations_path.write_text(NO_CITATIONS_REPORT, encoding="utf-8")
    return source_dir, project_path, cited_path, no_citations_path


def _cli_environment() -> dict[str, str]:
    guard_directory = WORKSPACE / "network-guard"
    guard_directory.mkdir(exist_ok=True)
    (guard_directory / "sitecustomize.py").write_text(_NETWORK_GUARD, encoding="utf-8")
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env["PYTHONPATH"] = os.pathsep.join((str(guard_directory), str(ROOT / "src")))
    env["OFFLINE_HTML_NETWORK_LOG"] = str(WORKSPACE / "cli-network-events.log")
    env["OFFLINE_HTML_GUARD_READY"] = str(WORKSPACE / "cli-guard-ready")
    return env


def _run_cli(env: dict[str, str], *args: str | Path) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "deep_research", *map(str, args)]
    ready = Path(env["OFFLINE_HTML_GUARD_READY"])
    ready.unlink(missing_ok=True)
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=WORKSPACE,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)
    assert ready.is_file(), "CLI 禁网守卫未启用"
    assert not Path(env["OFFLINE_HTML_NETWORK_LOG"]).exists(), "CLI 尝试发起外部请求"
    assert result.returncode == 0, f"CLI 执行失败：{result.returncode}"
    return result


def _export(env: dict[str, str], report: Path, project: Path, output: Path) -> None:
    result = _run_cli(
        env, "report-html-export", report, "--sources", project, "--out", output
    )
    assert output.is_file(), f"CLI 未生成文件：{output}"
    assert "已导出离线 HTML 研究报告" in result.stdout


def _check_offline_page(
    page: Any, *, cited: bool, source_texts: list[str], source_titles: list[str]
) -> dict[str, Any]:
    from playwright.sync_api import expect

    expect(page.locator("#report-content")).to_be_visible()
    expect(page.locator("h1")).to_have_text(
        "夜间公共空间研究" if cited else "夜间公共空间研究（无引用）"
    )
    expect(page.locator(".source-card")).to_have_count(len(source_texts))
    assert page.locator("script[src], link[href], img, iframe, object, embed").count() == 0
    assert not page.locator("#report-content script").count()
    assert page.evaluate("window.__offlineCitationSmokePwned") is None
    content = page.locator("#report-content").inner_text()
    assert SCRIPT_SENTINEL in content
    assert IMAGE_SENTINEL in content

    for index, (title, excerpt) in enumerate(zip(source_titles, source_texts, strict=True), 1):
        card = page.locator(f"#source-{index}")
        expect(card.locator("h3")).to_contain_text(title)
        assert " ".join(card.locator(".source-excerpt").inner_text().split()) == " ".join(
            excerpt.split()
        )
        group = "cited-sources" if cited and index <= 2 else "uncited-sources"
        assert page.locator(f"#{group} #source-{index}").count() == 1
        if group == "uncited-sources":
            assert card.locator(".backlink").count() == 0
            expect(card.locator(".backlinks")).to_contain_text("此来源未在所选章节中引用。")

    expect(page.locator("#report-content table")).to_have_count(1)
    expect(page.locator("#report-content th")).to_have_text(
        ["观测项", "记录"] if cited else ["项目", "状态"]
    )
    expect(page.locator("#report-content td")).to_have_text(
        ["夜间到访", "38 人次", "周五开放", "19:00"] if cited else ["离线阅读", "可用"]
    )
    expect(page.locator("#report-content pre code")).to_have_text(
        'print("离线阅读 [99]")' if cited else "无引用示例 [99]"
    )
    if cited:
        expect(page.locator("#report-content ul li")).to_have_text(
            ["核对本地记录", "保留未引用资料"]
        )

    citations = page.locator("#report-content a.citation")
    expected_targets = ["#source-1", "#source-2", "#source-1"] if cited else []
    assert citations.evaluate_all("links => links.map(link => link.getAttribute('href'))") == (
        expected_targets
    )
    citation_ids = citations.evaluate_all("links => links.map(link => link.id)")
    assert len(set(citation_ids)) == len(citation_ids)
    assert all(citation_ids)
    expect(citations).to_have_text(["[1]", "[2]", "[1]"] if cited else [])
    assert page.locator(".backlink").count() == len(expected_targets)
    citation_round_trips = []
    for index, target in enumerate(expected_targets):
        citation_id = citation_ids[index]
        citations.nth(index).click()
        assert page.evaluate("location.hash") == target
        backlink = page.locator(f'{target} .backlink[href="#{citation_id}"]')
        expect(backlink).to_be_visible()
        backlink.click()
        assert page.evaluate("location.hash") == f"#{citation_id}"
        citation_round_trips.append({"citation": f"#{citation_id}", "source": target})

    toc = page.locator("#toc a[href^='#']")
    assert toc.count() >= 2
    toc_round_trips = []
    for index in range(toc.count()):
        link = toc.nth(index)
        target = link.get_attribute("href")
        assert target and page.locator(target).count() == 1
        link.click()
        assert page.evaluate("location.hash") == target
        toc_round_trips.append({"target": target, "label": link.inner_text()})
    return {
        "status": "通过",
        "citation_backlink_round_trips": citation_round_trips,
        "toc_round_trips": toc_round_trips,
        "uncited_source_count": 1 if cited else len(source_texts),
        "saved_excerpts_rendered": True,
        "markdown_table_and_code_rendered": True,
        "raw_html_escaped": True,
    }


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit("请先安装 Playwright，并准备或复用已安装的 Chromium。") from error

    WORKSPACE.mkdir(parents=True, exist_ok=True)
    for pattern in ("*.png", "*.html", "navigation-verification.json", "cli-network-events.log"):
        for artifact in WORKSPACE.glob(pattern):
            artifact.unlink()
    source_dir, project_path, cited_report, no_citations_report = _write_fixtures()
    env = _cli_environment()
    _run_cli(env, "import", source_dir, "--name", "离线引用烟测", "--output", project_path)

    project = json.loads(project_path.read_text(encoding="utf-8"))
    sources = project["sources"]
    assert len(sources) == len(SOURCE_TEXTS)
    source_texts = [source["text"] for source in sources]
    source_titles = [source["title"] for source in sources]
    assert [text.strip() for text in source_texts] == [
        text.strip() for text in SOURCE_TEXTS.values()
    ]
    inputs = {path: path.read_bytes() for path in (project_path, cited_report, no_citations_report)}
    cited_html = WORKSPACE / "cited-report.html"
    no_citations_html = WORKSPACE / "no-citations-report.html"
    _export(env, cited_report, project_path, cited_html)
    _export(env, no_citations_report, project_path, no_citations_html)

    page_errors: list[str] = []
    console_errors: list[str] = []
    remote_requests: list[str] = []
    page_checks = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(offline=True, viewport={"width": 1280, "height": 900})
        context.on(
            "request",
            lambda request: remote_requests.append(request.url)
            if request.url.startswith(("http:", "https:"))
            else None,
        )
        page = context.new_page()
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on(
            "console",
            lambda message: console_errors.append(message.text) if message.type == "error" else None,
        )
        for html_path, cited in ((cited_html, True), (no_citations_html, False)):
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page_checks[html_path.stem] = _check_offline_page(
                page, cited=cited, source_texts=source_texts, source_titles=source_titles
            )
            page.screenshot(path=str(html_path.with_suffix(".png")), full_page=True)
        context.close()
        browser.close()

    assert not remote_requests, f"浏览器发起了外部请求：{remote_requests}"
    assert not page_errors, f"页面脚本错误：{page_errors}"
    assert not console_errors, f"浏览器控制台错误：{console_errors}"
    assert all(path.read_bytes() == original for path, original in inputs.items()), (
        "导出或阅读修改了原始报告或来源 JSON"
    )
    record = {
        "status": "通过",
        "mode": "Chromium 断网打开本地 file:// 单文件 HTML",
        "pages": page_checks,
        "checks": {
            "source_count": len(sources),
            "cli_network_guard_active": True,
            "cli_network_events": [],
            "markdown_and_project_inputs_unchanged": True,
            "remote_requests": remote_requests,
            "page_errors": page_errors,
            "console_errors": console_errors,
        },
    }
    navigation_record = WORKSPACE / "navigation-verification.json"
    navigation_record.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("离线引用 HTML 冒烟通过：两份报告、3 次引用往返，外部请求与页面错误均为 0。")
    print(f"截图与导出文件：{WORKSPACE}")
    print(f"引用导航验证记录：{navigation_record}")


if __name__ == "__main__":
    main()
