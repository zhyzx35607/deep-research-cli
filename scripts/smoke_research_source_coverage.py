"""Smoke-test conclusion source coverage using sanitized repository data."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples/source_coverage/project.json"


def main() -> None:
    original_project = PROJECT.read_bytes()

    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"

    command = [
        sys.executable,
        "-m",
        "deep_research",
        "claim-source-coverage",
        str(PROJECT),
    ]
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"claim-source-coverage failed ({result.returncode}): {result.stderr.strip()}"
        )

    expected = (
        "结论 4 条；明确关联来源的结论 3 条；未关联且未声明来源 ID 的结论 1 条；含未解析来源 ID 的结论 0 条。",
        "- 结论 1：四个周五晚间延长开放后，共记录到馆 186 人次。",
        "  - 来源 ID `library-visits-summary`：首月入馆统计摘要。",
        "- 结论 2：值班记录显示，自习区通常在晚八点前坐满。",
        "  - 来源 ID `staff-observations`：馆员值班观察摘录。",
        "- 结论 3：少儿阅览室未纳入延时开放范围。",
        "  - 来源 ID `pilot-scope`：夜间开放试点说明。",
        "- 结论 4：周六是否也会延长开放，暂未找到支持资料。",
        "  - 未显式关联任何来源 ID。",
        "## 未关联且未声明来源 ID 的结论",
        "- 结论 4：周六是否也会延长开放，暂未找到支持资料。",
        "## 来源结论分布",
        "- 来源 ID `library-visits-summary`：首月入馆统计摘要；关联 1 条（结论 1）。",
        "- 来源 ID `staff-observations`：馆员值班观察摘录；关联 1 条（结论 2）。",
        "- 来源 ID `pilot-scope`：夜间开放试点说明；关联 1 条（结论 3）。",
        "- 来源 ID `maintenance-ledger`：设备维护台账；未关联任何结论。",
    )
    for snippet in expected:
        if snippet not in result.stdout:
            raise AssertionError(f"claim-source-coverage output is missing: {snippet}")

    if PROJECT.read_bytes() != original_project:
        raise AssertionError("claim-source-coverage modified the example project input")

    print(f"Command: {shlex.join(command)}")
    print(result.stdout, end="")
    print("Research claim-source-coverage smoke passed; project input is unchanged.")


if __name__ == "__main__":
    main()
