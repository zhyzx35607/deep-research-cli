from deep_research.report_matrix import generate_report_matrix


def _write_report(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_matrix_uses_union_of_topics_and_marks_missing_topics(tmp_path):
    first = _write_report(
        tmp_path,
        "first.md",
        "# First\n\n## Findings\n\nFirst report finding.\n",
    )
    second = _write_report(
        tmp_path,
        "second.md",
        "# Second\n\n## Risks\n\nSecond report risk.\n",
    )

    matrix = generate_report_matrix([first, second])

    rows = {line.split(" | ", 1)[0].removeprefix("| "): line for line in matrix.splitlines() if line.startswith("| ")}
    assert "Findings" in rows
    assert "Risks" in rows
    assert "本报告未设此主题。" in rows["Findings"]
    assert "本报告未设此主题。" in rows["Risks"]
    assert "First report finding." in matrix
    assert "Second report risk." in matrix


def test_matrix_places_each_reports_conclusion_and_sources_in_the_same_row(tmp_path):
    first = _write_report(
        tmp_path,
        "first.md",
        "# First\n\n## Findings\n\nFirst conclusion [1].\n\n"
        "## References\n\n[1] First source (https://example.org/first)\n",
    )
    second = _write_report(
        tmp_path,
        "second.md",
        "# Second\n\n## Findings\n\nSecond conclusion [2].\n\n"
        "## References\n\n[2] Second source (https://example.org/second)\n",
    )

    matrix = generate_report_matrix([first, second])
    findings_row = next(line for line in matrix.splitlines() if line.startswith("| Findings |"))

    assert "First conclusion [1]." in findings_row
    assert "First source (https://example.org/first)" in findings_row
    assert "Second conclusion [2]." in findings_row
    assert "Second source (https://example.org/second)" in findings_row


def test_matrix_preserves_report_conclusions_verbatim(tmp_path):
    original = "Conclusion with **bold** text, `code`, and [1]."
    report = _write_report(
        tmp_path,
        "report.md",
        f"# Report\n\n## Findings\n\n{original}\n",
    )

    matrix = generate_report_matrix([report])

    assert original in matrix


def test_matrix_marks_sections_without_citations(tmp_path):
    report = _write_report(
        tmp_path,
        "report.md",
        "# Report\n\n## Findings\n\nA conclusion without citations.\n",
    )

    matrix = generate_report_matrix([report])

    assert "**来源线索**：正文未标引用。" in matrix


def test_matrix_reports_citations_without_matching_reference_entries(tmp_path):
    report = _write_report(
        tmp_path,
        "report.md",
        "# Report\n\n## Findings\n\nA conclusion cites [missing-source].\n",
    )

    matrix = generate_report_matrix([report])

    assert "正文引用 [missing-source]，但未找到对应参考文献条目。" in matrix


def test_matrix_preserves_matching_reference_lines_verbatim(tmp_path):
    reference = "- [1] [Study title](https://example.org/study)"
    report = _write_report(
        tmp_path,
        "report.md",
        "# Report\n\n## Findings\n\nA conclusion cites [1].\n\n## References\n\n"
        f"{reference}\n",
    )

    matrix = generate_report_matrix([report])

    assert f"正文引用 [1]；参考文献原文：{reference}" in matrix


def test_matrix_is_a_horizontal_markdown_table_and_escapes_cell_pipes(tmp_path):
    first = _write_report(
        tmp_path,
        "first.md",
        "# First\n\n## Findings\n\nFirst | finding.\n",
    )
    second = _write_report(
        tmp_path,
        "second.md",
        "# Second\n\n## Findings\n\nSecond finding.\n",
    )

    matrix = generate_report_matrix([first, second])

    assert "| 主题 |" in matrix
    assert "first.md" in matrix
    assert "second.md" in matrix
    assert "First &#124; finding." in matrix
