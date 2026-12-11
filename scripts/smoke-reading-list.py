"""通过真实 CLI 从已保存的可再生能源项目导出阅读清单。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "renewables-run.json"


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
    with tempfile.TemporaryDirectory(prefix="reading-list-", dir=ROOT) as temporary:
        output = Path(temporary)
        project = output / EXAMPLE.name
        markdown = output / "reading-list.md"

        shutil.copyfile(EXAMPLE, project)
        research = json.loads(project.read_text(encoding="utf-8"))
        question = research["topic"]
        sources = research["sources"]
        if len(sources) < 2:
            raise AssertionError("本地研究项目没有至少两个来源")

        priorities = {sources[0]["id"]: "高", sources[1]["id"]: "中"}
        topics = {sources[0]["id"]: "新增装机", sources[1]["id"]: "容量统计"}
        notes = {
            sources[0]["id"]: "核对 2023 年新增装机容量及同比口径。",
            sources[1]["id"]: "检查装机总量、统计范围和单位。",
        }
        for source in sources[:2]:
            run_cli(
                "reading-list",
                "add",
                source["id"],
                "--run",
                project,
                "--topic",
                topics[source["id"]],
                "--priority",
                priorities[source["id"]],
                "--note",
                notes[source["id"]],
            )
        run_cli(
            "reading-list",
            "export",
            "--run",
            project,
            "--out",
            markdown,
            "--group-by",
            "priority",
        )

        rendered = markdown.read_text(encoding="utf-8")
        if not rendered.startswith("# 阅读清单\n"):
            raise AssertionError("导出的 Markdown 缺少阅读清单标题")
        if f"研究问题：{question}" not in rendered:
            raise AssertionError("导出的 Markdown 缺少研究问题")
        for source in sources[:2]:
            url = source["url"]
            parsed = urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise AssertionError(f"研究来源网址无效：{url}")
            title = source["title"].replace("[", r"\[").replace("]", r"\]")
            if f"- [{title}](<{url}>)" not in rendered:
                raise AssertionError(f"Markdown 未保留可点击来源链接：{url}")
            if f"优先级：{priorities[source['id']]}" not in rendered:
                raise AssertionError(f"Markdown 缺少来源优先级：{source['id']}")
            if f"阅读备注：{notes[source['id']]}" not in rendered:
                raise AssertionError(f"Markdown 缺少来源备注：{source['id']}")

    print("阅读清单端到端冒烟验证通过：标题、研究问题、可点击网址、备注和优先级均正确。")


if __name__ == "__main__":
    main()
