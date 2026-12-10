import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
REPORT = ROOT / "examples" / "offline_report_site" / "report.md"


def _run_cli(project: Path, report: Path, output: Path) -> None:
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, env.get("PYTHONPATH", "")) if path
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "citation-check",
            str(project),
            "--report",
            str(report),
            "--out",
            str(output),
            "--timeout",
            "1",
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


def test_cli_checks_real_report_and_rechecks_after_citation_correction(tmp_path):
    # Preserve the real research data while routing URL checks through a local server.
    requested_paths = []

    class CitationHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            requested_paths.append(self.path)
            status = 404 if self.path == "/broken" else 200
            self.send_response(status)
            self.send_header("Content-Length", "1")
            self.end_headers()
            self.wfile.write(b"x")

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("localhost", 0), CitationHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        project = json.loads(PROJECT.read_text(encoding="utf-8"))
        base_url = f"http://localhost:{server.server_port}"
        for index, source in enumerate(project["sources"], 1):
            source["url"] = f"{base_url}/source-{index}"
        project["sources"].append(
            {"id": "unused", "title": "未引用来源", "url": ""}
        )
        project_path = tmp_path / "renewables-run.json"
        project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")

        report_path = tmp_path / "report.md"
        report_path.write_text(
            REPORT.read_text(encoding="utf-8")
            + "\n\n## 链接与代码边界\n\n"
            + f"网页外链引用 [1](<{base_url}/linked-citation>)，多编号引用 [1, 2](<{base_url}/broken>)；普通文本 [report](<{base_url}/ordinary>)。代码样例 `[98]`。\n"
            + "补充核对：[99] 这条引用尚无对应来源。\n"
            + "    [97]\n\n"
            + "## References and Notes\n\n"
            + f"[5] 新增来源：<{base_url}/source-5>\n",
            encoding="utf-8",
        )
        checklist_path = tmp_path / "引用核对清单.md"

        _run_cli(project_path, report_path, checklist_path)
        checklist = checklist_path.read_text(encoding="utf-8")
        assert "## 链接与代码边界" in checklist
        assert "共检查 11 处引用" in checklist
        assert "**缺失来源** `[99]`" in checklist
        assert "来源“99”" in checklist
        assert "**无法打开** `[1, 2]`" in checklist
        assert "/broken>)" in checklist
        assert "来源“97”" not in checklist
        assert "来源“98”" not in checklist
        assert "未引用来源" not in checklist
        assert "[Renewables 2024](<" + base_url + "/source-1>)" in checklist
        assert "[Renewable Capacity Statistics 2024](<" + base_url + "/source-2>)" in checklist
        assert "[COP28 Global Renewables and Energy Efficiency Pledge](<" + base_url + "/source-3>)" in checklist
        assert "[新增来源](<" + base_url + "/source-5>)" in checklist
        assert "[1](<" + base_url + "/linked-citation>)" in checklist
        assert "/ordinary" not in checklist
        assert requested_paths.count("/broken") == 1
        assert "/ordinary" not in requested_paths

        report_path.write_text(REPORT.read_text(encoding="utf-8"), encoding="utf-8")
        _run_cli(project_path, report_path, checklist_path)
        corrected_checklist = checklist_path.read_text(encoding="utf-8")
        assert "未发现待核对问题。" in corrected_checklist
        assert "缺失来源" not in corrected_checklist
        assert "[99]" not in corrected_checklist
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=2)
