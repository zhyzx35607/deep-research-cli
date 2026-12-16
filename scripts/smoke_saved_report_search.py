"""用临时脱敏报告验证离线 report-search CLI 及其证据命令。"""

from __future__ import annotations

import hashlib
import json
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
    "MISTRAL_",
    "OPENAI_",
    "OPENROUTER_",
    "XAI_",
)


def _is_model_environment_name(name: str) -> bool:
    upper_name = name.upper()
    return "API_KEY" in upper_name or any(
        upper_name.startswith(prefix) for prefix in _MODEL_ENVIRONMENT_PREFIXES
    )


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
        "    raise RuntimeError('network access is disabled during report search smoke test')\n"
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
    guard_directory: Path,
    event_log: Path,
    ready_log: Path,
) -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    for name in tuple(environment):
        if _is_model_environment_name(name):
            environment.pop(name)
    environment["PYTHONPATH"] = os.pathsep.join(
        (str(guard_directory), str(repository / "src"))
    )
    environment["REPORT_SEARCH_NETWORK_LOG"] = str(event_log)
    environment["REPORT_SEARCH_NETWORK_GUARD_READY"] = str(ready_log)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    remaining = sorted(name for name in environment if _is_model_environment_name(name))
    if remaining:
        raise AssertionError(f"模型环境变量未清除：{', '.join(remaining)}")
    return environment


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_cli(
    repository: Path,
    arguments: tuple[str, ...] | list[str],
    environment: dict[str, str],
    *,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "deep_research", *arguments]
    result = subprocess.run(
        command,
        cwd=cwd or repository,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    return result


def _record_cli_output(
    stage: str,
    command: tuple[str, ...] | list[str],
    result: subprocess.CompletedProcess[str],
) -> None:
    print(
        json.dumps(
            {
                "检查": stage,
                "命令": shlex.join(["python", "-m", "deep_research", *command]),
                "退出码": result.returncode,
                "标准输出": result.stdout.strip(),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        flush=True,
    )
    if result.stderr.strip():
        print(
            json.dumps(
                {"检查": stage, "标准错误": result.stderr.strip()},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            file=sys.stderr,
            flush=True,
        )


def _require_success(
    stage: str,
    command: tuple[str, ...] | list[str],
    result: subprocess.CompletedProcess[str],
) -> None:
    _record_cli_output(stage, command, result)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "无错误输出"
        raise RuntimeError(f"{stage}失败，退出码 {result.returncode}：{detail}")


def _require_output(output: str, required: tuple[str, ...], stage: str) -> None:
    missing = [value for value in required if value not in output]
    if missing:
        raise AssertionError(f"{stage}输出缺少预期内容：{', '.join(missing)}")


def _report_projects(report_directory: Path) -> dict[str, dict[str, object]]:
    projects = {
        "遮阳棚.json": {
            "question": "脱敏演示：社区遮阳设施效果观察",
            "conclusions": [
                {
                    "text": "结论甲：午后遮阳棚下的体感温度低于露天路段。",
                    "source_id": "demo-shade-source",
                }
            ],
            "sources": [
                {
                    "id": "demo-shade-source",
                    "title": "报告甲的遮阳棚测温记录",
                    "url": "https://example.org/report-search/shade",
                    "text": "脱敏摘录：午后遮阳棚下记录到较低体感温度。",
                }
            ],
        },
        "街树.json": {
            "question": "脱敏演示：街道树荫降温观察",
            "conclusions": [
                {
                    "text": "结论丙：午后街树树荫降低步道表面温度。",
                    "source_id": "demo-tree-source",
                }
            ],
            "sources": [
                {
                    "id": "demo-tree-source",
                    "title": "报告丙的街树温度记录",
                    "url": "https://example.org/report-search/tree",
                    "text": "脱敏摘录：午后街树树荫覆盖处的步道表面温度较低。",
                }
            ],
        },
        "饮水点.json": {
            "question": "脱敏演示：社区休息点设施观察",
            "conclusions": [
                {
                    "text": "结论乙：公园休息点设置了饮水提示。",
                    "source_id": "demo-water-source",
                }
            ],
            "sources": [
                {
                    "id": "demo-water-source",
                    "title": "报告乙的饮水提示记录",
                    "url": "https://example.org/report-search/water",
                    "text": "脱敏摘录：休息点设置了饮水提示牌。",
                }
            ],
        },
    }
    for filename, project in projects.items():
        path = report_directory / filename
        path.write_text(
            json.dumps(project, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return projects


def _command_candidates(output: str) -> list[list[str]]:
    candidates: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
    for line in output.splitlines():
        if "report-evidence" not in line:
            continue
        try:
            tokens = shlex.split(line.replace("`", ""))
        except ValueError:
            continue
        for index, token in enumerate(tokens):
            if token.rstrip(":：") != "report-evidence":
                continue
            arguments = tokens[index + 1 :]
            if arguments and arguments[0].startswith("<") and arguments[0].endswith(">"):
                arguments[0] = arguments[0][1:-1]
            if not arguments or not any(
                option in arguments
                for option in ("--citation", "--conclusion", "--finding")
            ):
                continue
            key = tuple(arguments)
            if key not in seen:
                candidates.append(arguments)
                seen.add(key)
    return candidates


def _resolve_report_argument(argument: str, report_directory: Path) -> Path | None:
    cleaned = argument.strip("<>[](),.;")
    path = Path(cleaned)
    candidates = (path, report_directory / path)
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if (
            resolved.is_relative_to(report_directory.resolve())
            and resolved.suffix == ".json"
        ):
            return resolved
    return None


def _run_search_commands(
    repository: Path,
    report_directory: Path,
    environment: dict[str, str],
    search_output: str,
    expected_reports: dict[Path, tuple[str, ...]],
) -> int:
    commands = _command_candidates(search_output)
    if not commands:
        raise AssertionError("搜索结果没有可执行的 report-evidence 命令")

    invoked_reports: dict[Path, set[str]] = {}
    for arguments in commands:
        report_path = next(
            (
                path
                for argument in arguments
                if (path := _resolve_report_argument(argument, report_directory)) is not None
            ),
            None,
        )
        if report_path not in expected_reports:
            raise AssertionError("搜索结果中的 report-evidence 命令没有指向匹配报告")
        selector = next(
            (option for option in ("--conclusion", "--finding", "--citation") if option in arguments),
            None,
        )
        if selector is None:
            raise AssertionError(f"{report_path.name} 的证据命令缺少可执行的查看选项")
        command = ["report-evidence", *arguments]
        result = _run_cli(repository, command, environment, cwd=report_directory)
        _require_success(f"打开 {report_path.name} 的搜索证据", command, result)
        markers = expected_reports[report_path]
        if selector == "--conclusion":
            expected_output = (markers[0], markers[1], markers[2], markers[3])
        elif selector == "--citation":
            expected_output = (markers[1], markers[2], markers[3])
        elif selector == "--finding":
            expected_output = (markers[2], markers[3])
        else:
            raise AssertionError(f"{report_path.name} 的命令不是可执行的证据查看命令")
        _require_output(result.stdout, expected_output, report_path.name)
        other_markers = tuple(
            marker
            for other_path, markers in expected_reports.items()
            if other_path != report_path
            for marker in markers
        )
        leaked = [marker for marker in other_markers if marker in result.stdout]
        if leaked:
            raise AssertionError(f"{report_path.name} 的证据输出串入其他报告：{', '.join(leaked)}")
        invoked_reports.setdefault(report_path, set()).add(selector)

    incomplete_reports = {
        path: selectors
        for path, selectors in invoked_reports.items()
        if not {"--conclusion", "--finding", "--citation"}.issubset(selectors)
    }
    missing_reports = set(expected_reports) - set(invoked_reports)
    if missing_reports or incomplete_reports:
        names = sorted(path.name for path in missing_reports | set(incomplete_reports))
        raise AssertionError(
            "搜索结果中的可执行命令没有同时覆盖结论、发现和引用证据：" + ", ".join(names)
        )
    return len(commands)


def main() -> None:
    repository = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="saved-report-search-smoke-") as temporary:
        workspace = Path(temporary).resolve()
        report_directory = workspace / "保存的脱敏报告"
        report_directory.mkdir()
        _report_projects(report_directory)
        nested_duplicate = report_directory / "归档" / "遮阳棚.json"
        nested_duplicate.parent.mkdir()
        nested_duplicate.write_text(
            json.dumps(
                {
                    "question": "脱敏演示：归档的遮阳设施记录",
                    "conclusions": [
                        {
                            "text": "结论丁：午后归档遮阳棚下仍记录到较低体感温度。",
                            "source_id": "demo-archived-shade-source",
                        }
                    ],
                    "sources": [
                        {
                            "id": "demo-archived-shade-source",
                            "title": "归档报告的遮阳棚测温记录",
                            "url": "https://example.org/report-search/archived-shade",
                            "text": "脱敏摘录：午后归档遮阳棚下记录到较低体感温度。",
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        reports = sorted(report_directory.rglob("*.json"))
        if nested_duplicate.name != (report_directory / "遮阳棚.json").name:
            raise AssertionError("嵌套报告没有与根目录报告使用相同文件名")
        original_hashes = {report: _sha256(report) for report in reports}

        guard_directory, event_log, ready_log = _install_network_guard(workspace)
        environment = _cli_environment(
            repository,
            guard_directory,
            event_log,
            ready_log,
        )

        help_command = ("report-search", "--help")
        help_result = _run_cli(repository, help_command, environment)
        _require_success("report-search 帮助", help_command, help_result)
        _require_output(help_result.stdout, ("用法：", "--dir", "关键词"), "report-search 帮助")

        match_command = ("report-search", "午后", "--dir", str(report_directory))
        match_result = _run_cli(repository, match_command, environment)
        _require_success("中文关键词跨报告搜索", match_command, match_result)
        _require_output(
            match_result.stdout,
            (
                "遮阳棚.json",
                "街树.json",
                "结论甲：午后遮阳棚下的体感温度低于露天路段。",
                "结论丙：午后街树树荫降低步道表面温度。",
                "报告甲的遮阳棚测温记录",
                "报告丙的街树温度记录",
                "归档/遮阳棚.json",
                "结论丁：午后归档遮阳棚下仍记录到较低体感温度。",
                "归档报告的遮阳棚测温记录",
                "脱敏摘录：午后归档遮阳棚下记录到较低体感温度。",
                "脱敏摘录：午后遮阳棚下记录到较低体感温度。",
                "脱敏摘录：午后街树树荫覆盖处的步道表面温度较低。",
                "report-evidence",
            ),
            "跨报告搜索",
        )
        if "饮水点.json" in match_result.stdout or "demo-water-source" in match_result.stdout:
            raise AssertionError("搜索结果混入了不匹配的饮水点报告")

        expected_evidence = {
            (report_directory / "遮阳棚.json").resolve(): (
                "结论甲：午后遮阳棚下的体感温度低于露天路段。",
                "报告甲的遮阳棚测温记录",
                "demo-shade-source",
                "脱敏摘录：午后遮阳棚下记录到较低体感温度。",
            ),
            (report_directory / "街树.json").resolve(): (
                "结论丙：午后街树树荫降低步道表面温度。",
                "报告丙的街树温度记录",
                "demo-tree-source",
                "脱敏摘录：午后街树树荫覆盖处的步道表面温度较低。",
            ),
            nested_duplicate.resolve(): (
                "结论丁：午后归档遮阳棚下仍记录到较低体感温度。",
                "归档报告的遮阳棚测温记录",
                "demo-archived-shade-source",
                "脱敏摘录：午后归档遮阳棚下记录到较低体感温度。",
            ),
        }
        evidence_command_count = _run_search_commands(
            repository,
            report_directory,
            environment,
            match_result.stdout,
            expected_evidence,
        )

        no_match_command = (
            "report-search",
            "完全不存在的检索词ZQX731",
            "--dir",
            str(report_directory),
        )
        no_match_result = _run_cli(repository, no_match_command, environment)
        _require_success("无匹配查询", no_match_command, no_match_result)
        no_match_markers = ("未找到", "没有匹配", "无匹配", "暂无匹配", "未匹配")
        if not any(marker in no_match_result.stdout for marker in no_match_markers):
            try:
                no_match_data = json.loads(no_match_result.stdout)
            except json.JSONDecodeError:
                no_match_data = None
            if no_match_data not in ([], {"results": []}, {"matches": []}):
                raise AssertionError("无匹配查询没有明确说明结果为空")
        if any(report.name in no_match_result.stdout for report in reports):
            raise AssertionError("无匹配查询仍列出了报告路径")
        current_hashes = {report: _sha256(report) for report in reports}
        if current_hashes != original_hashes:
            changed = [
                report.name
                for report, digest in original_hashes.items()
                if current_hashes[report] != digest
            ]
            raise AssertionError(f"CLI 修改了输入报告字节：{', '.join(changed)}")

        ready_count = len(ready_log.read_text(encoding="utf-8").splitlines())
        network_count = len(event_log.read_text(encoding="utf-8").splitlines()) if event_log.exists() else 0
        expected_runs = 3 + evidence_command_count
        if ready_count != expected_runs or network_count:
            raise AssertionError(
                f"网络守卫启动 {ready_count} 次，预期 {expected_runs} 次，"
                f"拦截到 {network_count} 次网络操作"
            )

        print(
            json.dumps(
                {
                    "验收": "通过",
                    "匹配报告": [
                        path.relative_to(report_directory).as_posix()
                        for path in sorted(expected_evidence)
                    ],
                    "无匹配": True,
                    "实际执行的report-evidence命令": evidence_command_count,
                    "网络调用": network_count,
                    "输入SHA256": {
                        path.relative_to(report_directory).as_posix(): digest
                        for path, digest in original_hashes.items()
                    },
                    "输入未修改": current_hashes == original_hashes,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
