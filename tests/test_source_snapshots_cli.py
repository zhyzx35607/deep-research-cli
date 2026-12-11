import json
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "local_import"


def _run_cli(*args):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_web_source_snapshot_remains_readable_after_page_goes_offline(tmp_path):
    page_text = "快照保存时的正文，断开网页后仍可离线阅读。"

    class Article(BaseHTTPRequestHandler):
        def do_GET(self):
            body = (
                "<!doctype html><html><head><title>河湾观测记录</title></head>"
                f"<body><main><h1>河湾观测记录</h1><p>{page_text}</p></main></body></html>"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Article)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    run_path = tmp_path / "河湾研究.json"
    page_url = f"http://127.0.0.1:{server.server_port}/article"
    try:
        _run_cli("import", EXAMPLE, "--name", "河湾研究", "--output", run_path)
        project_before = json.loads(run_path.read_text(encoding="utf-8"))
        existing_ids = {record["id"] for record in project_before["sources"]}
        _run_cli("snapshot", "add", page_url, "--run", run_path)
        project = json.loads(run_path.read_text(encoding="utf-8"))
        assert len(project["sources"]) == len(project_before["sources"]) + 1
        source = project["sources"][-1]
        source_id = source["id"]
        assert source_id not in existing_ids
        assert source["url"] == page_url
        assert source["snapshot"]["saved_at"]
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()

    with socket.socket() as connection:
        connection.settimeout(1)
        assert connection.connect_ex(("127.0.0.1", int(page_url.split(":")[-1].split("/")[0]))) != 0

    relocated_run_path = tmp_path / "改名后的研究项目.json"
    run_path.rename(relocated_run_path)
    project["sources"][-1]["title"] = "网页更新后的标题"
    project["sources"][-1]["url"] = "https://example.org/updated"
    relocated_run_path.write_text(
        json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    listed = _run_cli("snapshot", "list", "--run", relocated_run_path).stdout
    assert source_id in listed
    assert "河湾观测记录" in listed
    assert page_url in listed
    assert "网页更新后的标题" not in listed
    assert "https://example.org/updated" not in listed
    assert source["snapshot"]["saved_at"] in listed

    source_list = _run_cli("reading-list", "list", "--run", relocated_run_path).stdout
    assert source_id in source_list
    assert "河湾观测记录" in source_list
    assert "网页更新后的标题" not in source_list
    assert "snapshot open" in source_list
    assert page_url in source_list

    all_sources = _run_cli(
        "reading-list", "sources", "--run", relocated_run_path
    ).stdout
    assert source_id in all_sources
    assert "河湾观测记录" in all_sources
    assert page_url in all_sources
    assert source["snapshot"]["saved_at"] in all_sources
    assert f"snapshot open {source_id}" in all_sources

    opened = _run_cli(
        "snapshot", "open", source_id, "--run", relocated_run_path
    ).stdout
    assert page_text in opened
    assert page_url in opened
    assert source["snapshot"]["saved_at"] in opened

    exported_path = tmp_path / "河湾快照.md"
    _run_cli(
        "snapshot",
        "export",
        source_id,
        "--run",
        relocated_run_path,
        "--out",
        exported_path,
    )
    exported = exported_path.read_text(encoding="utf-8")
    assert page_text in exported
    assert page_url in exported
    assert source["snapshot"]["saved_at"] in exported
