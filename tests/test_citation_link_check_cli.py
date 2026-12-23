import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*arguments: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, env.get("PYTHONPATH", "")) if path
    )
    env["NO_PROXY"] = "127.0.0.1,localhost"
    return subprocess.run(
        [sys.executable, "-m", "deep_research", "citation-link-check", *arguments],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


@pytest.fixture
def inputs(tmp_path):
    project = tmp_path / "project.json"
    project.write_text('{"sources": []}\n', encoding="utf-8")
    report = tmp_path / "report.md"
    report.write_text("# 无引用报告\n\n尚未添加任何引用。\n", encoding="utf-8")
    return project, report


def test_cli_help_describes_five_statuses_and_safe_request_scope():
    completed = _run_cli("--help")

    assert completed.returncode == 0
    assert completed.stderr == ""
    help_text = "".join(completed.stdout.split())
    for label in ("可访问", "明确失效", "需要身份验证", "访问受限", "请求失败"):
        assert label in help_text
    assert "所有关联引用编号及其正文位置" in help_text
    assert "仅向引用链接及其重定向目标发送HTTP请求" in help_text
    assert "不会发送报告正文、项目JSON或模型配置中的凭据" in help_text
    assert "限量读取的GET复核" in help_text
    assert "不能覆盖项目或报告" in help_text
    assert "必须为正的有限数值" in help_text
    assert "--report" in help_text
    assert "--out" in help_text
    assert "--timeout" in help_text


@pytest.mark.parametrize("write_file", (False, True))
def test_cli_handles_no_links_on_stdout_or_in_a_new_output_directory(tmp_path, inputs, write_file):
    project, report = inputs
    original_project = project.read_bytes()
    original_report = report.read_bytes()
    output = tmp_path / "输出目录" / "链接检查.md"
    arguments = [str(project), "--report", str(report)]
    if write_file:
        arguments.extend(("--out", str(output)))

    completed = _run_cli(*arguments)

    assert completed.returncode == 0
    assert completed.stderr == ""
    markdown = output.read_text(encoding="utf-8") if write_file else completed.stdout
    assert markdown.startswith("# 报告引用链接检查\n")
    assert "共检查 0 个不同的 HTTP(S) 链接" in markdown
    assert "未找到可检查的 HTTP(S) 引用链接。" in markdown
    assert markdown.endswith("\n")
    if write_file:
        assert f"已导出引用链接检查清单：{output}" in completed.stdout
        assert "共检查 0 个不同链接" in completed.stdout
        assert "# 报告引用链接检查" not in completed.stdout
        assert len(completed.stdout.splitlines()) == 2
    else:
        assert not output.exists()
    assert project.read_bytes() == original_project
    assert report.read_bytes() == original_report


@pytest.mark.parametrize("protected_input", ("project", "report"))
@pytest.mark.parametrize("alias_type", ("direct", "symlink", "hardlink"))
def test_cli_refuses_output_aliases_of_either_input(tmp_path, inputs, protected_input, alias_type):
    project, report = inputs
    target = project if protected_input == "project" else report
    original_project = project.read_bytes()
    original_report = report.read_bytes()
    output = target
    if alias_type != "direct":
        output = tmp_path / "output-alias.md"
        if alias_type == "symlink":
            output.symlink_to(target)
        else:
            os.link(target, output)

    completed = _run_cli(str(project), "--report", str(report), "--out", str(output))

    assert completed.returncode == 1
    assert completed.stdout == ""
    assert "检查清单输出路径不能覆盖" in completed.stderr
    assert ("研究项目" if protected_input == "project" else "待检查报告") in completed.stderr
    assert "Traceback" not in completed.stderr
    assert project.read_bytes() == original_project
    assert report.read_bytes() == original_report
    assert output.read_bytes() == target.read_bytes()


@pytest.mark.parametrize("timeout", ("0", "-1", "nan", "inf", "-inf"))
def test_cli_rejects_nonpositive_or_nonfinite_timeout_without_overwriting_output(
    tmp_path, inputs, timeout
):
    project, report = inputs
    original_project = project.read_bytes()
    original_report = report.read_bytes()
    output = tmp_path / "existing-checklist.md"
    output.write_text("已有清单，请勿覆盖。\n", encoding="utf-8")
    original_output = output.read_bytes()

    completed = _run_cli(
        str(project),
        "--report",
        str(report),
        "--out",
        str(output),
        f"--timeout={timeout}",
    )

    assert completed.returncode == 1
    assert completed.stdout == ""
    assert "必须是正的有限数值" in completed.stderr
    assert "Traceback" not in completed.stderr
    assert project.read_bytes() == original_project
    assert report.read_bytes() == original_report
    assert output.read_bytes() == original_output


@pytest.mark.parametrize("write_file", (False, True))
@pytest.mark.parametrize("include_project", (False, True))
def test_cli_checks_local_links_once_and_reports_all_statuses_and_locations(
    tmp_path, inputs, write_file, include_project
):
    requests = []
    statuses = {
        "/accessible": 200,
        "/broken": 404,
        "/authentication": 401,
        "/restricted": 403,
        "/rate-limited": 429,
        "/failed": 500,
        "/fallback": 405,
    }

    class LinkHandler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            requests.append((self.command, self.path, self.headers.get("Range")))
            self.send_response(statuses[self.path])
            self.end_headers()

        def do_GET(self):
            requests.append((self.command, self.path, self.headers.get("Range")))
            self.send_response(206)
            self.end_headers()
            self.wfile.write(b"bounded fallback body")

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), LinkHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}"
        paths = [*statuses, "/accessible"]
        sources = [
            {"id": f"source-{number}", "title": f"来源{number}", "url": base_url + path}
            for number, path in enumerate(paths, 1)
        ]
        project, report = inputs
        project.write_text(json.dumps({"sources": sources}, ensure_ascii=False), encoding="utf-8")
        report.write_text(
            "# 本地引用测试\n\n## 研究发现\n"
            "首次引用 [1]，重复引用 [1]，同一链接的另一来源 [8]。\n"
            "失效 [2]；身份验证 [3]；受限 [4]；限流 [5]；请求失败 [6]；回退 [7]。\n"
            "\n## 参考资料\n"
            + "\n".join(
                f"[{number}] {source['title']}: <{source['url']}>"
                for number, source in enumerate(sources, 1)
            )
            + "\n",
            encoding="utf-8",
        )
        original_project = project.read_bytes()
        original_report = report.read_bytes()
        output = tmp_path / "checklist.md"
        if write_file:
            output.write_text("旧清单\n", encoding="utf-8")
        arguments = ["--report", str(report), "--timeout", "1"]
        if include_project:
            arguments.insert(0, str(project))
        if write_file:
            arguments.extend(("--out", str(output)))

        completed = _run_cli(*arguments)

        assert completed.returncode == 0, completed.stderr
        assert completed.stderr == ""
        markdown = output.read_text(encoding="utf-8") if write_file else completed.stdout
        for summary in (
            "共检查 7 个不同的 HTTP(S) 链接",
            "可访问 2 个",
            "明确失效 1 个",
            "需要身份验证 1 个",
            "访问受限 2 个",
            "请求失败 1 个",
        ):
            assert summary in markdown
        for label in ("可访问", "明确失效", "需要身份验证", "访问受限", "请求失败"):
            assert f"**{label}**" in markdown
        assert "重复链接：同一网址对应多个引用来源" in markdown
        assert markdown.count("引用 [1]（来源1）：第 4 行") == 2
        assert "引用 [8]（来源8）：第 4 行" in markdown
        assert "章节“研究发现”" in markdown
        assert "参考资料 [1]：第 8 行" in markdown
        body_line = "首次引用 [1]，重复引用 [1]，同一链接的另一来源 [8]。"
        assert (
            f"引用 [1]（来源1）：第 4 行，第 {body_line.index('[1]') + 1} 列；"
            f"章节“研究发现”；上下文：{body_line}"
        ) in markdown
        repeated_column = body_line.index("[1]", body_line.index("[1]") + 1) + 1
        assert (
            f"引用 [1]（来源1）：第 4 行，第 {repeated_column} 列；"
            f"章节“研究发现”；上下文：{body_line}"
        ) in markdown
        assert (
            f"引用 [8]（来源8）：第 4 行，第 {body_line.index('[8]') + 1} 列；"
            f"章节“研究发现”；上下文：{body_line}"
        ) in markdown
        assert requests.count(("HEAD", "/accessible", None)) == 1
        assert requests.count(("HEAD", "/fallback", None)) == 1
        assert requests.count(("GET", "/fallback", "bytes=0-4095")) == 1
        assert len(requests) == 8
        assert all(method == "HEAD" or path == "/fallback" for method, path, _ in requests)
        if write_file:
            assert "共检查 7 个不同链接" in completed.stdout
            assert "可访问 2 个" in completed.stdout
            assert "访问受限 2 个" in completed.stdout
            assert "# 报告引用链接检查" not in completed.stdout
            assert "上下文：" not in completed.stdout
            assert len(completed.stdout.splitlines()) == 2
        assert project.read_bytes() == original_project
        assert report.read_bytes() == original_report
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=2)


