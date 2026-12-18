import pytest

from deep_research.report_export import compose_report
from deep_research.source_bookmarks import (
    Bookmark,
    bookmarks_from_report,
    extract_markdown_bookmarks,
    render_netscape_html,
)


def test_markdown_extraction_preserves_first_occurrence_order_and_deduplicates():
    markdown = (
        "[First](https://Example.org:443/a?q=1) "
        "<http://example.org/b> bare https://example.org/c?x=1, "
        "[Duplicate](https://example.org/a?q=1) [Reference][ref]\n\n"
        "[ref]: https://example.org/d"
    )

    assert extract_markdown_bookmarks(markdown) == (
        Bookmark("First", "https://Example.org:443/a?q=1"),
        Bookmark("http://example.org/b", "http://example.org/b"),
        Bookmark("https://example.org/c?x=1", "https://example.org/c?x=1"),
        Bookmark("Reference", "https://example.org/d"),
    )


def test_markdown_extraction_ignores_code_images_and_unsafe_schemes():
    markdown = (
        "`[inline](https://example.org/inline)`\n\n"
        "```md\n[fenced](https://example.org/fenced)\n```\n\n"
        "![image](https://example.org/image) "
        "[unsafe](javascript:alert) <javascript:alert> "
        "[valid](https://example.org/valid)"
    )

    assert extract_markdown_bookmarks(markdown) == (
        Bookmark("valid", "https://example.org/valid"),
    )


def test_report_conversion_filters_invalid_urls_and_keeps_first_duplicate():
    report = compose_report(
        {
            "question": "Bookmark report sources",
            "sources": [
                {"title": "First", "url": "https://example.org:443/source"},
                {"title": "Duplicate", "url": "https://EXAMPLE.org/source"},
                {"title": "Unsafe", "url": "javascript:alert"},
                {"title": "Second", "url": "http://example.org/other"},
            ],
        }
    )

    assert bookmarks_from_report(report) == (
        Bookmark("First", "https://example.org:443/source"),
        Bookmark("Second", "http://example.org/other"),
    )


def test_netscape_html_escapes_content_and_renders_only_valid_unique_bookmarks():
    html = render_netscape_html(
        (
            Bookmark('A & <source> "one"', 'https://example.org/?a=1&b="two"'),
            Bookmark("Duplicate", "https://EXAMPLE.org/?a=1&b=\"two\""),
            Bookmark("Unsafe", "javascript:alert"),
        ),
        title="Folder & <research>",
    )

    assert html.startswith("<!DOCTYPE NETSCAPE-Bookmark-file-1>\n")
    assert "<TITLE>Folder &amp; &lt;research&gt;</TITLE>" in html
    assert "<H1>Folder &amp; &lt;research&gt;</H1>" in html
    assert (
        '<DT><A HREF="https://example.org/?a=1&amp;b=&quot;two&quot;">'
        "A &amp; &lt;source&gt; &quot;one&quot;</A>"
    ) in html
    assert html.count("<DT><A ") == 1
    assert "javascript:" not in html
    assert "<DL><p>\n" in html and "</DL><p>\n" in html


def test_public_functions_reject_invalid_argument_types():
    with pytest.raises(TypeError, match="Markdown 内容必须是字符串"):
        extract_markdown_bookmarks(None)
    with pytest.raises(TypeError, match="报告必须是 ResearchReport"):
        bookmarks_from_report(None)
    with pytest.raises(TypeError, match="书签标题必须是字符串"):
        render_netscape_html((), title=1)
