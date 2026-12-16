import csv
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*args: str | Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if part
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
    )


def _write_project(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "question": "测试问题",
                "conclusions": [{"text": "本地结论", "source_id": "source-1"}],
                "sources": [
                    {
                        "id": "source-1",
                        "title": "本地来源",
                        "url": "https://example.org/source-1",
                        "text": "保存的原始摘录。",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_default_markdown_and_alias_csv_export(tmp_path: Path):
    project = tmp_path / "报告.json"
    _write_project(project)

    default_result = _run_cli("evidence-export", project)
    markdown_path = tmp_path / "报告.evidence.md"
    markdown = markdown_path.read_text(encoding="utf-8")
    assert f"已导出Markdown证据清单：{markdown_path}（1 条）" in default_result.stdout
    assert "E001" in markdown
    assert "本地结论" in markdown
    assert "保存的原始摘录。" in markdown

    csv_path = tmp_path / "filtered.csv"
    _run_cli(
        "report-evidence-export",
        project,
        "--format",
        "csv",
        "--section",
        "结论",
        "--status",
        "已保存",
        "--out",
        csv_path,
    )
    with csv_path.open(encoding="utf-8", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))
    assert len(rows) == 1
    assert rows[0]["证据编号"] == "E001"
    assert rows[0]["结论关联"] == "本地结论"


def test_export_cannot_overwrite_hard_link_to_project(tmp_path: Path):
    project = tmp_path / "报告.json"
    _write_project(project)
    original = project.read_bytes()
    hard_link = tmp_path / "项目硬链接.json"
    hard_link.hardlink_to(project)

    result = _run_cli("evidence-export", project, "--out", hard_link, check=False)

    assert result.returncode == 1
    assert "不能覆盖研究项目文件" in result.stderr
    assert project.read_bytes() == original
