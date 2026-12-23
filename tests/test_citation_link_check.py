from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from deep_research.citation_link_check import check_report_links, render_markdown
from deep_research.citation_link_check import core as link_check_core


class _Response:
    def __init__(self, status: int, url: str, body: bytes = b"") -> None:
        self.status = status
        self.url = url
        self.body = body
        self.read_sizes: list[int] = []

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def getcode(self) -> int:
        return self.status

    def geturl(self) -> str:
        return self.url

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return self.body[:size]


def _report(tmp_path, text: str):
    path = tmp_path / "report.md"
    path.write_text(text, encoding="utf-8")
    return path


def _http_error(request: Request, status: int) -> HTTPError:
    return HTTPError(request.full_url, status, "test response", None, None)


@pytest.mark.parametrize("redirected", (False, True))
def test_deduplicates_url_and_keeps_every_body_and_reference_location(
    tmp_path, monkeypatch, redirected
):
    url = "https://example.test/article"
    destination = "https://example.test/final" if redirected else url
    report = _report(
        tmp_path,
        "\n".join(
            (
                "# Findings",
                f"First use [1](<{url}>).",
                f"Repeated [1](<{url}>) and [2](<{url}>).",
                "## References",
                f"[1] Alpha: <{url}>",
                f"[2] Beta: <{url}>",
            )
        ),
    )
    requests: list[Request] = []

    def urlopen(request: Request, timeout: float) -> _Response:
        requests.append(request)
        return _Response(200, destination)

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report)

    assert len(requests) == 1
    assert requests[0].get_method() == "HEAD"
    assert result.checked_count == 1
    check = result.checks[0]
    assert check.status == "accessible"
    assert check.url == url
    assert check.final_url == destination
    assert (f"最终地址：{destination}" in render_markdown(result)) == redirected
    assert check.duplicate
    citations = {citation.key: citation for citation in check.citations}
    first_line = "First use [1](<https://example.test/article>)."
    repeated_line = "Repeated [1](<https://example.test/article>) and [2](<https://example.test/article>)."
    assert [
        (location.citation, location.chapter, location.line, location.column, location.context)
        for location in citations["1"].locations
    ] == [
        ("[1]", "Findings", 2, first_line.index("[1]") + 1, first_line),
        ("[1]", "Findings", 3, repeated_line.index("[1]") + 1, repeated_line),
    ]
    assert [
        (location.citation, location.chapter, location.line, location.column, location.context)
        for location in citations["2"].locations
    ] == [
        ("[2]", "Findings", 3, repeated_line.index("[2]") + 1, repeated_line),
    ]
    assert [(reference.key, reference.line) for reference in citations["1"].references] == [
        ("1", 5)
    ]
    assert [(reference.key, reference.line) for reference in citations["2"].references] == [
        ("2", 6)
    ]


@pytest.mark.parametrize("head_status", (405, 501))
@pytest.mark.parametrize("redirected", (False, True))
def test_unsupported_head_falls_back_to_get_with_a_bounded_read(
    tmp_path, monkeypatch, head_status, redirected
):
    url = "https://example.test/large"
    destination = "https://example.test/final" if redirected else url
    report = _report(tmp_path, f"# Findings\n[1](<{url}>)\n")
    requests: list[Request] = []
    response = _Response(206, destination, b"x" * 100)

    def urlopen(request: Request, timeout: float) -> _Response:
        requests.append(request)
        if request.get_method() == "HEAD":
            raise _http_error(request, head_status)
        return response

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report, max_bytes=7)

    assert [request.get_method() for request in requests] == ["HEAD", "GET"]
    assert requests[0].get_header("Range") is None
    assert requests[1].get_header("Range") == "bytes=0-6"
    assert response.read_sizes == [7]
    assert result.checks[0].status == "accessible"
    assert result.checks[0].url == url
    assert result.checks[0].final_url == destination
    assert (f"最终地址：{destination}" in render_markdown(result)) == redirected


