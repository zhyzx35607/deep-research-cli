import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "examples" / "citation_audit" / "report.md"


def _run_cli(*args):
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", "citation-audit", *map(str, args)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env=env,
    )


def test_cli_reports_missing_duplicate_and_unused_citations_without_changing_report(tmp_path):
    report = tmp_path / "report.md"
    original = REPORT.read_bytes()
    report.write_bytes(original)
    output = tmp_path / "检查结果.md"

    result = _run_cli(report, "--out", output)

    assert result.returncode == 1
    assert "无对应来源** `[9]`：第 9 行" in output.read_text(encoding="utf-8")
    assert "重复编号** `[2]`：第 15 行" in output.read_text(encoding="utf-8")
    assert "正文未使用来源** `[3]`：第 16 行" in output.read_text(encoding="utf-8")
    assert "对应来源：街道遮阴补充记录" in output.read_text(encoding="utf-8")
    assert "真实性或主张准确性" in output.read_text(encoding="utf-8")
    assert report.read_bytes() == original

    duplicate_address_issue = next(
        issue
        for issue in output.read_text(encoding="utf-8").split("\n- ")
        if issue.startswith("**重复来源地址**")
    )
    assert "`[4]`：第 17 行" in duplicate_address_issue
    assert "[2]" in duplicate_address_issue
    assert "第 14 行" in duplicate_address_issue
    assert "https://example.org/street-shade" in duplicate_address_issue


def test_cli_returns_zero_for_clean_report_and_writes_terminal_report(tmp_path):
    report = tmp_path / "clean-report.md"
    report.write_text(
        "# 检查样例\n\n结论有对应来源。[1]\n\n## 参考文献\n\n[1] 已整理来源\n",
        encoding="utf-8",
    )

    result = _run_cli(report)

    assert result.returncode == 0
    assert "未发现影响交付的引用编号问题" in result.stdout
    assert result.stderr == ""


def test_cli_includes_wrapped_paragraph_for_missing_citation(tmp_path):
    report = tmp_path / "wrapped-paragraph.md"
    report.write_text(
        "# 检查样例\n\n这是一段跨越两行的结论，\n其中的编号没有来源。[9]\n",
        encoding="utf-8",
    )

    result = _run_cli(report)

    assert result.returncode == 1
    assert "段落：这是一段跨越两行的结论， 其中的编号没有来源。[9]" in result.stdout


def test_cli_refuses_to_overwrite_report(tmp_path):
    report = tmp_path / "report.md"
    original = REPORT.read_bytes()
    report.write_bytes(original)

    result = _run_cli(report, "--out", report)

    assert result.returncode == 1
    assert "不能覆盖待检查报告" in result.stderr
    assert report.read_bytes() == original


def test_cli_help_limits_authenticity_and_claim_accuracy_scope():
    result = _run_cli("--help")

    assert result.returncode == 0
    assert "不认证来源真实性，也不判断报告主张是否准确" in result.stdout
