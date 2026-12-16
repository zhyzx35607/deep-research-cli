import os
import subprocess
import sys
from pathlib import Path

from deep_research.cli import _resume_report_paths
from deep_research.resume_session.core import (
    create_session,
    load_session,
    record_result,
    reset_question,
    save_session,
)

ROOT = Path(__file__).resolve().parents[1]


def test_resume_report_discovery_accepts_only_project_local_markdown_and_html(tmp_path):
    project_directory = tmp_path / "研究项目目录"
    project_directory.mkdir()
    project = project_directory / "研究项目.json"
    custom_report = project_directory / "reports" / "自定义报告.md"
    custom_report.parent.mkdir()
    custom_report.write_text("原报告", encoding="utf-8")
    unrelated_markdown = project_directory / "笔记.md"
    unrelated_markdown.write_text("普通笔记", encoding="utf-8")
    external_report = tmp_path / "目录外报告.md"
    external_report.write_text("目录外", encoding="utf-8")

    project_data = {
        "research_timeline": [
            {
                "event_type": "报告生成",
                "summary": "生成Markdown研究报告：自定义报告.md",
                "artifact": "reports/自定义报告.md",
            },
            {
                "event_type": "报告生成",
                "summary": "生成研究时间线",
                "artifact": "笔记.md",
            },
            {
                "event_type": "报告生成",
                "summary": "生成Markdown研究报告：目录外报告.md",
                "artifact": "../目录外报告.md",
            },
            {
                "event_type": "报告生成",
                "summary": "生成Markdown研究报告：绝对路径",
                "artifact": str(external_report),
            },
        ]
    }

    assert _resume_report_paths(project, project_data) == [custom_report.resolve()]


def _export_report(project: Path, output: Path) -> str:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "report-export",
            str(project),
            "--out",
            str(output),
        ],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return output.read_text(encoding="utf-8")


def test_report_export_to_existing_path_preserves_old_finding_and_marks_resumed_finding(
    tmp_path,
):
    source = {
        "id": "source-1",
        "title": "屋面温度观测",
        "url": "https://example.org/roof-temperature",
        "text": "绿化屋面的表面温度平均低于对照屋面 7.6℃。",
    }
    project_path = tmp_path / "研究项目.json"
    report_path = tmp_path / "研究报告.md"
    project = create_session("屋顶绿化效果", ["屋面温度有何变化？"])
    project = record_result(
        project,
        "q1",
        "初次测量发现表面温度有所下降。",
        [{**source, "quote": source["text"]}],
    )
    project["resume_session"]["notes"][0].pop("is_addition", None)
    save_session(project_path, project)

    first_report = _export_report(project_path, report_path)
    assert "初次测量发现表面温度有所下降。" in first_report
    assert "本次新增" not in first_report

    project = load_session(project_path)
    project = reset_question(project, "q1")
    project = record_result(
        project,
        "q1",
        "复核确认表面温度平均降低 7.6℃。",
        [{**source, "quote": source["text"]}],
    )
    save_session(project_path, project)

    resumed_report = _export_report(project_path, report_path)
    finding_lines = resumed_report.splitlines()

    assert any(
        "初次测量发现表面温度有所下降。" in line
        and "[1](#source-source-1)" in line
        for line in finding_lines
    )
    assert any(
        "复核确认表面温度平均降低 7.6℃。" in line
        and "[1](#source-source-1)" in line
        for line in finding_lines
    )
    resumed_line = next(
        line
        for line in finding_lines
        if "复核确认表面温度平均降低 7.6℃。" in line
    )
    assert "本次新增" in resumed_line
    assert "本次新增" not in next(
        line for line in finding_lines if "初次测量发现表面温度有所下降。" in line
    )
