"""Create browser-importable bookmarks from research report sources."""

from .core import (
    Bookmark,
    bookmarks_from_report,
    extract_markdown_bookmarks,
    render_netscape_html,
)

__all__ = [
    "Bookmark",
    "bookmarks_from_report",
    "extract_markdown_bookmarks",
    "render_netscape_html",
]
