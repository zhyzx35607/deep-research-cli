"""Render an editable decision file as a Chinese Markdown report."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from .core import calculate_score, validate_table


def _text(value: Any) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+.!|>])", r"\\\1", str(value))


def _url(value: Any) -> str:
    if not isinstance(value, str) or any(character.isspace() for character in value):
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    safe = parsed.scheme in {"http", "https"} and parsed.netloc
    return value if safe and not any(character in value for character in "<>\"'") else ""


def _scores(data: Mapping[str, Any]) -> dict[str, float | None]:
    weights = {criterion["id"]: criterion["weight"] for criterion in data["criteria"]}
    return {
        option["id"]: calculate_score(
            {
                cell["criterion_id"]: cell["score"]
                for cell in data["cells"]
                if cell["option_id"] == option["id"]
            },
            weights,
        )
        for option in data["options"]
    }


def render_decision_report(value: Mapping[str, Any]) -> str:
    """Render source facts separately from user-entered ratings and ranking."""
    data = validate_table(value)
    options = {item["id"]: item for item in data["options"]}
    criteria = {item["id"]: item for item in data["criteria"]}
    lines = [f"# {_text(data.get('title') or '候选方案选型')}：决策报告", ""]
    lines.extend(
        [
            "## 资料事实对照",
            "",
            "本节仅整理指定网页的资料内容；每项结论均附来源网址和原文摘录。“未找到”表示网页未提供可引用的信息。",
            "",
            "| 候选方案 | 比较项 | 资料结论 | 来源与原文摘录 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for cell in data["cells"]:
        option = options[cell["option_id"]]
        criterion = criteria[cell["criterion_id"]]
        refs = []
        for item in cell["evidence"]:
            url = _url(item.get("url"))
            link = (
                f"[{_text(item.get('title') or '来源')}](<{url}>)"
                if url
                else _text(item.get("url", ""))
            )
            quote = _text(item.get("quote", ""))
            refs.append(f"{link}：“{quote}”")
        if not refs:
            url = _url(option.get("url"))
            if url:
                refs.append(f"[{_text(option['name'])}资料页](<{url}>)")
        lines.append(
            "| "
            + " | ".join(
                [
                    _text(option["name"]),
                    _text(criterion["name"]),
                    _text(cell["finding"]),
                    "<br>".join(refs) if refs else "—",
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## 用户评分与权重",
            "",
            "以下分数和权重由用户填写，与上面的网页事实分开展示。评分范围为 1–5；权重为非负数。",
            "",
            "| 候选方案 | 比较项 | 权重 | 用户评分（1–5） | 用户备注 |",
            "| --- | --- | ---: | ---: | --- |",
        ]
    )
    for cell in data["cells"]:
        score = "—" if cell["score"] is None else f"{cell['score']:g}"
        lines.append(
            "| "
            + " | ".join(
                [
                    _text(options[cell["option_id"]]["name"]),
                    _text(criteria[cell["criterion_id"]]["name"]),
                    f"{criteria[cell['criterion_id']]['weight']:g}",
                    score,
                    _text(cell["user_note"]),
                ]
            )
            + " |"
        )

    totals = _scores(data)
    ranked = sorted(
        (option for option in data["options"] if totals[option["id"]] is not None),
        key=lambda option: (-float(totals[option["id"]]), data["options"].index(option)),
    )
    lines.extend(["", "## 评分与排序", ""])
    lines.append(
        "排序依据为已评分且权重大于 0 的比较项加权平均分。未评分项目和权重为 0 的项目不参与计算；相同分数按输入顺序排列。"
    )
    lines.append("")
    if ranked:
        for rank, option in enumerate(ranked, 1):
            lines.append(f"{rank}. **{_text(option['name'])}**：{totals[option['id']]:.2f} / 5")
    else:
        lines.append("尚无可排序的评分；请填写至少一项评分，并为该项设置大于 0 的权重。")
    unranked = [option for option in data["options"] if totals[option["id"]] is None]
    if unranked:
        lines.append("")
        lines.append("尚无有效加权评分：" + "、".join(_text(item["name"]) for item in unranked) + "。")

    lines.extend(["", "### 取舍依据", ""])
    if ranked:
        for option in ranked:
            lines.append(f"**{_text(option['name'])}**")
            option_cells = [cell for cell in data["cells"] if cell["option_id"] == option["id"]]
            notes = [
                f"{criteria[cell['criterion_id']]['name']}：{cell['user_note']}"
                for cell in option_cells
                if cell["user_note"].strip()
            ]
            if notes:
                lines.extend(f"- {_text(note)}" for note in notes)
            else:
                lines.append("- 未填写主观备注；此处排序仅反映已填权重和评分的计算结果。")
            lines.append("")

    lines.append("")
    return "\n".join(lines)
