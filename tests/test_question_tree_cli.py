import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE_FOLDER = ROOT / "examples" / "question_tree" / "sources"
CLI = os.environ.get("DEEP_RESEARCH_CLI") or shutil.which("deep-research")


def _run_cli(*args):
    command = [CLI] if CLI else [sys.executable, "-m", "deep_research"]
    environment = os.environ.copy()
    source_path = str(ROOT / "src")
    environment["PYTHONPATH"] = os.pathsep.join(
        part for part in (source_path, environment.get("PYTHONPATH", "")) if part
    )
    return subprocess.run(
        [*command, *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_cli_tracks_questions_and_exports_source_located_outline(tmp_path):
    run_path = tmp_path / "研究项目.json"
    tree_path = tmp_path / "问题树.json"
    markdown_path = tmp_path / "研究提纲.md"

    _run_cli(
        "import",
        SOURCE_FOLDER,
        "--name",
        "河湾区学校热暴露研究",
        "--output",
        run_path,
    )
    run = json.loads(run_path.read_text(encoding="utf-8"))
    quote = "绿化屋面下午两点的表面温度平均为34.2℃，相邻未绿化屋面为41.8℃"
    source = next(item for item in run["sources"] if quote in item["text"])

    _run_cli(
        "questions",
        "create",
        run_path,
        "--out",
        tree_path,
        "--topic",
        "河湾区学校屋顶绿化能否降低夏季教室热暴露？",
    )
    _run_cli("questions", "add", tree_path, "试点是否降低屋面表面温度？")
    _run_cli("questions", "add", tree_path, "现有观测能否说明教室室内热暴露减少？")
    edited_question = "现有室内观测能否说明教室热暴露减少？"
    _run_cli("questions", "edit", tree_path, "q2", "--text", edited_question)
    _run_cli("questions", "move", tree_path, "q2", "1")
    _run_cli(
        "questions",
        "link",
        tree_path,
        "q1",
        source["id"],
        "--summary",
        "五个晴天观测中，绿化屋面表面温度低于相邻未绿化屋面。",
        "--quote",
        quote,
        "--run",
        run_path,
    )
    _run_cli("questions", "status", tree_path, "q1", "answered")

    shown = _run_cli("questions", "show", tree_path).stdout
    assert "总计 2 项，待查 1 项" in shown
    assert "已回答 1 项" in shown

    _run_cli("questions", "export", tree_path, "--out", markdown_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    assert f"## 1 {edited_question}" in markdown
    assert "## 2 试点是否降低屋面表面温度？" in markdown
    assert "状态：**待查**" in markdown
    assert "状态：**已回答**" in markdown
    assert f"来源 ID：`{source['id']}`" in markdown
    assert source["url"] in markdown
    assert "五个晴天观测中，绿化屋面表面温度低于相邻未绿化屋面。" in markdown

    start = source["text"].index(quote)
    end = start + len(quote)
    line = source["text"].count("\n", 0, start) + 1
    assert f"第 {line}–{line} 行" in markdown
    assert f"字符偏移 [{start}, {end})" in markdown


def test_cli_refuses_to_overwrite_research_inputs(tmp_path):
    run_path = tmp_path / "研究项目.json"
    tree_path = tmp_path / "问题树.json"
    _run_cli(
        "import",
        SOURCE_FOLDER,
        "--name",
        "河湾区学校热暴露研究",
        "--output",
        run_path,
    )

    original_run = run_path.read_bytes()
    with pytest.raises(subprocess.CalledProcessError) as create_error:
        _run_cli("questions", "create", run_path, "--out", run_path)
    assert "问题树输出路径不能覆盖研究项目文件" in create_error.value.stderr
    assert run_path.read_bytes() == original_run

    _run_cli("questions", "create", run_path, "--out", tree_path)
    original_tree = tree_path.read_bytes()
    with pytest.raises(subprocess.CalledProcessError) as export_error:
        _run_cli("questions", "export", tree_path, "--out", tree_path)
    assert "Markdown 提纲路径不能覆盖问题树 JSON 文件" in export_error.value.stderr
    assert tree_path.read_bytes() == original_tree
