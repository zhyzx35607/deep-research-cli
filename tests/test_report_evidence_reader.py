import json
from pathlib import Path

import pytest

from deep_research.report_evidence_reader import NO_SAVED_EXCERPT, load_report_evidence

ROOT = Path(__file__).resolve().parents[1]


def test_reader_uses_only_saved_source_text_and_current_project_numbers():
    reader = load_report_evidence(ROOT / "examples" / "renewables-run.json")

    first = reader.citation(1)
    assert first.source_id == "iea-renewables-2024"
    assert first.title == "Renewables 2024"
    assert first.url == "https://www.iea.org/reports/renewables-2024"
    assert first.excerpt.startswith("Global renewable capacity additions reached almost 510")
    assert first.status == "saved"

    finding = reader.finding(1)
    assert finding.source_numbers
    assert reader.evidence_for_finding(1)[0].source_id in finding.source_ids

    with pytest.raises(KeyError, match="当前项目不存在引用编号"):
        reader.citation(99)


def test_same_citation_number_is_scoped_to_each_saved_report():
    report_directory = ROOT / "examples" / "report_evidence_reader"
    first = load_report_evidence(report_directory / "报告甲.json")
    second = load_report_evidence(report_directory / "报告乙.json")

    assert first.citation(1).source_id == "demo-report-a-source"
    assert first.evidence_for_conclusion(1) == (first.citation(1),)
    assert first.citation(1).excerpt.startswith("报告甲独有的中文摘录")
    assert second.citation(1).source_id == "demo-report-b-source"
    assert second.evidence_for_conclusion(1) == (second.citation(1),)
    assert second.citation(1).url == "https://example.org/report-evidence/b"
    assert second.citation(1).excerpt == ""


def test_reader_reports_missing_saved_text_without_inventing_excerpt(tmp_path):
    project = {
        "question": "What was saved?",
        "conclusions": [
            {"text": "Only the linked source supports this.", "source_id": "linked"}
        ],
        "sources": [
            {
                "id": "linked",
                "title": "Linked source",
                "url": "https://example.org/linked",
            }
        ],
    }
    path = tmp_path / "project.json"
    path.write_text(json.dumps(project), encoding="utf-8")

    reader = load_report_evidence(path)
    source = reader.citation(1)
    assert source.excerpt == ""
    assert source.status == NO_SAVED_EXCERPT
    assert reader.conclusion(1).source_ids == ("linked",)
    assert reader.evidence_for_conclusion(1) == (source,)


def test_reader_does_not_resolve_source_ids_outside_the_current_file(tmp_path):
    path = tmp_path / "project.json"
    path.write_text(
        json.dumps(
            {
                "conclusions": [
                    {"text": "External ID must stay unresolved.", "source_ids": ["other-report"]}
                ],
                "sources": [
                    {
                        "id": "local",
                        "title": "Local source",
                        "url": "https://example.org/local",
                        "text": "Locally saved text.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    reader = load_report_evidence(path)
    assert reader.conclusion(1).source_ids == ()
    assert reader.conclusion(1).unresolved_source_ids == ("other-report",)
    assert reader.evidence_for_conclusion(1) == ()
    with pytest.raises(KeyError, match="当前项目不存在来源 ID"):
        reader.source("other-report")
