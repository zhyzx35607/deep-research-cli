import json
from pathlib import Path
from unittest.mock import patch

from deep_research.cli import main
from deep_research.local_pdf_sources import make_pdf_source
from deep_research.source_search import open_saved_match, search_saved_runs


def _write_run(path: Path, run_id: str, sources: list[dict[str, str]]) -> None:
    path.write_text(
        json.dumps({"run_id": run_id, "sources": sources}, ensure_ascii=False),
        encoding="utf-8",
    )


def test_search_filters_unicode_repetitions_exports_and_opens_saved_text(tmp_path, capsys):
    run_one = tmp_path / "run-one.json"
    run_two = tmp_path / "run-two.json"
    passage = "A naïve café can support offline search."
    source_text = f"Before the passage. {passage} After the passage. {passage}"
    _write_run(
        run_one,
        "run-one",
        [
            {"id": "alpha", "title": "Café notes", "url": "https://docs.example.org/alpha", "text": source_text},
            {"id": "other-domain", "title": "Other domain", "url": "https://example.net/page", "text": passage},
            {"id": "metadata-only", "title": "Metadata only", "url": "https://example.org/empty"},
        ],
    )
    _write_run(
        run_two,
        "run-two",
        [{"id": "beta", "title": "Archive", "url": "https://archive.example.org/beta", "text": passage}],
    )

    export = tmp_path / "hits.json"
    with patch.dict("os.environ", {}, clear=True):
        assert main(
            [
                "search",
                "NAÏVE CAFÉ",
                "--run",
                "run-one",
                "--runs-dir",
                str(tmp_path),
                "--format",
                "json",
                "--out",
                str(export),
            ]
        ) == 0
    data = json.loads(export.read_text(encoding="utf-8"))
    assert len(data["hits"]) == 3
    assert {hit["run_id"] for hit in data["hits"]} == {"run-one"}
    repeated = [hit for hit in data["hits"] if hit["source_id"] == "alpha"]
    assert len(repeated) == 2
    first_match = source_text.index("naïve café")
    second_match = source_text.index("naïve café", first_match + 1)
    assert [hit["reference"] for hit in repeated] == [
        f"run-one/alpha@{first_match}-{first_match + len('naïve café')}",
        f"run-one/alpha@{second_match}-{second_match + len('naïve café')}",
    ]
    assert data["summary"]["sources_without_text"] == [
        {"run_id": "run-one", "source_id": "metadata-only", "title": "Metadata only"}
    ]

    opening = data["hits"][0]
    assert main(
        [
            "search",
            "--run",
            "run-one",
            "--runs-dir",
            str(tmp_path),
            "--open",
            opening["reference"],
        ]
    ) == 0
    opened = capsys.readouterr().out
    assert "Before the passage" in opened
    assert passage in opened
    assert "After the passage" in opened

    markdown = tmp_path / "hits.md"
    assert main(
        [
            "search",
            "naïve café",
            "--all-runs",
            "--runs-dir",
            str(tmp_path),
            "--source",
            "alpha",
            "--domain",
            "docs.example.org",
            "--limit",
            "1",
            "--format",
            "markdown",
            "--out",
            str(markdown),
        ]
    ) == 0
    rendered = markdown.read_text(encoding="utf-8")
    assert "Café notes" in rendered
    assert "https://docs.example.org/alpha" in rendered
    assert "**naïve café**" in rendered
    assert "run-one/alpha@" in rendered


def test_search_all_runs_and_empty_results_report_text_availability(tmp_path, capsys):
    run_one = tmp_path / "run-one.json"
    run_two = tmp_path / "run-two.json"
    phrase = "The archived passage remains searchable offline."
    _write_run(
        run_one,
        "run-one",
        [
            {"id": "first", "title": "First", "url": "https://example.org/first", "text": phrase},
            {"id": "empty", "title": "Empty", "url": "https://example.org/empty"},
        ],
    )
    _write_run(run_two, "run-two", [{"id": "second", "title": "Second", "url": "https://example.net/second", "text": phrase}])

    assert main(["search", phrase, "--all-runs", "--runs-dir", str(tmp_path)]) == 0
    all_runs = capsys.readouterr().out
    assert "run-one" in all_runs and "run-two" in all_runs

    no_match_export = tmp_path / "none.json"
    assert main(
        ["search", "missing phrase", "--run", str(run_one), "--format", "json", "--out", str(no_match_export)]
    ) == 0
    result = json.loads(no_match_export.read_text(encoding="utf-8"))
    output = capsys.readouterr().out.lower()
    assert result["hits"] == []
    assert result["summary"]["searched_sources"] == 1
    assert result["summary"]["sources_without_text"][0]["source_id"] == "empty"
    assert "no match" in output
    assert "saved text" in output


def test_search_preserves_local_pdf_metadata_and_maps_physical_pages(tmp_path):
    source = make_pdf_source(
        tmp_path / "白皮书.pdf",
        "local-pdf-1",
        {
            "filename": "白皮书.pdf",
            "title": "跨页研究白皮书",
            "page_count": 2,
            "pages": [
                {"number": 1, "text": "中文摘要包含关键结论。"},
                {"number": 2, "text": "The English finding remains searchable."},
            ],
        },
    )
    run_path = tmp_path / "研究.json"
    _write_run(run_path, "研究", [source])

    result = search_saved_runs("English finding", [run_path])
    hit = result["hits"][0]
    assert hit["filename"] == "白皮书.pdf"
    assert hit["physical_pages"] == [2]

    opened = open_saved_match(run_path, hit["reference"])
    assert opened["filename"] == "白皮书.pdf"
    assert opened["physical_pages"] == [2]
    assert "The English finding remains searchable." in opened["text"]
