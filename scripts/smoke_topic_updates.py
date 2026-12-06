#!/usr/bin/env python3
"""通过真实 CLI 和本地原创站检查主题追踪的增量行为。"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("localhost", 0))
        return int(listener.getsockname()[1])


def _run_cli(*arguments: str, env: dict[str, str]) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "deep_research", *arguments],
        cwd=ROOT,
        check=False,
        env=env,
        text=True,
        capture_output=True,
        timeout=45,
    )
    if result.returncode:
        raise RuntimeError(
            f"CLI 命令失败：{' '.join(arguments)}\n{result.stdout}\n{result.stderr}"
        )
    return result.stdout


def main() -> int:
    with tempfile.TemporaryDirectory(prefix=".topic-smoke-", dir=ROOT) as temporary:
        work = Path(temporary)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
        env.pop("OPENAI_API_KEY", None)
        for arguments in (("--help",), ("topic", "--help"), ("topic", "update", "--help")):
            help_text = _run_cli(*arguments, env=env)
            if "用法：" not in help_text or "选项：" not in help_text:
                raise AssertionError(f"CLI 帮助标题没有使用简体中文：{' '.join(arguments)}")
            if any(label in help_text for label in ("usage:", "options:", "positional arguments:")):
                raise AssertionError(f"CLI 帮助仍包含英文标题：{' '.join(arguments)}")

        articles = work / "articles"
        articles.mkdir()
        shutil.copyfile(
            ROOT / "examples/topic_updates/articles/edge-cache-2026-01.html",
            articles / "edge-cache.html",
        )
        port = _free_port()
        site_log = (work / "site.log").open("w", encoding="utf-8")
        server = subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "examples/topic_updates/site.py"),
                "--port",
                str(port),
                "--content-dir",
                str(articles),
            ],
            cwd=ROOT,
            env=env,
            stdout=site_log,
            stderr=subprocess.STDOUT,
        )
        try:
            base = f"http://localhost:{port}/articles"
            first_url = f"{base}/edge-cache.html"
            for _ in range(50):
                if server.poll() is not None:
                    raise RuntimeError(f"本地资料站提前退出：{(work / 'site.log').read_text(encoding='utf-8')}")
                try:
                    with urlopen(first_url, timeout=1) as response:
                        if response.status == 200:
                            break
                except (OSError, URLError):
                    time.sleep(0.1)
            else:
                raise RuntimeError("本地资料站启动超时")

            topics = work / "topics"
            common = ("--dir", str(topics))
            output = _run_cli(
                "topic", "create", "边缘缓存追踪", "--question", "边缘缓存的增量更新进展",
                "--source", first_url, *common, env=env,
            )
            if "已创建追踪主题" not in output:
                raise AssertionError(f"创建命令未成功：{output}")
            listing = _run_cli("topic", "list", *common, env=env)
            if "边缘缓存追踪" not in listing:
                raise AssertionError(f"列表中没有创建的主题：{listing}")

            _run_cli("topic", "update", "边缘缓存追踪", "--source", first_url, *common, env=env)
            report = topics / "边缘缓存追踪.最新更新.md"
            repeated_brief = report.read_text(encoding="utf-8")
            baseline = json.loads((topics / "边缘缓存追踪.json").read_text(encoding="utf-8"))
            if "没有发现新增来源" not in repeated_brief:
                raise AssertionError("重复来源更新未明确报告无新增")
            if baseline["sources"][0].get("source_date") != "2026-01-14":
                raise AssertionError("来源发布日期未从文章时间元数据保存")

            (articles / "edge-cache-batch-index.html").write_text(
                "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
                "<title>批量索引降低边缘缓存能耗</title>"
                "<time datetime='2026-02-03'>2026 年 2 月 3 日</time>"
                "<h1>批量索引降低边缘缓存能耗</h1>"
                "<p>本地资料站新增记录显示，批量索引让边缘缓存能耗降低百分之十八。"
                "发布团队计划持续测量不同设备上的更新延迟和耗电变化。</p></html>",
                encoding="utf-8",
            )
            second_url = f"{base}/edge-cache-batch-index.html"
            previous_check = json.loads(
                (topics / "边缘缓存追踪.json").read_text(encoding="utf-8")
            )["last_checked_at"]
            output = _run_cli(
                "topic", "update", "边缘缓存追踪",
                "--question", "边缘缓存更新与能耗的进展",
                "--since", "2026-01-01", "--until", "2026-02-28",
                "--source", second_url, "--source", first_url, *common, env=env,
            )
            brief = report.read_text(encoding="utf-8")
            saved = json.loads((topics / "边缘缓存追踪.json").read_text(encoding="utf-8"))
            if "1 个新增来源" not in output:
                raise AssertionError(f"更新没有计入一个新增来源：{output}")
            if "批量索引降低边缘缓存能耗" not in brief or second_url not in brief:
                raise AssertionError("新增文章没有进入更新简报")
            if "来源日期：2026-02-03" not in brief:
                raise AssertionError("新增文章发布日期没有进入更新简报")
            if f"上次检查时间：{previous_check}" not in brief:
                raise AssertionError("更新简报没有记录上次检查时间")
            for heading in ("## 新增来源", "## 相关发现", "## 待继续关注"):
                if heading not in brief:
                    raise AssertionError(f"更新简报缺少栏目：{heading}")
            source_ids = [source["id"] for source in saved["sources"]]
            if len(saved["sources"]) != 2 or saved["updates"][-1]["duplicate_count"] != 1:
                raise AssertionError("主题记录未正确保存新增来源或重复来源计数")
            if len(source_ids) != len(set(source_ids)):
                raise AssertionError("新增来源 ID 与主题中已有来源 ID 冲突")
            if saved["question"] != "边缘缓存更新与能耗的进展":
                raise AssertionError("更新没有保存调整后的追踪问题")
            if saved["since"] != "2026-01-01" or saved["until"] != "2026-02-28":
                raise AssertionError("更新没有保存调整后的来源日期范围")
            if saved["updates"][-1]["new_source_ids"] != [saved["sources"][-1]["id"]]:
                raise AssertionError("更新历史没有记录唯一的新来源 ID")

            output = _run_cli(
                "topic", "update", "边缘缓存追踪",
                "--source", second_url, "--source", first_url, *common, env=env,
            )
            brief = report.read_text(encoding="utf-8")
            repeated = json.loads((topics / "边缘缓存追踪.json").read_text(encoding="utf-8"))
            if "0 个新增来源" not in output or "本次没有发现新增来源" not in brief:
                raise AssertionError("发现新增来源后再次更新没有报告无新增")
            if len(repeated["sources"]) != 2 or repeated["updates"][-1]["new_source_ids"]:
                raise AssertionError("重复更新改变了来源集合或新增来源记录")
            if repeated["updates"][-1]["duplicate_count"] != 2:
                raise AssertionError("重复更新没有将两篇来源都计为已有来源")
            if f"上次检查时间：{saved['last_checked_at']}" not in brief:
                raise AssertionError("重复更新简报没有记录新增发现后的检查时间")
            for heading in ("## 新增来源", "## 相关发现", "## 待继续关注"):
                if heading not in brief:
                    raise AssertionError(f"重复更新简报缺少栏目：{heading}")
            print("通过：真实 CLI 可创建、列出并调整主题；新增来源进入简报，再次更新时正确识别为已有来源。")
            return 0
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
            site_log.close()


if __name__ == "__main__":
    raise SystemExit(main())
