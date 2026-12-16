"""用隔离安装的 deep-research CLI 验证已保存报告证据阅读。"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

_MODEL_ENVIRONMENT_PREFIXES = (
    "ANTHROPIC_",
    "AZURE_OPENAI_",
    "DEEPSEEK_",
    "GEMINI_",
    "GOOGLE_",
    "MISTRAL_",
    "OPENAI_",
    "OPENROUTER_",
    "XAI_",
)
_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(
        r"\b(?:api[_ -]?key|access[_ -]?token|secret|password)\s*[:=]\s*\S+",
        re.IGNORECASE,
    ),
)


def _is_model_environment_name(name: str) -> bool:
    upper_name = name.upper()
    return "API_KEY" in upper_name or any(
        upper_name.startswith(prefix) for prefix in _MODEL_ENVIRONMENT_PREFIXES
    )


def _validate_desensitized_reports(reports: tuple[Path, ...]) -> None:
    for report in reports:
        text = report.read_text(encoding="utf-8")
        for pattern in _SECRET_PATTERNS:
            if pattern.search(text):
                raise AssertionError(f"脱敏核验失败：{report.name} 命中敏感模式；未打印匹配内容")
        urls = re.findall(r"https?://[^\s)>'\"]+", text)
        for raw_url in urls:
            parsed = urlparse(raw_url.rstrip(".,;，。"))
            if parsed.hostname != "example.org" or parsed.username or parsed.password:
                raise AssertionError("脱敏核验失败：来源链接不是 example.org 占位地址，或包含凭据")


def _install_network_guard(workspace: Path) -> tuple[Path, Path, Path]:
    guard_directory = workspace / "network-guard"
    guard_directory.mkdir()
    event_log = workspace / "network-events.log"
    ready_log = workspace / "network-guard-ready.log"
    source = (
        "from pathlib import Path\n"
        "import socket\n"
        f"_EVENT_LOG = Path({str(event_log)!r})\n"
        f"_READY_LOG = Path({str(ready_log)!r})\n"
        "_READY_LOG.open('a', encoding='utf-8').write('ready\\n')\n"
        "def _denied(*args, **kwargs):\n"
        "    _EVENT_LOG.open('a', encoding='utf-8').write('network\\n')\n"
        "    raise RuntimeError('network access is disabled during report evidence smoke test')\n"
        "socket.create_connection = _denied\n"
        "socket.getaddrinfo = _denied\n"
        "socket.socket.connect = _denied\n"
        "socket.socket.connect_ex = _denied\n"
        "socket.socket.send = _denied\n"
        "socket.socket.sendall = _denied\n"
        "socket.socket.sendto = _denied\n"
    )
    (guard_directory / "sitecustomize.py").write_text(source, encoding="utf-8")
    return guard_directory, event_log, ready_log


def _cli_environment(
    guard_directory: Path, event_log: Path, ready_log: Path
) -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    for name in tuple(environment):
        if _is_model_environment_name(name):
            environment.pop(name)
    environment["PYTHONPATH"] = str(guard_directory)
    environment["REPORT_EVIDENCE_NETWORK_LOG"] = str(event_log)
    environment["REPORT_EVIDENCE_NETWORK_GUARD_READY"] = str(ready_log)
    remaining = sorted(name for name in environment if _is_model_environment_name(name))
    if remaining:
        raise AssertionError(f"模型环境变量未清除：{', '.join(remaining)}")
    return environment


def _run_cli(
    repository: Path,
    arguments: tuple[str, ...],
    environment: dict[str, str],
) -> str:
    command = [sys.executable, "-m", "deep_research", *arguments]
    printable = ["python", "-m", "deep_research", *arguments]
    print(f"执行正式 CLI：{shlex.join(printable)}", flush=True)
    result = subprocess.run(
        command,
        cwd=repository,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "无错误输出"
        raise RuntimeError(f"deep-research report-evidence 失败，退出码 {result.returncode}：{detail}")
    return result.stdout


def _require_output(output: str, required: tuple[str, ...], forbidden: tuple[str, ...]) -> None:
    missing = [value for value in required if value not in output]
    leaked = [value for value in forbidden if value in output]
    if missing or leaked:
        raise AssertionError(f"CLI 输出不符合预期；缺少 {missing}，误用其他报告内容 {leaked}")


def main() -> None:
    repository = Path(__file__).resolve().parents[1]
    reports = (
        repository / "examples" / "report_evidence_reader" / "报告甲.json",
        repository / "examples" / "report_evidence_reader" / "报告乙.json",
    )
    _validate_desensitized_reports(reports)
    original_hashes = {report: hashlib.sha256(report.read_bytes()).hexdigest() for report in reports}

    with tempfile.TemporaryDirectory(prefix="report-evidence-smoke-") as temporary_directory:
        workspace = Path(temporary_directory)
        guard_directory, event_log, ready_log = _install_network_guard(workspace)
        environment = _cli_environment(guard_directory, event_log, ready_log)
        help_output = _run_cli(repository, ("report-evidence", "--help"), environment)
        _require_output(
            help_output,
            ("用法：", "--citation", "--conclusion", "--finding", "不会联网、调用模型或生成新内容"),
            (),
        )

        report_a = reports[0].relative_to(repository).as_posix()
        report_b = reports[1].relative_to(repository).as_posix()
        conclusion_a = _run_cli(
            repository,
            ("report-evidence", report_a, "--conclusion", "1"),
            environment,
        )
        _require_output(
            conclusion_a,
            (
                "结论 [1]",
                "结论甲：遮阳棚下的午后体感温度较低。",
                "报告甲的本地观察记录",
                "来源 ID：demo-report-a-source",
                "URL：https://example.org/report-evidence/a",
                "报告甲独有的中文摘录：遮阳棚下的午后体感温度较低。",
            ),
            ("报告乙", "demo-report-b-source", "/report-evidence/b"),
        )
        conclusion_b = _run_cli(
            repository,
            ("report-evidence", report_b, "--conclusion", "1"),
            environment,
        )
        _require_output(
            conclusion_b,
            (
                "结论 [1]",
                "结论乙：休息点设置了饮水提示。",
                "报告乙的链接来源",
                "来源 ID：demo-report-b-source",
                "URL：https://example.org/report-evidence/b",
                "未保存原文，仅可查看来源链接",
            ),
            ("报告甲", "demo-report-a-source", "/report-evidence/a", "报告甲独有的中文摘录"),
        )
        citation_b = _run_cli(
            repository,
            ("report-evidence", report_b, "--citation", "1"),
            environment,
        )
        _require_output(
            citation_b,
            (
                "引用 [1]",
                "标题：报告乙的链接来源",
                "来源 ID：demo-report-b-source",
                "URL：https://example.org/report-evidence/b",
                "未保存原文，仅可查看来源链接",
            ),
            ("报告甲", "demo-report-a-source", "/report-evidence/a", "报告甲独有的中文摘录"),
        )
        citation_a = _run_cli(
            repository,
            ("report-evidence", report_a, "--citation", "1"),
            environment,
        )
        _require_output(
            citation_a,
            (
                "引用 [1]",
                "标题：报告甲的本地观察记录",
                "来源 ID：demo-report-a-source",
                "URL：https://example.org/report-evidence/a",
                "报告甲独有的中文摘录：遮阳棚下的午后体感温度较低。",
            ),
            ("报告乙", "demo-report-b-source", "/report-evidence/b"),
        )

        ready_count = len(ready_log.read_text(encoding="utf-8").splitlines())
        network_count = len(event_log.read_text(encoding="utf-8").splitlines()) if event_log.exists() else 0
        if ready_count != 5 or network_count:
            raise AssertionError(f"网络守卫启动 {ready_count} 次，拦截到 {network_count} 次网络操作")

    current_hashes = {report: hashlib.sha256(report.read_bytes()).hexdigest() for report in reports}
    if current_hashes != original_hashes:
        raise AssertionError("report-evidence 调用后输入报告内容发生变化")

    print("验收通过：两份报告的 [1] 来源互不串用，中文摘录及缺失原文链接均正确。")
    print("验收通过：网络守卫启动 5 次、网络访问 0 次、输入报告未修改、模型配置已清除。")
    for report, digest in original_hashes.items():
        print(f"SHA256 {report.relative_to(repository)}: {digest}")


if __name__ == "__main__":
    main()
