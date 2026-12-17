import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from deep_research.run_comparison import compare_runs, format_run_comparison_markdown

ROOT = Path(__file__).resolve().parents[1]


def _write_run(tmp_path, name, run):
    path = tmp_path / name
    path.write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _run_cli(*arguments):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment.pop("OPENAI_API_KEY", None)
    return subprocess.run(
        [sys.executable, "-m", "deep_research", "run-compare", *map(str, arguments)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        timeout=30,
    )


@pytest.fixture
def run_pair():
    before = {
        "topic": "电网研究",
        "conclusions": ["先建设试点 [1]。"],
        "sources": [
            {
                "id": "stable-id",
                "title": "原始研究",
                "url": "https://example.test/original",
                "text": "试点地区需要先完成电网升级。",
            },
            {
                "id": "removed-id",
                "title": "年度简报",
                "url": "https://example.test/annual",
                "text": "上一年度的投资规模有限。",
            },
        ],
    }
    after = {
        "topic": "电网研究",
        "conclusions": ["后扩大投入 [2]。"],
        "sources": [
            {
                "id": "added-id",
                "title": "年度简报",
                "url": "https://example.test/annual",
                "text": "本年度新增了独立的投资计划。",
            },
            {
                "id": "stable-id",
                "title": "更新研究",
                "url": "https://example.test/revised",
                "text": "试点地区已经完成电网升级。",
            },
        ],
    }
    return before, after


@pytest.mark.parametrize("output_option", ["--out", "--output"])
def test_cli_exports_changed_sources_and_chapters_without_modifying_inputs(
    tmp_path, run_pair, output_option
):
    before, after = run_pair
    before_path = _write_run(tmp_path, "旧记录.json", before)
    after_path = _write_run(tmp_path, "新记录.json", after)
    original_bytes = (before_path.read_bytes(), after_path.read_bytes())
    output = tmp_path / "比较.md"

    completed = _run_cli(before_path, after_path, output_option, output)

    assert completed.returncode == 0, completed.stderr
    markdown = output.read_text(encoding="utf-8")
    assert markdown in completed.stdout
    assert "新增" in markdown
    assert "移除" in markdown
    assert "章节" in markdown
    for text in (
        "stable-id",
        "added-id",
        "removed-id",
        "原始研究",
        "更新研究",
        "先建设试点 [1]。",
        "后扩大投入 [2]。",
        "https://example.test/original",
        "https://example.test/revised",
    ):
        assert text in markdown
    assert (before_path.read_bytes(), after_path.read_bytes()) == original_bytes


def test_compare_identical_runs_is_deterministic_and_does_not_mutate_records(run_pair):
    before, _after = run_pair
    original = copy.deepcopy(before)

    comparison = compare_runs(before, copy.deepcopy(before))
    markdown = format_run_comparison_markdown(comparison)

    assert not comparison.has_changes
    assert "未发现" in markdown
    assert markdown == format_run_comparison_markdown(compare_runs(before, original))
    assert before == original


def test_same_citation_number_keeps_each_runs_original_source_context():
    before = {
        "topic": "研究结果",
        "conclusions": ["本阶段结论来自当前证据 [1]。"],
        "sources": [
            {
                "id": "earlier-study",
                "title": "前次研究",
                "url": "https://example.test/earlier",
                "text": "前次研究认为还需要扩大试验范围。",
            }
        ],
    }
    after = {
        "topic": "研究结果",
        "conclusions": ["本阶段结论来自当前证据 [1]。"],
        "sources": [
            {
                "id": "later-study",
                "title": "后次研究",
                "url": "https://example.test/later",
                "text": "后次研究认为已经具备进一步实施条件。",
            }
        ],
    }

    comparison = compare_runs(before, after)
    markdown = format_run_comparison_markdown(comparison)

    assert comparison.has_changes
    assert markdown.count("本阶段结论来自当前证据 [1]。") >= 2
    assert "前次研究" in markdown
    assert "后次研究" in markdown
    assert "https://example.test/earlier" in markdown
    assert "https://example.test/later" in markdown


def test_reordered_resume_notes_are_reported_as_a_findings_change():
    before = {
        "topic": "复核先后",
        "sources": [
            {
                "id": "source-a",
                "title": "甲来源",
                "url": "https://example.test/a",
                "text": "甲来源原文。",
            },
            {
                "id": "source-b",
                "title": "乙来源",
                "url": "https://example.test/b",
                "text": "乙来源原文。",
            },
        ],
        "resume_session": {
            "question_tree": {
                "questions": [
                    {"id": "first", "text": "首项问题"},
                    {"id": "second", "text": "次项问题"},
                ]
            },
            "notes": [
                {"question_id": "first", "text": "首项备注", "source_ids": ["source-a"]},
                {"question_id": "second", "text": "次项备注", "source_ids": ["source-b"]},
            ],
        },
    }
    after = copy.deepcopy(before)
    after["resume_session"]["notes"].reverse()

    comparison = compare_runs(before, after)

    assert any(change.section == "证据与发现" for change in comparison.section_changes)
    findings_change = next(
        change for change in comparison.section_changes if change.section == "证据与发现"
    )
    assert findings_change.before.index("首项问题") < findings_change.before.index("次项问题")
    assert findings_change.after.index("次项问题") < findings_change.after.index("首项问题")


@pytest.mark.parametrize("text_field", ["quote", "text"])
def test_cli_detects_changed_short_excerpts(tmp_path, text_field):
    source = {
        "id": "trial",
        "title": "Trial",
        "url": "https://example.test/trial",
    }
    before = {"topic": "Results", "sources": [{**source, text_field: "Trial failed."}]}
    after = {"topic": "Results", "sources": [{**source, text_field: "Trial passed."}]}
    before_path = _write_run(tmp_path, "before.json", before)
    after_path = _write_run(tmp_path, "after.json", after)

    completed = _run_cli(before_path, after_path)

    assert completed.returncode == 0, completed.stderr
    assert "Trial failed." in completed.stdout
    assert "Trial passed." in completed.stdout


def test_cli_reports_missing_input_in_chinese_without_creating_output(tmp_path):
    missing = tmp_path / "不存在.json"
    after = _write_run(tmp_path, "after.json", {"topic": "研究", "sources": []})
    output = tmp_path / "比较.md"

    completed = _run_cli(missing, after, "--out", output)

    assert completed.returncode != 0
    assert "未找到研究记录文件" in completed.stderr
    assert str(missing) in completed.stderr
    assert "Traceback" not in completed.stderr
    assert not output.exists()


@pytest.mark.parametrize("output_side", ["before", "after"])
def test_cli_refuses_to_overwrite_either_input(tmp_path, run_pair, output_side):
    before, after = run_pair
    before_path = _write_run(tmp_path, "before.json", before)
    after_path = _write_run(tmp_path, "after.json", after)
    original_bytes = (before_path.read_bytes(), after_path.read_bytes())
    output = before_path if output_side == "before" else after_path

    completed = _run_cli(before_path, after_path, "--out", output)

    assert completed.returncode != 0
    assert "不能覆盖" in completed.stderr
    assert "Traceback" not in completed.stderr
    assert (before_path.read_bytes(), after_path.read_bytes()) == original_bytes
