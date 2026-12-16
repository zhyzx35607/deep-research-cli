"""通过已安装的真实 CLI 验证离线引用阅读及输入文件不变性。"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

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
_EXCERPT = "脱敏原始记录显示晚八点前自习区通常满座。"
_PREVIOUS = "紧邻的上一句记录了脱敏观察时间。"
_FOLLOWING = "紧邻的下一句记录了脱敏空位核验方法。"
_NOTICE_TEXT = "脱敏通知原文独有内容：少儿阅览室仍在晚七点关闭。"
_SUMMARY = "脱敏摘要独有内容：这不是保存的原文，不得补写观察细节。"
_NOTES_URL = "https://example.org/citation-reader/notes"
_NOTICE_URL = "https://example.org/citation-reader/notice"
_SUMMARY_URL = "https://example.org/citation-reader/summary"
_MISSING_URL = "https://example.org/citation-reader/missing"
_SHARED_PARAGRAPH = "脱敏对照观察同时核对通知和原始记录 [2, 7]。"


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


def _install_network_guard(workspace: Path) -> tuple[Path, Path, Path]:
    guard_directory = workspace / "network-guard"
    guard_directory.mkdir()
    event_log = workspace / "network-events.log"
    ready_log = workspace / "network-guard-ready.log"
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
        "        raise RuntimeError('citation reader smoke forbids network, browsers and helpers')\n"
        "sys.addaudithook(_guard)\n"
        "with _READY_LOG.open('a', encoding='utf-8') as output:\n"
        "    output.write('ready\\n')\n"
    )
    (guard_directory / "sitecustomize.py").write_text(source, encoding="utf-8")
    return guard_directory, event_log, ready_log


def _cli_environment(guard_directory: Path) -> dict[str, str]:
    environment = {
        name: value
        for name, value in os.environ.items()
        if not _is_model_environment_name(name) and name not in {"PYTHONPATH", "PYTHONHOME"}
    }
    environment["PYTHONPATH"] = str(guard_directory)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def _write_fixtures(directory: Path) -> tuple[Path, Path]:
    directory.mkdir()
    report = directory / "脱敏引用报告.md"
    project = report.with_name(report.name + ".sources.json")
    report.write_text(
        "# 脱敏夜读报告\n\n## 使用情况\n\n"
        f"{_EXCERPT}[7]\n同一段落还说明入口保留无障碍座位。\n\n"
        f"{_SHARED_PARAGRAPH}\n\n"
        "脱敏摘要对应的说法需要另行核验 [4]。\n\n"
        "脱敏链接对应的说法没有保存原文 [9]。\n\n"
        "示例代码 `[88]` 不算引用。\n\n```text\n[89]\n```\n\n"
        "## 参考文献\n[99] 未在正文使用的来源。\n",
        encoding="utf-8",
    )
    project.write_text(
        json.dumps(
            {
                "run_id": "desensitized-citation-reader-smoke",
                "sources": [
                    {
                        "id": "notes",
                        "citation_number": 7,
                        "title": "脱敏馆员值班原始记录",
                        "url": _NOTES_URL,
                        "summary": "脱敏摘要不能替代保存的原文。",
                        "text": (
                            "脱敏无关背景资料。" * 180
                            + f"\n\n{_PREVIOUS}\n{_EXCERPT}\n{_FOLLOWING}\n\n"
                            + "脱敏无关附录资料。" * 180
                        ),
                    },
                    {
                        "id": "summary-only",
                        "citation_number": 4,
                        "title": "脱敏仅摘要来源",
                        "url": _SUMMARY_URL,
                        "summary": _SUMMARY,
                    },
                    {
                        "id": "notice",
                        "citation_number": 2,
                        "title": "脱敏夜间开放通知",
                        "url": _NOTICE_URL,
                        "text": _NOTICE_TEXT,
                    },
                    {
                        "id": "missing-text",
                        "citation_number": 9,
                        "title": "脱敏仅链接来源",
                        "url": _MISSING_URL,
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return report, project


def _run_cli(
    executable: str,
    directory: Path,
    environment: dict[str, str],
    arguments: tuple[str, ...],
    *,
    expected_exit_code: int = 0,
) -> str:
    command = [executable, "citation-read", *arguments]
    print(f"执行真实 CLI：{shlex.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    print(f"标准输出：\n{result.stdout.rstrip() or '（空）'}", flush=True)
    print(f"标准错误：\n{result.stderr.rstrip() or '（空）'}", flush=True)
    print(f"退出码：{result.returncode}\n", flush=True)
    if result.returncode != expected_exit_code:
        raise AssertionError(
            f"CLI 退出码不符合预期：期望 {expected_exit_code}，实际 {result.returncode}"
        )
    if "Traceback" in result.stdout + result.stderr:
        raise AssertionError("CLI 输出了未处理异常")
    return result.stdout + result.stderr


def _require_output(
    output: str, required: tuple[str, ...], forbidden: tuple[str, ...] = ()
) -> None:
    missing = [value for value in required if value not in output]
    unexpected = [value for value in forbidden if value in output]
    if missing or unexpected:
        raise AssertionError(f"CLI 输出不符合预期：缺少 {missing}，意外内容 {unexpected}")


def _input_snapshot(directory: Path) -> dict[str, tuple[bytes, int]]:
    return {
        path.relative_to(directory).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def _snapshot_hashes(snapshot: dict[str, tuple[bytes, int]]) -> dict[str, str]:
    return {
        filename: hashlib.sha256(content).hexdigest()
        for filename, (content, modified_time) in snapshot.items()
    }


def main() -> None:
    executable = shutil.which("deep-research")
    if executable is None:
        raise RuntimeError("请先将已安装的 deep-research CLI 加入 PATH；本脚本不会安装依赖")

    with tempfile.TemporaryDirectory(
        prefix="citation-reader-smoke-", dir=os.environ.get("TMPDIR")
    ) as temporary_directory:
        workspace = Path(temporary_directory)
        directory = workspace / "inputs"
        report, project = _write_fixtures(directory)
        original_snapshot = _input_snapshot(directory)
        original_hashes = _snapshot_hashes(original_snapshot)
        guard_directory, event_log, ready_log = _install_network_guard(workspace)
        environment = _cli_environment(guard_directory)

        def run(*arguments: str, expected_exit_code: int = 0) -> str:
            return _run_cli(
                executable,
                directory,
                environment,
                arguments,
                expected_exit_code=expected_exit_code,
            )

        help_output = run("--help")
        _require_output(help_output, ("用法：", "--list", "--run", "不会联网"))

        listed = run(str(report))
        _require_output(
            listed,
            (
                "[2]",
                "[4]",
                "[7]",
                "[9]",
                "脱敏馆员值班原始记录",
                "脱敏夜间开放通知",
                "脱敏仅摘要来源",
                "脱敏仅链接来源",
                _EXCERPT,
                "同一段落还说明入口保留无障碍座位",
                _SHARED_PARAGRAPH,
            ),
            ("[88]", "[89]", "[99]"),
        )
        if run(str(report), "--list") != listed:
            raise AssertionError("省略编号与 --list 的引用清单不一致")

        notes = run(str(report), "7")
        _require_output(
            notes,
            (
                "[7]",
                "脱敏馆员值班原始记录",
                _NOTES_URL,
                _EXCERPT,
                _PREVIOUS,
                _FOLLOWING,
                "同一段落还说明入口保留无障碍座位",
                _SHARED_PARAGRAPH,
            ),
            (_NOTICE_TEXT, _SUMMARY, _SUMMARY_URL, _MISSING_URL, "未保存原文"),
        )
        if run(str(report), "7", "--run", str(project)) != notes:
            raise AssertionError("显式 --run 与自动关联来源的阅读结果不一致")

        notice = run(str(report), "2")
        _require_output(
            notice,
            ("[2]", "脱敏夜间开放通知", _NOTICE_URL, _NOTICE_TEXT, _SHARED_PARAGRAPH),
            (_PREVIOUS, _FOLLOWING, _SUMMARY, _NOTES_URL, _SUMMARY_URL, _MISSING_URL),
        )
        multiple = run(str(report), "7", "2")
        if multiple != notes.rstrip() + "\n\n" + notice:
            raise AssertionError("多编号阅读没有按请求顺序显示对应来源或混入了其他来源")
        summary = run(str(report), "4")
        _require_output(
            summary,
            ("[4]", "脱敏仅摘要来源", _SUMMARY_URL, "未保存原文"),
            (_EXCERPT, _PREVIOUS, _FOLLOWING, _NOTICE_TEXT, _NOTES_URL, _NOTICE_URL),
        )
        missing = run(str(report), "9")
        _require_output(
            missing,
            ("[9]", "脱敏仅链接来源", _MISSING_URL, "未保存原文"),
            (_EXCERPT, _PREVIOUS, _FOLLOWING, _NOTICE_TEXT, _SUMMARY),
        )
        invalid = run(str(report), "3", expected_exit_code=1)
        _require_output(invalid, ("3", "[2]", "[4]", "[7]", "[9]", "可"))

        ready_count = len(ready_log.read_text(encoding="utf-8").splitlines())
        network_events = event_log.read_text(encoding="utf-8") if event_log.exists() else ""
        if ready_count != 10 or network_events:
            raise AssertionError(
                f"离线守卫启动 {ready_count} 次，网络或外部进程事件：{network_events!r}"
            )
        current_snapshot = _input_snapshot(directory)
        if (
            current_snapshot != original_snapshot
            or _snapshot_hashes(current_snapshot) != original_hashes
        ):
            raise AssertionError("citation-read 修改了输入 bytes、mtime 或生成了额外输入目录文件")
        for filename, digest in original_hashes.items():
            print(f"调用前后 SHA256 相同：{filename} {digest}")

    print("验收通过：清单、单条及多编号阅读、多引用段落、无效编号、仅摘要及缺少原文均符合预期。")
    print(
        "验收通过：10 次真实 CLI 调用，网络和浏览器访问为零，模型密钥已清除，输入 bytes/mtime 未变。"
    )


if __name__ == "__main__":
    main()
