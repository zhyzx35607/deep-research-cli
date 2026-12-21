import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _cli(*args, check=True):
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT / "src",
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def test_citations_resolves_report_export_anchors_from_bibliography_alone(tmp_path):
    project = tmp_path / "project.json"
    shutil.copyfile(ROOT / "examples" / "renewables-run.json", project)
    report = tmp_path / "报告.md"
    _cli("report-export", project, "--out", report)

    index = _cli("citations", report).stdout
    assert "## [1] Renewables 2024" in index
    assert "[打开来源](<https://www.iea.org/reports/renewables-2024>)" in index
    assert "Global renewable capacity additions" in index
    assert "**参考文献**" not in index
    assert "共 20 处引用，合并为 3 条" in index

    data = json.loads(project.read_text(encoding="utf-8"))
    data["sources"].reverse()
    project.write_text(json.dumps(data), encoding="utf-8")
    assert _cli("citations", report, "--project", project).stdout == index


def test_citations_preserves_structured_authors_from_report_export(tmp_path):
    project = tmp_path / "project.json"
    shutil.copyfile(ROOT / "examples" / "citation_index" / "run.json", project)
    report = tmp_path / "报告.md"
    _cli("report-export", project, "--out", report)

    bibtex = _cli("citations", report, "--project", project, "--format", "bibtex")

    assert "author = {资料组 and 服务组}" in bibtex.stdout
    assert "year = {2025}" in bibtex.stdout


def test_citations_groups_body_uses_in_reading_order_and_keeps_original_locations(tmp_path):
    report = tmp_path / "简报.md"
    report.write_text(
        "# 简报\n## 调查\n增长 [2]。\n## 结论\n趋势延续 [2]。对照 [1, 9]。\n\n"
        "示例 `[3]`。\n\n```md\n[4]\n```\n\n    [5]\n\n"
        "## 参考文献\n[6] 未引用条目\n",
        encoding="utf-8",
    )
    sources = [
        {"title": "基准", "url": "https://example.org/base", "citation_number": 1},
        {"title": "年度统计", "url": "https://example.org/year", "citation_number": 2},
    ]
    bundle = tmp_path / "简报.md.sources.json"
    bundle.write_text(json.dumps({"sources": sources}), encoding="utf-8")

    index = _cli("citations", report).stdout
    assert re.findall(r"^## \[(\d+)\]", index, re.MULTILINE) == ["2", "1", "9"]
    first, rest = index.split("## [1] 基准")
    assert "## [2] 年度统计" in first
    assert "[打开来源](<https://example.org/year>)" in first
    assert "**调查** · 第 3 行，第 4 列：增长" in first
    assert "**结论** · 第 5 行，第 6 列：趋势延续" in first
    baseline, missing = rest.split("## [9] 待核对")
    assert "[打开来源](<https://example.org/base>)" in baseline
    assert "对照" in missing and "[打开来源]" not in missing

    project = bundle.rename(tmp_path / "项目.json")
    output = tmp_path / "清单.md"
    _cli("citations", report, "--project", project, "--out", output)
    assert output.read_text(encoding="utf-8") == index


def test_citations_refuses_to_overwrite_report_or_auto_detected_sources(tmp_path):
    report = tmp_path / "report.md"
    report.write_text("正文 [1]。", encoding="utf-8")
    bundle = tmp_path / "report.md.sources.json"
    bundle.write_text('{"sources": []}', encoding="utf-8")

    for export_format in ("markdown", "bibtex", "ris"):
        args = ("citations", report, "--format", export_format)
        for path in (report, bundle):
            original = path.read_bytes()
            result = _cli(*args, "--out", path, check=False)
            assert result.returncode != 0
            assert "不能覆盖" in result.stderr
            assert path.read_bytes() == original


def test_citations_does_not_resolve_unknown_anchor_by_project_position(tmp_path):
    project = tmp_path / "project.json"
    project.write_text(
        json.dumps({"sources": [{"id": "known", "title": "Known source"}]}),
        encoding="utf-8",
    )
    report = tmp_path / "report.md"
    report.write_text("正文 [1](#source-unknown)\n", encoding="utf-8")

    index = _cli("citations", report, "--project", project).stdout
    assert "## [1] 待核对" in index
    assert "Known source" not in index


