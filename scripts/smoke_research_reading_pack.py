"""用真实 CLI 验证本地研究报告阅读资料包。"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REPORTS = (
    {
        "title": "城市热浪评估",
        "body": "增加街道树荫可降低午后步行环境温度。",
        "source_title": "城市气候观测",
        "url": "https://example.org/climate?year=2026",
    },
    {
        "title": "凉屋顶研究",
        "body": "浅色屋顶可减少建筑冷房负荷。",
        "source_title": "建筑能效数据",
        "url": "https://example.org/buildings",
    },
)
HTTP_LINK = re.compile(r"\[(?P<title>[^\]]+)\]\(<?(?P<url>https?://[^)>]+)>?\)")


def cli_command() -> tuple[list[str], dict[str, str]]:
    environment = os.environ.copy()
    source_path = str(ROOT / "src")
    existing_pythonpath = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = os.pathsep.join(
        value for value in (source_path, existing_pythonpath) if value
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return [sys.executable, "-m", "deep_research"], environment


def run_cli(
    command: list[str],
    environment: dict[str, str],
    workspace: Path,
    *arguments: str | Path,
) -> subprocess.CompletedProcess[str]:
    full_command = [*command, *map(str, arguments)]
    print(f"执行正式 CLI：{shlex.join(full_command)}", flush=True)
    try:
        return subprocess.run(
            full_command,
            cwd=workspace,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"CLI 执行超时：{shlex.join(full_command)}") from error


def report_heading_position(markdown: str, title: str) -> int:
    heading = re.search(
        rf"^#{{1,6}}\s+{re.escape(title)}\s*#*\s*$",
        markdown,
        re.MULTILINE,
    )
    if heading is None:
        raise ValueError(f"阅读资料包没有保留报告标题：{title}")
    return heading.start()


def source_index(markdown: str) -> str:
    headings = list(re.finditer(r"^(#{1,6})\s+(.+?)\s*$", markdown, re.MULTILINE))
    for index, heading in enumerate(headings):
        normalized = heading.group(2).strip().lower()
        if "来源" not in normalized or not any(word in normalized for word in ("索引", "目录")):
            continue
        end = len(markdown)
        level = len(heading.group(1))
        for following in headings[index + 1 :]:
            if len(following.group(1)) <= level:
                end = following.start()
                break
        return markdown[heading.end() : end]
    raise ValueError("阅读资料包缺少来源索引章节")


def check_reading_pack(markdown: str) -> None:
    title_positions = [report_heading_position(markdown, report["title"]) for report in REPORTS]
    body_positions = [markdown.find(report["body"]) for report in REPORTS]
    if any(position < 0 for position in body_positions):
        raise ValueError("阅读资料包没有保留所有报告正文")
    if not title_positions[0] < body_positions[0] < title_positions[1] < body_positions[1]:
        raise ValueError("阅读资料包中的报告标题或正文顺序不正确")

    index_links = {
        (match.group("title"), match.group("url"))
        for match in HTTP_LINK.finditer(source_index(markdown))
    }
    for report in REPORTS:
        expected = (report["source_title"], report["url"])
        if expected not in index_links:
            raise ValueError(f"来源索引缺少 HTTP(S) 链接：{report['url']}")


def expect_failure(
    command: list[str],
    environment: dict[str, str],
    workspace: Path,
    output: Path,
    *arguments: str | Path,
    expected_message: str,
) -> str:
    result = run_cli(command, environment, workspace, *arguments)
    if result.returncode == 0:
        raise ValueError(f"无效输入应返回非零退出码：{expected_message}")
    if output.exists():
        raise ValueError(f"无效输入时不应生成输出文件：{output}")
    message = result.stdout + result.stderr
    if expected_message not in message:
        raise ValueError(f"CLI 错误信息缺少“{expected_message}”：{message.strip()}")
    return message


def main() -> None:
    command, environment = cli_command()
    with TemporaryDirectory(prefix="research-reading-pack-") as directory:
        workspace = Path(directory)
        report_paths = [workspace / "报告甲.md", workspace / "报告乙.md"]
        report_texts = [
            f"# {report['title']}\n\n"
            f"## 主要发现\n\n{report['body']}\n\n"
            f"## 来源\n\n- [{report['source_title']}]({report['url']})\n"
            for report in REPORTS
        ]
        for report_path, report_text in zip(report_paths, report_texts, strict=True):
            report_path.write_text(report_text, encoding="utf-8")
        original_bytes = {path: path.read_bytes() for path in report_paths}

        output_path = workspace / "资料包" / "城市降温阅读包.md"
        result = run_cli(
            command,
            environment,
            workspace,
            "research-reading-pack",
            *report_paths,
            "--out",
            output_path,
        )
        if result.returncode != 0:
            raise ValueError(f"生成阅读资料包失败：{result.stderr.strip()}")
        if not output_path.is_file():
            raise ValueError("CLI 没有生成指定的 Markdown 阅读资料包")
        check_reading_pack(output_path.read_text(encoding="utf-8"))

        duplicate_output = workspace / "重复输入.md"
        expect_failure(
            command,
            environment,
            workspace,
            duplicate_output,
            "research-reading-pack",
            report_paths[0],
            report_paths[0],
            "--out",
            duplicate_output,
            expected_message="重复",
        )

        missing_report = workspace / "不存在的报告.md"
        missing_output = workspace / "缺失输入.md"
        expect_failure(
            command,
            environment,
            workspace,
            missing_output,
            "research-reading-pack",
            missing_report,
            "--out",
            missing_output,
            expected_message=str(missing_report),
        )

        directory_output = workspace / "非文件输入.md"
        expect_failure(
            command,
            environment,
            workspace,
            directory_output,
            "research-reading-pack",
            workspace,
            "--out",
            directory_output,
            expected_message="不是文件",
        )

        overwrite_result = run_cli(
            command,
            environment,
            workspace,
            "research-reading-pack",
            report_paths[0],
            "--out",
            report_paths[0],
        )
        if overwrite_result.returncode == 0 or "不能覆盖" not in (
            overwrite_result.stdout + overwrite_result.stderr
        ):
            raise ValueError("覆盖输入报告时 CLI 应拒绝并给出明确错误")
        if any(path.read_bytes() != content for path, content in original_bytes.items()):
            raise ValueError("CLI 调用改变了输入报告的原始字节")

    print("研究阅读资料包冒烟验证通过：报告顺序、来源索引和输入保护均匹配。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"研究阅读资料包冒烟验证失败：{error}") from error
