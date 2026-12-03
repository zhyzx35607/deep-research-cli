from deep_research.decision_board import calculate_score, render_board


def test_weighted_score_uses_configured_weights():
    score = calculate_score(
        {"quality": 5, "speed": 3},
        {"quality": 2, "speed": 1},
    )

    assert score == 13 / 3


def test_unrated_criteria_are_excluded_and_empty_scores_stay_unscored():
    assert calculate_score({"quality": 4, "speed": None}, {"quality": 2, "speed": 8}) == 4
    assert calculate_score({"quality": None}, {"quality": 2}) is None


def test_board_preserves_source_url_and_passage_text():
    html = render_board(
        {
            "topic": "Option research",
            "sources": [
                {
                    "id": "study-1",
                    "title": "Study",
                    "url": "https://research.example/study?q=energy",
                    "quote": "The reported annual savings were 18 percent.",
                }
            ],
        },
        {
            "alternatives": [{"id": "option-a", "name": "Option A"}],
            "criteria": [{"id": "savings", "name": "Savings", "weight": 1}],
        },
    )

    assert 'href="https://research.example/study?q=energy"' in html
    assert "The reported annual savings were 18 percent." in html
