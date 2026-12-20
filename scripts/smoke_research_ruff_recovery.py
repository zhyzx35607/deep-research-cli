"""用本地脱敏项目验证正式研究 CLI 的报告生成与回读。"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def local_project() -> dict[str, object]:
    return {
        "run_id": "ruff-recovery-smoke",
        "question": "城市热泵如何降低冬季峰值负荷？",
        "conclusions": ["高效热泵与需求响应应协同部署。"],
        "sources": [
            {
                "id": "grid-source",
                "title": "本地电网研究资料",
                "url": "https://example.org/local/grid",
                "authors": "本地研究团队",
                "date": "2026-01-15",
                "text": "热泵可在低谷时段运行，降低冬季峰值负荷。",
            },
            {
                "id": "policy-source",
                "title": "需求响应政策资料",
                "url": "https://example.org/local/policy",
                "authors": "本地政策团队",
                "date": "2026-02-20",
                "text": "需求响应可引导用户错峰用电。",
            },
        ],
    }


def cli_command() -> tuple[list[str], dict[str, str]]:
    environment = os.environ.copy()
    executable = shutil.which("deep-research")
    if executable is not None:
        environment.pop("PYTHONPATH", None)
        return [executable], environment

    source_path = ROOT / "src"
    existing_pythonpath = environment.get("PYTHONPATH")
    pythonpath = [str(source_path)]
    if existing_pythonpath:
        pythonpath.append(existing_pythonpath)
    environment["PYTHONPATH"] = os.pathsep.join(pythonpath)
    return [sys.executable, "-m", "deep_research"], environment


def check_report(project: dict[str, object], report: str) -> None:
    question = project["question"]
    conclusions = project["conclusions"]
    sources = project["sources"]
    if not isinstance(question, str) or question not in report:
        raise ValueError("报告没有包含研究问题")
    if not isinstance(conclusions, list) or not all(
        isinstance(conclusion, str) and conclusion in report for conclusion in conclusions
    ):
        raise ValueError("报告没有包含研究结论")
    if not isinstance(sources, list) or not sources:
        raise ValueError("本地项目没有来源")

    for source in sources:
        if not isinstance(source, dict):
            raise TypeError("来源必须是对象")
        for field in ("title", "url", "text"):
            value = source.get(field)
            if not isinstance(value, str) or value not in report:
                raise ValueError(f"报告没有包含来源{field}：{source.get('id')}")

    for heading in ("研究问题", "研究结论", "证据与发现", "参考文献"):
        if f"## {heading}\n" not in report:
            raise ValueError(f"报告缺少章节：{heading}")


def main() -> None:
    temporary_root = os.environ.get("TMPDIR")
    if not temporary_root:
        raise ValueError("请先将 TMPDIR 设置为可写的临时目录")

    command, environment = cli_command()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    project = local_project()
    with TemporaryDirectory(prefix="research-ruff-recovery-", dir=temporary_root) as directory:
        workspace = Path(directory)
        project_path = workspace / "research-project.json"
        report_path = workspace / "research-report.md"
        project_path.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
        arguments = [
            *command,
            "report-export",
            str(project_path),
            "--format",
            "markdown",
            "--out",
            str(report_path),
        ]
        print(f"执行正式 CLI：{shlex.join(arguments)}", flush=True)
        result = subprocess.run(
            arguments,
            cwd=workspace,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise ValueError(f"CLI 退出码为 {result.returncode}：{detail}")
        if not report_path.is_file():
            raise ValueError("CLI 没有生成 Markdown 报告")
        check_report(project, report_path.read_text(encoding="utf-8"))

    print("Ruff 修复研究报告冒烟验证通过：正式 CLI、退出码、研究问题、结论和来源信息均已核验。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Ruff 修复研究报告冒烟验证失败：{error}") from error
