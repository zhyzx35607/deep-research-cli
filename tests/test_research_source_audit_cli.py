import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if item
    )
    environment.pop("OPENAI_API_KEY", None)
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


@pytest.mark.parametrize("command", ["research-source-audit", "来源核对"])
def test_source_audit_prints_markdown_without_changing_report(tmp_path: Path, command: str):
    report = tmp_path / "社区降温.md"
    original = (
        "# 社区降温\n\n"
        "## 观测结果\n\n"
        "树荫降低午后气温，见[现场观测](https://example.org/cooling)。\n"
    ).encode()
    report.write_bytes(original)

    result = _run_cli(command, report)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout.startswith("# ")
    assert "社区降温" in result.stdout
    assert "https://example.org/cooling" in result.stdout
    assert report.read_bytes() == original
    assert list(tmp_path.iterdir()) == [report]


def test_source_audit_writes_the_stdout_checklist_to_a_nested_output(tmp_path: Path):
    report = tmp_path / "研究报告.md"
    original = "# 研究报告\n\n[来源](https://example.org/study)\n"
    report.write_text(original, encoding="utf-8")
    output = tmp_path / "核对结果" / "来源清单.md"

    terminal = _run_cli("research-source-audit", report)
    saved = _run_cli("research-source-audit", report, "--out", output)

    assert terminal.returncode == 0, terminal.stderr
    assert saved.returncode == 0, saved.stderr
    assert saved.stderr == ""
    assert output.read_text(encoding="utf-8") == terminal.stdout
    assert str(output) in saved.stdout
    assert "已保存" in saved.stdout
    assert report.read_text(encoding="utf-8") == original


def test_source_audit_keeps_multiple_reports_in_the_requested_order(tmp_path: Path):
    first_report = tmp_path / "甲.md"
    first_report.write_text(
        "# 甲报告\n\n[甲来源](https://example.org/first)\n", encoding="utf-8"
    )
    second_report = tmp_path / "乙.md"
    second_report.write_text(
        "# 乙报告\n\n[乙来源](https://example.org/second)\n", encoding="utf-8"
    )

    result = _run_cli("research-source-audit", second_report, first_report)

    assert result.returncode == 0, result.stderr
    assert result.stdout.index("https://example.org/second") < result.stdout.index(
        "https://example.org/first"
    )


@pytest.mark.parametrize("input_kind", ["missing", "directory", "invalid_utf8"])
def test_source_audit_reports_invalid_inputs_without_creating_output(
    tmp_path: Path, input_kind: str
):
    report = tmp_path / "invalid.md"
    if input_kind == "directory":
        report.mkdir()
    elif input_kind == "invalid_utf8":
        report.write_bytes(b"\xff\xfe\xff")
    output = tmp_path / "checklist.md"

    result = _run_cli("research-source-audit", report, "--out", output)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert not output.exists()
    if input_kind == "invalid_utf8":
        assert "UTF-8" in result.stderr
    else:
        assert str(report) in result.stderr


def test_source_audit_leaves_existing_output_untouched_when_a_report_is_invalid(tmp_path: Path):
    report = tmp_path / "valid.md"
    report.write_text("# Valid\n\n[Source](https://example.org/valid)\n", encoding="utf-8")
    missing = tmp_path / "missing.md"
    output = tmp_path / "checklist.md"
    output.write_text("Existing checklist.\n", encoding="utf-8")

    result = _run_cli("research-source-audit", report, missing, "--out", output)

    assert result.returncode == 1
    assert str(missing) in result.stderr
    assert output.read_text(encoding="utf-8") == "Existing checklist.\n"


@pytest.mark.parametrize("output_kind", ["input", "symlink", "hardlink"])
def test_source_audit_refuses_to_overwrite_any_input_or_an_alias(
    tmp_path: Path, output_kind: str
):
    first_report = tmp_path / "first.md"
    first_report.write_text("# First\n\nFirst report.\n", encoding="utf-8")
    protected_report = tmp_path / "protected.md"
    original = b"# Protected\n\n[Source](https://example.org/protected)\n"
    protected_report.write_bytes(original)
    output = protected_report
    if output_kind == "symlink":
        output = tmp_path / "output-symlink.md"
        output.symlink_to(protected_report)
    elif output_kind == "hardlink":
        output = tmp_path / "output-hardlink.md"
        output.hardlink_to(protected_report)

    result = _run_cli("research-source-audit", first_report, protected_report, "--out", output)

    assert result.returncode == 1
    assert "不能覆盖" in result.stderr
    assert "Traceback" not in result.stderr
    assert protected_report.read_bytes() == original
    assert first_report.read_text(encoding="utf-8") == "# First\n\nFirst report.\n"


def test_source_audit_reports_unwritable_output_without_traceback(tmp_path: Path):
    report = tmp_path / "report.md"
    report.write_text("# Report\n\n[Source](https://example.org/source)\n", encoding="utf-8")
    blocked_parent = tmp_path / "not-a-directory"
    blocked_parent.write_text("Keep this file.\n", encoding="utf-8")

    result = _run_cli(
        "research-source-audit", report, "--out", blocked_parent / "checklist.md"
    )

    assert result.returncode == 1
    assert "无法写入来源核对清单" in result.stderr
    assert "Traceback" not in result.stderr
    assert blocked_parent.read_text(encoding="utf-8") == "Keep this file.\n"


def test_source_audit_requires_at_least_one_report():
    result = _run_cli("research-source-audit")

    assert result.returncode == 2
    assert "research-source-audit" in result.stderr
    assert "Traceback" not in result.stderr


def test_source_audit_help_explains_offline_scope_and_optional_output():
    result = _run_cli("research-source-audit", "--help")

    assert result.returncode == 0, result.stderr
    assert "--out" in result.stdout
    assert "离线" in result.stdout
    assert "不验证来源真实性" in result.stdout
