"""用本地研究样例验证已安装 CLI 的 Markdown 正文和来源链接。"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PROJECT_SAMPLE = ROOT / "examples" / "renewables-run.json"
ANCHOR = re.compile(r'<a id="([^"]+)"></a>')
REFERENCE = re.compile(
    r'^<a id="(source-[^"]+)"></a>\n\[(\d+)\]\. \[(.+?)\]\(<(https?://[^>]+)>\)',
    re.MULTILINE,
)
CITATION = re.compile(r"\[(\d+)\]\(#(source-[^)]+)\)")
MARKDOWN_LINK = re.compile(r"\]\(#([^)]+)\)")


def check_export(project: dict[str, object], report: str) -> None:
    question = project.get("topic") or project.get("question")
    if not isinstance(question, str) or question not in report:
        raise ValueError("导出报告没有包含样例中的研究问题")

    sources = project.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("样例项目没有可检查的来源")

    findings = [
        source.get("text", "").split(".", 1)[0]
        for source in sources
        if isinstance(source, dict) and isinstance(source.get("text"), str)
    ]
    expected_finding = next((finding for finding in findings if finding), None)
    if expected_finding is None or expected_finding not in report:
        raise ValueError("导出报告没有包含样例来源中的正文摘录")

    for heading in ("研究问题", "研究结论", "证据与发现", "参考文献"):
        if f"## {heading}\n" not in report:
            raise ValueError(f"导出报告缺少章节：{heading}")

    anchors = ANCHOR.findall(report)
    references = REFERENCE.findall(report)
    if len(anchors) != len(set(anchors)) or len(references) != len(sources):
        raise ValueError("报告锚点重复，或参考文献数量与样例来源数量不一致")

    expected_by_anchor = {
        f"source-{source.get('id')}": (index, source.get("title"), source.get("url"))
        for index, source in enumerate(sources, 1)
        if isinstance(source, dict)
    }
    reference_numbers: dict[str, int] = {}
    for anchor, number_text, title, url in references:
        number = int(number_text)
        expected = expected_by_anchor.get(anchor)
        if expected is None or expected != (number, title, url):
            raise ValueError(f"参考文献 [{number}] 与样例来源 ID、标题或链接不一致")
        reference_numbers[anchor] = number

    if set(reference_numbers) != set(expected_by_anchor):
        raise ValueError("参考文献没有为每个样例来源提供对应锚点")

    citations = CITATION.findall(report)
    if not citations:
        raise ValueError("报告正文没有来源编号链接")
    for number_text, anchor in citations:
        number = int(number_text)
        if reference_numbers.get(anchor) != number:
            raise ValueError(f"正文引用 [{number}] 未链接到编号相同的参考文献")

    if set(MARKDOWN_LINK.findall(report)) != set(anchors):
        raise ValueError("报告目录或正文引用存在悬空链接，或部分章节、来源缺少跳转链接")


def main() -> None:
    executable = shutil.which("deep-research")
    if executable is None:
        raise ValueError("未找到 deep-research，请先运行 python -m pip install -e .")
    project_data = json.loads(PROJECT_SAMPLE.read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="report-markdown-export-") as directory:
        workspace = Path(directory)
        project_path = workspace / PROJECT_SAMPLE.name
        output_path = workspace / "renewables-report.md"
        shutil.copyfile(PROJECT_SAMPLE, project_path)

        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        arguments = [
            executable,
            "report-export",
            str(project_path),
            "--format",
            "markdown",
            "--out",
            str(output_path),
        ]
        print(f"执行正式 CLI：{shlex.join(arguments)}", flush=True)
        subprocess.run(
            arguments,
            cwd=workspace,
            env=environment,
            check=True,
            timeout=30,
        )
        if not output_path.is_file():
            raise ValueError("CLI 没有生成指定的 Markdown 报告")
        check_export(project_data, output_path.read_text(encoding="utf-8"))

    print("Markdown 报告冒烟验证通过：正文、来源编号、参考文献锚点和来源链接均匹配。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Markdown 报告冒烟验证失败：{error}") from error
