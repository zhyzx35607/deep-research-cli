"""Collect source-backed facts and keep subjective scoring editable."""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from deep_research.claim_comparison import build_comparison

TABLE_VERSION = 1


def _entries(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"输入文件必须包含非空的 {label} 数组")
    return value


def _number(value: Any, label: str, *, score: bool = False) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{label} 必须是数字")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} 必须是数字") from error
    if not math.isfinite(number) or (score and not 1 <= number <= 5) or (not score and number < 0):
        constraint = "1 到 5 之间" if score else "非负数"
        raise ValueError(f"{label} 必须是{constraint}")
    return number


def _normalize_input(value: Mapping[str, Any]) -> tuple[str, list[dict[str, str]], list[dict[str, Any]]]:
    options = _entries(value.get("options"), "options")
    if not 3 <= len(options) <= 8:
        raise ValueError("候选方案数量必须为 3 到 8 个")
    criteria = _entries(value.get("criteria"), "criteria")
    normalized_options = []
    names = set()
    for index, item in enumerate(options, 1):
        if not isinstance(item, Mapping):
            raise TypeError(f"第 {index} 个候选方案必须是对象")
        name = str(item.get("name") or "").strip()
        url = str(item.get("url") or "").strip()
        if not name or not url:
            raise ValueError(f"第 {index} 个候选方案必须填写 name 和 url")
        if name in names:
            raise ValueError(f"候选方案名称不能重复：{name}")
        names.add(name)
        normalized_options.append({"id": f"option-{index}", "name": name, "url": url})

    normalized_criteria = []
    for index, item in enumerate(criteria, 1):
        if isinstance(item, str):
            name, description = item.strip(), ""
        elif isinstance(item, Mapping):
            name = str(item.get("name") or "").strip()
            description = str(item.get("description") or "").strip()
        else:
            raise TypeError(f"第 {index} 个比较项必须是字符串或对象")
        if not name:
            raise ValueError(f"第 {index} 个比较项必须填写名称")
        normalized_criteria.append(
            {"id": f"criterion-{index}", "name": name, "description": description, "weight": 0}
        )
    return str(value.get("title") or "候选方案选型").strip(), normalized_options, normalized_criteria


def _cell_question(option: Mapping[str, str], criterion: Mapping[str, Any]) -> str:
    description = criterion.get("description")
    focus = f" 比较范围：{description}" if description else ""
    return (
        f"针对候选方案“{option['name']}”整理“{criterion['name']}”的明确资料事实。{focus}"
        "只使用本候选方案所给网页的正文；不要与其他方案比较、推断或引用外部知识。"
        "给出能直接支持结论的逐字原文摘录。网页没有明确提及该项时，标记为 not_addressed。"
    )


def build_table(
    value: Mapping[str, Any],
    fetch_source: Callable[[str], Mapping[str, Any]],
    analyze_source: Callable[[str, Mapping[str, Any]], Mapping[str, Any]],
) -> dict[str, Any]:
    """Fetch each explicitly supplied option URL and analyze its criteria."""
    if not isinstance(value, Mapping):
        raise TypeError("输入文件顶层必须是 JSON 对象")
    title, options, criteria = _normalize_input(value)
    cells = []
    citation_number = 1
    for option in options:
        fetched = dict(fetch_source(option["url"]))
        source = {
            **fetched,
            "id": option["id"],
            "title": str(fetched.get("title") or option["name"]),
            "url": option["url"],
            "text": str(fetched.get("text") or ""),
        }
        if not source["text"]:
            raise ValueError(f"网页没有可读取的正文：{option['url']}")
        for criterion in criteria:
            comparison = build_comparison(
                _cell_question(option, criterion), [source], analyze_source
            )
            result = comparison["sources"][0]
            evidence = []
            for passage in result["passages"]:
                evidence.append(
                    {
                        "id": f"citation-{citation_number}",
                        "source_id": option["id"],
                        "title": source["title"],
                        "url": option["url"],
                        "quote": passage["quote"],
                        "reference": passage["reference"],
                        "label": result["label"],
                    }
                )
                citation_number += 1
            finding = (result["notes"].strip() if evidence else "") or "未找到"
            if evidence and not result["notes"].strip():
                finding = "；".join(item["quote"] for item in evidence)
            cells.append(
                {
                    "option_id": option["id"],
                    "criterion_id": criterion["id"],
                    "finding": finding,
                    "evidence": evidence,
                    "score": None,
                    "user_note": "",
                }
            )
    return validate_table(
        {
            "schema_version": TABLE_VERSION,
            "title": title,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "options": options,
            "criteria": criteria,
            "cells": cells,
        }
    )


def calculate_score(scores: Mapping[str, Any], weights: Mapping[str, Any]) -> float | None:
    """Return the weighted mean for rated criteria with positive weights."""
    total = weight_total = 0.0
    for criterion_id, value in scores.items():
        if value is None or value == "":
            continue
        score = _number(value, "评分", score=True)
        weight = _number(weights.get(criterion_id, 0), "权重")
        if weight:
            total += score * weight
            weight_total += weight
    return total / weight_total if weight_total else None


def validate_table(value: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an editable decision file and normalize weights and scores."""
    if not isinstance(value, Mapping) or value.get("schema_version") != TABLE_VERSION:
        raise ValueError("决策文件版本无效或不受支持")
    options = _entries(value.get("options"), "options")
    criteria = _entries(value.get("criteria"), "criteria")
    cells = _entries(value.get("cells"), "cells")
    option_ids = {item.get("id") for item in options if isinstance(item, Mapping)}
    criterion_ids = {item.get("id") for item in criteria if isinstance(item, Mapping)}
    normalized_criteria = []
    for item in criteria:
        if not isinstance(item, Mapping) or not isinstance(item.get("id"), str):
            raise TypeError("每个比较项必须包含 id")
        normalized = dict(item)
        normalized["weight"] = _number(item.get("weight", 0), "权重")
        normalized_criteria.append(normalized)
    normalized_cells = []
    for item in cells:
        if not isinstance(item, Mapping):
            raise TypeError("决策单元格必须是对象")
        if item.get("option_id") not in option_ids or item.get("criterion_id") not in criterion_ids:
            raise ValueError("决策单元格引用了未知候选方案或比较项")
        score = item.get("score")
        normalized_score = None if score is None or score == "" else _number(score, "评分", score=True)
        evidence = item.get("evidence", [])
        if not isinstance(evidence, list):
            raise TypeError("来源摘录必须是数组")
        normalized = dict(item)
        normalized.update(
            finding=str(item.get("finding") or "未找到"),
            evidence=list(evidence),
            score=normalized_score,
            user_note=str(item.get("user_note") or ""),
        )
        normalized_cells.append(normalized)
    result = dict(value)
    result.update(criteria=normalized_criteria, cells=normalized_cells)
    return result


def load_table(path: str | Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError("决策文件顶层必须是 JSON 对象")
    return validate_table(value)


def save_table(path: str | Path, value: Mapping[str, Any]) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(validate_table(value), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output
