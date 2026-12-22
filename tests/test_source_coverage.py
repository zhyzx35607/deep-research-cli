import json

import pytest

from deep_research.report_evidence_reader import load_report_evidence
from deep_research.source_coverage import (
    SourceCoverage,
    SourceCoverageCitation,
    SourceCoverageSource,
    check_source_coverage,
    render_claim_source_coverage,
    render_source_coverage_markdown,
)


def _write_sources(path, sources):
    path.write_text(
        json.dumps({"sources": sources}, ensure_ascii=False), encoding="utf-8"
    )


def _source(source_id, title):
    return {"id": source_id, "title": title, "url": "https://example.org/" + source_id}


def test_coverage_matches_source_ids_and_explicit_numbers_with_locations(tmp_path):
    report = tmp_path / "报告.md"
    sources_path = tmp_path / "研究.json"
    report.write_text(
        "# 概览\n\n中文结论引用 [source-a]。\n另一个结论 [2, source-a]。\n",
        encoding="utf-8",
    )
    _write_sources(
        sources_path,
        [
            _source("source-a", "来源甲"),
            {**_source("source-b", "来源乙"), "citation_number": 2},
        ],
    )

    result = check_source_coverage(report, sources_path)

    assert result.source_count == 2
    assert [item.source_id for item in result.used_citations] == [
        "source-a",
        "source-b",
        "source-a",
    ]
    assert result.missing_citations == ()
    assert result.unreferenced_sources == ()
    assert result.used_citations[0].citation_key == "source-a"
    assert result.used_citations[0].line == 3
    assert result.used_citations[0].column == 8
    assert result.used_citations[0].section == "概览"
    assert result.used_citations[0].context == "中文结论引用 [source-a]。"


