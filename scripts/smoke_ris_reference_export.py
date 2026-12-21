#!/usr/bin/env python3
"""通过已安装的 CLI 离线验证 RIS 导出并保存验收证据。"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from typing import Any

_MODEL_ENVIRONMENT_PREFIXES = (
    "ANTHROPIC_",
    "AZURE_OPENAI_",
    "COHERE_",
    "DEEPSEEK_",
    "GEMINI_",
    "GOOGLE_",
    "HUGGINGFACE_",
    "LLM_",
    "MISTRAL_",
    "OPENAI_",
    "OPENROUTER_",
    "PERPLEXITY_",
    "XAI_",
)
_RUN_DATA = {
    "run_id": "ris-reference-export-smoke",
    "sources": [
        {
            "id": "shade",
            "type": "article",
            "title": "中文研究：城市树荫的降温效应",
            "url": "https://example.org/shared-reference",
            "doi": "10.5555/urban.shade.2024",
        },
        {
            "id": "shade-copy",
            "type": "article",
            "title": "中文研究：城市树荫的降温效应",
            "authors": ["林晓", "Mei Chen"],
            "publication_date": "2024-05-28",
            "url": "https://example.org/shared-reference",
        },
        {
            "id": "nested-doi",
            "type": "article",
            "title": "树荫测量补充材料",
            "authors": ["赵敏"],
            "publication_date": "2025-01-19",
            "identifiers": {"doi": "10.5555/shade.supplement.2025"},
            "url": "https://example.org/nested-reference",
        },
        {"id": "missing-fields", "title": "脱敏馆员补充记录"},
        {"id": "empty"},
        {
            "id": "unused",
            "title": "未引用的脱敏馆藏记录",
            "url": "https://example.org/unused-reference",
        },
    ],
}
_REPORT = """# 脱敏参考文献导出报告

