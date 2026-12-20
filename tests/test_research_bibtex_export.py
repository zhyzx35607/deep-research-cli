import json
import os
import re
import subprocess
import sys
from pathlib import Path

import bibtexparser
import pytest
from bibtexparser.bparser import BibTexParser

ROOT = Path(__file__).resolve().parents[1]


def _cli(*args, check=True):
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT / "src",
        env=environment,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def _write_project(path, sources):
    path.write_text(
        json.dumps(
            {"question": "离线报告中的证据来自哪里？", "sources": sources}, ensure_ascii=False
        ),
        encoding="utf-8",
    )
    return path


def _parse_bibtex(rendered):
    database = bibtexparser.loads(rendered, parser=BibTexParser(common_strings=False))
    assert not database.comments
    assert not database.preambles
    assert not database.strings
    keys = [entry["ID"] for entry in database.entries]
    assert len(keys) == len(set(keys))
    assert all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", key) for key in keys)
    return database.entries


def test_generated_report_bibtex_selects_cited_sources_and_keeps_known_metadata(tmp_path):
    project = json.loads((ROOT / "examples" / "saved-run.json").read_text(encoding="utf-8"))
    project["question"] = "如何阅读已保存的研究资料？"
    project["sources"][0]["text"] = "注意力机制允许模型关联输入序列中的不同位置。"
    project["sources"][3]["text"] = "此来源提供了 Works 接口的字段说明。"
    project_path = tmp_path / "研究项目.json"
    project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    report = tmp_path / "研究报告.md"
    _cli("report-export", project_path, "--out", report)

    original_report = report.read_bytes()
    original_project = project_path.read_bytes()
    assert all(
        source["title"] in report.read_text(encoding="utf-8") for source in project["sources"]
    )
    output = tmp_path / "引用" / "实际引用.bib"
    result = _cli(
        "citations", report, "--project", project_path, "--format", "bibtex", "--out", output
    )
    entries = _parse_bibtex(output.read_text(encoding="utf-8"))

    assert [entry["title"] for entry in entries] == [
        "Attention Is All You Need",
        "OpenAlex API: Works endpoint",
    ]
    paper, api = entries
    assert paper["author"] == " and ".join(project["sources"][0]["authors"])
    assert paper["year"] == "2017"
    assert paper["url"] == "https://arxiv.org/abs/1706.03762"
    assert api["url"] == "https://docs.openalex.org/api-entities/works"
    assert "author" not in api and "year" not in api
    assert "作者" in result.stderr and "年份" in result.stderr
    assert "已导出" in result.stdout and str(output) in result.stdout
    assert report.read_bytes() == original_report
    assert project_path.read_bytes() == original_project


def test_generated_report_bibtex_resolves_saved_bibliography_without_project(tmp_path):
    saved = json.loads(
        (ROOT / "examples" / "citation_index" / "run.json").read_text(encoding="utf-8")
    )
    source = saved["sources"][1]
    project = _write_project(tmp_path / "run.json", [source])
    report = tmp_path / "报告.md"
    _cli("report-export", project, "--out", report)

    result = _cli("citations", report, "--format", "bibtex")
    entries = _parse_bibtex(result.stdout)

    assert len(entries) == 1
    assert entries[0]["title"] == "夜间开放试点通知"
    assert entries[0]["author"] == "社区图书馆"
    assert entries[0]["year"] == "2025"
    assert entries[0]["url"] == "https://example.org/library/hours"
    assert not result.stderr


def test_bibtex_deduplicates_aliases_and_keeps_colliding_numbers_unique_and_stable(tmp_path):
    sources = [
        {"id": "alpha", "citation_number": 5, "title": "甲来源", "url": "https://example.org/a"},
        {"id": "beta", "citation_number": 5, "title": "乙来源", "url": "https://example.org/b"},
        {
            "id": "unused",
            "citation_number": 99,
            "title": "未引用",
            "url": "https://example.org/unused",
        },
    ]
    project = _write_project(tmp_path / "run.json", sources)
    report = tmp_path / "report.md"
    report.write_text(
        "# 研究报告\n## 证据\n甲 [5](#source-alpha)。再引 [8](https://example.org/a)。\n"
        "沿用编号 [8]，再次指向甲 [2](#source-alpha)。\n"
        "乙同样使用编号 [5](#source-beta)。再次引用乙 [6](#source-beta)。\n"
        "\n示例 `[99]`。\n\n```markdown\n[99]\n```\n\n    [99]\n"
        "\n## 参考文献\n[99] 未引用条目\n",
        encoding="utf-8",
    )
    original_report = report.read_bytes()
    original_project = project.read_bytes()

    first = _cli("citations", report, "--project", project, "--format", "bibtex").stdout
    repeated = _cli("citations", report, "--project", project, "--format", "bibtex").stdout
    entries = _parse_bibtex(first)

    assert [entry["url"] for entry in entries] == ["https://example.org/a", "https://example.org/b"]
    assert [entry["title"] for entry in entries] == ["甲来源", "乙来源"]
    assert first == repeated
    assert report.read_bytes() == original_report
    assert project.read_bytes() == original_project

    _write_project(project, list(reversed(sources)))
    reordered = _cli("citations", report, "--project", project, "--format", "bibtex").stdout
    assert reordered == first


