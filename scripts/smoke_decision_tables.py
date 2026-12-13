"""通过真实网页抓取、配置模型和独立导出检查决策表流程。"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
_SITE_SPEC = importlib.util.spec_from_file_location(
    "decision_table_example_site", ROOT / "examples" / "decision_tables" / "site.py"
)
if _SITE_SPEC is None or _SITE_SPEC.loader is None:
    raise RuntimeError("无法加载本地候选产品资料站")
_SITE = importlib.util.module_from_spec(_SITE_SPEC)
_SITE_SPEC.loader.exec_module(_SITE)
PAGES = _SITE.PAGES
start_site = _SITE.start_site

fetch_source = importlib.import_module("deep_research.retrieval").fetch_source


def run_cli(arguments: list[str], environment: dict[str, str]) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "deep_research", *arguments],
        cwd=ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        message = result.stderr.strip() or result.stdout.strip()
        secret = environment.get("OPENAI_API_KEY", "")
        if secret:
            message = message.replace(secret, "[已隐藏]")
        raise RuntimeError(message or f"命令退出码：{result.returncode}")


def _text(value: Any) -> str:
    return str(value or "").strip().casefold()


def main() -> int:
    if not os.environ.get("OPENAI_API_KEY"):
        print("未完成模型验收：请配置 OPENAI_API_KEY 后重新运行此脚本。", file=sys.stderr)
        return 2

    environment = os.environ.copy()
    source_path = str(ROOT / "src")
    environment["PYTHONPATH"] = os.pathsep.join(
        part for part in (source_path, environment.get("PYTHONPATH", "")) if part
    )
    temporary = Path(tempfile.mkdtemp(prefix=".decision-tables-smoke-", dir=ROOT))

    server, thread = start_site()
    base_url = f"http://127.0.0.1:{server.server_port}"
    input_path = temporary / "input.json"
    matrix_path = temporary / "review.json"
    report_path = temporary / "decision.md"
    inputs = {
        "title": "便携电源选型",
        "options": [
            {"name": name, "url": base_url + path}
            for path, (name, _paragraph) in PAGES.items()
        ],
        "criteria": ["额定容量", "循环寿命"],
    }
    input_path.write_text(json.dumps(inputs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        # 确认本地页面可经现有 HTTP 抓取器读取；CLI 随后会自行重新抓取并调用模型。
        page_text = {
            base_url + path: fetch_source(base_url + path)["text"]
            for path in PAGES
        }
        run_cli(
            ["compare-options", str(input_path), "--out", str(matrix_path)],
            environment,
        )
        matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
        option_ids = {item["name"]: item["id"] for item in matrix["options"]}
        criterion_ids = {item["name"]: item["id"] for item in matrix["criteria"]}
        cells = {
            (cell["option_id"], cell["criterion_id"]): cell
            for cell in matrix["cells"]
        }
        if len(cells) != 6:
            raise AssertionError("对照表未包含 3 个候选项和 2 个比较项的全部单元格")

        citation_count = 0
        for cell in matrix["cells"]:
            finding = _text(cell.get("finding"))
            evidence = cell.get("evidence")
            if not isinstance(evidence, list):
                raise TypeError("单元格的 evidence 不是列表")
            if finding in {"未找到", "not found"}:
                if evidence:
                    raise AssertionError("标记未找到的单元格仍含有引文")
                continue
            if not evidence:
                raise AssertionError(f"事实单元格没有来源摘录：{cell!r}")
            for citation in evidence:
                url = citation.get("url") or citation.get("source_url")
                quote = citation.get("quote")
                if url not in page_text or not isinstance(quote, str) or quote not in page_text[url]:
                    raise AssertionError(f"引文未逐字出现在对应网页：{citation!r}")
                citation_count += 1
        if citation_count < 2:
            raise AssertionError("网页引用数量过少，未验证到实际来源摘录")

        missing_cell = cells[
            (option_ids["Cedar 900 便携电源"], criterion_ids["循环寿命"])
        ]
        if _text(missing_cell.get("finding")) != "未找到" or missing_cell.get("evidence"):
            raise AssertionError("Cedar 未公开的循环寿命没有显示为“未找到”")

        # 填写主观评分并调整权重；Cedar 的循环寿命保持未评分。
        criteria_by_name = {item["name"]: item for item in matrix["criteria"]}
        criteria_by_name["额定容量"]["weight"] = 2
        criteria_by_name["循环寿命"]["weight"] = 1
        ratings = {
            "Aurora 1000 便携电源": {"额定容量": 4, "循环寿命": 2},
            "Beacon 800 便携电源": {"额定容量": 3, "循环寿命": 5},
            "Cedar 900 便携电源": {"额定容量": 5, "循环寿命": None},
        }
        for option_name, values in ratings.items():
            for criterion_name, score in values.items():
                cell = cells[(option_ids[option_name], criterion_ids[criterion_name])]
                cell["score"] = score
        matrix_path.write_text(
            json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        run_cli(
            ["export-decision", str(matrix_path), "--out", str(report_path)],
            environment,
        )
        report = report_path.read_text(encoding="utf-8")
        if "未找到" not in report or "事实" not in report or "评分" not in report:
            raise AssertionError("导出报告缺少事实、缺失信息或评分说明")
        ranking_match = re.search(r"(?m)^## .*排序.*$", report)
        if not ranking_match:
            raise AssertionError("导出报告没有独立的评分排序栏目")
        ranking = report[ranking_match.end() :]
        ranked_names = sorted(ratings, key=ranking.index)
        if ranked_names != [
            "Cedar 900 便携电源",
            "Beacon 800 便携电源",
            "Aurora 1000 便携电源",
        ]:
            raise AssertionError(f"评分排序与编辑后的权重不符：{ranked_names!r}")
        for expected in ("5.00", "3.67", "3.33"):
            if expected not in ranking:
                raise AssertionError(f"排序说明缺少预期加权评分 {expected}")
        print(
            f"决策表冒烟通过：真实抓取并核对 {citation_count} 条摘录，"
            "未找到单元格、评分权重和排序均符合预期。"
        )
        return 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        shutil.rmtree(temporary, ignore_errors=True)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError, AssertionError) as error:
        print(f"决策表冒烟未通过：{error}", file=sys.stderr)
        raise SystemExit(1)
