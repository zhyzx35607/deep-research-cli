"""Fetch public sources and extract readable text and verbatim evidence."""

from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

USER_AGENT = "deep-research-cli/0.1 (+https://github.com/zhyzx35607/deep-research-cli)"


class _ReadableHTML(HTMLParser):
    """Collect visible paragraph-like text while skipping page chrome."""

    _SKIP = frozenset({"script", "style", "noscript", "svg", "header", "footer", "nav", "aside"})
    _SKIP_CLASSES = frozenset(
        {"tagline", "menu", "mainmenu", "submenu", "searchmenu", "fancy-toc1", "fancy-toc2"}
    )
    _SKIP_IDS = frozenset({"submenu", "searchmenu", "toc_sub"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_tag: str | None = None
        self.skip_tag_depth = 0
        self.parts: list[str] = []
        self.current: list[str] = []
        self.title_parts: list[str] = []
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_tag_depth += 1
        elif tag in self._SKIP or classes & self._SKIP_CLASSES or attributes.get("id") in self._SKIP_IDS:
            self._finish()
            self.skip_tag = tag
            self.skip_tag_depth = 1
        if tag == "title":
            self.in_title = True
        if not self.skip_tag and tag in {"p", "h1", "h2", "h3", "li", "blockquote"}:
            self._finish()

    def handle_endtag(self, tag: str) -> None:
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_tag_depth -= 1
                if self.skip_tag_depth == 0:
                    self.skip_tag = None
            return
        if tag == "title":
            self.in_title = False
        if not self.skip_tag and tag in {"p", "h1", "h2", "h3", "li", "blockquote"}:
            self._finish()

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if not self.skip_tag:
            self.current.append(data)

    def _finish(self) -> None:
        text = _clean("".join(self.current))
        if text:
            self.parts.append(text)
        self.current.clear()


class _SourceDate(HTMLParser):
    """Read publication or update dates explicitly exposed in page metadata."""

    _DATE_NAMES = frozenset({"date", "datepublished", "datemodified", "pubdate"})
    _DATE_PROPERTIES = frozenset(
        {
            "article:published_time",
            "article:modified_time",
            "og:published_time",
            "og:updated_time",
        }
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.value: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.casefold(): (value or "").strip() for key, value in attrs}
        if tag == "meta" and not self.value:
            name = attributes.get("name", "").casefold()
            property_name = attributes.get("property", "").casefold()
            itemprop = attributes.get("itemprop", "").casefold()
            if (
                name in self._DATE_NAMES
                or property_name in self._DATE_PROPERTIES
                or itemprop in self._DATE_NAMES
            ):
                self.value = attributes.get("content") or None
        elif tag == "time" and not self.value:
            self.value = attributes.get("datetime") or None


def extract_source_date(document: str) -> str | None:
    """Return a date the publisher declared, without substituting fetch time."""
    parser = _SourceDate()
    parser.feed(document)
    value = (parser.value or "").strip()
    return value or None


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def extract_html(document: str) -> tuple[str, str]:
    """Return a page title and normalized visible text from an HTML document."""
    parser = _ReadableHTML()
    parser.feed(document)
    parser._finish()
    title = _clean("".join(parser.title_parts)) or "Untitled source"
    return title, "\n\n".join(parser.parts)


def choose_quote(text: str, limit: int = 420) -> str:
    """Choose the first useful source paragraph, preserving its exact wording."""
    all_paragraphs = [_clean(p) for p in re.split(r"\n\s*\n", text) if len(_clean(p)) >= 45]
    # Prefer substantive prose over headings, taglines, and short navigation labels.
    paragraphs = [paragraph for paragraph in all_paragraphs if len(paragraph) >= 100]
    if not paragraphs:
        paragraphs = all_paragraphs
    if not paragraphs:
        paragraphs = [_clean(text)] if _clean(text) else []
    if not paragraphs:
        return ""
    paragraph = paragraphs[0]
    if len(paragraph) <= limit:
        return paragraph
    boundary = paragraph.rfind(" ", 0, limit)
    return paragraph[: boundary if boundary > 0 else limit]


def _request(url: str, timeout: int = 25) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json,*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_source(url: str) -> dict[str, str]:
    """Fetch a web page and return source metadata plus an actual text excerpt."""
    if urllib.parse.urlparse(url).scheme not in {"http", "https"}:
        raise ValueError(f"Only http and https source URLs are supported: {url}")
    raw = _request(url)
    document = raw.decode("utf-8", errors="replace")
    title, text = extract_html(document)
    if not text:
        # Plain text documentation pages are useful too.
        text = _clean(document)
    if not text:
        raise ValueError(f"No readable text found at {url}")
    quote = choose_quote(text)
    source = {"title": title, "url": url, "text": text, "quote": quote, "snippet": quote}
    source_date = extract_source_date(document)
    if source_date:
        source["source_date"] = source_date
    return source


def search_wikipedia(topic: str, limit: int = 3) -> list[dict[str, str]]:
    """Discover and fetch Wikipedia articles matching a topic."""
    query = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": topic, "srlimit": limit, "format": "json", "utf8": 1})
    search_url = f"https://en.wikipedia.org/w/api.php?{query}"
    payload = json.loads(_request(search_url).decode("utf-8"))
    results = payload.get("query", {}).get("search", [])
    if not results:
        raise ValueError(f"Wikipedia found no articles for {topic!r}")

    results = results[:limit]
    page_ids = "|".join(str(result["pageid"]) for result in results)
    extract_query = urllib.parse.urlencode({
        "action": "query", "prop": "extracts", "explaintext": 1,
        "exintro": 1, "pageids": page_ids, "format": "json", "utf8": 1,
    })
    extract_payload = json.loads(_request(f"https://en.wikipedia.org/w/api.php?{extract_query}").decode("utf-8"))
    pages = extract_payload.get("query", {}).get("pages", {})
    sources: list[dict[str, str]] = []
    for result in results:
        title = result["title"]
        page = pages.get(str(result["pageid"]), {})
        text = _clean(page.get("extract", ""))
        if not text:
            continue
        canonical = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'), safe='')}"
        quote = choose_quote(text)
        sources.append({"title": title, "url": canonical, "text": text, "quote": quote, "snippet": quote})
    if not sources:
        raise ValueError(f"Wikipedia returned no readable article text for {topic!r}")
    return sources
