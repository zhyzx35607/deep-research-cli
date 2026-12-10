import json
import os
import subprocess
import sys
from pathlib import Path

from deep_research.source_snapshots import save_snapshot

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*args):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_source_timeline_edits_sorts_exports_and_opens_saved_snapshot(tmp_path):
    source_dir = tmp_path / "政策来源"
    source_dir.mkdir()
    source_content = {
        "01_立项.html": ("立项公告", "市议会通过试点立项。"),
        "02_政策发布.html": ("政策发布", "新政策正式发布并开始实施。"),
        "03_施工启动.html": ("施工启动", "施工团队开始改造现场。"),
        "04_项目评估.html": ("项目评估", "项目评估报告公布运行结果。"),
    }
    for filename, (title, paragraph) in source_content.items():
        (source_dir / filename).write_text(
            f"<html><head><title>{title}</title></head><body><article>{paragraph}</article></body></html>",
            encoding="utf-8",
        )

    project = tmp_path / "政策演进.json"
    timeline_markdown = tmp_path / "政策时间线.md"
    _run_cli("import", source_dir, "--name", "社区政策演进", "--output", project)
    save_snapshot(project, "local-2")

    annotations = [
        ("local-1", "2024-04-20", "市议会批准试点立项"),
        ("local-2", "2022-11-03", "主管部门公布新政策"),
        ("local-3", "2025-01-15", "施工正式启动"),
        ("local-4", "2023-07-09", "首轮项目评估完成"),
    ]
    for source_id, event_date, note in annotations:
        _run_cli(
            "source-timeline",
            "set",
            project,
            source_id,
            "--date",
            event_date,
            "--note",
            note,
        )

    _run_cli(
        "source-timeline",
        "set",
        project,
        "local-2",
        "--date",
        "2022-11-03",
        "--note",
        "修订后的政策发布时间",
    )

    _run_cli("source-timeline", "show", project, "--out", timeline_markdown)
    rendered = timeline_markdown.read_text(encoding="utf-8")
    dates = ["2022-11-03", "2023-07-09", "2024-04-20", "2025-01-15"]
    assert [rendered.index(event_date) for event_date in dates] == sorted(
        rendered.index(event_date) for event_date in dates
    )
    for source_id, _, note in annotations:
        assert f"来源 ID：{source_id}" in rendered
        if source_id != "local-2":
            assert note in rendered
    assert "修订后的政策发布时间" in rendered
    assert "主管部门公布新政策" not in rendered

    saved_project = json.loads(project.read_text(encoding="utf-8"))
    for source in saved_project["sources"]:
        assert f"](<{source['url']}>)" in rendered

    opened_snapshot = _run_cli(
        "source-timeline", "open", project, "local-2", "--snapshot"
    ).stdout
    assert opened_snapshot.startswith("# 02_政策发布.html — 政策发布\n")
    assert "原始链接：<file://" in opened_snapshot
    assert "政策发布" in opened_snapshot
    assert "新政策正式发布并开始实施。" in opened_snapshot
