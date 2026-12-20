"""在临时目录使用已安装 CLI 读取脱敏报告并核验实际比较文件。"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from smoke_report_comparison import _NETWORK_GUARD, NEW_REPORT, OLD_REPORT


def main() -> None:
    executable_name = "deep-research.exe" if os.name == "nt" else "deep-research"
    executable = Path(sys.executable).parent / executable_name
    if not executable.is_file():
        raise RuntimeError('请先在当前 Python 环境执行 python -m pip install -e ".[dev]"。')

    with tempfile.TemporaryDirectory(prefix="research-cli-ci-recovery-") as directory:
        workspace = Path(directory).resolve()
        before = workspace / "旧版脱敏报告.md"
        after = workspace / "新版脱敏报告.md"
        before.write_text(OLD_REPORT, encoding="utf-8")
        after.write_text(NEW_REPORT, encoding="utf-8")
        original_inputs = {path: path.read_bytes() for path in (before, after)}
        guard = workspace / "network-guard"
        guard.mkdir()
        (guard / "sitecustomize.py").write_text(_NETWORK_GUARD, encoding="utf-8")
        environment = {
            key: value
            for key, value in os.environ.items()
            if key not in {"PYTHONPATH", "PYTHONHOME"}
            and not key.startswith("OPENAI_")
            and not key.endswith(("_API_KEY", "_BASE_URL", "_TOKEN", "_SECRET", "_PASSWORD"))
        }
        environment.update(PYTHONPATH=str(guard), PYTHONDONTWRITEBYTECODE="1")
        print(f"临时工作目录：{workspace}", flush=True)

        def run(arguments: list[str]) -> str:
            ready = workspace / "guard-ready"
            events = workspace / "network-events.log"
            ready.unlink(missing_ok=True)
            command = [str(executable), *arguments]
            print(f"执行已安装 CLI：{shlex.join(command)}", flush=True)
            result = subprocess.run(
                command,
                cwd=workspace,
                env={
                    **environment,
                    "REPORT_COMPARISON_NETWORK_READY": str(ready),
                    "REPORT_COMPARISON_NETWORK_EVENTS": str(events),
                },
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
                check=False,
            )
            print(result.stdout, end="")
            print(f"CLI 退出码：{result.returncode}", flush=True)
            assert result.returncode == 0, result.stderr
            assert not result.stderr.strip(), result.stderr
            assert ready.is_file(), "CLI 未加载禁网守卫"
            assert not events.exists(), "CLI 尝试联网"
            assert all(path.read_bytes() == data for path, data in original_inputs.items()), (
                "CLI 改写了输入报告"
            )
            return result.stdout

        for name, target in (("正文与来源变化", after), ("相同报告", before)):
            arguments = ["report-compare", str(before), str(target)]
            terminal = run(arguments)
            output = workspace / f"{name}.md"
            confirmation = run([*arguments, "--output", str(output)])
            assert output.is_file(), f"未生成比较文件：{output}"
            markdown = output.read_text(encoding="utf-8")
            assert markdown == terminal, "导出内容与终端正文不同"
            assert str(output) in confirmation, "CLI 未确认输出路径"
            if target == after:
                for expected in (
                    "夏季灌溉用水减少 12%",
                    "夏季灌溉用水减少 18%",
                    "### 删除 · 风险",
                    "### 新增 · 维护计划",
                    "### 新增 · `url:https://example.org/soil-sensors`",
                    "### 删除 · `url:https://example.org/volunteer-log`",
                ):
                    assert expected in markdown, f"比较文件缺少：{expected}"
            else:
                assert "未发现文本或来源变化。" in markdown
                assert "## 段落变化" not in markdown
                assert "## 来源变化" not in markdown
            print(f"产物回读通过：{output.name}，{output.stat().st_size} 字节", flush=True)
        print("冒烟通过：已安装入口、正文和来源变化、无变化、输入只读、零网络访问。")


if __name__ == "__main__":
    main()
