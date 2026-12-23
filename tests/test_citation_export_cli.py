import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from deep_research.citation_export import render_citations

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "saved-run.json"


def _run_cli(*args, check=True):
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", "citation-export", *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=check,
    )


def test_project_exports_bibtex_and_csl_json_with_source_numbers_and_metadata(tmp_path):
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    project["sources"][0]["access_date"] = "2026-12-10"
    project_path = tmp_path / "saved-run.json"
    project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")

    outputs = {}
    for export_format, suffix in (("bibtex", ".bib"), ("csl-json", ".json")):
        output = tmp_path / f"references{suffix}"
        result = _run_cli(
            project_path, "--format", export_format, "--out", output
        )
        assert f"已导出引用：{output}（4 条来源）" in result.stdout
        outputs[export_format] = output.read_text(encoding="utf-8")

    bibtex = outputs["bibtex"]
    assert bibtex.count("@misc{") == 4
    assert "@misc{source1," in bibtex
    assert "报告来源编号：[1]（来源 ID：src-001）" in bibtex
    assert "author = {Ashish Vaswani and Noam Shazeer" in bibtex
    assert "date = {2017-06-12}" in bibtex
    assert "urldate = {2026-12-10}" in bibtex
    assert "url = {https://arxiv.org/abs/1706.03762}" in bibtex
    assert "url = {https://doi.org/10.1162/tacl_a_00276}" in bibtex
    assert "@misc{source4," in bibtex

    citations = json.loads(outputs["csl-json"])
    assert len(citations) == 4
    assert [citation["citation-number"] for citation in citations] == [1, 2, 3, 4]
    first = citations[0]
    assert first["id"] == "src-001"
    assert first["title"] == "Attention Is All You Need"
    assert first["author"][0] == {"literal": "Ashish Vaswani"}
    assert first["issued"] == {"date-parts": [[2017, 6, 12]]}
    assert first["accessed"] == {"date-parts": [[2026, 12, 10]]}
    assert first["URL"] == "https://arxiv.org/abs/1706.03762"
    assert citations[2]["URL"] == "https://doi.org/10.1162/tacl_a_00276"
    sparse = citations[3]
    assert sparse["note"] == "报告来源编号：[4]（来源 ID：src-004）"
    assert sparse["title"] == "OpenAlex API: Works endpoint"
    assert "author" not in sparse
    assert "issued" not in sparse
    assert sparse["URL"] == "https://docs.openalex.org/api-entities/works"


def test_selected_source_and_report_section_keep_original_citation_number(tmp_path):
    selected_output = tmp_path / "selected.json"
    _run_cli(
        PROJECT,
        "--format",
        "csl-json",
        "--source",
        "src-002",
        "--out",
        selected_output,
    )
    selected = json.loads(selected_output.read_text(encoding="utf-8"))
    assert len(selected) == 1
    assert selected[0]["id"] == "src-002"
    assert selected[0]["citation-number"] == 2

    report = tmp_path / "report.md"
    report.write_text(
        "# 报告\n\n## 证据\n\n支持结论的来源 [1] 和 [2]。\n\n"
        "## 结论\n\n另一项研究指出 [3]。\n",
        encoding="utf-8",
    )
    section_output = tmp_path / "section.bib"
    result = _run_cli(
        PROJECT,
        "--format",
        "bibtex",
        "--report",
        report,
        "--section",
        "结论",
        "--out",
        section_output,
    )
    bibtex = section_output.read_text(encoding="utf-8")
    assert f"已导出引用：{section_output}（1 条来源）" in result.stdout
    assert "@misc{source3," in bibtex
    assert "报告来源编号：[3]（来源 ID：src-003）" in bibtex
    assert "@misc{source1," not in bibtex
    assert "@misc{source2," not in bibtex


def test_formatters_convert_author_date_and_escape_bibtex_fields():
    source = {
        "citation_number": 7,
        "source_id": "study-7",
        "title": "Salt & pepper",
        "authors": [{"given": "Ada", "family": "Lovelace"}],
        "date": "2024",
        "access_date": "2025-02-03",
        "url": "https://example.org/study",
    }

    bibtex = render_citations([source], "bibtex")
    assert "@misc{source7," in bibtex
    assert "author = {Lovelace, Ada}" in bibtex
    assert "title = {Salt \\& pepper}" in bibtex
    assert "date = {2024}" in bibtex
    assert "year = {2024}" in bibtex

    citation = json.loads(render_citations([source], "csl-json"))[0]
    assert citation["citation-number"] == 7
    assert citation["author"] == [{"given": "Ada", "family": "Lovelace"}]
    assert citation["issued"] == {"date-parts": [[2024]]}
    assert citation["accessed"] == {"date-parts": [[2025, 2, 3]]}


