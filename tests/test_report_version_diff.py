import pytest

from deep_research import cli
from deep_research.report_comparison import compare_reports, format_comparison_markdown


def _write_reports(tmp_path, before_text, after_text):
    before = tmp_path / "旧版.md"
    after = tmp_path / "新版.md"
    before.write_bytes(before_text.encode("utf-8"))
    after.write_bytes(after_text.encode("utf-8"))
    return before, after


@pytest.fixture(autouse=True)
def _forbid_network_and_models(monkeypatch):
    def fail_if_external_work_is_used(*args, **kwargs):
        raise AssertionError("report version comparison must remain offline")

    monkeypatch.setattr("socket.create_connection", fail_if_external_work_is_used)
    monkeypatch.setattr("socket.socket.connect", fail_if_external_work_is_used)
    monkeypatch.setattr("urllib.request.urlopen", fail_if_external_work_is_used)
    monkeypatch.setattr("deep_research.citation_check.core.urlopen", fail_if_external_work_is_used)
    for function_name in ("fetch_source", "search_wikipedia", "synthesize"):
        monkeypatch.setattr(cli, function_name, fail_if_external_work_is_used)


def test_section_unified_diff_preserves_exact_lines_and_old_to_new_direction(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\r\n\r\n## 发现\r\n\r\n稳定开头。\r\n旧估计为 20%。\r\n"
        "删除的观察。\r\n稳定结尾。\r\n",
        "# 报告\n\n## 发现\n\n稳定开头。\n新估计为 25%。\n新增的观察。\n新增的限制。\n稳定结尾。\n",
    )
    original_bytes = {path: path.read_bytes() for path in (before, after)}

    comparison = compare_reports(before, after)

    expected_diff = (
        f"--- {before} / 发现\n"
        f"+++ {after} / 发现\n"
        "@@ -1,4 +1,5 @@\n"
        " 稳定开头。\n"
        "-旧估计为 20%。\n"
        "-删除的观察。\n"
        "+新估计为 25%。\n"
        "+新增的观察。\n"
        "+新增的限制。\n"
        " 稳定结尾。"
    )
    assert len(comparison.section_changes) == 1
    assert comparison.section_changes[0].unified_diff == expected_diff
    assert comparison.paragraph_changes[0].before_location == (5, 8)
    assert comparison.paragraph_changes[0].after_location == (5, 9)
    assert f"```diff\n{expected_diff}\n```" in format_comparison_markdown(comparison)

    reverse = compare_reports(after, before)

    assert reverse.section_changes[0].unified_diff == (
        f"--- {after} / 发现\n"
        f"+++ {before} / 发现\n"
        "@@ -1,5 +1,4 @@\n"
        " 稳定开头。\n"
        "-新估计为 25%。\n"
        "-新增的观察。\n"
        "-新增的限制。\n"
        "+旧估计为 20%。\n"
        "+删除的观察。\n"
        " 稳定结尾。"
    )
    assert {path: path.read_bytes() for path in original_bytes} == original_bytes


def test_unrelated_list_replacement_is_added_and_removed(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 发现\n\n"
        "- 采暖需求在寒潮期间明显上升。\n"
        "- 光伏发电成本继续下降。\n",
        "# 报告\n\n## 发现\n\n"
        "- 港口货运量在本季度有所增长。\n"
        "- 光伏发电成本继续下降。\n",
    )

    comparison = compare_reports(before, after)

    assert [
        (change.kind, change.before, change.after) for change in comparison.paragraph_changes
    ] == [
        ("removed", "- 采暖需求在寒潮期间明显上升。", ""),
        ("added", "", "- 港口货运量在本季度有所增长。"),
    ]
    assert [item.before for item in comparison.common_paragraphs] == [
        "- 光伏发电成本继续下降。"
    ]


def test_list_alignment_finds_local_edit_after_unrelated_insertion(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 发现\n\n"
        "- 太阳能发电占比从 18% 提高到 21% [1]。\n"
        "- 风电项目审批数量保持稳定 [2]。\n\n"
        "## 参考文献\n\n"
        "[1] [太阳能统计](https://example.org/solar)\n"
        "[2] [风电统计](https://example.org/wind)\n",
        "# 报告\n\n## 发现\n\n"
        "- 全球芯片库存继续回升。\n"
        "- 太阳能发电占比从 18% 提高到 22% [1]。\n"
        "- 风电项目审批数量保持稳定 [2]。\n\n"
        "## 参考文献\n\n"
        "[1] [太阳能统计](https://example.org/solar)\n"
        "[2] [风电统计](https://example.org/wind)\n",
    )

    comparison = compare_reports(before, after)

    assert [
        (change.kind, change.before, change.after) for change in comparison.paragraph_changes
    ] == [
        (
            "modified",
            "- 太阳能发电占比从 18% 提高到 21% [1]。",
            "- 太阳能发电占比从 18% 提高到 22% [1]。",
        ),
        ("added", "", "- 全球芯片库存继续回升。"),
    ]
    assert [item.before for item in comparison.common_paragraphs] == [
        "- 风电项目审批数量保持稳定 [2]。"
    ]


