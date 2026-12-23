import json
import shlex
from pathlib import Path

import pytest

from deep_research import cli
from deep_research.saved_report_search import SavedReportMatch


@pytest.fixture
def saved_report(tmp_path):
    path = tmp_path / "saved reports" / "研究.json"
    path.parent.mkdir()
    path.write_text(
        json.dumps(
            {
                "run_id": "run-local-001",
                "question": "城市降温研究",
                "conclusions": [
                    {"text": "显式关联片段只使用第二来源。", "source_ids": ["second"]},
                    {"text": "未引用结论片段不应借用其他证据。"},
                ],
                "sources": [
                    {
                        "id": "first",
                        "title": "无关来源",
                        "url": "https://example.org/first",
                        "text": "无关的已保存原文。",
                    },
                    {
                        "id": "second",
                        "title": "现场记录来源",
                        "url": "https://example.org/second",
                        "text": "局部证据原句保留了原始标点。",
                    },
                ],
                "resume_session": {
                    "question_tree": {"questions": [{"id": "question-1", "text": "观察"}]},
                    "notes": [
                        {"question_id": "question-1", "text": "未引用发现片段仍可检索。"}
                    ],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def markdown_reports_with_local_sources(tmp_path):
    reports_directory = tmp_path / "reports"
    reports = []
    for label, slug in (("甲", "first"), ("乙", "second")):
        report = reports_directory / label / "同名报告.md"
        report.parent.mkdir(parents=True)
        source_title = f"{label}独立来源"
        source_url = f"https://example.org/{slug}"
        report.write_text(
            "# 相同研究标题\n\n"
            "## 相同章节\n\n"
            f"跨报告目标：{label}的观察。[1](#source-shared)\n\n"
            "无引文目标：仅为本地说明。\n\n"
            "失效引文目标：无法定位。[9](#source-missing)\n\n"
            "## 参考文献\n\n"
            '<a id="source-shared"></a>\n'
            f"[1]. [{source_title}](<{source_url}>)\n"
            '<a id="source-decoy"></a>\n'
            "[2]. [诱饵来源](<https://example.org/decoy>)\n",
            encoding="utf-8",
        )
        reports.append((report, source_title, source_url))
    return reports_directory, tuple(reports)


def test_report_search_help_is_chinese(capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["report-search", "--help"])

    assert error.value.code == 0
    output = capsys.readouterr().out
    assert "用法：" in output
    assert "关键词" in output
    assert "--dir 报告目录" in output
    assert "--run 记录ID或报告路径" in output
    assert "JSON/Markdown 路径" in output
    assert "--limit 条数" in output
    assert "--context 行数" in output
    assert "--out Markdown路径" in output
    assert "在 --dir 指定的本地报告目录中搜索关键词" in output


def test_report_search_formats_each_reports_local_evidence_number(
    tmp_path, monkeypatch, capsys
):
    reports_directory = tmp_path / "reports"
    (reports_directory / "嵌套").mkdir(parents=True)
    first_report = (reports_directory / "报告.json").resolve()
    second_report = (reports_directory / "嵌套" / "报告.json").resolve()
    matches = (
        SavedReportMatch(
            path=first_report,
            section="引用",
            number=1,
            context="报告甲中的匹配上下文。",
            title="甲来源",
            run_id="run-a",
            report_title="甲研究",
            line_number=12,
        ),
        SavedReportMatch(
            path=second_report,
            section="引用",
            number=1,
            context="报告乙中的匹配上下文。",
            title="乙来源",
            run_id="run-b",
            report_title="乙研究",
            line_number=27,
        ),
    )

    def fake_search(directory, keyword):
        assert directory == reports_directory
        assert keyword == "目标词"
        return matches

    monkeypatch.setattr(
        "deep_research.saved_report_search.search_saved_reports", fake_search
    )

    assert cli.main(["report-search", "目标词", "--dir", str(reports_directory)]) == 0

    output = capsys.readouterr().out
    assert "路径：" + str(first_report) in output
    assert "路径：" + str(second_report) in output
    assert "相对路径：报告.json\n" in output
    assert "相对路径：嵌套/报告.json\n" in output
    assert "行号：12\n" in output
    assert "行号：27\n" in output
    assert "研究标题：甲研究" in output
    assert "研究标题：乙研究" in output
    assert "记录ID：run-a" in output
    assert "记录ID：run-b" in output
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
    monkeypatch.setattr(
        "deep_research.saved_report_search.load_saved_reports",
        lambda directory, run=None: (object(),),
    )

    assert cli.main(["report-search", "不存在的词", "--dir", str(tmp_path)]) == 0

    assert capsys.readouterr().out == "未找到匹配内容。\n"


def test_report_search_forwards_requested_directory_and_keyword(
    tmp_path, monkeypatch, capsys
):
    requested_directory = tmp_path / "saved reports"
    requested_directory.mkdir()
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


def test_report_search_displays_real_report_metadata_and_only_explicit_citations(
    saved_report, capsys
):
    before = saved_report.read_bytes()

    assert (
        cli.main(["report-search", "显式关联片段", "--dir", str(saved_report.parent)])
        == 0
    )

    output = capsys.readouterr().out
    command = f"deep-research report-evidence {shlex.quote(str(saved_report.resolve()))}"
    assert "研究标题：城市降温研究\n" in output
    assert "记录ID：run-local-001\n" in output
    assert f"路径：{saved_report.resolve()}\n" in output
    assert f"相对路径：{saved_report.name}\n" in output
    assert "行号：1\n" in output
    assert "位置：结论 [编号 1]\n" in output
    assert "原文：显式关联片段只使用第二来源。\n" in output
    assert "条目引用：[2]\n" in output
    assert f"{command} --citation 2\n" in output
    assert f"{command} --conclusion 1\n" in output
    assert "--citation 1" not in output
    assert saved_report.read_bytes() == before


@pytest.mark.parametrize("export_results", (False, True))
def test_report_search_displays_only_explicitly_linked_json_source_metadata(
    saved_report, tmp_path, capsys, export_results
):
    arguments = ["report-search", "显式关联片段", "--dir", str(saved_report.parent)]
    output_path = tmp_path / "exports" / "JSON搜索结果.md"
    if export_results:
        arguments.extend(("--out", str(output_path)))

    assert cli.main(arguments) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    rendered_results = [captured.out]
    if export_results:
        markdown = output_path.read_text(encoding="utf-8")
        assert (
            "](https://example.org/second)" in markdown
            or "](<https://example.org/second>)" in markdown
        )
        rendered_results.append(markdown)
    for rendered in rendered_results:
        assert "显式关联片段只使用第二来源。" in rendered
        assert "现场记录来源" in rendered
        assert "https://example.org/second" in rendered
        assert "无关来源" not in rendered
        assert "https://example.org/first" not in rendered


@pytest.mark.parametrize("export_results", (False, True))
def test_report_search_keeps_markdown_source_links_local_to_each_report(
    markdown_reports_with_local_sources, tmp_path, capsys, export_results
):
    reports_directory, reports = markdown_reports_with_local_sources
    before = {report: report.read_bytes() for report, _, _ in reports}
    arguments = ["report-search", "跨报告目标", "--dir", str(reports_directory)]
    output_path = tmp_path / "exports" / "Markdown搜索结果.md"
    if export_results:
        arguments.extend(("--out", str(output_path)))

    assert cli.main(arguments) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    output_blocks = captured.out.split("研究标题：")[1:]
    assert len(output_blocks) == 2
    rendered_blocks = [output_blocks]
    if export_results:
        markdown = output_path.read_text(encoding="utf-8")
        exported_blocks = markdown.split("## 命中 ")[1:]
        assert len(exported_blocks) == 2
        for _, _, source_url in reports:
            assert (
                f"]({source_url})" in markdown
                or f"](<{source_url}>)" in markdown
            )
        rendered_blocks.append(exported_blocks)
    for blocks in rendered_blocks:
        for report, source_title, source_url in reports:
            block = next(
                block for block in blocks if f"路径：{report.resolve()}\n" in block
            )
            assert "章节：相同章节\n" in block
            assert "跨报告目标" in block
            assert source_title in block
            assert source_url in block
            assert "诱饵来源" not in block
            assert "https://example.org/decoy" not in block
            for other_report, other_title, other_url in reports:
                if other_report != report:
                    assert other_title not in block
                    assert other_url not in block
    assert {report: report.read_bytes() for report, _, _ in reports} == before


@pytest.mark.parametrize("export_results", (False, True))
@pytest.mark.parametrize(
    ("keyword", "explanation"),
    (
        ("无引文目标", "来源：该片段未关联来源链接。"),
        ("失效引文目标", "引用 [9] 未找到对应来源"),
    ),
)
def test_report_search_explains_unresolved_markdown_sources_without_borrowing_links(
    markdown_reports_with_local_sources,
    tmp_path,
    capsys,
    keyword,
    explanation,
    export_results,
):
    reports_directory, reports = markdown_reports_with_local_sources
    arguments = ["report-search", keyword, "--dir", str(reports_directory)]
    output_path = tmp_path / "exports" / "无来源搜索结果.md"
    if export_results:
        arguments.extend(("--out", str(output_path)))

    assert cli.main(arguments) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    output_blocks = captured.out.split("研究标题：")[1:]
    assert len(output_blocks) == 2
    rendered_blocks = [output_blocks]
    if export_results:
        exported_blocks = output_path.read_text(encoding="utf-8").split("## 命中 ")[1:]
        assert len(exported_blocks) == 2
        rendered_blocks.append(exported_blocks)
    for blocks in rendered_blocks:
        for block in blocks:
            assert keyword in block
            assert explanation in block
            assert "诱饵来源" not in block
            assert "https://example.org/decoy" not in block
            for _, source_title, source_url in reports:
                assert source_title not in block
                assert source_url not in block


@pytest.mark.parametrize("export_results", (False, True))
@pytest.mark.parametrize("ambiguous", (False, True))
def test_report_search_resolves_multiline_markdown_only_for_unambiguous_references(
    tmp_path, capsys, ambiguous, export_results
):
    reports = tmp_path / "reports"
    reports.mkdir()
    report = reports / "多行引用.md"
    references = (
        '<a id="source-shared"></a>\n'
        "[1]. [同段来源](<https://example.org/local>)\n"
    )
    if ambiguous:
        references += (
            '<a id="source-shared"></a>\n'
            "[2]. [冲突来源](<https://example.org/conflicting>)\n"
        )
    report.write_text(
        "# 多行引用\n\n段落目标：引用写在下一行。\n"
        "同段出处。[1](#source-shared)\n\n"
        f"## 参考文献\n\n{references}",
        encoding="utf-8",
    )
    before = report.read_bytes()
    arguments = ["report-search", "段落目标", "--dir", str(reports)]
    output_path = tmp_path / "exports" / "多行引用搜索结果.md"
    if export_results:
        arguments.extend(("--out", str(output_path)))

    assert cli.main(arguments) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    rendered_results = [captured.out]
    if export_results:
        markdown = output_path.read_text(encoding="utf-8")
        rendered_results.append(markdown)
        if not ambiguous:
            assert (
                "](https://example.org/local)" in markdown
                or "](<https://example.org/local>)" in markdown
            )
    for rendered in rendered_results:
        assert "段落目标：引用写在下一行。" in rendered
        assert "行号：3" in rendered
        assert "冲突来源" not in rendered
        assert "https://example.org/conflicting" not in rendered
        if ambiguous:
            assert "引用 [1] 存在冲突" in rendered
            assert "无法唯一关联来源链接" in rendered
            assert "同段来源" not in rendered
            assert "https://example.org/local" not in rendered
        else:
            assert "同段来源" in rendered
            assert "https://example.org/local" in rendered
    assert report.read_bytes() == before


@pytest.mark.parametrize(
    ("keyword", "section", "option"),
    (
        ("未引用结论片段", "结论", "--conclusion"),
        ("未引用发现片段", "发现", "--finding"),
    ),
)
def test_report_search_does_not_borrow_citations_for_unlinked_items(
    saved_report, capsys, keyword, section, option
):
    assert cli.main(["report-search", keyword, "--dir", str(saved_report.parent)]) == 0

    output = capsys.readouterr().out
    assert f"位置：{section} [编号 " in output
    assert keyword in output
    assert "条目引用：该片段未标注引用\n" in output
    assert option in output
    assert "--citation" not in output
    assert "查看引用" not in output


def test_report_search_title_hit_has_no_numbered_evidence_command(saved_report, capsys):
    assert (
        cli.main(["report-search", "城市降温", "--dir", str(saved_report.parent)]) == 0
    )

    output = capsys.readouterr().out
    assert "位置：标题\n" in output
    assert "原文：城市降温研究\n" in output
    assert "条目引用：该片段未标注引用\n" in output
    assert "编号 0" not in output
    assert "report-evidence" not in output


def test_report_search_saved_citation_keeps_its_local_number(saved_report, capsys):
    assert (
        cli.main(["report-search", "局部证据原句", "--dir", str(saved_report.parent)])
        == 0
    )

    output = capsys.readouterr().out
    assert "位置：引用 [编号 2]\n" in output
    assert "标题：现场记录来源\n" in output
    assert "原文：局部证据原句保留了原始标点。\n" in output
    assert "条目引用：[2]\n" in output
    command = f"deep-research report-evidence {shlex.quote(str(saved_report.resolve()))}"
    assert f"{command} --citation 2\n" in output
    assert "--citation 1" not in output


@pytest.mark.parametrize("invalid_records", (False, True))
def test_report_search_reports_no_records_for_empty_or_invalid_json_directories(
    tmp_path, capsys, invalid_records
):
    if invalid_records:
        (tmp_path / "broken.json").write_text("{broken", encoding="utf-8")
        (tmp_path / "not-report.json").write_text("{}", encoding="utf-8")

    assert cli.main(["report-search", "关键词", "--dir", str(tmp_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == "报告目录中没有可搜索的研究记录。\n"
    assert captured.err == ""


def test_report_search_reports_no_hits_for_markdown_only_directory(tmp_path, capsys):
    (tmp_path / "notes.md").write_text("这是一份普通说明文档。", encoding="utf-8")

    assert cli.main(["report-search", "关键词", "--dir", str(tmp_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == "未找到匹配内容。\n"
    assert captured.err == ""


def test_report_search_reports_no_hits_for_selected_markdown_file(tmp_path, capsys):
    markdown_report = tmp_path / "notes.md"
    markdown_report.write_text("这是一份普通说明文档。", encoding="utf-8")

    assert (
        cli.main(
            [
                "report-search",
                "关键词",
                "--dir",
                str(tmp_path),
                "--run",
                "notes.md",
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert captured.out == "未找到匹配内容。\n"
    assert captured.err == ""


def test_report_search_distinguishes_no_hits_in_a_real_report(saved_report, capsys):
    assert (
        cli.main(["report-search", "完全不存在的词", "--dir", str(saved_report.parent)])
        == 0
    )

    assert capsys.readouterr().out == "未找到匹配内容。\n"


def test_report_search_uses_filename_for_markdown_without_a_heading(tmp_path, capsys):
    report = tmp_path / "无标题记录.md"
    report.write_text("目标关键词出现在正文。\n", encoding="utf-8")

    assert cli.main(["report-search", "目标关键词", "--dir", str(tmp_path)]) == 0

    captured = capsys.readouterr()
    assert "研究标题：无标题记录\n" in captured.out
    assert "章节：正文\n" in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("arguments", "expected_context"),
    (
        ([], "目标关键词出现在正文。"),
        (["--context", "2"], "较远的前文。\n\n目标关键词出现在正文。\n\n较远的后文。"),
    ),
)
def test_report_search_displays_nonempty_context_with_adjacent_blank_lines(
    tmp_path, capsys, arguments, expected_context
):
    report = tmp_path / "记录.md"
    report.write_text(
        "# 研究记录\n\n较远的前文。\n\n目标关键词出现在正文。\n\n较远的后文。\n",
        encoding="utf-8",
    )
    before = report.read_bytes()

    assert (
        cli.main(["report-search", "目标关键词", "--dir", str(tmp_path), *arguments])
        == 0
    )

    captured = capsys.readouterr()
    assert f"原文：{expected_context}\n来源：" in captured.out
    assert "行号：5\n" in captured.out
    assert captured.err == ""
    assert report.read_bytes() == before


def test_report_search_exports_markdown_hits_with_relative_line_links(tmp_path, capsys):
    report_directory = tmp_path / "reports"
    report_directory.mkdir()
    report = report_directory / "本地记录.md"
    report.write_text(
        "# 研究记录\n\n## 发现\n目标关键词出现在这一行。\n紧邻的后文。\n",
        encoding="utf-8",
    )
    output = report_directory / "exports" / "结果.md"

    assert (
        cli.main(
            [
                "report-search",
                "目标关键词",
                "--dir",
                str(report_directory),
                "--out",
                str(output),
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    markdown = output.read_text(encoding="utf-8")
    assert "已导出Markdown搜索结果：" in captured.out
    assert "研究标题：研究记录\n" in captured.out
    assert "章节：发现" in captured.out
    assert "行号：4" in captured.out
    assert "原文：## 发现\n目标关键词出现在这一行。\n紧邻的后文。\n" in captured.out
    assert "report-evidence" not in captured.out
    assert "# 报告搜索结果\n\n关键词：目标关键词" in markdown
    assert "[../本地记录.md#L4](../%E6%9C%AC%E5%9C%B0%E8%AE%B0%E5%BD%95.md#L4)" in markdown
    assert "- 章节：发现\n- 行号：4" in markdown
    assert "  > ## 发现\n  > 目标关键词出现在这一行。\n  > 紧邻的后文。\n" in markdown


def test_report_search_export_rejects_overwriting_a_report(saved_report, capsys):
    before = saved_report.read_bytes()

    assert (
        cli.main(
            [
                "report-search",
                "显式关联片段",
                "--dir",
                str(saved_report.parent),
                "--out",
                str(saved_report),
            ]
        )
        == 1
    )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "deep-research：搜索结果输出路径不能覆盖报告文件\n"
    assert saved_report.read_bytes() == before


def test_report_search_export_rejects_overwriting_unmatched_markdown_report(
    saved_report, capsys
):
    other_report = saved_report.with_name("其他报告.md")
    other_report.write_text("不会命中这个关键词。\n", encoding="utf-8")
    before = other_report.read_bytes()

    assert (
        cli.main(
            [
                "report-search",
                "显式关联片段",
                "--dir",
                str(saved_report.parent),
                "--out",
                str(other_report),
            ]
        )
        == 1
    )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "deep-research：搜索结果输出路径不能覆盖报告文件\n"
    assert other_report.read_bytes() == before


@pytest.mark.parametrize(
    ("options", "expected"),
    (
        (["--run", "run-a"], {"run": "run-a"}),
        (["--limit", "2"], {"limit": 2}),
        (["--context", "0"], {"context_lines": 0}),
        (["--run", "run-a", "--limit", "2"], {"run": "run-a", "limit": 2}),
    ),
)
def test_report_search_forwards_only_requested_search_options(
    tmp_path, monkeypatch, capsys, options, expected
):
    received = []

    def fake_search(directory, keyword, **search_options):
        received.append((directory, keyword, search_options))
        return (
            SavedReportMatch(
                path=tmp_path / "report.json", section="标题", number=0, context="匹配标题"
            ),
        )

    monkeypatch.setattr(
        "deep_research.saved_report_search.search_saved_reports", fake_search
    )

    assert cli.main(["report-search", "关键词", "--dir", str(tmp_path), *options]) == 0

    assert received == [(tmp_path, "关键词", expected)]
    capsys.readouterr()


@pytest.mark.parametrize("selector_kind", ("id", "absolute", "relative"))
def test_report_search_filters_real_records_and_limits_results(
    saved_report, capsys, selector_kind
):
    other_report = saved_report.with_name("其他.json")
    other_report.write_text(
        json.dumps(
            {
                "run_id": "run-other",
                "question": "不应显示的其他研究",
                "conclusions": ["显式关联片段来自另一个记录。"],
                "sources": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    selector = {
        "id": "run-local-001",
        "absolute": str(saved_report.resolve()),
        "relative": saved_report.name,
    }[selector_kind]

    assert (
        cli.main(
            [
                "report-search",
                "片段",
                "--dir",
                str(saved_report.parent),
                "--run",
                selector,
                "--limit",
                "1",
            ]
        )
        == 0
    )

    output = capsys.readouterr().out
    assert output.count("研究标题：") == 1
    assert "记录ID：run-local-001\n" in output
    assert "原文：显式关联片段只使用第二来源。\n" in output
    assert "run-other" not in output
    assert str(other_report.resolve()) not in output


@pytest.mark.parametrize("limit", ("0", "-1"))
def test_report_search_rejects_nonpositive_limits_in_chinese(tmp_path, capsys, limit):
    assert (
        cli.main(["report-search", "关键词", "--dir", str(tmp_path), "--limit", limit])
        == 1
    )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "deep-research：--limit 必须是正整数\n"


def test_report_search_rejects_negative_context_in_chinese(tmp_path, capsys):
    assert (
        cli.main(["report-search", "关键词", "--dir", str(tmp_path), "--context", "-1"])
        == 1
    )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "deep-research：--context 必须是非负整数\n"


def test_report_search_rejects_noninteger_context_in_chinese(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["report-search", "关键词", "--dir", str(tmp_path), "--context", "1.5"])

    assert error.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "参数 --context 无效" in captured.err


def test_report_search_rejects_unknown_records_in_chinese(saved_report, capsys):
    assert (
        cli.main(
            [
                "report-search",
                "关键词",
                "--dir",
                str(saved_report.parent),
                "--run",
                "missing-run",
            ]
        )
        == 1
    )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "未找到研究记录：missing-run" in captured.err
