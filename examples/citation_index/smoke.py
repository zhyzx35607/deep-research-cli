"""用手写报告和 report-export 生成的报告验证离线引用阅读清单。"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = Path(__file__).resolve().parent


def cli(*args: str | Path) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "deep_research", *args],
        cwd=ROOT / "src",
        check=False,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    return result.stdout


def check_example(directory: Path) -> None:
    report, project = EXAMPLE / "report.md", EXAMPLE / "run.json"
    original = report.read_bytes(), project.read_bytes()
    args = ("citations", report, "--project", project)
    index = cli(*args)
    output = directory / "清单.md"
    cli(*args, "--out", output)
    assert (report.read_bytes(), project.read_bytes()) == original
    assert output.read_text(encoding="utf-8") == index
    assert (EXAMPLE / "reading-list.md").read_text(encoding="utf-8") == index

    entries = index.split("\n## ")[1:]
    expected = [
        ("[2] 夜间开放试点通知", 2),
        ("[1] 首月入馆统计表", 2),
        ("[3] 馆员值班手记", 1),
        ("[9] 待核对", 1),
    ]
    for entry, (heading, count) in zip(entries, expected, strict=True):
        assert entry.startswith(heading), entry
        assert entry.count(" 行，第 ") == count, entry
    assert "[打开来源](<https://example.org/library/hours>)" in entries[0]
    assert "[打开来源](<https://example.org/library/visits>)" in entries[1]
    assert "http" not in entries[2] + entries[3]
    assert "**试点安排** · 第 5 行，第 10 列：周五延长开放两小时" in entries[0]
    assert "**晚间使用情况**" in entries[0] and "少儿阅览室" in entries[0]
    assert "核对会议记录" in entries[3]


def check_export(directory: Path) -> None:
    project = directory / "renewables-run.json"
    project.write_bytes((EXAMPLE.parent / project.name).read_bytes())
    report = directory / "能源报告.md"
    cli("report-export", project, "--out", report)
    markdown, saved = report.read_bytes(), project.read_bytes()
    index = cli("citations", report)
    with_project = cli("citations", report, "--project", project)
    assert with_project == index
    output = directory / "能源清单.md"
    cli("citations", report, "--out", output)
    assert output.read_text(encoding="utf-8") == index
    assert (report.read_bytes(), project.read_bytes()) == (markdown, saved)
    assert "共 20 处引用，合并为 3 条" in index

    positions: dict[str, list[str]] = {}
    chapter = ""
    for row, line in enumerate(markdown.decode("utf-8").splitlines(), 1):
        if line.startswith("### "):
            chapter = line[4:]
        for match in re.finditer(r"\[\d+\]\(#source-[^)]+\)", line):
            position = f"- **{chapter}** · 第 {row} 行，第 {match.start() + 1} 列"
            positions.setdefault(match.group(), []).append(position)
    assert sum(map(len, positions.values())) == 20

    entries = index.split("\n## ")[1:]
    sources = json.loads(saved)["sources"]
    assert len(positions) == len(sources) == 3
    for number, (entry, source) in enumerate(zip(entries, sources, strict=True), 1):
        assert entry.startswith(f"[{number}] {source['title']}\n"), entry
        assert f"[打开来源](<{source['url']}>)" in entry, entry
        marker = f"[{number}](#source-{source['id']})"
        actual = [line.partition("：")[0] for line in entry.splitlines() if line.startswith("- ")]
        assert actual == positions[marker], entry


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        check_example(Path(directory))
        check_export(Path(directory))
    print(
        "引用阅读清单验证通过：6 处引用合并为 4 条，终端、导出文件与示例一致。"
        "能源报告的 20 处引用位置和 3 个来源链接均已核对。"
    )


if __name__ == "__main__":
    main()
