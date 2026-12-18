"""Extract source links and render a Netscape-format bookmark file."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from html import escape, unescape
from urllib.parse import urlsplit

from ..citation_check.core import _MARKDOWN_LINK, _unescape_markdown
from ..report_export.core import ResearchReport


@dataclass(frozen=True)
class Bookmark:
    title: str
    url: str


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"(`+)(.*?)\1(?!`)", re.DOTALL)
_REFERENCE_DEFINITION = re.compile(
    r"^ {0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))"
    r"(?:\s+(?:\"([^\"]*)\"|'([^']*)'|\(([^)]*)\)))?\s*$"
)
_REFERENCE_LINK = re.compile(
    r"(?<!!)\[((?:\\.|[^\[\]\\]|\[(?:\\.|[^\[\]\\])*\])*)\]"
    r"(?:\[([^\]]*)\])?"
)
_AUTOLINK = re.compile(r"<((?:https?://)[^<>\s]+)>", re.IGNORECASE)
_BARE_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def _blank(value: str) -> str:
    return "".join("\n" if character == "\n" else " " for character in value)


def _without_code(markdown: str) -> str:
    lines = markdown.splitlines(keepends=True)
    result = []
    fence_character = ""
    fence_length = 0
    for line in lines:
        marker = _FENCE.match(line)
        if fence_character:
            result.append(_blank(line))
            if (
                marker
                and marker[1][0] == fence_character
                and len(marker[1]) >= fence_length
                and not line[marker.end() :].strip()
            ):
                fence_character = ""
                fence_length = 0
            continue
        if marker:
            fence_character = marker[1][0]
            fence_length = len(marker[1])
            result.append(_blank(line))
            continue
        result.append(line)
    text = "".join(result)
    return _INLINE_CODE.sub(lambda match: _blank(match[0]), text)


def _validated_url(value: str) -> str:
    url = _unescape_markdown(value).strip()
    if not url or any(character.isspace() or ord(character) < 32 for character in url):
        return ""
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or not hostname:
        return ""
    return url


def _trim_url(value: str) -> str:
    url = value.rstrip(".,;:!?")
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1]
    return url


def _dedupe_key(url: str) -> tuple[str, str, str, str, str]:
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = parsed.port
    if port is not None and port != (80 if scheme == "http" else 443):
        host = f"{host}:{port}"
    userinfo = parsed.netloc.rsplit("@", 1)[0] + "@" if "@" in parsed.netloc else ""
    return scheme, f"{userinfo}{host}", parsed.path or "/", parsed.query, parsed.fragment


def _deduplicate(bookmarks: Iterable[Bookmark]) -> tuple[Bookmark, ...]:
    result = []
    seen = set()
    for bookmark in bookmarks:
        url = _validated_url(bookmark.url)
        if not url:
            continue
        key = _dedupe_key(url)
        if key in seen:
            continue
        seen.add(key)
        title = unescape(bookmark.title).strip() or url
        result.append(Bookmark(title, url))
    return tuple(result)


def _reference_definitions(text: str) -> tuple[dict[str, str], str]:
    definitions = {}
    lines = []
    for line in text.splitlines(keepends=True):
        match = _REFERENCE_DEFINITION.match(line.rstrip("\r\n"))
        if match:
            destination = match[2] or match[3] or ""
            definitions[_unescape_markdown(match[1]).strip().casefold()] = destination
            lines.append(_blank(line))
        else:
            lines.append(line)
    return definitions, "".join(lines)


def extract_markdown_bookmarks(markdown: str) -> tuple[Bookmark, ...]:
    """Extract unique HTTP(S) Markdown links in first-occurrence order."""
    if not isinstance(markdown, str):
        raise TypeError("Markdown 内容必须是字符串")

    definitions, text = _reference_definitions(_without_code(markdown))
    found: list[tuple[int, Bookmark]] = []
    masked = list(text)

    for match in _MARKDOWN_LINK.finditer(text):
        if match[0].startswith("!"):
            masked[match.start() : match.end()] = _blank(match[0])
            continue
        url = _validated_url(match[2] or match[3] or "")
        if url:
            label = _unescape_markdown(match[1][1:-1]).strip()
            found.append((match.start(), Bookmark(label or url, url)))
        masked[match.start() : match.end()] = _blank(match[0])

    remaining = "".join(masked)
    masked = list(remaining)
    for match in _REFERENCE_LINK.finditer(remaining):
        reference = match[2] if match[2] is not None else match[1]
        url = _validated_url(definitions.get(_unescape_markdown(reference).strip().casefold(), ""))
        if url:
            label = _unescape_markdown(match[1]).strip()
            found.append((match.start(), Bookmark(label or url, url)))
            masked[match.start() : match.end()] = _blank(match[0])

    remaining = "".join(masked)
    masked = list(remaining)
    for pattern in (_AUTOLINK, _BARE_URL):
        for match in pattern.finditer(remaining):
            url = _validated_url(_trim_url(match[1] if pattern is _AUTOLINK else match[0]))
            if url:
                found.append((match.start(), Bookmark(url, url)))
                masked[match.start() : match.end()] = _blank(match[0])
        remaining = "".join(masked)
        masked = list(remaining)

    found.sort(key=lambda item: item[0])
    return _deduplicate(bookmark for _, bookmark in found)


def bookmarks_from_report(report: ResearchReport) -> tuple[Bookmark, ...]:
    """Collect valid source URLs from a composed research report."""
    if not isinstance(report, ResearchReport):
        raise TypeError("报告必须是 ResearchReport")
    return _deduplicate(Bookmark(source.title, source.url) for source in report.sources)


def render_netscape_html(
    bookmarks: Iterable[Bookmark], *, title: str = "Bookmarks"
) -> str:
    """Render bookmarks as an importable Netscape Bookmark HTML document."""
    if not isinstance(title, str):
        raise TypeError("书签标题必须是字符串")
    entries = []
    for bookmark in _deduplicate(bookmarks):
        entries.append(
            f'    <DT><A HREF="{escape(bookmark.url, quote=True)}">'
            f"{escape(bookmark.title)}</A>"
        )
    content = "\n".join(entries)
    if content:
        content = f"\n{content}\n"
    return (
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>\n"
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">\n'
        f"<TITLE>{escape(title)}</TITLE>\n"
        f"<H1>{escape(title)}</H1>\n"
        f"<DL><p>{content}</DL><p>\n"
    )


__all__ = [
    "Bookmark",
    "bookmarks_from_report",
    "extract_markdown_bookmarks",
    "render_netscape_html",
]