def test_report_bibliography_takes_precedence_over_reordered_project_sources(tmp_path, monkeypatch):
    cited_url = "https://example.test/cited"
    unrelated_url = "https://example.test/unrelated"
    report = _report(
        tmp_path,
        f"# Findings\nCited claim [1].\n## References\n[1] Actual source: <{cited_url}>\n",
    )
    project = tmp_path / "project.json"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {"id": "unrelated", "title": "Other source", "url": unrelated_url},
                    {"id": "actual", "title": "Actual source", "url": cited_url},
                ]
            }
        ),
        encoding="utf-8",
    )
    requested: list[str] = []

    def urlopen(request: Request, timeout: float) -> _Response:
        requested.append(request.full_url)
        return _Response(200, request.full_url)

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report, project)

    assert requested == [cited_url]
    assert result.checked_count == 1
    citation = result.checks[0].citations[0]
    assert citation.title == "Actual source"
    assert [location.line for location in citation.locations] == [2]
    assert [reference.line for reference in citation.references] == [4]


def test_project_order_is_a_fallback_when_report_has_no_matching_bibliography(
    tmp_path, monkeypatch
):
    url = "https://example.test/project-source"
    report = _report(tmp_path, "# Findings\nCited claim [1].\n")
    project = tmp_path / "project.json"
    project.write_text(
        json.dumps({"sources": [{"id": "saved-source", "title": "Saved", "url": url}]}),
        encoding="utf-8",
    )
    requested: list[str] = []

    def urlopen(request: Request, timeout: float) -> _Response:
        requested.append(request.full_url)
        return _Response(200, request.full_url)

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report, project)

    assert requested == [url]
    assert [location.line for location in result.checks[0].citations[0].locations] == [2]


@pytest.mark.parametrize(("scheme", "port"), (("http", 80), ("https", 443)))
def test_url_deduplication_keeps_trailing_slashes_but_ignores_fragments_and_default_ports(
    tmp_path, monkeypatch, scheme, port
):
    url = f"{scheme}://example.test/article"
    report = _report(
        tmp_path,
        (
            f"# Findings\n[1](<{scheme}://EXAMPLE.test:{port}/article#first>)\n"
            f"[2](<{url}#second>)\n[3](<{url}/>)\n"
        ),
    )
    requested: list[str] = []

    def urlopen(request: Request, timeout: float) -> _Response:
        requested.append(request.full_url)
        return _Response(200, request.full_url)

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report)

    assert requested == [url, f"{url}/"]
    assert result.checked_count == 2
    assert result.checks[0].duplicate
    assert not result.checks[1].duplicate


@pytest.mark.parametrize(
    ("http_status", "expected_status"),
    (
        (401, "authentication_required"),
        (403, "restricted"),
        (404, "clearly_broken"),
        (410, "clearly_broken"),
        (429, "restricted"),
        (500, "request_failed"),
        (503, "request_failed"),
        (302, "request_failed"),
    ),
)
def test_http_status_classifications_do_not_trigger_get_fallback(
    tmp_path, monkeypatch, http_status, expected_status
):
    url = "https://example.test/status"
    report = _report(tmp_path, f"# Findings\n[1](<{url}>)\n")
    methods: list[str] = []

    def urlopen(request: Request, timeout: float):
        methods.append(request.get_method())
        raise _http_error(request, http_status)

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report)

    assert methods == ["HEAD"]
    assert result.checks[0].status == expected_status
    assert (result.checks[0].status == "clearly_broken") == (http_status in {404, 410})
    assert result.checks[0].http_status == http_status
    assert result.checks[0].final_url == url
    assert "最终地址：" not in render_markdown(result)


def test_timeout_is_not_classified_as_broken_or_retried_with_get(tmp_path, monkeypatch):
    url = "https://example.test/slow"
    report = _report(tmp_path, f"# Findings\n[1](<{url}>)\n")
    methods: list[str] = []

    def urlopen(request: Request, timeout: float):
        methods.append(request.get_method())
        raise URLError(TimeoutError("timed out"))

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report)

    assert methods == ["HEAD"]
    assert result.checks[0].status == "request_failed"
    assert result.checks[0].http_status is None
    assert result.checks[0].final_url is None
    assert result.count("clearly_broken") == 0
    assert "超时" in result.checks[0].detail
    assert "最终地址：" not in render_markdown(result)


