"""通过正式命令行冒烟验收本地段落搜索。"""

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

ROOT = Path(__file__).resolve().parents[1]
KEYWORD = "蓝花楹"
MARKDOWN_REPORTS = {
    "甲/观察.md": (
        "甲报告的蓝花楹步道记录只属于甲地段。",
        "甲地段实地来源",
        "https://example.org/segment-a",
    ),
    "乙/观察.md": (
        "乙报告的蓝花楹步道记录只属于乙地段。",
        "乙地段实地来源",
        "https://example.org/segment-b",
    ),
}
CHAPTER = "共同章节"
MAPPED_PASSAGE = "结构化报告记录蓝花楹路线的实地观察。"
UNCITED_PASSAGE = "补充蓝花楹观察尚未标注任何来源。"
OUTSIDE_PASSAGE = "范围外报告也有蓝花楹，但不应出现在指定目录的结果中。"
MAPPED_SOURCE = ("实际映射的实地来源", "https://example.org/mapped")
DECOY_SOURCE = ("未关联的来源", "https://example.org/decoy")
OUTSIDE_SOURCE = ("范围外独立来源", "https://example.org/outside")
SOURCE_DETAILS = tuple(
    (title, url) for _, title, url in MARKDOWN_REPORTS.values()
) + (MAPPED_SOURCE, DECOY_SOURCE, OUTSIDE_SOURCE)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _assert_success(name: str, result: subprocess.CompletedProcess[str]) -> None:
    if result.returncode != 0:
        raise AssertionError(
            f"{name} CLI 失败（退出码 {result.returncode}）：{result.stderr or result.stdout}"
        )


def _fields(block: str) -> dict[str, str]:
    return dict(line.split("：", 1) for line in block.splitlines() if "：" in line)


def _assert_sources(block: str, expected: tuple[str, str] | None) -> None:
    urls = set(re.findall(r"https?://[^\s<>\[\]（）)]+", block))
    expected_urls = {expected[1]} if expected else set()
    if urls != expected_urls:
        raise AssertionError(f"命中片段未独立展示正确来源链接：{sorted(urls)}")
    for title, _ in SOURCE_DETAILS:
        if (expected is not None and title == expected[0]) != (title in block):
            raise AssertionError(f"命中片段展示了错误的来源标题：{title}")


def _assert_cli_matches(output: str, report_directory: Path, json_report: Path) -> None:
    blocks = [f"研究标题：{block}" for block in output.split("研究标题：")[1:]]
    if len(blocks) != len(MARKDOWN_REPORTS) + 2:
        raise AssertionError(f"中文搜索应命中两份 Markdown 和两条结论，实际为 {len(blocks)} 条")
    expected_paths = {str(report_directory / path) for path in MARKDOWN_REPORTS}
    markdown_blocks = [block for block in blocks if _fields(block).get("章节") == CHAPTER]
    found = {_fields(block).get("路径", ""): block for block in markdown_blocks}
    if len(markdown_blocks) != len(expected_paths) or set(found) != expected_paths:
        raise AssertionError(
            "相同文件名及章节的 Markdown 命中未按路径区分："
            f"{sorted(found)}"
        )

    for relative_path, (passage, title, url) in MARKDOWN_REPORTS.items():
        full_path = str(report_directory / relative_path)
        block = found[full_path]
        result = _fields(block)
        if (
            result.get("相对路径") != relative_path
            or result.get("章节") != CHAPTER
            or result.get("行号") != "5"
            or result.get("原文") != f"{passage} [1](#source-1)"
        ):
            raise AssertionError(f"Markdown 命中未关联正确路径、章节、行号和片段：{result}")
        _assert_sources(block, (title, url))

    for passage, number, expected_source in (
        (MAPPED_PASSAGE, 1, MAPPED_SOURCE),
        (UNCITED_PASSAGE, 2, None),
    ):
        matching_blocks = [
            block
            for block in blocks
            if _fields(block).get("路径") == str(json_report)
            and _fields(block).get("原文") == passage
        ]
        if len(matching_blocks) != 1:
            raise AssertionError(f"结构化报告未独立展示预期结论：{passage}")
        block = matching_blocks[0]
        result = _fields(block)
        if result.get("位置") != f"结论 [编号 {number}]":
            raise AssertionError(f"结构化报告结论位置错误：{result}")
        _assert_sources(block, expected_source)
        if expected_source:
            if (
                result.get("条目引用") != "[2]"
                or "--citation 2" not in block
                or "--citation 1" in block
            ):
                raise AssertionError("结构化报告的来源标识未映射到本地第 2 条来源")
        elif "未标注引用" not in block or "--citation" in block:
            raise AssertionError("未引用结论未明确提示未标注引用，或借用了其他条目的引用")


