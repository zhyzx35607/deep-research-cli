import json

from deep_research.event_timeline import (
    extract_timeline,
    load_review,
    load_saved_run,
    render_html,
    render_markdown,
    write_review,
)


def saved_run(tmp_path):
    path = tmp_path / "run.json"
    path.write_text(
        json.dumps(
            {
                "run_id": "solar-history",
                "topic": "Solar project history",
                "sources": [
                    {
                        "id": "source-a",
                        "title": "Project archive",
                        "url": "https://example.org/archive",
                        "publication_date": "2023-08-10",
                        "text": (
                            "The pilot launched in 2016. The expansion possibly ran "
                            "sometime between 2018 and 2020. The project team later "
                            "shared an undated update."
                        ),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_extracts_event_ranges_separately_from_publication_dates(tmp_path):
    timeline = extract_timeline(load_saved_run(saved_run(tmp_path)), use_model=False)

    dated = [event for event in timeline.events if event.event_date_start]
    assert [(event.event_date_start, event.event_date_end) for event in dated] == [
        ("2016", "2016"),
        ("2018", "2020"),
    ]
    assert dated[1].event_date_text == "between 2018 and 2020"
    assert dated[1].event_date_uncertain is True
    assert "### 2018 – 2020 (uncertain)" in render_markdown(timeline)
    assert timeline.sources[0].publication_date == "2023-08-10"
    assert all("2023-08-10" not in event.quote for event in timeline.events)
    assert any(event.event_date_start is None for event in timeline.events)


def test_review_corrections_reorder_and_export_cited_quotes(tmp_path):
    review_path = tmp_path / "review.json"
    write_review(
        extract_timeline(load_saved_run(saved_run(tmp_path)), use_model=False), review_path
    )

    data = json.loads(review_path.read_text(encoding="utf-8"))
    data["events"][0]["event_date_start"] = "2021"
    data["events"][0]["event_date_end"] = "2021"
    data["events"][0]["description"] = "The pilot launch date was corrected."
    review_path.write_text(json.dumps(data), encoding="utf-8")

    timeline = load_review(review_path)
    markdown = render_markdown(timeline)
    assert markdown.index("between 2018 and 2020") < markdown.index("### 2021 —")
    assert "The pilot launch date was corrected." in markdown
    assert "The pilot launched in 2016." in markdown
    assert "https://example.org/archive" in markdown
    assert "source published 2023-08-10" in markdown


def test_undated_events_have_a_separate_section_and_html_source_links(tmp_path):
    timeline = extract_timeline(load_saved_run(saved_run(tmp_path)), use_model=False)
    report = render_html(timeline)
    assert "<h2>Undated events</h2>" in report
    assert "<h2>Dated events</h2>" in report
    assert 'href="https://example.org/archive"' in report
    assert "The project team later shared an undated update." in report
