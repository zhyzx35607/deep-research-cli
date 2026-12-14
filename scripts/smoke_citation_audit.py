#!/usr/bin/env python3
"""用正式 CLI 验证引用审计示例及其行号定位。"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "examples" / "citation_audit" / "report.md"
REFERENCE_ROW = re.compile(r"^\s*\[(\d+)\]\s+(.+)$")
URL = re.compile(r"https?://[^\s)>]+")


def _issue_block(output: str, label: str) -> str:
    lines = output.splitlines()
    start = next(
        (index for index, line in enumerate(lines) if f"**{label}**" in line),
        None,
    )
    if start is None:
        raise AssertionError(f"检查结果缺少“{label}”问题")
    end = next(
        (index for index in range(start + 1, len(lines)) if lines[index].startswith("- **")),
        len(lines),
    )
    return "\n".join(lines[start:end])


def _reported_lines(block: str, expected: set[int], label: str) -> None:
    locations = {int(value) for value in re.findall(r"第\s*(\d+)\s*行", block)}
    if not locations:
        raise AssertionError(f"“{label}”结果没有可定位行号")
    if not expected.issubset(locations):
        raise AssertionError(
            f"“{label}”结果行号为 {sorted(locations)}，未定位到示例中的 {sorted(expected)}"
        )


def _reference_rows(lines: list[str]) -> dict[str, list[tuple[int, str]]]:
    heading = next(
        (index for index, line in enumerate(lines) if re.match(r"^\s*##\s+参考文献\s*$", line)),
        None,
    )
    if heading is None:
        raise AssertionError("示例报告缺少“## 参考文献”章节")
    entries: dict[str, list[tuple[int, str]]] = {}
    for line_number, line in enumerate(lines[heading + 1 :], heading + 2):
        match = REFERENCE_ROW.match(line)
        if match:
            entries.setdefault(match.group(1), []).append((line_number, match.group(2)))
    return entries


def _addresses(entry: str) -> set[str]:
    return {match.rstrip(".,;]") for match in URL.findall(entry)}


def main() -> None:
    temp_root_value = os.environ.get("TMPDIR")
    if not temp_root_value:
        raise SystemExit("请先设置 TMPDIR，再运行引用审计冒烟脚本。")
    temp_root = Path(temp_root_value).expanduser().resolve()
    if not temp_root.is_dir():
        raise SystemExit(f"TMPDIR 不是已存在的目录：{temp_root}")

    executable = os.environ.get("DEEP_RESEARCH_CLI") or shutil.which("deep-research")
    if not executable:
        raise SystemExit("请先安装项目，并确保 deep-research 命令位于 PATH 中。")
    original = REPORT.read_bytes()
    report_lines = original.decode("utf-8").splitlines()
    references = _reference_rows(report_lines)
    missing_line = next(
        (number for number, line in enumerate(report_lines, 1) if "[9]" in line), None
    )
    unused_lines = {number for number, _ in references.get("3", [])}
    shared_urls = _addresses(references.get("2", [(-1, "")])[0][1]) & _addresses(
        references.get("4", [(-1, "")])[0][1]
    )
    shared_urls = {
        address
        for address in shared_urls
        if urlsplit(address).hostname and urlsplit(address).hostname.endswith("example.org")
    }
    duplicate_lines = {
        number
        for key in ("2", "4")
        for number, entry in references.get(key, [])
        if _addresses(entry) & shared_urls
    }
    if missing_line is None or not unused_lines or not shared_urls or len(duplicate_lines) < 2:
        raise AssertionError("示例未包含预期的 [9]、未使用 [3] 和 [2]/[4] 重复地址缺陷")

    with tempfile.TemporaryDirectory(prefix="citation-audit-smoke-", dir=temp_root) as directory:
        workspace = Path(directory).resolve()
        if not workspace.is_relative_to(temp_root):
            raise AssertionError("临时工作目录未创建在 TMPDIR 内")
        result_path = workspace / "引用审计结果.md"
        result = subprocess.run(
            [executable, "citation-audit", str(REPORT), "--out", str(result_path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        if REPORT.read_bytes() != original:
            raise AssertionError("引用审计修改了原示例报告内容")
        if result.returncode != 1:
            raise AssertionError(f"缺陷报告应以状态 1 退出，实际为 {result.returncode}")
        output = result_path.read_text(encoding="utf-8")

    missing = _issue_block(output, "无对应来源")
    if "[9]" not in missing:
        raise AssertionError("缺失来源结果未指出 [9]")
    _reported_lines(missing, {missing_line}, "缺失来源 [9]")

    unused = _issue_block(output, "正文未使用来源")
    if "[3]" not in unused:
        raise AssertionError("未使用来源结果未指出 [3]")
    _reported_lines(unused, unused_lines, "未使用来源 [3]")

    duplicate = _issue_block(output, "重复来源地址")
    if not any(address in duplicate for address in shared_urls):
        raise AssertionError("重复来源地址结果未指出 [2]/[4] 共享的 example.org 地址")
    _reported_lines(duplicate, duplicate_lines, "重复来源地址 [2]/[4]")
    print("引用审计 CLI 冒烟验证通过：三类问题均定位到示例行号，原报告未改变。")


if __name__ == "__main__":
    main()
