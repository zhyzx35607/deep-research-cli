"""用真实 CLI 离线核验研究报告目录筛选与摘要输出。"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def _cli_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if value
    )
    return environment


def _write_report(path: Path, project: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")


def _run_catalog(workspace: Path, arguments: list[str]) -> str:
    command = [sys.executable, "-m", "deep_research.cli", "report-catalog", *arguments]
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
        raise RuntimeError(f"report-catalog 失败（退出码 {result.returncode}）：{detail}")
    return result.stdout


def main() -> None:
    with TemporaryDirectory(prefix="research-report-catalog-smoke-") as temporary_directory:
        workspace = Path(temporary_directory)
        reports = workspace / "reports"
        selected_report = reports / "城市" / "海绵设施评估.json"
        _write_report(
            selected_report,
            {
                "title": "海绵设施与城市雨洪",
                "metadata": {
                    "report_date": "2025-03-15",
                    "tags": ["城市", "清洁水", "城市", "清洁水"],
                    "summary": "海绵设施可缓解强降雨造成的城市径流。",
                },
                "sources": [
                    {
                        "id": "demo-rainfall-a",
                        "title": "脱敏降雨记录 A",
                        "url": "https://example.org/rainfall/a",
                    },
                    {
                        "id": "demo-rainfall-b",
                        "title": "脱敏降雨记录 B",
                        "url": "https://example.org/rainfall/b",
                    },
                ],
            },
        )
        _write_report(
            reports / "较早匹配.json",
            {
                "title": "海绵设施历史评估",
                "metadata": {"report_date": "2024-12-31", "tags": ["城市", "清洁水"]},
                "sources": [{"id": "demo-old", "title": "脱敏来源", "url": "https://example.org/old"}],
            },
        )
        _write_report(
            reports / "缺少标签.json",
            {
                "title": "海绵设施标签对照",
                "metadata": {"report_date": "2025-03-20", "tags": ["城市"]},
                "sources": [],
            },
        )
        _write_report(
            reports / "缺少关键词.json",
            {
                "title": "河岸维护计划",
                "metadata": {"report_date": "2025-03-21", "tags": ["城市", "清洁水"]},
                "sources": [],
            },
        )

        catalog = _run_catalog(
            workspace,
            [
                str(reports),
                "--from-date",
                "2025-03-01",
                "--to-date",
                "2025-03-31",
                "--tag",
                "城市",
                "--tag",
                "城市",
                "--tag",
                "清洁水",
                "--keyword",
                "海绵设施",
            ],
        )
        if "海绵设施与城市雨洪" not in catalog:
            raise AssertionError("组合筛选没有保留符合条件的报告")
        for excluded_title in ("海绵设施历史评估", "海绵设施标签对照", "河岸维护计划"):
            if excluded_title in catalog:
                raise AssertionError(f"组合筛选错误地保留了报告：{excluded_title}")
        expected_summary = "海绵设施可缓解强降雨造成的城市径流。"
        if expected_summary not in catalog:
            raise AssertionError("目录没有显示报告摘要")
        if "| 2 |" not in catalog:
            raise AssertionError("目录没有显示正确的来源数量")
        if f"`{selected_report.resolve()}`" not in catalog:
            raise AssertionError("目录没有显示报告的完整文件路径")
        if "城市、清洁水、城市" in catalog or "清洁水、城市、清洁水" in catalog:
            raise AssertionError("重复标签没有去重")

        empty_catalog = _run_catalog(workspace, [str(reports), "--keyword", "不存在的演示关键词"])
        if "报告数量：0" not in empty_catalog or "未找到符合条件的报告。" not in empty_catalog:
            raise AssertionError("空结果没有显示明确的零条报告提示")

        print("冒烟验证通过：日期、重复标签、标签和关键词组合筛选、空结果及报告摘要均正确。")


if __name__ == "__main__":
    main()
