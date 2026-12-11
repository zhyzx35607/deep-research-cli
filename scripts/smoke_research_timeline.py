"""用真实 CLI 和本地来源站验收研究项目时间线导出。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_TITLE = "社区储能实证记录"
SOURCE_TEXT = (
    "这份本地研究资料记录了社区储能试点的运行结果。参与家庭在加入项目后，"
    "通过分时用电和共享电池降低了高峰时段的电网负荷；项目维护人员还记录了"
    "电池容量、调度安排和每月用电变化，供后续评估研究继续核对。"
)


def command_prefix(installed_cli: bool) -> list[str]:
    if installed_cli:
        executable = shutil.which("deep-research")
        if executable is None:
            raise SystemExit("请先安装 deep-research-cli，再使用 --installed-cli。")
        return [executable]
    environment_path = os.environ.get("PYTHONPATH", "")
    os.environ["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), environment_path) if item
    )
    return [sys.executable, "-m", "deep_research"]


def run_cli(prefix: list[str], arguments: list[str], environment: dict[str, str]) -> str:
    result = subprocess.run(
        [*prefix, *arguments],
        cwd=ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.returncode:
        raise RuntimeError(
            f"CLI 命令失败（退出码 {result.returncode}）：{' '.join(arguments)}\n"
            f"{result.stderr.strip()}"
        )
    return result.stdout


def start_source_server() -> tuple[ThreadingHTTPServer, threading.Thread]:
    class SourceHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = (
                "<!doctype html><html><head><meta charset='utf-8'>"
                f"<title>{SOURCE_TITLE}</title></head><body><main><h1>{SOURCE_TITLE}</h1>"
                f"<p>{SOURCE_TEXT}</p></main></body></html>"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    server = ThreadingHTTPServer(("localhost", 0), SourceHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def verify_markdown(markdown: str, source_url: str, day: str) -> None:
    if day not in markdown:
        raise AssertionError(f"Markdown 时间线中没有实际事件日期 {day}")
    event_types = ("来源添加", "笔记更新", "报告生成")
    for event_type in event_types:
        if event_type not in markdown:
            raise AssertionError(f"Markdown 时间线中缺少“{event_type}”事件")
    positions = [markdown.index(f"· {event_type}") for event_type in event_types]
    if positions != sorted(positions):
        raise AssertionError("时间线事件没有按来源添加、笔记更新、报告生成的先后顺序排列")
    if source_url not in markdown or "](" not in markdown:
        raise AssertionError("Markdown 时间线没有为来源生成可点击链接")
    if SOURCE_TITLE not in markdown or "社区储能" not in markdown:
        raise AssertionError("Markdown 时间线没有带出来源标题或笔记摘录")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-cli", action="store_true", help="使用已安装的命令行程序")
    args = parser.parse_args()

    prefix = command_prefix(args.installed_cli)
    environment = os.environ.copy()
    environment.pop("OPENAI_API_KEY", None)
    server, thread = start_source_server()
    source_url = f"http://localhost:{server.server_port}/community-storage"
    try:
        with tempfile.TemporaryDirectory(prefix="research-timeline-", dir=ROOT) as directory:
            temporary = Path(directory)
            project = temporary / "研究项目.json"
            report = temporary / "研究报告.md"
            timeline = temporary / "研究时间线.md"
            run_cli(
                prefix,
                [
                    "resume",
                    "create",
                    "--project",
                    str(project),
                    "--topic",
                    "社区储能运行效果",
                    "--question",
                    "试点如何影响高峰时段用电？",
                ],
                environment,
            )
            run_cli(
                prefix,
                ["resume", str(project), "--source", source_url],
                environment,
            )
            run_cli(
                prefix,
                ["report-export", str(project), "--out", str(report)],
                environment,
            )

            saved_project = json.loads(project.read_text(encoding="utf-8"))
            if not saved_project.get("sources") or not saved_project.get("resume_session", {}).get("notes"):
                raise AssertionError("真实 CLI 没有保存来源和阶段性笔记")
            today = datetime.now(timezone.utc).date()
            day = today.isoformat()
            run_cli(
                prefix,
                [
                    "research-timeline",
                    str(project),
                    "--from",
                    day,
                    "--to",
                    day,
                    "--out",
                    str(timeline),
                ],
                environment,
            )
            markdown = timeline.read_text(encoding="utf-8")
            verify_markdown(markdown, source_url, day)

            reread_output = run_cli(
                prefix,
                ["research-timeline", str(project), "--from", day, "--to", day],
                environment,
            )
            if reread_output.strip() != markdown.strip():
                raise AssertionError("重新读取项目生成的时间线与 Markdown 文件内容不一致")

            tomorrow = (today + timedelta(days=1)).isoformat()
            excluded_output = run_cli(
                prefix,
                [
                    "research-timeline",
                    str(project),
                    "--from",
                    tomorrow,
                    "--to",
                    tomorrow,
                ],
                environment,
            )
            if any(label in excluded_output for label in ("来源添加", "笔记更新", "报告生成")):
                raise AssertionError("时间线日期范围没有排除范围外的事件")

            print(f"研究时间线冒烟验证通过：{timeline.relative_to(ROOT)}（{day}）")
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


if __name__ == "__main__":
    main()
