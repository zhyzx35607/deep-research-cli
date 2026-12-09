import csv
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from deep_research.cli import main
from deep_research.number_evidence import extract_number_evidence, render_csv

EXAMPLE_FOLDER = (
    Path(__file__).resolve().parents[1] / "examples" / "number_evidence" / "sources"
)


def test_imported_example_generates_original_number_evidence_offline(tmp_path):
    run_path = tmp_path / "岚江公交研究.json"
    assert main(
        [
            "import",
            str(EXAMPLE_FOLDER),
            "--name",
            "岚江公交研究",
            "--output",
            str(run_path),
        ]
    ) == 0

    html_path = tmp_path / "数字证据.html"
    csv_path = tmp_path / "数字证据.csv"
    source_root = Path(__file__).resolve().parents[1] / "src"
    python_path = os.pathsep.join(
        part for part in (str(source_root), os.environ.get("PYTHONPATH", "")) if part
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research.number_evidence",
            "--run",
            str(run_path),
            "--out",
            str(html_path),
            "--csv-out",
            str(csv_path),
        ],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": python_path},
    )
    assert result.returncode == 0, result.stderr

    help_result = subprocess.run(
        [sys.executable, "-m", "deep_research.number_evidence", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": python_path},
    )
    assert help_result.returncode == 0
    assert "用法：" in help_result.stdout
    assert "--csv-out" in help_result.stdout

    cli_help_result = subprocess.run(
        [sys.executable, "-m", "deep_research", "number-evidence", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": python_path},
    )
    assert cli_help_result.returncode == 0
    assert "--csv-out" in cli_help_result.stdout

    report = html_path.read_text(encoding="utf-8")
    embedded_data = re.search(
        r'<script id="records" type="application/json">(.*?)</script>',
        report,
        re.DOTALL,
    )
    assert embedded_data is not None
    records = json.loads(embedded_data.group(1))
    records_by_number = {(record["value"], record["unit"]): record for record in records}

    expected = [
        (
            "82",
            "%",
            "年度运营通报.md",
            "2023年全线准点率为82%，统计范围为岚江市全部常规快速公交线路的全年计划班次。",
        ),
        (
            "89",
            "%",
            "年度运营通报.md",
            "2025年全线准点率为89%，统计范围仍为岚江市全部常规快速公交线路的全年计划班次，计算规则沿用年度运营通报口径。",
        ),
        (
            "93",
            "%",
            "年度运营通报.md",
            "2025年东岸试点线路准点率为93%，统计范围仅包括东岸示范线路的早晚高峰班次，不包括其他线路和非高峰班次。",
        ),
        (
            "42",
            "辆",
            "年度运营通报.md",
            "2023年完成验收的电动公交车共42辆，统计范围只包括当年验收的新车，不包括二手车与配件。",
        ),
        (
            "-2.4",
            "个百分点",
            "年度运营通报.md",
            "与2023年相比，2025年全线晚点率变化为-2.4个百分点，统计范围只包括岚江市全部常规快速公交线路的全年计划班次，两个年度均按相同采样规则复核。",
        ),
        (
            "2,400,000",
            "元",
            "财政与采购摘录.txt",
            "2023年公交车辆采购决算为2,400,000元，统计范围只包括新车购置实际支出，不包括充电设施建设和日常运营。",
        ),
        (
            "3,100,000",
            "元",
            "财政与采购摘录.txt",
            "2024年公交专项预算为3,100,000元，统计范围包括车辆采购和充电站建设，这是预算批复额，并非实际支出。",
        ),
        (
            "145,000",
            "美元",
            "财政与采购摘录.txt",
            "2024年调度系统许可合同金额为145,000美元，统计范围只包括软件许可，不包括车辆、硬件或运维服务。",
        ),
        (
            "37",
            "%",
            "问卷摘录.md",
            "2025年随车满意度问卷中，37%的受访乘客选择了“非常满意”，统计范围为参与问卷的乘客答卷，这项满意度结果与准点率无关。",
        ),
    ]

    assert len(records) == len(expected)
    for value, unit, source_name, quote in expected:
        record = records_by_number[(value, unit)]
        assert record["quote"] == quote
        assert record["source_name"] == source_name
        assert record["source_url"].startswith("file://")
        assert record["paragraph"] > 0
        assert all(year in quote for year in record["year"].split("、"))
        assert record["scope"] in quote

    csv_records = list(
        csv.DictReader(
            io.StringIO(csv_path.read_text(encoding="utf-8-sig"), newline="")
        )
    )
    assert len(csv_records) == len(expected)
    assert list(csv_records[0]) == [
        "指标名称",
        "人工分组",
        "数字",
        "单位",
        "年份",
        "统计范围",
        "原句",
        "来源名称",
        "来源链接",
        "段落位置",
    ]
    csv_by_number = {(record["数字"], record["单位"]): record for record in csv_records}
    for value, unit, source_name, quote in expected:
        record = csv_by_number[(value, unit)]
        assert record["指标名称"] == ""
        assert record["人工分组"] == ""
        assert record["数字"] == value
        assert record["单位"] == unit
        assert record["原句"] == quote
        assert record["来源名称"] == source_name
        assert record["来源链接"].startswith("file://")
        assert record["段落位置"].isdigit()
        html_record = records_by_number[(value, unit)]
        assert record["年份"] == html_record["year"]
        assert record["统计范围"] == html_record["scope"]

    cli_html_path = tmp_path / "数字证据-cli.html"
    cli_csv_path = tmp_path / "数字证据-cli.csv"
    cli_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "number-evidence",
            str(run_path),
            "--out",
            str(cli_html_path),
            "--csv-out",
            str(cli_csv_path),
        ],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": python_path},
    )
    assert cli_result.returncode == 0, cli_result.stderr
    assert cli_csv_path.read_bytes() == csv_path.read_bytes()


def test_csv_preserves_quoted_multiline_text_and_escapes_formula_cells():
    records = [
        {
            "value": "-42",
            "unit": "%",
            "year": "",
            "scope": "",
            "quote": '第一行,含"引号"\n第二行',
            "source_name": "=HYPERLINK(\"https://example.invalid\")",
            "source_url": "file:///资料.md",
            "paragraph": 1,
        },
        {"value": 0, "unit": "项"},
    ]

    rows = list(
        csv.DictReader(io.StringIO(render_csv(records).removeprefix("\ufeff"), newline=""))
    )
    row = rows[0]

    assert row["数字"] == "-42"
    assert row["来源名称"].startswith("'=HYPERLINK")
    assert row["原句"] == '第一行,含"引号"\n第二行'
    assert row["年份"] == "未提供"
    assert row["统计范围"] == "未提供"
    assert rows[1]["数字"] == "0"

def test_numeric_ranges_keep_the_full_value_and_unit():
    records = extract_number_evidence(
        {
            "sources": [
                {
                    "title": "范围示例",
                    "url": "https://example.org/range",
                    "text": "覆盖率为5–10%。调查涉及3至5人。",
                }
            ]
        }
    )

    assert [(record["value"], record["unit"]) for record in records] == [
        ("5–10", "%"),
        ("3至5", "人"),
    ]

