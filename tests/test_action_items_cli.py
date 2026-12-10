import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from deep_research.resume_session import create_session, record_result

ROOT = Path(__file__).resolve().parents[1]
SAVED_RUN = ROOT / "examples" / "saved-run.json"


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


def test_action_items_keep_citations_and_progress_after_cli_restart(tmp_path):
    project = tmp_path / "saved-run.json"
    shutil.copyfile(SAVED_RUN, project)
    saved = json.loads(project.read_text(encoding="utf-8"))
    source = next(source for source in saved["sources"] if source["id"] == "src-001")
    note_source = next(source for source in saved["sources"] if source["id"] == "src-002")
    note = "复核检索增强生成实验的数据集和评测设置。"
    session = create_session("检索增强生成方案评估", ["复核代表性研究的实验设置"])
    saved.update(session)
    saved["sources"] = json.loads(project.read_text(encoding="utf-8"))["sources"]
    question_id = saved["resume_session"]["question_tree"]["questions"][0]["id"]
    saved = record_result(saved, question_id, note, [note_source])
    project.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    conclusion = "注意力机制可以并行处理序列中的不同位置。"
    title = "核对并行处理对项目方案的影响"
    note_title = "复核检索增强生成的实验设置"

    _run_cli(
        "actions", "add", project, title,
        "--conclusion", conclusion,
        "--source", source["id"],
        "--priority", "高",
        "--assignee", "研究组",
        "--due-date", "2027-03-01",
    )
    _run_cli("actions", "add", project, note_title, "--from-note", "note-1")
    saved = json.loads(project.read_text(encoding="utf-8"))
    item = next(item for item in saved["action_items"] if item["title"] == title)
    item_id = item["id"]
    assert item["title"] == title
    assert item["conclusion"] == conclusion
    assert item["source_ids"] == [source["id"]]
    assert item["status"] == "open"
    assert item["priority"] == "high"
    assert item["assignee"] == "研究组"
    assert item["due_date"] == "2027-03-01"
    note_item = next(item for item in saved["action_items"] if item["title"] == note_title)
    assert note_item["conclusion"] == note
    assert note_item["source_ids"] == [note_source["id"]]

    _run_cli(
        "actions", "edit", project, item_id,
        "--assignee", "项目负责人",
        "--due-date", "2027-03-15",
    )
    todo = _run_cli("actions", "list", project, "--status", "待办").stdout
    assert title in todo and source["id"] in todo
    assert note_title in todo and note_source["id"] in todo
    _run_cli("actions", "done", project, item_id)
    completed = _run_cli("actions", "list", project, "--status", "已完成").stdout
    remaining = _run_cli("actions", "list", project, "--status", "待办").stdout
    assert title in completed and source["id"] in completed
    assert title not in remaining and note_title in remaining

    saved = json.loads(project.read_text(encoding="utf-8"))
    item = saved["action_items"][0]
    assert item["status"] == "done"
    assert item["assignee"] == "项目负责人"
    assert item["due_date"] == "2027-03-15"

    markdown_path = tmp_path / "行动清单.md"
    _run_cli(
        "actions", "export", project,
        "--status", "已完成", "--out", markdown_path,
    )
    markdown = markdown_path.read_text(encoding="utf-8")
    assert title in markdown and conclusion in markdown
    assert "项目负责人" in markdown and "2027-03-15" in markdown
    assert f"#source-{source['id']}" in markdown
    assert source["url"] in markdown
