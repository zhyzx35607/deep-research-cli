import json
from pathlib import Path

import pytest

from deep_research.saved_report_search import SavedReportMatch, search_saved_reports


def _write_report(path: Path, *, conclusion: str = "", excerpt: str = "", title: str = "来源") -> None:
    project = {
        "conclusions": [{"text": conclusion}] if conclusion else [],
        "sources": [
            {
                "id": "source-1",
                "title": title,
                "url": "https://example.org/source",
                "text": excerpt,
            }
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")


def test_search_matches_chinese_conclusions_findings_and_saved_citations(tmp_path):
    path = tmp_path / "reports" / "nested" / "报告.json"
    _write_report(
        path,
        conclusion="结论记录了蓝色遮阳棚带来的变化。",
        excerpt="现场摘录：蓝色遮阳棚下较为凉爽。",
        title="中文观察记录",
    )
    before = path.read_bytes()

    matches = search_saved_reports(path.parents[1], "蓝色遮阳棚")

    assert matches == (
        SavedReportMatch(
            path=path.resolve(),
            section="结论",
            number=1,
            context="结论记录了蓝色遮阳棚带来的变化。",
        ),
        SavedReportMatch(
            path=path.resolve(),
            section="发现",
            number=1,
            context="现场摘录：蓝色遮阳棚下较为凉爽。",
        ),
        SavedReportMatch(
            path=path.resolve(),
            section="引用",
            number=1,
            context="现场摘录：蓝色遮阳棚下较为凉爽。",
            title="中文观察记录",
        ),
    )
    assert path.read_bytes() == before


def test_citation_number_one_is_scoped_to_each_report_path_and_title(tmp_path):
    first = tmp_path / "reports" / "报告甲.json"
    second = tmp_path / "reports" / "nested" / "报告甲.json"
    _write_report(first, excerpt="报告甲的本地摘录包含目标词。", title="甲来源")
    _write_report(second, excerpt="报告乙的本地摘录包含目标词。", title="乙来源")

    citations = [
        match
        for match in search_saved_reports(tmp_path / "reports", "目标词")
        if match.section == "引用"
    ]

    citations_by_title = {match.title: match for match in citations}
    assert set(citations_by_title) == {"甲来源", "乙来源"}
    assert (citations_by_title["甲来源"].path, citations_by_title["甲来源"].number) == (
        first.resolve(),
        1,
    )
    assert (citations_by_title["乙来源"].path, citations_by_title["乙来源"].number) == (
        second.resolve(),
        1,
    )
    assert "报告甲" in citations_by_title["甲来源"].context
    assert "报告乙" in citations_by_title["乙来源"].context


def test_search_returns_empty_tuple_when_no_saved_text_matches(tmp_path):
    _write_report(
        tmp_path / "reports" / "report.json",
        conclusion="这里没有搜索目标。",
        excerpt="已保存的中文原文。",
    )

    assert search_saved_reports(tmp_path / "reports", "不存在的词") == ()


def test_search_excludes_files_outside_the_requested_directory(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    _write_report(
        tmp_path / "outside.json",
        conclusion="目录外的唯一搜索词。",
    )

    assert search_saved_reports(reports, "唯一搜索词") == ()


def test_search_validates_keyword_and_directory_in_chinese(tmp_path):
    with pytest.raises(ValueError, match="搜索词不能为空"):
        search_saved_reports(tmp_path, "   ")

    with pytest.raises(ValueError, match="报告目录不存在"):
        search_saved_reports(tmp_path / "missing", "关键词")
