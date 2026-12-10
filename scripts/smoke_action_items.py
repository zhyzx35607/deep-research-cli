"""从本地研究网页到已引用 Markdown 的 CLI 行动项冒烟验证。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = """<!doctype html>
<html lang="zh-CN"><head><title>城市树荫研究简报</title></head>
<body><h1>城市树荫研究简报</h1>
<p>研究发现，连续树荫步道可降低夏季行人暴露于高温的时间。试点城市应先绘制人行道树荫缺口地图，再优先补齐公交站和学校周边的遮阴设施。</p>
</body></html>"""


class _ResearchPage(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *args: object) -> None:
        pass


def _run_cli(*args: object) -> str:
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if value
    )
    result = subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    return result.stdout


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ResearchPage)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix=".action-items-smoke-", dir=ROOT) as temp:
            temp_dir = Path(temp)
            project = temp_dir / "研究项目.json"
            markdown_path = temp_dir / "行动清单.md"
            source_url = f"http://127.0.0.1:{server.server_port}/study"

            _run_cli(
                "resume", "create", "--project", project,
                "--topic", "城市热风险与树荫步道",
                "--question", "确定树荫步道试点的优先工作",
            )
            _run_cli("resume", project, "--source", source_url)

            saved = json.loads(project.read_text(encoding="utf-8"))
            assert len(saved["sources"]) == 1
            source = saved["sources"][0]
            assert source["title"] == "城市树荫研究简报"
            assert source["url"] == source_url
            assert len(saved["resume_session"]["notes"]) == 1
            assert source["id"] in saved["resume_session"]["notes"][0]["source_ids"]

            title = "绘制公交站与学校周边的树荫缺口地图"
            _run_cli(
                "actions", "add", project, title,
                "--from-note", "note-1",
                "--description", "先完成步道与重点站点的现场盘点。",
                "--priority", "高",
                "--assignee", "城市规划组",
                "--due-date", "2027-01-20",
            )
            saved = json.loads(project.read_text(encoding="utf-8"))
            item = saved["action_items"][0]
            action_id = item["id"]
            assert item["source_ids"] == [source["id"]]
            assert "连续树荫步道" in item["conclusion"]
            assert item["status"] == "open"
            assert item["priority"] == "high"

            _run_cli(
                "actions", "edit", project, action_id,
                "--assignee", "步行环境项目组",
                "--due-date", "2027-01-31",
            )
            todo = _run_cli("actions", "list", project, "--status", "待办")
            assert title in todo and source["id"] in todo
            _run_cli("actions", "status", project, action_id, "进行中")
            in_progress = _run_cli("actions", "list", project, "--status", "进行中")
            assert title in in_progress
            _run_cli("actions", "done", project, action_id)
            completed = _run_cli("actions", "list", project, "--status", "已完成")
            remaining = _run_cli("actions", "list", project, "--status", "待办")
            assert title in completed and source["id"] in completed
            assert title not in remaining

            _run_cli(
                "actions", "export", project,
                "--status", "已完成", "--out", markdown_path,
            )
            markdown = markdown_path.read_text(encoding="utf-8")
            assert title in markdown
            assert "步行环境项目组" in markdown and "2027-01-31" in markdown
            assert f"#source-{source['id']}" in markdown
            assert f"]({source_url})" in markdown
            assert "城市树荫研究简报" in markdown

            reopened = _run_cli("resume", project)
            assert "行动进度：共 1 项，0 项待办，0 项进行中，1 项已完成。" in reopened
            saved = json.loads(project.read_text(encoding="utf-8"))
            item = saved["action_items"][0]
            assert item["status"] == "done"
            assert item["assignee"] == "步行环境项目组"
            assert item["due_date"] == "2027-01-31"
            assert item["source_ids"] == [source["id"]]

            print("冒烟验证通过：研究项目、来源笔记、引用行动项、状态筛选、重启持久化与 Markdown 回跳均正常。")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
