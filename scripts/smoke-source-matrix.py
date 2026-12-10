"""通过真实 CLI 导入本地来源、整理观点并核对 Markdown 对照表。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "examples" / "source_matrix" / "sources"


def run_cli(*arguments: str | Path) -> None:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, arguments)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="source-matrix-", dir=ROOT) as temporary:
        output = Path(temporary)
        project = output / "城区降温研究.json"
        markdown = output / "来源对照.md"
        filtered = output / "树荫观点.md"

        run_cli("import", SOURCES, "--name", "城区降温研究", "--output", project)
        run_cli(
            "source-matrix", "set", project, "local-1",
            "--viewpoint", "树荫样点温度低于无遮挡路面",
            "--evidence", "夏季午间的树荫步道测点温度较低。",
        )
        run_cli(
            "source-matrix", "set", project, "local-2",
            "--viewpoint", "不能据此推断行人长期热暴露",
            "--evidence", "屋顶试点测量室内温度，未测量街道或行人热暴露。",
        )
        run_cli("source-matrix", "export", project, "--out", markdown)
        run_cli(
            "source-matrix", "export", project,
            "--viewpoint", "树荫", "--out", filtered,
        )

        saved = json.loads(project.read_text(encoding="utf-8"))
        table = markdown.read_text(encoding="utf-8")
        narrowed = filtered.read_text(encoding="utf-8")
        if len(saved["sources"]) < 2:
            raise AssertionError("本地示例没有生成至少两个来源")
        for source in saved["sources"]:
            url = source["url"]
            parsed = urlsplit(url)
            if parsed.scheme != "file" or not Path(unquote(parsed.path)).is_file():
                raise AssertionError(f"导出链接无法回到来源文件：{url}")
            if f"](<{url}>)" not in table:
                raise AssertionError(f"Markdown 未保留来源链接：{url}")
        if "不能据此推断行人长期热暴露" not in table:
            raise AssertionError("完整对照表缺少第二个来源观点")
        if "树荫样点温度低于无遮挡路面" not in narrowed or "长期热暴露" in narrowed:
            raise AssertionError("观点筛选未正确缩小对照表")

    print("来源对照表冒烟验证通过：多来源观点、筛选结果和原始文件链接均正确。")


if __name__ == "__main__":
    main()
