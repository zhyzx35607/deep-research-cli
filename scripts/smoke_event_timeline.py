"""从原创本地资料站抓取来源并验收时间线提取、修改和导出。"""

from __future__ import annotations

import argparse
import csv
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
SITE = ROOT / "examples" / "event_timeline" / "site"
EDITED_DESCRIPTION = "人工核对：施工期间临时还书点持续提供服务，具体起止日期不明。"
ARTICLES = (
    "articles/council-decision.html",
    "articles/april-work.html",
    "articles/opening-agenda.html",
    "articles/opening-newsletter.html",
)


def command_prefix(installed_cli: bool) -> list[str]:
    if installed_cli:
        executable = shutil.which("deep-research")
        if executable is None:
            raise SystemExit("请先安装 deep-research-cli，再使用 --installed-cli。")
        return [executable]
    python_path = str(ROOT / "src")
    os.environ["PYTHONPATH"] = os.pathsep.join(
        part for part in (python_path, os.environ.get("PYTHONPATH", "")) if part
    )
    return [sys.executable, "-m", "deep_research"]


def run(prefix: list[str], arguments: list[str], *, env: dict[str, str] | None = None) -> None:
    subprocess.run([*prefix, *arguments], cwd=ROOT, env=env, check=True)


def wait_for_site(url: str, process: subprocess.Popen[bytes]) -> None:
    for _ in range(50):
        if process.poll() is not None:
            raise RuntimeError("本地原创资料站未能启动")
        try:
            with urlopen(url, timeout=1):
                return
        except (OSError, URLError):
            time.sleep(0.1)
    raise RuntimeError("等待本地原创资料站超时")


