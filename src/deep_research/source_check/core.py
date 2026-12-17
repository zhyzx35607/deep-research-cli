"""Check links in a saved research run without modifying the run."""

from __future__ import annotations

from dataclasses import dataclass
from http.client import HTTPException, InvalidURL
from math import isfinite
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from ..saved_runs import load_saved_run


@dataclass(frozen=True)
class SourceCheck:
    source_id: str
    title: str
    url: str
    status: str
    http_status: int | None = None
    final_url: str = ""
    detail: str = ""


@dataclass(frozen=True)
class SourceCheckResult:
    run_path: str
    checks: tuple[SourceCheck, ...]

    @property
    def checked_count(self) -> int:
        return len(self.checks)

    def count(self, status: str) -> int:
        return sum(check.status == status for check in self.checks)


def _normalized_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(
        (parts.scheme.casefold(), parts.netloc.casefold(), parts.path, parts.query, "")
    )


def _http_url(url: str) -> tuple[bool, str]:
    try:
        parts = urlsplit(url)
        if parts.scheme.casefold() not in {"http", "https"}:
            return False, ""
        if not parts.netloc or not parts.hostname:
            return True, "链接格式无效"
    except ValueError:
        if url.casefold().startswith(("http://", "https://")):
            return True, "链接格式无效"
        return False, ""
    return True, ""


def _check_url(source: dict[str, object], url: str, timeout: float) -> SourceCheck:
    source_id = str(source["id"])
    title = str(source["title"])
    is_http, format_error = _http_url(url)
    if not is_http:
        raise ValueError("only HTTP(S) URLs can be checked")
    if format_error:
        return SourceCheck(source_id, title, url, "failed", detail=format_error)

    try:
        request = Request(url, headers={"User-Agent": "deep-research-source-check/1.0"})
        with urlopen(request, timeout=timeout) as response:
            response.read(1)
            status = response.getcode()
            final_url = response.geturl() or url
            redirected = _normalized_url(final_url) != _normalized_url(url)
            if status is not None and status >= 400:
                detail = f"HTTP {status}"
                if redirected:
                    detail += f"；最终地址：{final_url}"
                return SourceCheck(
                    source_id, title, url, "failed", status, final_url, detail
                )
            if redirected or (status is not None and 300 <= status < 400):
                detail = f"重定向后 HTTP {status}" if status is not None else "网页发生重定向"
                if final_url:
                    detail += f"；最终地址：{final_url}"
                return SourceCheck(
                    source_id, title, url, "redirected", status, final_url, detail
                )
            detail = f"HTTP {status}" if status is not None else "网页可访问"
            return SourceCheck(source_id, title, url, "success", status, final_url, detail)
    except HTTPError as error:
        status = error.code
        final_url = error.geturl() or url
        location = error.headers.get("Location", "") if error.headers else ""
        error.close()
        if 300 <= status < 400:
            detail = f"HTTP {status}"
            if location:
                try:
                    location = urljoin(final_url, location)
                    detail += f"；跳转地址：{location}"
                except ValueError:
                    location = ""
                    detail += "；跳转地址格式无效"
            return SourceCheck(
                source_id, title, url, "redirected", status, location or final_url, detail
            )
        detail = f"HTTP {status}"
        if _normalized_url(final_url) != _normalized_url(url):
            detail += f"；最终地址：{final_url}"
        return SourceCheck(source_id, title, url, "failed", status, final_url, detail)
    except (InvalidURL, ValueError) as error:
        return SourceCheck(source_id, title, url, "failed", detail=f"链接格式无效：{error}")
    except (URLError, OSError, HTTPException) as error:
        reason = getattr(error, "reason", error)
        detail = str(reason).strip() or "连接失败"
        return SourceCheck(source_id, title, url, "unreachable", detail=detail)


def check_saved_run(path: str | Path, timeout: float = 5.0) -> SourceCheckResult:
    """Check every non-empty HTTP(S) source URL in a saved run."""
    if not isfinite(timeout) or timeout <= 0:
        raise ValueError("检查超时必须是大于 0 的有限秒数")
    run = load_saved_run(path)
    checks = []
    for source in run["sources"]:
        url = source["url"].strip()
        is_http, _ = _http_url(url) if url else (False, "")
        if is_http:
            checks.append(_check_url(source, url, timeout))
    return SourceCheckResult(str(path), tuple(checks))


def render_markdown(result: SourceCheckResult) -> str:
    """Render source link checks and their summary in Simplified Chinese."""
    labels = {
        "success": "可访问",
        "failed": "失效",
        "redirected": "发生重定向",
        "unreachable": "无法连接",
    }
    counts = {status: result.count(status) for status in labels}
    lines = [
        "# 已保存研究来源链接检查",
        "",
        f"研究记录：`{result.run_path}`",
        "",
        (
            f"共检查 {result.checked_count} 条 HTTP(S) 来源链接："
            f"可访问 {counts['success']} 条、失效 {counts['failed']} 条、"
            f"发生重定向 {counts['redirected']} 条、无法连接 {counts['unreachable']} 条。"
        ),
        "",
    ]
    if counts["unreachable"]:
        lines.extend(("无法连接不一定代表链接失效，也可能由网络、DNS 或站点访问限制导致。", ""))
    if not result.checks:
        lines.extend(("未找到非空的 HTTP(S) 来源链接。", ""))
        return "\n".join(lines)

    lines.extend(("## 检查明细", ""))
    for check in result.checks:
        title = check.title or "（未填写标题）"
        detail = check.detail or labels[check.status]
        lines.append(
            f"- **{labels[check.status]}** `{check.source_id}` {title}：{detail}；"
            f"[来源链接](<{check.url}>)"
        )
    lines.append("")
    return "\n".join(lines)
