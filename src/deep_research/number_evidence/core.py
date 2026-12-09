"""Extract number-and-unit evidence from locally saved research runs."""

from __future__ import annotations

import csv
import io
import json
import re
from importlib.resources import files
from pathlib import Path
from typing import Any

from deep_research.saved_runs import load_saved_run

_SCALAR_NUMBER = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
# Keep a range together so a unit written after the upper bound also applies to
# the lower bound (for example, ``5–10%`` or ``3至5人``).
_NUMBER = rf"{_SCALAR_NUMBER}(?:\s*(?:-|–|—|~|～|至|到)\s*{_SCALAR_NUMBER})?"
_CURRENCY = (
    r"(?:US\s*\$|C\s*\$|A\s*\$|RMB|USD|EUR|CNY|GBP|JPY|人民币|美元|欧元|英镑|日元|[$€£¥￥])"
)
_SCALE = (
    r"(?:trillion|billion|million|thousand|万亿|千亿|千万|百万|十亿|亿|万|千)"
)
_CURRENCY_WORD = (
    r"(?:US\s*\$|C\s*\$|A\s*\$|US\s+dollars?|C\s+dollars?|A\s+dollars?|"
    r"RMB|USD|EUR|CNY|GBP|JPY|"
    r"人民币|美元|欧元|英镑|日元|元|yuan|dollars?|euros?|pounds?|yen|"
    r"[$€£¥￥])"
)
_UNIT_BASE = (
    r"(?:百分比|个百分点|百分点|百分點|percent(?:age)?|per\s+cent|%|％|"
    r"平方公里|平方千米|平方米|立方米|公顷|公頃|英亩|英畝|"
    r"千瓦时|千瓦時|兆瓦时|兆瓦時|吉瓦时|吉瓦時|千瓦|兆瓦|吉瓦|瓦|"
    r"公里|千米|毫米|厘米|米|千克|公斤|吨|噸|万吨|公吨|升|毫升|"
    r"户|人次|万人|人|家|辆|輛|台|座|项|項|个|件|次|小时|小時|天|周|月|"
    r"元|人民币|美元|欧元|英镑|日元|"
    r"(?:trillion|billion|million|thousand|万亿|千亿|千万|百万|十亿|亿|万|千)|"
    r"kWh|MWh|GWh|TWh|Wh|GW|MW|kW|W|km²|km2|m²|m2|km|cm|mm|kg|"
    r"tons?|tonnes?|kilograms?|grams?|hectares?|acres|square\s+(?:kilometers?|"
    r"kilometres?|meters?)|cubic\s+meters?|liters?|litres?|"
    r"hours?|days?|weeks?|months?|people|persons?|households?|homes?|"
    r"units?|items?|times?|projects?|companies|firms|"
    rf"{_CURRENCY_WORD}|"
    r")"
)
_SCALED_UNIT = rf"(?:{_SCALE})\s*(?:{_UNIT_BASE})"
_UNIT = rf"(?:{_SCALED_UNIT}|{_UNIT_BASE}|{_SCALE})"
_MEASUREMENT = re.compile(
    rf"(?P<prefix>{_CURRENCY})?\s*(?P<value>{_NUMBER})\s*"
    rf"(?P<unit>{_UNIT})?(?![A-Za-z])",
    re.IGNORECASE,
)
_PARAGRAPHS = re.compile(r"\n\s*\n+")
_SENTENCE_END = re.compile(r"(?:[.!?]+(?=\s|$)|[。！？]+)")
_YEAR = re.compile(r"(?<!\d)(?:19|20|21)\d{2}(?:年|[-/.]\d{1,2}(?:[-/.]\d{1,2})?)?")
_SCOPE_MARKED = re.compile(
    r"(?:(?:统计|覆盖|适用)?范围|覆盖)"
    r"(?:为|是|包括|涵盖|限定在|限于)?"
    r"[^，。；;!?！？\n]+|(?:只|仅)包括[^，。；;!?！？\n]+"
)
_SCOPE = re.compile(
    r"全国|全球|全市|全省|全区|全县|全州|全镇|全村|本地|当地|"
    r"worldwide|globally|nationwide|statewide|citywide|regionwide|"
    r"\b(?:across|throughout|among)\s+(?:the\s+)?(?:[\w-]+\s+){0,3}"
    r"(?:regions?|cities|counties|states|countries|households?|residents?|"
    r"participants?|respondents?|users?|customers?|employees?|workers?)\b",
    re.IGNORECASE,
)
_CSV_FORMULA = re.compile(r"^[ \t\r\n]*[=+@-]")
_CSV_NUMBER = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")

_CSV_COLUMNS = (
    "指标名称",
    "人工分组",
    "数字",
    "单位",
    "年份",
    "统计范围",
    "原句",
    "来源名称",
    "来源链接",
    "段落位置",
)