def test_formatters_support_legacy_source_aliases_and_omit_missing_access_date():
    source = {
        "id": "legacy-8",
        "citation_number": 8,
        "name": "Legacy source title",
        "author": "Grace Hopper",
        "source_date": "2023-04-05",
        "publication_date": "2024-01-02",
        "link": "https://example.org/legacy-source",
    }

    bibtex = render_citations([source], "bibtex")
    assert "title = {Legacy source title}" in bibtex
    assert "author = {Grace Hopper}" in bibtex
    assert "date = {2023-04-05}" in bibtex
    assert "url = {https://example.org/legacy-source}" in bibtex
    assert "urldate =" not in bibtex

    citation = json.loads(render_citations([source], "csl-json"))[0]
    assert citation["citation-number"] == 8
    assert citation["title"] == "Legacy source title"
    assert citation["author"] == [{"literal": "Grace Hopper"}]
    assert citation["issued"] == {"date-parts": [[2023, 4, 5]]}
    assert citation["URL"] == "https://example.org/legacy-source"
    assert "accessed" not in citation


def test_source_filtering_handles_duplicate_ids_and_citation_numbers(tmp_path):
    project_path = tmp_path / "duplicates.json"
    project_path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "duplicate-id",
                        "citation_number": 7,
                        "title": "First shared source",
                        "author": "Ada Lovelace",
                        "date": "2024",
                    },
                    {
                        "id": "duplicate-id",
                        "citation_number": 8,
                        "title": "Second shared source",
                        "author": "Grace Hopper",
                        "date": "2023",
                    },
                    {
                        "id": "other-id",
                        "citation_number": 7,
                        "title": "Other number-seven source",
                        "author": "Katherine Johnson",
                        "date": "2022",
                    },
                    {
                        "id": "excluded-id",
                        "citation_number": 9,
                        "title": "Excluded source",
                        "author": "Dorothy Vaughan",
                        "date": "2021",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "selected.bib"

    result = _run_cli(
        project_path,
        "--source",
        "duplicate-id",
        "--source",
        "7",
        "--format",
        "bibtex",
        "--out",
        output,
    )

    bibtex = output.read_text(encoding="utf-8")
    assert f"已导出引用：{output}（3 条来源）" in result.stdout
    assert "@misc{source7," in bibtex
    assert "@misc{source8," in bibtex
    assert "@misc{source7-2," in bibtex
    assert "title = {First shared source}" in bibtex
    assert "title = {Second shared source}" in bibtex
    assert "title = {Other number-seven source}" in bibtex
    assert "Excluded source" not in bibtex


def test_existing_output_is_not_overwritten(tmp_path):
    output = tmp_path / "existing.bib"
    output.write_text("keep this bibliography\n", encoding="utf-8")

    result = _run_cli(
        PROJECT,
        "--format",
        "bibtex",
        "--out",
        output,
        check=False,
    )

    assert result.returncode == 1
    assert "输出文件已存在，未覆盖" in result.stderr
    assert output.read_text(encoding="utf-8") == "keep this bibliography\n"


def test_empty_source_list_does_not_create_output(tmp_path):
    project_path = tmp_path / "empty.json"
    project_path.write_text(json.dumps({"sources": []}), encoding="utf-8")
    output = tmp_path / "empty.bib"

    result = _run_cli(
        project_path,
        "--format",
        "bibtex",
        "--out",
        output,
        check=False,
    )

    assert result.returncode == 1
    assert "没有可导出的来源；未创建输出文件。" in result.stderr
    assert not output.exists()


def test_missing_author_and_year_emit_notes_and_omit_bibtex_fields(tmp_path):
    project_path = tmp_path / "sparse.json"
    project_path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "sparse-source",
                        "title": "Sparse source",
                        "url": "https://example.org/sparse",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "sparse.bib"

    result = _run_cli(
        project_path,
        "--format",
        "bibtex",
        "--out",
        output,
    )

    bibtex = output.read_text(encoding="utf-8")
    assert "缺少作者，已省略 author 字段" in result.stderr
    assert "缺少可用年份，已省略 year 字段" in result.stderr
    assert "@misc{source1," in bibtex
    assert "title = {Sparse source}" in bibtex
    assert "url = {https://example.org/sparse}" in bibtex
    assert "author =" not in bibtex
    assert "date =" not in bibtex
    assert "year =" not in bibtex


@pytest.mark.parametrize(
    ("date_field", "date_value", "expected_year", "expected_date"),
    [
        ("year", 2022, "2022", None),
        ("publication_year", 2021, "2021", None),
        ("published_date", "2020-04-05", "2020", "2020-04-05"),
        ("source_date", "2023", "2023", "2023"),
    ],
)
def test_date_metadata_aliases_export_year_without_missing_year_warning(
    tmp_path, date_field, date_value, expected_year, expected_date
):
    project_path = tmp_path / "explicit-years.json"
    project_path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "year-source",
                        "citation_number": 1,
                        "title": "Explicit year source",
                        "author": "Ada Lovelace",
                        date_field: date_value,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "explicit-years.bib"

    result = _run_cli(
        project_path,
        "--format",
        "bibtex",
        "--out",
        output,
    )

    bibtex = output.read_text(encoding="utf-8")
    assert f"year = {{{expected_year}}}" in bibtex
    if expected_date is None:
        assert "date =" not in bibtex
    else:
        assert f"date = {{{expected_date}}}" in bibtex
    assert "缺少可用年份" not in result.stderr


def test_empty_author_values_emit_notes_and_omit_bibtex_fields(tmp_path):
    project_path = tmp_path / "empty-authors.json"
    project_path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "empty-author-list",
                        "citation_number": 1,
                        "title": "Empty author list",
                        "authors": [{}],
                        "date": "2022",
                    },
                    {
                        "id": "blank-author-string",
                        "citation_number": 2,
                        "title": "Blank author string",
                        "authors": "   ",
                        "date": "2021",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "empty-authors.bib"

    result = _run_cli(
        project_path,
        "--format",
        "bibtex",
        "--out",
        output,
    )

    bibtex = output.read_text(encoding="utf-8")
    assert result.stderr.count("缺少作者，已省略 author 字段") == 2
    assert "author =" not in bibtex


@pytest.mark.parametrize(
    ("authors", "expected_author"),
    [
        (
            [{"literal": "Research and Development Group"}],
            "{Research and Development Group}",
        ),
        (
            [{"name": "Research and Development Group"}],
            "{Research and Development Group}",
        ),
        ([{"given": "Ada", "family": "Lovelace"}], "Lovelace, Ada"),
        ([{"family": "Lovelace"}], "Lovelace"),
    ],
)
def test_structured_and_literal_authors_are_exported_without_warning(
    tmp_path, authors, expected_author
):
    project_path = tmp_path / "structured-author.json"
    project_path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "structured-author",
                        "title": "Structured author source",
                        "authors": authors,
                        "date": "2024",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "structured-author.bib"

    result = _run_cli(
        project_path,
        "--format",
        "bibtex",
        "--out",
        output,
    )

    bibtex = output.read_text(encoding="utf-8")
    assert f"author = {{{expected_author}}}" in bibtex
    assert "缺少作者" not in result.stderr


def test_bibtex_url_with_braces_and_backslashes_remains_parseable(tmp_path):
    bibtexparser = pytest.importorskip("bibtexparser")
    source = {
        "citation_number": 1,
        "title": "URL parser safety",
        "author": "Ada Lovelace",
        "date": "2024",
        "url": r"https://example.org/path/{query}\value?x=1&y=}",
    }
    project_path = tmp_path / "unsafe-url.json"
    project_path.write_text(json.dumps({"sources": [source]}), encoding="utf-8")
    output = tmp_path / "unsafe-url.bib"

    _run_cli(project_path, "--format", "bibtex", "--out", output)

    entries = bibtexparser.loads(output.read_text(encoding="utf-8")).entries

    assert len(entries) == 1
    assert entries[0]["ID"] == "source1"
    assert entries[0]["title"] == "URL parser safety"
    assert entries[0]["author"] == "Ada Lovelace"
    assert entries[0]["year"] == "2024"
    assert entries[0]["url"]


def test_citation_key_cleaning_collisions_receive_unique_suffixes():
    sources = [
        {
            "citation_number": "a/b",
            "title": "Slash citation number",
        },
        {
            "citation_number": "a?b",
            "title": "Question citation number",
        },
    ]

    bibtex = render_citations(sources, "bibtex")

    assert "@misc{sourcea-b," in bibtex
    assert "@misc{sourcea-b-2," in bibtex

