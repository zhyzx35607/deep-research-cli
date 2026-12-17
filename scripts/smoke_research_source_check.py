"""用纯本地 HTTP 响应验证研究来源核验 CLI。"""

from __future__ import annotations

import json
import os
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parents[1]


class SourceHandler(BaseHTTPRequestHandler):
    requested_paths: ClassVar[list[str]] = []

    def _respond(self) -> None:
        self.requested_paths.append(self.path)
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

    def log_message(self, *_: object) -> None:
        pass


def _environment(workspace: Path) -> dict[str, str]:
    environment = os.environ.copy()
    source_path = str(ROOT / "src")
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, environment.get("PYTHONPATH", "")) if path
    )
    environment["TMPDIR"] = str(workspace)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    for key in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    ):
        environment.pop(key, None)
    return environment


def _run_source_check(run_path: Path, environment: dict[str, str]) -> str:
    arguments = [
        sys.executable,
        "-m",
        "deep_research",
        "source-check",
        str(run_path),
        "--timeout",
        "1",
    ]
    print(f"$ {shlex.join(arguments)}", flush=True)
    completed = subprocess.run(
        arguments,
        cwd=ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
    )
    output = completed.stdout + completed.stderr
    print(output, end="" if output.endswith("\n") else "\n", flush=True)
    if completed.returncode != 0:
        raise RuntimeError(f"source-check exited with {completed.returncode}:\n{output}")
    return output


def _expect_status(
    output: str, source_id: str, status: str, http_status: int | None = None
) -> str:
    records = [line for line in output.splitlines() if f"`{source_id}`" in line]
    if len(records) != 1:
        raise AssertionError(f"expected one result for {source_id!r}:\n{output}")
    record = records[0]
    if not record.startswith(f"- **{status}** `{source_id}` "):
        raise AssertionError(f"unexpected status for {source_id!r}:\n{record}")
    expected_http_statuses = [] if http_status is None else [str(http_status)]
    if re.findall(r"\bHTTP (\d+)\b", record) != expected_http_statuses:
        raise AssertionError(f"unexpected HTTP status for {source_id!r}:\n{record}")
    return record


def _expect_summary(
    output: str, success: int, failed: int, redirected: int, unreachable: int
) -> None:
    total = success + failed + redirected + unreachable
    expected = (
        f"共检查 {total} 条 HTTP(S) 来源链接："
        f"可访问 {success} 条、失效 {failed} 条、"
        f"发生重定向 {redirected} 条、无法连接 {unreachable} 条。"
    )
    summaries = [line for line in output.splitlines() if line.startswith("共检查 ")]
    if summaries != [expected]:
        raise AssertionError(f"unexpected summary; expected {expected!r}:\n{output}")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="source-check-smoke-") as directory:
        workspace = Path(directory)
        environment = _environment(workspace)
        SourceHandler.requested_paths.clear()
        server = ThreadingHTTPServer(("127.0.0.1", 0), SourceHandler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()

        try:
            base_url = f"http://127.0.0.1:{server.server_port}"
            run_path = workspace / "research-run.json"
            run_bytes = json.dumps(
                {
                    "run_id": "source-check-smoke",
                    "sources": [
                        {
                            "id": "source-success",
                            "title": "本地成功来源",
                            "url": f"{base_url}/success",
                        },
                        {
                            "id": "source-missing",
                            "title": "本地 404 来源",
                            "url": f"{base_url}/missing",
                        },
                        {
                            "id": "source-redirect",
                            "title": "本地重定向来源",
                            "url": f"{base_url}/redirect",
                        },
                    ],
                },
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            run_path.write_bytes(run_bytes)
            print("=== online source-check ===", flush=True)
            online_output = _run_source_check(run_path, environment)
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.server_close()

        if worker.is_alive():
            raise RuntimeError("local HTTP server did not stop")

        _expect_summary(online_output, success=1, failed=1, redirected=1, unreachable=0)
        _expect_status(online_output, "source-success", "可访问", http_status=200)
        _expect_status(online_output, "source-missing", "失效", http_status=404)
        redirect_result = _expect_status(
            online_output, "source-redirect", "发生重定向", http_status=200
        )
        if (
            "重定向后 HTTP 200" not in redirect_result
            or f"最终地址：{base_url}/redirect-target；" not in redirect_result
        ):
            raise AssertionError(f"unexpected redirect result:\n{online_output}")
        if not {
            "/success",
            "/missing",
            "/redirect",
            "/redirect-target",
        } <= set(SourceHandler.requested_paths):
            raise AssertionError(f"local server did not receive all checks: {SourceHandler.requested_paths}")
        if run_path.read_bytes() != run_bytes:
            raise AssertionError("source-check modified the saved run JSON")

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
            connection.settimeout(1)
            if connection.connect_ex(("127.0.0.1", server.server_port)) == 0:
                raise AssertionError("local HTTP server still accepts connections after shutdown")

        print("=== offline source-check ===", flush=True)
        offline_output = _run_source_check(run_path, environment)
        _expect_summary(offline_output, success=0, failed=0, redirected=0, unreachable=3)
        for source_id in ("source-success", "source-missing", "source-redirect"):
            _expect_status(offline_output, source_id, "无法连接")
        if run_path.read_bytes() != run_bytes:
            raise AssertionError("source-check modified the saved run JSON after server shutdown")

    print("source-check smoke passed: local success, 404, redirect, offline, and read-only JSON")


if __name__ == "__main__":
    main()
