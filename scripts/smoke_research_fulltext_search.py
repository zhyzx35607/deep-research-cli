"""通过真实 CLI 验证报告全文搜索、目录筛选和只读 Markdown 导出。"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
KEYWORD = "树荫 [A+B]"
MATCHES = (
    (
        Path("报告甲.json"),
        "结论",
        6,
        "午后树荫 [A+B]让步行街地表更凉爽，呈现甲报告的现场观察。",
    ),
    (
        Path("研读") / "报告乙.md",
        "现场记录",
        6,
        "记录显示午后树荫 [A+B]能缓和商业街热感，形成乙报告的独立观察。",
    ),
)
BEFORE_CONTEXT = "命中前一行记录乙报告的气温读数。"
AFTER_CONTEXT = "命中后一行补记乙报告的风速读数。"
NONMATCH_CONTEXT = "树荫 A 仅为字面短语对照，含有不同的连续字符。"
OUTSIDE_CONTEXT = "目录外树荫 [A+B]观察用于验证搜索范围，包含丙报告的独立标记。"
_MARKDOWN_LINK = re.compile(r"\[[^\]]+\]\((?:<([^>]+)>|([^)]*))\)")


def _cli_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if value
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def _write_json_report(path: Path, run_id: str, title: str, context: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "run_id": run_id,
                "question": title,
                "conclusions": [{"text": context}],
                "sources": [],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _run_cli(arguments: list[str], workspace: Path, environment: dict[str, str]) -> str:
    command = [sys.executable, "-m", "deep_research", *arguments]
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=workspace,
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
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "无错误输出"
        raise AssertionError(f"正式 CLI 失败（退出码 {result.returncode}）：{detail}")
    return result.stdout


def _assert_matches(output: str, report_directory: Path) -> None:
    blocks = output.strip().split("\n\n")
    for relative_path, section, line_number, context in MATCHES:
        expected_path = (report_directory / relative_path).resolve()
        matching_blocks = [
            block
            for block in blocks
            if (
                f"路径：{expected_path}" in block
                and f"相对路径：{relative_path.as_posix()}" in block
                and section in block
                and f"行号：{line_number}\n" in block
                and context in block
            )
        ]
        if not matching_blocks:
            raise AssertionError(
                f"搜索结果缺少关联的报告路径、章节、物理行号或命中上下文：{relative_path}"
            )
        if relative_path.suffix == ".md" and not any(
            BEFORE_CONTEXT in block and AFTER_CONTEXT in block for block in matching_blocks
        ):
            raise AssertionError("Markdown 搜索结果缺少命中前后邻接行")


def _assert_markdown_export(export_path: Path, report_directory: Path) -> None:
    if not export_path.is_file():
        raise AssertionError("report-search 没有生成 --out 指定的 Markdown 文件")

    markdown = export_path.read_text(encoding="utf-8")
    blocks = markdown.strip().split("\n\n")
    for relative_path, section, line_number, context in MATCHES:
        expected_path = (report_directory / relative_path).resolve()
        matched = False
        for block in blocks:
            for match in _MARKDOWN_LINK.finditer(block):
                target = match.group(1) or match.group(2)
                parsed = urlsplit(target)
                if parsed.scheme or parsed.netloc:
                    continue
                linked_path = (export_path.parent / unquote(parsed.path)).resolve()
                if (
                    linked_path == expected_path
                    and parsed.fragment == f"L{line_number}"
                    and f"- 章节：{section}" in block
                    and f"- 行号：{line_number}" in block
                    and context in block
                    and (
                        relative_path.suffix != ".md"
                        or BEFORE_CONTEXT in block
                        and AFTER_CONTEXT in block
                    )
                ):
                    matched = True
                    break
            if matched:
                break
        if not matched:
            raise AssertionError(f"Markdown 导出缺少关联的本地链接、行号或上下文：{relative_path}")
    if OUTSIDE_CONTEXT in markdown:
        raise AssertionError("Markdown 导出包含 --dir 范围以外的报告")


def main() -> None:
    with tempfile.TemporaryDirectory(
        prefix="research-fulltext-search-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        workspace = Path(temporary)
        report_directory = workspace / "selected_reports"
        json_report = report_directory / MATCHES[0][0]
        markdown_report = report_directory / MATCHES[1][0]
        nonmatch_report = report_directory / "字面短语对照.json"
        outside_report = workspace / "outside" / "目录外报告丙.json"
        _write_json_report(
            json_report, "smoke-report-a", "城市步行环境报告甲", MATCHES[0][3]
        )
        markdown_report.parent.mkdir(parents=True)
        markdown_report.write_text(
            "# 商业街热感观察报告乙\n\n## 现场记录\n\n"
            f"{BEFORE_CONTEXT}\n{MATCHES[1][3]}\n{AFTER_CONTEXT}\n",
            encoding="utf-8",
        )
        _write_json_report(
            nonmatch_report, "smoke-nonmatch", "字面短语搜索对照", NONMATCH_CONTEXT
        )
        _write_json_report(
            outside_report, "smoke-report-c", "目录外城市观察报告丙", OUTSIDE_CONTEXT
        )
        source_reports = (json_report, markdown_report, nonmatch_report, outside_report)
        original_bytes = {path: path.read_bytes() for path in source_reports}
        environment = _cli_environment()

        try:
            all_reports = _run_cli(
                ["report-search", KEYWORD, "--dir", str(workspace)], workspace, environment
            )
            if str(outside_report.resolve()) not in all_reports or OUTSIDE_CONTEXT not in all_reports:
                raise AssertionError("用于验证目录筛选的目录外报告没有被正式 CLI 检索到")

            search_arguments = [
                "report-search",
                KEYWORD,
                "--dir",
                str(report_directory),
                "--context",
                "1",
            ]
            selected = _run_cli(search_arguments, workspace, environment)
            _assert_matches(selected, report_directory)
            for excluded in (
                str(outside_report.resolve()),
                outside_report.name,
                OUTSIDE_CONTEXT,
                nonmatch_report.name,
                NONMATCH_CONTEXT,
            ):
                if excluded in selected:
                    raise AssertionError(f"字面短语或 --dir 筛选错误地包含报告内容：{excluded}")

            no_hit = _run_cli(
                ["report-search", "绝无此词-FULLTEXT-731", "--dir", str(report_directory)],
                workspace,
                environment,
            )
            if "未找到匹配内容" not in no_hit:
                raise AssertionError("无命中搜索没有显示清晰的未找到提示")

            export_path = workspace / "exports" / "搜索结果.md"
            exported = _run_cli(
                [*search_arguments, "--out", str(export_path)], workspace, environment
            )
            _assert_matches(exported, report_directory)
            _assert_markdown_export(export_path, report_directory)
        finally:
            changed = [
                path
                for path, before in original_bytes.items()
                if not path.is_file() or path.read_bytes() != before
            ]
            if changed:
                raise AssertionError(f"全文搜索或导出改变了输入报告字节：{changed}")

    print("报告全文搜索冒烟验证通过，已核验多报告、字面短语、目录筛选、前后邻接行、无结果、Markdown 导出和输入字节不变。")


if __name__ == "__main__":
    main()
