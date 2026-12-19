import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if item
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def test_research_reading_pack_combines_report_content_and_source_links(tmp_path: Path):
    first_report = tmp_path / "热浪评估.md"
    first_report.write_text(
        "# 城市热浪评估\n\n"
        "## 主要发现\n\n"
        "增加街道树荫可降低午后步行环境温度。\n\n"
        "## 来源\n\n"
        "- [城市气候观测](https://example.org/climate?year=2026)\n",
        encoding="utf-8",
    )
    second_report = tmp_path / "凉屋顶研究.md"
    second_report.write_text(
        "# 凉屋顶研究\n\n"
        "## 主要发现\n\n"
        "浅色屋顶可减少建筑冷房负荷。\n\n"
        "## 来源\n\n"
        "- [建筑能效数据](https://example.org/buildings)\n",
        encoding="utf-8",
    )
    output = tmp_path / "资料包" / "城市降温阅读包.md"

    result = _run_cli(
        "research-reading-pack",
        first_report,
        second_report,
        "--out",
        output,
    )

    assert result.returncode == 0, result.stderr
    markdown = output.read_text(encoding="utf-8")
    assert "城市热浪评估" in markdown
    assert "增加街道树荫可降低午后步行环境温度。" in markdown
    assert "[城市气候观测](https://example.org/climate?year=2026)" in markdown
    assert "凉屋顶研究" in markdown
    assert "浅色屋顶可减少建筑冷房负荷。" in markdown
    assert "[建筑能效数据](https://example.org/buildings)" in markdown


def test_research_reading_pack_rejects_missing_and_duplicate_reports(tmp_path: Path):
    existing_report = tmp_path / "研究报告.md"
    existing_report.write_text("# 本地研究报告\n\n发现内容。\n", encoding="utf-8")
    missing_report = tmp_path / "不存在.md"
    missing_output = tmp_path / "missing-output.md"
    duplicate_output = tmp_path / "duplicate-output.md"

    missing = _run_cli(
        "research-reading-pack",
        missing_report,
        "--out",
        missing_output,
    )
    duplicate = _run_cli(
        "research-reading-pack",
        existing_report,
        existing_report,
        "--out",
        duplicate_output,
    )

    assert missing.returncode != 0
    assert str(missing_report) in missing.stderr
    assert not missing_output.exists()
    assert duplicate.returncode != 0
    assert "重复" in duplicate.stderr
    assert not duplicate_output.exists()


def test_research_reading_pack_refuses_to_overwrite_an_input_report(tmp_path: Path):
    report = tmp_path / "研究报告.md"
    original = "# 本地研究报告\n\n发现内容。\n"
    report.write_text(original, encoding="utf-8")

    result = _run_cli("research-reading-pack", report, "--out", report)

    assert result.returncode != 0
    assert "不能覆盖" in result.stderr
    assert report.read_text(encoding="utf-8") == original
