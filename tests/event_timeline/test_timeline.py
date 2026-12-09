import csv
import json
from io import StringIO

import pytest

from deep_research.event_timeline import (
    extract_timeline,
    load_review,
    load_saved_run,
    render_csv,
    render_markdown,
    timeline_from_dict,
    write_review,
)
from deep_research.event_timeline.core import Event, _validate_event_date_evidence


def test_extracts_dates_without_confusing_publication_date_or_inventing_precision(tmp_path):
    run_path = tmp_path / "run.json"
    run_path.write_text(
        json.dumps(
            {
                "run_id": "solar-history",
                "topic": "Solar project history",
                "sources": [
                    {
                        "id": "archive",
                        "title": "Project archive",
                        "url": "https://example.org/archive",
                        "source_date": "2025-03-10",
                        "text": (
                            "The pilot launched in 2016. The expansion possibly ran "
                            "between 2018 and 2020. The summer phase began in April 2021. "
                            "The team later shared an undated update. "
                            "2024年4月，项目启动室内测试。预计于2024年5月左右完成第二阶段。"
                            "2024-06-03，设计团队公布无障碍入口方案。2024-06-04，团队开放公众评论。"
                        ),
                    },
                    {
                        "id": "council-agenda",
                        "title": "Council agenda",
                        "url": "https://example.org/agenda",
                        "text": "The library reopened on 2024-07-11.",
                    },
                    {
                        "id": "community-newsletter",
                        "title": "Community newsletter",
                        "url": "https://example.org/newsletter",
                        "text": "The library reopened on 2024-07-18.",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    timeline = extract_timeline(load_saved_run(run_path), use_model=False)
    by_quote = {event.quote: event for event in timeline.events}

    assert by_quote["The pilot launched in 2016."].event_date_start == "2016"
    range_event = by_quote["The expansion possibly ran between 2018 and 2020."]
    assert (range_event.event_date_start, range_event.event_date_end) == ("2018", "2020")
    assert range_event.event_date_uncertain is True
    assert by_quote["The summer phase began in April 2021."].event_date_start == "2021-04"
    assert by_quote["The team later shared an undated update."].event_date_start is None
    assert by_quote["2024年4月，项目启动室内测试。"].event_date_start == "2024-04"
    chinese_uncertain = by_quote["预计于2024年5月左右完成第二阶段。"]
    assert chinese_uncertain.event_date_start == "2024-05"
    assert chinese_uncertain.event_date_uncertain is True
    assert by_quote["2024-06-03，设计团队公布无障碍入口方案。"].event_date_start == "2024-06-03"
    assert by_quote["2024-06-04，团队开放公众评论。"].event_date_start == "2024-06-04"
    assert timeline.sources[0].publication_date == "2025-03-10"
    assert all(event.event_date_start != "2025-03-10" for event in timeline.events)
    conflicting = [event for event in timeline.events if event.event_date_conflict]
    assert {event.event_date_start for event in conflicting} == {"2024-07-11", "2024-07-18"}
    assert {event.source_id for event in conflicting} == {"council-agenda", "community-newsletter"}


def test_rejects_a_model_date_more_precise_than_its_quote():
    event = Event(
        id="event-1",
        description="The temporary service opened.",
        event_date_start="2024-04",
        event_date_end="2024-04",
        event_date_text="April 2024",
        event_date_uncertain=False,
        quote="The temporary service opened in April 2024.",
        source_id="source-1",
    )
    _validate_event_date_evidence(event)
    event.event_date_start = event.event_date_end = "2024-04-15"
    with pytest.raises(ValueError, match="not supported by its quoted source text"):
        _validate_event_date_evidence(event)


def test_review_edits_sort_and_export_unknown_and_conflicting_dates(tmp_path):
    timeline = timeline_from_dict(
        {
            "schema_version": 1,
            "run_id": "library-renewal",
            "topic": "Library renewal",
            "sources": [
                {
                    "id": "agenda",
                    "title": "Council agenda",
                    "url": "http://127.0.0.1:8767/agenda.html",
                    "publication_date": "2025-03-02",
                },
                {
                    "id": "newsletter",
                    "title": "Community newsletter",
                    "url": "http://127.0.0.1:8767/newsletter.html",
                    "publication_date": "2025-07-15",
                },
            ],
            "events": [
                {
                    "id": "month",
                    "description": "The temporary service opened in April.",
                    "event_date_start": "2024-04",
                    "event_date_end": "2024-04",
                    "event_date_text": "April 2024",
                    "quote": "A temporary service opened in April 2024.",
                    "source_id": "agenda",
                },
                {
                    "id": "opening-agenda",
                    "description": "The library reopened to the public.",
                    "event_date_start": "2024-07-11",
                    "event_date_end": "2024-07-11",
                    "event_date_text": "2024-07-11",
                    "event_date_conflict": True,
                    "quote": "The agenda lists 2024-07-11 as the reopening date.",
                    "source_id": "agenda",
                },
                {
                    "id": "opening-newsletter",
                    "description": "The library reopened to the public.",
                    "event_date_start": "2024-07-18",
                    "event_date_end": "2024-07-18",
                    "event_date_text": "2024-07-18",
                    "event_date_conflict": True,
                    "quote": "The newsletter says it reopened on 2024-07-18.",
                    "source_id": "newsletter",
                },
                {
                    "id": "unknown",
                    "description": "A book-return station supported service.",
                    "event_date_start": None,
                    "event_date_end": None,
                    "event_date_text": "",
                    "quote": "The book-return station supported service during construction.",
                    "source_id": "newsletter",
                },
            ],
        }
    )
    review_path = tmp_path / "review.json"
    write_review(timeline, review_path)

    review_data = json.loads(review_path.read_text(encoding="utf-8"))
    review_data["events"][0]["description"] = "人工核对后的临时服务开放说明。"
    review_path.write_text(
        json.dumps(review_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    reviewed = load_review(review_path)

    markdown = render_markdown(reviewed)
    assert markdown.index("2024-04") < markdown.index("2024-07-11")
    assert "## 已知日期" in markdown
    assert "## 日期不明" in markdown
    assert "人工核对后的临时服务开放说明。" in markdown
    assert "来源说法不一" in markdown
    assert "2025-03-02" in markdown and "2025-07-15" in markdown
    assert "http://127.0.0.1:8767/agenda.html" in markdown
    assert "http://127.0.0.1:8767/newsletter.html" in markdown
    undated = reviewed.events[-1]
    assert undated.event_date_start is None
    assert "日期不明" in markdown

    rows = list(csv.DictReader(StringIO(render_csv(reviewed))))
    assert [row["事件编号"] for row in rows] == [
        "month",
        "opening-agenda",
        "opening-newsletter",
        "unknown",
    ]
    month_row = next(row for row in rows if row["事件描述"] == "人工核对后的临时服务开放说明。")
    unknown_row = next(row for row in rows if row["事件描述"] == "A book-return station supported service.")
    assert month_row["事件日期"] == "2024-04"
    assert month_row["依据摘录"] == "A temporary service opened in April 2024."
    assert unknown_row["事件日期"] == "日期不明"
    assert unknown_row["依据摘录"] == "The book-return station supported service during construction."
    assert "http://127.0.0.1:8767/newsletter.html" == unknown_row["来源链接"]


def test_review_rejects_duplicate_source_ids():
    with pytest.raises(ValueError, match="Source IDs must be unique"):
        timeline_from_dict(
            {
                "schema_version": 1,
                "sources": [{"id": "duplicate"}, {"id": "duplicate"}],
                "events": [],
            }
        )
