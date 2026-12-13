"""Run the offline citations CLI and compare terminal and Markdown output."""

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def citations(*extra: str) -> str:
    return subprocess.check_output(
        [
            sys.executable,
            "-m",
            "deep_research",
            "citations",
            "examples/citation_index/report.md",
            "--project",
            "examples/citation_index/run.json",
            *extra,
        ],
        cwd=ROOT,
        encoding="utf-8",
    )


def main() -> None:
    index = citations()
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "清单.md"
        citations("--out", str(output))
        assert output.read_text(encoding="utf-8") == index
    assert Path(__file__).with_name("reading-list.md").read_text(encoding="utf-8") == index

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
    print("引用阅读清单验证通过：6 处引用合并为 4 条，终端、导出文件与示例一致。")


if __name__ == "__main__":
    main()