def _assert_match_artifact(path: Path, report_directory: Path, json_report: Path) -> None:
    content = path.read_text(encoding="utf-8")
    blocks = content.split("\n## 命中 ")[1:]
    if len(blocks) != len(MARKDOWN_REPORTS) + 2:
        raise AssertionError("匹配结果 Markdown 未分别保存全部四条命中")
    for relative_path, (passage, title, url) in MARKDOWN_REPORTS.items():
        expected_path = str(report_directory / relative_path)
        matching_blocks = [block for block in blocks if f"- 路径：{expected_path}\n" in block]
        if len(matching_blocks) != 1:
            raise AssertionError(f"匹配结果 Markdown 未按路径分别记录命中：{relative_path}")
        block = matching_blocks[0]
        if (
            f"- 章节：{CHAPTER}\n" not in block
            or "- 行号：5\n" not in block
            or f"{passage} [1](#source-1)" not in block
        ):
            raise AssertionError(f"匹配结果 Markdown 未持久记录预期命中：{relative_path}")
        _assert_sources(block, (title, url))

    for passage, expected_source in ((MAPPED_PASSAGE, MAPPED_SOURCE), (UNCITED_PASSAGE, None)):
        matching_blocks = [
            block
            for block in blocks
            if f"- 路径：{json_report}\n" in block and passage in block
        ]
        if len(matching_blocks) != 1:
            raise AssertionError(f"匹配结果 Markdown 未独立记录结论：{passage}")
        _assert_sources(matching_blocks[0], expected_source)


def _assert_scope(output: str, outside_report: Path) -> None:
    if any(
        value in output
        for value in (str(outside_report), OUTSIDE_PASSAGE, *OUTSIDE_SOURCE)
    ):
        raise AssertionError("指定目录的搜索结果错误地包含了范围外报告")


