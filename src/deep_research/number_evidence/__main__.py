"""从已保存的研究项目生成离线数字证据表。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import generate_table


class _ChineseArgumentParser(argparse.ArgumentParser):
    def format_usage(self) -> str:
        return super().format_usage().replace("usage:", "用法：")

    def format_help(self) -> str:
        help_text = super().format_help()
        return (
            help_text.replace("usage:", "用法：")
            .replace("positional arguments:", "位置参数：")
            .replace("optional arguments:", "选项：")
            .replace("options:", "选项：")
            .replace("show this help message and exit", "显示此帮助信息并退出")
        )


def main(argv: list[str] | None = None) -> int:
    parser = _ChineseArgumentParser(
        prog="python -m deep_research.number_evidence",
        description="从已有研究项目提取带单位的数字、原句和出处，生成离线核对表。",
    )
    parser.add_argument("--run", type=Path, required=True, help="已有研究项目 JSON 文件")
    parser.add_argument("--out", type=Path, required=True, help="离线 HTML 表格的保存路径")
    parser.add_argument(
        "--csv-out", type=Path, help="提取记录 CSV 的保存路径（可选）"
    )
    args = parser.parse_args(argv)

    try:
        row_count = generate_table(args.run, args.out, args.csv_out)
    except (OSError, TypeError, ValueError) as error:
        print(f"错误：{error}", file=sys.stderr)
        return 2

    print(f"已生成离线数字摘录表：{args.out}（{row_count} 条）")
    if args.csv_out:
        print(f"已导出数字摘录 CSV：{args.csv_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
