from deep_research.report_export.core import compose_report
from deep_research.report_export.render import render_markdown
from deep_research.resume_session.core import create_session, record_result, reset_question


def test_report_export_includes_all_question_notes_with_linked_evidence_and_addition_marker():
    source_one = {
        "id": "source-1",
        "title": "屋面观测",
        "url": "https://example.org/roof",
        "text": "绿化屋面的表面温度平均低于对照屋面 7.6℃。",
    }
    source_two = {
        "id": "source-2",
        "title": "维护记录",
        "url": "https://example.org/maintenance",
        "text": "年度维护费用为每平方米 12 元。",
    }
    project = create_session("屋顶绿化效果", ["温度效果如何？", "维护成本是多少？"])
    project = record_result(
        project,
        "q1",
        "旧的阶段性结论。",
        [{**source_one, "quote": source_one["text"]}],
    )
    project = record_result(
        project,
        "q2",
        "维护记录显示每平方米每年 12 元。",
        [{**source_two, "quote": source_two["text"]}],
    )
    project["resume_session"]["notes"][0].pop("is_addition", None)
    project["resume_session"]["notes"][1].pop("is_addition", None)
    project = reset_question(project, "q1")
    project = record_result(
        project,
        "q1",
        "复核后确认表面温度平均低 7.6℃。",
        [{**source_one, "quote": source_one["text"]}],
    )
    project["resume_session"]["notes"][-1]["source_ids"].append("missing-source")

    report = compose_report(project)
    exported = render_markdown(report)
    resumed_findings = [
        finding for finding in report.findings if "温度效果如何？" in finding.text or "维护成本是多少？" in finding.text
    ]

    assert len(resumed_findings) == 3
    assert "温度效果如何？：旧的阶段性结论。" in exported
    assert "温度效果如何？：复核后确认表面温度平均低 7.6℃。" in exported
    assert "维护成本是多少？：维护记录显示每平方米每年 12 元。" in exported
    assert all("missing-source" not in finding.source_ids for finding in resumed_findings)
    assert {source_id for finding in resumed_findings for source_id in finding.source_ids} == {
        "source-1",
        "source-2",
    }
    finding_lines = exported.splitlines()
    historical_line = next(line for line in finding_lines if "旧的阶段性结论" in line)
    resumed_line = next(line for line in finding_lines if "复核后确认表面温度平均低 7.6℃。" in line)
    maintenance_line = next(line for line in finding_lines if "维护记录显示每平方米每年 12 元。" in line)
    assert "[1](#source-source-1)" in historical_line
    assert "本次新增" not in historical_line
    assert "[1](#source-source-1)" in resumed_line
    assert "本次新增" in resumed_line
    assert "[2](#source-source-2)" in maintenance_line
    assert source_one["text"] in exported
    assert source_two["text"] in exported
