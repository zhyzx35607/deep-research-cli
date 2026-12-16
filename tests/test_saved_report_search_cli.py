import shlex
from pathlib import Path

import pytest

from deep_research import cli
from deep_research.saved_report_search import SavedReportMatch


def test_report_search_help_is_chinese(capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["report-search", "--help"])

    assert error.value.code == 0
    output = capsys.readouterr().out
    assert "用法：" in output
    assert "关键词" in output
    assert "--dir 报告目录" in output
    assert "在 --dir 指定的本地报告目录中搜索关键词" in output


def test_report_search_formats_each_reports_local_evidence_number(
    tmp_path, monkeypatch, capsys
):
    first_report = (tmp_path / "报告.json").resolve()
    second_report = (tmp_path / "嵌套" / "报告.json").resolve()
    matches = (
        SavedReportMatch(
            path=first_report,
            section="引用",
            number=1,
            context="报告甲中的匹配上下文。",
            title="甲来源",
        ),
        SavedReportMatch(
            path=second_report,
            section="引用",
            number=1,
            context="报告乙中的匹配上下文。",
            title="乙来源",
        ),
    )

    def fake_search(directory, keyword):
        assert directory == tmp_path / "reports"
        assert keyword == "目标词"
        return matches

    monkeypatch.setattr(
        "deep_research.saved_report_search.search_saved_reports", fake_search
    )

    assert cli.main(["report-search", "目标词", "--dir", str(tmp_path / "reports")]) == 0

    output = capsys.readouterr().out
    assert "路径：" + str(first_report) in output
    assert "路径：" + str(second_report) in output
    assert "位置：引用 [编号 1]" in output
    assert "标题：甲来源" in output
    assert "标题：乙来源" in output
    assert "报告甲中的匹配上下文。" in output
    assert "报告乙中的匹配上下文。" in output
    assert (
        f"deep-research report-evidence {shlex.quote(str(first_report))} --citation 1"
        in output
    )
    assert (
        f"deep-research report-evidence {shlex.quote(str(second_report))} --citation 1"
        in output
    )


def test_report_search_prints_message_when_there_are_no_hits(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        "deep_research.saved_report_search.search_saved_reports",
        lambda directory, keyword: (),
    )

    assert cli.main(["report-search", "不存在的词", "--dir", str(tmp_path)]) == 0

    assert capsys.readouterr().out == "未找到匹配内容。\n"


def test_report_search_forwards_requested_directory_and_keyword(
    tmp_path, monkeypatch, capsys
):
    requested_directory = tmp_path / "saved reports"
    received = []

    def fake_search(directory, keyword):
        received.append((directory, keyword))
        return ()

    monkeypatch.setattr(
        "deep_research.saved_report_search.search_saved_reports", fake_search
    )

    assert (
        cli.main(
            ["report-search", "指定关键词", "--dir", str(requested_directory)]
        )
        == 0
    )

    assert received == [(Path(requested_directory), "指定关键词")]
    capsys.readouterr()