@pytest.mark.parametrize(("http_status", "label"), ((200, "可访问"), (404, "明确失效")))
@pytest.mark.parametrize("include_project", (False, True))
def test_cli_shows_final_url_after_redirect_chain_without_rechecking_duplicates(
    inputs, http_status, label, include_project
):
    requests = []
    redirects = {"/redirect": "/intermediate", "/intermediate": "/final"}

    class LinkHandler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            requests.append((self.command, self.path))
            if self.path in redirects:
                self.send_response(302)
                self.send_header("Location", redirects[self.path])
            else:
                self.send_response(http_status)
            self.end_headers()

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), LinkHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}"
        url = f"{base_url}/redirect"
        project, report = inputs
        body_line = f"First [1](<{url}>) and duplicate [2](<{url}>)."
        report.write_text(
            f"# Redirects\n{body_line}\n",
            encoding="utf-8",
        )
        original_project = project.read_bytes()
        original_report = report.read_bytes()

        arguments = ["--report", str(report), "--timeout", "1"]
        if include_project:
            arguments.insert(0, str(project))
        completed = _run_cli(*arguments)

        assert completed.returncode == 0, completed.stderr
        assert completed.stderr == ""
        assert "共检查 1 个不同的 HTTP(S) 链接" in completed.stdout
        assert f"**{label}**" in completed.stdout
        assert f"HTTP {http_status}" in completed.stdout
        assert f"[打开链接](<{url}>)" in completed.stdout
        assert f"最终地址：{base_url}/final" in completed.stdout
        assert "重复链接：同一网址对应多个引用来源" in completed.stdout
        for citation in ("[1]", "[2]"):
            assert (
                f"引用 {citation}（{citation[1:-1]}）：第 2 行，第 "
                f"{body_line.index(citation) + 1} 列；章节“Redirects”；上下文：{body_line}"
            ) in completed.stdout
        assert requests == [
            ("HEAD", "/redirect"),
            ("HEAD", "/intermediate"),
            ("HEAD", "/final"),
        ]
        assert project.read_bytes() == original_project
        assert report.read_bytes() == original_report
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=2)


@pytest.mark.parametrize("alias_type", ("direct", "symlink", "hardlink"))
def test_cli_report_only_refuses_output_aliases(tmp_path, inputs, alias_type):
    _, report = inputs
    original_report = report.read_bytes()
    output = report
    if alias_type != "direct":
        output = tmp_path / "report-output-alias.md"
        if alias_type == "symlink":
            output.symlink_to(report)
        else:
            os.link(report, output)
    original_output = output.read_bytes()

    completed = _run_cli("--report", str(report), "--out", str(output))

    assert completed.returncode == 1
    assert completed.stdout == ""
    assert "检查清单输出路径不能覆盖" in completed.stderr
    assert "待检查报告" in completed.stderr
    assert "Traceback" not in completed.stderr
    assert report.read_bytes() == original_report
    assert output.read_bytes() == original_output
