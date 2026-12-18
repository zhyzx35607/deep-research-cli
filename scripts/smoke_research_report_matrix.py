"""用真实 CLI 离线核验 Markdown 报告主题矩阵与引用提示。"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]

FIRST_REPORT = """# 城市储能试点评估

## 晚间削峰

电池储能把晚间峰值负荷降低 18%。[1]

## 全寿命成本

系统每千瓦时造价约为 1,200 美元。[2]

## 参考文献

[1] 市政电网储能试点月报 (https://example.org/storage-pilot)
[2] 储能设备成本公开数据 (https://example.org/storage-cost)
"""

SECOND_REPORT = """# 区域电力灵活性评估

## 晚间削峰

抽水蓄能把晚间峰值负荷降低 11%。[1]

## 居民账单

试点用户月均账单减少 7 美元。[2]

## 参考文献

[1] 公用事业需求响应评估 (https://example.org/demand-response)
"""


def _cli_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if value
    )
    return environment


def main() -> None:
    with TemporaryDirectory(prefix="research-report-matrix-smoke-") as temporary_directory:
        workspace = Path(temporary_directory)
        first_report = workspace / "储能评估.md"
        second_report = workspace / "电力灵活性评估.md"
        output = workspace / "结果" / "主题对照.md"
        first_report.write_text(FIRST_REPORT, encoding="utf-8")
        second_report.write_text(SECOND_REPORT, encoding="utf-8")

        command = [
            sys.executable,
            "-m",
            "deep_research",
            "report-matrix",
            str(first_report),
            str(second_report),
            "--out",
            str(output),
        ]
        print(f"执行仓库 CLI：{shlex.join(command)}", flush=True)
        result = subprocess.run(
            command,
            cwd=workspace,
            env=_cli_environment(),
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
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "无错误输出"
            raise RuntimeError(f"report-matrix 失败（退出码 {result.returncode}）：{detail}")
        if not output.is_file():
            raise AssertionError(f"report-matrix 没有生成结果文件：{output}")

        markdown = output.read_text(encoding="utf-8")
        required_content = (
            "晚间削峰",
            "电池储能把晚间峰值负荷降低 18%。",
            "抽水蓄能把晚间峰值负荷降低 11%。",
            "系统每千瓦时造价约为 1,200 美元。",
            "试点用户月均账单减少 7 美元。",
            "市政电网储能试点月报",
            "https://example.org/storage-pilot",
            "公用事业需求响应评估",
            "https://example.org/demand-response",
            "全寿命成本",
            "居民账单",
        )
        missing = [value for value in required_content if value not in markdown]
        if missing:
            raise AssertionError(f"报告矩阵缺少预期对照内容：{', '.join(missing)}")
        peak_row = next(
            (line for line in markdown.splitlines() if line.startswith("| 晚间削峰 |")),
            None,
        )
        if peak_row is None:
            raise AssertionError("报告矩阵缺少晚间削峰主题的横向对照行")
        for source_clue in (
            "电池储能把晚间峰值负荷降低 18%。",
            "抽水蓄能把晚间峰值负荷降低 11%。",
            "市政电网储能试点月报",
            "公用事业需求响应评估",
        ):
            if source_clue not in peak_row:
                raise AssertionError(f"主题对照行缺少结论或来源线索：{source_clue}")
        if "本报告未设此主题。" not in markdown:
            raise AssertionError("报告矩阵没有提示两份报告间缺失的主题")
        if "但未找到对应参考文献条目。" not in markdown:
            raise AssertionError("报告矩阵没有提示未注明引用来源的结论")

        print("冒烟验证通过：两份真实 Markdown 报告均保留结论与来源，且展示缺失主题和引用提示。")


if __name__ == "__main__":
    main()
