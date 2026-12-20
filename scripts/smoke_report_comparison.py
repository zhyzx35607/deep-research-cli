"""通过仓库 CLI 入口离线核验脱敏报告版本对比。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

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

_NETWORK_GUARD = """\
import os
import sys
from pathlib import Path

event_log = Path(os.environ["REPORT_COMPARISON_NETWORK_EVENTS"])


def deny_network(event, _arguments):
    if event.startswith("socket."):
        with event_log.open("a", encoding="utf-8") as log:
            log.write(event + "\\n")
        raise RuntimeError("network access disabled in report comparison smoke test")


sys.addaudithook(deny_network)
Path(os.environ["REPORT_COMPARISON_NETWORK_READY"]).touch()
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _clean_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment.pop("PYTHONPATH", None)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    for key in tuple(environment):
        if key.startswith("OPENAI_") or key.endswith(("_API_KEY", "_BASE_URL")):
            environment.pop(key)
    return environment


def _cli_environment(workspace: Path, base: dict[str, str]) -> dict[str, str]:
    guard_directory = workspace / "network-guard"
    guard_directory.mkdir()
    (guard_directory / "sitecustomize.py").write_text(_NETWORK_GUARD, encoding="utf-8")

    environment = base.copy()
    environment["PYTHONPATH"] = str(guard_directory)
    return environment


def _run_cli(
    executable: Path,
    arguments: list[str],
    directory: Path,
    environment: dict[str, str],
    *,
    inputs: tuple[Path, ...] = (),
) -> str:
    original_hashes = {path: _sha256(path) for path in set(inputs)}
    command = [str(executable), *arguments]
    print(f"执行已安装 CLI：{shlex.join(command)}", flush=True)
    with tempfile.TemporaryDirectory(prefix="cli-network-", dir=directory) as logs:
        ready_log = Path(logs) / "ready"
        event_log = Path(logs) / "events.log"
        result = subprocess.run(
            command,
            cwd=directory,
            env={
                **environment,
                "REPORT_COMPARISON_NETWORK_READY": str(ready_log),
                "REPORT_COMPARISON_NETWORK_EVENTS": str(event_log),
            },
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
        print(f"正式 CLI 退出码：{result.returncode}")
        if not ready_log.is_file():
            raise AssertionError(f"{arguments[0]}：CLI 子进程未加载网络防护")
        if event_log.exists():
            events = event_log.read_text(encoding="utf-8").splitlines()
            raise AssertionError(f"{arguments[0]}：CLI 尝试使用网络：{', '.join(events)}")
    changed = [path.name for path, digest in original_hashes.items() if _sha256(path) != digest]
    if changed:
        raise AssertionError(f"{arguments[0]}：CLI 修改了输入字节：{', '.join(changed)}")
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "无错误输出"
        raise RuntimeError(f"{arguments[0]} 失败（退出码 {result.returncode}）：{detail}")
    return result.stdout


def _bootstrap_cli(workspace: Path, environment: dict[str, str]) -> Path:
    source = workspace / "source"
    source.mkdir()
    for name in ("LICENSE", "README.md", "pyproject.toml"):
        shutil.copy2(ROOT / name, source / name)
    shutil.copytree(ROOT / "src", source / "src")

    virtual_environment = workspace / "venv"
    create = subprocess.run(
        [sys.executable, "-m", "venv", str(virtual_environment)],
        cwd=workspace,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    if create.returncode:
        raise RuntimeError(f"创建临时虚拟环境失败：{create.stderr.strip() or create.stdout.strip()}")

    if os.name == "nt":
        scripts_directory = virtual_environment / "Scripts"
        python = scripts_directory / "python.exe"
        executable = scripts_directory / "deep-research.exe"
    else:
        scripts_directory = virtual_environment / "bin"
        python = scripts_directory / "python"
        executable = scripts_directory / "deep-research"

    cache_directory = workspace / "pip-cache"
    cache_directory.mkdir()
    install = subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--cache-dir",
            str(cache_directory),
            ".[dev]",
        ],
        cwd=source,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
        check=False,
    )
    if install.returncode:
        detail = install.stderr.strip() or install.stdout.strip()
        raise RuntimeError(f"临时环境安装项目及开发依赖失败：{detail}")
    if not executable.is_file():
        raise RuntimeError("安装完成后没有生成 deep-research 命令")
    print("已在临时虚拟环境中安装项目及开发依赖。")
    return executable


