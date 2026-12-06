from pathlib import Path

import pytest

from deep_research.cli import main
from deep_research.literature_review import (
    export_bibtex,
    load_library,
    preview_library,
    render_review_markdown,
    review_citation_keys,
)
from deep_research.literature_review.core import _validate_review


def test_bibtex_preview_attachment_and_selected_export(tmp_path: Path) -> None:
    bib = tmp_path / "library.bib"
    bib.write_text(
        "@article{li2025,\n"
        "  title = {城市热岛缓解研究},\n"
        "  author = {李明 and Wang, Mei},\n"
        "  year = {2025},\n"
        "  abstract = {树荫降低了观测到的地表温度。}\n"
        "}\n"
        "@inproceedings(chen2024, title={只有题录 )}, "
        "author={{Research and Development Group} and 王华})\n"
        '@misc{quoted2023, title="题名含 }", abstract="引文含 )"}\n',
        encoding="utf-8",
    )
    attachment = tmp_path / "li2025.txt"
    attachment.write_text("正文确认树荫降低了地表温度。", encoding="utf-8")

    entries = load_library(bib, {"li2025": attachment})
    preview = preview_library(entries)

    assert entries[0]["key"] == "li2025"
    assert entries[0]["title"] == "城市热岛缓解研究"
    assert entries[0]["authors"] == ["李明", "Wang, Mei"]
    assert entries[0]["content_level"] == "local_text"
    assert "local_text" in preview["entries"][0]["available_content"]
    assert "full_text_completeness_unverified" in preview["entries"][0]["missing_content"]
    assert preview["entries"][0]["completeness_verified"] is False
    assert preview["entries"][1]["content_level"] == "metadata_only"
    assert preview["entries"][1]["missing_content"] == ["abstract", "full_text"]
    assert entries[1]["authors"] == ["Research and Development Group", "王华"]
    assert entries[2]["title"] == "题名含 }"
    assert "@article{li2025" in export_bibtex(entries, ["li2025"])
    assert "chen2024" not in export_bibtex(entries, ["li2025"])


def test_review_citations_require_exact_readable_evidence() -> None:
    entries = [
        {
            "key": "readable",
            "title": "带摘要的论文",
            "content_level": "abstract",
            "authors": ["作者甲"],
            "year": "2025",
            "abstract": "摘要报告了树荫下降温。",
            "attachment_text": "",
        },
        {
            "key": "metadata",
            "title": "只有题录的论文",
            "content_level": "metadata_only",
            "authors": [],
            "year": "",
            "abstract": "",
            "attachment_text": "",
        },
    ]
    valid = {
        "themes": [
            {
                "name": "降温效果",
                "summary": {
                    "claim": "摘要报告了树荫下降温。",
                    "citations": ["readable"],
                    "evidence": [{"key": "readable", "quote": "摘要报告了树荫下降温。"}],
                },
                "claims": [],
            }
        ],
        "consensus": [],
        "disagreements": [],
    }
    review = _validate_review(valid, entries, "树荫是否降温？")

    assert review_citation_keys(review) == ["readable"]
    markdown = render_review_markdown(review)
    assert "只有题录的论文" in markdown
    assert "[@readable](#ref-readable)" in markdown
    assert "[[@readable]" not in markdown
    assert '<a id="ref-readable"></a>' in markdown
    assert "（摘要）" in markdown
    assert markdown.endswith("\n") and not markdown.endswith("\n\n")
    invalid = {
        **valid,
        "themes": [
            {
                **valid["themes"][0],
                "summary": {
                    **valid["themes"][0]["summary"],
                    "citations": ["metadata"],
                    "evidence": [{"key": "metadata", "quote": "树荫下降温"}],
                },
            }
        ],
    }
    with pytest.raises(ValueError, match="Invalid evidence quote or unreadable citation key"):
        _validate_review(invalid, entries, "树荫是否降温？")


@pytest.mark.parametrize("command", ["literature", "literature-review"])
def test_cli_preview_lists_chinese_entry_and_missing_abstract(
    command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bib = tmp_path / "library.bib"
    bib.write_text(
        "@article{li2025, title={城市树荫观测}, author={李明}}\n"
        "@article{wang2024, title={热暴露调查}, author={王琪}}",
        encoding="utf-8",
    )
    attachment = tmp_path / "li2025.txt"
    attachment.write_text("观测文本。", encoding="utf-8")

    assert main(
        [
            command,
            "preview",
            str(bib),
            "--attachment",
            f"li2025={attachment}",
        ]
    ) == 0

    output = capsys.readouterr().out
    assert "[li2025] 城市树荫观测" in output
    assert "作者 李明" in output
    assert "[wang2024] 热暴露调查" in output
    assert "缺失资料 摘要、全文" in output
