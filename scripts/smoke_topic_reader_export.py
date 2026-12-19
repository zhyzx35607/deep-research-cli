"""通过正式 CLI 和真实 Chromium 断网验证专题阅读册导出。"""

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
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
TITLE = "城市降温专题阅读册"
SHARED_CHAPTER = "研究结论"
REPORTS = (
    {
        "title": "街道树荫观察报告",
        "body": "甲报告结论：街道树荫能够改善午后步行环境。",
        "excerpt": "甲报告现场记录：梧桐树荫覆盖的步道温度比无遮阴区域低 3 摄氏度。",
        "source_title": "街道树荫现场记录",
        "url": "https://example.org/topic-reader/street?report=one&source=1",
    },
    {
        "title": "凉屋顶节能比较报告",
        "body": "乙报告结论：浅色屋顶能够减少夏季冷房负荷。",
        "excerpt": "乙报告现场记录：浅色屋顶试验房间在相同条件下节电 12%。",
        "source_title": "凉屋顶节能独立记录",
        "url": "https://example.org/topic-reader/roof?report=two&source=1",
    },
)
NETWORK_GUARD = """\
import os
import sys
from pathlib import Path

def deny_network(event, arguments):
    if event.startswith(("socket.", "urllib.", "http.client.")):
        with Path(os.environ["TOPIC_READER_NETWORK_LOG"]).open("a", encoding="utf-8") as log:
            log.write(event + "\\n")
        raise RuntimeError("专题阅读册冒烟禁止联网")

sys.addaudithook(deny_network)
Path(os.environ["TOPIC_READER_GUARD_READY"]).touch()
"""