def main() -> None:
    temp_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    temp_root.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="local-passage-search-", dir=temp_root))
    report_directory = workspace / "reports"
    (report_directory / "甲").mkdir(parents=True)
    (report_directory / "乙").mkdir(parents=True)
    artifacts = workspace / "artifacts"
    artifacts.mkdir()

    markdown_paths = {
        relative_path: report_directory / relative_path
        for relative_path in MARKDOWN_REPORTS
    }
    for relative_path, (passage, title, url) in MARKDOWN_REPORTS.items():
        markdown_paths[relative_path].write_text(
            f"# {relative_path[0]}地段观察\n\n## {CHAPTER}\n\n"
            f"{passage} [1](#source-1)\n\n"
            '<a id="references"></a>\n## 参考文献\n\n'
            '<a id="source-1"></a>\n'
            f"[1]. [{title}](<{url}>)\n",
            encoding="utf-8",
        )

    outside_report = workspace / "范围外.md"
    outside_report.write_text(
        f"# 范围外报告\n\n{OUTSIDE_PASSAGE} [1](#source-1)\n\n"
        '<a id="references"></a>\n## 参考文献\n\n'
        '<a id="source-1"></a>\n'
        f"[1]. [{OUTSIDE_SOURCE[0]}](<{OUTSIDE_SOURCE[1]}>)\n",
        encoding="utf-8",
    )

    json_report = report_directory / "引用映射.json"
    json_report.write_text(
        json.dumps(
            {
                "run_id": "local-passage-source-map",
                "question": "本地段落检索来源映射",
                "conclusions": [
                    {
                        "text": MAPPED_PASSAGE,
                        "source_ids": ["mapped-source"],
                    },
                    {"text": UNCITED_PASSAGE},
                ],
                "sources": [
                    {
                        "id": "decoy-source",
                        "title": DECOY_SOURCE[0],
                        "url": DECOY_SOURCE[1],
                        "text": "这段原文不包含检索词。",
                    },
                    {
                        "id": "mapped-source",
                        "title": MAPPED_SOURCE[0],
                        "url": MAPPED_SOURCE[1],
                        "text": "已保存的实地原文用于核对来源编号。",
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    input_paths = [*markdown_paths.values(), json_report, outside_report]
    original_hashes = {str(path): _sha256(path) for path in input_paths}

    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"

    command_records: list[dict[str, object]] = []
    manifest_path = artifacts / "commands.json"
    hash_manifest_path = artifacts / "input-hashes.json"
    _write_json(manifest_path, command_records)
    _write_json(
        hash_manifest_path,
        {"before": original_hashes, "after": None, "unchanged": None},
    )
    print(f"验收工作目录：{workspace}", flush=True)
    print(f"命令清单：{manifest_path}", flush=True)
    print(f"输入哈希清单：{hash_manifest_path}", flush=True)

    def run(
        stage: str,
        arguments: list[str],
        result_artifact: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-m", "deep_research", *arguments]
        completed = subprocess.run(
            command,
            cwd=workspace,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=False,
        )
        stdout_path = artifacts / f"{stage}.stdout.txt"
        stderr_path = artifacts / f"{stage}.stderr.txt"
        stdout_path.write_text(completed.stdout, encoding="utf-8")
        stderr_path.write_text(completed.stderr, encoding="utf-8")
        record = {
            "stage": stage,
            "command": shlex.join(command),
            "arguments": command,
            "cwd": str(workspace),
            "exit_code": completed.returncode,
            "stdout_path": str(stdout_path),
            "stderr_path": str(stderr_path),
            "result_artifact_path": str(result_artifact) if result_artifact else None,
            "input_hash_manifest_path": str(hash_manifest_path),
        }
        command_records.append(record)
        _write_json(manifest_path, command_records)
        print(f"阶段：{stage}", flush=True)
        print(f"工作目录：{workspace}", flush=True)
        print(f"命令：{shlex.join(command)}", flush=True)
        print(f"退出码：{completed.returncode}", flush=True)
        print(f"标准输出文件：{stdout_path}", flush=True)
        print(f"标准错误文件：{stderr_path}", flush=True)
        if result_artifact:
            print(f"结果产物：{result_artifact}", flush=True)
        return completed

    try:
        match_artifact = artifacts / "matching-results.md"
        match = run(
            "中文段落搜索",
            [
                "report-search",
                KEYWORD,
                "--dir",
                str(report_directory),
                "--out",
                str(match_artifact),
            ],
            match_artifact,
        )
        _assert_success("中文段落搜索", match)
        _assert_cli_matches(match.stdout, report_directory, json_report)
        _assert_match_artifact(match_artifact, report_directory, json_report)
        _assert_scope(match.stdout, outside_report)
        _assert_scope(match_artifact.read_text(encoding="utf-8"), outside_report)

        citation = run(
            "来源映射回读",
            ["report-evidence", str(json_report), "--citation", "2"],
        )
        _assert_success("来源映射回读", citation)
        if f"标题：{MAPPED_SOURCE[0]}" not in citation.stdout:
            raise AssertionError("搜索结果中的来源编号没有回读到预期来源")

        empty_artifact = artifacts / "empty-results.md"
        empty = run(
            "空结果搜索",
            [
                "report-search",
                "绝无此词-LOCAL-PASSAGE-731",
                "--dir",
                str(report_directory),
                "--out",
                str(empty_artifact),
            ],
            empty_artifact,
        )
        _assert_success("空结果搜索", empty)
        if "未找到匹配内容" not in empty.stdout or "未找到匹配内容" not in empty_artifact.read_text(
            encoding="utf-8"
        ):
            raise AssertionError("空结果搜索未清楚报告无匹配内容")
    finally:
        final_hashes = {
            str(path): _sha256(path) if path.is_file() else None for path in input_paths
        }
        _write_json(
            hash_manifest_path,
            {
                "before": original_hashes,
                "after": final_hashes,
                "unchanged": final_hashes == original_hashes,
            },
        )
        if final_hashes != original_hashes:
            changed = [
                str(path)
                for path in input_paths
                if final_hashes[str(path)] != original_hashes[str(path)]
            ]
            raise AssertionError(f"本地报告搜索修改了输入文件：{changed}")

    print(f"夹具目录：{report_directory}")
    print(f"命令清单：{manifest_path}")
    print(f"输入哈希清单：{hash_manifest_path}")
    print(
        "本地段落搜索冒烟验收通过：中文命中、路径与章节隔离、逐条来源归属、"
        "目录范围、未引用提示、空结果及输入只读。"
    )


if __name__ == "__main__":
    main()