def _sentence_for(text: str, start: int, end: int) -> str:
    """Return the sentence enclosing a match, preserving its source wording."""
    boundaries = [match.end() for match in _SENTENCE_END.finditer(text)]
    left = max((boundary for boundary in boundaries if boundary <= start), default=0)
    right = next((boundary for boundary in boundaries if boundary >= end), len(text))
    return text[left:right].strip()


def _source_text(source: dict[str, Any]) -> str:
    for key in ("text", "content", "body", "quote", "excerpt", "snippet"):
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, list):
            parts = [
                item if isinstance(item, str) else item.get("text", "")
                for item in value
                if isinstance(item, (str, dict))
            ]
            text = "\n\n".join(part for part in parts if isinstance(part, str) and part.strip())
            if text:
                return text
    return ""


def _year_and_scope(quote: str) -> tuple[str, str]:
    years = list(dict.fromkeys(match.group(0) for match in _YEAR.finditer(quote)))
    scope_matches = [match.group(0) for match in _SCOPE_MARKED.finditer(quote)]
    if not scope_matches:
        scope_matches = [match.group(0) for match in _SCOPE.finditer(quote)]
    scopes = list(dict.fromkeys(scope_matches))
    return "、".join(years), "；".join(scopes)


def extract_number_evidence(run: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract supported number/unit matches and their source sentence context."""
    sources = run.get("sources")
    if not isinstance(sources, list):
        raise TypeError("研究项目必须包含 sources 列表")

    records: list[dict[str, Any]] = []
    for source_index, source in enumerate(sources, start=1):
        if not isinstance(source, dict):
            continue
        source_name = str(source.get("title") or source.get("name") or f"来源 {source_index}")
        source_url = str(source.get("url") or source.get("link") or "")
        text = _source_text(source)
        for paragraph_number, paragraph in enumerate(_PARAGRAPHS.split(text.strip()), start=1):
            for match in _MEASUREMENT.finditer(paragraph):
                if not match.group("prefix") and not match.group("unit"):
                    continue
                quote = _sentence_for(paragraph, match.start(), match.end())
                if not quote:
                    continue
                year, scope = _year_and_scope(quote)
                prefix = match.group("prefix") or ""
                suffix = match.group("unit") or ""
                unit = " ".join(part for part in (prefix, suffix) if part)
                records.append(
                    {
                        "id": f"number-{len(records) + 1}",
                        "value": match.group("value"),
                        "unit": unit.strip(),
                        "quote": quote,
                        "source_name": source_name,
                        "source_url": source_url,
                        "paragraph": paragraph_number,
                        "year": year,
                        "scope": scope,
                    }
                )
    return records


def render_html(records: list[dict[str, Any]]) -> str:
    """Render an interactive, self-contained page using the bundled UI template."""
    template_path = files(__package__).joinpath("assets", "index.html")
    template = template_path.read_text(encoding="utf-8")
    encoded_records = json.dumps(records, ensure_ascii=False).replace("<", "\\u003c")
    encoded_records = encoded_records.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return template.replace("{{NUMBER_EVIDENCE_DATA}}", encoded_records)


def _csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if (_CSV_FORMULA.match(text) and not _CSV_NUMBER.fullmatch(text)) or text.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + text
    return text


def render_csv(records: list[dict[str, Any]]) -> str:
    """Render extracted records with the same columns as the interactive export."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(_CSV_COLUMNS)
    for record in records:
        writer.writerow(
            _csv_cell(value)
            for value in (
                "",
                "",
                record.get("value", ""),
                record.get("unit", ""),
                record.get("year") or "未提供",
                record.get("scope") or "未提供",
                record.get("quote", ""),
                record.get("source_name", ""),
                record.get("source_url", ""),
                record.get("paragraph") or "未提供",
            )
        )
    return "\ufeff" + output.getvalue()


def generate_table(
    run_path: str | Path,
    output_path: str | Path,
    csv_output_path: str | Path | None = None,
) -> int:
    """Write the standalone review page and an optional CSV extraction."""
    run_file = Path(run_path)
    output_file = Path(output_path)
    csv_file = Path(csv_output_path) if csv_output_path is not None else None
    output_paths = [run_file.resolve(), output_file.resolve()]
    if csv_file is not None:
        output_paths.append(csv_file.resolve())
    if len(output_paths) != len(set(output_paths)):
        raise ValueError("研究项目、HTML 和 CSV 输出必须使用不同路径")

    run = load_saved_run(run_file)
    records = extract_number_evidence(run)
    html = render_html(records)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(html, encoding="utf-8")
    if csv_file is not None:
        csv_file.parent.mkdir(parents=True, exist_ok=True)
        csv_file.write_text(render_csv(records), encoding="utf-8")
    return len(records)
