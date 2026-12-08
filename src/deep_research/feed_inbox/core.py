"""Local RSS and Atom inboxes attached to saved research runs."""

from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

_XML_BASE = "{http://www.w3.org/XML/1998/namespace}base"
_CONTENT_ENCODED = "{http://purl.org/rss/1.0/modules/content/}encoded"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sidecar(run_path: str | Path) -> Path:
    return Path(f"{run_path}.feeds.json")


def _empty_inbox() -> dict[str, Any]:
    return {
        "next_subscription": 1,
        "next_entry": 1,
        "subscriptions": [],
        "entries": [],
        "latest_new_ids": [],
    }


def load_inbox(run_path: str | Path) -> dict[str, Any]:
    path = _sidecar(run_path)
    if not path.exists():
        return _empty_inbox()
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"订阅记录格式错误：{path}") from error
    if not isinstance(state, dict):
        raise TypeError(f"订阅记录必须是 JSON 对象：{path}")
    if not isinstance(state.get("subscriptions"), list) or not isinstance(
        state.get("entries"), list
    ):
        raise TypeError(f"订阅记录中的订阅和条目必须是列表：{path}")
    defaults = _empty_inbox()
    return {**defaults, **state}


def save_inbox(run_path: str | Path, state: dict[str, Any]) -> None:
    path = _sidecar(run_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as temporary:
        temporary.write(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary.name, path)


def _http_url(value: str, base_url: str | None = None) -> str:
    resolved = urllib.parse.urljoin(base_url or "", value.strip())
    parts = urllib.parse.urlsplit(resolved)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError("地址必须是有效的 HTTP 或 HTTPS 链接")
    try:
        port = parts.port
    except ValueError as error:
        raise ValueError("地址中的端口无效") from error
    if port == 0:
        raise ValueError("地址中的端口无效")
    return resolved


def _url_identity(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    port = parts.port
    host_literal = f"[{host}]" if ":" in host else host
    netloc = (
        host_literal
        if port is None or (parts.scheme.lower(), port) in {("http", 80), ("https", 443)}
        else f"{host_literal}:{port}"
    )
    path = parts.path or "/"
    return urllib.parse.urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))


def add_subscription(state: dict[str, Any], url: str, name: str | None = None) -> dict[str, Any]:
    address = _http_url(url)
    if any(_url_identity(item["url"]) == _url_identity(address) for item in state["subscriptions"]):
        raise ValueError("该订阅地址已添加")
    number = int(state.get("next_subscription", 1))
    record = {
        "id": f"feed-{number}",
        "url": address,
        "name": name.strip() if name and name.strip() else address,
        "custom_name": bool(name and name.strip()),
        "last_checked_at": None,
    }
    state["next_subscription"] = number + 1
    state["subscriptions"].append(record)
    return record


def remove_subscription(state: dict[str, Any], subscription_id: str) -> dict[str, Any]:
    subscription = next(
        (item for item in state["subscriptions"] if item["id"] == subscription_id), None
    )
    if subscription is None:
        raise ValueError(f"未找到订阅：{subscription_id}")
    state["subscriptions"].remove(subscription)
    removed_ids = {
        entry["id"] for entry in state["entries"] if entry.get("subscription_id") == subscription_id
    }
    state["entries"] = [
        entry for entry in state["entries"] if entry.get("subscription_id") != subscription_id
    ]
    state["latest_new_ids"] = [
        entry_id for entry_id in state.get("latest_new_ids", []) if entry_id not in removed_ids
    ]
    return subscription


