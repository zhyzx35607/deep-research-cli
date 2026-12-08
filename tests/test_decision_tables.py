from deep_research.decision_tables import build_table, render_decision_report


def test_build_table_uses_each_candidate_page_and_marks_unfound_cells():
    pages = {
        "https://example.org/a": "并发能力为 120 个连接。",
        "https://example.org/b": "数据存储在一个本地数据库文件中。",
        "https://example.org/c": "采用 Apache 许可证。",
    }

    def fetch(url):
        return {"title": url.rsplit("/", 1)[-1], "text": pages[url]}

    def analyze(question, source):
        text = pages[source["url"]]
        criterion_terms = ("并发", "存储", "许可证")
        criterion = next(term for term in criterion_terms if term in question)
        if criterion in text:
            return {
                "label": "supports",
                "notes": "网页明确说明了相关信息。",
                "passages": [{"stance": "supports", "quote": text}],
            }
        return {"label": "not_addressed", "passages": []}

    table = build_table(
        {
            "options": [
                {"name": name, "url": url}
                for name, url in zip(("A", "B", "C"), pages, strict=True)
            ],
            "criteria": ["并发", "存储", "许可证"],
        },
        fetch,
        analyze,
    )

    assert len(table["cells"]) == 9
    assert all(item["url"] == table["options"][int(item["source_id"].split("-")[1]) - 1]["url"] for cell in table["cells"] for item in cell["evidence"])
    assert sum(cell["finding"] == "未找到" for cell in table["cells"]) == 6
    assert all(item["quote"] in pages[item["url"]] for cell in table["cells"] for item in cell["evidence"])


def test_report_keeps_user_scores_separate_and_sorts_by_weighted_mean():
    table = {
        "schema_version": 1,
        "title": "服务选型",
        "options": [
            {"id": "option-1", "name": "甲", "url": "https://example.org/a"},
            {"id": "option-2", "name": "乙", "url": "https://example.org/b"},
            {"id": "option-3", "name": "丙", "url": "https://example.org/c"},
        ],
        "criteria": [
            {"id": "criterion-1", "name": "稳定性", "weight": 3},
            {"id": "criterion-2", "name": "成本", "weight": 1},
        ],
        "cells": [],
    }
    ratings = {"option-1": (5, 1), "option-2": (3, 3), "option-3": (2, 4)}
    for option in table["options"]:
        for criterion_index, criterion in enumerate(table["criteria"]):
            table["cells"].append(
                {
                    "option_id": option["id"],
                    "criterion_id": criterion["id"],
                    "finding": "有来源支持的资料事实" if criterion_index == 0 else "未找到",
                    "evidence": (
                        [
                            {
                                "id": f"citation-{option['id']}",
                                "title": "产品资料",
                                "url": option["url"],
                                "quote": "官网说明支持高可用部署。",
                            }
                        ]
                        if criterion_index == 0
                        else []
                    ),
                    "score": ratings[option["id"]][criterion_index],
                    "user_note": "按本团队实际运维经验评分" if option["id"] == "option-1" and criterion_index == 0 else "",
                }
            )

    report = render_decision_report(table)
    assert report.index("## 资料事实对照") < report.index("## 用户评分与权重")
    assert report.index("## 用户评分与权重") < report.index("## 评分与排序")
    assert "1. **甲**：4.00 / 5" in report
    assert "2. **乙**：3.00 / 5" in report
    assert "3. **丙**：2.50 / 5" in report
    assert "官网说明支持高可用部署。" in report
    assert "按本团队实际运维经验评分" in report
