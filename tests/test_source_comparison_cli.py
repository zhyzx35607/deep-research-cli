import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"


def test_cli_compares_selected_sources_and_exports_linked_markdown(tmp_path):
    output = tmp_path / "source-comparison.md"
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "来源对照",
            str(PROJECT),
            "--source",
            "iea-renewables-2024",
            "--source",
            "irena-statistics-2024",
            "--out",
            str(output),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
    )

    assert "来源观点对照" in completed.stdout
    assert str(output) in completed.stdout
    assert "已比较 2 个来源" in completed.stderr
    report = output.read_text(encoding="utf-8")
    assert "# 来源观点对照：" in report
    assert "COP28" not in report
    assert "[[S1]](<https://www.iea.org/reports/renewables-2024>)" in report
    assert (
        "[[S2]](<https://www.irena.org/Publications/2024/Mar/Renewable-capacity-statistics-2024>)"
        in report
    )

    solar_row = next(
        line for line in report.splitlines() if "Solar photovoltaic power accounted" in line
    )
    assert solar_row.count("**支持**") == 2
    capacity_row = next(
        line
        for line in report.splitlines()
        if "Global renewable capacity additions reached" in line
    )
    assert "510 gigawatts" in capacity_row
    assert "473 gigawatts" in capacity_row
    assert "**反驳**" in capacity_row

    terminal = subprocess.run(
        [
            sys.executable,
            "-m",
            "deep_research",
            "来源对照",
            str(PROJECT),
            "--source",
            "iea-renewables-2024",
            "--source",
            "irena-statistics-2024",
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
    )
    assert "Global renewable capacity additions reached" in terminal.stdout
    assert "[[S1]]" in terminal.stdout
    assert "[[S2]]" in terminal.stdout
