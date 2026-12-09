import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

EXAMPLE_RUN = Path(__file__).resolve().parents[1] / "examples" / "renewables-run.json"
CLI = os.environ.get("DEEP_RESEARCH_CLI") or shutil.which("deep-research")


def _run_cli(*args):
    command = [CLI] if CLI else [sys.executable, "-m", "deep_research"]
    return subprocess.run(
        [*command, *map(str, args)],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_cli_generates_edits_and_exports_source_linked_outline(tmp_path):
    outline_path = tmp_path / "outline.json"
    markdown_path = tmp_path / "outline.md"
    _run_cli("outline", "generate", EXAMPLE_RUN, "--out", outline_path)

    outline = json.loads(outline_path.read_text(encoding="utf-8"))
    assert len(outline["sections"]) >= 2
    sources = {source["id"]: source for source in outline["sources"]}
    items = [item for section in outline["sections"] for item in section["items"]]
    assert items
    assert all(item["source_ids"] for item in items)
    assert all(source_id in sources for item in items for source_id in item["source_ids"])
    assert any(
        len({source_id for item in section["items"] for source_id in item["source_ids"]}) > 1
        for section in outline["sections"]
    )

    edited_text = "人工修订后的研究结论"
    _run_cli(
        "outline",
        "edit",
        outline_path,
        "--item",
        outline["sections"][0]["items"][0]["id"],
        "--text",
        edited_text,
    )
    _run_cli("outline", "export", outline_path, "--out", markdown_path)

    markdown = markdown_path.read_text(encoding="utf-8")
    assert "## " in markdown
    assert edited_text in markdown
    assert re.search(r"\[\d+\]", markdown)
    for source_id in outline["sections"][0]["items"][0]["source_ids"]:
        assert sources[source_id]["url"] in markdown