def test_generated_report_bibtex_parses_chinese_and_special_characters(tmp_path):
    title = "中文 {资料} 50% & R_D #1 $5 ~ ^ \\\n第二行"
    url = "https://example.org/path_one?query=50%25&tag=a_b#section"
    project = _write_project(
        tmp_path / "run.json",
        [
            {
                "id": "special",
                "title": title,
                "authors": ["资料 & 研究组", "服务 {A} 组"],
                "publication_date": "2024-06-11",
                "url": url,
                "text": "此条研究材料包含中文和需要转义的符号。",
            }
        ],
    )
    report = tmp_path / "含特殊字符的报告.md"
    _cli("report-export", project, "--out", report)

    result = _cli("citations", report, "--project", project, "--format", "bibtex")
    entries = _parse_bibtex(result.stdout)

    assert len(entries) == 1
    assert entries[0]["title"] == (
        r"中文 \textbraceleft{}资料\textbraceright{} 50\% \& R\_D \#1 \$5 \textasciitilde{} "
        r"\textasciicircum{} \textbackslash{} 第二行"
    )
    assert entries[0]["author"] == (
        r"资料 \& 研究组 and 服务 \textbraceleft{}A\textbraceright{} 组"
    )
    assert entries[0]["year"] == "2024"
    assert entries[0]["url"] == url
    assert not result.stderr


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("title", "中文 {资料", r"中文 \textbraceleft{}资料"),
        ("title", "中文 资料}", r"中文 资料\textbraceright{}"),
        ("author", "研究 {作者", r"研究 \textbraceleft{}作者"),
        ("author", "研究 作者}", r"研究 作者\textbraceright{}"),
    ],
    ids=["title-left-brace", "title-right-brace", "author-left-brace", "author-right-brace"],
)
def test_generated_report_bibtex_parses_unmatched_braces(tmp_path, field, value, expected):
    source = {
        "id": "braces",
        "title": "中文研究资料",
        "authors": ["研究员"],
        "year": 2024,
        "url": "https://example.org/braces",
        "text": "这条引用应在独立解析器中保留。",
    }
    if field == "title":
        source["title"] = value
    else:
        source["authors"] = [value]
    project = _write_project(tmp_path / "run.json", [source])
    report = tmp_path / "report.md"
    _cli("report-export", project, "--out", report)

    result = _cli("citations", report, "--project", project, "--format", "bibtex")
    entries = _parse_bibtex(result.stdout)

    assert len(entries) == 1
    assert entries[0][field] == expected
    assert entries[0]["year"] == "2024"
    assert entries[0]["url"] == source["url"]
    assert not result.stderr


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        {"access_date": "2099-12-01", "fetched_at": "2099-12-01T12:00:00Z"},
        {"year": True},
        {"publication_date": "2024-02-30"},
        {"publication_date": "年份未知"},
        {"year": 2023, "publication_date": "2024-06-11"},
        {"authors": ["甲作者"], "author": "乙作者"},
    ],
    ids=[
        "missing",
        "access-date-only",
        "boolean-year",
        "invalid-date",
        "unknown-date",
        "conflicting-years",
        "conflicting-authors",
    ],
)
def test_bibtex_omits_missing_or_untrustworthy_authors_and_years(tmp_path, metadata):
    project = _write_project(
        tmp_path / "run.json",
        [
            {
                "id": "sparse",
                "title": "元数据不完整",
                "url": "https://example.org/sparse",
                **metadata,
            }
        ],
    )
    report = tmp_path / "report.md"
    report.write_text("正文证据 [1](#source-sparse)。\n", encoding="utf-8")

    result = _cli("citations", report, "--project", project, "--format", "bibtex")
    entries = _parse_bibtex(result.stdout)

    assert len(entries) == 1
    assert set(entries[0]) == {"ID", "ENTRYTYPE", "title", "url"}
    assert entries[0]["title"] == "元数据不完整"
    assert "未提供" in result.stderr and "仅导出已有字段" in result.stderr
    assert "作者" in result.stderr and "年份" in result.stderr


