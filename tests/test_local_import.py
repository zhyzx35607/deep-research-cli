import json
from pathlib import Path

from deep_research.cli import main
from deep_research.local_import import discover_files, import_folder
from deep_research.saved_runs import load_saved_run

EXAMPLE_FOLDER = Path(__file__).resolve().parents[1] / "examples" / "local_import"


def test_mixed_formats_preserve_local_sources_and_saved_run_compatibility(tmp_path):
    imported, summary = import_folder(EXAMPLE_FOLDER, "willow-creek")
    assert len(summary["readable"]) == 5
    assert summary["skipped"] == []

    sources_by_name = {Path(source["title"].split(" — ", 1)[0]).name: source for source in imported["sources"]}
    assert "willow creek cooling network" in sources_by_name["neighborhood-plan.md"]["text"]
    assert "Alder Street" in sources_by_name["field-notes.txt"]["text"]
    assert "42 responses" in sources_by_name["survey.html"]["text"]
    assert "<p>" not in sources_by_name["survey.html"]["text"]

    pdf = sources_by_name["cooling-pilot.pdf"]
    assert "willow creek cooling network" in pdf["text"]
    assert "[PDF page 1: file://" in pdf["text"]
    assert "#page=1" in pdf["text"]
    assert pdf["url"].startswith("file://")

    imported_path = tmp_path / "imported.json"
    imported_path.write_text(json.dumps(imported), encoding="utf-8")
    loaded_import = load_saved_run(imported_path)
    assert loaded_import["sources"] == imported["sources"]

    legacy = load_saved_run(
        Path(__file__).resolve().parents[1] / "examples" / "claim_comparison" / "run.json"
    )
    assert len(legacy["sources"]) == 2
    assert all({"id", "title", "url", "text"} <= set(source) for source in legacy["sources"])
    assert legacy["sources"][0]["authors"] == ["David Card", "Alan B. Krueger"]


def test_recursive_import_lists_unreadable_files(tmp_path):
    root = tmp_path / "documents"
    nested = root / "notes"
    nested.mkdir(parents=True)
    (root / "readme.md").write_text("Readable root document.", encoding="utf-8")
    (nested / "meeting.txt").write_text("Readable nested document.", encoding="utf-8")
    (nested / "broken.md").write_bytes(b"\xff")

    assert [file.name for file in discover_files(root)] == ["readme.md"]
    imported, summary = import_folder(root, "meeting-notes", recursive=True)

    assert len(imported["sources"]) == 2
    assert summary["readable"] == ["notes/meeting.txt", "readme.md"]
    assert summary["skipped"][0]["path"] == "notes/broken.md"
    assert summary["skipped"][0]["reason"]


def test_cli_imports_and_searches_a_local_collection_offline(tmp_path, capsys):
    folder = tmp_path / "documents"
    folder.mkdir()
    (folder / "notes.md").write_text("A quiet valley keeps the spring water cool.", encoding="utf-8")
    collection = tmp_path / "valley.json"
    results = tmp_path / "results.json"

    assert main(["import", str(folder), "--name", "valley", "--output", str(collection)]) == 0
    assert "已读取 1 个文件，跳过 0 个。" in capsys.readouterr().out

    assert main(
        [
            "search",
            "spring water",
            "--run",
            str(collection),
            "--format",
            "json",
            "--out",
            str(results),
        ]
    ) == 0
    hit = json.loads(results.read_text(encoding="utf-8"))["hits"][0]
    assert hit["source_id"] == "local-1"
    assert hit["match"] == "spring water"
    assert hit["url"].startswith("file://")
