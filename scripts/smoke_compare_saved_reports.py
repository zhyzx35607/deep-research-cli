"""用正式 CLI 比较两份临时报告并核验输出与只读性。"""

from __future__ import annotations

import hashlib
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

BEFORE_REPORT = """# 社区图书馆到馆记录比较

## 共同发现

工作日夜间平均每周到馆 42 人。

初稿估计每周志愿者维护 6 小时。

## 旧版风险

初稿指出，开放时间仍需核实。

## 参考文献

[1] 工作日到馆登记表 (https://example.org/library-visits)
[2] 初稿维护日志 (https://example.org/old-maintenance)
"""

AFTER_REPORT = """# 社区图书馆到馆记录比较

## 共同发现

工作日夜间平均每周到馆 42 人。

复核后估计每周志愿者维护 4 小时。

## 新版计划

新版计划增加周末开放时间试点。

## 参考文献

[1] 工作日到馆登记表 (https://example.org/library-visits)
[2] 新版维护日志 (https://example.org/new-maintenance)
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    repository = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(
        prefix="compare-saved-reports-", dir=os.environ.get("TMPDIR")
    ) as temporary_directory:
        workspace = Path(temporary_directory).resolve()
        before = workspace / "旧版.md"
        after = workspace / "新版.md"
        output = workspace / "比较结果.md"
        before.write_text(BEFORE_REPORT, encoding="utf-8")
        after.write_text(AFTER_REPORT, encoding="utf-8")
        original_hashes = {before: _sha256(before), after: _sha256(after)}
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(repository / "src")
        command = [
            sys.executable,
            "-m",
            "deep_research.cli",
            "report-compare",
            str(before),
            str(after),
            "--output",
            str(output),
        ]
        print(f"执行真实 CLI：{shlex.join(command)}", flush=True)
        result = subprocess.run(
            command,
            cwd=workspace,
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
            raise RuntimeError(f"report-compare 退出码为 {result.returncode}")
        if not output.is_file():
            raise AssertionError("CLI 未生成比较结果 Markdown")

        markdown = output.read_text(encoding="utf-8")
        expected = (
            "### 修改 · 共同发现",
            "正文位置：对比前第7行；对比后第7行",
            "### 删除 · 旧版风险",
            "正文位置：对比前第11行",
            "### 新增 · 新版计划",
            "正文位置：对比后第11行",
            "## 共同段落",
            "正文位置：对比前第5行；对比后第5行",
            "> 工作日夜间平均每周到馆 42 人。",
            "### 删除 · `url:https://example.org/old-maintenance`",
            "来源位置：对比前第16行",
            "### 新增 · `url:https://example.org/new-maintenance`",
            "来源位置：对比后第16行",
        )
        missing = [value for value in expected if value not in markdown]
        if missing:
            raise AssertionError(f"比较结果缺少预期内容：{', '.join(missing)}")
        changed = [path.name for path, digest in original_hashes.items() if _sha256(path) != digest]
        if changed:
            raise AssertionError(f"比较命令修改了输入报告：{', '.join(changed)}")
        print("PASS 新增、删除、共同段落及正文/来源行号均符合预期。")
        print("PASS 两份输入报告的 SHA-256 未变化；原报告保持只读。")


if __name__ == "__main__":
    main()
