#!/usr/bin/env python3
"""Run the feed inbox through its installed CLI against local and public feeds."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FEED = "https://www.nasa.gov/feed/"


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _command(*arguments: str, env: dict[str, str]) -> str:
    executable = shutil.which("deep-research", path=env.get("PATH"))
    command = [executable] if executable else [sys.executable, "-m", "deep_research"]
    print(f"$ {shlex.join([*command, *arguments])}")
    result = subprocess.run(
        [*command, *arguments],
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
    print(result.stdout, end="")
    return result.stdout


def _wait_for_site(process: subprocess.Popen[str], url: str) -> None:
    for _ in range(50):
        if process.poll() is not None:
            raise RuntimeError("示例 HTTP 服务提前退出")
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, URLError):
            time.sleep(0.1)
    raise RuntimeError("示例 HTTP 服务启动超时")


def _local_acceptance(work: Path, env: dict[str, str]) -> None:
    site_dir = work / "site"
    shutil.copytree(ROOT / "examples/feed_inbox/site", site_dir)
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    for feed_path in [*site_dir.glob("*.rss"), *site_dir.glob("*.atom")]:
        content = feed_path.read_text(encoding="utf-8")
        feed_path.write_text(
            content.replace("http://127.0.0.1:8766/", f"{base}/"), encoding="utf-8"
        )
    site_log = (work / "site.log").open("w", encoding="utf-8")
    server = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "examples/feed_inbox/site.py"),
            "--port",
            str(port),
            "--dir",
            str(site_dir),
        ],
        cwd=ROOT,
        env=env,
        stdout=site_log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    print(
        f"本地原创 HTTP 服务：{base}，服务目录 {site_dir}，"
        "提供 RSS、Atom 和文章正文页面。"
    )
    try:
        _wait_for_site(server, f"{base}/research.rss")
        project_path = work / "research.json"
        brief_path = work / "research.md"
        _command(
            "research",
            "社区储能研究",
            "--source",
            f"{base}/articles/river-storage.html",
            "--out",
            str(brief_path),
            "--bundle",
            str(project_path),
            env=env,
        )

        _command(
            "feed",
            "add",
            f"{base}/research.rss",
            "--name",
            "河湾能源研究站",
            "--run",
            str(project_path),
            env=env,
        )
        _command(
            "feed",
            "add",
            f"{base}/research.atom",
            "--run",
            str(project_path),
            env=env,
        )
        listing = _command("feed", "list", "--run", str(project_path), env=env)
        if "feed-1\t河湾能源研究站" not in listing or "feed-2\t" not in listing:
            raise AssertionError(f"RSS 和 Atom 订阅未同时列出：{listing}")

        first = _command(
            "feed",
            "update",
            "--run",
            str(project_path),
            "--subscription",
            "feed-1",
            env=env,
        )
        if "新增 2 篇文章" not in first:
            raise AssertionError(f"首次 RSS 更新应新增两篇文章：{first}")
        repeated = _command(
            "feed",
            "update",
            "--run",
            str(project_path),
            "--subscription",
            "feed-1",
            env=env,
        )
        if "新增 0 篇文章" not in repeated:
            raise AssertionError(f"重复 RSS 更新不应新增文章：{repeated}")

        title_match = _command(
            "feed",
            "entries",
            "--run",
            str(project_path),
            "--subscription",
            "feed-1",
            "--keyword",
            "丘陵公交换电场站",
            env=env,
        )
        summary_match = _command(
            "feed",
            "entries",
            "--run",
            str(project_path),
            "--subscription",
            "feed-1",
            "--keyword",
            "居民用电",
            env=env,
        )
        if "丘陵公交换电场站的年度运行记录" not in title_match:
            raise AssertionError(f"标题关键词未命中：{title_match}")
        if (
            "Thu, 19 Nov 2026 13:30:00 GMT" not in title_match
            or "班次、充电窗口和维护安排" not in title_match
            or f"{base}/articles/hillside-transit.html" not in title_match
        ):
            raise AssertionError(f"订阅条目未展示发布日期、摘要和原链接：{title_match}")
        if "河湾储能站完成首轮电网调峰观察" not in summary_match:
            raise AssertionError(f"摘要关键词未命中：{summary_match}")
        if "更新时未读取链接全文" not in title_match:
            raise AssertionError("CLI 未说明更新时只读取订阅元数据")

        atom = _command(
            "feed",
            "update",
            "--run",
            str(project_path),
            "--subscription",
            "feed-2",
            "--keyword",
            "运行边界",
            env=env,
        )
        if "新增 1 篇文章" not in atom or "长时储能示范项目公布运行边界" not in atom:
            raise AssertionError(f"Atom 更新未读取到预期条目：{atom}")

        shutil.copyfile(
            ROOT / "examples/feed_inbox/site/research.after.rss",
            site_dir / "research.rss",
        )
        updated_feed_path = site_dir / "research.rss"
        print(
            f"替换本地 RSS：{ROOT / 'examples/feed_inbox/site/research.after.rss'} "
            f"-> {updated_feed_path}；将示例主机地址改写为 {base}。"
        )
        updated_feed = updated_feed_path.read_text(encoding="utf-8")
        updated_feed_path.write_text(
            updated_feed.replace("http://127.0.0.1:8766/", f"{base}/"),
            encoding="utf-8",
        )
        with urlopen(f"{base}/research.rss", timeout=5) as response:
            served_feed = response.read().decode("utf-8")
        if "储能电池回收成本研究补充拆解数据" not in served_feed:
            raise AssertionError("HTTP 服务未提供追加文章后的 RSS 内容")
        appended = _command(
            "feed",
            "update",
            "--run",
            str(project_path),
            "--subscription",
            "feed-1",
            env=env,
        )
        if (
            "新增 1 篇文章" not in appended
            or "储能电池回收成本研究补充拆解数据" not in appended
            or "河湾储能站完成首轮电网调峰观察" in appended
        ):
            raise AssertionError(f"追加 RSS 后未只突出唯一新增文章：{appended}")
        newest = _command(
            "feed",
            "entries",
            "--run",
            str(project_path),
            "--subscription",
            "feed-1",
            "--new",
            env=env,
        )
        if "储能电池回收成本研究补充拆解数据" not in newest or "丘陵公交" in newest:
            raise AssertionError(f"--new 未限制为本次新增条目：{newest}")
        selected_entry = re.search(r"^\[(entry-\d+)\]", newest, re.MULTILINE)
        if selected_entry is None:
            raise AssertionError(f"--new 输出缺少可导入的条目标识：{newest}")
        history = _command(
            "feed",
            "entries",
            "--run",
            str(project_path),
            "--subscription",
            "feed-1",
            env=env,
        )
        if not all(
            title in history
            for title in (
                "河湾储能站完成首轮电网调峰观察",
                "丘陵公交换电场站的年度运行记录",
                "储能电池回收成本研究补充拆解数据",
            )
        ):
            raise AssertionError(f"二次更新后历史条目未保留：{history}")

        removed_atom = _command(
            "feed", "remove", "feed-2", "--run", str(project_path), env=env
        )
        if "缓存条目已删除" not in removed_atom:
            raise AssertionError(f"移除 Atom 订阅未报告删除缓存：{removed_atom}")
        remaining = _command("feed", "list", "--run", str(project_path), env=env)
        if "feed-2" in remaining or "feed-1\t" not in remaining:
            raise AssertionError(f"移除 Atom 后订阅列表错误：{remaining}")

        imported = _command(
            "feed",
            "import",
            "--run",
            str(project_path),
            "--entry",
            selected_entry.group(1),
            env=env,
        )
        if "已加入来源 [source-2]" not in imported or "已抓取链接正文" not in imported:
            raise AssertionError(f"文章没有沿现有抓取流程追加为 source-2：{imported}")
        project = json.loads(project_path.read_text(encoding="utf-8"))
        if [source["id"] for source in project["sources"]] != ["source-1", "source-2"]:
            raise AssertionError("导入后的来源编号未沿用原有序号")
        source = project["sources"][1]
        if "模组分选、材料处理" not in source["text"]:
            raise AssertionError("导入来源未包含文章正文")
        if "新增的拆解数据覆盖" in source["text"]:
            raise AssertionError("导入结果将订阅摘要误当成了文章正文")

        reference = _command(
            "brief-export",
            str(project_path),
            "--source",
            "source-2",
            "--out",
            str(work / "reference.md"),
            env=env,
        )
        markdown = (work / "reference.md").read_text(encoding="utf-8")
        if "回收成本研究补充拆解数据" not in markdown or source["url"] not in markdown:
            raise AssertionError(f"研究引用未包含导入的文章与原链接：{reference}{markdown}")

        removed_rss = _command(
            "feed", "remove", "feed-1", "--run", str(project_path), env=env
        )
        if "缓存条目已删除" not in removed_rss:
            raise AssertionError(f"移除 RSS 订阅未报告删除缓存：{removed_rss}")
        empty_listing = _command("feed", "list", "--run", str(project_path), env=env)
        if "尚无订阅" not in empty_listing:
            raise AssertionError(f"移除 RSS 后订阅列表应为空：{empty_listing}")
        inbox = json.loads(Path(f"{project_path}.feeds.json").read_text(encoding="utf-8"))
        saved_project = json.loads(project_path.read_text(encoding="utf-8"))
        if inbox["subscriptions"] or inbox["entries"]:
            raise AssertionError("移除 RSS 订阅后收件箱缓存未清空")
        if [source["id"] for source in saved_project["sources"]] != ["source-1", "source-2"]:
            raise AssertionError("移除订阅时不应删除已导入研究来源")
        print("本地真实 CLI 验收通过：RSS、Atom、筛选、重复更新、新文章、正文导入、来源编号、引用和移除。")
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
        site_log.close()


def _public_acceptance(work: Path, env: dict[str, str]) -> None:
    request = Request(
        PUBLIC_FEED,
        headers={"User-Agent": "deep-research-feed-inbox-smoke/1.0"},
    )
    try:
        with urlopen(request, timeout=25) as response:
            if response.status != 200:
                print(
                    f"公开订阅源联网验证未完成：{PUBLIC_FEED} 返回 HTTP {response.status}。"
                )
                return
            response.read(1024)
    except (OSError, URLError) as error:
        print(f"公开订阅源联网验证未完成：无法访问 {PUBLIC_FEED}（{error}）。")
        return

    project_path = work / "public-feed.json"
    project_path.write_text(
        json.dumps({"topic": "公开订阅源联网冒烟", "sources": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    _command(
        "feed", "add", PUBLIC_FEED, "--run", str(project_path), env=env
    )
    output = _command("feed", "update", "--run", str(project_path), env=env)
    state = json.loads(Path(f"{project_path}.feeds.json").read_text(encoding="utf-8"))
    entries = state["entries"]
    if not entries:
        raise AssertionError(f"公开订阅源没有返回可读条目：{output}")
    title = entries[0]["title"]
    print(
        f"公开订阅源联网冒烟通过：{PUBLIC_FEED}，读取 {len(entries)} 篇文章，"
        f"首篇标题为《{title}》。"
    )


def main() -> int:
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if part
    )
    with tempfile.TemporaryDirectory(prefix="feed-inbox-smoke-") as temporary:
        work = Path(temporary)
        _local_acceptance(work, env)
        _public_acceptance(work, env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
