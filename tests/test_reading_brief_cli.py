import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*args):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_reading_brief_groups_sources_and_filters_topics(tmp_path):
    project = tmp_path / "renewables.json"
    project.write_text(
        json.dumps(
            {
                "topic": "可再生能源增长",
                "sources": [
                    {
                        "id": "solar",
                        "title": "太阳能年度增长",
                        "url": "https://example.org/solar?year=2026",
                        "topics": ["太阳能"],
                        "summary": "太阳能新增装机持续增长。",
                        "text": "备用正文摘要。",
                    },
                    {
                        "id": "grid",
                        "title": "电网接入观察",
                        "url": "https://example.org/grid",
                        "topics": ["电网"],
                        "text": "电网扩建速度影响新能源并网。",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    brief = tmp_path / "reading-brief.md"

    _run_cli("reading-brief", project, "--out", brief)

    markdown = brief.read_text(encoding="utf-8")
    assert "## 太阳能" in markdown
    assert "## 电网" in markdown
    assert "太阳能年度增长" in markdown
    assert "太阳能新增装机持续增长。" in markdown
    assert "备用正文摘要。" not in markdown
    assert "https://example.org/solar?year=2026" in markdown
    assert "电网接入观察" in markdown
    assert "电网扩建速度影响新能源并网。" in markdown
    assert "https://example.org/grid" in markdown

    filtered = tmp_path / "solar-only.md"
    _run_cli("reading-brief", project, "--topic", "太阳能", "--out", filtered)
    filtered_markdown = filtered.read_text(encoding="utf-8")
    assert "## 太阳能" in filtered_markdown
    assert "太阳能年度增长" in filtered_markdown
    assert "电网" not in filtered_markdown
    assert "https://example.org/grid" not in filtered_markdown
