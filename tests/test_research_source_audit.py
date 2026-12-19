import socket
import urllib.request
from pathlib import Path

import pytest

from deep_research.research_source_audit import (
    DuplicateSource,
    ReportParagraph,
    SourceLink,
    audit_reports,
    render_markdown,
)


def _write_report(tmp_path: Path, name: str, markdown: str) -> Path:
    report = tmp_path / name
    report.write_text(markdown, encoding="utf-8")
    return report


def test_audit_collects_links_from_markdown_references_autolinks_and_bare_urls(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "来源形式.md",
        "# 来源形式\n\n"
        "[行内来源](https://example.org/inline)\n\n"
        "[参考来源][study]\n\n"
        "<https://example.org/autolink>\n\n"
        "https://example.org/bare\n\n"
        "[study]: https://example.org/reference\n",
    )

    result = audit_reports([report])

    assert result.report_paths == (str(report),)
    assert [(link.title, link.url, link.line) for link in result.links] == [
        ("行内来源", "https://example.org/inline", 3),
        ("https://example.org/autolink", "https://example.org/autolink", 7),
        ("https://example.org/bare", "https://example.org/bare", 9),
        ("study", "https://example.org/reference", 11),
    ]
    assert all(link.report_path == str(report) for link in result.links)
    assert all(link.section == "来源形式" for link in result.links)
    assert result.links[0].context == "[行内来源](https://example.org/inline)"
    assert result.report_count == 1
    assert result.link_count == result.source_count == 4
    assert result.duplicate_count == result.unlinked_paragraph_count == 0


def test_audit_groups_duplicate_sources_across_reports_and_preserves_locations(tmp_path: Path):
    first_report = _write_report(
        tmp_path,
        "甲.md",
        "# 甲报告\n\n## 发现\n\n"
        "[首发](https://Example.org:443/study/#overview)\n\n"
        "[同份报告复用](https://example.org/study)\n",
    )
    second_report = _write_report(
        tmp_path,
        "乙.md",
        "# 乙报告\n\n## 讨论\n\n"
        "[跨报告复用](https://EXAMPLE.org/study/#methods)\n\n"
        "[不同查询](https://example.org/study?edition=2)\n",
    )

    result = audit_reports(report for report in (first_report, second_report))

    assert result.report_paths == (str(first_report), str(second_report))
    assert result.report_count == 2
    assert result.link_count == 4
    assert result.source_count == 2
    assert result.duplicate_count == 1
    assert result.duplicate_sources == (
        DuplicateSource("https://example.org/study", result.links[:3]),
    )
    assert [(link.report_path, link.line, link.section) for link in result.links] == [
        (str(first_report), 5, "发现"),
        (str(first_report), 7, "发现"),
        (str(second_report), 5, "讨论"),
        (str(second_report), 7, "讨论"),
    ]
    assert [link.url for link in result.duplicate_sources[0].links] == [
        "https://Example.org:443/study/#overview",
        "https://example.org/study",
        "https://EXAMPLE.org/study/#methods",
    ]
    assert result.unlinked_paragraphs == ()


@pytest.mark.parametrize(
    ("first_url", "second_url", "normalized_url"),
    [
        (
            "http://EXAMPLE.org:80/source/",
            "http://example.org/source#details",
            "http://example.org/source",
        ),
        ("https://example.org:443/", "https://EXAMPLE.org#summary", "https://example.org"),
    ],
)
def test_audit_normalizes_default_ports_hosts_fragments_and_trailing_slashes(
    tmp_path: Path, first_url: str, second_url: str, normalized_url: str
):
    report = _write_report(
        tmp_path, "duplicates.md", f"[First]({first_url})\n\n[Second]({second_url})\n"
    )

    result = audit_reports([report])

    assert result.source_count == 1
    assert result.duplicate_sources == (DuplicateSource(normalized_url, result.links),)


def test_audit_keeps_different_queries_ports_and_schemes_as_distinct_sources(tmp_path: Path):
    urls = (
        "https://example.org/study?edition=1",
        "https://example.org/study?edition=2",
        "https://example.org:8443/study?edition=1",
        "http://example.org/study?edition=1",
    )
    report = _write_report(tmp_path, "distinct.md", "\n\n".join(urls))

    result = audit_reports([report])

    assert tuple(link.url for link in result.links) == urls
    assert result.source_count == 4
    assert result.duplicate_sources == ()


