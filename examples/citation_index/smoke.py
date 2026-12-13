"""用手写报告和 report-export 生成的报告验证离线引用阅读清单。"""

import json
import re
import subprocess
import tempfile
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parent


def cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["deep-research", *args],
        check=False,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    return result


def check_example(directory: Path) -> None:
    report, project = EXAMPLE / "report.md", EXAMPLE / "run.json"
    original = report.read_bytes(), project.read_bytes()
    args = ("citations", report, "--project", project)
    index = cli(*args).stdout
    output = directory / "清单.md"
    cli(*args, "--out", output)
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

    titles = [heading.partition(" ")[2] for heading, _ in expected[:3]]
    for form, suffix in (("bibtex", "bib"), ("ris", "ris")):
        output = directory / f"citations.{suffix}"
        result = cli(*args, "--format", form, "--out", output)
        text = output.read_text(encoding="utf-8")
        notices = result.stderr.splitlines()
        assert any("[9]" in line and "跳过" in line for line in notices), notices
        assert any(
            "[3]" in line and "未提供链接、作者、年份" in line for line in notices
        ), notices
        if form == "bibtex":
            assert text.count("@misc{") == 3, text
            assert re.findall(r"title = \{(.*?)\}", text) == titles, text
            assert re.findall(r"author = \{(.*?)\}", text) == ["社区图书馆", "资料组 and 服务组"]
            assert text.count("year = {2025}") == 2, text
            assert "url =" not in text.split("\n\n")[2], text
        else:
            assert text.count("ER  -") == 3, text
            assert re.findall(r"(?m)^TI  - (.*)$", text) == titles, text
            assert re.findall(r"(?m)^AU  - (.*)$", text) == ["社区图书馆", "资料组", "服务组"]
            assert text.count("PY  - 2025") == 2, text
            assert "UR  -" not in text.split("\n\n")[2], text
    assert (report.read_bytes(), project.read_bytes()) == original


def check_export(directory: Path) -> None:
    project = directory / "renewables-run.json"
    project.write_bytes((EXAMPLE.parent / project.name).read_bytes())
    report = directory / "能源报告.md"
    cli("report-export", project, "--out", report)
    markdown, saved = report.read_bytes(), project.read_bytes()
    index = cli("citations", report).stdout
    with_project = cli("citations", report, "--project", project).stdout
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
        "BibTeX 和 RIS 各导出 3 条，均提示跳过 [9]。"
        "能源报告的 20 处引用位置和 3 个来源链接均已核对。"
    )


if __name__ == "__main__":
    main()