def test_redirect_followed_by_success_is_explicitly_classified(tmp_path, monkeypatch):
    url = "https://example.test/redirect"
    report = _report(tmp_path, f"# Findings\n[1](<{url}>)\n")
    destination = "https://example.test/final"

    monkeypatch.setattr(
        link_check_core,
        "_open_request",
        lambda request, timeout: _Response(200, destination),
    )

    result = check_report_links(report)
    markdown = render_markdown(result)

    assert result.checks[0].status == "accessible"
    assert result.checks[0].url == url
    assert result.checks[0].final_url == destination
    assert "**可访问**" in markdown
    assert "HTTP 200；已跟随重定向" in markdown
    assert f"最终地址：{destination}" in markdown
    assert f"[打开链接](<{url}>)" in markdown


@pytest.mark.parametrize(
    ("http_status", "expected_status"),
    (
        (401, "authentication_required"),
        (403, "restricted"),
        (404, "clearly_broken"),
        (410, "clearly_broken"),
        (429, "restricted"),
        (500, "request_failed"),
        (302, "request_failed"),
    ),
)
def test_redirect_final_url_is_preserved_for_http_errors(
    tmp_path, monkeypatch, http_status, expected_status
):
    url = "https://example.test/redirect"
    destination = "https://example.test/final"
    report = _report(tmp_path, f"# Findings\n[1](<{url}>)\n")
    methods: list[str] = []

    def urlopen(request: Request, timeout: float):
        methods.append(request.get_method())
        raise HTTPError(destination, http_status, "test response", None, None)

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report)
    markdown = render_markdown(result)

    assert methods == ["HEAD"]
    assert result.checks[0].url == url
    assert result.checks[0].status == expected_status
    assert result.checks[0].http_status == http_status
    assert result.checks[0].final_url == destination
    assert f"HTTP {http_status}" in markdown
    assert f"最终地址：{destination}" in markdown


def test_credentials_are_rejected_without_a_request_or_rendered_secrets(tmp_path, monkeypatch):
    report = _report(
        tmp_path,
        "# Findings\n[1](<https://citation-user:private-password@example.test/article>)\n",
    )
    requested: list[str] = []

    def urlopen(request: Request, timeout: float) -> _Response:
        requested.append(request.full_url)
        return _Response(200, request.full_url)

    monkeypatch.setattr(link_check_core, "_open_request", urlopen)

    result = check_report_links(report)
    markdown = render_markdown(result)

    assert requested == []
    assert result.checks[0].url == "https://example.test/article"
    assert result.checks[0].status == "request_failed"
    assert result.checks[0].final_url is None
    assert "认证凭据" in markdown
    assert "拒绝发送请求" in markdown
    assert "citation-user" not in markdown
    assert "private-password" not in markdown


@pytest.mark.parametrize(
    "destination",
    (
        "https://citation-user:private-password@example.test/article",
        "ftp://example.test/article",
    ),
)
def test_redirect_handler_rejects_credentials_and_non_http_schemes(destination):
    request = Request("https://example.test/redirect", method="HEAD")

    redirected = link_check_core._SafeRedirectHandler().redirect_request(
        request, None, 302, "Found", {}, destination
    )

    assert redirected is None


def test_redirect_handler_does_not_forward_authentication_headers():
    request = Request(
        "https://example.test/redirect",
        method="HEAD",
        headers={"Authorization": "private-token", "Proxy-Authorization": "proxy-token"},
    )

    redirected = link_check_core._SafeRedirectHandler().redirect_request(
        request, None, 302, "Found", {}, "https://example.test/final"
    )

    assert redirected is not None
    assert redirected.full_url == "https://example.test/final"
    assert redirected.get_method() == "HEAD"
    assert redirected.get_header("Authorization") is None
    assert redirected.get_header("Proxy-authorization") is None
