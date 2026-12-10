from deep_research.resume_session.core import (
    create_session,
    load_session,
    next_question,
    record_result,
    reset_question,
    save_session,
    session_summary,
    set_question_status,
)


def test_session_state_round_trips_notes_sources_and_next_question(tmp_path):
    project_path = tmp_path / "研究项目.json"
    project = create_session("社区降温效果", ["屋顶绿化的效果如何？", "维护成本是多少？"])
    source = {
        "id": "source-1",
        "title": "试点观测",
        "url": "https://example.org/observations",
        "text": "绿化屋面的表面温度平均低于对照屋面 7.6℃。",
    }
    project["sources"] = [source]
    project = set_question_status(project, "q1", "in_progress")
    created_at = project["resume_session"]["created_at"]
    save_session(project_path, project)

    project = load_session(project_path)
    project = record_result(
        project,
        "q1",
        "观测显示绿化屋面的表面温度较低。",
        [{**source, "summary": "表面温度平均低 7.6℃。", "quote": source["text"]}],
    )
    save_session(project_path, project)

    reopened = load_session(project_path)
    summary = session_summary(reopened)
    assert summary["answered"] == 1
    assert summary["todo"] == 1
    assert summary["sources"] == 1
    assert summary["notes"] == 1
    assert reopened["resume_session"]["created_at"] == created_at
    assert next_question(reopened)["id"] == "q2"
    assert reopened["resume_session"]["notes"][0]["text"] == "观测显示绿化屋面的表面温度较低。"
    assert reopened["resume_session"]["notes"][0]["source_ids"] == ["source-1"]
    assert reopened["resume_session"]["question_tree"]["questions"][0]["evidence"][0]["source_id"] == "source-1"


def test_generated_source_id_is_saved_and_rerun_does_not_duplicate_evidence():
    project = create_session("社区降温效果", ["屋顶绿化效果如何？"])
    project = record_result(
        project,
        "q1",
        "第一次阶段性结论。",
        [{"title": "试点观测", "text": "屋顶温度降低。", "summary": "屋顶温度降低。"}],
    )
    project = reset_question(project, "q1")
    project = record_result(
        project,
        "q1",
        "复核后的阶段性结论。",
        [{"id": "source-1", "title": "试点观测", "text": "屋顶温度降低。", "summary": "复核后仍然降低。"}],
    )

    question = project["resume_session"]["question_tree"]["questions"][0]
    assert [note["source_ids"] for note in project["resume_session"]["notes"]] == [
        ["source-1"],
        ["source-1"],
    ]
    assert [evidence["source_id"] for evidence in question["evidence"]] == ["source-1"]
