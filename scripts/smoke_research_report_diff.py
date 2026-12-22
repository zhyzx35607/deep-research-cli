"""通过已安装的正式 CLI 比较仓库中的研究报告样例。"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def require(text: str, *values: str) -> None:
    missing = [value for value in values if value not in text]
    if missing:
        raise AssertionError(f"比较结果缺少预期内容：{'；'.join(missing)}")


def section(markdown: str, heading: str, level: int = 2) -> str:
    marker = "#" * level
    _, found, remainder = markdown.partition(f"\n{marker} {heading}\n")
    if not found:
        raise AssertionError(f"比较结果缺少标题：{heading}")
    return remainder.split(f"\n{marker} ", 1)[0]


def run_cli(
    executable: str,
    arguments: list[str],
    repository: Path,
    temporary_root: Path,
    originals: dict[Path, bytes],
) -> str:
    command = [executable, "report-compare", *arguments]
    print(f"$ {shlex.join(command)}", flush=True)
    environment = os.environ.copy()
    environment.update(
        TMPDIR=str(temporary_root),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONIOENCODING="utf-8",
    )
    try:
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
    finally:
        changed = [
            path.name
            for path, content in originals.items()
            if not path.is_file() or path.read_bytes() != content
        ]
        if changed:
            raise AssertionError(f"report-compare 修改了报告样例：{'、'.join(changed)}")
    if result.stdout:
        print(result.stdout, end="", flush=True)
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr, flush=True)
    if result.returncode:
        raise RuntimeError(
            f"report-compare 退出码为 {result.returncode}：{result.stderr or result.stdout}"
        )
    return result.stdout


def main() -> None:
    repository = Path(__file__).resolve().parents[1]
    before = repository / "examples" / "report_diff" / "旧版.md"
    after = repository / "examples" / "report_diff" / "新版.md"
    executable = shutil.which("deep-research")
    if executable is None:
        raise RuntimeError("未找到已安装的 deep-research 命令，请先安装项目并将命令加入 PATH")

    originals = {path: path.read_bytes() for path in (before, after)}
    if originals[before] == originals[after]:
        raise AssertionError("旧版与新版样例必须包含可比较的变化")

    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser()
    with tempfile.TemporaryDirectory(prefix="research-report-diff-", dir=temporary_root) as name:
        workspace = Path(name).resolve()
        old_path = str(before.relative_to(repository))
        new_path = str(after.relative_to(repository))
        output = workspace / "报告差异.md"

        terminal = run_cli(
            executable, [old_path, new_path], repository, workspace, originals
        )
        require(terminal, "## 段落变化", "## 来源变化", "## 仅引用编号变化")
        paragraphs = section(terminal, "段落变化")
        require(
            section(paragraphs, "修改 · 结论条目", level=3),
            "- 12 份自愿反馈中，有 8 份支持保留周五延时开放。[2]",
            "- 12 份自愿反馈中，有 10 份支持保留周五延时开放。[3]",
        )
        require(
            section(paragraphs, "删除 · 结论条目", level=3),
            "- 西侧公交在周五闭馆前已结束运营，夜间返程需另行安排。[3]",
        )
        require(
            section(paragraphs, "新增 · 结论条目", level=3),
            "- 周五延时开放期间，闭馆巡查由值守人员按班次记录。[2]",
        )
        require(
            section(terminal, "共同段落"),
            "- 夜间试点期间，周五平均每晚到馆 46 人，高于首月基线 41 人。[1]",
            "- 周末延长开放试点尚未启动，当前无法评估需求。[4]",
        )
        require(
            section(terminal, "来源变化"),
            "### 删除 · `url:https://example.org/library/westbound-last-bus`",
            "### 新增 · `url:https://example.org/library/evening-shift-log`",
        )
        require(
            section(terminal, "仅引用编号变化"),
            "`url:https://example.org/library/friday-feedback`",
            "引用编号：[2] → [3]",
        )

        exported_status = run_cli(
            executable, [old_path, new_path, "--out", str(output)],
            repository, workspace, originals,
        )
        if not output.is_file() or output.read_text(encoding="utf-8") != terminal:
            raise AssertionError("正式 CLI 导出的 Markdown 与终端结果不一致")
        require(exported_status, "已导出双报告比较 Markdown")

        unchanged = run_cli(
            executable, [old_path, old_path], repository, workspace, originals
        )
        require(unchanged, "未发现文本或来源变化。", "## 共同段落")
        if any(f"## {label}变化" in unchanged for label in ("标题", "章节", "段落", "来源")):
            raise AssertionError("同一份报告的自比较被错误地报告为有变化")

    print("通过：正式 CLI 差异、自比较、Markdown 导出及样例只读校验。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError) as error:
        sys.exit(f"报告差异冒烟验证失败：{error}")
