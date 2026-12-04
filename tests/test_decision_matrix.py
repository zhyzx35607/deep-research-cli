import math

from deep_research.decision_matrix import build_matrix, calculate_score


def test_matrix_cells_keep_exact_source_references_and_mark_missing_evidence():
    run = {
        "topic": "Compare household energy options",
        "sources": [
            {
                "id": "solar-cost",
                "title": "Solar cost report",
                "url": "https://example.org/solar",
                "text": "\nSolar installation costs $200 per household.",
            },
            {
                "id": "wind-cost",
                "title": "Wind cost report",
                "url": "https://example.org/wind",
                "text": "Wind installation costs $300 per household.",
            },
        ],
    }

    def analyze(question, source):
        if "capital cost" in question and source["id"] == "solar-cost":
            return {
                "label": "supports",
                "passages": [
                    {
                        "stance": "supports",
                        "quote": "Solar installation costs $200 per household.",
                    }
                ],
            }
        if "capital cost" in question and source["id"] == "wind-cost":
            return {
                "label": "supports",
                "passages": [
                    {
                        "stance": "supports",
                        "quote": "Wind installation costs $300 per household.",
                    }
                ],
            }
        return {"label": "not_addressed", "passages": []}

    matrix = build_matrix(
        run,
        ["Solar", "Wind"],
        ["capital cost", "maintenance needs"],
        analyze,
    )

    solar_cost = next(
        cell
        for cell in matrix["cells"]
        if cell["option_id"] == "solar" and cell["criterion_id"] == "capital-cost"
    )
    evidence = solar_cost["evidence"][0]
    assert evidence["quote"] in run["sources"][0]["text"]
    assert run["sources"][0]["text"][
        evidence["reference"]["start"] : evidence["reference"]["end"]
    ] == evidence["quote"]
    assert evidence["reference"]["line_start"] == 2

    missing = next(
        cell
        for cell in matrix["cells"]
        if cell["option_id"] == "solar" and cell["criterion_id"] == "maintenance-needs"
    )
    assert missing["finding"] == "Not Found"
    assert missing["evidence"] == []


def test_weighted_score_uses_only_rated_positive_weight_criteria():
    score = calculate_score(
        {"cost": 4, "safety": 2, "maintenance": 5, "support": None},
        {"cost": 2, "safety": 1, "maintenance": 0, "support": 4},
    )

    assert math.isclose(score, 10 / 3)
    assert calculate_score({"cost": 4, "safety": None}, {"cost": 0, "safety": 1}) is None