def test_citations_does_not_resolve_plain_number_by_project_position(tmp_path):
    project = tmp_path / "project.json"
    project.write_text(
        json.dumps({"sources": [{"id": "known", "title": "Known source"}]}),
        encoding="utf-8",
    )
    report = tmp_path / "report.md"
    report.write_text("正文 [1]\n", encoding="utf-8")

    index = _cli("citations", report, "--project", project).stdout
    assert "## [1] 待核对" in index
    assert "Known source" not in index


def _index_with_project(tmp_path, markdown, sources):
    project = tmp_path / "project.json"
    project.write_text(json.dumps({"sources": sources}), encoding="utf-8")
    report = tmp_path / "report.md"
    report.write_text(markdown, encoding="utf-8")
    return _cli("citations", report, "--project", project).stdout


def test_citations_keeps_equal_numbers_with_distinct_anchors_separate(tmp_path):
    index = _index_with_project(
        tmp_path,
        "# Report\n## Findings\nAlpha evidence [1](#source-alpha).\n"
        "Beta evidence [1](#source-beta).\nUnclear evidence [1].\n",
        [
            {"id": "alpha", "citation_number": 1, "title": "Alpha source"},
            {"id": "beta", "citation_number": 1, "title": "Beta source"},
        ],
    )

    entries = re.split(r"(?=^## \[)", index, flags=re.MULTILINE)[1:]
    assert [entry.splitlines()[0] for entry in entries] == [
        "## [1] Alpha source",
        "## [1] Beta source",
        "## [1] 待核对",
    ]
    alpha, beta, unclear = entries
    assert "第 3 行" in alpha and "Alpha evidence" in alpha
    assert "Beta evidence" not in alpha
    assert "第 4 行" in beta and "Beta evidence" in beta
    assert "Alpha evidence" not in beta
    assert "第 5 行" in unclear and "Unclear evidence" in unclear
    assert "Unclear evidence" not in alpha + beta


def test_citations_keeps_a_direct_url_without_a_title_for_review(tmp_path):
    report = tmp_path / "report.md"
    report.write_text("正文 [7](https://example.org/untitled)\n", encoding="utf-8")

    index = _cli("citations", report).stdout
    assert "## [7] 待核对" in index
    assert "[打开来源](<https://example.org/untitled>)" in index


def test_citations_distinguishes_body_from_link_definitions_and_outline_metadata(tmp_path):
    report = tmp_path / "报告.md"
    report.write_text(
        '# 进展\n## 调查\n统计 [3]，访谈 [1]。\n\n[3]: <https://example.org/stats> "统计表"\n'
        "\n## 来源\n[1] 访谈记录（ID：`notes`）\n",
        encoding="utf-8",
    )

    index = _cli("citations", report).stdout
    assert "共 2 处引用，合并为 2 条" in index
    assert "## [3] 统计表\n\n[打开来源](<https://example.org/stats>)" in index
    assert "## [1] 访谈记录\n\n未提供可用的来源链接。" in index


def test_citations_groups_project_anchor_direct_url_and_later_plain_number(tmp_path):
    url = "https://example.org/stats(annual)"
    index = _index_with_project(
        tmp_path,
        f"项目 [2](#source-stats)\n直链 [8]({url})\n再引 [8]\n",
        [{"id": "stats", "title": "Statistics", "url": url}],
    )

    assert "共 3 处引用，合并为 1 条" in index
    assert "## [2] [8] Statistics" in index.splitlines()
    assert "直链 [8]\n" in index
    assert index.count(f"[打开来源](<{url}>)") == 1
    assert re.findall(r"第 (\d+) 行", index) == ["1", "2", "3"]