def test_audit_locates_unlinked_paragraphs_and_list_items_by_section(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "paragraphs.md",
        "Opening observation.\n"
        "Continued on the next line.\n\n"
        "## 结果\n\n"
        "有来源的结论见[观测](https://example.org/observation)。\n"
        "同一段落继续说明。\n\n"
        "仍需确认的结论。\n"
        "补充现场情况。\n\n"
        "- 待补链接的事项。\n"
        "- 有来源的事项见[资料](https://example.org/list)。\n\n"
        "附录\n----\n\n"
        "附录中的无链接段落。\n",
    )

    result = audit_reports([report])

    assert result.unlinked_paragraph_count == 4
    assert result.unlinked_paragraphs == (
        ReportParagraph(
            str(report), 1, "正文", "Opening observation. Continued on the next line."
        ),
        ReportParagraph(str(report), 9, "结果", "仍需确认的结论。 补充现场情况。"),
        ReportParagraph(str(report), 12, "结果", "- 待补链接的事项。"),
        ReportParagraph(str(report), 18, "附录", "附录中的无链接段落。"),
    )


def test_audit_resolves_reference_uses_without_counting_them_as_duplicate_declarations(
    tmp_path: Path,
):
    report = _write_report(
        tmp_path,
        "references.md",
        "# References\n\n"
        "Named reference [Visible label][ Study   KEY ].\n\n"
        "Collapsed reference [Study KEY][].\n\n"
        "Shortcut reference [Study KEY].\n\n"
        "Unresolved reference [missing].\n\n"
        '[study key]: <https://example.org/reference> "Study"\n',
    )

    result = audit_reports([report])

    assert result.links == (
        SourceLink(
            str(report),
            11,
            "study key",
            "https://example.org/reference",
            "References",
            '[study key]: <https://example.org/reference> "Study"',
        ),
    )
    assert result.duplicate_sources == ()
    assert result.unlinked_paragraphs == (
        ReportParagraph(str(report), 9, "References", "Unresolved reference [missing]."),
    )


def test_audit_ignores_code_images_comments_and_non_http_links(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "ignored.md",
        "# Sample\n\n"
        "`[inline](https://example.org/inline)`\n\n"
        "````md\n[fenced](https://example.org/fenced)\n````\n\n"
        "~~~md\nhttps://example.org/tilde\n~~~\n\n"
        "    [indented](https://example.org/indented)\n\n"
        "<!-- Hidden [comment](https://example.org/comment)\n"
        "continued https://example.org/hidden -->\n\n"
        "![image](https://example.org/image)\n\n"
        "[local](./notes.md) [email](mailto:team@example.org) "
        "[unsafe](javascript:alert) [ftp](ftp://example.org/file)\n\n"
        "[kept](https://example.org/kept)\n",
    )

    result = audit_reports([report])

    assert [(link.title, link.url) for link in result.links] == [
        ("kept", "https://example.org/kept"),
    ]


def test_audit_skips_blockquote_fences_and_multiline_inline_code(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "code-blocks.md",
        "# 代码示例\n\n"
        "> ```text\n"
        "> https://example.org/blockquote-code\n"
        "> ```\n\n"
        "`\n"
        "https://example.org/multiline-code\n"
        "`\n\n"
        "真实来源见[资料](https://example.org/real)。\n",
    )

    result = audit_reports([report])

    assert result.links == (
        SourceLink(
            str(report),
            11,
            "资料",
            "https://example.org/real",
            "代码示例",
            "真实来源见[资料](https://example.org/real)。",
        ),
    )
    assert result.unlinked_paragraphs == ()


def test_audit_keeps_links_in_four_space_continuations_of_a_paragraph(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "continuation.md",
        "# Continuation\n\n"
        "The source is described on the next line\n"
        "    with [the continuation source](https://example.org/continued).\n",
    )

    result = audit_reports([report])

    assert result.links == (
        SourceLink(
            str(report),
            4,
            "the continuation source",
            "https://example.org/continued",
            "Continuation",
            "with [the continuation source](https://example.org/continued).",
        ),
    )
    assert result.unlinked_paragraphs == ()


@pytest.mark.parametrize(
    "reference_line",
    [
        "[1] [论文标题](https://example.org/paper)",
        "1. [论文标题](https://example.org/paper)",
    ],
)
def test_audit_associates_numbered_body_citations_with_reference_sources(
    tmp_path: Path, reference_line: str
):
    report = _write_report(
        tmp_path,
        "numbered-references.md",
        "# Report\n\n"
        "This claim is supported by [1].\n\n"
        "## 参考文献\n\n"
        f"{reference_line}\n",
    )

    result = audit_reports([report])

    assert result.links == (
        SourceLink(
            str(report),
            7,
            "论文标题",
            "https://example.org/paper",
            "参考文献",
            reference_line,
        ),
    )
    assert result.unlinked_paragraphs == ()


def test_audit_does_not_consume_following_chinese_prose_as_a_bare_url(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "punctuation.md",
        "# 标点\n\n"
        "来源为 https://example.org/source，后续正文仍在这里。\n",
    )

    result = audit_reports([report])

    assert result.links == (
        SourceLink(
            str(report),
            3,
            "https://example.org/source",
            "https://example.org/source",
            "标点",
            "来源为 https://example.org/source，后续正文仍在这里。",
        ),
    )
    assert result.unlinked_paragraphs == ()


