import json
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run_source_check(
    run_path: Path, command: str = "source-check"
) -> subprocess.CompletedProcess[str]:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.casefold().endswith("_proxy")
    }
    environment["NO_PROXY"] = "*"
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            command,
            str(run_path),
            "--timeout",
            "1",
        ],
        cwd=ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )


def _source_record(output: str, source_id: str) -> str:
    records = [
        line
        for line in output.splitlines()
        if line.startswith("- **") and f"`{source_id}`" in line
    ]
    assert len(records) == 1, f"expected one result for {source_id!r} in:\n{output}"
    return records[0]


@pytest.mark.parametrize("command", ["source-check", "来源核验"])
def test_source_check_reports_success_failure_and_redirect_without_editing_run(
    tmp_path, command
):
    requested_paths = []

    class SourceHandler(BaseHTTPRequestHandler):
        def _respond(self):
            requested_paths.append(self.path)
            if self.path == "/missing":
                status = 404
            elif self.path == "/redirect":
                status = 302
            else:
                status = 200
            self.send_response(status)
            if self.path == "/redirect":
                self.send_header("Location", "/redirect-target")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = _respond
        do_HEAD = _respond

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), SourceHandler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    run_path = tmp_path / "研究项目.json"
    base_url = f"http://127.0.0.1:{server.server_port}"
    run_bytes = json.dumps(
        {
            "run_id": "source-check-local-test",
            "sources": [
                {"id": "source-one", "title": "第一项来源", "url": f"{base_url}/ok"},
                {"id": "source-two", "title": "第二项来源", "url": f"{base_url}/missing"},
                {"id": "source-three", "title": "第三项来源", "url": f"{base_url}/redirect"},
            ],
        },
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")
    run_path.write_bytes(run_bytes)

    try:
        completed = _run_source_check(run_path, command)
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert completed.stderr == ""
    assert run_path.read_bytes() == run_bytes
    success_record = _source_record(output, "source-one")
    failure_record = _source_record(output, "source-two")
    redirect_record = _source_record(output, "source-three")
    assert success_record == (
        "- **可访问** `source-one` 第一项来源：HTTP 200；"
        f"[来源链接](<{base_url}/ok>)"
    )
    assert failure_record == (
        "- **失效** `source-two` 第二项来源：HTTP 404；"
        f"[来源链接](<{base_url}/missing>)"
    )
    assert redirect_record == (
        "- **发生重定向** `source-three` 第三项来源：重定向后 HTTP 200；"
        f"最终地址：{base_url}/redirect-target；[来源链接](<{base_url}/redirect>)"
    )
    assert (
        "共检查 3 条 HTTP(S) 来源链接：可访问 1 条、失效 1 条、"
        "发生重定向 1 条、无法连接 0 条。"
    ) in output.splitlines()
    assert len([line for line in output.splitlines() if line.startswith("- **")]) == 3
    assert "/ok" in requested_paths
    assert "/missing" in requested_paths
    assert "/redirect" in requested_paths
    assert "/redirect-target" in requested_paths


def test_source_check_reports_connection_refused_without_editing_run(tmp_path):
    run_path = tmp_path / "offline-run.json"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as unavailable_socket:
        unavailable_socket.bind(("127.0.0.1", 0))
        unavailable_port = unavailable_socket.getsockname()[1]
        unavailable_url = f"http://127.0.0.1:{unavailable_port}/unavailable"
        run_bytes = json.dumps(
            {
                "run_id": "source-check-offline-test",
                "sources": [
                    {
                        "id": "offline-source",
                        "title": "本地不可用来源",
                        "url": unavailable_url,
                    }
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        run_path.write_bytes(run_bytes)

        completed = _run_source_check(run_path)
    output = completed.stdout + completed.stderr

    assert completed.returncode == 0, output
    assert completed.stderr == ""
    assert run_path.read_bytes() == run_bytes
    offline_record = _source_record(output, "offline-source")
    assert offline_record.startswith("- **无法连接** `offline-source` 本地不可用来源：")
    assert offline_record.endswith(f"；[来源链接](<{unavailable_url}>)")
    assert "HTTP " not in offline_record
    assert (
        "共检查 1 条 HTTP(S) 来源链接：可访问 0 条、失效 0 条、"
        "发生重定向 0 条、无法连接 1 条。"
    ) in output.splitlines()
    assert "无法连接不一定代表链接失效" in output
    assert len([line for line in output.splitlines() if line.startswith("- **")]) == 1


@pytest.mark.parametrize(
    "sources",
    [
        [],
        [
            {"id": "empty", "title": "空链接", "url": ""},
            {"id": "whitespace", "title": "空白链接", "url": " \t\n"},
            {"id": "local", "title": "本地文件", "url": "file:///does-not-exist"},
            {"id": "email", "title": "电子邮件", "url": "mailto:source@example.invalid"},
        ],
    ],
    ids=["empty-run", "without-http-links"],
)
def test_source_check_reports_no_http_sources_without_editing_run(tmp_path, sources):
    run_path = tmp_path / "empty-run.json"
    run_bytes = json.dumps({"sources": sources}, ensure_ascii=False).encode("utf-8")
    run_path.write_bytes(run_bytes)

    completed = _run_source_check(run_path)
    output = completed.stdout + completed.stderr

    assert completed.returncode == 0, output
    assert completed.stderr == ""
    assert run_path.read_bytes() == run_bytes
    assert (
        "共检查 0 条 HTTP(S) 来源链接：可访问 0 条、失效 0 条、"
        "发生重定向 0 条、无法连接 0 条。"
    ) in output.splitlines()
    assert "未找到非空的 HTTP(S) 来源链接。" in output.splitlines()
    assert "## 检查明细" not in output
    assert not any(line.startswith("- **") for line in output.splitlines())
