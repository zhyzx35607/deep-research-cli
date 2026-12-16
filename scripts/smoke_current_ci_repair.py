#!/usr/bin/env python3
"""安装项目并离线核验本地报告的证据清单导出和回读。"""

from __future__ import annotations

import argparse
import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "report_evidence_reader" / "报告甲.json"
COLUMNS = (
    "证据编号",
    "章节",
    "结论关联",
    "发现关联",
    "来源标题",
    "来源链接",
    "摘录",
    "证据状态",
)
EXPECTED = {
    "结论关联": "结论甲：遮阳棚下的午后体感温度较低。",
    "来源标题": "报告甲的本地观察记录",
    "来源链接": "https://example.org/report-evidence/a",
    "摘录": "报告甲独有的中文摘录：遮阳棚下的午后体感温度较低。",
}


def _clean_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    for name in tuple(environment):
        upper_name = name.upper()
        if any(
            marker in upper_name
            for marker in ("API_KEY", "API_TOKEN", "ACCESS_TOKEN", "AUTH_TOKEN")
        ) or upper_name.startswith(
            (
                "ANTHROPIC_",
                "AZURE_OPENAI_",
                "DEEPSEEK_",
                "GEMINI_",
                "GOOGLE_",
                "HUGGINGFACE_",
                "MISTRAL_",
                "OPENAI_",
                "OPENROUTER_",
                "XAI_",
            )
        ):
            environment.pop(name)
    return environment


def _run(
    command: list[str], *, cwd: Path, environment: dict[str, str], timeout: int
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        check=False,
    )


def _bootstrap_cli(workspace: Path, environment: dict[str, str]) -> Path:
    source = workspace / "source"
    source.mkdir()
    for name in ("LICENSE", "README.md", "pyproject.toml"):
        shutil.copy2(ROOT / name, source / name)
    shutil.copytree(ROOT / "src", source / "src")

    environment_directory = workspace / "venv"
    create = _run(
        [sys.executable, "-m", "venv", str(environment_directory)],
        cwd=workspace,
        environment=environment,
        timeout=60,
    )
    if create.returncode:
        raise RuntimeError(f"创建临时虚拟环境失败，退出码 {create.returncode}")

    if os.name == "nt":
        scripts_directory = environment_directory / "Scripts"
        python = scripts_directory / "python.exe"
        executable = scripts_directory / "deep-research.exe"
    else:
        scripts_directory = environment_directory / "bin"
        python = scripts_directory / "python"
        executable = scripts_directory / "deep-research"

    cache_directory = workspace / "pip-cache"
    cache_directory.mkdir()
    install = _run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--cache-dir",
            str(cache_directory),
            ".[dev]",
        ],
        cwd=source,
        environment=environment,
        timeout=600,
    )
    if install.returncode:
        detail = install.stderr.strip() or install.stdout.strip()
        raise RuntimeError(f"临时环境安装项目及开发依赖失败：{detail}")
    if not executable.is_file():
        raise RuntimeError("安装完成后没有生成 deep-research 命令")
    print("已在临时虚拟环境中安装项目及开发依赖。")
    return executable


def _find_cli() -> Path:
    executable_name = "deep-research.exe" if os.name == "nt" else "deep-research"
    adjacent = Path(sys.executable).parent / executable_name
    if adjacent.is_file():
        return adjacent
    located = shutil.which("deep-research")
    if located:
        return Path(located)
    raise RuntimeError("找不到已安装的 deep-research 命令，请使用 --bootstrap 创建临时环境。")


def _run_cli(
    cli: Path,
    arguments: list[str],
    *,
    cwd: Path,
    environment: dict[str, str],
) -> str:
    result = _run(
        [str(cli), *arguments],
        cwd=cwd,
        environment=environment,
        timeout=60,
    )
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "没有错误输出"
        raise RuntimeError(f"deep-research {' '.join(arguments[:2])} 失败：{detail}")
    return result.stdout


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as exported_file:
        reader = csv.DictReader(exported_file)
        if reader.fieldnames != list(COLUMNS):
            raise AssertionError("CSV 清单列名不符合预期")
        return list(reader)


