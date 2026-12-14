"""用已安装的 deep-research CLI 离线核验脱敏报告版本对比。"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

OLD_REPORT = """# 社区屋顶菜园试点报告

## 主要发现

社区屋顶菜园让夏季灌溉用水减少 12%。[1]

## 风险

志愿者每周需要 6 小时维护工作。[2]

## 参考文献

[1] 市政灌溉计量记录 (https://example.org/water-meter)
[2] 园艺志愿者工作日志 (https://example.org/volunteer-log)
"""

NEW_REPORT = """# 社区屋顶菜园试点报告

## 主要发现

社区屋顶菜园让夏季灌溉用水减少 18%。[1]

## 维护计划

2027 年将每周校准土壤湿度传感器。[2]

## 参考文献

[1] 市政灌溉计量记录 (https://example.org/water-meter)
[2] 土壤湿度传感记录 (https://example.org/soil-sensors)
"""

RENUMBERED_OLD_REPORT = """# 社区屋顶菜园试点报告

## 主要发现

灌溉计量显示夏季用水减少 12%。[1]

志愿者每周记录 6 小时维护工作。[2]

## 参考文献

[1] 市政灌溉计量记录 (https://example.org/water-meter)
[2] 园艺志愿者工作日志 (https://example.org/volunteer-log)
"""

RENUMBERED_NEW_REPORT = """# 社区屋顶菜园试点报告

## 主要发现

灌溉计量显示夏季用水减少 12%。[2]

志愿者每周记录 6 小时维护工作。[1]

## 参考文献

[1] 园艺志愿者工作日志 (https://example.org/volunteer-log)
[2] 市政灌溉计量记录 (https://example.org/water-meter)
"""

_ADDED_SOURCE_MARKERS = re.compile(
    r"新增来源|来源新增|添加来源|来源添加|加入来源|来源加入|新增|添加|加入|"
    r"added sources?|sources? added|\+\s*来源|\+\s*source",
    re.IGNORECASE,
)
_REMOVED_SOURCE_MARKERS = re.compile(
    r"删除来源|来源删除|移除来源|来源移除|去除来源|来源去除|删除|移除|去除|"
    r"removed sources?|sources? removed|-\s*来源|-\s*source",
    re.IGNORECASE,
)


def _find_cli() -> str:
    executable = shutil.which("deep-research")
    if executable is None:
        raise RuntimeError("找不到已安装的 deep-research 命令；请先安装项目后再运行此脚本。")
    return executable


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_comparison(executable: str, old_report: Path, new_report: Path) -> str:
    original_hashes = {path: _sha256(path) for path in (old_report, new_report)}
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    for key in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "DEEPSEEK_API_KEY",
        "OPENROUTER_API_KEY",
        "XAI_API_KEY",
        "MISTRAL_API_KEY",
    ):
        environment.pop(key, None)

    arguments = [executable, "compare-reports", str(old_report), str(new_report)]
    print(f"执行正式 CLI：{shlex.join(arguments)}")
    result = subprocess.run(
        arguments,
        cwd=old_report.parent,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    current_hashes = {path: _sha256(path) for path in (old_report, new_report)}
    if current_hashes != original_hashes:
        changed = [path.name for path, digest in original_hashes.items() if current_hashes[path] != digest]
        raise AssertionError(f"CLI 修改了输入报告字节：{', '.join(changed)}")
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    print(f"正式 CLI 退出码：{result.returncode}")
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "无错误输出"
        raise RuntimeError(f"deep-research compare-reports 失败（退出码 {result.returncode}）：{detail}")
    output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    if not output:
        raise AssertionError("deep-research compare-reports 没有输出对比结果")
    return output


def _require_output(output: str, expected: tuple[str, ...], description: str) -> None:
    missing = [value for value in expected if value not in output]
    if missing:
        raise AssertionError(f"对比结果未体现{description}：缺少 {', '.join(missing)}")


def _require_labeled_source(
    output: str, source_title: str, marker: re.Pattern[str], description: str
) -> None:
    position = output.find(source_title)
    if position < 0:
        raise AssertionError(f"对比结果未列出{description}：{source_title}")
    context = output[max(0, position - 160) : position + len(source_title) + 160]
    if marker.search(context) is None:
        raise AssertionError(f"对比结果没有将来源标记为{description}：{source_title}")


def main() -> None:
    executable = _find_cli()
    with tempfile.TemporaryDirectory(
        prefix="report-comparison-smoke-", dir=os.environ.get("TMPDIR")
    ) as directory:
        workspace = Path(directory).resolve()
        old_report = workspace / "旧版脱敏报告.md"
        new_report = workspace / "新版脱敏报告.md"
        old_report.write_text(OLD_REPORT, encoding="utf-8")
        new_report.write_text(NEW_REPORT, encoding="utf-8")

        comparison = _run_comparison(executable, old_report, new_report)
        _require_output(
            comparison,
            ("减少 12%", "减少 18%", "风险", "维护计划"),
            "正文和章节变化",
        )
        _require_labeled_source(
            comparison,
            "土壤湿度传感记录",
            _ADDED_SOURCE_MARKERS,
            "新增",
        )
        _require_labeled_source(
            comparison,
            "园艺志愿者工作日志",
            _REMOVED_SOURCE_MARKERS,
            "删除",
        )

        renumbered_old = workspace / "重排编号前.md"
        renumbered_new = workspace / "重排编号后.md"
        renumbered_old.write_text(RENUMBERED_OLD_REPORT, encoding="utf-8")
        renumbered_new.write_text(RENUMBERED_NEW_REPORT, encoding="utf-8")
        renumbered_comparison = _run_comparison(executable, renumbered_old, renumbered_new)
        _require_output(
            renumbered_comparison,
            ("未发现文本变化",),
            "纯引用编号重排时的无文本变化结果",
        )
        if _ADDED_SOURCE_MARKERS.search(renumbered_comparison) or _REMOVED_SOURCE_MARKERS.search(
            renumbered_comparison
        ):
            raise AssertionError("单纯引用编号重排被误报为新增或删除来源")

    print("PASS 正文变化与章节变化均出现在报告对比输出中。")
    print("PASS 来源新增与删除均被识别并分别标记。")
    print("PASS 单纯引用编号重排不会报告来源变化。")
    print("PASS 所有输入报告在 CLI 调用前后 SHA256 均保持不变。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"报告对比冒烟验证失败：{error}") from error
