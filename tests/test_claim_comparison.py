import pytest

from deep_research.claim_comparison import (
    build_comparison,
    edit_comparison,
    export_markdown,
    load_comparison,
    resolve_passage,
    save_comparison,
)


def test_exact_passage_reference_and_rejects_invented_excerpt():
    source_text = "First line.\nThe treatment reduced risk by 12%.\nLast line."
    source = {"id": "trial", "title": "Trial", "url": "https://example.org", "text": source_text}
    comparison = build_comparison(
        "Did risk decline?",
        [source],
        lambda claim, item: {
            "label": "supports",
            "passages": [{"stance": "supports", "quote": "The treatment reduced risk by 12%."}],
        },
    )
    passage = comparison["sources"][0]["passages"][0]
    assert resolve_passage(source_text, passage) == passage["quote"]
    assert passage["reference"]["line_start"] == 2

    with pytest.raises(ValueError, match="not present"):
        build_comparison(
            "Did risk decline?",
            [source],
            lambda claim, item: {
                "label": "supports",
                "passages": [{"stance": "supports", "quote": "The treatment helped."}],
            },
        )

    not_addressed = build_comparison(
        "Was the study replicated?",
        [source],
        lambda claim, item: {"label": "not_addressed", "passages": []},
    )
    assert not_addressed["sources"][0]["label"] == "not_addressed"
    assert "No relevant passage" in export_markdown(not_addressed)

    mixed_source = {
        "id": "mixed-trial",
        "title": "Mixed trial",
        "url": "",
        "text": "Treatment improved survival. Treatment also caused bleeding.",
    }
    mixed = build_comparison(
        "Did treatment help?",
        [mixed_source],
        lambda claim, item: {
            "label": "mixed",
            "passages": [
                {"stance": "supports", "quote": "Treatment improved survival."},
                {"stance": "disputes", "quote": "Treatment also caused bleeding."},
            ],
        },
    )
    assert {passage["stance"] for passage in mixed["sources"][0]["passages"]} == {
        "supports",
        "disputes",
    }


def test_review_label_and_notes_persist_and_export(tmp_path):
    source = {
        "id": "survey",
        "title": "Survey",
        "url": "",
        "text": "Only a minority agreed in the subgroup. In the full sample, 70% agreed.",
    }
    comparison = build_comparison(
        "Did fewer than half of all respondents agree?",
        [source],
        lambda claim, item: {
            "label": "supports",
            "passages": [{"stance": "supports", "quote": "Only a minority agreed in the subgroup."}],
        },
    )
    reviewed = edit_comparison(
        comparison,
        "survey",
        label="disputes",
        notes="The cited result is subgroup-only. The full sample agreed at 70%.",
    )
    path = tmp_path / "reviewed.json"
    save_comparison(path, reviewed)
    reopened = load_comparison(path)

    assert reopened["sources"][0]["label"] == "disputes"
    assert reopened["sources"][0]["notes"] == (
        "The cited result is subgroup-only. The full sample agreed at 70%."
    )
    markdown = export_markdown(reopened)
    assert "Only a minority agreed in the subgroup." in markdown
    assert "The cited result is subgroup" in markdown
