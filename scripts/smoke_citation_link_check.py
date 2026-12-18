#!/usr/bin/env python3
"""用本地 HTTP 响应验证引用链接检查 CLI。"""

from __future__ import annotations

import base64
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parents[1]
REPORT_MARKER = "REPORT_BODY_MUST_NOT_BE_SENT_6cb9a2d4"
USERNAME = "citation-smoke-user"
PASSWORD = "citation-smoke-secret"
API_KEY = "citation-smoke-api-key"


class LinkCheckHandler(BaseHTTPRequestHandler):
    requests: ClassVar[list[tuple[str, str, str, str]]] = []

    def _respond(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(content_length).decode("utf-8", errors="replace")
        self.requests.append((self.command, self.path, str(self.headers), body))

        if self.path == "/timeout":
            time.sleep(1.0)
            status = 200
        elif self.path == "/redirect":
            status = 302
        elif self.path == "/missing":
            status = 404
        elif self.path == "/gone":
            status = 410
        elif self.path == "/unauthorized":
            status = 401
        elif self.path == "/forbidden":
            status = 403
        elif self.path == "/rate-limited":
            status = 429
        elif self.path == "/head-unsupported" and self.command == "HEAD":
            status = 405
        else:
            status = 200

        self.send_response(status)
        if self.path == "/redirect":
            self.send_header("Location", "/redirect-target")
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = _respond
    do_HEAD = _respond
    do_POST = _respond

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
    environment["OPENAI_API_KEY"] = API_KEY
    environment["NO_PROXY"] = "*"
    environment["no_proxy"] = "*"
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


def _run_link_check(
    project_path: Path,
    report_path: Path,
    output_path: Path,
    environment: dict[str, str],
) -> None:
    arguments = [
        sys.executable,
        "-m",
        "deep_research",
        "citation-link-check",
        str(project_path),
        "--report",
        str(report_path),
        "--out",
        str(output_path),
        "--timeout",
        "0.25",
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
    print(f"正式 CLI 退出码：{completed.returncode}", flush=True)
    if completed.returncode != 0:
        raise RuntimeError(
            f"citation-link-check 退出码为 {completed.returncode}：\n{output}"
        )
    if not output_path.is_file():
        raise AssertionError(f"CLI 未生成 Markdown 报告：{output_path}")


def _expect_result(
    markdown: str,
    path: str,
    line_number: int,
    column_number: int,
    classification: str,
    evidence: str,
) -> None:
    for block in re.split(r"(?m)(?=^- \*\*)", markdown):
        heading = block.split("\n", 1)[0]
        if not heading.startswith("- **") or path not in heading:
            continue
        if f"：第 {line_number} 行，第 {column_number} 列；" not in block:
            continue
        if not heading.startswith(f"- **{classification}** [打开链接](<"):
            raise AssertionError(f"{path!r} 的分类应为“{classification}”：\n{block}")
        if evidence not in heading:
            raise AssertionError(f"{path!r} 缺少检查依据 {evidence!r}：\n{block}")
        return
    raise AssertionError(
        f"未找到 {path!r} 在报告第 {line_number} 行、第 {column_number} 列的检查结果：\n"
        f"{markdown}"
    )


def _verify_results(markdown: str, locations: dict[str, tuple[int, int]]) -> None:
    for name, classification, evidence in (
        ("success", "可访问", "HTTP 200"),
        ("redirect", "可访问", "HTTP 200"),
        ("missing", "明确失效", "HTTP 404"),
        ("gone", "明确失效", "HTTP 410"),
        ("forbidden", "访问受限", "HTTP 403"),
        ("rate-limited", "访问受限", "HTTP 429"),
        ("unauthorized", "需要身份验证", "HTTP 401"),
        ("head-unsupported", "可访问", "HTTP 200"),
        ("timeout", "请求失败", "超时"),
        ("duplicate", "可访问", "重复链接"),
    ):
        path = "/success" if name == "duplicate" else f"/{name}"
        line_number, column_number = locations[name]
        _expect_result(markdown, path, line_number, column_number, classification, evidence)
    for secret in (USERNAME, PASSWORD, API_KEY):
        if secret in markdown:
            raise AssertionError("生成的检查结果泄露了凭据")


def _verify_requests(requests: list[tuple[str, str, str, str]]) -> None:
    if not requests:
        raise AssertionError("本地 HTTP 服务未收到引用链接检查请求")

    by_path: dict[str, list[tuple[str, str, str, str]]] = {}
    for request in requests:
        by_path.setdefault(request[1], []).append(request)

    expected_paths = {
        "/success",
        "/redirect",
        "/redirect-target",
        "/missing",
        "/gone",
        "/forbidden",
        "/rate-limited",
        "/unauthorized",
        "/head-unsupported",
        "/timeout",
    }
    missing_paths = expected_paths - by_path.keys()
    if missing_paths:
        raise AssertionError(f"本地服务未收到这些路径的检查请求：{sorted(missing_paths)}")

    success_requests = by_path["/success"]
    if len(success_requests) != 1:
        raise AssertionError(
            f"重复引用 URL 应仅检查一次，实际收到 {len(success_requests)} 次请求"
        )

    fallback_methods = [request[0] for request in by_path["/head-unsupported"]]
    if fallback_methods != ["HEAD", "GET"]:
        raise AssertionError(f"不支持 HEAD 时应回退到 GET：{fallback_methods}")

    credential_methods = [request[0] for request in by_path.get("/credentials", [])]
    if credential_methods not in ([], ["HEAD"]):
        raise AssertionError(f"去除凭据后的 URL 最多应检查一次：{credential_methods}")

    for path, path_requests in by_path.items():
        if any(request[0] not in {"HEAD", "GET"} for request in path_requests):
            raise AssertionError(
                f"{path!r} 使用了非预期的 HTTP 方法："
                f"{[request[0] for request in path_requests]}"
            )
        if any(request[3] for request in path_requests):
            raise AssertionError(f"引用链接检查向 {path!r} 发送了非空请求体")
        methods = [request[0] for request in path_requests]
        if len(methods) > 2 or len(methods) != len(set(methods)):
            raise AssertionError(
                f"目标 {path!r} 被同一种方法重复检查：{methods}"
            )

    observed = "\n".join("\n".join(request) for request in requests)
    encoded_credentials = base64.b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
    for secret in (REPORT_MARKER, USERNAME, PASSWORD, API_KEY, encoded_credentials):
        if secret in observed:
            raise AssertionError("请求路径、请求头或请求体泄露了报告正文或配置凭据")
    if re.search(r"(?im)^(?:Proxy-)?Authorization\s*:", observed):
        raise AssertionError("请求发送了认证请求头")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="citation-link-check-smoke-") as directory:
        workspace = Path(directory)
        environment = _environment(workspace)
        LinkCheckHandler.requests.clear()
        server = ThreadingHTTPServer(("127.0.0.1", 0), LinkCheckHandler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()

        project_path = workspace / "project.json"
        report_path = workspace / "report.md"
        output_path = workspace / "nested" / "citation-links.md"
        base_url = f"http://127.0.0.1:{server.server_port}"
        credential_url = f"http://{USERNAME}:{PASSWORD}@127.0.0.1:{server.server_port}/credentials"
        report_entries = [
            ("success", f"[1](<{base_url}/success>)"),
            ("redirect", f"[2](<{base_url}/redirect>)"),
            ("missing", f"[3](<{base_url}/missing>)"),
            ("forbidden", f"[4](<{base_url}/forbidden>)"),
            ("rate-limited", f"[5](<{base_url}/rate-limited>)"),
            ("gone", f"[6](<{base_url}/gone>)"),
            ("unauthorized", f"[7](<{base_url}/unauthorized>)"),
            ("timeout", f"[8](<{base_url}/timeout>)"),
            ("credentials", f"[9](<{credential_url}>)"),
            ("duplicate", f"[10](<{base_url}/success>)"),
            ("head-unsupported", f"[11](<{base_url}/head-unsupported>)"),
        ]
        report_lines = [
            "# 引用链接检查冒烟报告",
            "",
            f"内部备注：{REPORT_MARKER}",
            "",
            "## 引用链接",
        ]
        locations: dict[str, tuple[int, int]] = {}
        for name, entry in report_entries:
            report_lines.append(f"来源 {name}：{entry}")
            locations[name] = (len(report_lines), report_lines[-1].index("[") + 1)
        report_text = "\n".join(report_lines) + "\n"
        report_path.write_text(report_text, encoding="utf-8")

        project = {
            "run_id": "citation-link-check-smoke",
            "sources": [
                {"id": str(index), "title": f"来源 {index}", "url": url}
                for index, (_, entry) in enumerate(report_entries, 1)
                for url in [entry.split("<", 1)[1].split(">", 1)[0]]
            ],
        }
        project_bytes = json.dumps(project, ensure_ascii=False, indent=2).encode("utf-8")
        project_path.write_bytes(project_bytes)

        try:
            print("=== citation-link-check ===", flush=True)
            _run_link_check(project_path, report_path, output_path, environment)
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.server_close()

        if worker.is_alive():
            raise RuntimeError("本地 HTTP 服务未停止")
        if project_path.read_bytes() != project_bytes:
            raise AssertionError("citation-link-check 修改了项目 JSON")
        if report_path.read_bytes() != report_text.encode("utf-8"):
            raise AssertionError("citation-link-check 修改了 Markdown 报告")

        markdown = output_path.read_text(encoding="utf-8")
        _verify_results(markdown, locations)
        _verify_requests(LinkCheckHandler.requests)
        print("Markdown 核验通过：中文分类、HTTP 依据及精确引用行列均正确", flush=True)
        print("输入核验通过：项目 JSON 与原 Markdown 报告逐字节不变", flush=True)
        print("本地 HTTP 服务已停止；以下为实际导出的 Markdown：", flush=True)
        print(markdown, end="" if markdown.endswith("\n") else "\n", flush=True)

    print(
        "citation-link-check 冒烟验证通过：成功、重定向、HEAD 回退、404/410、401/403/429、"
        "超时、凭据保护、重复 URL 去重、引用位置、输入不变与请求隐私"
    )


if __name__ == "__main__":
    main()
