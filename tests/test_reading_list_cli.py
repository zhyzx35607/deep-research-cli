import json
import os
import subprocess
import sys
from pathlib import Path

from deep_research.source_snapshots import save_snapshot

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "local_import"


def _run_cli(*args):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_reading_list_tracks_selected_sources_and_next_item_after_restart(tmp_path):
    project = tmp_path / "cooling-pilot.json"
    report = tmp_path / "cooling-pilot.md"
    _run_cli("import", EXAMPLE, "--name", "cooling-pilot", "--output", project)
    imported_sources = json.loads(project.read_text(encoding="utf-8"))["sources"]
    assert len(imported_sources) == 5
    second_id = imported_sources[1]["id"]
    snapshot = save_snapshot(project, second_id)
    original_sources = json.loads(project.read_text(encoding="utf-8"))["sources"]
    sources = original_sources[:2]
    assert original_sources[1]["snapshot"] == snapshot

    first, second = sources
    for source in sources:
        _run_cli("reading-list", "add", source["id"], "--run", project)

    _run_cli(
        "reading-list", "reorder", second["id"], "--position", "1", "--run", project
    )
    note = "先核对样本范围，再比较观测结果。"
    _run_cli("reading-list", "note", second["id"], "--note", note, "--run", project)

    queued = _run_cli("reading-list", "list", "--run", project).stdout
    assert queued.index(f"[{second['id']}]") < queued.index(f"[{first['id']}]")
    assert "（未读）" in queued and note in queued
    assert all(f"[{source['id']}]" in queued for source in sources)
    assert all(f"[{source['id']}]" not in queued for source in original_sources[2:])

    next_item = _run_cli("reading-list", "next", "--run", project).stdout
    assert f"[{second['id']}]" in next_item
    snapshot_file = project.parent / snapshot["path"]
    assert snapshot_file.is_file()
    assert f"本地快照：{snapshot['path']}" in next_item
    assert note in next_item

    _run_cli(
        "reading-list", "set", second["id"], "--status", "阅读中", "--run", project
    )
    in_progress = _run_cli(
        "reading-list", "list", "--run", project, "--status", "阅读中"
    ).stdout
    assert f"[{second['id']}]" in in_progress and note in in_progress

    _run_cli(
        "reading-list", "set", second["id"], "--status", "已读", "--run", project
    )
    read = _run_cli(
        "reading-list", "list", "--run", project, "--status", "已读"
    ).stdout
    assert f"[{second['id']}]" in read
    next_item = _run_cli("reading-list", "next", "--run", project).stdout
    assert f"[{first['id']}]" in next_item
    assert first["url"] in next_item

    sidecar = json.loads(Path(f"{project}.reading.json").read_text(encoding="utf-8"))
    assert sidecar["order"] == [second["id"], first["id"]]
    assert sidecar["statuses"][second["id"]] == "已读"
    assert sidecar["notes"][second["id"]] == note
    # Reading progress lives beside the run and keeps the original source records intact.
    assert json.loads(project.read_text(encoding="utf-8"))["sources"] == original_sources

    _run_cli("report-export", project, "--out", report)
    rendered = report.read_text(encoding="utf-8")
    assert "neighborhood-plan.md" in rendered
    assert "[1](#source-local-1)" in rendered
    assert '<a id="source-local-1"></a>' in rendered


def test_reading_list_exports_filtered_sources_as_grouped_markdown(tmp_path):
    project = tmp_path / "cooling-question.json"
    report = tmp_path / "reading-list.md"
    question = "社区降温试点采用了哪些有效策略？"
    _run_cli("import", EXAMPLE, "--name", question, "--output", project)
    sources = json.loads(project.read_text(encoding="utf-8"))["sources"]
    first, second, excluded = sources[:3]

    first_note = "核对遮阴覆盖范围。"
    second_note = "比较高温日与常规日的数据。"
    _run_cli(
        "reading-list", "add", first["id"], "--run", project,
        "--topic", "降温策略", "--priority", "高", "--note", first_note,
    )
    _run_cli(
        "reading-list", "add", second["id"], "--run", project,
        "--topic", "效果评估", "--priority", "中", "--note", second_note,
    )
    _run_cli(
        "reading-list", "add", excluded["id"], "--run", project,
        "--topic", "施工安排", "--priority", "低",
    )
    _run_cli(
        "阅读清单", "导出", "--run", project, "--out", report,
        "--topic", "降温策略", "--topic", "效果评估", "--group-by", "priority",
    )

    rendered = report.read_text(encoding="utf-8")
    assert f"研究问题：{question}" in rendered
    assert "## 高" in rendered and "## 中" in rendered
    assert f"- [{first['title']}](<{first['url']}>)" in rendered
    assert f"- [{second['title']}](<{second['url']}>)" in rendered
    assert f"优先级：高\n  - 阅读备注：{first_note}" in rendered
    assert f"优先级：中\n  - 阅读备注：{second_note}" in rendered
    assert excluded["title"] not in rendered