def test_claim_source_coverage_uses_explicit_project_associations_only(tmp_path):
    project_path = tmp_path / "project.json"
    project_path.write_text(
        json.dumps(
            {
                "question": "测试 `项目`",
                "conclusions": [
                    {
                        "text": "已关联结论：多来源支持。",
                        "source_ids": ["source-a", "source-b"],
                    },
                    {"text": "正文有 [source-a]，但 JSON 没有来源关联。"},
                    {"text": "另一条未关联来源的结论。"},
                    {"text": "只有失效来源 ID。", "source_ids": ["removed-source"]},
                    {
                        "text": "既有有效来源，也有失效 ID。",
                        "source_ids": ["source-a", "missing-source"],
                    },
                ],
                "sources": [
                    {"id": "source-a", "title": "来源甲", "url": "https://example.org/a"},
                    {
                        "id": "source-b",
                        "title": "来源 *乙*",
                        "url": "https://example.org/b",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    reader = load_report_evidence(project_path)
    rendered = render_claim_source_coverage(reader)

    assert reader.conclusion(4).unresolved_source_ids == ("removed-source",)
    assert reader.conclusion(5).source_ids == ("source-a",)
    assert reader.conclusion(5).unresolved_source_ids == ("missing-source",)
    assert "项目：`project.json`" in rendered
    assert str(tmp_path) not in rendered
    assert "明确关联来源的结论 2 条" in rendered
    assert "未关联且未声明来源 ID 的结论 2 条" in rendered
    assert "含未解析来源 ID 的结论 2 条" in rendered
    assert r"正文有 \[source\-a\]，但 JSON 没有来源关联。" in rendered
    assert r"另一条未关联来源的结论。" in rendered
    assert rendered.count("未显式关联任何来源 ID。") == 2
    assert "。。" not in rendered
    assert "未解析来源 ID `removed-source`" in rendered
    assert "未解析来源 ID `missing-source`" in rendered
    assert "来源 ID `source-a`：来源甲；关联 2 条（结论 1、结论 5）。" in rendered
    assert "来源 ID `source-b`：来源 \\*乙\\*；关联 1 条（结论 1）。" in rendered
    assert "## 未关联且未声明来源 ID 的结论\n\n- 结论 2：" in rendered
    assert "结论 3：只有失效来源 ID。" not in rendered.split(
        "## 未关联且未声明来源 ID 的结论", maxsplit=1
    )[1].split("## 来源结论分布", maxsplit=1)[0]


def test_numeric_citations_use_sparse_explicit_numbers_not_source_positions(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text("引用 [42] 和 [7]，但 [1] 没有来源。\n", encoding="utf-8")
    _write_sources(
        sources_path,
        [
            {**_source("source-a", "来源甲"), "citation_number": 7},
            {**_source("source-b", "来源乙"), "report_number": "42"},
        ],
    )

    result = check_source_coverage(report, sources_path)

    assert [item.source_id for item in result.used_citations] == [
        "source-b",
        "source-a",
    ]
    assert [item.citation_key for item in result.missing_citations] == ["1"]
    assert result.unreferenced_sources == ()


def test_numeric_source_id_is_used_as_fallback_without_explicit_number(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text("引用 [17]。\n", encoding="utf-8")
    _write_sources(sources_path, [_source("17", "数字 ID 来源")])

    result = check_source_coverage(report, sources_path)

    assert [item.source_id for item in result.used_citations] == ["17"]
    assert result.missing_citations == ()


@pytest.mark.parametrize("target", ["https://example.org/right", "#source-right", "#ref-right"])
def test_linked_citation_target_takes_priority_over_saved_number(tmp_path, target):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text(f"明确引用 [7]({target})。\n", encoding="utf-8")
    _write_sources(
        sources_path,
        [
            {**_source("wrong", "同号来源"), "citation_number": 7},
            {**_source("right", "链接目标"), "citation_number": 42},
        ],
    )

    result = check_source_coverage(report, sources_path)

    assert [item.source_id for item in result.used_citations] == ["right"]
    assert result.missing_citations == ()
    assert [source.source_id for source in result.unreferenced_sources] == ["wrong"]


def test_bibliography_urls_match_saved_sources_and_locate_unused_entries(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text(
        "结论引用 [7]。\n\n## References\n\n"
        "[7] [Used](https://EXAMPLE.org/used/#details)\n"
        "[42] [Unused](https://example.org/unused)\n",
        encoding="utf-8",
    )
    _write_sources(
        sources_path,
        [_source("unused", "未引用来源"), _source("used", "已引用来源")],
    )

    result = check_source_coverage(report, sources_path)

    assert [item.source_id for item in result.used_citations] == ["used"]
    assert result.missing_citations == ()
    unused = result.unreferenced_sources[0]
    assert (unused.source_id, unused.citation_number, unused.report_line) == ("unused", "42", 6)
    assert "参考文献第 6 行" in render_source_coverage_markdown(result)


@pytest.mark.parametrize("linked", [False, True])
def test_bibliography_anchor_resolves_its_url_before_saved_numbers(tmp_path, linked):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    citation = "[7](#ref-paper)" if linked else "[7]"
    report.write_text(
        f"结论引用 {citation}。\n\n## References\n\n"
        '<a id="ref-paper"></a>\n[7] [Right](https://example.org/right)\n',
        encoding="utf-8",
    )
    _write_sources(
        sources_path,
        [
            {**_source("wrong", "同号来源"), "citation_number": 7},
            _source("right", "文献目标"),
        ],
    )

    result = check_source_coverage(report, sources_path)

    assert [item.source_id for item in result.used_citations] == ["right"]
    assert result.missing_citations == ()


@pytest.mark.parametrize("target", ["https://example.org/missing", "#source-missing"])
@pytest.mark.parametrize("in_bibliography", [False, True])
def test_missing_explicit_target_never_falls_back_to_saved_number(
    tmp_path, target, in_bibliography
):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    if in_bibliography:
        reference = (
            f"[7] [Missing]({target})"
            if not target.startswith("#")
            else '<a id="source-missing"></a>\n[7] Missing'
        )
        text = f"结论引用 [7]。\n\n## References\n\n{reference}\n"
    else:
        text = f"结论引用 [7]({target})。\n"
    report.write_text(text, encoding="utf-8")
    _write_sources(sources_path, [{**_source("known", "同号来源"), "citation_number": 7}])

    result = check_source_coverage(report, sources_path)

    assert result.used_citations == ()
    assert [item.citation_key for item in result.missing_citations] == ["7"]
    assert result.unreferenced_sources[0].report_line == 0


@pytest.mark.parametrize("in_bibliography", [False, True])
def test_duplicate_target_urls_remain_ambiguous_despite_matching_number(
    tmp_path, in_bibliography
):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    url = "https://example.org/shared"
    text = (
        f"引用 [7]。\n\n## References\n\n[7] [Shared]({url})\n"
        if in_bibliography
        else f"引用 [7]({url})。\n"
    )
    report.write_text(text, encoding="utf-8")
    _write_sources(
        sources_path,
        [
            {**_source("first", "来源甲"), "url": url, "citation_number": 7},
            {**_source("second", "来源乙"), "url": url + "/#copy"},
        ],
    )

    result = check_source_coverage(report, sources_path)

    assert result.used_citations == ()
    assert [item.citation_key for item in result.missing_citations] == ["7"]
    assert len(result.unreferenced_sources) == 2
    assert all(source.report_line == 0 for source in result.unreferenced_sources)


def test_duplicate_explicit_numbers_are_ambiguous(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text("无法唯一匹配 [3]。\n", encoding="utf-8")
    _write_sources(
        sources_path,
        [
            {**_source("source-a", "来源甲"), "citation_number": 3},
            {**_source("source-b", "来源乙"), "source_number": "3"},
        ],
    )

    result = check_source_coverage(report, sources_path)

    assert result.used_citations == ()
    assert [item.citation_key for item in result.missing_citations] == ["3"]
    assert [source.source_id for source in result.unreferenced_sources] == [
        "source-a",
        "source-b",
    ]


def test_conflicting_explicit_numbers_for_one_source_are_ambiguous(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text("Conflicting numbers [4] and [5].\n", encoding="utf-8")
    _write_sources(
        sources_path,
        [
            {
                **_source("source-a", "来源甲"),
                "citation_number": 4,
                "report_number": 5,
            }
        ],
    )

    result = check_source_coverage(report, sources_path)

    assert result.used_citations == ()
    assert [item.citation_key for item in result.missing_citations] == ["4", "5"]


def test_unreferenced_source_reports_unique_bibliography_number_and_line(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text(
        "# Report\n\nSupported claim [1].\nUnresolved claim [8].\n\n"
        "## References\n\n[1] Matched source\n[2] Unused source\n"
        "[8] Unresolved source\n",
        encoding="utf-8",
    )
    _write_sources(
        sources_path,
        [
            {**_source("saved-1", "Matched source"), "citation_number": 1},
            {**_source("saved-2", "Unused source"), "citation_number": 2},
        ],
    )

    result = check_source_coverage(report, sources_path)
    rendered = render_source_coverage_markdown(result)

    assert len(result.missing_citations) == 1
    assert result.missing_citations[0].citation_key == "8"
    assert result.missing_citations[0].line == 4
    assert len(result.unreferenced_sources) == 1
    unused = result.unreferenced_sources[0]
    assert (unused.source_id, unused.citation_number, unused.report_line) == (
        "saved-2",
        "2",
        9,
    )
    assert "`[2]`；来源 ID `saved-2`" in rendered
    assert "参考文献第 9 行" in rendered


def test_missing_citation_and_unreferenced_source_have_context_and_identifiers(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text("## 发现\n\n无法核实的说法 [unknown-id]。\n", encoding="utf-8")
    _write_sources(sources_path, [_source("saved-id", "未使用来源")])

    result = check_source_coverage(report, sources_path)
    rendered = render_source_coverage_markdown(result)

    assert len(result.missing_citations) == 1
    missing = result.missing_citations[0]
    assert (missing.citation_key, missing.line, missing.column, missing.section) == (
        "unknown-id",
        3,
        9,
        "发现",
    )
    assert missing.context == "无法核实的说法 [unknown-id]。"
    assert result.unreferenced_sources[0].source_id == "saved-id"
    assert "第 3 行第 9 列" in rendered
    assert "来源 ID `saved-id`" in rendered


def test_empty_report_and_zero_sources_render_readable_outcomes(tmp_path):
    report = tmp_path / "empty.md"
    sources_path = tmp_path / "empty.json"
    report.write_text("", encoding="utf-8")
    _write_sources(sources_path, [])

    result = check_source_coverage(report, sources_path)
    rendered = render_source_coverage_markdown(result)

    assert result.source_count == 0
    assert result.used_citations == ()
    assert result.missing_citations == ()
    assert result.unreferenced_sources == ()
    assert "报告中没有检测到引用。" in rendered
    assert "保存的研究 JSON 中没有来源。" in rendered


def test_markdown_renderer_folds_and_escapes_untrusted_fields():
    result = SourceCoverage(
        report_path="report\n`path`",
        sources_path="sources\n`path`",
        source_count=1,
        used_citations=(
            SourceCoverageCitation(
                citation="[used]",
                citation_key="key`\n## injected",
                line=1,
                column=1,
                section="Section\n# injected **heading** <script>",
                context="Text\n![image](javascript:alert(1)) <img>",
                source_id="source\n`id`",
                source_title="Title\n**bold** <script>",
            ),
        ),
        missing_citations=(
            SourceCoverageCitation(
                citation="[x](javascript:alert(1))\n<script>",
                citation_key="missing\n`key`",
                line=2,
                column=3,
                section="Missing\nsection",
                context="Missing\ncontext <b>unsafe</b>",
            ),
        ),
        unreferenced_sources=(
            SourceCoverageSource(
                source_id="unused\n`id`",
                title="Unused\n[link](javascript:alert(1)) <svg>",
                citation_number="17",
                report_line=4,
            ),
        ),
    )

    rendered = render_source_coverage_markdown(result)

    assert "报告：`` report `path` ``" in rendered
    assert "来源清单：`` sources `path` ``" in rendered
    assert "``key` ## injected``" in rendered
    assert "章节“Section \\# injected \\*\\*heading\\*\\* &lt;script&gt;”" in rendered
    assert "上下文：Text \\!\\[image\\]\\(javascript:alert\\(1\\)\\) &lt;img&gt;" in rendered
    assert "来源 ID `` source `id` ``" in rendered
    assert "Title \\*\\*bold\\*\\* &lt;script&gt;" in rendered
    assert "\\[x\\]\\(javascript:alert\\(1\\)\\) &lt;script&gt;" in rendered
    assert "unused `id`" in rendered
    assert "Unused \\[link\\]\\(javascript:alert\\(1\\)\\) &lt;svg&gt;" in rendered
    assert "\n# injected" not in rendered
    assert "<script>" not in rendered


def test_citations_in_code_and_references_are_not_counted_as_uses(tmp_path):
    report = tmp_path / "report.md"
    sources_path = tmp_path / "sources.json"
    report.write_text(
        "正文引用 [source-a]。\n\n`[missing-inline]`\n\n## References\n\n"
        "[missing-reference] 未匹配的参考文献。\n",
        encoding="utf-8",
    )
    _write_sources(sources_path, [_source("source-a", "来源甲")])

    result = check_source_coverage(report, sources_path)

    assert len(result.used_citations) == 1
    assert result.missing_citations == ()
    assert result.unreferenced_sources == ()
