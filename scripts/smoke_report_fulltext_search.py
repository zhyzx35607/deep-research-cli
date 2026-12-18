"""端到端验证 JSON/Markdown 报告全文搜索和 Markdown 导出。"""

from __future__ import annotations

import hashlib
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
KEYWORD = "树荫"
MATCHES = (
    (Path("报告甲.json"), 6, "午后树荫让步行街地表更凉爽，呈现甲报告的现场观察。"),
    (Path("研读") / "报告乙.md", 6, "记录显示午后树荫能缓和商业街热感，形成乙报告的独立观察。"),
)
_MARKDOWN_LINK = re.compile(r"\[[^\]]+\]\((?:<([^>]+)>|([^)]*))\)")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _line_is_present(block: str, line_number: int) -> bool:
    return any(
        marker in block
        for marker in (
            f"行号：{line_number}",
            f"行号: {line_number}",
            f"行：{line_number}",
            f"第 {line_number} 行",
            f"第{line_number}行",
            f":{line_number}:",
            f"#L{line_number}",
            f"#line-{line_number}",
        )
    )


def _assert_stdout_matches(output: str) -> None:
    for relative_path, line_number, context in MATCHES:
        blocks = output.strip().split("\n\n")
        if not any(
            str(relative_path) in block
            and context in block
            and _line_is_present(block, line_number)
            for block in blocks
        ):
            raise AssertionError(
                f"搜索输出未将相对路径、实际行号和命中上下文关联起来：{relative_path}:{line_number}"
            )
    if KEYWORD not in output:
        raise AssertionError("搜索输出缺少中文关键词")


def _assert_markdown_export(export_path: Path, report_directory: Path) -> None:
    if not export_path.is_file():
        raise AssertionError("report-search 没有生成 --out 指定的 Markdown 文件")

    markdown = export_path.read_text(encoding="utf-8")
    parsed_links = []
    for match in _MARKDOWN_LINK.finditer(markdown):
        target = match.group(1) or match.group(2)
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc:
            continue
        linked_path = (export_path.parent / unquote(parsed.path)).resolve()
        for relative_path, line_number, context in MATCHES:
            expected_path = (report_directory / relative_path).resolve()
            if linked_path != expected_path:
                continue
            if parsed.fragment not in {
                f"L{line_number}",
                f"line-{line_number}",
                str(line_number),
            }:
                continue
            if context not in markdown:
                raise AssertionError(f"Markdown 导出缺少命中上下文：{relative_path}")
            parsed_links.append((relative_path, line_number))

    expected_links = {MATCHES[index][:2] for index in range(len(MATCHES))}
    if not expected_links.issubset(set(parsed_links)):
        raise AssertionError("Markdown 导出缺少指向本地报告实际行号的链接")
    if KEYWORD not in markdown:
        raise AssertionError("Markdown 导出缺少中文搜索关键词")


def _run_cli(arguments: list[str], workspace: Path, environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "deep_research", *arguments]
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    return subprocess.run(
        command,
        cwd=workspace,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="report-fulltext-search-") as temporary:
        workspace = Path(temporary)
        report_directory = workspace / "reports"
        nested_directory = report_directory / "研读"
        nested_directory.mkdir(parents=True)
        source_reports = (
            report_directory / MATCHES[0][0],
            report_directory / MATCHES[1][0],
        )
        source_reports[0].write_text(
            json.dumps(
                {
                    "run_id": "smoke-report-a",
                    "question": "城市步行环境报告甲",
                    "conclusions": [{"text": MATCHES[0][2]}],
                    "sources": [],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        source_reports[1].write_text(
            "# 商业街热感观察报告乙\n\n## 现场记录\n\n非命中的独立背景说明。\n"
            f"{MATCHES[1][2]}\n",
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment.pop("PYTHONHOME", None)
        source_path = str(ROOT / "src")
        environment["PYTHONPATH"] = os.pathsep.join(
            path for path in (source_path, environment.get("PYTHONPATH", "")) if path
        )
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        original_hashes = {path: _sha256(path) for path in source_reports}
        export_path = workspace / "exports" / "搜索结果.md"

        search = _run_cli(
            ["report-search", KEYWORD, "--dir", str(report_directory)],
            workspace,
            environment,
        )
        no_hit = _run_cli(
            ["report-search", "绝无此词", "--dir", str(report_directory)],
            workspace,
            environment,
        )
        export = _run_cli(
            [
                "report-search",
                KEYWORD,
                "--dir",
                str(report_directory),
                "--out",
                str(export_path),
            ],
            workspace,
            environment,
        )

        final_hashes = {path: _sha256(path) for path in source_reports}
        if final_hashes != original_hashes:
            changed = [path for path in source_reports if final_hashes[path] != original_hashes[path]]
            raise AssertionError(f"全文搜索或导出修改了源报告：{changed}")

        for stage, result in (("全文搜索", search), ("无命中搜索", no_hit), ("Markdown 导出", export)):
            if result.returncode != 0:
                raise AssertionError(
                    f"{stage} CLI 失败（退出码 {result.returncode}）：{result.stderr or result.stdout}"
                )
        _assert_stdout_matches(search.stdout)
        if "未找到匹配内容" not in no_hit.stdout:
            raise AssertionError("无命中搜索没有显示清晰的未找到提示")
        _assert_markdown_export(export_path, report_directory)

    print("JSON/Markdown 报告全文搜索冒烟验证通过：跨文件路径、行号、命中上下文、无命中提示及只读导出均符合预期。")


if __name__ == "__main__":
    main()