def _find_cli() -> Path:
    executable_name = "deep-research.exe" if os.name == "nt" else "deep-research"
    adjacent = Path(sys.executable).parent / executable_name
    if adjacent.is_file():
        return adjacent
    located = shutil.which("deep-research")
    if located:
        return Path(located)
    raise RuntimeError("找不到已安装的 deep-research 命令，请使用 --bootstrap 创建临时环境。")


def _run_comparison(
    executable: Path,
    name: str,
    old_report: Path,
    new_report: Path,
    output_path: Path,
    environment: dict[str, str],
    *,
    expected: tuple[str, ...] = (),
    record_ids: tuple[str, str] | None = None,
) -> str:
    selectors = record_ids or (str(old_report), str(new_report))
    arguments = ["report-compare", *selectors]
    inputs = (old_report, new_report)
    if record_ids:
        arguments.extend(("--dir", str(old_report.parent)))
    terminal_markdown = _run_cli(
        executable, arguments, output_path.parent, environment, inputs=inputs
    )
    stdout = _run_cli(
        executable,
        [*arguments, "--output", str(output_path)],
        output_path.parent,
        environment,
        inputs=inputs,
    )
    if not output_path.is_file():
        raise AssertionError(f"{name}：CLI 没有导出 Markdown 比较结果：{output_path}")
    if f"已导出双报告比较 Markdown：{output_path}" not in stdout:
        raise AssertionError(f"{name}：CLI 未确认导出目标路径")

    markdown = output_path.read_text(encoding="utf-8")
    if not markdown.startswith("# 报告文本比较\n"):
        raise AssertionError(f"{name}：导出文件不是预期的报告比较 Markdown")
    if terminal_markdown != markdown:
        raise AssertionError(f"{name}：终端比较内容与 Markdown 导出内容不一致")
    missing = [value for value in expected if value not in markdown]
    if missing:
        raise AssertionError(f"{name}：导出内容缺少预期结果：{', '.join(missing)}")
    return markdown


def _require_change_entry(
    output: str, section: str, heading: str, *expected: str
) -> None:
    section_text = output.partition(f"\n## {section}\n")[2].split("\n## ", 1)[0]
    for entry in section_text.split("\n### ")[1:]:
        entry_heading, _, body = entry.partition("\n")
        if entry_heading == heading and all(value in body for value in expected):
            return
    raise AssertionError(f"{section}缺少条目 {heading}：{', '.join(expected)}")


