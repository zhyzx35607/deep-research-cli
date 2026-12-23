"""通过本地 HTTP 服务和真实 CLI 验证报告来源链接检查。"""

from __future__ import annotations

import json
import os
import re
import runpy
import shlex
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "source_link_check"
SAMPLE_URL = "http://127.0.0.1:8769"


def cli_environment(workspace: Path) -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    for name in tuple(environment):
        if (
            name.startswith(("OPENAI_", "ANTHROPIC_", "AZURE_OPENAI_"))
            or name.endswith("_API_KEY")
            or name.casefold() in {"http_proxy", "https_proxy", "all_proxy"}
        ):
            environment.pop(name)
    environment["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if value
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["TMPDIR"] = str(workspace)
    environment["NO_PROXY"] = "127.0.0.1,localhost"
    environment["no_proxy"] = environment["NO_PROXY"]
    return environment


def run_cli(
    project: Path,
    report: Path,
    environment: dict[str, str],
    originals: dict[Path, bytes],
    output: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "-m",
        "deep_research",
        "citation-link-check",
        str(project),
        "--report",
        str(report),
        "--timeout",
        "0.25",
    ]
    if output is not None:
        command.extend(("--out", str(output)))
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    try:
        result = subprocess.run(
            command,
            cwd=project.parent,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
    finally:
        for path, content in originals.items():
            if not path.is_file() or path.read_bytes() != content:
                raise ValueError(f"CLI 调用改变了输入文件的原始字节：{path}")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ValueError(f"正式 CLI 失败（退出码 {result.returncode}）：{detail}")
    return result


def check_markdown(markdown: str, report: Path, project: Path, base_url: str) -> None:
    if not markdown.startswith("# 报告引用链接检查\n"):
        raise ValueError("CLI 没有生成简体中文 Markdown 检查清单")
    if "共检查 5 个不同的 HTTP(S) 链接" not in markdown:
        raise ValueError("检查清单没有按五个不同的 URL 去重")
    blocks = re.split(r"(?m)(?=^- \*\*)", markdown)
    results: dict[str, str] = {}
    for path, label, evidence in (
        ("/success", "可访问", "HTTP 200"),
        ("/redirect", "可访问", "HTTP 200"),
        ("/missing", "明确失效", "HTTP 404"),
        ("/restricted", "访问受限", "HTTP 403"),
        ("/timeout", "请求失败", "超时"),
    ):
        link = f"[打开链接](<{base_url}{path}>)"
        matching = [block for block in blocks if link in block.split("\n", 1)[0]]
        if len(matching) != 1:
            raise ValueError(f"每个 URL 应只有一项检查结果：{path}")
        block = matching[0]
        heading = block.split("\n", 1)[0]
        if not heading.startswith(f"- **{label}** {link}；") or evidence not in heading:
            raise ValueError(f"{path} 的状态或 HTTP 依据不正确：{heading}")
        results[base_url + path] = block
    redirect = results[base_url + "/redirect"].split("\n", 1)[0]
    for evidence in ("已跟随重定向", f"最终地址：{base_url}/redirect-target"):
        if evidence not in redirect:
            raise ValueError(f"重定向结果没有保留依据：{evidence}")
    if "重复链接" not in results[base_url + "/success"].split("\n", 1)[0]:
        raise ValueError("同一 URL 对应不同引用编号时，没有标记重复链接")
    if "访问受限、超时或请求失败不代表链接已失效" not in markdown:
        raise ValueError("清单没有说明受限或超时不代表链接失效")

    sources = json.loads(project.read_bytes())["sources"]
    source_urls = {source["id"]: source["url"] for source in sources}
    uses = 0
    references = 0
    for line_number, line in enumerate(report.read_text(encoding="utf-8").splitlines(), 1):
        reference = re.match(r"^\[(\d+)\] ", line)
        if reference:
            key = reference.group(1)
            expected = f"  - 参考资料 [{key}]：第 {line_number} 行；"
            if expected not in results[source_urls[key]]:
                raise ValueError(f"来源条目 [{key}] 没有保留第 {line_number} 行位置")
            references += 1
            continue
        for citation in re.finditer(r"\[(\d+)\]", line):
            key = citation.group(1)
            position = f"：第 {line_number} 行，第 {citation.start() + 1} 列；"
            matching = [
                location
                for location in results[source_urls[key]].splitlines()
                if location.startswith(f"  - 引用 [{key}]") and position in location
            ]
            if len(matching) != 1 or line not in matching[0]:
                raise ValueError(f"正文引用 [{key}] 没有保留行列和上下文：{position}")
            uses += 1
    if uses != 8 or references != 6:
        raise ValueError(f"样例引用覆盖发生变化：正文 {uses} 处、来源条目 {references} 处")
    if sum(line.startswith("  - 引用 ") for line in markdown.splitlines()) != uses:
        raise ValueError("清单重复添加或遗漏了正文引用位置")
    if sum(line.startswith("  - 参考资料 ") for line in markdown.splitlines()) != references:
        raise ValueError("清单重复添加或遗漏了来源条目位置")


def check_requests(requests: list[tuple[str, str]]) -> None:
    expected = Counter(
        {path: 1 for path in (
            "/success", "/redirect", "/redirect-target", "/missing", "/restricted", "/timeout"
        )}
    )
    actual = Counter(path for _method, path in requests)
    if actual != expected:
        raise ValueError(f"本地 HTTP 请求没有正确覆盖或去重：{dict(actual)}")
    if any(method not in {"HEAD", "GET"} for method, _path in requests):
        raise ValueError("链接检查不应发送 HEAD/GET 以外的请求")


def main() -> None:
    with TemporaryDirectory(
        prefix="research-source-link-check-", dir=os.environ.get("TMPDIR")
    ) as directory:
        workspace = Path(directory)
        site = runpy.run_path(str(EXAMPLE / "site.py"))
        server, worker = site["start_site"]()
        try:
            base_url = f"http://127.0.0.1:{server.server_port}"
            project = workspace / "研究项目.json"
            report = workspace / "研究报告.md"
            originals = {}
            for name, destination in (("project.json", project), ("report.md", report)):
                fixture = EXAMPLE / name
                originals[fixture] = fixture.read_bytes()
                text = fixture.read_text(encoding="utf-8").replace(SAMPLE_URL, base_url)
                content = text.replace("\n", "\r\n").encode("utf-8")
                destination.write_bytes(content)
                originals[destination] = content
            environment = cli_environment(workspace)

            terminal = run_cli(project, report, environment, originals)
            check_markdown(terminal.stdout, report, project, base_url)
            check_requests(server.requests.copy())
            previous_requests = len(server.requests)

            output = workspace / "检查结果" / "来源链接检查.md"
            exported = run_cli(project, report, environment, originals, output)
            if not output.is_file() or output.read_text(encoding="utf-8") != terminal.stdout:
                raise ValueError("导出的 Markdown 与正式 CLI 的终端清单不一致")
            if str(output) not in exported.stdout or "已导出" not in exported.stdout:
                raise ValueError("CLI 没有用中文确认清单导出路径")
            check_requests(server.requests[previous_requests:])
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
            if worker.is_alive():
                raise ValueError("本地 HTTP 服务线程未停止")

    print("状态核验通过：200、重定向最终地址、404、403、超时；受限和超时未误报失效。")
    print("引用核验通过：5 个 URL 去重，保留 8 处正文引用及 6 个来源条目的行列和上下文。")
    print("输入保护通过：JSON 与 Markdown 逐字节不变，终端与导出一致，服务和临时文件已清理。")
    print("研究报告来源链接检查冒烟通过。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"研究报告来源链接检查冒烟失败：{error}") from error
