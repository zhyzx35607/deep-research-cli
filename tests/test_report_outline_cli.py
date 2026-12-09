import json
import os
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
    assert outline["title"]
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
    edited_item = outline["sections"][0]["items"][0]
    _run_cli(
        "outline",
        "edit",
        outline_path,
        "--item",
        edited_item["id"],
        "--text",
        edited_text,
    )
    outline = json.loads(outline_path.read_text(encoding="utf-8"))
    edited_item = next(
        item
        for section in outline["sections"]
        for item in section["items"]
        if item["id"] == edited_item["id"]
    )
    assert edited_item["text"] == edited_text
    assert edited_item["source_ids"]

    _run_cli("outline", "export", outline_path, "--out", markdown_path)

    markdown = markdown_path.read_text(encoding="utf-8")
    for section_number, section in enumerate(outline["sections"], start=1):
        assert f"## {section_number}. {section['title']}" in markdown
        for item in section["items"]:
            citations = []
            for source_id in item["source_ids"]:
                source = sources[source_id]
                source_number = list(sources).index(source_id) + 1
                citations.append(f"[{source_number}](<{source['url']}>)")
            assert f"- {item['text']} {' '.join(citations)}" in markdown

    assert "## 来源" in markdown
    for source_number, source in enumerate(sources.values(), start=1):
        assert f"[{source_number}] [{source['title']}](<{source['url']}>)" in markdown