def _import_record(
    executable: Path,
    source: Path,
    record_id: str,
    record_path: Path,
    conclusion: str,
    environment: dict[str, str],
) -> None:
    stdout = _run_cli(
        executable,
        ["import", str(source.parent), "--name", record_id, "--output", str(record_path)],
        record_path.parent,
        environment,
        inputs=(source,),
    )
    if f"已保存研究项目：{record_path}" not in stdout or f"已读取：{source.name}" not in stdout:
        raise AssertionError(f"CLI 未确认导入来源或保存记录：{source.name}")

    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["question"] = "社区屋顶菜园如何影响夏季灌溉用水？"
    record["conclusions"] = [conclusion]
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _compare_saved_records(
    executable: Path, workspace: Path, environment: dict[str, str]
) -> None:
    old_source = workspace / "before" / "volunteer-log.txt"
    new_source = workspace / "after" / "soil-sensors.txt"
    old_source.parent.mkdir()
    new_source.parent.mkdir()
    old_source.write_text("志愿者每周记录 6 小时维护工作。\n", encoding="utf-8")
    new_source.write_text("土壤湿度传感器每周校准。\n", encoding="utf-8")

    records = workspace / "records"
    records.mkdir()
    old_report = records / "first.json"
    new_report = records / "second.json"
    old_conclusion = "夏季灌溉用水减少 12%。"
    new_conclusion = "夏季灌溉用水减少 18%。"
    record_ids = ("garden-before", "garden-after")
    _import_record(executable, old_source, record_ids[0], old_report, old_conclusion, environment)
    _import_record(executable, new_source, record_ids[1], new_report, new_conclusion, environment)

    comparison = _run_comparison(
        executable,
        "存量记录 ID 对比",
        old_report,
        new_report,
        workspace / "存量记录比较.md",
        environment,
        expected=(f"- 对比前：`{old_report}`", f"- 对比后：`{new_report}`"),
        record_ids=record_ids,
    )
    _require_change_entry(
        comparison,
        "段落变化",
        "修改 · 研究结论",
        f"**原文**\n\n> - {old_conclusion}",
        f"**新文**\n\n> - {new_conclusion}",
    )
    _require_change_entry(
        comparison, "来源变化", f"删除 · `url:{old_source.as_uri()}`", f"> [1] {old_source.name}"
    )
    _require_change_entry(
        comparison, "来源变化", f"新增 · `url:{new_source.as_uri()}`", f"> [1] {new_source.name}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="验证已安装 CLI 的离线报告比较与输入只读性。")
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="在临时虚拟环境中安装项目及开发依赖，再运行已安装命令",
    )
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory(
        prefix="report-comparison-smoke-", dir=os.environ.get("TMPDIR")
    ) as directory:
        workspace = Path(directory).resolve()
        base_environment = _clean_environment()
        executable = _bootstrap_cli(workspace, base_environment) if arguments.bootstrap else _find_cli()
        environment = _cli_environment(workspace, base_environment)
        _compare_saved_records(executable, workspace, environment)

        old_report = workspace / "旧版脱敏报告.md"
        new_report = workspace / "新版脱敏报告.md"
        old_report.write_text(OLD_REPORT, encoding="utf-8")
        new_report.write_text(NEW_REPORT, encoding="utf-8")
        comparison = _run_comparison(
            executable,
            "正文和来源变化",
            old_report,
            new_report,
            workspace / "正文与来源比较.md",
            environment,
        )
        _require_change_entry(comparison, "章节变化", "删除 · 风险")
        _require_change_entry(comparison, "章节变化", "新增 · 维护计划")
        _require_change_entry(
            comparison,
            "段落变化",
            "修改 · 主要发现",
            "**原文**\n\n> 社区屋顶菜园让夏季灌溉用水减少 12%。[1]",
            "**新文**\n\n> 社区屋顶菜园让夏季灌溉用水减少 18%。[1]",
        )
        _require_change_entry(
            comparison,
            "来源变化",
            "新增 · `url:https://example.org/soil-sensors`",
            "> [2] 土壤湿度传感记录",
        )
        _require_change_entry(
            comparison,
            "来源变化",
            "删除 · `url:https://example.org/volunteer-log`",
            "> [2] 园艺志愿者工作日志",
        )

        identical = _run_comparison(
            executable,
            "完全相同报告",
            old_report,
            old_report,
            workspace / "完全相同报告.md",
            environment,
            expected=("未发现文本或来源变化",),
        )
        change_sections = ("\n## 章节变化\n", "\n## 段落变化\n", "\n## 来源变化\n")
        if any(section in identical for section in change_sections):
            raise AssertionError("完全相同报告仍出现章节、正文或来源变化")

        renumbered_old = workspace / "重排编号前.md"
        renumbered_new = workspace / "重排编号后.md"
        renumbered_old.write_text(RENUMBERED_OLD_REPORT, encoding="utf-8")
        renumbered_new.write_text(RENUMBERED_NEW_REPORT, encoding="utf-8")
        renumbered_comparison = _run_comparison(
            executable,
            "纯引用编号重排",
            renumbered_old,
            renumbered_new,
            workspace / "重排编号比较.md",
            environment,
            expected=(
                "正文与来源内容未变，仅引用编号变化。",
                "## 仅引用编号变化",
                "引用编号：[1] → [2]",
                "引用编号：[2] → [1]",
            ),
        )
        if any(section in renumbered_comparison for section in change_sections):
            raise AssertionError("单纯引用编号重排被误报为章节、正文或来源变化")

    print("PASS 按导入的存量记录 ID 比较，终端和 Markdown 均列出研究结论及新增、删除来源。")
    print("PASS 正文变化与章节变化均出现在报告对比输出中。")
    print("PASS 来源新增与删除均被识别并分别标记。")
    print("PASS 完全相同报告导出的 Markdown 显示未发现文本或来源变化。")
    print("PASS 单纯引用编号重排不会报告来源变化。")
    print("PASS 四组比较的终端和 Markdown 内容一致，十次 CLI 调用的输入 SHA-256 保持不变。")
    print("PASS 十次 CLI 调用均加载网络防护，没有尝试使用网络。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, AssertionError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"报告对比冒烟验证失败：{error}") from error
