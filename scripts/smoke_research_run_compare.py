"""用真实 CLI 离线验证两份研究记录的来源、章节和原始引用对照。"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
MODEL_PREFIXES = (
    "ANTHROPIC_",
    "AZURE_OPENAI_",
    "COHERE_",
    "DEEPSEEK_",
    "GEMINI_",
    "GOOGLE_",
    "GROQ_",
    "MISTRAL_",
    "OPENAI_",
    "OPENROUTER_",
    "XAI_",
)
OLD_TITLE = "旧记录的十二户现场观察"
OLD_URL = "https://example.org/run-compare/old-observation"
NEW_TITLE = "新记录的二十户复核评估"
NEW_URL = "https://example.org/run-compare/new-evaluation"
OLD_CONCLUSION = "旧结论：试点仅覆盖十二户家庭 [1]。"
NEW_CONCLUSION = "新结论：试点已覆盖二十户家庭 [1]。"


def research_run(*, updated: bool) -> dict[str, object]:
    return {
        "run_id": "smoke-after" if updated else "smoke-before",
        "topic": "社区储能运行观察",
        "question": "社区储能试点覆盖了多少户家庭？",
        "conclusions": [NEW_CONCLUSION if updated else OLD_CONCLUSION],
        "sources": [
            {
                "id": "new-evaluation" if updated else "old-observation",
                "title": NEW_TITLE if updated else OLD_TITLE,
                "url": NEW_URL if updated else OLD_URL,
                "summary": "复核记录覆盖二十户。" if updated else "现场观察覆盖十二户。",
                "text": "新记录原文：覆盖二十户家庭。"
                if updated
                else "旧记录原文：覆盖十二户家庭。",
            },
            {
                "id": "stable-grid",
                "title": "两次研究共用的电网记录",
                "url": "https://example.org/run-compare/stable-grid",
                "summary": "电网接入条件保持不变。",
                "text": "两次研究保存了相同的电网接入原文。",
            },
        ],
    }


def cli_command(workspace: Path) -> tuple[list[str], dict[str, str], Path, Path]:
    environment = {
        name: value
        for name, value in os.environ.items()
        if "API_KEY" not in name.upper()
        and not name.upper().startswith(MODEL_PREFIXES)
        and name not in {"PYTHONHOME", "PYTHONPATH"}
    }
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    guard = workspace / "network-guard"
    guard.mkdir()
    events = workspace / "network-events.log"
    ready = workspace / "network-guard-ready.log"
    (guard / "sitecustomize.py").write_text(
        "import sys\n"
        "from pathlib import Path\n"
        f"events = Path({str(events)!r})\n"
        f"ready = Path({str(ready)!r})\n"
        "def deny_network(event, arguments):\n"
        "    if event.startswith('socket.'):\n"
        "        with events.open('a', encoding='utf-8') as stream:\n"
        "            stream.write(event + '\\n')\n"
        "        raise RuntimeError('离线冒烟测试禁止网络访问')\n"
        "sys.addaudithook(deny_network)\n"
        "with ready.open('a', encoding='utf-8') as stream:\n"
        "    stream.write('ready\\n')\n",
        encoding="utf-8",
    )
    executable = shutil.which("deep-research")
    if executable is not None:
        environment["PYTHONPATH"] = str(guard)
        return [executable], environment, events, ready
    environment["PYTHONPATH"] = os.pathsep.join((str(guard), str(ROOT / "src")))
    return [sys.executable, "-m", "deep_research"], environment, events, ready


def compare(
    command: list[str],
    environment: dict[str, str],
    before: Path,
    after: Path,
    output: Path,
    events: Path,
    ready: Path,
    *,
    missing: bool = False,
    output_option: str = "--out",
) -> str:
    originals = {path: path.read_bytes() for path in (before, after) if path.is_file()}
    ready_size = ready.stat().st_size if ready.exists() else 0
    arguments = [*command, "run-compare", str(before), str(after), output_option, str(output)]
    print(f"执行正式 CLI：{shlex.join(arguments)}", flush=True)
    try:
        result = subprocess.run(
            arguments,
            cwd=output.parent,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
    finally:
        if any(path.read_bytes() != content for path, content in originals.items()):
            raise ValueError("CLI 调用改变了输入研究记录的原始字节")
    if not ready.exists() or ready.stat().st_size <= ready_size:
        raise ValueError("CLI 子进程没有启用离线网络守卫")
    if events.exists() and events.read_bytes():
        raise ValueError("CLI 尝试访问网络，不符合离线比较约定")
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if missing:
        if result.returncode == 0:
            raise ValueError("缺失研究记录时 CLI 应返回非零退出码")
        message = result.stdout + result.stderr
        missing_path = before if not before.exists() else after
        if str(missing_path) not in message or not re.search(
            "不存在|未找到|找不到|无法读取", message
        ):
            raise ValueError("缺失记录时 CLI 没有给出包含文件路径的中文提示")
        if output.exists():
            raise ValueError("缺失研究记录时不应生成成功对照文件")
        return message
    if result.returncode:
        raise ValueError(f"CLI 比较失败（退出码 {result.returncode}）：{result.stderr.strip()}")
    if not output.is_file():
        raise ValueError("CLI 没有生成指定的 Markdown 对照文件")
    markdown = output.read_text(encoding="utf-8")
    if not markdown.startswith("# "):
        raise ValueError("比较结果不是 Markdown 报告")
    return markdown


def section(markdown: str, label: str) -> str:
    headings = list(re.finditer(r"^(#{1,6})\s+(.+)$", markdown, re.MULTILINE))
    for index, heading in enumerate(headings):
        if label not in heading.group(2):
            continue
        end = len(markdown)
        for following in headings[index + 1 :]:
            if len(following.group(1)) <= len(heading.group(1)):
                end = following.start()
                break
        return markdown[heading.end() : end]
    raise ValueError(f"对照结果缺少章节：{label}")


def require_values(text: str, values: tuple[str, ...], context: str) -> None:
    for value in values:
        if value not in text:
            raise ValueError(f"{context}缺少预期内容：{value}")


def main() -> None:
    with TemporaryDirectory(
        prefix="research-run-compare-", dir=os.environ.get("TMPDIR")
    ) as directory:
        workspace = Path(directory).resolve()
        command, environment, events, ready = cli_command(workspace)
        before = workspace / "旧记录.json"
        after = workspace / "新记录.json"
        for path, updated in ((before, False), (after, True)):
            path.write_text(
                json.dumps(research_run(updated=updated), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        markdown = compare(
            command, environment, before, after, workspace / "研究对照.md", events, ready
        )
        added = section(markdown, "新增来源")
        removed = section(markdown, "移除来源")
        require_values(added, ("[1]", NEW_TITLE, NEW_URL), "新增来源")
        require_values(removed, ("[1]", OLD_TITLE, OLD_URL), "移除来源")
        if OLD_URL in added or NEW_URL in removed:
            raise ValueError("两份记录中相同的 [1] 引用发生了来源串用")
        require_values(
            section(markdown, "变化章节"),
            ("研究结论", OLD_CONCLUSION, NEW_CONCLUSION),
            "变化章节",
        )
        unchanged = compare(
            command,
            environment,
            before,
            before,
            workspace / "相同记录对照.md",
            events,
            ready,
            output_option="--output",
        )
        if not re.search(r"(?:未发现|没有|无).{0,20}变化|完全相同", unchanged):
            raise ValueError("相同记录比较没有给出清晰的中文无变化提示")
        missing_path = workspace / "不存在的记录.json"
        for earlier, later in ((missing_path, after), (before, missing_path)):
            compare(
                command,
                environment,
                earlier,
                later,
                workspace / "缺失记录对照.md",
                events,
                ready,
                missing=True,
            )
    print("研究记录对照冒烟验证通过：来源增减、变化章节、两侧引用、无变化与缺失提示及输入只读。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"研究记录对照冒烟验证失败：{error}") from error