class _PlainText(HTMLParser):
    _BLOCKS = frozenset({"blockquote", "br", "div", "h1", "h2", "h3", "li", "p"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._BLOCKS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._BLOCKS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain_text(value: str | None) -> str:
    if not value:
        return ""
    parser = _PlainText()
    parser.feed(value)
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def _local_name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1].casefold()


def _first_text(element: ET.Element, names: set[str]) -> str:
    for child in element:
        if _local_name(child) in names:
            text = _element_text(child).strip()
            if text:
                return text
    return ""


def _element_text(element: ET.Element) -> str:
    """Flatten XML text while preserving spaces around nested block elements."""
    parts = [element.text or ""]
    for child in element:
        is_block = _local_name(child) in _PlainText._BLOCKS
        if is_block:
            parts.append(" ")
        parts.append(_element_text(child))
        if is_block:
            parts.append(" ")
        parts.append(child.tail or "")
    return "".join(parts)


def _atom_text(element: ET.Element, name: str) -> str:
    child = next((child for child in element if _local_name(child) == name), None)
    if child is None:
        return ""
    text = _element_text(child)
    if child.attrib.get("type", "text").casefold() in {"html", "text/html"}:
        text = _plain_text(text)
    return re.sub(r"\s+", " ", text).strip()


def _base(element: ET.Element, inherited: str) -> str:
    return urllib.parse.urljoin(inherited, element.attrib.get(_XML_BASE, ""))


def _link(value: str, base_url: str) -> str:
    if not value.strip():
        return ""
    try:
        return _http_url(value, base_url)
    except ValueError:
        return ""


def parse_feed(raw: bytes, base_url: str) -> tuple[str, list[dict[str, str]]]:
    """Parse RSS or Atom metadata, without fetching any article pages."""
    base_url = _http_url(base_url)
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, LookupError) as error:
        raise ValueError("订阅内容不是有效的 RSS 或 Atom XML") from error

    root_base = _base(root, base_url)
    root_name = _local_name(root)
    entries: list[dict[str, str]] = []
    if root_name == "feed":
        title = _atom_text(root, "title") or base_url
        for item in (child for child in root if _local_name(child) == "entry"):
            item_base = _base(item, root_base)
            item_title = _atom_text(item, "title") or "未命名文章"
            links = [child for child in item if _local_name(child) == "link"]
            alternate_links = [
                element
                for element in links
                if element.attrib.get("rel", "alternate") in {"", "alternate"}
                and element.attrib.get("href", "").strip()
            ]
            alternate_links.sort(
                key=lambda element: (
                    element.attrib.get("type", "text/html").split(";", 1)[0]
                    not in {"text/html", "application/xhtml+xml"}
                )
            )
            link_element = alternate_links[0] if alternate_links else None
            link_value = link_element.attrib.get("href", "") if link_element is not None else ""
            link_base = _base(link_element, item_base) if link_element is not None else item_base
            article_url = _link(link_value, link_base)
            published = _first_text(item, {"published"}) or _first_text(item, {"updated"})
            summary = _atom_text(item, "summary") or _atom_text(item, "content")
            external_id = _first_text(item, {"id"}) or article_url
            if article_url:
                entries.append(
                    {
                        "external_id": external_id,
                        "title": item_title,
                        "url": article_url,
                        "published": _plain_text(published),
                        "summary": summary,
                    }
                )
        return title, entries

    if root_name not in {"rss", "rdf"}:
        raise ValueError("订阅不是受支持的 RSS 或 Atom 格式")
    channel = next((child for child in root.iter() if _local_name(child) == "channel"), root)
    channel_base = _base(channel, root_base)
    title = _first_text(channel, {"title"}) or base_url
    item_parent = root if root_name == "rdf" else channel
    inherited_item_base = root_base if root_name == "rdf" else channel_base
    for item in (child for child in item_parent if _local_name(child) == "item"):
        item_base = _base(item, inherited_item_base)
        item_title = _first_text(item, {"title"}) or "未命名文章"
        guid = next((child for child in item if _local_name(child) == "guid"), None)
        external_id = "".join(guid.itertext()).strip() if guid is not None else ""
        link_element = next((child for child in item if _local_name(child) == "link"), None)
        link_value = _element_text(link_element) if link_element is not None else ""
        link_base = _base(link_element, item_base) if link_element is not None else item_base
        article_url = _link(link_value, link_base)
        if (
            not article_url
            and guid is not None
            and guid.attrib.get("isPermaLink", "true").casefold() != "false"
        ):
            article_url = _link(external_id, _base(guid, item_base))
        if not article_url:
            continue
        if not external_id:
            external_id = article_url
        published = _first_text(item, {"pubdate", "published", "date", "updated"})
        summary = _first_text(item, {"description", "summary"})
        if not summary:
            summary = next(
                (
                    "".join(child.itertext()).strip()
                    for child in item
                    if child.tag == _CONTENT_ENCODED
                ),
                "",
            )
        entries.append(
            {
                "external_id": external_id,
                "title": _plain_text(item_title),
                "url": article_url,
                "published": _plain_text(published),
                "summary": _plain_text(summary),
            }
        )
    return _plain_text(title), entries


