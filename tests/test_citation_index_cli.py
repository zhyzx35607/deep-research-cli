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

    for path in (report, bundle):
        original = path.read_bytes()
        result = _cli("citations", report, "--out", path, check=False)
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
