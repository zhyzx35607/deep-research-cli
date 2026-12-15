from pathlib import Path

import pytest

from deep_research import cli, report_comparison


def _write_report(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_report_compare_command_writes_existing_comparison_markdown_offline(
    tmp_path, monkeypatch, capsys
):
    before = _write_report(
        tmp_path / "before.md",
        """# Research report

## Findings

The estimate was 20 percent.

## References

- [1] [Annual report](https://example.org/report)
""",
    )
    after = _write_report(
        tmp_path / "after.md",
        """# Research report

## Findings

The estimate was 25 percent.

## References

- [1] [Revised annual report](https://example.org/report)
""",
    )
    output = tmp_path / "results" / "comparison.md"
    calls = []
    real_compare_reports = report_comparison.compare_reports
    real_format_markdown = report_comparison.format_comparison_markdown

    def track_compare_reports(before_path, after_path):
        calls.append(("compare", before_path, after_path))
        return real_compare_reports(before_path, after_path)

    def track_format_markdown(comparison):
        calls.append(("format", comparison))
        return real_format_markdown(comparison)

    def fail_if_network_or_api_is_used(*args, **kwargs):
        raise AssertionError("report comparison should not use network or an API")

    monkeypatch.setattr(cli, "compare_reports", track_compare_reports)
    monkeypatch.setattr(cli, "format_comparison_markdown", track_format_markdown)
    monkeypatch.setattr(cli, "fetch_source", fail_if_network_or_api_is_used)
    monkeypatch.setattr(cli, "search_wikipedia", fail_if_network_or_api_is_used)
    monkeypatch.setattr(cli, "synthesize", fail_if_network_or_api_is_used)

    assert cli.main(["report-compare", str(before), str(after), "--output", str(output)]) == 0

    captured = capsys.readouterr()
    assert f"已导出双报告比较 Markdown：{output}" in captured.out
    assert captured.err == ""
    assert calls[0] == ("compare", before, after)
    assert calls[1][0] == "format"
    markdown = output.read_text(encoding="utf-8")
    assert "## 段落变化" in markdown
    assert "### 修改 · Findings" in markdown
    assert "> The estimate was 20 percent." in markdown
    assert "> The estimate was 25 percent." in markdown
    assert "比较方向：对比前（较早版本） → 对比后（较新版本）" in markdown
    assert "文本变化不自动代表事实已被修正" in markdown
    assert "## 来源变化" in markdown
    assert "url:https://example.org/report" in markdown
    assert "> [1] [Annual report](https://example.org/report)" in markdown
    assert "> [1] [Revised annual report](https://example.org/report)" in markdown


def test_report_compare_help_is_simplified_chinese(capsys):
    with pytest.raises(SystemExit) as help_exit:
        cli.main(["report-compare", "--help"])

    assert help_exit.value.code == 0
    help_text = capsys.readouterr().out
    assert "用法：" in help_text
    assert "位置参数：" in help_text
    assert "选项：" in help_text
    assert "离线对照两份报告" in help_text
    assert "--output" in help_text
    assert "options:" not in help_text

    with pytest.raises(SystemExit) as root_help_exit:
        cli.main(["--help"])

    assert root_help_exit.value.code == 0
    root_help = capsys.readouterr().out
    assert "report-compare" in root_help
    assert "compare-reports" in root_help