def _read_markdown(path: Path) -> list[dict[str, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    expected_header = "| " + " | ".join(COLUMNS) + " |"
    expected_separator = "| " + " | ".join("---" for _ in COLUMNS) + " |"
    if len(lines) < 2 or lines[:2] != [expected_header, expected_separator]:
        raise AssertionError("Markdown 清单表头或分隔行不符合预期")

    rows = []
    for line in lines[2:]:
        if not line.startswith("| ") or not line.endswith(" |"):
            raise AssertionError("Markdown 清单包含格式不正确的表格行")
        values = [cell.strip() for cell in line[2:-2].split(" | ")]
        if len(values) != len(COLUMNS):
            raise AssertionError("Markdown 清单表格列数不符合预期")
        rows.append(dict(zip(COLUMNS, values)))
    return rows


def _verify_export(path: Path, export_format: str) -> int:
    rows = _read_csv(path) if export_format == "csv" else _read_markdown(path)
    if len(rows) != 1:
        raise AssertionError(f"{export_format} 清单应包含一条关联结论的证据")
    row = rows[0]
    for column, expected in EXPECTED.items():
        if row[column] != expected:
            raise AssertionError(f"{export_format} 清单的“{column}”字段与本地报告不符")
    return len(rows)


def _verify_reader_output(output: str) -> None:
    missing = [value for value in EXPECTED.values() if value not in output]
    if missing:
        raise AssertionError("report-evidence 输出缺少本地报告的结论或来源信息")


def main() -> int:
    parser = argparse.ArgumentParser(description="离线核验已安装命令的证据清单导出和报告回读。")
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="在临时虚拟环境中安装项目及开发依赖，再运行已安装命令",
    )
    arguments = parser.parse_args()

    fixture_bytes = FIXTURE.read_bytes()
    with TemporaryDirectory(prefix="current-ci-repair-smoke-") as temporary:
        workspace = Path(temporary)
        environment = _clean_environment()
        cli = _bootstrap_cli(workspace, environment) if arguments.bootstrap else _find_cli()

        report = workspace / "fixtures" / FIXTURE.name
        report.parent.mkdir()
        report.write_bytes(fixture_bytes)
        copied_bytes = report.read_bytes()
        if copied_bytes != fixture_bytes:
            raise AssertionError("临时报告副本与仓库中的本地报告不一致")
        print("已复制并校验脱敏本地报告；后续命令仅读取此临时副本。")

        exports = workspace / "exports"
        exports.mkdir()
        markdown = exports / "报告甲证据清单.md"
        csv_export = exports / "报告甲证据清单.csv"
        for export_format, output in (("markdown", markdown), ("csv", csv_export)):
            _run_cli(
                cli,
                [
                    "evidence-export",
                    str(report),
                    "--format",
                    export_format,
                    "--section",
                    "结论",
                    "--out",
                    str(output),
                ],
                cwd=workspace,
                environment=environment,
            )
            if not output.is_file():
                raise AssertionError(f"CLI 未生成 {export_format} 证据清单")
            row_count = _verify_export(output, export_format)
            print(
                "真实 CLI 调用通过：deep-research evidence-export "
                f"--format {export_format} --section 结论；"
                f"已回读并校验 {row_count} 条证据。"
            )

        reader_output = _run_cli(
            cli,
            ["report-evidence", str(report), "--conclusion", "1"],
            cwd=workspace,
            environment=environment,
        )
        _verify_reader_output(reader_output)
        print(
            "真实 CLI 调用通过：deep-research report-evidence --conclusion 1；"
            "已回读并校验结论、来源链接和摘录。"
        )

        if FIXTURE.read_bytes() != fixture_bytes or report.read_bytes() != copied_bytes:
            raise AssertionError("CLI 调用后本地输入报告内容发生变化")

    print("验收通过：脱敏本地报告未触发付费模型或外网研究服务调用。")
    print("验收通过：仓库中的本地报告及临时输入副本均未被修改。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"CI 修复冒烟验证失败：{error}") from error