中文主条目 [1](#source-shade)。
同一来源不同编号 [4](#source-shade-copy)。
同一来源再次出现 [1](#source-shade) 和 [4](https://example.org/shared-reference)。
嵌套 DOI 来源 [7](#source-nested-doi)。
缺少可选题录字段的来源 [9](#source-missing-fields)。
无法识别的来源 [11](#source-empty)。
"""
_MANAGED_EVIDENCE_FILES = (
    "report.md",
    "run.json",
    "output.ris",
    "commands.json",
    "command.txt",
    "exitcode.txt",
    "stdout.txt",
    "stderr.txt",
    "environment-proof.json",
    "input-proof.json",
    "network-events.log",
    "network-guard-ready.log",
    "network-proof.json",
    "verification.json",
)


def _is_model_environment_name(name: str) -> bool:
    upper_name = name.upper()
    return (
        upper_name in {"HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"}
        or any(
            marker in upper_name
            for marker in ("API_KEY", "API_TOKEN", "ACCESS_TOKEN", "AUTH_TOKEN")
        )
        or upper_name.startswith(_MODEL_ENVIRONMENT_PREFIXES)
    )


def _clean_environment() -> tuple[dict[str, str], list[str]]:
    removed = []
    environment = {}
    for name, value in os.environ.items():
        if _is_model_environment_name(name) or name in {"PYTHONPATH", "PYTHONHOME"}:
            removed.append(name)
        else:
            environment[name] = value
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["TMPDIR"] = str(Path(tempfile.gettempdir()).resolve())
    return environment, sorted(removed)


def _install_network_guard(evidence: Path) -> tuple[Path, Path, Path]:
    guard_directory = evidence / "network-guard"
    shutil.rmtree(guard_directory, ignore_errors=True)
    guard_directory.mkdir()
    event_log = evidence / "network-events.log"
    ready_log = evidence / "network-guard-ready.log"
    source = (
        "import sys\n"
        "from pathlib import Path\n"
        f"_EVENT_LOG = Path({str(event_log)!r})\n"
        f"_READY_LOG = Path({str(ready_log)!r})\n"
        "def _guard(event, arguments):\n"
        "    if event.startswith(('socket.', 'urllib.', 'http.client.', 'webbrowser.')) or event in (\n"
        "        'subprocess.Popen', 'os.system', 'os.posix_spawn', 'os.exec', 'os.spawn'\n"
        "    ):\n"
        "        with _EVENT_LOG.open('a', encoding='utf-8') as output:\n"
        "            output.write(event + '\\n')\n"
        "        raise RuntimeError('RIS 参考文献导出烟测禁止联网及调用外部程序')\n"
        "sys.addaudithook(_guard)\n"
        "with _READY_LOG.open('a', encoding='utf-8') as output:\n"
        "    output.write('ready\\n')\n"
    )
    (guard_directory / "sitecustomize.py").write_text(source, encoding="utf-8")
    return guard_directory, event_log, ready_log


def _run(
    command: list[str],
    *,
    cwd: Path,
    environment: dict[str, str],
    timeout: int,
    command_records: list[dict[str, Any]],
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
        record = {
            "argv": command,
            "cwd": str(cwd),
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
        command_records.append(record)
        return result
    except subprocess.TimeoutExpired as error:
        command_records.append(
            {
                "argv": command,
                "cwd": str(cwd),
                "exit_code": None,
                "stdout": _timeout_text(error.stdout),
                "stderr": _timeout_text(error.stderr),
                "timeout_seconds": timeout,
            }
        )
        raise


def _timeout_text(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def _installed_cli(environment: dict[str, str]) -> str:
    executable = shutil.which("deep-research", path=environment.get("PATH", ""))
    if executable is None:
        raise RuntimeError("未找到已安装的 deep-research 命令，请先按 README 安装并激活环境")
    try:
        package = distribution("deep-research-cli")
    except PackageNotFoundError as error:
        raise RuntimeError("未找到 deep-research-cli 安装元数据，请先按 README 安装并激活环境") from error
    if not any(
        entry.group == "console_scripts"
        and entry.name == "deep-research"
        and entry.value == "deep_research.cli:main"
        for entry in package.entry_points
    ):
        raise RuntimeError("deep-research-cli 安装元数据的正式 CLI 入口不正确，请按 README 重新安装")
    return str(Path(executable).resolve())


def _input_snapshot(paths: tuple[Path, ...]) -> dict[str, dict[str, Any]]:
    snapshot = {}
    for path in paths:
        content = path.read_bytes()
        metadata = path.stat()
        snapshot[path.name] = {
            "sha256": hashlib.sha256(content).hexdigest(),
            "size": len(content),
            "mtime_ns": metadata.st_mtime_ns,
        }
    return snapshot


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _verify(output: str, stderr: str, ris_path: Path) -> None:
    if f"已导出 3 条 RIS 引用：{ris_path}" not in output:
        raise AssertionError("CLI 输出未确认三条 RIS 引用及导出路径")
    if not ris_path.is_file():
        raise AssertionError("CLI 未生成 RIS 文件")
    if "来源字段提示：[9] 未提供链接、作者、年份，仅导出已有字段" not in stderr:
        raise AssertionError("CLI 未提示 [9] 来源仅导出已有字段")
    if "来源字段提示：[11] 未识别来源，已跳过" not in stderr:
        raise AssertionError("CLI 未提示跳过无法识别的 [11] 来源")

    content = ris_path.read_text(encoding="utf-8")
    records = [record for record in content.strip().split("\n\n") if record]
    if len(records) != 3:
        raise AssertionError(f"RIS 应导出三条已识别来源，实际为 {len(records)} 条")
    if any(not record.startswith("TY  - ELEC\n") or not record.endswith("ER  -") for record in records):
        raise AssertionError("每条 RIS 记录都必须以 TY 开始并以 ER 结束")
    if "未引用的脱敏馆藏记录" in content or "source-empty" in content:
        raise AssertionError("RIS 导出了未引用来源或无法识别来源")

    merged_record = records[0]
    expected_lines = (
        "TI  - 中文研究：城市树荫的降温效应",
        "AU  - 林晓",
        "AU  - Mei Chen",
        "PY  - 2024",
        "DA  - 2024/05/28",
        "DO  - 10.5555/urban.shade.2024",
        "UR  - https://example.org/shared-reference",
        "N1  - 报告引用编号：[1] [4]",
    )
    if any(line not in merged_record for line in expected_lines):
        raise AssertionError("合并 RIS 未保留预期题录字段、DOI 或去重引用编号")
    if merged_record.count("N1  -") != 1 or "[1] [4] [1]" in merged_record:
        raise AssertionError("重复引用不应重复输出 RIS 编号")

    nested_record = records[1]
    expected_nested = (
        "TI  - 树荫测量补充材料",
        "AU  - 赵敏",
        "PY  - 2025",
        "DA  - 2025/01/19",
        "DO  - 10.5555/shade.supplement.2025",
        "UR  - https://example.org/nested-reference",
        "N1  - 报告引用编号：[7]",
    )
    if any(line not in nested_record for line in expected_nested):
        raise AssertionError("RIS 未导出嵌套 DOI 或完整日期元数据")

    missing_record = records[2]
    if missing_record.splitlines() != [
        "TY  - ELEC",
        "TI  - 脱敏馆员补充记录",
        "N1  - 报告引用编号：[9]",
        "ER  -",
    ]:
        raise AssertionError("部分缺失元数据的 RIS 记录猜测字段或格式错误")


def _evidence_path() -> Path:
    configured = os.environ.get("RIS_REFERENCE_EXPORT_EVIDENCE_DIR")
    path = (
        Path(configured).expanduser()
        if configured
        else Path(tempfile.gettempdir()) / "research-ris-reference-export"
    )
    path = path.resolve()
    temporary_root = Path(tempfile.gettempdir()).resolve()
    if not path.is_relative_to(temporary_root):
        raise RuntimeError(f"验收证据必须保存在临时目录内：{temporary_root}")
    return path


def main() -> int:
    evidence = _evidence_path()
    evidence.mkdir(parents=True, exist_ok=True)
    print(f"RIS 烟测证据目录：{evidence}", flush=True)
    for name in _MANAGED_EVIDENCE_FILES:
        path = evidence / name
        if path.is_file() or path.is_symlink():
            path.unlink()
    shutil.rmtree(evidence / "network-guard", ignore_errors=True)

    report_path = evidence / "report.md"
    run_path = evidence / "run.json"
    ris_path = evidence / "output.ris"
    report_path.write_text(_REPORT, encoding="utf-8")
    _write_json(run_path, _RUN_DATA)
    before = _input_snapshot((report_path, run_path))
    environment, removed_environment_names = _clean_environment()
    _write_json(evidence / "environment-proof.json", {"removed_variable_names": removed_environment_names})
    command_records: list[dict[str, Any]] = []
    guard_directory, event_log, ready_log = _install_network_guard(evidence)
    verification = {"passed": False}

    try:
        installed_command = _installed_cli(environment)
        environment["PYTHONPATH"] = str(guard_directory)
        command = [
            installed_command,
            "citations",
            report_path.name,
            "--project",
            run_path.name,
            "--format",
            "ris",
            "--out",
            str(ris_path),
        ]
        command_text = f"cd {shlex.quote(str(evidence))} && {shlex.join(command)}\n"
        (evidence / "command.txt").write_text(command_text, encoding="utf-8")
        result = _run(
            command,
            cwd=evidence,
            environment=environment,
            timeout=60,
            command_records=command_records,
        )
        (evidence / "exitcode.txt").write_text(f"{result.returncode}\n", encoding="utf-8")
        (evidence / "stdout.txt").write_text(result.stdout, encoding="utf-8")
        (evidence / "stderr.txt").write_text(result.stderr, encoding="utf-8")
        after = _input_snapshot((report_path, run_path))
        input_proof = {
            "before": before,
            "after": after,
            "unchanged": before == after,
        }
        _write_json(evidence / "input-proof.json", input_proof)
        if result.returncode:
            raise RuntimeError(f"deep-research citations 失败，退出码 {result.returncode}")
        _verify(result.stdout, result.stderr, ris_path)
        if not input_proof["unchanged"]:
            raise AssertionError("RIS 导出改写了 report.md 或 run.json")

        ready_lines = ready_log.read_text(encoding="utf-8").splitlines() if ready_log.exists() else []
        network_events = event_log.read_text(encoding="utf-8") if event_log.exists() else ""
        network_proof = {
            "ready_count": ready_lines.count("ready"),
            "network_events": network_events.splitlines(),
            "passed": ready_lines == ["ready"] and not network_events,
        }
        _write_json(evidence / "network-proof.json", network_proof)
        if not network_proof["passed"]:
            raise AssertionError("禁网守卫未恰好初始化一次或记录到网络/外部 helper 事件")

        verification.update(
            {
                "passed": True,
                "record_count": 3,
                "input_unchanged": True,
                "network_guard_passed": True,
                "installed_command": installed_command,
                "cli_entry_point": "deep_research.cli:main",
            }
        )
    except (AssertionError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        verification["error"] = str(error)
        raise
    finally:
        if not (evidence / "input-proof.json").exists():
            after = _input_snapshot((report_path, run_path))
            _write_json(
                evidence / "input-proof.json",
                {"before": before, "after": after, "unchanged": before == after},
            )
        ready_lines = ready_log.read_text(encoding="utf-8").splitlines() if ready_log.exists() else []
        network_events = event_log.read_text(encoding="utf-8") if event_log.exists() else ""
        _write_json(
            evidence / "network-proof.json",
            {
                "ready_count": ready_lines.count("ready"),
                "network_events": network_events.splitlines(),
                "passed": ready_lines == ["ready"] and not network_events,
            },
        )
        _write_json(evidence / "commands.json", command_records)
        _write_json(evidence / "verification.json", verification)

    print("RIS 烟测通过：三条记录、DOI/日期/编号、禁网守卫和输入不变性均符合预期。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"烟测失败：{error}", file=sys.stderr)
        raise SystemExit(1) from error