def test_similar_uncited_list_item_is_modified(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 结论\n\n- 夏季灌溉用水减少 12%。\n",
        "# 报告\n\n## 结论\n\n- 夏季灌溉用水减少 18%。\n",
    )

    comparison = compare_reports(before, after)

    assert [
        (change.kind, change.before, change.after)
        for change in comparison.paragraph_changes
    ] == [("modified", "- 夏季灌溉用水减少 12%。", "- 夏季灌溉用水减少 18%。")]


@pytest.mark.parametrize("citation", ("[1]", "[1](#source-shared)"))
def test_shared_long_source_does_not_make_unrelated_claims_modified(tmp_path, citation):
    reference = (
        '\n\n## 参考文献\n\n<a id="source-shared"></a>\n'
        "[1] [试点记录](https://example.org/library/night-opening-pilot/"
        "source-archive/quarterly-register)\n"
    )
    old_claim = f"- 采暖需求随寒潮增加。{citation}"
    new_claim = f"- 港口货运本季度回升。{citation}"
    before, after = _write_reports(
        tmp_path,
        f"# 报告\n\n## 结论\n\n{old_claim}{reference}",
        f"# 报告\n\n## 结论\n\n{new_claim}{reference}",
    )

    comparison = compare_reports(before, after)

    assert [
        (change.kind, change.before, change.after) for change in comparison.paragraph_changes
    ] == [("removed", old_claim, ""), ("added", "", new_claim)]
    assert comparison.source_changes == ()


@pytest.mark.parametrize("citation", ("[9]", "[9](#source-unknown)"))
def test_unresolved_citations_do_not_support_modified_pair(tmp_path, citation):
    old_claim = f"- 夜间平均每周到馆 42 人。{citation}"
    new_claim = f"- 夜间平均每周到馆 56 人。{citation}"
    before, after = _write_reports(
        tmp_path,
        f"# 报告\n\n## 结论\n\n{old_claim}\n",
        f"# 报告\n\n## 结论\n\n{new_claim}\n",
    )

    comparison = compare_reports(before, after)

    assert [change.kind for change in comparison.paragraph_changes] == ["removed", "added"]


def test_equally_similar_list_candidates_remain_added_and_removed(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 结论\n\n- 夜间平均每周到馆 42 人。\n",
        "# 报告\n\n## 结论\n\n- 夜间平均每周到馆 56 人。\n"
        "- 夜间平均每周到馆 56 人。\n",
    )

    comparison = compare_reports(before, after)

    assert [change.kind for change in comparison.paragraph_changes] == [
        "removed", "added", "added"
    ]
    assert [change.after_location for change in comparison.paragraph_changes[1:]] == [
        (5, 5), (6, 6)
    ]


def test_similar_list_claim_with_different_citation_identity_is_added_and_removed(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 发现\n\n- 新能源发电占比达到 30% [1]。\n\n"
        "## 参考文献\n\n[1] [甲研究](https://example.org/alpha)\n",
        "# 报告\n\n## 发现\n\n- 新能源发电占比达到 30% [2]。\n\n"
        "## 参考文献\n\n[2] [乙研究](https://example.org/beta)\n",
    )

    comparison = compare_reports(before, after)

    assert [
        (change.kind, change.before, change.after)
        for change in comparison.paragraph_changes
        if change.section == "发现"
    ] == [
        ("removed", "- 新能源发电占比达到 30% [1]。", ""),
        ("added", "", "- 新能源发电占比达到 30% [2]。"),
    ]


def test_same_named_subsections_do_not_match_across_parent_sections(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 甲地区\n\n### 结果\n\n共同的观察。\n\n"
        "## 乙地区\n\n### 结果\n\n乙地区旧观察。\n",
        "# 报告\n\n## 甲地区\n\n### 结果\n\n甲地区新观察。\n\n"
        "## 乙地区\n\n### 结果\n\n共同的观察。\n",
    )

    comparison = compare_reports(before, after)

    assert [
        (change.kind, change.section, change.before, change.after)
        for change in comparison.paragraph_changes
    ] == [
        ("modified", "甲地区 / 结果", "共同的观察。", "甲地区新观察。"),
        ("modified", "乙地区 / 结果", "乙地区旧观察。", "共同的观察。"),
    ]
    assert comparison.common_paragraphs == ()
    assert [
        (change.kind, change.before, change.after) for change in comparison.section_changes
    ] == [
        ("modified", "甲地区 / 结果", "甲地区 / 结果"),
        ("modified", "乙地区 / 结果", "乙地区 / 结果"),
    ]
    assert "乙地区旧观察。" not in comparison.section_changes[0].unified_diff
    assert "甲地区新观察。" not in comparison.section_changes[1].unified_diff


