import csv
import io
from pathlib import Path

from deep_research.evidence_table_export import build_evidence_table, render_evidence_table
from deep_research.report_evidence_reader import (
    NO_SAVED_EXCERPT,
    EvidenceSource,
    ReportEvidenceReader,
    ReportItem,
)


def _reader():
    return ReportEvidenceReader(
        path=Path("report.json"),
        conclusions=(
            ReportItem("conclusion", 1, "结论甲", (1, 2), ("source-1", "source-2")),
            ReportItem("conclusion", 2, "结论乙", (1,), ("source-1",)),
        ),
        findings=(
            ReportItem("finding", 1, "发现甲", (1, 3), ("source-1", "source-3")),
        ),
        sources=(
            EvidenceSource(
                1,
                "source-1",
                "中文, 来源 | 甲\\乙",
                "https://example.org/one",
                "第一行, | 中文\n第二行\\末",
                "saved",
            ),
            EvidenceSource(
                2,
                "source-2",
                "缺少原文的来源",
                "https://example.org/two",
                " \n",
                NO_SAVED_EXCERPT,
            ),
            EvidenceSource(
                3,
                "source-3",
                "发现来源",
                "https://example.org/three",
                "已保存摘录",
                "saved",
            ),
            EvidenceSource(
                4,
                "source-4",
                "仅引用来源",
                "https://example.org/four",
                "未关联章节但有摘录",
                "saved",
            ),
        ),
    )


def test_section_filters_keep_original_evidence_numbers_and_associations():
    reader = _reader()

    conclusions = build_evidence_table(reader, section="结论")
    findings = build_evidence_table(reader, section="发现")

    assert [row["证据编号"] for row in conclusions] == ["E001", "E002"]
    assert [row["证据编号"] for row in findings] == ["E001", "E003"]
    assert conclusions[0]["章节"] == "结论、发现"
    assert conclusions[0]["结论关联"] == "结论甲；结论乙"
    assert conclusions[0]["发现关联"] == "发现甲"
    assert conclusions[1]["章节"] == "结论"
    assert findings[1]["发现关联"] == "发现甲"


def test_evidence_status_filters_select_saved_and_missing_original_text():
    reader = _reader()

    saved = build_evidence_table(reader, status="已保存")
    missing = build_evidence_table(reader, status="缺失原文")

    assert [row["证据编号"] for row in saved] == ["E001", "E003", "E004"]
    assert [row["证据编号"] for row in missing] == ["E002"]
    assert all(row["证据状态"] == "已保存" for row in saved)
    assert missing[0]["证据状态"] == "缺失原文"
    assert missing[0]["摘录"] == NO_SAVED_EXCERPT
    assert saved[-1]["章节"] == "引用"


def test_markdown_export_keeps_chinese_and_escapes_table_cell_content():
    rows = build_evidence_table(_reader(), section="结论")

    markdown = render_evidence_table(rows)

    assert "| 证据编号 | 章节 | 结论关联 | 发现关联 | 来源标题 | 来源链接 | 摘录 | 证据状态 |" in markdown
    assert "中文, 来源 \\| 甲\\\\乙" in markdown
    assert "第一行, \\| 中文<br>第二行\\\\末" in markdown
    assert "未保存原文，仅可查看来源链接" in markdown


def test_markdown_export_escapes_embedded_links_images_and_html():
    row = dict(build_evidence_table(_reader())[0])
    row["来源标题"] = "[链接](javascript:alert(1)) ![图](image) <script>alert(1)</script>"

    markdown = render_evidence_table((row,))

    assert r"\[链接\](javascript:alert(1)) \!\[图\](image) \<script\>" in markdown
    assert "<script>alert(1)</script>" not in markdown


def test_csv_export_is_chinese_and_round_trips_all_rows():
    rows = build_evidence_table(_reader())

    csv_text = render_evidence_table(rows, format="csv")
    parsed = list(csv.DictReader(io.StringIO(csv_text, newline="")))

    assert "证据编号" in csv_text
    assert "中文, 来源 | 甲\\乙" in csv_text
    assert parsed == list(rows)


def test_csv_export_escapes_formula_cells_without_changing_negative_numbers():
    row = dict(build_evidence_table(_reader())[0])
    row["来源标题"] = '=HYPERLINK("https://example.invalid")'
    row["来源链接"] = "+SUM(1,1)"
    row["摘录"] = "\t=CMD()"
    row["结论关联"] = "-42"

    parsed = next(csv.DictReader(io.StringIO(render_evidence_table((row,), format="csv"))))

    assert parsed["来源标题"].startswith("'=HYPERLINK")
    assert parsed["来源链接"] == "'+SUM(1,1)"
    assert parsed["摘录"] == "'\t=CMD()"
    assert parsed["结论关联"] == "-42"


def test_empty_filtered_results_render_headers_without_data_rows():
    rows = build_evidence_table(_reader(), section="发现", status="缺失原文")

    assert rows == ()
    markdown = render_evidence_table(rows)
    assert len(markdown.splitlines()) == 2
    assert "| 证据编号 |" in markdown

    csv_text = render_evidence_table(rows, format="csv")
    parsed = csv.DictReader(io.StringIO(csv_text, newline=""))
    assert parsed.fieldnames == [
        "证据编号",
        "章节",
        "结论关联",
        "发现关联",
        "来源标题",
        "来源链接",
        "摘录",
        "证据状态",
    ]
    assert list(parsed) == []
