"""Check links attached to citations in a Markdown research report."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from http.client import HTTPException
from math import isfinite
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ..citation_check.core import (
    _load_run_sources,
    _report_references_and_uses,
    _Source,
    _source_indexes,
)


@dataclass(frozen=True)
class CitationLinkLocation:
    citation: str
    chapter: str
    line: int
    column: int
    context: str


@dataclass(frozen=True)
class CitationLinkReference:
    key: str
    title: str
    line: int


@dataclass(frozen=True)
class CitationLinkCitation:
    key: str
    title: str
    citation_keys: tuple[str, ...] = field(default_factory=tuple)
    references: tuple[CitationLinkReference, ...] = field(default_factory=tuple)
    locations: tuple[CitationLinkLocation, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class CitationLinkCheck:
    url: str
    status: str
    http_status: int | None = None
    detail: str = ""
    citations: tuple[CitationLinkCitation, ...] = field(default_factory=tuple)
    final_url: str | None = None

    @property
    def duplicate(self) -> bool:
        return len(self.citations) > 1


@dataclass(frozen=True)
class CitationLinkCheckResult:
    report_path: str
    checks: tuple[CitationLinkCheck, ...]

    @property
    def checked_count(self) -> int:
        return len(self.checks)

    def count(self, status: str) -> int:
        return sum(check.status == status for check in self.checks)


@dataclass
class _CitationBuilder:
    key: str
    title: str
    citation_keys: list[str] = field(default_factory=list)
    references: list[CitationLinkReference] = field(default_factory=list)
    locations: list[CitationLinkLocation] = field(default_factory=list)


@dataclass
class _LinkBuilder:
    url: str
    citations: dict[str, _CitationBuilder] = field(default_factory=dict)
    blocked_reason: str = ""


def _safe_http_url(url: str) -> tuple[str, str] | None:
    try:
        parts = urlsplit(url.strip())
        scheme = parts.scheme.casefold()
        hostname = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if scheme not in {"http", "https"} or not parts.netloc or not hostname:
        return None

    hostname = hostname.casefold()
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    if (scheme, port) in {("http", 80), ("https", 443)}:
        port = None
    netloc = f"{hostname}:{port}" if port is not None else hostname
    safe_url = urlunsplit((scheme, netloc, parts.path, parts.query, ""))
    return safe_url, safe_url


def _redact_url_userinfo(value: str) -> str:
    return re.sub(r"(?i)(https?://)[^/\s<>@]+@", r"\1", value)


class _SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        safe = _safe_http_url(new_url)
        if safe is None or urlsplit(new_url).username is not None:
            return None
        redirected_request = super().redirect_request(
            request, response, code, message, headers, safe[0]
        )
        if redirected_request is not None:
            redirected_request.remove_header("Authorization")
            redirected_request.remove_header("Proxy-authorization")
            redirected_request.method = request.get_method()
        return redirected_request


def _open_request(request: Request, timeout: float):
    return build_opener(_SafeRedirectHandler()).open(request, timeout=timeout)


def _classify_status(status: int | None) -> tuple[str, str]:
    if status is None or 200 <= status < 300:
        return "accessible", f"HTTP {status}" if status is not None else "已收到响应"
    if 300 <= status < 400:
        return "request_failed", f"HTTP {status}；未能跟随重定向"
    if status == 401:
        return "authentication_required", "HTTP 401；需要身份验证"
    if status in {403, 429}:
        return "restricted", f"HTTP {status}；访问受限"
    if status in {404, 410}:
        return "clearly_broken", f"HTTP {status}；资源不存在"
    return "request_failed", f"HTTP {status}；请求失败"


def _request_status(
    url: str, method: str, timeout: float, max_bytes: int
) -> tuple[int | None, bool, str, str | None]:
    headers = {"Range": f"bytes=0-{max_bytes - 1}"} if method == "GET" else {}
    request = Request(url, method=method, headers=headers)
    final_url = None
    try:
        with _open_request(request, timeout=timeout) as response:
            status = response.getcode()
            final_url = response.geturl()
            if method == "GET":
                response.read(max_bytes)
            return status, False, "", final_url
    except HTTPError as error:
        status = error.code
        final_url = error.geturl()
        error.close()
        if method == "HEAD" and status in {405, 501}:
            return None, True, "", final_url
        return status, False, "", final_url
    except (URLError, TimeoutError, OSError, HTTPException, ValueError) as error:
        reason = getattr(error, "reason", None)
        if isinstance(error, TimeoutError) or isinstance(reason, TimeoutError):
            return None, False, "请求超时", final_url
        return None, False, "连接或请求失败", final_url


def _check_url(url: str, timeout: float, max_bytes: int) -> tuple[str, int | None, str, str | None]:
    status, fallback, detail, final_url = _request_status(url, "HEAD", timeout, max_bytes)
    if detail:
        return "request_failed", None, detail, final_url
    if fallback:
        status, _, detail, final_url = _request_status(url, "GET", timeout, max_bytes)
        if detail:
            return "request_failed", None, detail, final_url
    classification, detail = _classify_status(status)
    if final_url and final_url != url and classification == "accessible":
        detail = f"{detail}；已跟随重定向"
    return classification, status, detail, final_url


def _add_citation(
    group: _LinkBuilder,
    identity: str,
    key: str,
    title: str,
    reference: CitationLinkReference | None = None,
    location: CitationLinkLocation | None = None,
) -> None:
    citation = group.citations.get(identity)
    if citation is None:
        citation = _CitationBuilder(identity, title or identity)
        group.citations[identity] = citation
    elif citation.title == identity and title:
        citation.title = title
    if key not in citation.citation_keys:
        citation.citation_keys.append(key)
    if reference is not None and reference not in citation.references:
        citation.references.append(reference)
    if location is not None and location not in citation.locations:
        citation.locations.append(location)


def _resolved_source(
    key: str, by_key: dict[str, _Source], by_number: dict[str, _Source]
) -> _Source | None:
    return by_number.get(key) if key.isdigit() else by_key.get(key)


def _source_indexes_with_report_fallback(
    run_sources: list[_Source], report_references: list[_Source]
) -> tuple[dict[str, _Source], dict[str, _Source]]:
    by_key, by_number = _source_indexes(run_sources)
    for reference in report_references:
        source = reference
        if not reference.url:
            fallback = (
                by_number.get(reference.key)
                if reference.key.isdigit()
                else by_key.get(reference.key)
            )
            if fallback is not None and fallback.url:
                source = _Source(
                    key=reference.key,
                    title=reference.title or fallback.title,
                    url=fallback.url,
                    anchor=reference.anchor,
                    line=reference.line,
                )
        by_key[reference.key] = source
        if reference.key.isdigit():
            by_number[reference.key] = source
    return by_key, by_number


def check_report_links(
    report_path: str | Path,
    run_path: str | Path | None = None,
    timeout: float = 5.0,
    max_bytes: int = 4096,
) -> CitationLinkCheckResult:
    """Check each distinct HTTP(S) URL linked to a report citation."""
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not isfinite(timeout)
        or timeout <= 0
    ):
        raise ValueError("timeout 必须是正的有限数值")
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("max_bytes 必须是正整数")

    report_file = Path(report_path)
    report_text = report_file.read_text(encoding="utf-8")
    report_references, uses = _report_references_and_uses(report_text)
    run_sources = _load_run_sources(run_path)
    by_key, by_number = _source_indexes_with_report_fallback(run_sources, report_references)

    groups: dict[str, _LinkBuilder] = {}

    def add_link(
        raw_url: str,
        identity: str,
        citation_key: str,
        title: str,
        reference: CitationLinkReference | None = None,
        location: CitationLinkLocation | None = None,
    ) -> None:
        safe = _safe_http_url(raw_url)
        if safe is None:
            return
        safe_url, normalized_url = safe
        group = groups.setdefault(normalized_url, _LinkBuilder(safe_url))
        if urlsplit(raw_url).username is not None:
            group.blocked_reason = "链接含认证凭据，出于安全考虑拒绝发送请求"
        _add_citation(group, identity, citation_key, title, reference, location)

    for use in uses:
        source = _resolved_source(use.key, by_key, by_number)
        identity = source.key if source is not None else f"citation:{use.key}"
        title = source.title if source is not None else use.key
        location = CitationLinkLocation(
            citation=f"[{use.key}]",
            chapter=use.chapter,
            line=use.line,
            column=use.column,
            context=_redact_url_userinfo(use.context),
        )
        if use.url:
            add_link(use.url, identity, use.key, title, location=location)
        elif source is not None and source.url:
            add_link(source.url, identity, use.key, title, location=location)

    for reference in report_references:
        source = _resolved_source(reference.key, by_key, by_number)
        identity = source.key if source is not None else f"citation:{reference.key}"
        title = source.title if source is not None else reference.title or reference.key
        rendered_reference = CitationLinkReference(reference.key, reference.title, reference.line)
        if reference.url:
            add_link(
                reference.url,
                identity,
                reference.key,
                title,
                reference=rendered_reference,
            )
        elif source is not None and source.url:
            add_link(
                source.url,
                identity,
                reference.key,
                title,
                reference=rendered_reference,
            )

    checks = []
    for group in groups.values():
        if group.blocked_reason:
            status, http_status, detail, final_url = (
                "request_failed",
                None,
                group.blocked_reason,
                None,
            )
        else:
            status, http_status, detail, final_url = _check_url(group.url, timeout, max_bytes)
        citations = tuple(
            CitationLinkCitation(
                key=citation.key,
                title=citation.title,
                citation_keys=tuple(citation.citation_keys),
                references=tuple(citation.references),
                locations=tuple(
                    sorted(
                        citation.locations, key=lambda location: (location.line, location.column)
                    )
                ),
            )
            for citation in group.citations.values()
        )
        checks.append(
            CitationLinkCheck(group.url, status, http_status, detail, citations, final_url)
        )
    return CitationLinkCheckResult(str(report_file), tuple(checks))


def render_markdown(result: CitationLinkCheckResult) -> str:
    """Render citation-link results with all associated report locations."""
    scope_note = "可访问不代表内容真实；本检查不核实页面内容真实性、来源可靠性或报告主张。"
    labels = {
        "accessible": "可访问",
        "clearly_broken": "明确失效",
        "authentication_required": "需要身份验证",
        "restricted": "访问受限",
        "request_failed": "请求失败",
    }
    counts = {status: result.count(status) for status in labels}
    lines = [
        "# 报告引用链接检查",
        "",
        f"报告：`{result.report_path}`",
        "",
        (
            f"共检查 {result.checked_count} 个不同的 HTTP(S) 链接："
            f"可访问 {counts['accessible']} 个、"
            f"明确失效 {counts['clearly_broken']} 个、"
            f"需要身份验证 {counts['authentication_required']} 个、"
            f"访问受限 {counts['restricted']} 个、请求失败 {counts['request_failed']} 个"
            "（暂时无法判断）。"
        ),
        "",
    ]
    if not result.checks:
        lines.extend(("未找到可检查的 HTTP(S) 引用链接。", "", scope_note, ""))
        return "\n".join(lines)

    lines.extend(("## 检查明细", ""))
    for check in result.checks:
        label = labels[check.status]
        duplicate_note = "；重复链接：同一网址对应多个引用来源" if check.duplicate else ""
        status_detail = check.detail or (
            f"HTTP {check.http_status}" if check.http_status is not None else label
        )
        if check.final_url and check.final_url != check.url:
            status_detail += f"；最终地址：{check.final_url}"
        lines.append(f"- **{label}** [打开链接](<{check.url}>)；{status_detail}{duplicate_note}")
        for citation in check.citations:
            labels_text = (
                ", ".join(f"[{key}]" for key in citation.citation_keys) or f"[{citation.key}]"
            )
            title = (
                f"（{citation.title}）" if citation.title and citation.title != citation.key else ""
            )
            for location in citation.locations:
                lines.append(
                    f"  - 引用 {labels_text}{title}：第 {location.line} 行，第 "
                    f"{location.column} 列；章节“{location.chapter}”；"
                    f"上下文：{location.context}"
                )
            for reference in citation.references:
                lines.append(
                    f"  - 参考资料 [{reference.key}]：第 {reference.line} 行；"
                    f"{reference.title or citation.title or reference.key}"
                )
            if not citation.locations and not citation.references:
                lines.append(f"  - 引用 {labels_text}{title}：报告中未找到正文位置")
    lines.append("")
    if counts["authentication_required"] or counts["restricted"] or counts["request_failed"]:
        lines.extend(
            (
                "访问受限、超时或请求失败不代表链接已失效；403、429 和网络故障不会标记为明确失效。",
                "401 需要身份验证，也不会标记为明确失效；请求失败表示暂时无法判断链接是否失效。",
                "",
            )
        )
    lines.extend((scope_note, ""))
    return "\n".join(lines)
