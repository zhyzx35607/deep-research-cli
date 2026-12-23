import json
from dataclasses import replace
from pathlib import Path

import pytest

from deep_research.saved_report_search import SavedReportMatch, search_saved_reports


def _write_report(
    path: Path,
    *,
    conclusion: str = "",
    excerpt: str = "",
    title: str = "来源",
    run_id: str = "",
    question: str = "",
) -> None:
    project = {
        "run_id": run_id,
        "question": question,
        "conclusions": [{"text": conclusion}] if conclusion else [],
        "sources": [
            {
                "id": "source-1",
                "title": title,
                "url": "https://example.org/source",
                "text": excerpt,
            }
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")


def test_search_matches_chinese_conclusions_findings_and_saved_citations(tmp_path):
    path = tmp_path / "reports" / "nested" / "报告.json"
    _write_report(
        path,
        conclusion="结论记录了蓝色遮阳棚带来的变化。",
        excerpt="现场摘录：蓝色遮阳棚下较为凉爽。",
        title="中文观察记录",
    )
    before = path.read_bytes()

    matches = search_saved_reports(path.parents[1], "蓝色遮阳棚")

    assert matches == (
        SavedReportMatch(
            path=path.resolve(),
            section="结论",
            number=1,
            context="结论记录了蓝色遮阳棚带来的变化。",
            run_id="报告",
            line_number=1,
        ),
        SavedReportMatch(
            path=path.resolve(),
            section="发现",
            number=1,
            context="现场摘录：蓝色遮阳棚下较为凉爽。",
            run_id="报告",
            citation_numbers=(1,),
            line_number=1,
            source_clues=("[1] [中文观察记录](<https://example.org/source>)",),
        ),
        SavedReportMatch(
            path=path.resolve(),
            section="引用",
            number=1,
            context="现场摘录：蓝色遮阳棚下较为凉爽。",
            title="中文观察记录",
            run_id="报告",
            citation_numbers=(1,),
            line_number=1,
            source_clues=("[1] [中文观察记录](<https://example.org/source>)",),
        ),
    )
    assert path.read_bytes() == before


def test_citation_number_one_is_scoped_to_each_report_path_and_title(tmp_path):
    first = tmp_path / "reports" / "报告甲.json"
    second = tmp_path / "reports" / "nested" / "报告甲.json"
    _write_report(
        first,
        excerpt="报告甲的本地摘录包含目标词。",
        title="甲来源",
        run_id="run-a",
        question="甲研究标题",
    )
    _write_report(
        second,
        excerpt="报告乙的本地摘录包含目标词。",
        title="乙来源",
        run_id="run-b",
        question="乙研究标题",
    )

    citations = [
        match
        for match in search_saved_reports(tmp_path / "reports", "目标词")
        if match.section == "引用"
    ]

    citations_by_title = {match.title: match for match in citations}
    assert set(citations_by_title) == {"甲来源", "乙来源"}
    assert (citations_by_title["甲来源"].path, citations_by_title["甲来源"].number) == (
        first.resolve(),
        1,
    )
    assert (citations_by_title["乙来源"].path, citations_by_title["乙来源"].number) == (
        second.resolve(),
        1,
    )
    assert "报告甲" in citations_by_title["甲来源"].context
    assert "报告乙" in citations_by_title["乙来源"].context
    assert citations_by_title["甲来源"].run_id == "run-a"
    assert citations_by_title["甲来源"].report_title == "甲研究标题"
    assert citations_by_title["乙来源"].run_id == "run-b"
    assert citations_by_title["乙来源"].report_title == "乙研究标题"
    assert all(match.citation_numbers == (1,) for match in citations)
    assert citations_by_title["甲来源"].source_clues == (
        "[1] [甲来源](<https://example.org/source>)",
    )
    assert citations_by_title["乙来源"].source_clues == (
        "[1] [乙来源](<https://example.org/source>)",
    )


@pytest.mark.parametrize("title_field", ("question", "topic", "query", "name", "title"))
def test_search_matches_saved_title_without_borrowing_report_citations(tmp_path, title_field):
    path = tmp_path / "title.json"
    path.write_text(
        json.dumps(
            {
                "id": "saved-title-id",
                title_field: "仅出现在标题的珊瑚档案",
                "sources": [
                    {
                        "id": "unrelated",
                        "title": "无关来源",
                        "url": "https://example.org/unrelated",
                        "text": "正文与标题关键词无关。",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    assert search_saved_reports(tmp_path, "珊瑚档案") == (
        SavedReportMatch(
            path=path.resolve(),
            section="标题",
            number=0,
            context="仅出现在标题的珊瑚档案",
            run_id="saved-title-id",
            report_title="仅出现在标题的珊瑚档案",
            line_number=1,
        ),
    )


def test_search_preserves_only_each_conclusions_explicit_local_citations(tmp_path):
    path = tmp_path / "report.json"
    path.write_text(
        json.dumps(
            {
                "run_id": "linked-run",
                "question": "来源关联审计",
                "conclusions": [
                    {
                        "text": "目标片段仅指向第二来源。",
                        "source_ids": ["second", "other-report", "second"],
                    },
                    {"text": "目标片段仅指向第一来源。", "source_id": "first"},
                    {"text": "目标片段没有标注引用。"},
                    {"text": "目标片段的引用不属于当前报告。", "source_id": "other-report"},
                ],
                "sources": [
                    {
                        "id": source_id,
                        "title": f"{source_id} 来源",
                        "url": f"https://example.org/{source_id}",
                        "text": f"{source_id} 已保存证据原文。",
                    }
                    for source_id in ("first", "second")
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "other.json").write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "other-report",
                        "title": "其他报告的来源",
                        "url": "https://example.org/other",
                        "text": "不能借给当前报告的原文。",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "目标片段")

    assert [match.section for match in matches] == ["结论"] * 4
    assert [match.number for match in matches] == [1, 2, 3, 4]
    assert [match.citation_numbers for match in matches] == [(2,), (1,), (), ()]
    assert [match.source_clues for match in matches] == [
        ("[2] [second 来源](<https://example.org/second>)",),
        ("[1] [first 来源](<https://example.org/first>)",),
        (),
        (),
    ]
    assert all(match.path == path.resolve() for match in matches)
    assert all(match.run_id == "linked-run" for match in matches)
    assert all(match.report_title == "来源关联审计" for match in matches)


def test_search_keeps_unlinked_saved_findings_without_inheriting_sources(tmp_path):
    path = tmp_path / "notes.json"
    path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "unrelated",
                        "title": "不能借用的来源",
                        "url": "https://example.org/unrelated",
                        "text": "另一个议题的原文。",
                    }
                ],
                "resume_session": {
                    "question_tree": {"questions": [{"id": "question-1", "text": "现场笔记"}]},
                    "notes": [{"question_id": "question-1", "text": "未引用发现词仍须可检索。"}],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "未引用发现词")

    assert len(matches) == 1
    assert matches[0].section == "发现"
    assert matches[0].context == "现场笔记：未引用发现词仍须可检索。"
    assert matches[0].citation_numbers == ()
    assert matches[0].source_clues == ()


def test_search_filters_by_record_id_or_path_and_limits_hits_in_stable_order(tmp_path):
    reports = tmp_path / "reports"
    first = reports / "first.json"
    second = reports / "nested" / "second.json"
    _write_report(
        first,
        conclusion="共同关键词的甲结论。",
        excerpt="共同关键词的甲原文。",
        run_id="run-a",
        question="共同关键词的甲标题",
    )
    _write_report(
        second,
        conclusion="共同关键词的乙结论。",
        excerpt="共同关键词的乙原文。",
        run_id="run-b",
        question="共同关键词的乙标题",
    )

    all_matches = search_saved_reports(reports, "共同关键词")
    second_matches = tuple(match for match in all_matches if match.path == second.resolve())

    assert {match.run_id for match in all_matches} == {"run-a", "run-b"}
    assert len(second_matches) == 4
    for selector in ("run-b", second.resolve(), Path("nested/second.json")):
        assert search_saved_reports(reports, "共同关键词", run=selector) == second_matches
        assert (
            search_saved_reports(reports, "共同关键词", run=selector, limit=2)
            == second_matches[:2]
        )
    assert search_saved_reports(reports, "共同关键词", limit=3) == all_matches[:3]


def test_search_rejects_missing_or_ambiguous_record_ids_in_chinese(tmp_path):
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    _write_report(first, conclusion="目标词。", run_id="duplicate")
    _write_report(second, conclusion="目标词。", run_id="duplicate")

    with pytest.raises(ValueError, match="未找到研究记录"):
        search_saved_reports(tmp_path, "目标词", run="missing")
    with pytest.raises(ValueError, match="记录 ID 不唯一"):
        search_saved_reports(tmp_path, "目标词", run="duplicate")
    assert search_saved_reports(tmp_path, "目标词", run=second)[0].path == second.resolve()


def test_search_casefolds_unicode_without_changing_original_context(tmp_path):
    path = tmp_path / "unicode.json"
    _write_report(path, conclusion="前" * 80 + "Straße" + "后" * 80)

    matches = search_saved_reports(tmp_path, "  STRASSE  ")

    assert len(matches) == 1
    assert matches[0].context == "…" + "前" * 60 + "Straße" + "后" * 60 + "…"

    _write_report(path, conclusion="ß")
    assert search_saved_reports(tmp_path, "s") == ()
    assert search_saved_reports(tmp_path, "SS")[0].context == "ß"


def test_search_returns_empty_tuple_when_no_saved_text_matches(tmp_path):
    _write_report(
        tmp_path / "reports" / "report.json",
        conclusion="这里没有搜索目标。",
        excerpt="已保存的中文原文。",
    )

    assert search_saved_reports(tmp_path / "reports", "不存在的词") == ()


def test_search_reports_physical_lines_in_multiline_json(tmp_path):
    path = tmp_path / "multiline.json"
    path.write_text(
        json.dumps(
            {
                "run_id": "multiline-run",
                "question": "章节标题关键词",
                "conclusions": [{"text": "结论关键词"}],
                "sources": [
                    {
                        "id": "source-1",
                        "title": "来源",
                        "url": "https://example.org/source",
                        "text": "原文关键词",
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "关键词")

    assert [(match.section, match.line_number) for match in matches] == [
        ("标题", 3),
        ("结论", 6),
        ("发现", 14),
        ("引用", 14),
    ]


def test_search_reports_originating_lines_when_unrelated_fields_duplicate_text(tmp_path):
    path = tmp_path / "multiline-duplicates.json"
    path.write_text(
        json.dumps(
            {
                "run_id": "multiline-duplicates-run",
                "unrelated_metadata": {
                    "title": "章节标题关键词",
                    "conclusion": "结论关键词",
                    "source": "原文关键词",
                },
                "question": "章节标题关键词",
                "conclusions": [{"text": "结论关键词"}],
                "sources": [
                    {
                        "id": "source-1",
                        "title": "来源",
                        "url": "https://example.org/source",
                        "text": "原文关键词",
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "关键词")

    assert [(match.section, match.line_number) for match in matches] == [
        ("标题", 8),
        ("结论", 11),
        ("发现", 19),
        ("引用", 19),
    ]


def test_search_preserves_json_conclusion_origin_after_skipped_items(tmp_path):
    path = tmp_path / "filtered-conclusions.json"
    path.write_text(
        json.dumps(
            {
                "sources": [],
                "conclusions": [
                    {"text": {"unrelated": "目标结论"}},
                    {"text": "目标结论"},
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "目标")

    assert [(match.section, match.number, match.line_number) for match in matches] == [
        ("结论", 1, 10),
    ]


def test_search_uses_resume_answer_line_for_fallback_citation(tmp_path):
    path = tmp_path / "resume-answer.json"
    path.write_text(
        json.dumps(
            {
                "sources": [{"id": "s1", "title": "来源甲", "url": "", "text": ""}],
                "resume_session": {
                    "question_tree": {
                        "questions": [
                            {
                                "id": "q1",
                                "text": "问题",
                                "status": "answered",
                                "evidence": [],
                            }
                        ]
                    },
                    "notes": [
                        {
                            "question_id": "q1",
                            "text": "目标答案内容",
                            "source_ids": ["s1"],
                        }
                    ],
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "目标")

    assert [
        (match.section, match.number, match.line_number, match.citation_numbers)
        for match in matches
    ] == [
        ("发现", 1, 24, (1,)),
        ("引用", 1, 24, (1,)),
    ]


def test_search_handles_structured_source_text_when_resolving_saved_note_evidence(tmp_path):
    path = tmp_path / "structured-source-text.json"
    path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "s1",
                        "title": "来源甲",
                        "url": "",
                        "text": "",
                        "content": {"text": {"raw": "不是可引用的原文"}},
                    }
                ],
                "resume_session": {
                    "question_tree": {
                        "questions": [
                            {
                                "id": "q1",
                                "text": "问题",
                                "status": "answered",
                                "evidence": [],
                            }
                        ]
                    },
                    "notes": [
                        {
                            "question_id": "q1",
                            "text": "目标笔记内容",
                            "source_ids": ["s1"],
                        }
                    ],
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "目标笔记")

    assert [(match.section, match.context) for match in matches] == [
        ("发现", "问题：目标笔记内容"),
        ("引用", "目标笔记内容"),
    ]


def test_search_uses_pdf_quote_line_not_other_citation_finding(tmp_path):
    path = tmp_path / "pdf-quotes.json"
    path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "s1",
                        "title": "来源甲",
                        "url": "",
                        "text": "",
                        "source_type": "local_pdf",
                        "pages": [{"number": 1, "text": "另一段引文。目标引文。"}],
                    }
                ],
                "local_pdf_citations": [
                    {
                        "source_id": "s1",
                        "page": 1,
                        "quote": "另一段引文",
                        "finding": "包含目标引文的发现",
                    },
                    {
                        "source_id": "s1",
                        "page": 1,
                        "quote": "目标引文",
                        "finding": "另一项发现",
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "目标")

    assert [(match.section, match.number, match.line_number) for match in matches] == [
        ("发现", 1, 22),
        ("引用", 1, 27),
    ]


def test_search_keeps_json_origin_of_deduplicated_source_finding(tmp_path):
    path = tmp_path / "deduplicated-findings.json"
    path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "s1",
                        "title": "来源甲",
                        "url": "",
                        "text": "目标数据可以稳定运行。",
                    },
                    {"id": "s2", "title": "来源乙", "url": "", "text": ""},
                ],
                "resume_session": {
                    "question_tree": {
                        "questions": [
                            {"id": "q1", "status": "answered", "evidence": []}
                        ]
                    },
                    "notes": [
                        {
                            "question_id": "q1",
                            "text": "目标数据可以稳定运行。",
                            "source_ids": ["s2"],
                        }
                    ],
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "目标")

    assert [
        (match.section, match.number, match.line_number, match.citation_numbers)
        for match in matches
    ] == [
        ("发现", 1, 7, (1,)),
        ("引用", 1, 7, (1,)),
    ]


def test_searches_markdown_with_sections_lines_path_filter_and_without_modifying_files(
    tmp_path,
):
    reports = tmp_path / "reports"
    first = reports / "first.md"
    second = reports / "nested" / "second.markdown"
    first.parent.mkdir(parents=True)
    second.parent.mkdir(parents=True)
    first.write_text(
        "# 城市观察\n\n现场记录\n\n## 结论\n"
        "蓝色遮阳棚让入口更凉爽。\n\n## 证据\n"
        "记录了蓝色遮阳棚安装前后的温度。\n",
        encoding="utf-8",
    )
    second.write_text(
        "海边微气候\n===\n\n## 观察\n记录到蓝色遮阳棚的效果。\n",
        encoding="utf-8",
    )
    before = {path: path.read_bytes() for path in (first, second)}

    matches = search_saved_reports(reports, "蓝色遮阳棚")

    assert [
        (match.path, match.report_title, match.section, match.line_number, match.is_markdown)
        for match in matches
    ] == [
        (first.resolve(), "城市观察", "结论", 6, True),
        (first.resolve(), "城市观察", "证据", 9, True),
        (second.resolve(), "海边微气候", "观察", 5, True),
    ]
    assert search_saved_reports(reports, "蓝色遮阳棚", run="nested/second.markdown") == (
        matches[2],
    )
    assert search_saved_reports(reports, "蓝色遮阳棚", limit=1) == matches[:1]
    assert {path: path.read_bytes() for path in (first, second)} == before


@pytest.mark.parametrize("heading", ("# 研究记录", "研究记录\n==="))
def test_markdown_search_uses_report_heading_for_matches_in_preamble(tmp_path, heading):
    report = tmp_path / "report.md"
    report.write_text(
        f"目标关键词出现在导语。\n\n{heading}\n\n## 分析\n目标关键词出现在结尾。\n",
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "目标关键词")

    assert len(matches) == 2
    assert [match.report_title for match in matches] == ["研究记录", "研究记录"]
    assert [match.section for match in matches] == ["正文", "分析"]


def test_markdown_search_keeps_literal_phrases_and_context_within_directory(tmp_path):
    reports = tmp_path / "reports"
    report = reports / "nested" / "report.md"
    report.parent.mkdir(parents=True)
    hit_line = "现场记录了 Straße [A]. 的结果。"
    report.write_text(
        "# 研究记录\n"
        "## 微气候\n"
        "较远的前文。\n\n"
        "紧邻的前文。\n"
        f"{hit_line}\n"
        "紧邻的后文。\n"
        "第二行后文。\n"
        "较远的后文。\n"
        "现场记录了 Straße 的结果 [A].\n"
        "现场记录了 Straße Ax 的结果。\n",
        encoding="utf-8",
    )
    outside = tmp_path / "outside.md"
    outside.write_text(f"{hit_line}\n", encoding="utf-8")
    (reports / "outside-link.md").symlink_to(outside)
    phrase = "STRASSE [A]."

    (match,) = search_saved_reports(reports, phrase)

    assert (match.path, match.section, match.line_number) == (report.resolve(), "微气候", 6)
    assert match.context == f"紧邻的前文。\n{hit_line}\n紧邻的后文。"
    assert search_saved_reports(reports, phrase, context_lines=0) == (
        replace(match, context=hit_line),
    )
    assert search_saved_reports(reports, phrase, context_lines=2) == (
        replace(match, context=f"\n紧邻的前文。\n{hit_line}\n紧邻的后文。\n第二行后文。"),
    )


def test_markdown_sources_follow_citations_within_the_same_multiline_paragraph(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(
        "# 多行段落\n\n"
        "段落目标：引用之前的一行。\n"
        "这一行标注本段来源。[1](#source-local)\n"
        "段落目标：引用之后的一行。\n\n"
        "## 参考文献\n\n"
        '<a id="source-local"></a>\n'
        "[1]. [同段来源](<https://example.org/local>)\n",
        encoding="utf-8",
    )
    before = report.read_bytes()

    matches = search_saved_reports(tmp_path, "段落目标")

    assert [match.line_number for match in matches] == [3, 5]
    assert [match.source_clues for match in matches] == [
        ("[1] [同段来源](<https://example.org/local>)",),
        ("[1] [同段来源](<https://example.org/local>)",),
    ]
    assert report.read_bytes() == before


@pytest.mark.parametrize(
    "body",
    (
        "已引用的独立段落。[1](#source-local)\n\n边界目标：没有引用。\n",
        "已引用的章节。[1](#source-local)\n## 新章节\n边界目标：没有引用。\n",
        "- 已引用的列表项。[1](#source-local)\n- 边界目标：独立列表项。\n",
    ),
    ids=("blank-line", "heading", "separate-list-item"),
)
def test_markdown_sources_do_not_cross_paragraph_or_item_boundaries(tmp_path, body):
    report = tmp_path / "report.md"
    report.write_text(
        "# 引用边界\n\n"
        + body
        + "\n## 参考文献\n\n"
        '<a id="source-local"></a>\n'
        "[1]. [其他片段来源](<https://example.org/unrelated>)\n",
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "边界目标")

    assert len(matches) == 1
    assert matches[0].source_clues == ()


@pytest.mark.parametrize(
    ("citation", "references"),
    (
        (
            "[1]",
            (
                "[1]. [第一来源](<https://example.org/first>)\n"
                "[1]. [第二来源](<https://example.org/second>)\n"
            ),
        ),
        (
            "[1](#source-shared)",
            (
                '<a id="source-shared"></a>\n'
                "[1]. [第一来源](<https://example.org/first>)\n"
                '<a id="source-shared"></a>\n'
                "[2]. [第二来源](<https://example.org/second>)\n"
            ),
        ),
    ),
    ids=("duplicate-number", "duplicate-anchor"),
)
def test_markdown_sources_do_not_guess_ambiguous_references(tmp_path, citation, references):
    report = tmp_path / "report.md"
    report.write_text(
        f"# 歧义引用\n\n歧义目标：不能猜测来源。{citation}\n\n"
        f"## 参考文献\n\n{references}",
        encoding="utf-8",
    )

    matches = search_saved_reports(tmp_path, "歧义目标")

    assert len(matches) == 1
    assert len(matches[0].source_clues) == 1
    clue = matches[0].source_clues[0]
    assert "引用 [1]" in clue
    assert "存在冲突" in clue
    assert "无法唯一关联来源链接" in clue
    assert "https://example.org/first" not in clue
    assert "https://example.org/second" not in clue


def test_markdown_horizontal_rule_after_blank_line_does_not_change_section(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(
        "# 城市观察\n\n背景说明\n\n---\n目标词出现在正文。\n",
        encoding="utf-8",
    )

    match = search_saved_reports(tmp_path, "目标词")[0]

    assert match.report_title == "城市观察"
    assert match.section == "城市观察"
    assert match.line_number == 6


def test_markdown_fence_closes_only_with_a_long_enough_delimiter_line(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(
        "# 城市观察\n"
        "````python\n"
        "# 代码标题\n"
        "```\n"
        "## 仍在代码块\n"
        "```` trailing text\n"
        "```\n"
        "````\n"
        "## 结论\n"
        "目标词出现在结论。\n",
        encoding="utf-8",
    )

    match = search_saved_reports(tmp_path, "目标词")[0]

    assert match.report_title == "城市观察"
    assert match.section == "结论"
    assert match.line_number == 10


def test_search_limit_applies_after_json_and_markdown_matches_are_combined(tmp_path):
    reports = tmp_path / "reports"
    report = reports / "report.json"
    markdown = reports / "notes.md"
    _write_report(report, conclusion="共同目标词出现在 JSON。")
    markdown.write_text("# 记录\n共同目标词出现在 Markdown。\n", encoding="utf-8")

    matches = search_saved_reports(reports, "共同目标词")

    assert [match.path for match in matches] == [report.resolve(), markdown.resolve()]
    assert search_saved_reports(reports, "共同目标词", limit=1) == matches[:1]


def test_search_excludes_files_outside_the_requested_directory(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    _write_report(
        tmp_path / "outside.json",
        conclusion="目录外的唯一搜索词。",
    )
    (reports / "outside-link.json").symlink_to(tmp_path / "outside.json")
    (reports / "broken-link.json").symlink_to(tmp_path / "missing.json")

    assert search_saved_reports(reports, "唯一搜索词") == ()
    with pytest.raises(ValueError, match="未找到研究记录"):
        search_saved_reports(reports, "唯一搜索词", run=tmp_path / "outside.json")


def test_search_skips_invalid_records_and_deduplicates_local_symlinks(tmp_path):
    report = tmp_path / "report.json"
    _write_report(report, conclusion="有效报告的目标词。")
    (tmp_path / "alias.json").symlink_to(report)
    (tmp_path / "malformed.json").write_text("{broken", encoding="utf-8")
    (tmp_path / "not-report.json").write_text('{"sources": "invalid"}', encoding="utf-8")

    matches = search_saved_reports(tmp_path, "目标词")

    assert len(matches) == 1
    assert matches[0].path == report.resolve()


@pytest.mark.parametrize("limit", (0, -1, True, 1.5, "2"))
def test_search_rejects_nonpositive_or_noninteger_limits(tmp_path, limit):
    with pytest.raises(ValueError, match="正整数"):
        search_saved_reports(tmp_path, "关键词", limit=limit)


@pytest.mark.parametrize("context_lines", (-1, True, 1.5, "2"))
def test_search_rejects_negative_or_noninteger_context_lines(tmp_path, context_lines):
    with pytest.raises(ValueError, match="上下文行数必须是非负整数"):
        search_saved_reports(tmp_path, "关键词", context_lines=context_lines)


def test_search_validates_keyword_and_directory_in_chinese(tmp_path):
    with pytest.raises(ValueError, match="搜索词不能为空"):
        search_saved_reports(tmp_path, "   ")

    with pytest.raises(TypeError, match="搜索词必须是文本"):
        search_saved_reports(tmp_path, None)

    with pytest.raises(ValueError, match="报告目录不存在"):
        search_saved_reports(tmp_path / "missing", "关键词")