def _seen_keys(entry: dict[str, Any]) -> tuple[set[str], set[str]]:
    ids = {
        str(entry.get("external_id", "")),
        *(str(value) for value in entry.get("external_ids", [])),
    }
    urls = {str(entry.get("url", "")), *(str(value) for value in entry.get("url_aliases", []))}
    return ids - {""}, {_url_identity(url) for url in urls if url}


def update_inbox(state: dict[str, Any], subscription_id: str | None = None) -> dict[str, Any]:
    selected = state["subscriptions"]
    if subscription_id:
        selected = [item for item in selected if item["id"] == subscription_id]
        if not selected:
            raise ValueError(f"未找到订阅：{subscription_id}")
    new_entries: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for subscription in selected:
        timestamp = _now()
        request = urllib.request.Request(
            subscription["url"],
            headers={
                "User-Agent": "deep-research-cli/0.1",
                "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml, */*",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                raw = response.read()
                feed_url = response.geturl()
            feed_title, parsed = parse_feed(raw, feed_url)
        except (OSError, urllib.error.URLError, ValueError) as error:
            if isinstance(error, urllib.error.HTTPError):
                error_message = f"订阅服务器返回 HTTP {error.code} 错误"
            elif isinstance(error, urllib.error.URLError):
                error_message = "无法连接订阅服务器，请检查网络连接和订阅地址"
            elif isinstance(error, ValueError):
                error_message = str(error)
            else:
                error_message = "读取订阅时发生网络错误，请检查网络连接和订阅地址"
            errors.append(
                {
                    "name": subscription["name"],
                    "url": subscription["url"],
                    "error": error_message,
                }
            )
            continue

        if not subscription.get("custom_name") and feed_title:
            subscription["name"] = feed_title
        subscription["last_checked_at"] = timestamp
        for parsed_entry in parsed:
            identity = parsed_entry["external_id"] or parsed_entry["url"]
            parsed_url_key = _url_identity(parsed_entry["url"])
            duplicate = next(
                (
                    entry
                    for entry in state["entries"]
                    if entry.get("subscription_id") == subscription["id"]
                    and (
                        identity in _seen_keys(entry)[0]
                        or parsed_url_key in _seen_keys(entry)[1]
                    )
                ),
                None,
            )
            if duplicate is not None:
                ids, urls = _seen_keys(duplicate)
                duplicate["external_ids"] = sorted(ids | {identity})
                duplicate["url_aliases"] = sorted(urls | {parsed_entry["url"]})
                continue
            number = int(state.get("next_entry", 1))
            entry = {
                "id": f"entry-{number}",
                "subscription_id": subscription["id"],
                **parsed_entry,
                "external_ids": [identity],
                "url_aliases": [parsed_entry["url"]],
                "first_seen_at": timestamp,
            }
            state["next_entry"] = number + 1
            state["entries"].append(entry)
            new_entries.append(entry)
    state["latest_new_ids"] = [entry["id"] for entry in new_entries]
    return {
        "new_entries": new_entries,
        "checked_count": len(selected) - len(errors),
        "errors": errors,
    }


def select_entries(
    state: dict[str, Any],
    subscription_id: str | None = None,
    keywords: list[str] | None = None,
    entry_ids: list[str] | None = None,
    new_only: bool = False,
) -> list[dict[str, Any]]:
    if subscription_id and not any(
        item["id"] == subscription_id for item in state["subscriptions"]
    ):
        raise ValueError(f"未找到订阅：{subscription_id}")
    requested_ids = set(entry_ids or [])
    known_ids = {entry["id"] for entry in state["entries"]}
    missing = requested_ids - known_ids
    if missing:
        raise ValueError(f"未找到订阅条目：{', '.join(sorted(missing))}")
    terms = [term.strip().casefold() for term in keywords or [] if term.strip()]
    latest = set(state.get("latest_new_ids", []))
    selected = []
    for entry in state["entries"]:
        if subscription_id and entry.get("subscription_id") != subscription_id:
            continue
        if requested_ids and entry["id"] not in requested_ids:
            continue
        if new_only and entry["id"] not in latest:
            continue
        haystack = f"{entry.get('title', '')}\n{entry.get('summary', '')}".casefold()
        if terms and not any(term in haystack for term in terms):
            continue
        selected.append(entry)
    return selected
