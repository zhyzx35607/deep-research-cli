"""Run an installed CLI against the saved bibliography example."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "bibliography_export"
CLI = os.environ.get("DEEP_RESEARCH_CLI") or shutil.which("deep-research")


def run(*args):
    return subprocess.run(
        [CLI, *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout


def main():
    if not CLI:
        raise SystemExit("请先安装项目，并确保 deep-research 命令位于 PATH 中。")

    run_path = EXAMPLE / "run.json"
    preview = run("bibliography", "preview", run_path)
    missing_source = next(line for line in preview.splitlines() if "source-2" in line)
    for field in ("作者", "发布日期"):
        if field not in missing_source:
            raise SystemExit(f"预览未提示 source-2 缺少{field}。")

    with tempfile.TemporaryDirectory() as temp_dir:
        output = Path(temp_dir) / "references.md"
        run(
            "bibliography",
            "export",
            run_path,
            "--format",
            "markdown",
            "--out",
            output,
            "--overrides",
            EXAMPLE / "overrides.json",
        )
        bibliography = output.read_text(encoding="utf-8")
        source_listing = Path(str(output) + ".sources.md").read_text(encoding="utf-8")

    expected_entries = {
        "河湾社区储能站首轮调度记录": ("林澄", "2025-11-16"),
        "社区储能运行记录补充说明": ("周禾", "2025-12-03"),
    }
    for title, values in expected_entries.items():
        entry = next((line for line in bibliography.splitlines() if title in line), "")
        if not entry:
            raise SystemExit(f"导出的参考文献缺少来源：{title}")
        for value in values:
            if value not in entry:
                raise SystemExit(f"来源“{title}”的引文缺少预期内容：{value}")
    for source_id in ("source-1", "source-2"):
        if source_id not in source_listing:
            raise SystemExit(f"来源映射文件缺少 {source_id}。")

    print("参考文献预览与 Markdown 导出冒烟验证通过。")


if __name__ == "__main__":
    main()
