import pytest

from deep_research.report_comparison import (
    TitleChange,
    compare_report_texts,
    compare_reports,
    format_comparison_markdown,
)


def _write_report(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_compare_reports_classifies_paragraph_changes_by_section(tmp_path):
    before = _write_report(
        tmp_path,
        "before.md",
        """# Report

## Findings

An unchanged paragraph.

An older conclusion.

## Obsolete

A paragraph to remove.
""",
    )
    after = _write_report(
        tmp_path,
        "after.md",
        """# Report

## Findings

An unchanged paragraph.

A revised conclusion.

## New section

A newly added paragraph.
""",
    )

    comparison = compare_reports(before, after)

    assert [(change.kind, change.section) for change in comparison.paragraph_changes] == [
        ("modified", "Findings"),
        ("removed", "Obsolete"),
        ("added", "New section"),
    ]
    assert comparison.paragraph_changes[0].before == "An older conclusion."
    assert comparison.paragraph_changes[0].after == "A revised conclusion."
    assert comparison.paragraph_changes[0].before_location == (7, 7)
    assert comparison.paragraph_changes[0].after_location == (7, 7)
    assert comparison.paragraph_changes[1].before == "A paragraph to remove."
    assert comparison.paragraph_changes[1].before_location == (11, 11)
    assert comparison.paragraph_changes[2].after == "A newly added paragraph."
    assert comparison.paragraph_changes[2].after_location == (11, 11)
    assert [
        (paragraph.section, paragraph.before, paragraph.before_location, paragraph.after_location)
        for paragraph in comparison.common_paragraphs
    ] == [("Findings", "An unchanged paragraph.", (5, 5), (5, 5))]
    assert [(change.kind, change.before, change.after) for change in comparison.section_changes] == [
        ("removed", "Obsolete", ""),
        ("added", "", "New section"),
        ("modified", "Findings", "Findings"),
    ]
    assert comparison.has_changes


def test_dissimilar_section_titles_are_reported_as_added_and_removed(tmp_path):
    before = _write_report(
        tmp_path,
        "before.md",
        """# Report

## Budget

The yearly cost was 12 million.
""",
    )
    after = _write_report(
        tmp_path,
        "after.md",
        """# Report

## Staffing

The yearly cost was 12 million.
""",
    )

    comparison = compare_reports(before, after)

    assert [(change.kind, change.before, change.after) for change in comparison.section_changes] == [
        ("removed", "Budget", ""),
        ("added", "", "Staffing"),
    ]


def test_citation_renumbering_does_not_report_paragraph_or_source_changes(tmp_path):
    before = _write_report(
        tmp_path,
        "before.md",
        """# Report

## Findings

The study found an improvement [1].

## References

- [1] [Trial results](https://example.org/trial)
""",
    )
    after = _write_report(
        tmp_path,
        "after.md",
        """# Report

## Findings

The study found an improvement [2].

## References

- [2] [Trial results](https://example.org/trial)
""",
    )

    comparison = compare_reports(before, after)

    assert comparison.paragraph_changes == ()
    assert comparison.source_changes == ()
    assert not comparison.has_changes
    assert len(comparison.common_paragraphs) == 1
    assert comparison.common_paragraphs[0].before == "The study found an improvement [1]."
    assert comparison.common_paragraphs[0].after == "The study found an improvement [2]."


def test_sources_pair_by_normalized_url_and_report_text_edits(tmp_path):
    before = _write_report(
        tmp_path,
        "before.md",
        """# Report

## Findings

The result is described in [1].

## References

- [1] [Trial results](https://example.org/trial)
""",
    )
    after = _write_report(
        tmp_path,
        "after.md",
        """# Report

## Findings

The result is described in [2].

## References

- [2] [Updated trial results](https://EXAMPLE.org/trial/)
""",
    )

    comparison = compare_reports(before, after)

    assert comparison.paragraph_changes == ()
    assert len(comparison.source_changes) == 1
    source_change = comparison.source_changes[0]
    assert source_change.kind == "modified"
    assert source_change.identity == "url:https://example.org/trial"
    assert "[1] [Trial results](https://example.org/trial)" in source_change.before
    assert "[2] [Updated trial results](https://EXAMPLE.org/trial/)" in source_change.after
    assert source_change.before_locations == (9,)
    assert source_change.after_locations == (9,)


def test_setext_headings_group_report_paragraph_changes(tmp_path):
    before = _write_report(
        tmp_path,
        "before.md",
        "# 报告\n\n发现\n====\n\n旧版正文。\n",
    )
    after = _write_report(
        tmp_path,
        "after.md",
        "# 报告\n\n发现\n====\n\n新版正文。\n",
    )

    comparison = compare_reports(before, after)

    assert [(change.kind, change.section, change.before, change.after) for change in comparison.paragraph_changes] == [
        ("modified", "发现", "旧版正文。", "新版正文。")
    ]


def test_setext_reference_heading_keeps_source_edits_out_of_body_changes(tmp_path):
    before_text = (
        "# 报告\n\n发现\n====\n\n正文不变。\n\n参考文献\n----------\n"
        "\n[1] [原来源标题](https://example.org/source)\n"
    )
    after_text = before_text.replace("原来源标题", "更新来源标题")

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert comparison.paragraph_changes == ()
    assert [(change.kind, change.identity) for change in comparison.source_changes] == [
        ("modified", "url:https://example.org/source")
    ]


def test_format_comparison_markdown_quotes_changes_and_handles_no_changes(tmp_path):
    before = _write_report(tmp_path, "before.md", "# Report\n\nOld wording.\n")
    after = _write_report(tmp_path, "after.md", "# Report\n\nNew wording.\n")

    markdown = format_comparison_markdown(compare_reports(before, after))

    assert f"- 对比前：`{before}`" in markdown
    assert f"- 对比后：`{after}`" in markdown
    assert "比较方向：对比前（较早版本） → 对比后（较新版本）" in markdown
    assert "文本变化不自动代表事实已被修正" in markdown
    assert "## 段落变化" in markdown
    assert "### 修改 · Report" in markdown
    assert "正文位置：对比前第3行；对比后第3行" in markdown
    assert "> Old wording." in markdown
    assert "> New wording." in markdown

    unchanged = _write_report(tmp_path, "unchanged.md", "# Report\n\nOld wording.\n")
    no_changes = format_comparison_markdown(compare_reports(before, unchanged))
    assert f"- 对比前：`{before}`" in no_changes
    assert f"- 对比后：`{unchanged}`" in no_changes
    assert "比较方向：对比前（较早版本） → 对比后（较新版本）" in no_changes
    assert "文本变化不自动代表事实已被修正" in no_changes
    assert "未发现文本或来源变化。" in no_changes
    assert "## 共同段落" in no_changes
    assert "正文位置：对比前第3行；对比后第3行" in no_changes
    assert "> Old wording." in no_changes


def test_title_edit_is_reported_without_section_or_paragraph_changes(tmp_path):
    before = _write_report(
        tmp_path, "before.md", "# Original title\n\n## Findings\n\nThe same finding.\n"
    )
    after = _write_report(
        tmp_path, "after.md", "# Updated title\n\n## Findings\n\nThe same finding.\n"
    )

    comparison = compare_reports(before, after)

    assert comparison.title_change == TitleChange("modified", "Original title", "Updated title")
    assert comparison.paragraph_changes == ()
    assert comparison.section_changes == ()
    assert comparison.source_changes == ()
    assert comparison.has_changes

    markdown = format_comparison_markdown(comparison)
    assert "## 标题变化" in markdown
    assert "> Original title" in markdown
    assert "> Updated title" in markdown


@pytest.mark.parametrize(
    ("before_text", "after_text", "expected"),
    [
        (
            "# Original title\n\nThe same paragraph.\n",
            "# Updated title\n\nThe same paragraph.\n",
            TitleChange("modified", "Original title", "Updated title"),
        ),
        (
            "The same paragraph.\n",
            "# Added title\n\nThe same paragraph.\n",
            TitleChange("added", after="Added title"),
        ),
        (
            "# Removed title\n\nThe same paragraph.\n",
            "The same paragraph.\n",
            TitleChange("removed", before="Removed title"),
        ),
        ("", "# Added title\n", TitleChange("added", after="Added title")),
        ("# Removed title\n", "", TitleChange("removed", before="Removed title")),
    ],
)
def test_title_changes_preserve_unchanged_unsectioned_body(
    tmp_path, before_text, after_text, expected
):
    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert comparison.title_change == expected
    assert comparison.paragraph_changes == ()
    assert comparison.section_changes == ()
    assert comparison.source_changes == ()


def test_heading_in_fenced_code_is_compared_as_paragraph_text(tmp_path):
    before_text = "```markdown\n# Original sample\n```\n\n## Findings\n\nThe same finding.\n"
    after_text = "```markdown\n# Updated sample\n```\n\n## Findings\n\nThe same finding.\n"

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert comparison.title_change is None
    assert len(comparison.paragraph_changes) == 1
    assert "# Original sample" in comparison.paragraph_changes[0].before
    assert "# Updated sample" in comparison.paragraph_changes[0].after


def test_multiple_h1_headings_remain_report_sections(tmp_path):
    comparison = compare_report_texts(
        "# Budget\n\nThe same paragraph.\n\n# Staffing\n\nAnother paragraph.\n",
        "# Expenses\n\nThe same paragraph.\n\n# Staffing\n\nAnother paragraph.\n",
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert comparison.title_change is None
    assert [(change.kind, change.before, change.after) for change in comparison.section_changes] == [
        ("removed", "Budget", ""),
        ("added", "", "Expenses"),
    ]


def test_compare_report_texts_retains_paths_without_reading_files(tmp_path):
    before = tmp_path / "missing-before.json"
    after = tmp_path / "missing-after.json"

    comparison = compare_report_texts("Same paragraph.", "Same paragraph.", before=before, after=after)

    assert comparison.before == before
    assert comparison.after == after
    assert not comparison.has_changes
    assert not before.exists()
    assert not after.exists()


@pytest.mark.parametrize(
    ("prefix", "level", "section"),
    [
        ("", "###", "证据与发现"),
        ("### 发现\n\n", "####", "证据与发现 / 发现"),
    ],
)
def test_nested_heading_rename_reports_section_changes(tmp_path, prefix, level, section):
    before_text = f"# Report\n\n## 证据与发现\n\n{prefix}{level} Original\n\nSame finding.\n"
    after_text = f"# Report\n\n## 证据与发现\n\n{prefix}{level} Updated\n\nSame finding.\n"

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert [(change.kind, change.before, change.after) for change in comparison.section_changes] == [
        ("removed", f"{section} / Original", ""),
        ("added", "", f"{section} / Updated"),
    ]
    assert [(change.kind, change.section) for change in comparison.paragraph_changes] == [
        ("removed", f"{section} / Original"),
        ("added", f"{section} / Updated"),
    ]


def test_nested_heading_content_change_retains_section_path(tmp_path):
    before_text = "# Report\n\n## 证据与发现\n\n### 发现 1\n\nOriginal finding.\n"
    after_text = "# Report\n\n## 证据与发现\n\n### 发现 1\n\nUpdated finding.\n"

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert [(change.kind, change.section) for change in comparison.paragraph_changes] == [
        ("modified", "证据与发现 / 发现 1"),
    ]
    assert [(change.kind, change.before, change.after) for change in comparison.section_changes] == [
        ("modified", "证据与发现 / 发现 1", "证据与发现 / 发现 1"),
    ]


def test_local_source_url_changes_are_added_and_removed_despite_reused_anchor(tmp_path):
    before_text = """# Report

## References

<a id="source-local-1"></a>
[1]. volunteer-log.txt. file:///tmp/volunteer-log.txt
"""
    after_text = """# Report

## References

<a id="source-local-1"></a>
[1]. soil-sensors.txt. file:///tmp/soil-sensors.txt
"""

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert {(change.kind, change.identity) for change in comparison.source_changes} == {
        ("removed", "url:file:///tmp/volunteer-log.txt"),
        ("added", "url:file:///tmp/soil-sensors.txt"),
    }


def test_local_source_anchor_and_citation_renumbering_preserve_identity(tmp_path):
    before_text = """# Report

## Findings

The finding [1](#source-local-1).

## References

<a id="source-local-1"></a>
[1]. volunteer-log.txt. file:///tmp/volunteer-log.txt
"""
    after_text = before_text.replace("[1]", "[2]").replace("source-local-1", "source-local-2")

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert not comparison.has_changes


def test_repeated_sections_match_paragraphs_by_heading_occurrence(tmp_path):
    before_text = (
        "# Report\n\n## Findings\n\nShared finding.\n\n"
        "## Findings\n\nOriginal second finding.\n"
    )
    after_text = (
        "# Report\n\n## Findings\n\nUpdated first finding.\n\n"
        "## Findings\n\nShared finding.\n"
    )

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert [
        (change.kind, change.before, change.after) for change in comparison.paragraph_changes
    ] == [
        ("modified", "Shared finding.", "Updated first finding."),
        ("modified", "Original second finding.", "Shared finding."),
    ]
    assert comparison.common_paragraphs == ()
    assert comparison.has_changes


def test_repeated_heading_labels_do_not_collide_with_literal_occurrence_suffix(tmp_path):
    report_text = (
        "# Report\n\n## Findings\n\nFirst finding.\n\n"
        "## Findings\n\nSecond finding.\n\n"
        "## Findings（第 2 次）\n\nThird finding.\n"
    )

    comparison = compare_report_texts(
        report_text,
        report_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert not comparison.has_changes
    assert [paragraph.section for paragraph in comparison.common_paragraphs] == [
        "Findings",
        "Findings（第 2 次）",
        "Findings（第 2 次）（第 2 次）",
    ]
    assert [paragraph.before for paragraph in comparison.common_paragraphs] == [
        "First finding.",
        "Second finding.",
        "Third finding.",
    ]


@pytest.mark.parametrize("kind", ["added", "removed"])
def test_empty_repeated_heading_addition_and_removal_are_reported(tmp_path, kind):
    single_section = "# Report\n\n## Findings\n\nSame finding.\n"
    repeated_section = single_section + "\n## Findings\n"
    before_text, after_text = (
        (single_section, repeated_section)
        if kind == "added"
        else (repeated_section, single_section)
    )

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert [change.kind for change in comparison.section_changes] == [kind]
    assert comparison.paragraph_changes == ()
    assert [paragraph.before for paragraph in comparison.common_paragraphs] == ["Same finding."]
    assert comparison.has_changes


def test_section_order_swap_is_not_reported_as_unchanged(tmp_path):
    before_text = "# Report\n\n## Alpha\n\nFirst finding.\n\n## Beta\n\nSecond finding.\n"
    after_text = "# Report\n\n## Beta\n\nSecond finding.\n\n## Alpha\n\nFirst finding.\n"

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert comparison.has_changes
    assert comparison.section_changes


@pytest.mark.parametrize("second_heading", ["Alpha", "Beta"])
def test_paragraph_moved_between_section_occurrences_is_not_unchanged(tmp_path, second_heading):
    before_text = f"# Report\n\n## Alpha\n\nMoved finding.\n\n## {second_heading}\n"
    after_text = f"# Report\n\n## Alpha\n\n## {second_heading}\n\nMoved finding.\n"

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert {(change.kind, change.before, change.after) for change in comparison.paragraph_changes} == {
        ("removed", "Moved finding.", ""),
        ("added", "", "Moved finding."),
    }
    assert comparison.common_paragraphs == ()
    assert comparison.has_changes


@pytest.mark.parametrize("source_line", ["- [Study]({url})", "- {url}"])
def test_unnumbered_reference_url_changes_are_added_and_removed(tmp_path, source_line):
    report_template = "# Report\n\n## Findings\n\nSame finding.\n\n## References\n\n{source}\n"
    before_text = report_template.format(
        source=source_line.format(url="https://example.org/old")
    )
    after_text = report_template.format(
        source=source_line.format(url="https://example.org/new")
    )

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert {(change.kind, change.identity) for change in comparison.source_changes} == {
        ("removed", "url:https://example.org/old"),
        ("added", "url:https://example.org/new"),
    }
    assert comparison.paragraph_changes == ()
    assert comparison.has_changes


@pytest.mark.parametrize(
    "body_template",
    [
        "See [Study]({url}).\n",
        "See [Study][study].\n\n[study]: {url}\n",
    ],
)
def test_body_link_and_named_reference_url_changes_are_added_and_removed(tmp_path, body_template):
    prefix = "# Report\n\n## Findings\n\n"
    before_text = prefix + body_template.format(url="https://example.org/old")
    after_text = prefix + body_template.format(url="https://example.org/new")

    comparison = compare_report_texts(
        before_text,
        after_text,
        before=tmp_path / "before.md",
        after=tmp_path / "after.md",
    )

    assert {(change.kind, change.identity) for change in comparison.source_changes} == {
        ("removed", "url:https://example.org/old"),
        ("added", "url:https://example.org/new"),
    }
    assert comparison.has_changes


def test_comparison_and_formatting_preserve_input_bytes_offline(tmp_path, monkeypatch):
    before = tmp_path / "before.md"
    after = tmp_path / "after.md"
    before_bytes = "# 报告\r\n\r\n## 发现\r\n\r\n参见[研究](https://example.org/old)。\r\n".encode()
    after_bytes = "# 报告\r\n\r\n## 发现\r\n\r\n参见[研究](https://example.org/new)。\r\n".encode()
    before.write_bytes(before_bytes)
    after.write_bytes(after_bytes)

    def fail_if_network_is_used(*args, **kwargs):
        raise AssertionError("report comparison must remain offline")

    monkeypatch.setattr("socket.create_connection", fail_if_network_is_used)
    monkeypatch.setattr("urllib.request.urlopen", fail_if_network_is_used)
    monkeypatch.setattr("deep_research.citation_check.core.urlopen", fail_if_network_is_used)

    markdown = format_comparison_markdown(compare_reports(before, after))

    assert "https://example.org/old" in markdown
    assert "https://example.org/new" in markdown
    assert before.read_bytes() == before_bytes
    assert after.read_bytes() == after_bytes