def test_citations_coalesces_different_numbers_for_the_same_anchor(tmp_path):
    source = {
        "id": "canonical",
        "citation_number": 1,
        "title": "Canonical source",
        "url": "https://example.org/canonical",
    }
    index = _index_with_project(
        tmp_path,
        "# Report\n## Findings\nFirst evidence [1](#source-canonical).\n"
        "Second evidence [2](#source-canonical).\n",
        [source],
    )

    assert "共 2 处引用，合并为 1 条" in index
    assert index.splitlines().count("## [1] [2] Canonical source") == 1
    assert index.count("[打开来源](<https://example.org/canonical>)") == 1
    assert "第 3 行" in index and "First evidence" in index
    assert "第 4 行" in index and "Second evidence" in index


def test_citations_does_not_fall_back_to_explicit_number_for_unknown_anchor(tmp_path):
    source = {
        "id": "known",
        "citation_number": 1,
        "title": "Known source",
        "url": "https://example.org/known",
    }
    index = _index_with_project(tmp_path, "正文 [1](#source-unknown)\n", [source])

    assert "## [1] 待核对" in index
    assert "Known source" not in index
    assert "https://example.org/known" not in index


def test_citations_does_not_invent_an_anchor_from_a_missing_project_id(tmp_path):
    index = _index_with_project(
        tmp_path,
        "正文 [1](#source-source-1)\n",
        [{"title": "Missing ID", "url": "https://example.org/missing"}],
    )

    assert "## [1] 待核对" in index
    assert "Missing ID" not in index and "[打开来源]" not in index


def test_citations_does_not_assign_colliding_project_anchors_by_array_order(tmp_path):
    index = _index_with_project(
        tmp_path,
        "正文 [1](#source-team-a) 和 [2](#source-team-a-2)\n",
        [
            {"id": "Team A", "title": "First source", "url": "https://example.org/first"},
            {"id": "team-a", "title": "Second source", "url": "https://example.org/second"},
        ],
    )

    assert "## [1] 待核对" in index and "## [2] 待核对" in index
    assert "First source" not in index and "Second source" not in index
    assert "[打开来源]" not in index


def test_citations_does_not_borrow_metadata_from_a_different_bibliography_anchor(tmp_path):
    index = _index_with_project(
        tmp_path,
        "正文 [1](#source-body)\n\n## 参考文献\n"
        '<a id="source-other"></a>\n[1]. [Other source](<https://example.org/other>)\n',
        [{"id": "body", "title": "Body source"}],
    )

    assert "## [1] Body source" in index
    assert "Other source" not in index and "https://example.org/other" not in index
    assert "[打开来源]" not in index


