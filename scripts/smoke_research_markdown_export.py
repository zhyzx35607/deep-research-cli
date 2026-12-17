"""用真实 CLI 验证研究项目 Markdown 报告的正文、引用和空结果。"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
ANCHOR = re.compile(r'<a id="([^"]+)"></a>')
REFERENCE = re.compile(
    r'^<a id="(source-[^"]+)"></a>\n\[(\d+)\]\. \[(.+?)\]\(<(https?://[^>]+)>\)$',
    re.MULTILINE,
)
CITATION = re.compile(r"\[(\d+)\]\(#([^)]+)\)")
MARKDOWN_LINK = re.compile(r"\]\(#([^)]+)\)")
EMPTY_FINDINGS_MESSAGE = "项目来源中没有可用的证据摘录。"


def positive_project() -> dict[str, object]:
    return {
        "run_id": "smoke-markdown-export",
        "question": "电网扩建和稳定政策如何影响可再生能源增长？",
        "conclusions": ["需要同步推进电网扩建与稳定政策。"],
        "sources": [
            {
                "id": "grid-infrastructure",
                "title": "电网基础设施观察",
                "url": "https://example.com/research/grid-infrastructure",
                "text": "电网扩建可以减少可再生能源并网等待。",
            },
            {
                "id": "policy-stability",
                "title": "可再生能源政策简报",
                "url": "https://example.org/briefs/policy-stability",
                "text": "稳定的政策环境能够提升长期投资意愿。",
            },
        ],
    }


def empty_project() -> dict[str, object]:
    return {
        "run_id": "smoke-markdown-empty",
        "question": "项目尚未保存任何来源摘录时应显示什么？",
        "conclusions": [],
        "sources": [
            {
                "id": "metadata-only",
                "title": "仅有元数据的来源",
                "url": "https://example.com/research/metadata-only",
            },
            {
                "id": "metadata-only-two",
                "title": "第二个仅有元数据的来源",
                "url": "https://example.org/briefs/metadata-only-two",
            },
        ],
    }


def cli_command() -> tuple[list[str], dict[str, str]]:
    environment = os.environ.copy()
    executable = shutil.which("deep-research")
    if executable is not None:
        environment.pop("PYTHONPATH", None)
        return [executable], environment

    source_path = ROOT / "src"
    existing_pythonpath = environment.get("PYTHONPATH")
    pythonpath = [str(source_path)]
    if existing_pythonpath:
        pythonpath.append(existing_pythonpath)
    environment["PYTHONPATH"] = os.pathsep.join(pythonpath)
    return [sys.executable, "-m", "deep_research"], environment


def export_markdown(
    command: list[str],
    environment: dict[str, str],
    project_path: Path,
    output_path: Path,
    workspace: Path,
) -> str:
    arguments = [
        *command,
        "report-export",
        str(project_path),
        "--format",
        "markdown",
        "--out",
        str(output_path),
    ]
    print(f"执行正式 CLI：{shlex.join(arguments)}", flush=True)
    try:
        subprocess.run(
            arguments,
            cwd=workspace,
            env=environment,
            check=True,
            timeout=30,
        )
    except subprocess.CalledProcessError as error:
        raise ValueError(f"CLI 导出失败（退出码 {error.returncode}）：{shlex.join(arguments)}") from error
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"CLI 导出超时：{shlex.join(arguments)}") from error

    if not output_path.is_file():
        raise ValueError(f"CLI 没有生成指定的 Markdown 报告：{output_path}")
    return output_path.read_text(encoding="utf-8")


def check_positive_export(project: dict[str, object], report: str) -> None:
    question = project["question"]
    conclusions = project["conclusions"]
    sources = project["sources"]
    if not isinstance(question, str) or question not in report:
        raise ValueError("非空项目报告没有包含研究问题")
    if not isinstance(conclusions, list) or not all(
        isinstance(conclusion, str) and conclusion in report for conclusion in conclusions
    ):
        raise ValueError("非空项目报告没有包含研究结论")
    if not isinstance(sources, list) or len(sources) < 2:
        raise ValueError("非空项目必须包含至少两个来源")

    for heading in ("研究问题", "研究结论", "证据与发现", "参考文献"):
        if f"## {heading}\n" not in report:
            raise ValueError(f"报告缺少章节：{heading}")

    for source in sources:
        if not isinstance(source, dict):
            raise TypeError("非空项目来源必须是对象")
        text = source.get("text")
        if not isinstance(text, str) or text not in report:
            raise ValueError(f"报告没有包含来源正文摘录：{source.get('id')}")

    anchors = ANCHOR.findall(report)
    if len(anchors) != len(set(anchors)):
        raise ValueError("报告包含重复锚点")

    references = REFERENCE.findall(report)
    if len(references) != len(sources):
        raise ValueError("参考文献数量与项目来源数量不一致")

    expected_by_anchor = {}
    for index, source in enumerate(sources, 1):
        if not isinstance(source, dict):
            raise TypeError("非空项目来源必须是对象")
        source_id = source.get("id")
        title = source.get("title")
        url = source.get("url")
        if not all(isinstance(value, str) and value for value in (source_id, title, url)):
            raise ValueError("非空项目来源缺少唯一 ID、标题或 URL")
        anchor = f"source-{source_id}"
        expected_by_anchor[anchor] = (index, title, url)
        if f'<a id="{anchor}"></a>' not in report:
            raise ValueError(f"报告缺少来源锚点：{anchor}")

    reference_numbers: dict[str, int] = {}
    for anchor, number_text, title, url in references:
        number = int(number_text)
        expected = expected_by_anchor.get(anchor)
        if expected != (number, title, url):
            raise ValueError(f"参考文献 [{number}] 的来源 ID、标题或 URL 不匹配")
        reference_numbers[anchor] = number

    if set(reference_numbers) != set(expected_by_anchor):
        raise ValueError("参考文献没有覆盖每个项目来源")

    citations = CITATION.findall(report)
    if not citations:
        raise ValueError("报告正文没有来源编号链接")
    for number_text, anchor in citations:
        number = int(number_text)
        if reference_numbers.get(anchor) != number:
            raise ValueError(f"正文引用 [{number}] 未链接到编号相同的参考文献")

    if set(MARKDOWN_LINK.findall(report)) != set(anchors):
        raise ValueError("报告目录或正文引用存在悬空链接")


def check_empty_export(project: dict[str, object], report: str) -> None:
    if EMPTY_FINDINGS_MESSAGE not in report:
        raise ValueError("空结果报告没有包含固定的无证据提示")

    sources = project.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("空结果项目必须保留来源元数据")
    for source in sources:
        if not isinstance(source, dict):
            raise TypeError("空结果项目来源必须是对象")
        text_fields = ("text", "quote", "content", "body", "excerpt", "snippet", "summary")
        if any(source.get(field) for field in text_fields):
            raise ValueError("空结果项目不能包含证据摘录字段")

    if "### 发现" in report:
        raise ValueError("空结果报告不应伪造发现")
    if "来源正文摘录" in report:
        raise ValueError("空结果报告不应伪造来源正文摘录")


def main() -> None:
    command, environment = cli_command()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    with TemporaryDirectory(prefix="research-markdown-export-") as directory:
        workspace = Path(directory)

        project = positive_project()
        project_path = workspace / "research-project.json"
        output_path = workspace / "research-report.md"
        project_path.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
        report = export_markdown(command, environment, project_path, output_path, workspace)
        check_positive_export(project, report)

        empty = empty_project()
        empty_project_path = workspace / "empty-project.json"
        empty_output_path = workspace / "empty-report.md"
        empty_project_path.write_text(
            json.dumps(empty, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        empty_report = export_markdown(
            command,
            environment,
            empty_project_path,
            empty_output_path,
            workspace,
        )
        check_empty_export(empty, empty_report)

    print("研究 Markdown 报告冒烟验证通过：正文、引用、来源锚点和空结果提示均匹配。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"研究 Markdown 报告冒烟验证失败：{error}") from error
