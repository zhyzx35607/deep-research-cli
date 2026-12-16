from pathlib import Path

import pytest

from deep_research import cli

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"


def test_report_evidence_help_is_chinese(capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["report-evidence", "--help"])

    assert error.value.code == 0
    output = capsys.readouterr().out
    assert "用法：" in output
    assert "--citation" in output
    assert "--conclusion" in output
    assert "--finding" in output
    assert "不会联网、调用模型或生成新内容" in output


def test_report_evidence_lists_saved_items(capsys):
    assert cli.main(["report-evidence", str(PROJECT)]) == 0

    output = capsys.readouterr().out
    assert "结论" in output
    assert "发现" in output
    assert "引用" in output
    assert "Renewables 2024" in output
    assert "来源 ID：iea-renewables-2024" in output


def test_report_evidence_citation_shows_saved_source_details(capsys):
    assert cli.main(["report-evidence", str(PROJECT), "--citation", "1"]) == 0

    output = capsys.readouterr().out
    assert "引用 [1]" in output
    assert "标题：Renewables 2024" in output
    assert "来源 ID：iea-renewables-2024" in output
    assert "URL：https://www.iea.org/reports/renewables-2024" in output
    assert "原文：" in output
    assert "Global renewable capacity additions reached almost 510" in output


def test_report_evidence_missing_excerpt_uses_exact_message(tmp_path, capsys):
    project = tmp_path / "run.json"
    project.write_text(
        '{"question":"测试","conclusions":[{"text":"结论","source_id":"s1"}],'
        '"sources":[{"id":"s1","title":"来源一","url":"https://example.com"}]}',
        encoding="utf-8",
    )

    assert cli.main(["report-evidence", str(project), "--citation", "1"]) == 0

    output = capsys.readouterr().out
    assert "未保存原文，仅可查看来源链接" in output


def test_report_evidence_conclusion_shows_linked_evidence_without_network(
    tmp_path, monkeypatch, capsys
):
    def fail(*args, **kwargs):
        raise AssertionError("report-evidence 不得联网或调用模型")

    monkeypatch.setattr(cli, "fetch_source", fail)
    monkeypatch.setattr(cli, "search_wikipedia", fail)
    monkeypatch.setattr(cli, "synthesize", fail)

    project = tmp_path / "run.json"
    project.write_text(
        '{"question":"测试","conclusions":[{"text":"本地结论","source_id":"s1"}],'
        '"sources":[{"id":"s1","title":"本地来源","url":"https://example.com",'
        '"text":"保存的原始证据。"}]}',
        encoding="utf-8",
    )

    assert cli.main(["report-evidence", str(project), "--conclusion", "1"]) == 0

    output = capsys.readouterr().out
    assert "结论 [1]" in output
    assert "关联引用：" in output
    assert "标题：" in output
    assert "来源 ID：" in output
    assert "URL：" in output
    assert "原文：" in output