def test_bibtex_skips_missing_mappings_with_a_readable_chinese_warning(tmp_path):
    project = _write_project(
        tmp_path / "run.json",
        [
            {
                "id": "known",
                "citation_number": 7,
                "title": "已知来源",
                "url": "https://example.org/known",
            },
            {"id": "unrelated", "title": "不应按位置猜测的来源"},
        ],
    )
    report = tmp_path / "report.md"
    report.write_text(
        "缺失锚点 [7](#source-missing)，缺失编号 [2]，明确来源 [1](#source-known)。\n",
        encoding="utf-8",
    )

    result = _cli("citations", report, "--project", project, "--format", "bibtex")
    entries = _parse_bibtex(result.stdout)

    assert len(entries) == 1
    assert entries[0]["title"] == "已知来源"
    assert "[7] 未识别来源，已跳过" in result.stderr
    assert "[2] 未识别来源，已跳过" in result.stderr
    assert "缺少标题和有效链接" in result.stderr
    assert "Traceback" not in result.stderr
    assert "不应按位置猜测" not in result.stdout and "待核对" not in result.stdout


@pytest.mark.parametrize("reverse_sources", [False, True], ids=["original-order", "reversed-order"])
def test_bibtex_does_not_merge_different_anchors_with_only_one_known_url(
    tmp_path, reverse_sources
):
    sources = [
        {"id": "alpha", "citation_number": 1, "title": "同名来源", "url": "https://example.org/a"},
        {"id": "beta", "citation_number": 1, "title": "同名来源"},
    ]
    if reverse_sources:
        sources.reverse()
    project = _write_project(tmp_path / "run.json", sources)
    report = tmp_path / "report.md"
    report.write_text("正文证据 [1]。\n", encoding="utf-8")

    result = _cli("citations", report, "--project", project, "--format", "bibtex")

    assert _parse_bibtex(result.stdout) == []
    assert "[1] 未识别来源，已跳过" in result.stderr


@pytest.mark.parametrize("reverse_sources", [False, True], ids=["original-order", "reversed-order"])
def test_bibtex_completes_missing_metadata_for_the_same_anchor(tmp_path, reverse_sources):
    sources = [
        {"id": "alpha", "citation_number": 1, "title": "同名来源", "url": "https://example.org/a"},
        {
            "id": "alpha",
            "citation_number": 1,
            "title": "同名来源",
            "authors": ["甲作者"],
            "year": 2024,
        },
    ]
    if reverse_sources:
        sources.reverse()
    project = _write_project(tmp_path / "run.json", sources)
    report = tmp_path / "report.md"
    report.write_text("正文证据 [1]。\n", encoding="utf-8")

    result = _cli("citations", report, "--project", project, "--format", "bibtex")
    entries = _parse_bibtex(result.stdout)

    assert len(entries) == 1
    assert entries[0]["title"] == "同名来源"
    assert entries[0]["url"] == "https://example.org/a"
    assert entries[0]["author"] == "甲作者"
    assert entries[0]["year"] == "2024"
    assert not result.stderr


def test_bibtex_does_not_export_bibliography_or_code_without_body_citations(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(
        "# 没有正文引用的报告\n\n示例 `[1]`。\n\n```markdown\n[1]\n```\n"
        "\n## 参考文献\n[1] 仅存在于参考文献\n",
        encoding="utf-8",
    )
    _write_project(
        tmp_path / "report.md.sources.json",
        [{"citation_number": 1, "title": "仅存在于参考文献", "url": "https://example.org/unused"}],
    )
    output = tmp_path / "empty.bib"

    result = _cli("citations", report, "--format", "bibtex", "--out", output)

    assert output.read_text(encoding="utf-8") == ""
    assert _parse_bibtex(output.read_text(encoding="utf-8")) == []
    assert not result.stderr


@pytest.mark.parametrize("source_kind", ["explicit-project", "automatic-sidecar"])
@pytest.mark.parametrize("target_kind", ["report", "sources", "report-symlink", "sources-hardlink"])
def test_bibtex_refuses_to_overwrite_inputs_or_filesystem_aliases(
    tmp_path, source_kind, target_kind
):
    report = tmp_path / "report.md"
    report.write_text("正文引用 [1](#source-known)。\n", encoding="utf-8")
    source_name = "run.json" if source_kind == "explicit-project" else "report.md.sources.json"
    project = _write_project(
        tmp_path / source_name,
        [{"id": "known", "title": "已知来源", "url": "https://example.org/known"}],
    )
    original_report = report.read_bytes()
    original_project = project.read_bytes()
    target = report if target_kind.startswith("report") else project
    if target_kind == "report-symlink":
        target = tmp_path / "report-link.bib"
        target.symlink_to(report)
    elif target_kind == "sources-hardlink":
        target = tmp_path / "sources-link.bib"
        target.hardlink_to(project)
    args = ["citations", report, "--format", "bibtex", "--out", target]
    if source_kind == "explicit-project":
        args.extend(("--project", project))

    result = _cli(*args, check=False)

    assert result.returncode != 0
    assert "不能覆盖" in result.stderr
    assert "报告" in result.stderr and "来源" in result.stderr
    assert report.read_bytes() == original_report
    assert project.read_bytes() == original_project
