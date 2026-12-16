import json
import os
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from deep_research.resume_session import create_session, save_session

ROOT = Path(__file__).resolve().parents[1]


def _cli_environment(api_url):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    environment["OPENAI_API_KEY"] = "local-test"
    environment["OPENAI_BASE_URL"] = api_url
    return environment


def _run_cli(environment, *args):
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_resume_cli_interrupt_reuses_sources_and_rerun_updates_report(tmp_path):
    source_hits = {"/first": 0, "/second": 0}
    synthesis_calls = 0
    state_lock = threading.Lock()
    synthesis_entered = threading.Event()
    release_synthesis = threading.Event()

    class ResearchServer(BaseHTTPRequestHandler):
        def do_GET(self):
            with state_lock:
                source_hits[self.path] += 1
                visit = source_hits[self.path]
            body = (
                "<!doctype html><html><head><title>研究来源</title></head><body>"
                f"<main><h1>研究来源</h1><p>{self.path} 第 {visit} 次抓取。"
                "这段本地来源正文提供足够长的研究证据，用于验证续跑期间已完成来源不会再次下载，"
                "并确认显式重做问题后仍能将结果写回同一个研究项目。</p></main></body></html>"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            nonlocal synthesis_calls
            self.rfile.read(int(self.headers["Content-Length"]))
            with state_lock:
                synthesis_calls += 1
                call = synthesis_calls
            if call == 2:
                synthesis_entered.set()
                release_synthesis.wait(timeout=20)
            body = json.dumps(
                {"choices": [{"message": {"content": f"本地综合结论第 {call} 次。[1]"}}]}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except BrokenPipeError:
                pass

        def log_message(self, *_):
            pass

        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), ResearchServer)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    environment = _cli_environment(f"{base_url}/v1")
    project = tmp_path / "研究项目.json"
    first_source = f"{base_url}/first"
    second_source = f"{base_url}/second"
    interrupted = None

    try:
        project_data = create_session(
            "本地研究", ["第一个问题是什么？", "第二个问题是什么？"]
        )
        project_data["resume_session"]["pending_sources"] = {}
        save_session(project, project_data)

        interrupted = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "deep_research",
                "resume",
                str(project),
                "--limit",
                "2",
                "--source",
                first_source,
                "--source",
                second_source,
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        if not synthesis_entered.wait(timeout=10):
            interrupted.terminate()
            stdout, stderr = interrupted.communicate(timeout=5)
            raise AssertionError(
                f"第二个问题没有进入综合阶段（来源请求：{source_hits}）：\n{stdout}\n{stderr}"
            )
        interrupted.send_signal(signal.SIGINT)
        try:
            interrupted.wait(timeout=2)
        except subprocess.TimeoutExpired:
            release_synthesis.set()
        stdout, stderr = interrupted.communicate(timeout=10)
        assert interrupted.returncode == 130, (stdout, stderr)
        assert "研究已暂停" in stderr

        saved = json.loads(project.read_text(encoding="utf-8"))
        questions = saved["resume_session"]["question_tree"]["questions"]
        assert [question["status"] for question in questions] == ["answered", "in_progress"]
        assert saved["resume_session"]["pending_sources"]["q2"] == ["source-1", "source-2"]

        custom_report = tmp_path / "自定义研究报告.md"
        _run_cli(environment, "report-export", project, "--out", custom_report)
        initial_report = custom_report.read_text(encoding="utf-8")
        assert "本地综合结论第 1 次。[1]" in initial_report
        assert "本地综合结论第 3 次。[1]" not in initial_report

        resumed = _run_cli(environment, "resume", project)
        assert "复用已保存的 2 个来源" in resumed.stdout
        assert "已将本次续跑内容追加到研究报告" in resumed.stdout
        assert source_hits == {"/first": 2, "/second": 2}
        resumed_custom_report = custom_report.read_text(encoding="utf-8")
        assert "本地综合结论第 1 次。[1]" in resumed_custom_report
        assert "本地综合结论第 3 次。[1]" in resumed_custom_report
        assert "## 续跑新增内容（更新 1）" in resumed_custom_report

        _run_cli(
            environment,
            "resume",
            project,
            "--question",
            "q1",
            "--source",
            first_source,
        )
        saved = json.loads(project.read_text(encoding="utf-8"))
        assert len(saved["sources"]) == 2
        assert [question["status"] for question in saved["resume_session"]["question_tree"]["questions"]] == [
            "answered",
            "answered",
        ]
        assert saved["resume_session"]["notes"][-1]["text"] == "本地综合结论第 4 次。[1]"
        assert source_hits == {"/first": 3, "/second": 2}

        report = tmp_path / "研究报告.md"
        _run_cli(environment, "report-export", project, "--out", report)
        markdown = report.read_text(encoding="utf-8")
        assert "本地综合结论第 4 次。[1]" in markdown
        assert "本地综合结论第 1 次。[1]" in markdown
        assert "本次新增：" in markdown
    finally:
        release_synthesis.set()
        if interrupted is not None and interrupted.poll() is None:
            interrupted.kill()
            interrupted.communicate(timeout=5)
        server.shutdown()
        server_thread.join(timeout=2)
        server.server_close()
