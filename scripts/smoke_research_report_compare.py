"""通过已安装的正式 CLI 验证报告版本比较与输入只读性。"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

BEFORE_REPORT = """# 社区图书馆夜间开放报告

## 共同发现

报告仅汇总本地记录，不作因果判断。

工作日夜间平均每周到馆 42 人。[1]

## 旧版风险

初稿指出，周末开放时间仍需核实。[2]

## 参考文献

[1] 到馆登记表 (https://example.org/library-visits)
[2] 初稿维护日志 (https://example.org/old-maintenance)
"""
AFTER_REPORT = """# 社区图书馆夜间开放报告

## 共同发现

报告仅汇总本地记录，不作因果判断。

工作日夜间平均每周到馆 47 人。[1]

## 新版计划

新版计划增加周末开放时间试点。[2]

## 参考文献

[1] 到馆登记表 (https://example.org/library-visits)
[2] 新版维护日志 (https://example.org/new-maintenance)
"""
MODEL_PREFIXES = (
    "ANTHROPIC_", "AZURE_OPENAI_", "DEEPSEEK_", "GEMINI_", "GOOGLE_",
    "MISTRAL_", "OLLAMA_", "OPENAI_", "OPENROUTER_", "XAI_",
)


def cli_environment(workspace: Path) -> dict[str, str]:
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in {"PYTHONHOME", "PYTHONPATH"}
        and "API_KEY" not in name.upper()
        and not name.upper().startswith(MODEL_PREFIXES)
    }
    environment.update(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONIOENCODING="utf-8",
        XDG_CACHE_HOME=str(workspace / "cache"),
        TMPDIR=str(workspace),
    )
    return environment


def require_values(text: str, values: tuple[str, ...]) -> None:
    missing = [value for value in values if value not in text]
    if missing:
        raise AssertionError(f"导出结果缺少预期内容：{'、'.join(missing)}")


def compare(
    executable: Path,
    before: Path,
    after: Path,
    output: Path,
    originals: dict[Path, bytes],
    environment: dict[str, str],
) -> str:
    command = [str(executable), "compare-reports", str(before), str(after), "--out", str(output)]
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    try:
        result = subprocess.run(
            command,
            cwd=output.parent,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
    finally:
        for report, content in originals.items():
            if not report.is_file() or report.read_bytes() != content:
                raise AssertionError(f"比较命令改变了输入报告的原始字节：{report.name}")
    if result.returncode:
        raise RuntimeError(f"比较命令退出码 {result.returncode}：{result.stderr or result.stdout}")
    require_values(result.stdout, ("已导出双报告比较 Markdown", str(output)))
    if not output.is_file():
        raise AssertionError("正式 CLI 没有生成比较 Markdown 文件")
    return output.read_text(encoding="utf-8")


def main() -> None:
    executable = shutil.which("deep-research")
    if executable is None:
        raise RuntimeError("未找到已安装的 deep-research，请先安装并加入 PATH")
    temporary_root = os.environ.get("TMPDIR") or None
    with TemporaryDirectory(prefix="research-report-compare-", dir=temporary_root) as directory:
        workspace = Path(directory).resolve()
        before, after, identical = (workspace / name for name in ("旧版.md", "新版.md", "旧版副本.md"))
        before.write_text(BEFORE_REPORT, encoding="utf-8")
        after.write_text(AFTER_REPORT, encoding="utf-8")
        identical.write_bytes(before.read_bytes())
        originals = {report: report.read_bytes() for report in (before, after, identical)}
        environment = cli_environment(workspace)
        executable_path = Path(executable).absolute()
        changed = compare(
            executable_path, before, after, workspace / "版本变化.md", originals, environment
        )
        require_values(
            changed,
            ("## 章节变化", "## 段落变化", "## 来源变化", "42 人", "47 人"),
        )
        sections = changed.split("## 章节变化\n", 1)[1].split("\n## ", 1)[0]
        require_values(
            sections,
            ("### 修改 · 共同发现", "### 新增 · 新版计划", "### 删除 · 旧版风险"),
        )
        paragraphs = changed.split("## 段落变化\n", 1)[1].split("\n## ", 1)[0]
        modified_finding = paragraphs.split("### 修改 · 共同发现\n", 1)[1].split(
            "\n### ", 1
        )[0]
        require_values(modified_finding, ("42 人", "47 人"))
        sources = changed.split("## 来源变化\n", 1)[1].split("\n## ", 1)[0]
        require_values(
            sources,
            (
                "### 新增 · `url:https://example.org/new-maintenance`",
                "### 删除 · `url:https://example.org/old-maintenance`",
            ),
        )
        if "`url:https://example.org/library-visits`" in sources:
            raise AssertionError("共同来源被错误地报告为发生变化")
        unchanged = compare(
            executable_path, before, identical, workspace / "无变化.md", originals, environment
        )
        require_values(unchanged, ("未发现文本或来源变化。", "## 共同段落"))
        if any(f"## {label}变化" in unchanged for label in ("标题", "章节", "段落", "来源")):
            raise AssertionError("不同路径的相同内容被错误地报告为发生变化")
    print("通过：真实导出并核验中文章节修改、新增、删除，以及来源 URL 新增、删除。")
    print("通过：不同路径的相同内容显示无变化，两次 CLI 调用均未修改任何输入字节。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError) as error:
        sys.exit(f"报告版本比较冒烟验证失败：{error}")
