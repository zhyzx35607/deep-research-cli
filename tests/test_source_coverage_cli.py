import json

import pytest

from deep_research.cli import main


def _write_sources(path):
    path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "saved-1",
                        "citation_number": 1,
                        "title": "Saved source",
                        "url": "https://example.org/1",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_report(path):
    path.write_text("Covered claim [1].\nUnknown claim [8].\n", encoding="utf-8")


def _write_claim_project(path):
    path.write_text(
        json.dumps(
            {
                "question": "Claim source coverage test",
                "conclusions": [
                    {"text": "Linked conclusion.", "source_ids": ["saved-1"]},
                    {"text": "Unlinked conclusion."},
                ],
                "sources": [
                    {
                        "id": "saved-1",
                        "title": "Saved source",
                        "url": "https://example.org/1",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_source_coverage_writes_markdown_export(tmp_path, capsys):
    report = tmp_path / "report.md"
    sources = tmp_path / "sources.json"
    output = tmp_path / "nested" / "coverage.md"
    _write_report(report)
    _write_sources(sources)

    assert main(
        [
            "source-coverage",
            str(report),
            "--sources",
            str(sources),
            "--out",
            str(output),
        ]
    ) == 0

    captured = capsys.readouterr()
    assert "已保存来源覆盖检查结果" in captured.out
    markdown = output.read_text(encoding="utf-8")
    assert "已匹配引用 1 处" in markdown
    assert "缺失引用 1 处" in markdown
    assert "来源 ID `saved-1`" in markdown
    assert "第 1 行第 15 列" in markdown
    assert "第 2 行第 15 列" in markdown
    assert "## 缺失来源的引用" in markdown


@pytest.mark.parametrize("command", ["source-coverage", "来源覆盖"])
def test_source_coverage_prints_markdown_when_no_output_path_is_given(tmp_path, capsys, command):
    report = tmp_path / "report.md"
    sources = tmp_path / "sources.json"
    _write_report(report)
    _write_sources(sources)

    assert main([command, str(report), "--sources", str(sources)]) == 0

    captured = capsys.readouterr()
    assert "# 来源覆盖检查" in captured.out
    assert "已匹配引用 1 处" in captured.out
    assert "来源 ID `saved-1`" in captured.out
    assert "第 2 行" in captured.out
    assert "未匹配到保存来源" in captured.out


@pytest.mark.parametrize("destination", ["report", "sources", "hardlink"])
def test_source_coverage_does_not_overwrite_inputs(tmp_path, capsys, destination):
    report = tmp_path / "report.md"
    sources = tmp_path / "sources.json"
    _write_report(report)
    _write_sources(sources)
    original_report = report.read_text(encoding="utf-8")
    original_sources = sources.read_text(encoding="utf-8")
    output = report if destination == "report" else sources
    if destination == "hardlink":
        output = tmp_path / "hardlink.md"
        output.hardlink_to(report)

    assert (
        main(
            [
                "source-coverage",
                str(report),
                "--sources",
                str(sources),
                "--out",
                str(output),
            ]
        )
        == 1
    )

    captured = capsys.readouterr()
    assert "不能覆盖报告或研究项目" in captured.err
    assert report.read_text(encoding="utf-8") == original_report
    assert sources.read_text(encoding="utf-8") == original_sources


@pytest.mark.parametrize("missing_input", ["report", "sources"])
def test_source_coverage_missing_input_reports_error_without_traceback(
    tmp_path, capsys, missing_input
):
    report = tmp_path / "report.md"
    sources = tmp_path / "sources.json"
    if missing_input != "report":
        _write_report(report)
    if missing_input != "sources":
        _write_sources(sources)

    assert main(["source-coverage", str(report), "--sources", str(sources)]) == 1

    captured = capsys.readouterr()
    assert "deep-research：" in captured.err
    assert str(report if missing_input == "report" else sources) in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize("command", ["claim-source-coverage", "结论来源覆盖"])
def test_claim_source_coverage_prints_markdown_from_saved_project(tmp_path, capsys, command):
    project = tmp_path / "project.json"
    _write_claim_project(project)

    assert main([command, str(project)]) == 0

    captured = capsys.readouterr()
    assert "# 结论来源覆盖" in captured.out
    assert "明确关联来源的结论 1 条" in captured.out
    assert "未关联且未声明来源 ID 的结论 1 条" in captured.out
    assert "来源 ID `saved-1`：Saved source；关联 1 条（结论 1）。" in captured.out


def test_claim_source_coverage_writes_markdown_export(tmp_path, capsys):
    project = tmp_path / "project.json"
    output = tmp_path / "nested" / "coverage.md"
    _write_claim_project(project)

    assert main(
        ["claim-source-coverage", str(project), "--out", str(output)]
    ) == 0

    captured = capsys.readouterr()
    assert "已保存结论来源覆盖检查结果" in captured.out
    markdown = output.read_text(encoding="utf-8")
    assert "# 结论来源覆盖" in markdown
    assert "未关联且未声明来源 ID 的结论 1 条" in markdown


@pytest.mark.parametrize("destination", ["project", "hardlink"])
def test_claim_source_coverage_does_not_overwrite_project(tmp_path, capsys, destination):
    project = tmp_path / "project.json"
    _write_claim_project(project)
    original_project = project.read_text(encoding="utf-8")
    output = project
    if destination == "hardlink":
        output = tmp_path / "hardlink.json"
        output.hardlink_to(project)

    assert (
        main(
            ["claim-source-coverage", str(project), "--out", str(output)]
        )
        == 1
    )

    captured = capsys.readouterr()
    assert "检查结果不能覆盖研究项目" in captured.err
    assert project.read_text(encoding="utf-8") == original_project