def test_source_number_swap_has_separate_identity_based_renumberings(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 发现\n\n结论引用甲[1]与乙[2]。\n\n## 参考文献\n\n"
        "[1] [甲研究](https://example.org/alpha)\n"
        "[2] [乙研究](https://example.org/beta)\n",
        "# 报告\n\n## 发现\n\n结论引用甲[2]与乙[1]。\n\n## 参考文献\n\n"
        "[1] [乙研究](https://example.org/beta)\n"
        "[2] [甲研究](https://example.org/alpha)\n",
    )

    comparison = compare_reports(before, after)

    assert comparison.paragraph_changes == ()
    assert comparison.section_changes == ()
    assert comparison.source_changes == ()
    assert not comparison.has_changes
    assert len(comparison.common_paragraphs) == 1
    assert [
        (
            renumbering.identity,
            renumbering.before_keys,
            renumbering.after_keys,
            renumbering.before_locations,
            renumbering.after_locations,
        )
        for renumbering in comparison.citation_renumberings
    ] == [
        ("url:https://example.org/alpha", ("1",), ("2",), (9,), (10,)),
        ("url:https://example.org/beta", ("2",), ("1",), (10,), (9,)),
    ]
    markdown = format_comparison_markdown(comparison)
    assert "正文与来源内容未变，仅引用编号变化。" in markdown
    assert "## 仅引用编号变化" in markdown
    assert "引用编号：[1] → [2]" in markdown
    assert "引用编号：[2] → [1]" in markdown
    assert "## 来源变化" not in markdown
    assert "## 段落变化" not in markdown
    assert "```diff" not in markdown


def test_edited_source_with_new_number_is_not_classified_as_only_renumbered(tmp_path):
    before, after = _write_reports(
        tmp_path,
        "# 报告\n\n## 发现\n\n参见研究[1]。\n\n## 参考文献\n\n"
        "[1] [原始研究](https://example.org/study)\n",
        "# 报告\n\n## 发现\n\n参见研究[2]。\n\n## 参考文献\n\n"
        "[2] [更新研究](https://example.org/study)\n",
    )

    comparison = compare_reports(before, after)

    assert comparison.paragraph_changes == ()
    assert comparison.citation_renumberings == ()
    assert [(change.kind, change.identity) for change in comparison.source_changes] == [
        ("modified", "url:https://example.org/study")
    ]
    assert comparison.has_changes


@pytest.mark.parametrize("report_text", ("", "# 报告\r\n\r\n未变的结论。\r\n"))
def test_identical_reports_have_no_diff_or_renumbering(tmp_path, report_text):
    before, after = _write_reports(tmp_path, report_text, report_text)

    comparison = compare_reports(before, after)

    assert not comparison.has_changes
    assert comparison.title_change is None
    assert comparison.paragraph_changes == ()
    assert comparison.section_changes == ()
    assert comparison.source_changes == ()
    assert comparison.citation_renumberings == ()
    markdown = format_comparison_markdown(comparison)
    assert "未发现文本或来源变化。" in markdown
    assert "## 仅引用编号变化" not in markdown
    assert "```diff" not in markdown


@pytest.mark.parametrize("command", ("report-compare", "compare-reports"))
def test_cli_terminal_and_output_share_diff_and_keep_inputs_unchanged(tmp_path, capsys, command):
    before, after = _write_reports(
        tmp_path,
        "# 报告\r\n\r\n## 发现\r\n\r\n旧版估计为 20%。\r\n",
        "# 报告\n\n## 发现\n\n新版估计为 25%。\n",
    )
    original_bytes = {path: path.read_bytes() for path in (before, after)}
    output = tmp_path / "导出" / "比较.md"

    assert cli.main([command, str(before), str(after)]) == 0

    terminal = capsys.readouterr()
    assert terminal.err == ""
    assert f"- 对比前：`{before}`" in terminal.out
    assert f"- 对比后：`{after}`" in terminal.out
    assert "比较方向：对比前（较早版本） → 对比后（较新版本）" in terminal.out
    assert "变化摘要：章节新增 0、删除 0、修改 1；来源新增 0、删除 0、修改 0" in terminal.out
    assert "```diff\n" in terminal.out
    assert "-旧版估计为 20%。\n+新版估计为 25%。" in terminal.out
    assert not output.parent.exists()

    assert cli.main([command, str(before), str(after), "--output", str(output)]) == 0

    exported = capsys.readouterr()
    assert exported.err == ""
    assert exported.out == f"已导出双报告比较 Markdown：{output}\n"
    assert output.read_text(encoding="utf-8") == terminal.out
    assert {path: path.read_bytes() for path in original_bytes} == original_bytes
