"""用当前 checkout 的正式 CLI 复验本地研究样例、报告正文和引用来源。"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN_SMOKE = ROOT / "scripts" / "smoke_research_markdown_export.py"


def main() -> None:
    executable_path = Path(sys.executable).with_name("deep-research")
    if not executable_path.is_file() or not os.access(executable_path, os.X_OK):
        raise RuntimeError(
            f"未找到当前 Python 环境的已安装 deep-research 命令：{executable_path}；"
            "请先安装项目开发依赖"
        )
    executable = str(executable_path)

    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["PATH"] = os.pathsep.join(
        [str(Path(executable).parent), environment.get("PATH", "")]
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    command = [executable]

    print(f"启动当前 checkout 的正式 CLI：{command!r} --help", flush=True)
    subprocess.run(
        [*command, "--help"],
        cwd=ROOT,
        env=environment,
        check=True,
        timeout=30,
    )

    print("使用本地样例执行正式报告导出烟测。", flush=True)
    subprocess.run(
        [sys.executable, str(MARKDOWN_SMOKE)],
        cwd=ROOT,
        env=environment,
        check=True,
        timeout=120,
    )

    print("研究 CLI 恢复烟测通过：报告正文、引用来源和输出文件均已核对。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"研究 CLI 恢复烟测失败：{error}") from error
