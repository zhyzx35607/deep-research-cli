from deep_research.report_comparison import (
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
    assert comparison.paragraph_changes[1].before == "A paragraph to remove."
    assert comparison.paragraph_changes[2].after == "A newly added paragraph."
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
    assert "> Old wording." in markdown
    assert "> New wording." in markdown

    unchanged = _write_report(tmp_path, "unchanged.md", "# Report\n\nOld wording.\n")
    no_changes = format_comparison_markdown(compare_reports(before, unchanged))
    assert f"- 对比前：`{before}`" in no_changes
    assert f"- 对比后：`{unchanged}`" in no_changes
    assert "比较方向：对比前（较早版本） → 对比后（较新版本）" in no_changes
    assert "文本变化不自动代表事实已被修正" in no_changes
    assert no_changes.endswith("未发现文本或来源变化。\n")
