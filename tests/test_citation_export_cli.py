import json
import os
import subprocess
import sys
from pathlib import Path

from deep_research.citation_export import render_citations

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "saved-run.json"


def _run_cli(*args):
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", "citation-export", *map(str, args)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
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
    assert "author = {Ada Lovelace}" in bibtex
    assert "title = {Salt \\& pepper}" in bibtex
    assert "date = {2024}" in bibtex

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

