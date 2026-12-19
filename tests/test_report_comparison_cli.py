import json
from pathlib import Path

import pytest

from deep_research import cli, report_comparison


def _write_report(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _write_saved_report(
    path: Path,
    *,
    run_id: str,
    conclusion: str = "储能系统缩短了峰值需求时段。",
    source_url: str = "https://example.org/storage",
    created_at: str = "2026-01-01T00:00:00Z",
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "run_id": run_id,
                "topic": "电网储能研究",
                "created_at": created_at,
                "conclusions": [conclusion],
                "sources": [
                    {
                        "id": "storage-report",
                        "title": "储能评估报告",
                        "url": source_url,
                        "text": "储能系统缩短了峰值需求时段。",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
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
    assert "正文位置：对比前第5行；对比后第5行" in markdown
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


def test_report_compare_saved_run_ids_ignores_only_project_id_metadata(
    tmp_path, capsys
):
    report_directory = tmp_path / "saved reports"
    before = _write_saved_report(
        report_directory / "first.json",
        run_id="run-before",
        created_at="2026-01-01T00:00:00Z",
    )
    after = _write_saved_report(
        report_directory / "nested" / "second.json",
        run_id="run-after",
        created_at="2026-12-01T00:00:00Z",
    )
    before_bytes, after_bytes = before.read_bytes(), after.read_bytes()
    output = tmp_path / "same-content.md"

    assert (
        cli.main(
            [
                "report-compare",
                "run-before",
                "run-after",
                "--dir",
                str(report_directory),
                "--out",
                str(output),
            ]
        )
        == 0
    )

    assert f"已导出双报告比较 Markdown：{output}" in capsys.readouterr().out
    markdown = output.read_text(encoding="utf-8")
    assert "未发现文本或来源变化。" in markdown
    assert "## 段落变化" not in markdown
    assert "## 来源变化" not in markdown
    assert "## 共同段落" in markdown
    assert before.read_bytes() == before_bytes
    assert after.read_bytes() == after_bytes


def test_report_compare_saved_run_ids_reports_visible_content_and_source_changes(
    tmp_path, capsys
):
    report_directory = tmp_path / "reports"
    _write_saved_report(report_directory / "first.json", run_id="run-before")
    _write_saved_report(
        report_directory / "second.json",
        run_id="run-after",
        conclusion="储能系统延长了峰值需求时段。",
        source_url="https://example.org/revised-storage",
    )
    output = tmp_path / "changes.md"

    assert (
        cli.main(
            [
                "compare-reports",
                "run-before",
                "run-after",
                "--dir",
                str(report_directory),
                "--output",
                str(output),
            ]
        )
        == 0
    )

    capsys.readouterr()
    markdown = output.read_text(encoding="utf-8")
    assert "### 修改 · 研究结论" in markdown
    assert "> - 储能系统缩短了峰值需求时段。" in markdown
    assert "> - 储能系统延长了峰值需求时段。" in markdown
    assert "url:https://example.org/storage" in markdown
    assert "url:https://example.org/revised-storage" in markdown


@pytest.mark.parametrize(
    ("selectors", "records", "message"),
    (
        (("missing", "run-after"), ("run-before", "run-after"), "未找到研究记录：missing"),
        (
            ("run-before", "run-after"),
            ("run-before", "run-before", "run-after"),
            "研究记录 ID 不唯一，请使用 JSON 文件路径：run-before",
        ),
    ),
)
def test_report_compare_saved_run_ids_reports_selection_errors_in_chinese(
    tmp_path, capsys, selectors, records, message
):
    report_directory = tmp_path / "reports"
    for index, run_id in enumerate(records):
        _write_saved_report(report_directory / f"record-{index}.json", run_id=run_id)

    assert (
        cli.main(
            [
                "report-compare",
                *selectors,
                "--dir",
                str(report_directory),
            ]
        )
        == 1
    )

    assert message in capsys.readouterr().err


def test_report_compare_saved_run_id_rejects_output_symlink_to_input(tmp_path, capsys):
    report_directory = tmp_path / "reports"
    before = _write_saved_report(report_directory / "first.json", run_id="run-before")
    _write_saved_report(report_directory / "second.json", run_id="run-after")
    output_alias = tmp_path / "first-alias.json"
    output_alias.symlink_to(before)
    before_bytes = before.read_bytes()

    assert (
        cli.main(
            [
                "report-compare",
                "run-before",
                "run-after",
                "--dir",
                str(report_directory),
                "--out",
                str(output_alias),
            ]
        )
        == 1
    )

    assert "输出路径不能覆盖任一输入报告" in capsys.readouterr().err
    assert before.read_bytes() == before_bytes


@pytest.mark.parametrize("output_option", ("--output", "--out", None))
def test_compare_reports_alias_compares_markdown_files_without_changing_inputs(
    tmp_path, capsys, output_option
):
    before = _write_report(
        tmp_path / "旧版.md",
        """# 社区图书馆报告

## 发现

初稿估计每周志愿者维护 6 小时。[1]

## 参考文献

[1] 初稿维护日志 (https://example.org/old-maintenance)
""",
    )
    after = _write_report(
        tmp_path / "新版.md",
        """# 社区图书馆报告

## 发现

复核估计每周志愿者维护 4 小时。[1]

## 参考文献

[1] 新版维护日志 (https://example.org/new-maintenance)
""",
    )
    original_bytes = {path: path.read_bytes() for path in (before, after)}
    output = tmp_path / "比较结果" / "变化.md"
    command = ["compare-reports", str(before), str(after)]
    if output_option is not None:
        command.extend((output_option, str(output)))

    assert cli.main(command) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    if output_option is None:
        markdown = captured.out
        assert not output.parent.exists()
    else:
        assert captured.out == f"已导出双报告比较 Markdown：{output}\n"
        markdown = output.read_text(encoding="utf-8")
    assert markdown.startswith("# 报告文本比较\n")
    assert markdown.endswith("\n")
    assert "### 修改 · 发现" in markdown
    assert "> 初稿估计每周志愿者维护 6 小时。[1]" in markdown
    assert "> 复核估计每周志愿者维护 4 小时。[1]" in markdown
    assert "### 删除 · `url:https://example.org/old-maintenance`" in markdown
    assert "### 新增 · `url:https://example.org/new-maintenance`" in markdown
    assert {path: path.read_bytes() for path in original_bytes} == original_bytes


@pytest.mark.parametrize("protected_name", ("before.md", "after.md"))
@pytest.mark.parametrize("output_kind", ("direct", "symlink", "hardlink"))
def test_compare_reports_alias_rejects_output_aliases_to_either_input(
    tmp_path, capsys, protected_name, output_kind
):
    before = _write_report(tmp_path / "before.md", "# 报告\n\n旧版内容。\n")
    after = _write_report(tmp_path / "after.md", "# 报告\n\n新版内容。\n")
    original_bytes = {path: path.read_bytes() for path in (before, after)}
    protected_report = tmp_path / protected_name
    output = tmp_path / "output-alias.md"
    if output_kind == "direct":
        output = protected_report
    elif output_kind == "symlink":
        output.symlink_to(protected_report)
    else:
        output.hardlink_to(protected_report)

    assert (
        cli.main(
            ["compare-reports", str(before), str(after), "--output", str(output)]
        )
        == 1
    )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Markdown 输出路径不能覆盖任一输入报告" in captured.err
    assert {path: path.read_bytes() for path in original_bytes} == original_bytes
