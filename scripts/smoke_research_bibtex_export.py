"""Smoke-test the installed citation-export CLI with temporary project data."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

try:
    import bibtexparser
except ImportError as error:
    raise SystemExit(
        "缺少 bibtexparser；请安装开发依赖（例如：python -m pip install -e '.[dev]'）。"
    ) from error


CLI = shutil.which("deep-research")


def _run_cli(*arguments: str | Path) -> subprocess.CompletedProcess[str]:
    if not CLI:
        raise SystemExit("请先安装项目，并确保 deep-research 命令位于 PATH 中。")
    return subprocess.run(
        [CLI, "citation-export", *map(str, arguments)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


def _export(
    project: Path,
    output: Path,
    expected_count: int,
    *arguments: str | Path,
    expected_warnings: tuple[str, ...] = (),
) -> dict[str, dict[str, Any]]:
    result = _run_cli(project, *arguments, "--format", "bibtex", "--out", output)
    if result.returncode != 0:
        raise AssertionError(
            f"citation-export 失败（{result.returncode}）：{result.stderr.strip()}"
        )
    expected_message = f"已导出引用：{output}（{expected_count} 条来源）"
    if expected_message not in result.stdout:
        raise AssertionError(f"CLI 输出缺少 {expected_message!r}：{result.stdout!r}")
    if not output.is_file():
        raise AssertionError(f"citation-export 未创建输出文件：{output}")
    for expected_warning in expected_warnings:
        if expected_warning not in result.stderr:
            raise AssertionError(f"CLI 缺少提示 {expected_warning!r}：{result.stderr!r}")

    database = bibtexparser.loads(output.read_text(encoding="utf-8"))
    entries: dict[str, dict[str, Any]] = {}
    for entry in database.entries:
        if entry.get("ENTRYTYPE") != "misc":
            raise AssertionError(f"BibTeX 条目类型不符合预期：{entry!r}")
        key = entry.get("ID")
        if not isinstance(key, str) or not key:
            raise AssertionError(f"BibTeX 条目缺少有效引用键：{entry!r}")
        if key in entries:
            raise AssertionError(f"BibTeX 中存在重复引用键：{key}")
        entries[key] = entry
    if len(entries) != expected_count:
        raise AssertionError(f"bibtexparser 解析出 {len(entries)} 条来源，预期 {expected_count} 条")
    return entries


def _assert_field(entry: dict[str, Any], name: str, expected: str) -> None:
    actual = entry.get(name)
    if actual != expected:
        raise AssertionError(f"BibTeX 字段 {name!r}：预期 {expected!r}，实际 {actual!r}")


def _expect_failure(
    *arguments: str | Path, expected_message: str
) -> subprocess.CompletedProcess[str]:
    result = _run_cli(*arguments)
    if result.returncode == 0:
        raise AssertionError(f"命令应当失败，但成功了：{result.stdout!r}")
    if expected_message not in result.stdout + result.stderr:
        raise AssertionError(
            f"失败输出缺少 {expected_message!r}：{result.stdout!r} {result.stderr!r}"
        )
    return result


def main() -> int:
    temporary_root = os.environ.get("TMPDIR") or tempfile.gettempdir()
    with tempfile.TemporaryDirectory(
        prefix="research-bibtex-export-", dir=temporary_root
    ) as temporary:
        directory = Path(temporary)
        project = directory / "research-project.json"
        report = directory / "research-report.md"
        empty_report = directory / "empty-report.md"
        empty_project = directory / "empty-project.json"

        project_data = {
            "run_id": "temporary-bibtex-export-smoke",
            "topic": "社区降温引用导出",
            "sources": [
                {
                    "id": "special-source",
                    "citation_number": 1,
                    "title": "Research: 100% shade & cooling #1_$ {draft} ~ ^ \\ finale",
                    "authors": [
                        {"given": "Mina", "family": "Chen"},
                        {"name": "研究实验室"},
                        {"literal": "Research and Cooling Lab"},
                    ],
                    "source_date": "2025-04-12",
                    "access_date": "2026-12-20",
                    "url": "https://example.org/research/{shade}\\canopy?a=1&b=2#results",
                },
                {
                    "id": "sparse-source",
                    "citation_number": 1,
                    "title": "资料字段待补充",
                    "url": "https://example.org/research/sparse",
                },
                {
                    "id": "third-source",
                    "citation_number": 3,
                    "title": "Library cooling study",
                    "author": "Avery Patel",
                    "publication_date": "2024",
                    "access_date": "2026-12-21",
                    "url": "https://example.org/research/library",
                },
                {
                    "id": "uncited-source",
                    "citation_number": 4,
                    "title": "Uncited transit study",
                    "author": "Noah Ibrahim",
                    "published_date": "2023-08-09",
                    "access_date": "2026-12-21",
                    "url": "https://example.org/research/transit",
                },
                {
                    "id": "year-source",
                    "citation_number": 5,
                    "title": "Year-only cooling study",
                    "author": "Riley Morgan",
                    "year": 2022,
                    "url": "https://example.org/research/year",
                },
                {
                    "id": "publication-year-source",
                    "citation_number": 6,
                    "title": "Publication-year cooling study",
                    "author": "Sam Rivera",
                    "publication_year": "2021",
                    "url": "https://example.org/research/publication-year",
                },
            ],
        }
        project_bytes = (json.dumps(project_data, ensure_ascii=False, indent=2) + "\n").encode(
            "utf-8"
        )
        report_bytes = (
            "# 社区降温报告\n\n"
            "## 有来源章节\n\n依据 [1]。\n\n"
            "## 其他来源章节\n\n另有参考 [3]。\n\n"
            "## 无引用章节\n\n这里没有可导出的来源。\n"
        ).encode()
        empty_report_bytes = b""
        empty_project_bytes = b'{"run_id":"empty-smoke","sources":[]}\n'
        project.write_bytes(project_bytes)
        report.write_bytes(report_bytes)
        empty_report.write_bytes(empty_report_bytes)
        empty_project.write_bytes(empty_project_bytes)

        all_output = directory / "all.bib"
        all_entries = _export(
            project,
            all_output,
            6,
            expected_warnings=("sparse-source", "缺少作者", "缺少可用年份"),
        )
        expected_keys = ["source1", "source1-2", "source3", "source4", "source5", "source6"]
        if list(all_entries) != expected_keys:
            raise AssertionError(f"完整导出的引用键不符合预期：{list(all_entries)}")

        first = all_entries["source1"]
        special_title = (
            r"Research: 100\% shade \& cooling \#1\_\$ \{draft\} "
            r"\textasciitilde{} \textasciicircum{} \textbackslash{} finale"
        )
        if special_title not in all_output.read_text(encoding="utf-8"):
            raise AssertionError("BibTeX 特殊字符未按预期转义")
        _assert_field(first, "title", special_title)
        _assert_field(first, "author", "Chen, Mina and {研究实验室} and {Research and Cooling Lab}")
        _assert_field(first, "date", "2025-04-12")
        _assert_field(first, "year", "2025")
        _assert_field(first, "urldate", "2026-12-20")
        _assert_field(
            first, "url", "https://example.org/research/%7Bshade%7D%5Ccanopy?a=1&b=2#results"
        )
        _assert_field(first, "note", "报告来源编号：[1]（来源 ID：special-source）")

        sparse = all_entries["source1-2"]
        _assert_field(sparse, "title", "资料字段待补充")
        _assert_field(sparse, "url", "https://example.org/research/sparse")
        _assert_field(sparse, "note", "报告来源编号：[1]（来源 ID：sparse-source）")
        actual_sparse_fields = set(sparse) - {"ID", "ENTRYTYPE"}
        if actual_sparse_fields != {"note", "title", "url"}:
            raise AssertionError(f"缺失元数据来源意外生成字段：{sorted(actual_sparse_fields)}")

        third = all_entries["source3"]
        _assert_field(third, "title", "Library cooling study")
        _assert_field(third, "author", "Avery Patel")
        _assert_field(third, "date", "2024")
        _assert_field(third, "year", "2024")
        _assert_field(all_entries["source4"], "date", "2023-08-09")
        _assert_field(all_entries["source4"], "year", "2023")
        _assert_field(all_entries["source5"], "year", "2022")
        _assert_field(all_entries["source6"], "year", "2021")

        section_output = directory / "evidence.bib"
        section_entries = _export(
            project,
            section_output,
            2,
            "--report",
            report,
            "--section",
            "有来源章节",
        )
        if list(section_entries) != expected_keys[:2]:
            raise AssertionError(f"章节导出来源不符合预期：{list(section_entries)}")

        source_output = directory / "selected-source.bib"
        source_entries = _export(project, source_output, 1, "--source", "third-source")
        if source_entries != {"source3": third}:
            raise AssertionError(f"指定来源导出内容不符合预期：{source_entries!r}")

        report_output = directory / "report.bib"
        report_entries = _export(project, report_output, 3, "--report", report)
        if report_entries != {key: all_entries[key] for key in expected_keys[:3]}:
            raise AssertionError(f"报告导出来源不符合预期：{list(report_entries)}")

        no_source_output = directory / "no-sources.bib"
        _expect_failure(
            project,
            "--report",
            report,
            "--section",
            "无引用章节",
            "--format",
            "bibtex",
            "--out",
            no_source_output,
            expected_message="没有可导出的来源",
        )
        if no_source_output.exists():
            raise AssertionError("无来源导出意外创建了输出文件")

        empty_report_output = directory / "empty-report.bib"
        _expect_failure(
            project,
            "--report",
            empty_report,
            "--format",
            "bibtex",
            "--out",
            empty_report_output,
            expected_message="没有可导出的来源",
        )
        if empty_report_output.exists():
            raise AssertionError("空报告导出意外创建了输出文件")

        empty_output = directory / "empty-project.bib"
        _expect_failure(
            empty_project,
            "--format",
            "bibtex",
            "--out",
            empty_output,
            expected_message="没有可导出的来源",
        )
        if empty_output.exists():
            raise AssertionError("空项目导出意外创建了输出文件")

        existing_output = directory / "already-exists.bib"
        existing_bytes = b"preserve this existing output exactly\n"
        existing_output.write_bytes(existing_bytes)
        _expect_failure(
            project,
            "--format",
            "bibtex",
            "--out",
            existing_output,
            expected_message="输出文件已存在",
        )
        if existing_output.read_bytes() != existing_bytes:
            raise AssertionError("CLI 覆盖了已经存在的输出文件")

        _expect_failure(
            project,
            "--format",
            "bibtex",
            "--out",
            project,
            expected_message="不能覆盖研究项目或输入报告",
        )
        _expect_failure(
            project,
            "--report",
            report,
            "--format",
            "bibtex",
            "--out",
            report,
            expected_message="不能覆盖研究项目或输入报告",
        )

        if project.read_bytes() != project_bytes:
            raise AssertionError("citation-export 修改了来源 JSON；原始字节未保持不变")
        if report.read_bytes() != report_bytes:
            raise AssertionError("citation-export 修改了报告；原始字节未保持不变")
        if empty_report.read_bytes() != empty_report_bytes:
            raise AssertionError("citation-export 修改了空报告；原始字节未保持不变")
        if empty_project.read_bytes() != empty_project_bytes:
            raise AssertionError("citation-export 修改了空来源 JSON；原始字节未保持不变")

    print("Research BibTeX 导出冒烟验证通过：解析、元数据、转义、引用键与写入保护均正常。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
