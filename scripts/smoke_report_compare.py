"""用隔离安装的 deep-research CLI 离线冒烟验证报告比较。"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

RENUMBERED_BEFORE = """# 传感器试点报告

## 结果

灌溉计量显示夏季用水减少 12%。[1]

志愿者每周记录 6 小时维护工作。[2]

## 参考文献

[1] 市政灌溉计量记录 — https://example.org/water-meter
[2] 园艺志愿者工作日志 — https://example.org/volunteer-log
"""

RENUMBERED_AFTER = """# 传感器试点报告

## 结果

灌溉计量显示夏季用水减少 12%。[2]

志愿者每周记录 6 小时维护工作。[1]

## 参考文献

[1] 园艺志愿者工作日志 — https://example.org/volunteer-log
[2] 市政灌溉计量记录 — https://example.org/water-meter
"""


def _test_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    for name in tuple(environment):
        if "API_KEY" in name.upper():
            environment.pop(name)
    environment["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return environment


def _run_comparison(
    executable: Path,
    name: str,
    before: Path,
    after: Path,
    output: Path,
    required: tuple[str, ...],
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
        env=_test_environment(),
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


def _run_case(
    executable: Path,
    workspace: Path,
    name: str,
    before_text: str,
    after_text: str,
    required: tuple[str, ...],
) -> str:
    case_directory = workspace / name
    case_directory.mkdir()
    before = case_directory / "比较前.md"
    after = case_directory / "比较后.md"
    before.write_text(before_text, encoding="utf-8")
    after.write_text(after_text, encoding="utf-8")
    return _run_comparison(
        executable,
        name,
        before,
        after,
        case_directory / "比较结果.md",
        required,
    )


def main() -> None:
    repository = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(
        prefix="report-compare-smoke-", dir=os.environ.get("TMPDIR")
    ) as temporary_directory:
        workspace = Path(temporary_directory).resolve()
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

        example_before = repository / "examples" / "report-compare" / "旧版.md"
        example_after = repository / "examples" / "report-compare" / "新版.md"
        example_comparison = _run_comparison(
            executable,
            "正文章节及来源变化",
            example_before,
            example_after,
            workspace / "正文章节及来源变化.md",
            (
                "42 人",
                "47 人",
                "末班接驳",
                "新增",
                "删除",
                "夜间开放读者意见摘要",
            ),
        )
        if "### 修改 · 夜间值守" in example_comparison:
            raise AssertionError("引用编号变化被误报为夜间值守正文修改")

        renumbered = _run_case(
            executable,
            workspace,
            "引用纯重编号",
            RENUMBERED_BEFORE,
            RENUMBERED_AFTER,
            ("未发现文本变化",),
        )
        if "来源变化" in renumbered:
            raise AssertionError("引用纯重编号被误报为来源变化")

        _run_case(
            executable,
            workspace,
            "完全相同报告",
            RENUMBERED_BEFORE,
            RENUMBERED_BEFORE,
            ("未发现文本变化",),
        )

    print("PASS 正文改写、新增章节和来源删除均出现在生成的 Markdown 中。")
    print("PASS 引用重编号与完全相同报告均显示未发现文本变化。")
    print("PASS 三组 CLI 输入报告字节均保持不变。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"报告比较冒烟验证失败：{error}") from error
