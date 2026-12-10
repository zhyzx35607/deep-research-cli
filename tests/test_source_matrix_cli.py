import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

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


def test_source_matrix_exports_saved_annotations_and_filters_sources(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    (source_dir / "a.md").write_text(
        "# 北岸储能评估\n\n调峰收益明显，峰值负荷下降 12%。\n", encoding="utf-8"
    )
    (source_dir / "b.md").write_text(
        "# 冬季运行观察\n\n冬季利用率仅 41%，维护成本超过预算。\n", encoding="utf-8"
    )
    project = tmp_path / "储能研究.json"
    markdown = tmp_path / "来源对照.md"
    filtered_markdown = tmp_path / "支持试点.md"
    source_markdown = tmp_path / "第二条来源.md"
    filtered_csv = tmp_path / "筛选来源.csv"

    _run_cli("import", source_dir, "--name", "储能研究", "--output", project)
    _run_cli(
        "source-matrix",
        "set",
        project,
        "local-1",
        "--viewpoint",
        "支持试点",
        "--evidence",
        "峰值负荷下降 12%",
        "--note",
        "需核验样本期",
    )
    _run_cli(
        "source-matrix",
        "set",
        project,
        "local-2",
        "--viewpoint",
        "暂缓扩建",
        "--evidence",
        "冬季利用率仅 41%",
        "--note",
        "仅统计首年",
    )

    _run_cli("source-matrix", "export", project, "--format", "markdown", "--out", markdown)
    _run_cli(
        "source-matrix",
        "export",
        project,
        "--viewpoint",
        "支持",
        "--format",
        "markdown",
        "--out",
        filtered_markdown,
    )
    _run_cli(
        "source-matrix",
        "export",
        project,
        "--source",
        "local-2",
        "--format",
        "markdown",
        "--out",
        source_markdown,
    )
    _run_cli(
        "source-matrix",
        "export",
        project,
        "--format",
        "csv",
        "--source",
        "local-2",
        "--out",
        filtered_csv,
    )

    rendered = markdown.read_text(encoding="utf-8")
    assert "支持试点" in rendered and "暂缓扩建" in rendered
    assert "峰值负荷下降 12%" in rendered and "冬季利用率仅 41%" in rendered
    assert "需核验样本期" in rendered and "仅统计首年" in rendered

    # The exported Markdown keeps each imported local source as a clickable link.
    saved_project = json.loads(project.read_text(encoding="utf-8"))
    for source in saved_project["sources"]:
        source_url = urlsplit(source["url"])
        assert source_url.scheme == "file"
        assert Path(unquote(source_url.path)).is_file()
        assert f"](<{source['url']}>)" in rendered

    filtered = filtered_markdown.read_text(encoding="utf-8")
    assert "支持试点" in filtered and "暂缓扩建" not in filtered
    assert "峰值负荷下降 12%" in filtered and "冬季利用率仅 41%" not in filtered
    assert f"](<{saved_project['sources'][0]['url']}>)" in filtered
    assert f"](<{saved_project['sources'][1]['url']}>)" not in filtered

    source_filtered = source_markdown.read_text(encoding="utf-8")
    assert "暂缓扩建" in source_filtered and "支持试点" not in source_filtered
    assert f"](<{saved_project['sources'][1]['url']}>)" in source_filtered
    assert f"](<{saved_project['sources'][0]['url']}>)" not in source_filtered

    with filtered_csv.open(encoding="utf-8", newline="") as saved_csv:
        rows = list(csv.DictReader(saved_csv))
    assert len(rows) == 1
    assert rows[0]["来源 ID"] == "local-2"
    assert rows[0]["观点"] == "暂缓扩建"
    assert rows[0]["证据摘要"] == "冬季利用率仅 41%"
    assert rows[0]["备注"] == "仅统计首年"

    # Each command above ran in a fresh process; annotations persisted beside
    # the project while its original source records remained intact.
    assert [source["id"] for source in saved_project["sources"]] == ["local-1", "local-2"]