def test_citations_exports_distinct_sources_with_the_same_number_to_stdout(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(
        "研究 [5](#source-study)，笔记 [5](#source-notes)。再引 [8](https://example.org/study)。\n"
        "未知来源 [9]。\n",
        encoding="utf-8",
    )
    sources = [
        {"id": "notes", "citation_number": 5, "title": "笔记", "access_date": "2025-01-02"},
        {
            "source_id": "study",
            "report_number": 5,
            "name": "A & B: 50%",
            "link": "https://example.org/study",
            "author": [{"given": "Ada", "family": "Lovelace"}, "Grace Hopper"],
            "source_date": "2024-06-11",
        },
    ]
    bundle = tmp_path / "report.md.sources.json"
    bundle.write_text(json.dumps({"sources": sources}), encoding="utf-8")

    bibtex = _cli("citations", report, "--format", "bibtex")
    ris = _cli("citations", report, "--format", "ris")
    for result in (bibtex, ris):
        assert "来源字段提示：[9] 未识别来源，已跳过" in result.stderr
        assert "[9]" not in result.stdout and "2025" not in result.stdout

    prefix, study, notes = bibtex.stdout.split("@misc{")
    assert not prefix and study.partition(",")[0] != notes.partition(",")[0]
    assert r"title = {A \& B: 50\%}" in study
    assert "author = {Ada Lovelace and Grace Hopper}" in study
    assert "year = {2024}" in study and "url = {https://example.org/study}" in study
    assert "title = {笔记}" in notes and "author =" not in notes and "year =" not in notes

    prefix, study, notes = ris.stdout.split("TY  - ")
    assert not prefix and ris.stdout.count("ER  -") == 2
    assert "TI  - A & B: 50%" in study
    assert "AU  - Ada Lovelace\nAU  - Grace Hopper" in study
    assert "PY  - 2024" in study and "UR  - https://example.org/study" in study
    assert "TI  - 笔记" in notes and "AU  -" not in notes and "PY  -" not in notes


def test_citations_exports_ris_metadata_without_inventing_missing_fields(tmp_path):
    project = tmp_path / "项目.json"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "study",
                        "citation_number": 1,
                        "title": "中文研究：城市树荫",
                        "authors": ["林晓", "Mei Chen"],
                        "publication_date": "2024-05-28",
                        "identifiers": {"doi": "10.5555/urban.shade.2024"},
                        "url": "https://example.org/shade",
                    },
                    {
                        "id": "year-only",
                        "citation_number": 3,
                        "title": "只有年份的记录",
                        "year": 2022,
                        "url": "https://example.org/year-only",
                    },
                    {"id": "missing", "citation_number": 4, "title": "缺少可选字段"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    report = tmp_path / "报告.md"
    report.write_text(
        "正文 [1](#source-study)，再次引用 [2](#source-study)，又引 [1](#source-study)。\n"
        "仅有年份 [3](#source-year-only)。缺少字段 [4](#source-missing)。\n",
        encoding="utf-8",
    )
    original_project = project.read_bytes()
    original_report = report.read_bytes()
    output = tmp_path / "引用.ris"

    result = _cli(
        "citations",
        report,
        "--project",
        project,
        "--format",
        "ris",
        "--out",
        output,
    )

    records = [record for record in output.read_text(encoding="utf-8").strip().split("\n\n") if record]
    assert len(records) == 3
    assert result.stdout == f"已导出 3 条 RIS 引用：{output}\n"
    first, year_only, missing = records
    assert "TI  - 中文研究：城市树荫" in first
    assert "AU  - 林晓\nAU  - Mei Chen" in first
    assert "PY  - 2024" in first and "DA  - 2024/05/28" in first
    assert "DO  - 10.5555/urban.shade.2024" in first
    assert "N1  - 报告引用编号：[1] [2]" in first
    assert first.count("N1  -") == 1
    assert "TI  - 只有年份的记录" in year_only
    assert "PY  - 2022" in year_only and "DA  -" not in year_only
    assert "AU  -" not in year_only
    assert "TI  - 缺少可选字段" in missing
    assert "AU  -" not in missing and "PY  -" not in missing
    assert "DA  -" not in missing and "DO  -" not in missing and "UR  -" not in missing
    assert "N1  - 报告引用编号：[4]" in missing
    assert project.read_bytes() == original_project
    assert report.read_bytes() == original_report


def test_citations_exports_month_precision_and_omits_conflicting_dois(tmp_path):
    project = tmp_path / "project.json"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "month-only",
                        "title": "月份精度",
                        "publication_date": "2024-05",
                        "doi": "10.5555/top-level",
                        "identifiers": {"doi": "10.5555/nested"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    report = tmp_path / "report.md"
    report.write_text("月份引用 [1](#source-month-only)。\n", encoding="utf-8")

    ris = _cli("citations", report, "--project", project, "--format", "ris").stdout

    assert "PY  - 2024" in ris
    assert "DA  - 2024/05" in ris
    assert "DO  -" not in ris


def test_citations_does_not_leak_report_metadata_across_a_colliding_anchor(tmp_path):
    project = tmp_path / "project.json"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "shared",
                        "title": "Project source A",
                        "url": "https://example.org/a",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    report = tmp_path / "report.md"
    report.write_text(
        "A [8](https://example.org/a); B [1](#source-shared).\n\n"
        "## 参考文献\n<a id=\"source-shared\"></a>\n"
        "[1]. [Report source B](<https://example.org/b>). Alice Smith. 2024-05-06\n",
        encoding="utf-8",
    )

    ris = _cli("citations", report, "--project", project, "--format", "ris").stdout
    records = ris.strip().split("\n\n")
    by_url = {next(line[6:] for line in record.splitlines() if line.startswith("UR  - ")): record for record in records}

    assert set(by_url) == {"https://example.org/a", "https://example.org/b"}
    assert "TI  - Project source A" in by_url["https://example.org/a"]
    assert "AU  -" not in by_url["https://example.org/a"]
    assert "PY  -" not in by_url["https://example.org/a"]
    assert "DA  -" not in by_url["https://example.org/a"]
    assert "AU  - Alice Smith" in by_url["https://example.org/b"]
    assert "PY  - 2024" in by_url["https://example.org/b"]
    assert "DA  - 2024/05/06" in by_url["https://example.org/b"]


def test_citations_keeps_author_conflicts_even_when_report_repeats_one_value(tmp_path):
    project = tmp_path / "project.json"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "conflict",
                        "title": "Conflicting authors",
                        "url": "https://example.org/conflict",
                        "authors": ["Alice"],
                        "author": "Bob",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    report = tmp_path / "report.md"
    report.write_text(
        "Body [1](#source-conflict).\n\n## 参考文献\n"
        '<a id="source-conflict"></a>\n'
        "[1]. [Conflicting authors](<https://example.org/conflict>). Alice. 2024-05-06\n",
        encoding="utf-8",
    )

    ris = _cli("citations", report, "--project", project, "--format", "ris").stdout

    assert "TI  - Conflicting authors" in ris
    assert "UR  - https://example.org/conflict" in ris
    assert "AU  -" not in ris


def test_citations_merges_same_url_project_metadata_for_url_and_anchor_uses(tmp_path):
    project = tmp_path / "project.json"
    url = "https://example.org/shared"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "primary",
                        "title": "Shared study",
                        "url": url,
                        "authors": ["Alice Example"],
                        "publication_date": "2024-05",
                    },
                    {
                        "id": "supplement",
                        "title": "Shared study",
                        "url": url,
                        "identifiers": {"doi": "10.5555/shared-study"},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    reports = {
        "url": f"Direct URL [1]({url}).\n",
        "anchor": (
            "Anchor [1](#source-primary).\n\n## 参考文献\n"
            '<a id="source-primary"></a>\n'
            f"[1]. [Shared study](<{url}>). Alice Example. 2024-05\n"
        ),
    }

    for use, markdown in reports.items():
        report = tmp_path / f"{use}.md"
        report.write_text(markdown, encoding="utf-8")
        ris = _cli("citations", report, "--project", project, "--format", "ris").stdout

        assert ris.startswith("TY  - ") and ris.count("ER  -") == 1
        assert "TI  - Shared study" in ris
        assert "AU  - Alice Example" in ris
        assert "PY  - 2024" in ris and "DA  - 2024/05" in ris
        assert "DO  - 10.5555/shared-study" in ris
        assert f"UR  - {url}" in ris


def test_citations_indexes_only_digest_headings_from_rendered_briefing(tmp_path):
    from deep_research.briefing import render_briefing

    sources = [
        {
            "id": "source-1",
            "title": "Stats [2024]",
            "url": "https://example.org/stats(annual)",
            "quote": "See table [123].",
        },
        {
            "id": "source-2",
            "title": "Baseline",
            "url": "https://example.org/base",
            "quote": "Data.",
        },
    ]
    report = tmp_path / "briefing.md"
    report.write_text(render_briefing("Stats", sources), encoding="utf-8")
    bundle = tmp_path / "briefing.md.sources.json"
    bundle.write_text(json.dumps({"topic": "Stats", "sources": sources}), encoding="utf-8")

    index = _cli("citations", report).stdout
    assert "共 2 处引用，合并为 2 条" in index
    first, second = index.split("## [2] Baseline")
    assert "## [1] Stats [2024]" in first
    assert "[打开来源](<https://example.org/stats(annual)>)" in first
    assert "**Source digest** · 第 7 行，第 5 列" in first
    assert "See table [123]." in first
    assert "[打开来源](<https://example.org/base>)" in second
    assert "**Source digest** · 第 11 行，第 5 列" in second
    assert "Data." in second
