"""用隔离安装的 deep-research CLI 离线冒烟验证报告比较。"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path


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

        before = repository / "examples" / "report-compare" / "旧版.md"
        after = repository / "examples" / "report-compare" / "新版.md"
        local_before = workspace / "旧版.md"
        local_after = workspace / "新版.md"
        shutil.copyfile(before, local_before)
        shutil.copyfile(after, local_after)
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
        )
        if "## 来源变化" in identical:
            raise AssertionError("完全相同报告出现来源变化")

    print("PASS 正向比较导出的 Markdown 包含正文变化和来源新增、删除。")
    print("PASS 反向比较导出的 Markdown 将对应变化方向反转。")
    print("PASS 完全相同报告导出的 Markdown 显示未发现文本或来源变化。")
    print("PASS 三次 CLI 调用均未修改两份本地报告。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"报告比较冒烟验证失败：{error}") from error