def cli_environment(workspace: Path) -> dict[str, str]:
    guard = workspace / "network-guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(NETWORK_GUARD, encoding="utf-8")
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment.pop("OPENAI_API_KEY", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        path
        for path in (str(guard), str(ROOT / "src"), environment.get("PYTHONPATH", ""))
        if path
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["TOPIC_READER_NETWORK_LOG"] = str(workspace / "cli-network-events.log")
    environment["TOPIC_READER_GUARD_READY"] = str(workspace / "cli-guard-ready")
    return environment


def public_text(text: str, workspace: Path) -> str:
    for path, replacement in (
        (str(sys.executable), "$PYTHON"),
        (str(workspace), "$RUN_DIR"),
        (str(ROOT), "$REPO"),
        (str(Path.home()), "$HOME"),
    ):
        text = text.replace(path, replacement)
    return text


def run_cli(
    workspace: Path, environment: dict[str, str], *arguments: str | Path
) -> dict[str, Any]:
    command = [sys.executable, "-m", "deep_research", *map(str, arguments)]
    ready = Path(environment["TOPIC_READER_GUARD_READY"])
    ready.unlink(missing_ok=True)
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=workspace,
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
    assert ready.is_file(), "正式 CLI 未启用禁网守卫"
    assert not Path(environment["TOPIC_READER_NETWORK_LOG"]).exists(), "正式 CLI 尝试联网"
    assert result.returncode == 0, f"正式 CLI 执行失败，退出码：{result.returncode}"
    return {
        "命令": public_text(shlex.join(command), workspace),
        "退出码": result.returncode,
        "标准输出": public_text(result.stdout.strip(), workspace),
        "标准错误": public_text(result.stderr.strip(), workspace),
        "禁网守卫已启用": True,
        "联网尝试": 0,
    }


def write_reports(
    workspace: Path, environment: dict[str, str]
) -> tuple[list[Path], list[dict[str, Any]]]:
    reports = []
    exports = []
    for index, specification in enumerate(REPORTS, 1):
        project = workspace / f"项目{index}.json"
        report = workspace / f"报告{index}.md"
        project.write_text(
            json.dumps(
                {
                    "run_id": f"topic-reader-smoke-{index}",
                    "question": specification["title"],
                    "conclusions": [specification["body"]],
                    "sources": [
                        {
                            "id": "shared-source",
                            "title": specification["source_title"],
                            "authors": ["示例研究组"],
                            "publication_date": "2026-12-01",
                            "url": specification["url"],
                            "text": specification["excerpt"],
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        exports.append(
            run_cli(
                workspace,
                environment,
                "report-export",
                project,
                "--format",
                "markdown",
                "--title",
                specification["title"],
                "--out",
                report,
            )
        )
        assert report.is_file(), f"正式报告导出未生成样例：{report}"
        markdown = report.read_text(encoding="utf-8")
        assert f"## {SHARED_CHAPTER}" in markdown, "样例缺少重名章节"
        assert "[1](#source-shared-source)" in markdown, "样例缺少重名编号及原始来源锚点"
        assert specification["url"].replace("&", "&amp;") in markdown, "样例来源网址错误"
        reports.append(report)
    return reports, exports


def cached_chromium(playwright: Any) -> Path:
    expected = Path(playwright.chromium.executable_path)
    if expected.is_file():
        return expected
    cache = Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"])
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
    raise AssertionError(f"未找到缓存 Chromium 或系统 Chrome；不会下载浏览器：{cache}")


def click_internal(page: Any, link: Any) -> str:
    target = link.get_attribute("href")
    assert target and target.startswith("#") and len(target) > 1, "目录或来源不是内部链接"
    fragment = unquote(target[1:])
    assert page.evaluate(
        "fragment => document.querySelectorAll('[id]').length > 0 "
        "&& [...document.querySelectorAll('[id]')].filter(node => node.id === fragment).length === 1",
        fragment,
    ), f"跳转目标不存在或不唯一：{target}"
    link.click()
    page.wait_for_function(
        "fragment => decodeURIComponent(location.hash.slice(1)) === fragment", arg=fragment
    )
    return target


def owning_report(page: Any, fragment: str, headings: list[Any]) -> int:
    return page.evaluate(
        """({fragment, headings}) => {
            const target = document.getElementById(fragment);
            const contained = headings.map((heading, index) => ({heading, index}))
                .filter(({heading}) => target.contains(heading));
            if (contained.length) return contained.length === 1 ? contained[0].index : -1;
            let owner = -1;
            headings.forEach((heading, index) => {
                if (heading.compareDocumentPosition(target) & Node.DOCUMENT_POSITION_FOLLOWING) {
                    owner = index;
                }
            });
            return owner;
        }""",
        {"fragment": unquote(fragment[1:]), "headings": headings},
    )


def check_page(page: Any) -> dict[str, Any]:
    from playwright.sync_api import expect

    expect(page.locator("h1").first).to_have_text(TITLE)
    identifiers = page.locator("[id]").evaluate_all("nodes => nodes.map(node => node.id)")
    assert identifiers and all(identifiers), "页面缺少有效锚点"
    assert len(identifiers) == len(set(identifiers)), "阅读册包含重复锚点"
    internal_links = page.locator('a[href^="#"]')
    fragments = internal_links.evaluate_all("links => links.map(link => link.getAttribute('href'))")
    assert fragments, "阅读册缺少内部导航"
    assert all(unquote(fragment[1:]) in identifiers for fragment in fragments), "存在悬空内部锚点"
    assert page.locator("script[src], link[href], iframe, object, embed, [src], [srcset]").count() == 0, (
        "单文件阅读册仍依赖外部资源"
    )

    heading_and_body = []
    report_jumps = []
    source_jumps = []
    source_checks = []
    navigation = page.locator("nav a[href^='#']")
    assert navigation.count(), "阅读册缺少总目录"
    headings = [
        page.get_by_role("heading", name=specification["title"], exact=True).first
        for specification in REPORTS
    ]
    heading_handles = [heading.element_handle() for heading in headings]
    for report_index, specification in enumerate(REPORTS):
        heading = headings[report_index]
        expect(heading).to_be_visible()
        body = page.get_by_text(specification["body"], exact=True).first
        expect(body).to_be_visible()
        heading_and_body.extend((heading.element_handle(), body.element_handle()))
        report_link = navigation.filter(has_text=re.compile(re.escape(specification["title"]))).first
        report_target = click_internal(page, report_link)
        assert owning_report(page, report_target, heading_handles) == report_index, (
            f"总目录跳到了另一份报告：{specification['title']}"
        )
        report_jumps.append(report_target)
        cited_paragraph = page.locator("p").filter(has_text=specification["excerpt"]).first
        expect(cited_paragraph).to_be_visible()
        citation = cited_paragraph.locator("a.citation").first
        expect(citation).to_have_text("[1]")
        source_target = click_internal(page, citation)
        assert owning_report(page, source_target, heading_handles) == report_index, (
            f"来源定位跳到了另一份报告：{specification['title']}"
        )
        source_link = page.evaluate(
            """fragment => {
                const target = document.getElementById(fragment);
                const card = target?.closest('.source-card');
                const source = card && [...card.querySelectorAll('a[href]')]
                    .find(link => /^https?:/.test(link.href));
                const title = card?.querySelector('h3')?.textContent
                    .replace(/^\\[\\d+\\]\\s*/, '').trim();
                return source && title ? {url: source.href, title} : null;
            }""",
            unquote(source_target[1:]),
        )
        assert source_link == {
            "url": specification["url"],
            "title": specification["source_title"],
        }, f"同编号来源串到了另一份报告：{specification['title']}：{source_link}"
        source_jumps.append(source_target)
        source_checks.append(
            {
                "报告": specification["title"],
                "引用文本": "[1]",
                "目标": source_target,
                "来源标题": source_link["title"],
                "原始网址": source_link["url"],
                "报告及来源对应": "通过",
            }
        )
    assert page.evaluate(
        "nodes => nodes.every((node, index) => index === 0 || "
        "Boolean(nodes[index - 1].compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING))",
        heading_and_body,
    ), "报告标题、正文或输入顺序被改变"
    assert len(set(report_jumps)) == len(REPORTS), "总目录的报告入口相互冲突"
    assert len(set(source_jumps)) == len(REPORTS), "不同报告的同编号来源没有分别定位"

    chapter_links = navigation.filter(has_text=re.compile(rf"{SHARED_CHAPTER}$"))
    chapter_jumps = []
    for index in range(chapter_links.count()):
        target = chapter_links.nth(index).get_attribute("href")
        if target not in chapter_jumps:
            target = click_internal(page, chapter_links.nth(index))
            assert owning_report(page, target, heading_handles) == len(chapter_jumps), (
                "重名章节跳到了另一份报告"
            )
            chapter_jumps.append(target)
    assert len(chapter_jumps) == len(REPORTS), "重名章节没有独立目录入口"
    assert not set(source_jumps) & set(report_jumps + chapter_jumps), "来源跳到了报告或章节入口"
    return {
        "唯一锚点数": len(identifiers),
        "内部链接数": len(fragments),
        "总目录点击": [
            {"报告": specification["title"], "目标": target, "对应报告": "通过"}
            for specification, target in zip(REPORTS, report_jumps, strict=True)
        ],
        "重名章节点击": [
            {"报告": specification["title"], "章节": SHARED_CHAPTER, "目标": target}
            for specification, target in zip(REPORTS, chapter_jumps, strict=True)
        ],
        "同编号来源点击": source_checks,
    }


def save_evidence(directory: Path, record: dict[str, Any]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "verification.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 专题阅读册真实浏览器离线验收",
        "",
        f"- 实测时间：{record['实测时间']}。",
        f"- 浏览器：{record['浏览器']}；Playwright {record['Playwright 版本']}。",
        "- 复用已安装的真实 Chromium / Chrome；未下载浏览器。",
        "- 两份报告由正式 report-export CLI 从虚构中文项目生成；网址均为 example.org 示例地址。",
        "- 通过正式 topic-reader-export CLI 导出单文件 HTML；原项目和报告的字节完全不变。",
        "- CLI 使用审计禁网守卫；浏览器 offline=True，navigator.onLine=false，以 file:// 打开。",
        "- 实际点击两份报告目录、两处重名章节和两份 [1] 来源，逐项核对所属报告、来源标题与原始网址。",
        "- 外网请求、请求失败、console.error、pageerror、HTTP 5xx 均为 0。外部原文链接不点击。",
        f"- 截图：`{record['截图文件']}`；完整逐次结果见 `verification.json`。",
        "- 临时项目、Markdown 和 HTML 留在运行临时目录，不写入仓库；本记录中的机器路径已脱敏。",
        "",
        "## 正式 CLI 命令",
        "",
        "```sh",
        *(export["命令"] for export in record["正式 CLI 执行"]),
        "```",
        "",
        "## 同编号来源点击核对",
        "",
        "| 报告 | 引用 | 唯一目标 | 来源标题 | 原始网址 |",
        "| --- | --- | --- | --- | --- |",
        *(
            f"| {check['报告']} | {check['引用文本']} | `{check['目标']}` | "
            f"{check['来源标题']} | {check['原始网址']} |"
            for check in record["同编号来源点击"]
        ),
        "",
        "本验收不认证演示来源的真实性，也不认证演示报告结论。",
    ]
    (directory / "browser-verification.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path, help="保存本次真实浏览器截图的路径")
    parser.add_argument("--evidence-dir", type=Path, help="额外保存截图和中文脱敏验收记录的目录")
    arguments = parser.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit("请在当前 Python 环境安装 playwright，并复用现有 Chromium 缓存。") from error

    started_at = datetime.now(timezone.utc).isoformat()
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))
    temporary_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir())).resolve()
    temporary_root.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="topic-reader-export-", dir=temporary_root))
    environment = cli_environment(workspace)
    reports, exports = write_reports(workspace, environment)
    originals = {path: path.read_bytes() for path in workspace.glob("项目*.json")}
    originals.update({path: path.read_bytes() for path in reports})
    output = workspace / "专题阅读册.html"
    exports.append(
        run_cli(
            workspace,
            environment,
            "topic-reader-export",
            *(report.name for report in reports),
            "--title",
            TITLE,
            "--out",
            output.name,
        )
    )
    assert output.is_file(), "正式 CLI 未在指定路径生成阅读册"
    screenshot_root = arguments.evidence_dir or workspace
    screenshot = (arguments.screenshot or screenshot_root / "阅读册.png").resolve()
    screenshot.parent.mkdir(parents=True, exist_ok=True)

    page_errors: list[str] = []
    console_errors: list[str] = []
    external_requests: list[str] = []
    failed_requests: list[str] = []
    server_errors: list[str] = []
    with sync_playwright() as playwright:
        executable = cached_chromium(playwright)
        browser = playwright.chromium.launch(executable_path=str(executable))
        context = browser.new_context(offline=True, viewport={"width": 1440, "height": 1000})
        context.on(
            "request",
            lambda request: external_requests.append(request.url)
            if urlsplit(request.url).scheme not in {"file", "data", "about", "blob"}
            else None,
        )
        context.on(
            "response",
            lambda response: server_errors.append(f"{response.status} {response.url}")
            if 500 <= response.status <= 599
            else None,
        )
        context.on("requestfailed", lambda request: failed_requests.append(request.url))
        page = context.new_page()
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on(
            "console",
            lambda message: console_errors.append(message.text) if message.type == "error" else None,
        )
        page.on("websocket", lambda websocket: external_requests.append(websocket.url))
        page.goto(output.as_uri(), wait_until="load")
        assert page.evaluate("navigator.onLine") is False, "浏览器没有真正进入断网模式"
        navigation_checks = check_page(page)
        page.goto(output.as_uri(), wait_until="load")
        page.screenshot(path=str(screenshot), full_page=True)
        browser_version = browser.version
        context.close()
        browser.close()

    assert not external_requests, f"浏览器尝试访问外网：{external_requests}"
    assert not failed_requests, f"浏览器请求失败：{failed_requests}"
    assert not page_errors, f"页面脚本错误：{page_errors}"
    assert not console_errors, f"浏览器 console.error：{console_errors}"
    assert not server_errors, f"浏览器 HTTP 5xx：{server_errors}"
    assert all(path.read_bytes() == original for path, original in originals.items()), (
        "导出或阅读改变了输入报告或项目的原始字节"
    )
    record = workspace / "navigation-verification.json"
    verification = {
        "结果": "通过",
        "实测时间": started_at,
        "浏览器": f"Chromium {browser_version}",
        "浏览器可执行文件": "$PLAYWRIGHT_CHROMIUM_EXECUTABLE",
        "Playwright 版本": version("playwright"),
        "打开方式": "file:// 断网阅读",
        "浏览器离线": True,
        "navigator.onLine": False,
        "正式 CLI 执行": exports,
        "原输入字节不变": True,
        "输入文件 SHA-256": {
            path.name: hashlib.sha256(original).hexdigest() for path, original in originals.items()
        },
        "输出 HTML SHA-256": hashlib.sha256(output.read_bytes()).hexdigest(),
        **navigation_checks,
        "外网请求": external_requests,
        "请求失败": failed_requests,
        "console.error": console_errors,
        "pageerror": page_errors,
        "HTTP 5xx": server_errors,
        "截图文件": screenshot.name,
        "截图 SHA-256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
    }
    record.write_text(
        json.dumps(verification, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    if arguments.evidence_dir:
        save_evidence(arguments.evidence_dir, verification)
    print("专题阅读册冒烟通过：2 份真实格式报告、顺序与正文、重名章节、同编号来源和唯一锚点。")
    print("Chromium file:// 断网检查通过：输入原字节不变，外网请求、console.error、pageerror、HTTP 5xx 均为 0。")
    print(f"浏览器：Chromium {browser_version}；缓存：{executable}")
    print(f"截图：{screenshot}")
    print(f"导航验证记录：{record}")
    print(f"临时样例与阅读册：{workspace}")


if __name__ == "__main__":
    main()