@pytest.mark.parametrize(
    "invalid_url",
    [
        "http://",
        "https:///missing-host",
        "https://example.org:not-a-port/path",
        "https://[broken/path",
    ],
)
def test_audit_ignores_malformed_http_destinations(tmp_path: Path, invalid_url: str):
    report = _write_report(tmp_path, "invalid-links.md", f"[Invalid]({invalid_url})\n")

    result = audit_reports([report])

    assert result.links == ()
    assert result.source_count == 0
    assert result.duplicate_sources == ()


def test_audit_preserves_utf8_bom_report_bytes(tmp_path: Path):
    report = tmp_path / "中文报告.md"
    original = "\ufeff# 中文报告\r\n\r\n[来源](https://example.org/source)\r\n".encode("utf-8")
    report.write_bytes(original)

    result = audit_reports([report])
    rendered = render_markdown(result)

    assert "中文报告" in rendered
    assert "https://example.org/source" in rendered
    assert result.links[0].line == 3
    assert result.links[0].section == "中文报告"
    assert report.read_bytes() == original


def test_audit_accepts_reports_without_a_top_level_heading(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "无一级标题.md",
        "## 观测结果\n\n现场记录见[观测来源](https://example.org/observations)。\n",
    )

    result = audit_reports([report])
    rendered = render_markdown(result)

    assert "无一级标题.md" in rendered
    assert "https://example.org/observations" in rendered
    assert result.links[0].section == "观测结果"
    assert result.unlinked_paragraphs == ()


@pytest.mark.parametrize("use_string_path", [False, True])
def test_audit_accepts_a_single_report_path(tmp_path: Path, use_string_path: bool):
    report = _write_report(tmp_path, "single.md", "[Source](https://example.org/single)\n")

    result = audit_reports(str(report) if use_string_path else report)

    assert result.report_paths == (str(report),)
    assert result.link_count == 1


def test_render_describes_no_sources_and_unlinked_text(tmp_path: Path):
    report = _write_report(tmp_path, "unsourced.md", "# 无来源\n\n仍需人工核对的结论。\n")

    rendered = render_markdown(audit_reports([report]))

    assert "0 条 HTTP(S) 来源链接" in rendered
    assert "未找到 HTTP(S) 来源链接。" in rendered
    assert "未发现重复来源。" in rendered
    assert "**缺少来源链接**" in rendered
    assert "第 3 行，章节“无来源”" in rendered
    assert "仍需人工核对的结论。" in rendered
    assert "不联网、不访问来源链接、不改写原始报告" in rendered
    assert "也不判断来源的真实性或研究主张是否准确" in rendered


def test_audit_and_render_handle_an_empty_report(tmp_path: Path):
    report = _write_report(tmp_path, "empty.md", "")

    result = audit_reports([report])
    rendered = render_markdown(result)

    assert result.report_count == 1
    assert result.links == result.duplicate_sources == result.unlinked_paragraphs == ()
    assert "未找到 HTTP(S) 来源链接。" in rendered
    assert "未发现重复来源。" in rendered
    assert "未发现缺少来源链接的正文段落。" in rendered


def test_audit_and_render_are_deterministic(tmp_path: Path):
    report = _write_report(
        tmp_path,
        "report.md",
        "# Report\n\n[Source](https://example.org/source)\n\nAn unlinked observation.\n",
    )

    first_result = audit_reports([report])
    second_result = audit_reports([report])
    first = render_markdown(first_result)
    second = render_markdown(second_result)

    assert first_result == second_result
    assert first == second
    assert first.startswith("# 研究报告来源核对\n")
    assert first.endswith("\n")
    assert "## 报告清单\n" in first
    assert "## 来源链接\n" in first
    assert "## 重复来源\n" in first
    assert "## 无链接段落\n" in first


def test_audit_operates_without_opening_network_connections(tmp_path: Path, monkeypatch):
    report = _write_report(
        tmp_path,
        "offline.md",
        "# Offline\n\n[Unavailable source](https://source.invalid/research)\n",
    )

    def reject_network(*args, **kwargs):
        pytest.fail("Source auditing must not make network requests")

    monkeypatch.setattr(socket, "socket", reject_network)
    monkeypatch.setattr(socket, "create_connection", reject_network)
    monkeypatch.setattr(urllib.request, "urlopen", reject_network)

    rendered = render_markdown(audit_reports([report]))

    assert "https://source.invalid/research" in rendered


def test_audit_requires_at_least_one_report():
    with pytest.raises(ValueError):
        audit_reports([])


def test_audit_reports_missing_files(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        audit_reports([tmp_path / "missing.md"])


def test_audit_rejects_non_utf8_reports(tmp_path: Path):
    report = tmp_path / "invalid.md"
    report.write_bytes(b"\xff\xfe\xff")

    with pytest.raises(UnicodeError):
        audit_reports([report])
