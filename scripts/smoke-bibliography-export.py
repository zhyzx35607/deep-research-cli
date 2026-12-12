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
    missing_source = next(line for line in preview.splitlines() if "epa-heat-islands" in line)
    for field in ("作者", "发布日期", "访问日期"):
        if field not in missing_source:
            raise SystemExit(f"预览未提示 epa-heat-islands 缺少{field}。")

    with tempfile.TemporaryDirectory() as temp_dir:
        outputs = {
            "markdown": Path(temp_dir) / "references.md",
            "bibtex": Path(temp_dir) / "references.bib",
        }
        for export_format, output in outputs.items():
            run(
                "bibliography",
                "export",
                run_path,
                "--format",
                export_format,
                "--out",
                output,
                "--overrides",
                EXAMPLE / "overrides.json",
            )
        markdown = outputs["markdown"].read_text(encoding="utf-8")
        bibtex = outputs["bibtex"].read_text(encoding="utf-8")
        source_listing = Path(str(outputs["markdown"]) + ".sources.md").read_text(
            encoding="utf-8"
        )

    expected_entries = {
        "Heat Island Reduction Solutions": ("US EPA", "2014-06-17"),
        "社区降温调研记录": ("研究小组", "2026-11-18"),
    }
    for title, values in expected_entries.items():
        markdown_entry = next((line for line in markdown.splitlines() if title in line), "")
        bibtex_entry = next(
            (block for block in bibtex.split("\n\n") if title in block), ""
        )
        if not markdown_entry or not bibtex_entry:
            raise SystemExit(f"导出的参考文献缺少来源：{title}")
        for value in values:
            if value not in markdown_entry or value not in bibtex_entry:
                raise SystemExit(f"来源“{title}”的引文缺少预期内容：{value}")
    for source_id in ("epa-heat-islands", "local-cooling-notes"):
        if source_id not in source_listing:
            raise SystemExit(f"来源映射文件缺少 {source_id}。")

    print("参考文献预览、Markdown 与 BibTeX 导出冒烟验证通过。")


if __name__ == "__main__":
    main()
