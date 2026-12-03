import json
from unittest.mock import patch

from deep_research.followup import (
    Answer,
    load_followup_session,
    load_followup_transcript,
)


def test_transcript_reopens_citations_to_exact_saved_passages(tmp_path):
    run_path = tmp_path / "saved-run.json"
    source_text = (
        "The study tested only three hospitals and reported lower readmission rates. "
        "The authors caution that the results may not apply to rural clinics."
    )
    run_path.write_text(
        json.dumps(
            {
                "run_id": "test-run",
                "topic": "Study limitations",
                "sources": [
                    {
                        "id": "study-7",
                        "title": "Hospital study",
                        "url": "https://example.org/study",
                        "text": source_text,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    session = load_followup_session(run_path)
    passage = session.passages[0]
    assert passage.citation_id == "1:p1"
    assert passage.source_id == "study-7"
    assert passage.text in source_text
    session.turns.append(
        Answer(
            "What limitation was reported?",
            "The study covered only three hospitals [1:p1].",
            "The saved material does not say whether other limitations were identified.",
            (passage,),
        )
    )
    transcript_path = session.export_markdown(tmp_path / "followup.md")

    reopened = load_followup_transcript(run_path, transcript_path)
    assert reopened.transcript_markdown() == session.transcript_markdown()
    assert reopened.open_source(1)[0].text == passage.text


def test_numbered_source_open_uses_last_answer_citation(tmp_path):
    run_path = tmp_path / "saved-run.json"
    run_path.write_text(
        json.dumps(
            {
                "sources": [
                    {"id": "a", "title": "A", "text": "First source has its relevant passage."},
                    {"id": "b", "title": "B", "text": "Second source has its relevant passage."},
                ]
            }
        ),
        encoding="utf-8",
    )
    session = load_followup_session(run_path)
    second = next(passage for passage in session.passages if passage.source_number == 2)
    session.turns.append(
        Answer("Which source?", "The second source [2:p1].", "No further detail.", (second,))
    )

    assert session.open_source(2) == [second]


def test_answer_uses_saved_passages_without_refreshing_sources(tmp_path):
    from deep_research.followup import core

    run_path = tmp_path / "saved-run.json"
    source_text = "The pilot tracked 18 homes for six months and had no comparison group."
    run_path.write_text(
        json.dumps({"sources": [{"id": "pilot", "title": "Pilot", "text": source_text}]}),
        encoding="utf-8",
    )
    session = load_followup_session(run_path)

    def no_refresh(*args, **kwargs):
        raise AssertionError("follow-up answers must not fetch new sources")

    def answer_from_saved_passages(run, question, passages):
        assert question == "What were the study limits?"
        assert passages[0].text in source_text
        return {
            "answer": "The pilot covered 18 homes for six months [1:p1].",
            "unanswered": "The saved text does not give results beyond that period.",
        }

    with (
        patch("deep_research.retrieval.fetch_source", side_effect=no_refresh),
        patch("deep_research.retrieval.search_wikipedia", side_effect=no_refresh),
        patch.object(core, "_call_model", side_effect=answer_from_saved_passages),
    ):
        answer = session.ask("What were the study limits?")

    assert answer.citations[0].source_id == "pilot"
    assert answer.citations[0].text in source_text
