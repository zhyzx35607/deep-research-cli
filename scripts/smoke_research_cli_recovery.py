"""用当前 checkout 的正式 CLI 复验本地研究样例、报告正文和引用来源。"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PROJECT = ROOT / "examples" / "renewables-run.json"
MARKDOWN_SMOKE = ROOT / "scripts" / "smoke_research_markdown_export.py"
REFERENCE = re.compile(
    r'^<a id="(source-[^"]+)"></a>\n\[(\d+)\]\. \[(.+?)\]\(<(https?://[^>]+)>\)$',
    re.MULTILINE,
)
CITATION = re.compile(r"\[(\d+)\]\(#([^)]+)\)")


def check_sample_export(project: dict[str, object], report: str) -> None:
    topic = project.get("topic")
    sources = project.get("sources")
    if not isinstance(topic, str) or topic not in report:
        raise RuntimeError("本地样例报告没有包含研究主题")
    if not isinstance(sources, list) or not sources:
        raise RuntimeError("本地样例没有可核验的来源")

    expected_by_anchor: dict[str, tuple[int, str, str]] = {}
    for index, source in enumerate(sources, 1):
        if not isinstance(source, dict):
            raise TypeError("本地样例来源必须是对象")
        source_id = source.get("id")
        title = source.get("title")
        url = source.get("url")
        text = source.get("text")
        if not all(isinstance(value, str) and value for value in (source_id, title, url, text)):
            raise RuntimeError("本地样例来源缺少 ID、标题、URL 或正文")

        anchor = f"source-{source_id}"
        if anchor in expected_by_anchor:
            raise RuntimeError(f"本地样例包含重复来源 ID：{source_id}")
        expected_by_anchor[anchor] = (index, title, url)
        excerpt = text.split(". ", 1)[0]
        if not excerpt.endswith((".", "!", "?")):
            excerpt += "."
        if excerpt not in report:
            raise RuntimeError(f"本地样例报告没有包含来源正文摘录：{source_id}")

    references = REFERENCE.findall(report)
    if len(references) != len(expected_by_anchor):
        raise RuntimeError("本地样例报告的参考文献数量与来源数量不一致")

    reference_numbers: dict[str, int] = {}
    for anchor, number_text, title, url in references:
        number = int(number_text)
        if expected_by_anchor.get(anchor) != (number, title, url):
            raise RuntimeError(f"本地样例报告的参考文献与来源不匹配：{anchor}")
        reference_numbers[anchor] = number

    if set(reference_numbers) != set(expected_by_anchor):
        raise RuntimeError("本地样例报告没有覆盖全部来源")

    citations = CITATION.findall(report)
    if not citations:
        raise RuntimeError("本地样例报告正文没有引用来源")
    cited_anchors = set()
    for number_text, anchor in citations:
        if reference_numbers.get(anchor) != int(number_text):
            raise RuntimeError(f"本地样例报告中的引用没有指向匹配参考文献：{anchor}")
        cited_anchors.add(anchor)
    if cited_anchors != set(expected_by_anchor):
        raise RuntimeError("本地样例报告正文没有引用全部样例来源")


def main() -> None:
    executable_path = Path(sys.executable).with_name("deep-research")
    if not executable_path.is_file() or not os.access(executable_path, os.X_OK):
        raise RuntimeError(
            f"未找到当前 Python 环境的已安装 deep-research 命令：{executable_path}；"
            "请先安装项目开发依赖"
        )
    executable = str(executable_path)

    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["PATH"] = os.pathsep.join(
        [str(Path(executable).parent), environment.get("PATH", "")]
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    command = [executable]

    print(f"启动当前 checkout 的正式 CLI：{command!r} --help", flush=True)
    subprocess.run(
        [*command, "--help"],
        cwd=ROOT,
        env=environment,
        check=True,
        timeout=30,
    )

    temporary_root = os.environ.get("TMPDIR")
    if not temporary_root:
        raise RuntimeError("请先将 TMPDIR 设为可写的临时目录")
    temporary_path = Path(temporary_root)
    if not temporary_path.is_dir():
        raise RuntimeError(f"TMPDIR 不是现有目录：{temporary_path}")

    with SAMPLE_PROJECT.open(encoding="utf-8") as sample_file:
        project = json.load(sample_file)
    if not isinstance(project, dict):
        raise TypeError("本地研究样例必须是 JSON 对象")

    with TemporaryDirectory(prefix="research-cli-recovery-", dir=temporary_path) as directory:
        workspace = Path(directory)
        project_path = workspace / SAMPLE_PROJECT.name
        report_path = workspace / "renewables-report.md"
        project_path.write_bytes(SAMPLE_PROJECT.read_bytes())
        report_command = [
            executable,
            "report-export",
            str(project_path),
            "--format",
            "markdown",
            "--out",
            str(report_path),
        ]
        print(f"使用本地样例启动正式报告入口：{shlex.join(report_command)}", flush=True)
        subprocess.run(
            report_command,
            cwd=ROOT,
            env=environment,
            check=True,
            timeout=30,
        )
        if not report_path.is_file() or report_path.stat().st_size == 0:
            raise RuntimeError("正式 CLI 没有生成非空的 Markdown 报告文件")
        report = report_path.read_text(encoding="utf-8")
        check_sample_export(project, report)
        print(
            f"本地样例报告通过：正文、{len(project['sources'])} 个引用来源、URL 与引用编号均匹配；"
            f"已检查输出文件（{report_path.stat().st_size} 字节）。",
            flush=True,
        )

    print("使用本地样例执行正式报告导出烟测。", flush=True)
    subprocess.run(
        [sys.executable, str(MARKDOWN_SMOKE)],
        cwd=ROOT,
        env=environment,
        check=True,
        timeout=120,
    )

    print("研究 CLI 恢复烟测通过：本地样例及合成空结果报告均已通过正式 CLI 核验。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TypeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"研究 CLI 恢复烟测失败：{error}") from error
