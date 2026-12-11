import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*args, check=True):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_research_timeline_cli_exports_source_note_and_report_activity(tmp_path):
    project = tmp_path / "研究项目.json"
    _run_cli(
        "resume",
        "create",
        "--project",
        project,
        "--topic",
        "城市热岛缓解研究",
        "--question",
        "现有政策有哪些效果？",
    )

    saved = json.loads(project.read_text(encoding="utf-8"))
    source_url = "https://example.org/urban-cooling-report"
    saved["sources"] = [
        {"id": "source-1", "title": "城市降温评估报告", "url": source_url},
        {
            "id": "source-untrusted",
            "title": "[伪造标题](x)",
            "url": "javascript:alert(1)",
        },
    ]
    saved["resume_session"]["notes"] = [
        {
            "question_id": "q1",
            "text": "树荫覆盖率提高后，步行道午后温度下降。",
            "saved_at": "2025-04-03T10:00:00+00:00",
            "source_ids": ["source-1"],
        }
    ]
    saved["research_timeline"] = [
        {
            "occurred_at": "2025-04-01T09:00:00+00:00",
            "event_type": "来源添加",
            "summary": "添加来源：城市降温评估报告",
            "source_ids": ["source-1", "source-untrusted"],
        },
        {
            "occurred_at": "2025-04-05T11:30:00+00:00",
            "event_type": "报告生成",
            "summary": "生成阶段研究报告",
            "source_ids": ["source-1"],
            "artifact": "阶段报告.md",
        },
        {
            "occurred_at": "2025-04-10T11:30:00+00:00",
            "event_type": "报告生成",
            "summary": "生成后续报告",
            "artifact": "后续报告.md",
        },
    ]
    project.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")

    original_project = project.read_bytes()
    hard_link = tmp_path / "项目硬链接.json"
    os.link(project, hard_link)
    for colliding_output in (project, hard_link):
        collision = _run_cli(
            "research-timeline", project, "--out", colliding_output, check=False
        )
        assert collision.returncode != 0
        assert "不能覆盖研究项目文件" in collision.stderr
        assert project.read_bytes() == original_project

    exported = tmp_path / "研究时间线.md"
    _run_cli("research-timeline", project, "--out", exported)
    markdown = exported.read_text(encoding="utf-8")
    event_dates = ["2025-04-01", "2025-04-03", "2025-04-05", "2025-04-10"]
    assert [markdown.index(day) for day in event_dates] == sorted(
        markdown.index(day) for day in event_dates
    )
    for event_type in ("来源添加", "笔记更新", "报告生成"):
        assert event_type in markdown
    assert "树荫覆盖率提高后，步行道午后温度下降。" in markdown
    assert "生成阶段研究报告" in markdown and "阶段报告.md" in markdown
    assert source_url in markdown and "](" in markdown
    assert r"\[伪造标题\]\(x\)" in markdown
    assert "javascript:" not in markdown

    filtered = tmp_path / "筛选时间线.md"
    _run_cli(
        "research-timeline",
        project,
        "--from",
        "2025-04-03",
        "--to",
        "2025-04-05",
        "--out",
        filtered,
    )
    filtered_markdown = filtered.read_text(encoding="utf-8")
    assert "2025-04-03" in filtered_markdown
    assert "2025-04-05" in filtered_markdown
    assert "2025-04-01" not in filtered_markdown
    assert "2025-04-10" not in filtered_markdown
