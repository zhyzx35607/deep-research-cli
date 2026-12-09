import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "local_import"


def _run_cli(*args):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_local_sources_can_be_tracked_filtered_after_restart_and_cited(tmp_path):
    project = tmp_path / "cooling-pilot.json"
    report = tmp_path / "cooling-pilot.md"
    _run_cli("import", EXAMPLE, "--name", "cooling-pilot", "--output", project)
    sources = json.loads(project.read_text(encoding="utf-8"))["sources"]
    assert len(sources) == 5
    assert sources[0]["id"].startswith("local-")
    initial_list = _run_cli("reading-list", "list", "--run", project).stdout
    assert "local-1" in initial_list and "待读" in initial_list

    initial_list = _run_cli("reading-list", "list", "--run", project).stdout
    assert "local-1" in initial_list and "待读" in initial_list

    _run_cli(
        "reading-list",
        "set",
        "local-1",
        "--status",
        "阅读中",
        "--run",
        project,
    )
    in_progress = _run_cli(
        "reading-list", "list", "--run", project, "--status", "阅读中"
    ).stdout
    assert "local-1" in in_progress and "阅读中" in in_progress

    _run_cli(
        "reading-list",
        "set",
        "local-1",
        "--status",
        "待读",
        "--run",
        project,
    )
    # A fresh process sees the explicit return to the unread status.
    unread = _run_cli(
        "reading-list", "list", "--run", project, "--status", "待读"
    ).stdout
    assert "local-1" in unread and "待读" in unread

    _run_cli(
        "reading-list",
        "set",
        "local-1",
        "--status",
        "已读",
        "--run",
        project,
    )
    # A fresh CLI process reloads the sidecar and applies the status filter.
    unread = _run_cli(
        "reading-list", "list", "--run", project, "--status", "待读"
    ).stdout
    assert "local-1" not in unread
    read = _run_cli(
        "reading-list", "list", "--run", project, "--status", "已读"
    ).stdout
    assert "local-1" in read and "已读" in read

    _run_cli(
        "reading-list",
        "set",
        "local-1",
        "--status",
        "待读",
        "--run",
        project,
    )
    # A second fresh process confirms the 待读 update was persisted.
    pending = _run_cli(
        "reading-list", "list", "--run", project, "--status", "待读"
    ).stdout
    assert "local-1" in pending and "待读" in pending

    _run_cli("report-export", project, "--out", report)
    rendered = report.read_text(encoding="utf-8")
    assert "neighborhood-plan.md" in rendered
    assert "[1](#source-local-1)" in rendered
    assert '<a id="source-local-1"></a>' in rendered