def check_events(review: dict, saved_run: dict) -> list[dict]:
    events = review.get("events")
    if not isinstance(events, list) or not events:
        raise AssertionError("审阅文件没有提取到事件")
    sources = {source["id"]: source for source in saved_run["sources"]}
    reviewed_sources = {source["id"]: source for source in review["sources"]}
    for event in events:
        source = sources.get(event.get("source_id"))
        if source is None:
            raise AssertionError(f"事件引用了不存在的来源：{event.get('source_id')!r}")
        quote = event.get("quote")
        if not isinstance(quote, str) or not quote or quote not in source.get("text", ""):
            raise AssertionError(f"事件 {event.get('id')!r} 缺少逐字出处摘录")
        source_date = source.get("source_date", "")
        if reviewed_sources[event["source_id"]].get("publication_date", "") != source_date:
            raise AssertionError(f"文章发布日期没有单独保存在时间线来源中：{source['url']}")

    for url in (source["url"] for source in saved_run["sources"]):
        if not url.startswith("http://127.0.0.1:"):
            raise AssertionError(f"实际抓取来源不是本地资料站：{url}")

    expected_events = (
        ("articles/council-decision.html", "2024-01-15"),
        ("articles/april-work.html", "2024-04"),
        ("articles/april-work.html", "2024-06-03"),
        ("articles/opening-agenda.html", "2024-07-11"),
        ("articles/opening-newsletter.html", "2024-07-18"),
    )
    for path, date_text in expected_events:
        source = next(item for item in saved_run["sources"] if item["url"].endswith("/" + path))
        if not any(
            event.get("source_id") == source["id"]
            and event.get("event_date_start") == date_text
            and date_text in event.get("quote", "")
            for event in events
        ):
            raise AssertionError(f"未从 {path} 的原文摘录中提取出 {date_text} 事件日期")

    conflicting = [event for event in events if event.get("event_date_conflict")]
    conflict_dates = {event.get("event_date_start") for event in conflicting}
    conflict_sources = {event.get("source_id") for event in conflicting}
    if len(conflicting) < 2 or conflict_dates != {"2024-07-11", "2024-07-18"}:
        raise AssertionError("没有分别标注两个互相冲突的开放日期说法")
    if len(conflict_sources) < 2:
        raise AssertionError("冲突日期没有分别回链到两个来源")
    if not any(
        event.get("event_date_start") is None
        and "临时还书点" in event.get("quote", "")
        for event in events
    ):
        raise AssertionError("未保留没有具体日期的临时还书点事件")
    for source in saved_run["sources"]:
        if source.get("source_date") and source["source_date"] in {
            event.get("event_date_start") for event in events
        }:
            raise AssertionError("文章发布日期被误作事件日期")
    return events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-cli", action="store_true", help="使用已安装的命令行程序")
    parser.add_argument("--live-model", action="store_true", help="用 OPENAI_API_KEY 配置的模型提取")
    args = parser.parse_args()
    if args.live_model and not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("--live-model 需要 OPENAI_API_KEY，并可使用 OPENAI_BASE_URL/OPENAI_MODEL。")

    prefix = command_prefix(args.installed_cli)
    command_env = os.environ.copy()
    research_env = command_env.copy()
    research_env.pop("OPENAI_API_KEY", None)
    if not args.live_model:
        command_env.pop("OPENAI_API_KEY", None)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"

    with tempfile.TemporaryDirectory(prefix="event-timeline-", dir=ROOT) as temp_dir:
        temporary = Path(temp_dir)
        site_copy = temporary / "site"
        shutil.copytree(SITE, site_copy)
        server = subprocess.Popen(
            [sys.executable, str(ROOT / "examples" / "event_timeline" / "site.py"), "--dir", str(site_copy), "--port", str(port)],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_for_site(base_url + "/", server)
            saved_run_path = temporary / "研究任务.json"
            review_path = temporary / "事件时间线.json"
            markdown_path = temporary / "事件时间线.md"
            csv_path = temporary / "事件时间线.csv"
            run(prefix, ["timeline", "--help"], env=command_env)
            research_arguments = [
                "research",
                "Westhaven 图书馆翻修经过",
                *[argument for article in ARTICLES for argument in ("--source", f"{base_url}/{article}")],
                "--out",
                str(temporary / "研究简报.md"),
                "--bundle",
                str(saved_run_path),
            ]
            run(prefix, research_arguments, env=research_env)
            saved_run = json.loads(saved_run_path.read_text(encoding="utf-8"))
            extraction = ["timeline", str(saved_run_path), "--review", str(review_path)]
            if not args.live_model:
                extraction.append("--offline")
            run(prefix, extraction, env=command_env)
            review = json.loads(review_path.read_text(encoding="utf-8"))
            events = check_events(review, saved_run)

            target = next(
                (
                    event
                    for event in events
                    if event.get("event_date_start") is None
                    and "临时还书点" in event["quote"]
                ),
                None,
            )
            if target is None:
                raise AssertionError("没有找到可人工修改的临时还书点事件")
            target["description"] = EDITED_DESCRIPTION
            review_path.write_text(
                json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            for output_path, output_format in ((markdown_path, "markdown"), (csv_path, "csv")):
                run(
                    prefix,
                    [
                        "timeline",
                        "--review",
                        str(review_path),
                        "--out",
                        str(output_path),
                        "--format",
                        output_format,
                    ],
                    env=command_env,
                )
            markdown = markdown_path.read_text(encoding="utf-8")
            csv_output = csv_path.read_text(encoding="utf-8")
            if EDITED_DESCRIPTION not in markdown or EDITED_DESCRIPTION not in csv_output:
                raise AssertionError("人工修改没有保留在重新导出的文件中")
            csv_rows = list(csv.DictReader(csv_output.splitlines()))
            for event in events:
                if event.get("event_date_start") is None:
                    if event["quote"] not in markdown or "## 日期不明" not in markdown:
                        raise AssertionError("日期不明事件没有保留在 Markdown 的日期不明分组")
                    unknown_row = next(row for row in csv_rows if row["依据摘录"] == event["quote"])
                    if unknown_row["事件日期"] != "日期不明":
                        raise AssertionError("日期不明事件被补成了具体日期")
                source = next(item for item in saved_run["sources"] if item["id"] == event["source_id"])
                if source["url"] not in markdown or source["url"] not in csv_output:
                    raise AssertionError(f"导出缺少来源链接：{source['url']}")
        finally:
            server.terminate()
            server.wait(timeout=10)

    mode = "真实模型提取" if args.live_model else "本地来源句子提取"
    print(f"事件时间线验收通过（{mode}）：本地抓取、日期与出处、人工修改、Markdown 和 CSV 导出。")


if __name__ == "__main__":
    main()
