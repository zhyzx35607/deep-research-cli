"""通过正式离线 CLI 验证证据清单的 Markdown 和 CSV 导出。"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

_MODEL_ENVIRONMENT_PREFIXES = (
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
_COLUMNS = (
    "证据编号",
    "章节",
    "结论关联",
    "发现关联",
    "来源标题",
    "来源链接",
    "摘录",
    "证据状态",
)
_SAVED_BOTH = "脱敏观察记录甲"
_SAVED_FINDING = "脱敏观察记录乙"
_MISSING_CONCLUSION = "脱敏链接记录丙"
_UNLINKED = "脱敏未关联记录丁"


def _is_model_environment_name(name: str) -> bool:
    upper_name = name.upper()
    return any(
        marker in upper_name
        for marker in ("API_KEY", "API_TOKEN", "ACCESS_TOKEN", "AUTH_TOKEN")
    ) or any(upper_name.startswith(prefix) for prefix in _MODEL_ENVIRONMENT_PREFIXES)


def _install_network_guard(workspace: Path) -> tuple[Path, Path, Path]:
    guard_directory = workspace / "network-guard"
    guard_directory.mkdir()
    event_log = workspace / "network-events.log"
    ready_log = workspace / "network-guard-ready.log"
    source = (
        "from pathlib import Path\n"
        "import socket\n"
        f"_EVENT_LOG = Path({str(event_log)!r})\n"
        f"_READY_LOG = Path({str(ready_log)!r})\n"
        "_READY_LOG.open('a', encoding='utf-8').write('ready\\n')\n"
        "def _denied(*args, **kwargs):\n"
        "    _EVENT_LOG.open('a', encoding='utf-8').write('network\\n')\n"
        "    raise RuntimeError('network access is disabled during evidence table export smoke test')\n"
        "socket.create_connection = _denied\n"
        "socket.getaddrinfo = _denied\n"
        "socket.socket.connect = _denied\n"
        "socket.socket.connect_ex = _denied\n"
        "socket.socket.send = _denied\n"
        "socket.socket.sendall = _denied\n"
        "socket.socket.sendto = _denied\n"
    )
    (guard_directory / "sitecustomize.py").write_text(source, encoding="utf-8")
    return guard_directory, event_log, ready_log


def _cli_environment(
    repository: Path,
    guard_directory: Path | None,
    event_log: Path | None,
    ready_log: Path | None,
) -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    for name in tuple(environment):
        if _is_model_environment_name(name):
            environment.pop(name)

    python_paths = []
    if guard_directory is not None:
        python_paths.append(str(guard_directory))
    python_paths.append(str(repository / "src"))
    environment["PYTHONPATH"] = os.pathsep.join(python_paths)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    if event_log is not None and ready_log is not None:
        environment["EVIDENCE_TABLE_NETWORK_LOG"] = str(event_log)
        environment["EVIDENCE_TABLE_NETWORK_GUARD_READY"] = str(ready_log)

    remaining = sorted(name for name in environment if _is_model_environment_name(name))
    if remaining:
        raise AssertionError(f"模型/API 密钥环境变量未清除：{', '.join(remaining)}")
    return environment


def _run_cli(
    repository: Path,
    arguments: tuple[str, ...],
    environment: dict[str, str],
) -> str:
    command = [sys.executable, "-m", "deep_research", *arguments]
    printable = ["python", "-m", "deep_research", *arguments]
    print(f"执行正式 CLI：{shlex.join(printable)}", flush=True)
    result = subprocess.run(
        command,
        cwd=repository,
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
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "无错误输出"
        raise RuntimeError(f"deep-research evidence-export 失败，退出码 {result.returncode}：{detail}")
    return result.stdout


def _write_fixture(project_path: Path) -> None:
    project = {
        "question": "脱敏验证：社区休息点证据整理",
        "conclusions": [
            {
                "text": "结论：社区设置了遮阳和饮水提示。",
                "source_ids": ["saved-both", "missing-conclusion"],
            }
        ],
        "sources": [
            {
                "id": "saved-both",
                "title": _SAVED_BOTH,
                "url": "https://example.org/evidence/a",
                "text": "遮阳棚下设置了饮水提示。",
            },
            {
                "id": "saved-finding",
                "title": _SAVED_FINDING,
                "url": "https://example.org/evidence/b",
                "text": "休息点提供了可重复使用的饮水杯。",
            },
            {
                "id": "missing-conclusion",
                "title": _MISSING_CONCLUSION,
                "url": "https://example.org/evidence/c",
            },
            {
                "id": "unlinked-record",
                "title": _UNLINKED,
                "url": "https://example.org/evidence/d",
            },
        ],
    }
    project_path.write_text(
        json_dumps(project),
        encoding="utf-8",
    )


def json_dumps(value: object) -> str:
    import json

    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as exported_file:
        reader = csv.DictReader(exported_file)
        if reader.fieldnames != list(_COLUMNS):
            raise AssertionError(f"CSV 列名不符合预期：{reader.fieldnames}")
        return list(reader)


def _read_markdown(path: Path) -> list[dict[str, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    expected_header = "| " + " | ".join(_COLUMNS) + " |"
    expected_separator = "| " + " | ".join("---" for _ in _COLUMNS) + " |"
    if len(lines) < 2 or lines[:2] != [expected_header, expected_separator]:
        raise AssertionError("Markdown 表头或分隔行不符合预期")

    rows = []
    for line in lines[2:]:
        if not line.startswith("| ") or not line.endswith(" |"):
            raise AssertionError(f"Markdown 表格行格式不正确：{line}")
        values = [cell.strip() for cell in line[2:-2].split(" | ")]
        if len(values) != len(_COLUMNS):
            raise AssertionError("Markdown 表格行列数不符合预期")
        rows.append(dict(zip(_COLUMNS, values)))
    return rows


def _export(
    repository: Path,
    project_path: Path,
    output_path: Path,
    *,
    export_format: str,
    environment: dict[str, str],
    section: str = "全部",
    status: str = "全部",
) -> str:
    arguments = (
        "evidence-export",
        str(project_path),
        "--format",
        export_format,
        "--section",
        section,
        "--status",
        status,
        "--out",
        str(output_path),
    )
    return _run_cli(repository, arguments, environment)


def _assert_titles(rows: list[dict[str, str]], expected: set[str], label: str) -> None:
    actual = {row["来源标题"] for row in rows}
    if actual != expected:
        raise AssertionError(f"{label}筛选结果不正确：实际 {sorted(actual)}，预期 {sorted(expected)}")


def _assert_fixture_rows(rows: list[dict[str, str]]) -> None:
    _assert_titles(rows, {_SAVED_BOTH, _SAVED_FINDING, _MISSING_CONCLUSION, _UNLINKED}, "全部")
    by_title = {row["来源标题"]: row for row in rows}
    saved_both = by_title[_SAVED_BOTH]
    if saved_both["证据编号"] != "E001" or saved_both["章节"] != "结论、发现":
        raise AssertionError("首条证据的编号或章节关联不符合预期")
    if saved_both["证据状态"] != "已保存" or saved_both["摘录"] != "遮阳棚下设置了饮水提示。":
        raise AssertionError("已保存摘录的内容或状态不符合预期")
    if "结论：社区设置了遮阳和饮水提示。" not in saved_both["结论关联"]:
        raise AssertionError("Markdown/CSV 中缺少结论关联")
    if "遮阳棚下设置了饮水提示。" not in saved_both["发现关联"]:
        raise AssertionError("Markdown/CSV 中缺少发现关联")

    missing = by_title[_MISSING_CONCLUSION]
    if missing["章节"] != "结论" or missing["证据状态"] != "缺失原文":
        raise AssertionError("缺失原文的结论引用状态或章节不符合预期")
    if missing["摘录"] != "未保存原文，仅可查看来源链接":
        raise AssertionError("缺失原文占位文本不符合预期")

    unlinked = by_title[_UNLINKED]
    if unlinked["章节"] != "引用" or unlinked["证据状态"] != "缺失原文":
        raise AssertionError("未关联引用的章节或状态不符合预期")


def _assert_network_guard(
    ready_log: Path | None,
    event_log: Path | None,
    expected_runs: int,
) -> None:
    if ready_log is None or event_log is None:
        return
    ready_count = len(ready_log.read_text(encoding="utf-8").splitlines()) if ready_log.exists() else 0
    network_count = len(event_log.read_text(encoding="utf-8").splitlines()) if event_log.exists() else 0
    if ready_count != expected_runs or network_count:
        raise AssertionError(
            f"网络守卫启动 {ready_count} 次（预期 {expected_runs} 次），拦截到 {network_count} 次网络操作"
        )


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="验证 evidence-export 的 Markdown/CSV 离线导出。")
    parser.add_argument(
        "--network-guard",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="用 sitecustomize 拦截子进程网络访问（默认开启；可用 --no-network-guard 关闭）",
    )
    return parser.parse_args()


def main() -> None:
    options = _parse_arguments()
    repository = Path(__file__).resolve().parents[1]

    with tempfile.TemporaryDirectory(prefix="evidence-table-export-") as temporary_directory:
        workspace = Path(temporary_directory)
        project_path = workspace / "脱敏研究项目.json"
        _write_fixture(project_path)
        original_hash = hashlib.sha256(project_path.read_bytes()).hexdigest()

        if options.network_guard:
            guard_directory, event_log, ready_log = _install_network_guard(workspace)
        else:
            guard_directory = event_log = ready_log = None
        environment = _cli_environment(repository, guard_directory, event_log, ready_log)

        markdown_path = workspace / "全部证据.md"
        csv_path = workspace / "全部证据.csv"
        _export(
            repository,
            project_path,
            markdown_path,
            export_format="markdown",
            environment=environment,
        )
        _export(
            repository,
            project_path,
            csv_path,
            export_format="csv",
            environment=environment,
        )
        markdown_rows = _read_markdown(markdown_path)
        csv_rows = _read_csv(csv_path)
        _assert_fixture_rows(markdown_rows)
        _assert_fixture_rows(csv_rows)
        if markdown_rows != csv_rows:
            raise AssertionError("重新读取的 Markdown 与 CSV 表格内容不一致")

        conclusion_path = workspace / "仅结论.csv"
        _export(
            repository,
            project_path,
            conclusion_path,
            export_format="csv",
            environment=environment,
            section="结论",
        )
        _assert_titles(_read_csv(conclusion_path), {_SAVED_BOTH, _MISSING_CONCLUSION}, "结论章节")

        finding_path = workspace / "仅发现.md"
        _export(
            repository,
            project_path,
            finding_path,
            export_format="markdown",
            environment=environment,
            section="发现",
        )
        _assert_titles(_read_markdown(finding_path), {_SAVED_BOTH, _SAVED_FINDING}, "发现章节")

        saved_path = workspace / "已保存.csv"
        _export(
            repository,
            project_path,
            saved_path,
            export_format="csv",
            environment=environment,
            status="已保存",
        )
        _assert_titles(_read_csv(saved_path), {_SAVED_BOTH, _SAVED_FINDING}, "已保存状态")

        missing_path = workspace / "缺失原文.md"
        _export(
            repository,
            project_path,
            missing_path,
            export_format="markdown",
            environment=environment,
            status="缺失原文",
        )
        _assert_titles(_read_markdown(missing_path), {_MISSING_CONCLUSION, _UNLINKED}, "缺失原文状态")

        empty_path = workspace / "空结果.csv"
        _export(
            repository,
            project_path,
            empty_path,
            export_format="csv",
            environment=environment,
            section="发现",
            status="缺失原文",
        )
        if _read_csv(empty_path):
            raise AssertionError("发现章节与缺失原文组合筛选应返回空结果")

        current_hash = hashlib.sha256(project_path.read_bytes()).hexdigest()
        if current_hash != original_hash:
            raise AssertionError("evidence-export 调用后临时输入项目内容发生变化")
        _assert_network_guard(ready_log, event_log, expected_runs=7)

    print("验收通过：Markdown/CSV 可重新读取且内容一致，章节和状态筛选及空结果均正确。")
    print("验收通过：临时中文输入哈希未变，模型/API 密钥已清除。")
    if options.network_guard:
        print("验收通过：网络守卫启动 7 次，网络访问 0 次。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"证据清单导出冒烟验证失败：{error}") from error
