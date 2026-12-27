"""验收研究报告 HTML 导出在 Chromium 断网环境中的内容与导航。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import traceback
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import escape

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
        {"id": "metadata-only", "title": "", "url": "", "text": ""},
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

另见[开放安排](https://example.org/visitor-note)。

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


def cli_environment(workspace: Path) -> dict[str, str]:
    guard_directory = workspace / "network-guard"
    guard_directory.mkdir()
    (guard_directory / "sitecustomize.py").write_text(NETWORK_GUARD, encoding="utf-8")
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment["PYTHONPATH"] = str(guard_directory)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["RESEARCH_OFFLINE_HTML_NETWORK_LOG"] = str(workspace / "cli-network-events.log")
    environment["RESEARCH_OFFLINE_HTML_GUARD_READY"] = str(workspace / "cli-guard-ready")
    return environment


def export_report(environment: dict[str, str], report: Path, project: Path, output: Path) -> None:
    executable = shutil.which("deep-research", path=environment.get("PATH"))
    if executable is None:
        raise SystemExit("未找到已安装的 deep-research 命令；请先安装项目并激活其环境。")
    command = [
        executable,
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
        cwd=report.parent,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    print(f"正式 CLI 退出码：{result.returncode}", flush=True)
    if result.stdout.strip():
        print(result.stdout.strip(), flush=True)
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr, flush=True)
    assert ready.is_file(), "正式 CLI 禁网审计守卫未启动"
    assert not network_log.exists(), "正式 CLI 触发了网络 API"
    assert result.returncode == 0, f"正式 CLI 执行失败，退出码：{result.returncode}"
    assert output.is_file(), f"正式 CLI 未生成 HTML：{output}"
    assert "已导出离线 HTML 研究报告" in result.stdout
    assert list(output.parent.iterdir()) == [output], "正式 CLI 必须仅生成一个自包含 HTML 文件"


def existing_chromium_candidates(playwright: Any) -> list[Path]:
    expected = Path(playwright.chromium.executable_path)
    candidates = [expected] if expected.is_file() else []
    cache = Path(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))
    )
    candidates.extend(
        sorted(
            cache.glob("chromium-*/chrome-linux*/chrome"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
    )
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if executable := shutil.which(name):
            candidates.append(Path(executable))
    return list(dict.fromkeys(candidates))


@contextmanager
def chromium_runtime(playwright_manager: Any) -> Iterator[Any]:
    with tempfile.TemporaryDirectory(prefix="research-offline-html-browser-") as directory:
        original_directory = Path.cwd()
        try:
            os.chdir(directory)
            playwright = playwright_manager.start()
        finally:
            os.chdir(original_directory)
        try:
            yield playwright
        finally:
            playwright.stop()


def chromium_environment(workspace: Path, evidence: Path) -> dict[str, str]:
    environment = {**os.environ, "TMPDIR": "."}
    if sys.platform != "linux":
        return environment

    try:
        from pylopdf_fonts_zh_cn import sans_path
    except ImportError as error:
        raise AssertionError(
            "Linux 浏览器烟测缺少开发字体依赖 pylopdf-fonts-zh-cn；"
            "请先运行 pip install -e '.[dev]'。烟测不会下载字体。"
        ) from error
    font_path = Path(sans_path()).resolve()
    assert font_path.is_file(), f"开发字体依赖未提供本地字体：{font_path}"
    fontconfig_directory = workspace / "fontconfig"
    fontconfig_directory.mkdir()
    font_cache = fontconfig_directory / "cache"
    font_cache.mkdir()
    browser_cache = workspace / "browser-cache"
    browser_cache.mkdir()
    inherited_configuration = environment.get("FONTCONFIG_FILE") or "fonts.conf"
    configuration = (
        '<?xml version="1.0"?>\n<fontconfig>\n'
        f"  <cachedir>{escape(str(font_cache))}</cachedir>\n"
        f'  <include ignore_missing="no">{escape(inherited_configuration)}</include>\n'
        f"  <dir>{escape(str(font_path.parent))}</dir>\n"
        "</fontconfig>\n"
    )
    configuration_path = fontconfig_directory / "browser-fonts.conf"
    configuration_path.write_text(configuration, encoding="utf-8")
    environment["FONTCONFIG_FILE"] = str(configuration_path)
    environment["XDG_CACHE_HOME"] = str(browser_cache)
    shutil.copyfile(configuration_path, evidence / "browser-fonts.conf")
    (evidence / "browser-fonts.json").write_text(
        json.dumps(
            {
                "字体包": "pylopdf-fonts-zh-cn",
                "字体文件": str(font_path),
                "字体 SHA256": hashlib.sha256(font_path.read_bytes()).hexdigest(),
                "继承 Fontconfig 配置": inherited_configuration,
                "FONTCONFIG_PATH": environment.get("FONTCONFIG_PATH"),
                "FONTCONFIG_FILE": environment["FONTCONFIG_FILE"],
                "XDG_CACHE_HOME": environment["XDG_CACHE_HOME"],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    print(f"浏览器附加本地字体：{font_path}", flush=True)
    return environment


def launch_existing_chromium(playwright: Any, environment: dict[str, str]) -> tuple[Any, Path]:
    from playwright.sync_api import Error as PlaywrightError

    candidates = existing_chromium_candidates(playwright)
    if not candidates:
        cache = os.environ.get(
            "PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright")
        )
        raise AssertionError(f"未找到现有 Chromium/Chrome；不会下载浏览器：{cache}")

    failures: list[str] = []
    for executable in candidates:
        try:
            browser = playwright.chromium.launch(
                executable_path=str(executable.resolve()), env=environment
            )
            return browser, executable
        except (OSError, PlaywrightError) as error:
            failures.append(f"{executable}: {error}")
    raise AssertionError("无法启动任何现有 Chromium/Chrome：\n" + "\n".join(failures))


def annotate_ci(level: str, message: str) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        escaped = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::{level}::{escaped}", flush=True)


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
    styles = page.locator("style, [style]").evaluate_all(
        "nodes => nodes.map(node => node.tagName === 'STYLE' "
        "? node.textContent : node.getAttribute('style')).join('\\n')"
    )
    assert styles and not re.search(r"@import\b|url\s*\(", styles, re.IGNORECASE), (
        "页面 CSS 不得加载外部样式、图片或字体"
    )
    assert page.evaluate("navigator.onLine") is False
    expect(page.get_by_role("link", name="开放安排", exact=True)).to_have_attribute(
        "href", "https://example.org/visitor-note"
    )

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

    for number, source_data in enumerate(PROJECT["sources"][:3], 1):
        source = page.locator(f"#source-{number}")
        expect(source.locator("h3")).to_contain_text(source_data["title"])
        expect(source.locator(".source-url a")).to_have_attribute("href", source_data["url"])
        expect(source.locator(".source-excerpt")).to_have_text(source_data["text"])

    unused = page.locator("#source-3")
    expect(unused.locator("h3")).to_contain_text("尚未引用的访谈记录")
    expect(unused.locator(".backlinks")).to_contain_text("此来源未在所选章节中引用。")
    assert unused.locator(".backlink").count() == 0
    incomplete = page.locator("#source-4")
    incomplete.scroll_into_view_if_needed()
    expect(incomplete.locator("h3")).to_have_text("[4] metadata-only")
    expect(incomplete.locator("h3")).to_be_visible()
    expect(incomplete.locator(".source-url")).to_have_text("未保存原文链接。")
    expect(incomplete.locator(".source-url")).to_be_visible()
    expect(incomplete.locator(".source-empty")).to_have_text("此来源未保存正文摘录。")
    expect(incomplete.locator(".source-empty")).to_be_visible()
    assert incomplete.locator(".source-url a, .source-excerpt").count() == 0
    assert page.locator(".source-card").count() == 4
    return {
        "标题": "夜间公共空间研究",
        "章节目录点击": toc_round_trips,
        "引用来源往返": backlinks,
        "来源数量": 4,
        "缺失来源提示": "通过",
        "缺标题、网址与摘录降级显示": "通过",
        "外部原文及正文链接保留": "通过",
        "原始 HTML 已转义": "通过",
        "表格与代码块": "通过",
        "资源自包含": "通过",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-dir", type=Path,
        help="保存 HTML、屏幕/打印截图、PDF 和验收记录；默认在 TMPDIR 新建目录",
    )
    arguments = parser.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit("当前 Python 环境未安装 Playwright；不会安装依赖或浏览器。") from error

    evidence = (
        arguments.evidence_dir.resolve()
        if arguments.evidence_dir
        else Path(tempfile.mkdtemp(prefix="research-offline-html-evidence-"))
    )
    evidence.mkdir(parents=True, exist_ok=True)
    output_path = evidence / "report.html"
    screenshot_path = evidence / "report.png"
    print_screenshot_path = evidence / "report-print.png"
    pdf_path = evidence / "report.pdf"
    pdf_text_path = evidence / "report-pdf-text.txt"
    verification_path = evidence / "verification.json"
    browser_runtime_path = evidence / "browser-runtime.json"
    notes_path = evidence / "browser-verification.md"
    for artifact in (
        output_path, screenshot_path, print_screenshot_path, pdf_path, verification_path, notes_path,
        browser_runtime_path,
        pdf_text_path, evidence / "browser-fonts.conf", evidence / "browser-fonts.json",
    ):
        artifact.unlink(missing_ok=True)
    page_errors: list[str] = []
    console_errors: list[str] = []
    non_local_requests: list[str] = []
    with tempfile.TemporaryDirectory(prefix="research-offline-html-smoke-") as directory:
        workspace = Path(directory)
        project_path = workspace / "project.json"
        report_path = workspace / "report.md"
        export_directory = workspace / "export"
        export_directory.mkdir()
        project_path.write_text(
            json.dumps(PROJECT, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        report_path.write_text(REPORT, encoding="utf-8")
        shutil.copyfile(project_path, evidence / "project.json")
        shutil.copyfile(report_path, evidence / "report.md")
        ci_workspace = Path(tempfile.gettempdir()).resolve() / "research-offline-html-smoke"
        if evidence == ci_workspace / "evidence":
            shutil.copyfile(project_path, ci_workspace / "project.json")
            shutil.copyfile(report_path, ci_workspace / "report.md")
        original_inputs = {
            project_path: project_path.read_bytes(),
            report_path: report_path.read_bytes(),
        }
        environment = cli_environment(workspace)
        exported_html = export_directory / "report.html"
        export_report(environment, report_path, project_path, exported_html)
        assert all(path.read_bytes() == original for path, original in original_inputs.items()), (
            "HTML 导出修改了输入项目或 Markdown 报告"
        )
        shutil.copyfile(exported_html, output_path)
        browser_environment = chromium_environment(workspace, evidence)

        with chromium_runtime(sync_playwright()) as playwright:
            from playwright.sync_api import expect
            from pypdf import PdfReader

            browser, executable = launch_existing_chromium(playwright, browser_environment)
            browser_version = browser.version
            browser_executable = str(executable.resolve())
            print(f"实际浏览器：{browser_executable}", flush=True)
            print(f"实际浏览器版本：{browser_version}", flush=True)
            annotate_ci("notice", f"实际浏览器：{browser_executable}\n版本：{browser_version}")
            browser_runtime_path.write_text(
                json.dumps(
                    {"浏览器可执行文件": browser_executable, "浏览器版本": browser_version},
                    ensure_ascii=False,
                    indent=2,
                ) + "\n",
                encoding="utf-8",
            )
            context = browser.new_context(offline=True, viewport={"width": 1365, "height": 1000})

            def audit_request(route: Any) -> None:
                if urlsplit(route.request.url).scheme in {"file", "data", "about"}:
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
            page.emulate_media(media="print")
            assert page.evaluate("matchMedia('print').matches")
            expect(page.locator(".sidebar")).not_to_be_visible()
            expect(page.locator("footer")).not_to_be_visible()
            expect(page.locator("h1")).to_be_visible()
            expect(page.locator("#report-content table")).to_be_visible()
            for source in page.locator(".source-card").all():
                expect(source).to_be_visible()
            page.screenshot(path=str(print_screenshot_path), full_page=True)
            pdf_bytes = page.pdf(path=str(pdf_path), format="A4", print_background=True)
            assert pdf_bytes.startswith(b"%PDF-"), "打印未生成有效 PDF"
            pdf = PdfReader(pdf_path)
            extracted_text = "\n".join(part.extract_text() or "" for part in pdf.pages)
            pdf_text_path.write_text(extracted_text, encoding="utf-8")
            pdf_text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", extracted_text))
            for required in (
                "夜间公共空间研究", "观测项", "38人次", "https://example.org/library-record",
                "metadata-only", "未保存原文链接。", "此来源未保存正文摘录。",
            ):
                assert required in pdf_text, f"打印 PDF 缺少正文或来源信息：{required}"
            page_result["打印媒体与 PDF"] = {"状态": "通过", "PDF 页数": len(pdf.pages)}
            for screenshot in (screenshot_path, print_screenshot_path):
                assert screenshot.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
            context.close()
            browser.close()

        assert all(path.read_bytes() == original for path, original in original_inputs.items()), (
            "导出或浏览器阅读修改了输入项目或 Markdown 报告"
        )

    assert not non_local_requests, f"浏览器发出非本地请求：{non_local_requests}"
    assert not page_errors, f"页面脚本异常：{page_errors}"
    assert not console_errors, f"浏览器控制台错误：{console_errors}"
    record = {
        "状态": "通过",
        "实测时间": datetime.now(timezone.utc).isoformat(),
        "模式": "真实 Chromium offline=True，通过 file:// 阅读单文件 HTML",
        "浏览器版本": browser_version,
        "浏览器可执行文件": browser_executable,
        "正式 CLI 命令（路径已匿名化）": shlex.join(
            [
                "deep-research",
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
        "打印截图": print_screenshot_path.name,
        "打印 PDF": pdf_path.name,
        "PDF 提取文本": pdf_text_path.name,
        "单文件 HTML 输出": True,
        "页面验收": page_result,
        "禁网守卫已启用": True,
        "CLI 使用已安装入口（未注入源码路径）": True,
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
        "- 缺失来源明确提示；缺标题、网址与摘录的来源显示降级信息，不伪造内容。\n"
        "- 原始 HTML 安全转义；不加载远程脚本、样式或字体；外网请求及页面错误均为零。\n"
        "- print 媒体隐藏导航侧栏及页脚，保留正文、表格和来源；实际打印 PDF 并核对文本。\n"
        "- 导出及阅读前后，项目 JSON 与 Markdown 输入字节完全不变。\n"
        "- HTML：`report.html`；截图：`report.png`、`report-print.png`；打印：`report.pdf`。\n"
        "- 逐项结果：`verification.json`；测试输入在临时目录生成，脱敏副本保存在验收目录。\n\n"
        f"## 正式 CLI 命令（路径已匿名化）\n\n```sh\n{record['正式 CLI 命令（路径已匿名化）']}\n```\n\n"
        "正文、已保存摘录、目录和内部引用可断网使用；外部来源原文链接离线不可访问，仍需网络。\n"
        "演示材料及 example.org 网址均为虚构；本验收不认证来源真实性或研究结论。\n",
        encoding="utf-8",
    )
    print("研究报告离线 HTML 冒烟通过：目录、引用回链、缺字段、打印及零外网请求均通过。")
    print(f"HTML、屏幕/打印截图与 PDF：{evidence}")
    print(f"导航验收记录：{verification_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        annotate_ci("error", traceback.format_exc())
        raise
