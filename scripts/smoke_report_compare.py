"""用隔离安装的 deep-research CLI 离线冒烟验证报告比较。"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import venv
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
_MODEL_ENVIRONMENT_NAMES = {
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_MODEL",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_DEPLOYMENT",
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_BASE_URL",
    "DEEPSEEK_MODEL",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "MISTRAL_API_KEY",
    "MISTRAL_BASE_URL",
    "MISTRAL_MODEL",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_MODEL",
    "OPENROUTER_API_KEY",
    "OPENROUTER_BASE_URL",
    "OPENROUTER_MODEL",
    "XAI_API_KEY",
    "XAI_BASE_URL",
    "XAI_MODEL",
}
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
    return (
        "API_KEY" in upper_name
        or upper_name in _MODEL_ENVIRONMENT_NAMES
        or any(upper_name.startswith(prefix) for prefix in _MODEL_ENVIRONMENT_PREFIXES)
    )


def _test_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    for name in tuple(environment):
        if _is_model_environment_name(name):
            environment.pop(name)
    environment["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return environment


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_desensitized_reports(*reports: Path) -> None:
    urls: list[str] = []
    url_pattern = re.compile(r"https?://[^\s)>'\"]+")
    for report in reports:
        try:
            text = report.read_text(encoding="utf-8")
        except UnicodeDecodeError as error:
            raise AssertionError(f"脱敏核验失败：{report} 不是有效 UTF-8 文本") from error
        for pattern in _SECRET_PATTERNS:
            match = pattern.search(text)
            if match:
                raise AssertionError(f"脱敏核验失败：{report} 命中敏感模式；未打印匹配内容")
        urls.extend(url_pattern.findall(text))

    for raw_url in urls:
        parsed = urlparse(raw_url.rstrip(".,;，。"))
        if parsed.hostname != "example.org" or parsed.username or parsed.password:
            raise AssertionError("脱敏核验失败：来源链接不是 example.org 占位地址，或包含凭据")


def _install_network_guard(workspace: Path) -> tuple[Path, Path]:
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
        "    raise RuntimeError('network access is disabled during report comparison smoke test')\n"
        "socket.create_connection = _denied\n"
        "socket.getaddrinfo = _denied\n"
        "socket.socket.connect = _denied\n"
        "socket.socket.connect_ex = _denied\n"
        "socket.socket.send = _denied\n"
        "socket.socket.sendall = _denied\n"
        "socket.socket.sendto = _denied\n"
    )
    (guard_directory / "sitecustomize.py").write_text(source, encoding="utf-8")
    return guard_directory, event_log


def _cli_environment(guard_directory: Path, event_log: Path) -> dict[str, str]:
    environment = _test_environment()
    environment["PYTHONPATH"] = str(guard_directory)
    environment["REPORT_COMPARE_NETWORK_LOG"] = str(event_log)
    remaining = sorted(name for name in environment if _is_model_environment_name(name))
    if remaining:
        raise AssertionError(f"模型环境变量未清除：{', '.join(remaining)}")
    return environment


def _run_comparison(
    executable: Path,
    name: str,
    before: Path,
    after: Path,
    output: Path,
    required: tuple[str, ...],
    environment: dict[str, str],
) -> str:
    output.parent.mkdir(parents=True, exist_ok=True)
    original_bytes = {before: before.read_bytes(), after: after.read_bytes()}

    command = [
        str(executable),
        "report-compare",
        str(before),
        str(after),
        "--output",
        str(output),
    ]
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=output.parent,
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
        raise RuntimeError(f"deep-research report-compare 失败，退出码 {result.returncode}：{detail}")

    current_bytes = {path: path.read_bytes() for path in original_bytes}
    if current_bytes != original_bytes:
        raise AssertionError(f"{name}：CLI 调用后输入报告字节发生变化")
    if not output.is_file():
        raise AssertionError(f"{name}：CLI 没有生成 Markdown 比较结果")
    markdown = output.read_text(encoding="utf-8")
    if not markdown.startswith("# 报告文本比较"):
        raise AssertionError(f"{name}：输出不是预期的报告比较 Markdown")
    missing = [value for value in required if value not in markdown]
    if missing:
        raise AssertionError(f"{name}：比较 Markdown 缺少预期内容：{', '.join(missing)}")
    return markdown


def _require_source_change(
    markdown: str,
    kind: str,
    identity: str,
    citation: str,
    title: str,
    url: str,
) -> None:
    source_section = markdown.partition("## 来源变化\n\n")[2]
    if not source_section:
        raise AssertionError(f"导出 Markdown 缺少来源变化：{title}")

    heading = f"### {kind} · `{identity}`"
    entry_start = source_section.find(heading)
    if entry_start < 0:
        raise AssertionError(f"来源 {title} 没有被标记为{kind}")

    entry_end = source_section.find("\n### ", entry_start + len(heading))
    entry = source_section[entry_start:] if entry_end < 0 else source_section[entry_start:entry_end]
    missing = [value for value in (f"[{citation}]", title, url) if value not in entry]
    if missing:
        raise AssertionError(
            f"来源变化 Markdown 缺少编号、标题或链接 {missing}：{title}"
        )


def main() -> None:
    repository = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(
        prefix="report-compare-smoke-", dir=os.environ.get("TMPDIR")
    ) as temporary_directory:
        workspace = Path(temporary_directory).resolve()
        before = repository / "examples" / "report-compare" / "旧版.md"
        after = repository / "examples" / "report-compare" / "新版.md"
        _validate_desensitized_reports(before, after)
        print(
            "PASS 前置放行记录 1/2：两份本地报告为 UTF-8 脱敏资料，"
            f"SHA256={_sha256(before)}/{_sha256(after)}，"
            "敏感信息规则命中 0 项，来源仅使用 example.org 占位链接。",
            flush=True,
        )

        environment = _test_environment()
        pip_cache = workspace / "pip-cache"
        pip_cache.mkdir()
        environment["PIP_CACHE_DIR"] = str(pip_cache)
        venv_path = workspace / "venv"
        venv.EnvBuilder(with_pip=True).create(venv_path)

        python = venv_path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        install_command = [
            str(python),
            "-m",
            "pip",
            "install",
            "--editable",
            str(repository),
        ]
        print(f"安装当前项目：{shlex.join(install_command)}", flush=True)
        subprocess.run(
            install_command,
            cwd=workspace,
            env=environment,
            check=True,
            timeout=300,
        )

        executable_name = "deep-research.exe" if os.name == "nt" else "deep-research"
        executable = venv_path / ("Scripts" if os.name == "nt" else "bin") / executable_name
        if not executable.is_file():
            raise RuntimeError(f"项目安装后没有找到 CLI 可执行文件：{executable}")

        local_before = workspace / "旧版.md"
        local_after = workspace / "新版.md"
        shutil.copyfile(before, local_before)
        shutil.copyfile(after, local_after)
        guard_directory, event_log = _install_network_guard(workspace)
        cli_environment = _cli_environment(guard_directory, event_log)
        ready_log = workspace / "network-guard-ready.log"
        print(
            "PASS 前置放行记录 2/2：CLI 已清除模型配置并安装 socket 网络守卫，"
            "执行期间仅允许读取本地文件。",
            flush=True,
        )
        forward = _run_comparison(
            executable,
            "正向比较",
            local_before,
            local_after,
            workspace / "正向比较.md",
            (
                "42 人",
                "47 人",
                "比较方向：对比前（较早版本） → 对比后（较新版本）",
                "文本变化不自动代表事实已被修正",
                "### 修改 · 使用情况",
                "末班接驳",
                "### 新增 · 末班接驳",
                "### 删除 · 读者反馈",
            ),
            cli_environment,
        )
        _require_source_change(
            forward,
            "删除",
            "url:https://example.org/library/reader-feedback",
            "3",
            "夜间开放读者意见摘要",
            "https://example.org/library/reader-feedback",
        )
        _require_source_change(
            forward,
            "新增",
            "url:https://example.org/library/transit-last-service",
            "1",
            "公共交通末班时刻核对表",
            "https://example.org/library/transit-last-service",
        )
        if "### 修改 · 夜间值守" in forward:
            raise AssertionError("引用编号变化被误报为夜间值守正文修改")

        reverse = _run_comparison(
            executable,
            "反向比较",
            local_after,
            local_before,
            workspace / "反向比较.md",
            (
                "42 人",
                "47 人",
                "### 新增 · 读者反馈",
                "### 删除 · 末班接驳",
                "比较方向：对比前（较早版本） → 对比后（较新版本）",
            ),
            cli_environment,
        )
        _require_source_change(
            reverse,
            "新增",
            "url:https://example.org/library/reader-feedback",
            "3",
            "夜间开放读者意见摘要",
            "https://example.org/library/reader-feedback",
        )
        _require_source_change(
            reverse,
            "删除",
            "url:https://example.org/library/transit-last-service",
            "1",
            "公共交通末班时刻核对表",
            "https://example.org/library/transit-last-service",
        )

        identical = _run_comparison(
            executable,
            "完全相同报告",
            local_before,
            local_before,
            workspace / "完全相同报告.md",
            ("未发现文本或来源变化",),
            cli_environment,
        )
        if "## 来源变化" in identical:
            raise AssertionError("完全相同报告出现来源变化")

        ready_lines = ready_log.read_text(encoding="utf-8").splitlines() if ready_log.exists() else []
        event_lines = event_log.read_text(encoding="utf-8").splitlines() if event_log.exists() else []
        if len(ready_lines) != 3:
            raise AssertionError(f"网络守卫未覆盖三次 CLI 调用，实际初始化 {len(ready_lines)} 次")
        if event_lines:
            raise AssertionError(f"检测到外部网络访问尝试：{len(event_lines)} 次")

    print("PASS 正向比较导出的 Markdown 包含正文变化和来源新增、删除。")
    print("PASS 反向比较导出的 Markdown 将对应变化方向反转。")
    print("PASS 完全相同报告导出的 Markdown 显示未发现文本或来源变化。")
    print("PASS 三次 CLI 调用均未修改两份本地报告。")
    print("PASS 网络守卫初始化 3 次，命中 0 次；全程未访问外部模型。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"报告比较冒烟验证失败：{error}") from error
