import pytest

from deep_research import cli


def test_report_matrix_command_writes_markdown_table_from_real_reports(tmp_path, capsys):
    first_report = tmp_path / "储能报告.md"
    first_report.write_text(
        "# 储能评估\n\n## 主要发现\n\n- 储能降低了峰值需求。\n",
        encoding="utf-8",
    )
    second_report = tmp_path / "风电报告.md"
    second_report.write_text(
        "# 风电评估\n\n## 主要发现\n\n- 风电提高了可再生能源供给。\n",
        encoding="utf-8",
    )
    output = tmp_path / "results" / "matrix.md"

    assert (
        cli.main(
            [
                "report-matrix",
                str(first_report),
                str(second_report),
                "--out",
                str(output),
            ]
        )
        == 0
    )

    markdown = output.read_text(encoding="utf-8")
    assert "|" in markdown
    assert "---" in markdown
    assert "储能" in markdown
    assert "风电" in markdown
    assert f"已生成报告矩阵：{output}" in capsys.readouterr().out


def test_report_matrix_help_is_registered_in_simplified_chinese(capsys):
    with pytest.raises(SystemExit) as command_help:
        cli.main(["report-matrix", "--help"])

    assert command_help.value.code == 0
    help_text = capsys.readouterr().out
    assert "用法：" in help_text
    assert "位置参数：" in help_text
    assert "选项：" in help_text
    assert "报告矩阵" in help_text
    assert "报告.md" in help_text
    assert "输出.md" in help_text

    with pytest.raises(SystemExit) as root_help:
        cli.main(["--help"])

    assert root_help.value.code == 0
    assert "report-matrix" in capsys.readouterr().out


def test_report_matrix_read_and_write_errors_use_main_error_handling(tmp_path, capsys):
    missing_report = tmp_path / "missing.md"
    output = tmp_path / "matrix.md"

    assert cli.main(["report-matrix", str(missing_report), "--out", str(output)]) == 1
    assert "deep-research：" in capsys.readouterr().err

    report = tmp_path / "report.md"
    report.write_text("# 本地报告\n\n## 发现\n\n- 结论。\n", encoding="utf-8")
    blocked_parent = tmp_path / "not-a-directory"
    blocked_parent.write_text("x", encoding="utf-8")

    assert (
        cli.main(
            [
                "report-matrix",
                str(report),
                "--out",
                str(blocked_parent / "matrix.md"),
            ]
        )
        == 1
    )
    assert "deep-research：" in capsys.readouterr().err


def test_report_matrix_does_not_overwrite_an_input_report(tmp_path, capsys):
    report = tmp_path / "report.md"
    original = "# 本地报告\n\n## 发现\n\n- 结论。\n"
    report.write_text(original, encoding="utf-8")

    assert cli.main(["report-matrix", str(report), "--out", str(report)]) == 1

    assert report.read_text(encoding="utf-8") == original
    assert "deep-research：" in capsys.readouterr().err
