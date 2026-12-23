"""Command-line entry point for source-linked research briefings."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
import webbrowser
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlunsplit

from .action_items import (
    add_action_item,
    build_action_plan,
    edit_action_item,
    filter_action_items,
    load_action_plan,
    update_action_status,
)
from .action_items import (
    export_markdown as export_actions_markdown,
)
from .bibliography_export import export_run, preview_run
from .briefing import render_briefing
from .claim_comparison import (
    build_comparison,
    edit_comparison,
    export_markdown,
    load_comparison,
    resolve_passage,
    save_comparison,
)
from .claim_matrix import (
    add_claim,
    claim_matrix_path,
    compare_run,
    edit_claim,
    link_evidence,
    render_html,
    render_markdown,
    render_saved_claim_matrix,
)
from .decision_board import build_board
from .feed_inbox import (
    add_subscription,
    load_inbox,
    remove_subscription,
    save_inbox,
    select_entries,
    update_inbox,
)
from .followup import Answer, load_followup_session, load_followup_transcript, render_answer
from .local_import import discover_files, import_folder
from .project_search import search_projects
from .reading_list import (
    STATUSES,
    list_sources,
    select_sources,
    update_status,
)
from .reading_list import (
    add_source as add_reading_source,
)
from .reading_list import (
    export_markdown as export_reading_list_markdown,
)
from .reading_list import (
    next_source as next_reading_source,
)
from .reading_list import (
    reorder as reorder_reading_source,
)
from .reading_list import (
    update_note as update_reading_note,
)
from .reading_list import (
    update_priority as update_reading_priority,
)
from .reading_list import (
    update_theme as update_reading_theme,
)
from .report_catalog import format_report_catalog, list_reports
from .report_comparison import compare_report_texts, compare_reports, format_comparison_markdown
from .report_matrix import generate_report_matrix
from .report_outline import generate_outline, load_outline, render_outline_markdown, save_outline
from .resume_session import (
    create_session,
    load_session,
    next_question,
    record_result,
    reset_question,
    save_session,
    session_summary,
    set_question_status,
)
from .retrieval import fetch_source, search_wikipedia
from .run_comparison import compare_runs, format_run_comparison_markdown
from .saved_runs import load_saved_run
from .source_comparison import (
    compare_selected_sources,
)
from .source_comparison import (
    render_markdown as render_source_comparison,
)
from .source_search import open_saved_match, resolve_run_paths, search_saved_runs
from .source_search.search import render_json as render_search_json
from .source_search.search import render_markdown as render_search_markdown
from .source_snapshots import (
    add_web_source,
    export_snapshot,
    list_snapshots,
    open_snapshot,
    save_snapshot,
)
from .synthesis import configured, synthesize
from .topic_updates import (
    compare_sources,
    create_topic,
    list_topics,
    load_topic,
    normalize_source_url,
    update_topic,
)

_READING_STATUS_CHOICES = (*STATUSES, "待读")


class _ChineseArgumentParser(argparse.ArgumentParser):
    def format_usage(self) -> str:
        return super().format_usage().replace("usage:", "用法：")

    def format_help(self) -> str:
        help_text = super().format_help()
        return (
            help_text.replace("usage:", "用法：")
            .replace("positional arguments:", "位置参数：")
            .replace("options:", "选项：")
            .replace("show this help message and exit", "显示此帮助信息并退出")
        )

    def error(self, message: str) -> None:
        if message.startswith("the following arguments are required: "):
            required = message.partition(": ")[2]
            for action_name in (
                "feed_action",
                "topic_action",
                "bibliography_action",
                "outline_action",
                "questions_action",
                "reading_list_action",
                "source_matrix_action",
                "claim_matrix_action",
                "snapshot_action",
                "actions_action",
                "local_pdf_action",
            ):
                required = required.replace(action_name, "子命令")
            localized = f"缺少必需参数：{required}"
        elif message.startswith("unrecognized arguments: "):
            localized = f"无法识别参数：{message.partition(': ')[2]}"
        elif message.startswith("argument "):
            argument, _, detail = message.removeprefix("argument ").partition(": ")
            argument = {
                "feed_action": "子命令",
                "topic_action": "子命令",
                "bibliography_action": "子命令",
                "outline_action": "子命令",
                "questions_action": "子命令",
                "reading_list_action": "子命令",
                "source_matrix_action": "子命令",
                "claim_matrix_action": "子命令",
                "snapshot_action": "子命令",
                "actions_action": "子命令",
                "local_pdf_action": "子命令",
            }.get(argument, argument)
            if detail.startswith("invalid choice: "):
                localized = f"参数 {argument} 的取值无效，请使用 --help 查看可用选项"
            elif detail == "expected one argument":
                localized = f"参数 {argument} 缺少取值"
            else:
                localized = f"参数 {argument} 无效，请使用 --help 查看用法"
        else:
            localized = "命令参数无效，请使用 --help 查看用法"
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}：{localized}\n")


def _parser() -> argparse.ArgumentParser:
    parser = _ChineseArgumentParser(prog="deep-research", description="检索资料并撰写带来源引用的研究简报。")
    commands = parser.add_subparsers(dest="command", required=True)
    research = commands.add_parser("research", help="从来源链接或维基百科研究问题")
    research.add_argument("topic", help="研究问题或主题")
    research.add_argument("--source", action="append", default=[], metavar="URL", help="来源链接（可重复指定）；省略时搜索维基百科")
    research.add_argument("--out", default="briefing.md", help="简报输出路径（默认：briefing.md）")
    research.add_argument("--format", choices=("markdown", "html"), help="输出格式（默认根据 --out 扩展名推断）")
    research.add_argument("--bundle", help="来源集合 JSON 路径（默认：<out>.sources.json）")
    research.add_argument("--snapshot", action="store_true", help="将来源正文另存为本地 Markdown 快照")

    resume = commands.add_parser(
        "resume",
        help="继续或重做已保存研究项目中的问题",
        description="继续未完成的问题，或创建可暂停后继续的研究项目。",
        epilog=(
            "创建项目：deep-research resume create --project 项目.json --topic 主题 --question 子问题 "
            "[--question 子问题 ...]\n"
            "继续项目：deep-research resume 项目.json [--limit 数量] [--question 问题ID] [--source URL]"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    resume.add_argument("target", nargs="?", help="研究项目 JSON 文件；使用 create 创建新项目")
    resume.add_argument("--project", type=Path, help="研究项目 JSON 保存路径")
    resume.add_argument("--topic", help="创建项目时的总研究主题")
    resume.add_argument("--question", action="append", default=[], metavar="子问题或ID", help="创建时添加子问题；继续时填写要重新执行的问题 ID，可重复指定")
    resume.add_argument("--limit", type=int, help="本次最多处理的问题数")
    resume.add_argument("--source", action="append", default=[], metavar="URL", help="本次使用的来源链接，可重复指定；省略时复用项目来源或搜索问题")

    actions = commands.add_parser(
        "actions",
        aliases=["action-items"],
        help="从研究结论整理带来源的行动清单",
        description="在研究项目中创建、编辑、筛选和导出带来源引用的行动项。",
    )
    action_commands = actions.add_subparsers(dest="actions_action", required=True)
    actions_add = action_commands.add_parser("add", help="从结论或已保存笔记创建行动项")
    actions_add.add_argument("run", type=Path, help="研究项目 JSON 文件")
    actions_add.add_argument("title", help="下一步行动标题")
    conclusion_source = actions_add.add_mutually_exclusive_group()
    conclusion_source.add_argument("--conclusion", help="对应的研究结论")
    conclusion_source.add_argument("--from-note", metavar="NOTE_ID", help="引用已保存笔记（如 note-1），并继承其来源")
    actions_add.add_argument("--description", help="行动说明或具体下一步")
    actions_add.add_argument("--source", action="append", default=[], metavar="SOURCE_ID", help="来源 ID，可重复指定；使用 --from-note 时可追加来源")
    actions_add.add_argument("--priority", choices=("低", "中", "高"), default="中", help="优先级（默认：中）")
    actions_add.add_argument("--assignee", default="", help="负责人")
    actions_add.add_argument("--due-date", default="", metavar="YYYY-MM-DD", help="截止日期")

    actions_list = action_commands.add_parser("list", help="列出行动项，可按状态和优先级筛选")
    actions_list.add_argument("run", type=Path, help="研究项目 JSON 文件")
    actions_list.add_argument("--status", choices=("待办", "进行中", "已完成"), help="仅显示此状态")
    actions_list.add_argument("--priority", choices=("低", "中", "高"), help="仅显示此优先级")

    actions_edit = action_commands.add_parser("edit", help="编辑行动项内容、负责人或来源")
    actions_edit.add_argument("run", type=Path, help="研究项目 JSON 文件")
    actions_edit.add_argument("id", help="行动项 ID")
    actions_edit.add_argument("--title", help="替换行动标题")
    actions_edit.add_argument("--conclusion", help="替换对应结论")
    actions_edit.add_argument("--description", help="替换行动说明")
    actions_edit.add_argument("--priority", choices=("低", "中", "高"), help="更新优先级")
    actions_edit.add_argument("--assignee", help="更新负责人")
    actions_edit.add_argument("--due-date", metavar="YYYY-MM-DD", help="更新截止日期；空字符串可清除")
    actions_edit.add_argument("--source", action="append", dest="sources", metavar="SOURCE_ID", help="替换来源 ID 列表，可重复指定")

    actions_status = action_commands.add_parser("status", help="更新行动项状态")
    actions_status.add_argument("run", type=Path, help="研究项目 JSON 文件")
    actions_status.add_argument("id", help="行动项 ID")
    actions_status.add_argument("status", choices=("待办", "进行中", "已完成"), help="新的状态")

    actions_done = action_commands.add_parser("done", help="将行动项标记为已完成")
    actions_done.add_argument("run", type=Path, help="研究项目 JSON 文件")
    actions_done.add_argument("id", help="行动项 ID")

    actions_export = action_commands.add_parser("export", help="导出带来源回跳的 Markdown 行动清单")
    actions_export.add_argument("run", type=Path, help="研究项目 JSON 文件")
    actions_export.add_argument("--status", choices=("待办", "进行中", "已完成"), help="仅导出此状态")
    actions_export.add_argument("--priority", choices=("低", "中", "高"), help="仅导出此优先级")
    actions_export.add_argument("--out", type=Path, required=True, help="Markdown 输出路径")

    topic = commands.add_parser("topic", help="创建、查看和更新持续追踪的研究主题")
    topic_actions = topic.add_subparsers(dest="topic_action", required=True)
    topic_create = topic_actions.add_parser("create", help="从已有研究或新检索创建追踪主题")
    topic_create.add_argument("name", help="主题名称")
    topic_create.add_argument("--run", type=Path, help="已有研究运行 JSON 文件")
    topic_create.add_argument("--question", help="追踪问题（默认使用已有研究的问题）")
    topic_create.add_argument("--source", action="append", default=[], metavar="URL", help="来源链接（可重复指定；省略时搜索维基百科）")
    topic_create.add_argument("--since", help="来源日期起点，格式 YYYY-MM-DD")
    topic_create.add_argument("--until", help="来源日期终点，格式 YYYY-MM-DD")
    topic_create.add_argument("--dir", type=Path, default=Path(".deep-research/topics"), help="主题数据目录（默认：.deep-research/topics）")

    topic_list = topic_actions.add_parser("list", help="列出已保存的追踪主题")
    topic_list.add_argument("--dir", type=Path, default=Path(".deep-research/topics"), help="主题数据目录（默认：.deep-research/topics）")

    topic_update = topic_actions.add_parser("update", help="检索主题进展并保存增量简报")
    topic_update.add_argument("id", help="主题 ID，可通过 topic list 查看")
    topic_update.add_argument("--question", help="调整追踪问题")
    topic_update.add_argument("--source", action="append", default=[], metavar="URL", help="本次抓取的来源链接（可重复指定；省略时搜索维基百科）")
    topic_update.add_argument("--since", help="来源日期起点，格式 YYYY-MM-DD")
    topic_update.add_argument("--until", help="来源日期终点，格式 YYYY-MM-DD")
    topic_update.add_argument("--dir", type=Path, default=Path(".deep-research/topics"), help="主题数据目录（默认：.deep-research/topics）")
    topic_update.add_argument("--out", type=Path, help="简报 Markdown 路径（默认保存到主题目录）")
    topic_update.add_argument("--limit", type=int, default=3, help="维基百科最多检索的文章数（默认：3）")

    questions = commands.add_parser(
        "questions",
        aliases=["question-tree"],
        help="将研究主题拆成问题树并追踪证据",
        description="编辑研究问题、关联已有来源，并导出带来源定位信息的 Markdown 研究提纲。",
    )
    question_actions = questions.add_subparsers(
        dest="questions_action", required=True
    )
    questions_create = question_actions.add_parser(
        "create", help="从已保存的研究项目创建问题树"
    )
    questions_create.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    questions_create.add_argument(
        "--out", type=Path, required=True, help="问题树 JSON 输出路径"
    )
    questions_create.add_argument("--topic", help="研究主题（默认使用研究项目的问题）")

    questions_add = question_actions.add_parser("add", help="添加研究问题")
    questions_add.add_argument("tree", type=Path, help="问题树 JSON 文件")
    questions_add.add_argument("text", help="问题文本")
    questions_add.add_argument("--parent", help="父问题 ID；省略时添加为顶层问题")

    questions_edit = question_actions.add_parser("edit", help="编辑问题文本")
    questions_edit.add_argument("tree", type=Path, help="问题树 JSON 文件")
    questions_edit.add_argument("id", help="问题 ID")
    questions_edit.add_argument("--text", required=True, help="替换问题文本")

    questions_move = question_actions.add_parser("move", help="调整问题顺序或父级")
    questions_move.add_argument("tree", type=Path, help="问题树 JSON 文件")
    questions_move.add_argument("id", help="问题 ID")
    questions_move.add_argument("position", type=int, help="同级中的新位置，从 1 开始")
    move_target = questions_move.add_mutually_exclusive_group()
    move_target.add_argument("--parent", help="移动到此父问题下；省略时保留当前父级")
    move_target.add_argument("--root", action="store_true", help="将问题提升为顶层问题")

    questions_link = question_actions.add_parser(
        "link", help="将已有研究来源的证据关联到问题"
    )
    questions_link.add_argument("tree", type=Path, help="问题树 JSON 文件")
    questions_link.add_argument("id", help="问题 ID")
    questions_link.add_argument("source_id", help="研究来源 ID")
    questions_link.add_argument("--summary", required=True, help="该来源与问题相关的证据摘要")
    questions_link.add_argument("--quote", help="来源中的原文摘录，用于核对定位信息")
    questions_link.add_argument(
        "--run", type=Path, help="包含该来源正文的研究运行 JSON 文件；使用 --quote 时必需"
    )

    questions_status = question_actions.add_parser("status", help="更新问题追踪状态")
    questions_status.add_argument("tree", type=Path, help="问题树 JSON 文件")
    questions_status.add_argument("id", help="问题 ID")
    questions_status.add_argument(
        "status",
        choices=("todo", "in_progress", "answered"),
        help="新状态：todo（待查）、in_progress（进行中）或 answered（已回答）",
    )

    questions_show = question_actions.add_parser("show", help="查看问题树和当前研究进度")
    questions_show.add_argument("tree", type=Path, help="问题树 JSON 文件")

    questions_export = question_actions.add_parser("export", help="导出 Markdown 研究提纲")
    questions_export.add_argument("tree", type=Path, help="问题树 JSON 文件")
    questions_export.add_argument("--out", type=Path, required=True, help="Markdown 提纲输出路径")

    feed = commands.add_parser("feed", help="管理研究项目的 RSS 和 Atom 订阅")
    feed_actions = feed.add_subparsers(dest="feed_action", required=True)
    feed_add = feed_actions.add_parser("add", help="向研究项目添加 RSS 或 Atom 订阅")
    feed_add.add_argument("url", help="RSS 或 Atom 订阅地址")
    feed_add.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")
    feed_add.add_argument("--name", help="订阅显示名称（默认首次更新后使用订阅源标题）")

    feed_list = feed_actions.add_parser("list", help="列出项目订阅")
    feed_list.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")

    feed_remove = feed_actions.add_parser("remove", help="移除订阅及其条目缓存")
    feed_remove.add_argument("subscription", help="订阅标识，例如 feed-1")
    feed_remove.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")

    feed_update = feed_actions.add_parser("update", help="手动更新订阅并显示本次新增条目")
    feed_update.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")
    feed_update.add_argument("--subscription", help="仅更新此订阅，例如 feed-1")
    feed_update.add_argument(
        "--keyword", action="append", default=[], help="按标题或摘要匹配任一关键词筛选，可重复指定"
    )

    feed_entries = feed_actions.add_parser("entries", help="查看已保存的订阅条目")
    feed_entries.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")
    feed_entries.add_argument("--subscription", help="仅查看此订阅，例如 feed-1")
    feed_entries.add_argument(
        "--keyword", action="append", default=[], help="按标题或摘要匹配任一关键词筛选，可重复指定"
    )
    feed_entries.add_argument("--new", action="store_true", help="仅查看最近一次更新新增的条目")

    feed_import = feed_actions.add_parser("import", help="抓取选中条目正文并加入研究项目来源")
    feed_import.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")
    feed_import.add_argument("--subscription", help="仅从此订阅选择条目，例如 feed-1")
    feed_import.add_argument("--entry", action="append", default=[], help="条目标识，可重复指定")
    feed_import.add_argument(
        "--keyword", action="append", default=[], help="选择标题或摘要匹配关键词的条目，可重复指定"
    )
    feed_import.add_argument("--new", action="store_true", help="仅选择最近一次更新新增的条目")
    feed_import.add_argument("--snapshot", action="store_true", help="为导入来源保存本地 Markdown 快照")

    snapshot = commands.add_parser(
        "snapshot", help="保存、查看和导出研究来源的本地网页快照"
    )
    snapshot_actions = snapshot.add_subparsers(dest="snapshot_action", required=True)
    snapshot_add = snapshot_actions.add_parser("add", help="抓取网页并添加来源和快照")
    snapshot_add.add_argument("url", help="公开网页地址")
    snapshot_add.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")

    snapshot_list = snapshot_actions.add_parser("list", help="列出研究项目中的本地快照")
    snapshot_list.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")

    snapshot_open = snapshot_actions.add_parser("open", help="在终端查看本地快照正文")
    snapshot_open.add_argument("source_id", help="研究来源 ID")
    snapshot_open.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")

    snapshot_export = snapshot_actions.add_parser("export", help="将单份快照导出为 Markdown")
    snapshot_export.add_argument("source_id", help="研究来源 ID")
    snapshot_export.add_argument("--run", type=Path, required=True, help="研究项目 JSON 文件")
    snapshot_export.add_argument("--out", type=Path, required=True, help="Markdown 阅读稿输出路径")

    reading_list = commands.add_parser(
        "reading-list",
        aliases=["阅读清单"],
        help="按主题和优先级整理研究来源并导出阅读清单",
        description="从已保存的研究项目挑选待读来源，记录主题、优先级和个人备注，并导出可打印的 Markdown 清单。",
    )
    reading_list_actions = reading_list.add_subparsers(
        dest="reading_list_action", required=True
    )
    reading_list_sources = reading_list_actions.add_parser(
        "sources", aliases=["来源"], help="列出研究项目中的全部来源及其 ID"
    )
    reading_list_sources.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")

    reading_list_list = reading_list_actions.add_parser(
        "list", aliases=["列表"], help="列出项目来源，可按阅读状态筛选"
    )
    reading_list_list.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_list.add_argument(
        "--status", choices=_READING_STATUS_CHOICES, help="仅显示此状态的来源（可选：未读、阅读中、已读）"
    )
    reading_list_add = reading_list_actions.add_parser(
        "add", aliases=["加入"], help="将研究项目中的来源加入阅读清单"
    )
    reading_list_add.add_argument("source_id", help="研究项目中的来源 ID")
    reading_list_add.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_add.add_argument("--topic", help="来源主题，用于整理阅读清单")
    reading_list_add.add_argument(
        "--priority", choices=("高", "中", "低"), help="阅读优先级"
    )
    reading_list_add.add_argument("--note", help="个人阅读备注")

    reading_list_select = reading_list_actions.add_parser(
        "select", aliases=["筛选"], help="按来源 ID 或主题挑选待读来源"
    )
    reading_list_select.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_select.add_argument(
        "--source", action="append", default=[], metavar="来源ID", help="选择指定来源，可重复指定"
    )
    reading_list_select.add_argument("--topic", help="选择包含此主题的来源")

    reading_list_theme = reading_list_actions.add_parser(
        "theme", aliases=["主题"], help="设置来源的阅读主题"
    )
    reading_list_theme.add_argument("source_id", help="研究项目中的来源 ID")
    reading_list_theme.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_theme.add_argument("--topic", required=True, help="来源主题")

    reading_list_priority = reading_list_actions.add_parser(
        "priority", aliases=["优先级"], help="设置来源的阅读优先级"
    )
    reading_list_priority.add_argument("source_id", help="研究项目中的来源 ID")
    reading_list_priority.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_priority.add_argument(
        "--priority", choices=("高", "中", "低"), required=True, help="阅读优先级"
    )

    reading_list_export = reading_list_actions.add_parser(
        "export", aliases=["导出"], help="将已选来源导出为可打印的 Markdown 阅读清单"
    )
    reading_list_export.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_export.add_argument("--out", type=Path, required=True, help="Markdown 清单输出路径")
    reading_list_export.add_argument(
        "--source", action="append", default=[], metavar="来源ID", help="仅导出指定来源，可重复指定"
    )
    reading_list_export.add_argument(
        "--topic", action="append", default=[], metavar="主题", help="按主题筛选，可重复指定"
    )
    reading_list_export.add_argument(
        "--priority", action="append", default=[], choices=("高", "中", "低"), help="按优先级筛选，可重复指定"
    )
    reading_list_export.add_argument(
        "--group-by", choices=("topic", "priority"), default="topic", help="按主题或优先级分组"
    )

    reading_list_set = reading_list_actions.add_parser(
        "set", aliases=["状态"], help="更新一个来源的阅读状态"
    )
    reading_list_set.add_argument("source_id", help="研究项目中的来源 ID")
    reading_list_set.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_set.add_argument(
        "--status", choices=_READING_STATUS_CHOICES, required=True, help="新的阅读状态：未读、阅读中或已读"
    )
    reading_list_set.add_argument("--note", help="同时更新一句阅读备注")

    reading_list_note = reading_list_actions.add_parser(
        "note", aliases=["备注"], help="更新一个来源的一句阅读备注"
    )
    reading_list_note.add_argument("source_id", help="研究项目中的来源 ID")
    reading_list_note.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_note.add_argument("--note", required=True, help="一句阅读备注，留空可清除")

    reading_list_reorder = reading_list_actions.add_parser(
        "reorder", aliases=["move", "排序"], help="调整来源在待读顺序中的位置"
    )
    reading_list_reorder.add_argument("source_id", help="研究项目中的来源 ID")
    reading_list_reorder.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")
    reading_list_reorder.add_argument("--position", type=int, required=True, help="新位置，从 1 开始")

    reading_list_next = reading_list_actions.add_parser(
        "next", aliases=["下一篇"], help="显示下一篇未读来源及其快照或链接"
    )
    reading_list_next.add_argument("--run", type=Path, required=True, help="已保存的研究项目 JSON 文件")

    source_bundle = commands.add_parser(
        "source-bundle",
        help="将研究项目来源打包为可离线阅读的资料包",
        description="按阅读清单顺序导出来源目录、引用信息和可离线阅读的来源正文。",
    )
    source_bundle.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    source_bundle.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="来源ID",
        help="指定要打包的来源 ID，可重复指定；省略时使用已选来源",
    )
    source_bundle.add_argument(
        "--out", type=Path, required=True, help="资料包 ZIP 输出路径"
    )

    reading_brief = commands.add_parser(
        "reading-brief",
        help="按主题整理已保存研究项目的阅读简报",
        description="从本地研究项目生成 Markdown 阅读简报，列出每个来源的标题、摘要和原始链接。",
    )
    reading_brief.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    reading_brief.add_argument(
        "--topic",
        action="append",
        default=[],
        metavar="主题",
        help="仅包含指定主题，可重复指定；主题名称不区分大小写",
    )
    reading_brief.add_argument(
        "--out", type=Path, help="Markdown 输出路径（默认：<项目名>.reading-brief.md）"
    )

    compare = commands.add_parser(
        "compare",
        help="比较已保存研究中的来源观点",
        description="根据已保存研究运行 JSON 文件生成带引用的观点矩阵。",
    )
    compare.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    compare.add_argument(
        "--format",
        choices=("markdown", "md", "html"),
        default="markdown",
        help="报告格式（默认：markdown）",
    )
    compare.add_argument(
        "--out", type=Path, help="将报告写入此路径（否则输出到标准输出）"
    )

    source_comparison = commands.add_parser(
        "来源对照",
        aliases=["source-compare"],
        help="按主题并排对照研究来源观点",
        description="选择同一研究项目中的来源，提取相关观点并标出一致结论与分歧。",
    )
    source_comparison.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    source_comparison.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="SOURCE_ID",
        help="要比较的来源 ID，可重复指定；省略时使用项目中的全部来源",
    )
    source_comparison.add_argument(
        "--out", type=Path, help="Markdown 输出路径（省略时显示在终端）"
    )

    source_evidence_matrix = commands.add_parser(
        "source-evidence-matrix",
        aliases=["来源证据矩阵"],
        help="根据研究项目和问题树生成来源证据矩阵",
        description="按研究问题整理已有来源的证据，并导出 Markdown 矩阵。",
    )
    source_evidence_matrix.add_argument("run", type=Path, metavar="RUN", help="研究项目 JSON 文件")
    source_evidence_matrix.add_argument(
        "--questions",
        type=Path,
        metavar="QUESTION_TREE_JSON",
        help="可选的问题树 JSON 文件",
    )
    source_evidence_matrix.add_argument(
        "--out",
        type=Path,
        metavar="MARKDOWN",
        help="Markdown 输出文件（省略时显示在终端）",
    )

    source_matrix = commands.add_parser(
        "source-matrix",
        aliases=["来源矩阵"],
        help="为已有研究来源整理观点、证据和备注对照表",
        description="在研究项目旁保存用户整理的来源观点、证据摘要和备注，并导出 Markdown 或 CSV。",
    )
    source_matrix_actions = source_matrix.add_subparsers(
        dest="source_matrix_action", required=True
    )
    source_matrix_set = source_matrix_actions.add_parser(
        "set", help="编辑一个来源的观点、证据摘要或备注"
    )
    source_matrix_set.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    source_matrix_set.add_argument("source_id", help="研究项目中的来源 ID")
    source_matrix_set.add_argument("--viewpoint", help="该来源表达的观点")
    source_matrix_set.add_argument("--evidence", help="支持观点的证据摘要")
    source_matrix_set.add_argument("--note", help="用户备注")

    source_matrix_export = source_matrix_actions.add_parser(
        "export", help="查看或导出研究项目的来源对照表"
    )
    source_matrix_export.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    source_matrix_export.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="SOURCE_ID",
        help="仅包含此来源 ID，可重复指定（默认包含全部来源）",
    )
    source_matrix_export.add_argument(
        "--viewpoint",
        metavar="TEXT",
        help="仅包含观点中含有此文本的条目（不区分大小写）",
    )
    source_matrix_export.add_argument(
        "--format",
        choices=("markdown", "md", "csv"),
        default="markdown",
        help="对照表格式（默认：markdown）",
    )
    source_matrix_export.add_argument(
        "--out", type=Path, help="输出路径（省略时显示在终端）"
    )

    claim_matrix = commands.add_parser(
        "claim-matrix",
        aliases=["主张矩阵"],
        help="管理研究主张并生成来源证据对照表",
        description="将研究结论拆成主张，关联支持或反对它的研究来源，并导出 Markdown 对照表。",
    )
    claim_matrix_actions = claim_matrix.add_subparsers(
        dest="claim_matrix_action", required=True
    )
    claim_matrix_add = claim_matrix_actions.add_parser("add", help="新增一条研究主张")
    claim_matrix_add.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    claim_matrix_add.add_argument("text", help="主张内容；含空格时请用引号括起")

    claim_matrix_edit = claim_matrix_actions.add_parser("edit", help="编辑一条研究主张")
    claim_matrix_edit.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    claim_matrix_edit.add_argument("claim_id", help="主张 ID，例如 C01")
    claim_matrix_edit.add_argument("text", help="新的主张内容；含空格时请用引号括起")

    claim_matrix_link = claim_matrix_actions.add_parser(
        "link", help="将已有来源关联到主张，并标明证据方向"
    )
    claim_matrix_link.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    claim_matrix_link.add_argument("claim_id", help="主张 ID，例如 C01")
    claim_matrix_link.add_argument("source_id", help="研究项目中已有的来源 ID")
    claim_matrix_link.add_argument(
        "--direction",
        required=True,
        choices=("支持", "反对"),
        help="该来源对主张的证据方向",
    )

    claim_matrix_show = claim_matrix_actions.add_parser(
        "show", help="在终端查看主张与来源对照表"
    )
    claim_matrix_show.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")

    claim_matrix_export = claim_matrix_actions.add_parser(
        "export", help="生成 Markdown 主张证据对照表"
    )
    claim_matrix_export.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    claim_matrix_export.add_argument(
        "--out", type=Path, help="Markdown 输出路径（省略时显示在终端）"
    )

    source_timeline = commands.add_parser(
        "source-timeline",
        aliases=["来源时间线"],
        help="按事件日期整理已有研究来源并导出 Markdown 时间线",
    )
    source_timeline_actions = source_timeline.add_subparsers(
        dest="source_timeline_action", required=True
    )
    source_timeline_set = source_timeline_actions.add_parser(
        "set", help="设置或修改一个来源的事件日期和说明"
    )
    source_timeline_set.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    source_timeline_set.add_argument("source_id", help="研究项目中的来源 ID")
    source_timeline_set.add_argument(
        "--date", help="事件日期，格式 YYYY、YYYY-MM 或 YYYY-MM-DD"
    )
    source_timeline_set.add_argument("--note", help="简短事件说明")

    source_timeline_show = source_timeline_actions.add_parser(
        "show", help="查看或导出按日期排序的来源时间线"
    )
    source_timeline_show.add_argument(
        "run", type=Path, help="已保存的研究项目 JSON 文件"
    )
    source_timeline_show.add_argument(
        "--out", type=Path, help="Markdown 输出路径（省略时显示在终端）"
    )

    source_timeline_open = source_timeline_actions.add_parser(
        "open", help="打开来源原链接或查看已保存的来源快照"
    )
    source_timeline_open.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    source_timeline_open.add_argument("source_id", help="研究项目中的来源 ID")
    source_timeline_open.add_argument(
        "--snapshot", action="store_true", help="查看保存的网页文本快照"
    )

    bibliography = commands.add_parser(
        "bibliography",
        help="预览研究来源并导出参考文献清单",
        description="从研究项目中收集的来源生成参考文献，并提示缺失的题录信息。",
    )
    bibliography_actions = bibliography.add_subparsers(dest="bibliography_action", required=True)
    preview = bibliography_actions.add_parser(
        "preview", help="查看来源元数据并核对缺失字段"
    )
    preview.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    preview.add_argument("--overrides", type=Path, help="按来源 ID 设置元数据覆盖值的 JSON 文件")

    literature = commands.add_parser(
        "literature",
        aliases=["literature-review"],
        help="导入 BibTeX 文献并生成可核对的综述",
        description="只分析摘要和用户明确指定的本地文本附件；附件完整性未核实。",
    )
    literature_actions = literature.add_subparsers(
        dest="literature_action", required=True
    )
    literature_preview = literature_actions.add_parser(
        "preview", help="预览文献题录、可读内容和缺失资料"
    )
    literature_preview.add_argument("bibtex", type=Path, help="BibTeX 文件路径")
    literature_preview.add_argument(
        "--attachment",
        action="append",
        default=[],
        metavar="KEY=PATH",
        help="指定某条文献的本地文本附件，可重复指定",
    )

    literature_create = literature_actions.add_parser(
        "create", help="围绕研究问题生成综述并导出选中文献"
    )
    literature_create.add_argument("bibtex", type=Path, help="BibTeX 文件路径")
    literature_create.add_argument(
        "--question", required=True, help="明确的研究问题"
    )
    literature_create.add_argument(
        "--attachment",
        action="append",
        default=[],
        metavar="KEY=PATH",
        help="指定某条文献的本地文本附件，可重复指定",
    )
    literature_create.add_argument(
        "--out",
        type=Path,
        default=Path("literature-review.md"),
        help="综述 Markdown 路径（默认输出到 literature-review.md）",
    )
    literature_create.add_argument(
        "--bibtex-out",
        type=Path,
        help="选中文献 BibTeX 路径（默认输出到 <out 名称>.selected.bib）",
    )
    literature_create.add_argument(
        "--select",
        action="append",
        default=[],
        metavar="KEY",
        help="指定要导出的文献引文键，可重复指定，省略时导出综述引用的文献",
    )

    export = bibliography_actions.add_parser("export", help="导出来源参考文献")
    export.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    export.add_argument(
        "--format",
        choices=("bibtex", "ris", "markdown"),
        required=True,
        help="参考文献格式：bibtex、ris 或 markdown",
    )
    export.add_argument("--out", type=Path, help="输出文件路径（省略时打印到终端）")
    export.add_argument("--overrides", type=Path, help="按来源 ID 设置元数据覆盖值的 JSON 文件")

    decision = commands.add_parser(
        "decision",
        help="根据已保存研究创建可编辑决策看板",
        description="创建包含加权标准和研究证据链接的本地评分表。",
    )
    decision.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    decision.add_argument(
        "--criteria", type=Path, required=True, help="决策标准 JSON 文件"
    )
    decision.add_argument(
        "--out",
        type=Path,
        default=Path("decision-board.html"),
        help="HTML 看板路径（默认：decision-board.html）",
    )
    decision.add_argument(
        "--edits", type=Path, help="用于恢复先前下载的决策编辑 JSON 文件"
    )

    matrix = commands.add_parser(
        "decision-matrix",
        help="根据带引用的已保存研究证据对比命名选项",
    )
    matrix_actions = matrix.add_subparsers(dest="decision_matrix_action", required=True)
    matrix_create = matrix_actions.add_parser(
        "create", help="根据已保存研究创建可编辑的引用决策矩阵"
    )
    matrix_create.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    matrix_create.add_argument(
        "--criteria", type=Path, required=True, help="包含标准数组的 JSON 文件"
    )
    matrix_create.add_argument(
        "--option",
        action="append",
        required=True,
        metavar="NAME",
        help="要比较的选项（每个选项重复指定）",
    )
    matrix_create.add_argument(
        "--matrix", type=Path, help="可编辑矩阵 JSON 路径（默认与研究文件放在一起）"
    )
    matrix_create.add_argument(
        "--markdown", type=Path, help="Markdown 表格路径（默认与矩阵 JSON 放在一起）"
    )
    matrix_create.add_argument(
        "--html", type=Path, help="HTML 视图路径（默认与矩阵 JSON 放在一起）"
    )

    matrix_render = matrix_actions.add_parser(
        "render", help="将已编辑的矩阵 JSON 文件渲染为 Markdown 和 HTML"
    )
    matrix_render.add_argument("matrix", type=Path, help="可编辑矩阵 JSON 文件")
    matrix_render.add_argument(
        "--markdown", type=Path, help="Markdown 输出路径（默认与矩阵 JSON 放在一起）"
    )
    matrix_render.add_argument(
        "--html", type=Path, help="HTML 输出路径（默认与矩阵 JSON 放在一起）"
    )

    options_compare = commands.add_parser(
        "compare-options",
        help="抓取指定候选资料并生成带原文引用的可编辑选型表",
        description="只比较输入文件中指定的候选资料；调用配置的模型服务核对事实。",
    )
    options_compare.add_argument("input", type=Path, help="候选方案、网址和比较项 JSON 文件")
    options_compare.add_argument("--out", type=Path, required=True, help="可编辑决策 JSON 输出路径")

    decision_export = commands.add_parser(
        "export-decision", help="将已编辑的选型决策文件导出为 Markdown 报告"
    )
    decision_export.add_argument("decision", type=Path, help="已核对事实并填写评分和权重的 JSON 文件")
    decision_export.add_argument("--out", type=Path, required=True, help="Markdown 决策报告输出路径")

    timeline = commands.add_parser(
        "timeline",
        help="从已保存研究提取事件时间线并导出",
        description=(
            "从已保存研究的来源中提取事件，创建可编辑的审阅 JSON。修改后可再次运行此命令，导出 Markdown、CSV 或 HTML。"
        ),
    )
    timeline.add_argument(
        "run_path",
        nargs="?",
        type=Path,
        help="已有研究运行 JSON 文件或研究任务 ID；重新导出审阅文件时可省略",
    )
    timeline.add_argument(
        "--runs-dir",
        type=Path,
        default=Path("runs"),
        help="按研究任务 ID 查找 JSON 文件的目录（默认：runs）",
    )
    timeline.add_argument(
        "--review",
        dest="review_path",
        type=Path,
        required=True,
        help="要创建或继续编辑的时间线 JSON 文件",
    )
    timeline.add_argument(
        "--model",
        help="提取事件所用的模型名称（默认使用已配置的模型）",
    )
    timeline.add_argument(
        "--offline",
        action="store_true",
        help="仅从来源句子中本地提取带日期的事件，不调用模型接口",
    )
    timeline.add_argument(
        "--out",
        "--output",
        dest="output_path",
        type=Path,
        help="将审阅后的时间线导出到此文件；默认根据扩展名选择格式",
    )
    timeline.add_argument(
        "--format",
        choices=("markdown", "csv", "html"),
        help="导出格式；省略时根据 --out 扩展名推断",
    )

    research_timeline = commands.add_parser(
        "research-timeline",
        help="查看研究项目的活动时间线并导出 Markdown",
        description="按时间查看项目中的来源添加、笔记保存和报告生成记录。",
    )
    research_timeline.add_argument("project", type=Path, help="研究项目 JSON 文件")
    research_timeline.add_argument(
        "--from",
        dest="from_date",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="仅显示此日期（含）之后的记录",
    )
    research_timeline.add_argument(
        "--to",
        dest="to_date",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="仅显示此日期（含）之前的记录",
    )
    research_timeline.add_argument(
        "--out", type=Path, help="将 Markdown 时间线导出到此文件；省略时输出到终端"
    )

    ask = commands.add_parser(
        "ask",
        help="仅根据已保存研究中的来源回答后续问题",
        description=(
            "根据已保存的来源文本作答，不会重新检索。省略 --question 可进入交互模式。"
        ),
    )
    ask.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    ask.add_argument("--question", help="要回答的问题（交互模式下可省略）")
    ask.add_argument("--resume", type=Path, help="继续查看此研究运行对应的 Markdown 对话记录")
    ask.add_argument("--export", type=Path, help="将 Markdown 对话记录写入此路径")

    local_import = commands.add_parser(
        "import", help="将本地文档导入已保存的研究来源"
    )
    local_import.add_argument("path", help="包含本地文档的文件夹")
    local_import.add_argument("--name", required=True, help="研究项目名称")
    local_import.add_argument(
        "--recursive", action="store_true", help="同时查找子文件夹中的受支持文件"
    )
    local_import.add_argument(
        "--output", type=Path, help="研究项目 JSON 保存路径（默认：<name>.json）"
    )

    number_evidence = commands.add_parser(
        "number-evidence", help="从已保存研究来源生成数字摘录核对表"
    )
    number_evidence.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    number_evidence.add_argument(
        "--out", type=Path, required=True, help="离线交互表 HTML 输出路径"
    )
    number_evidence.add_argument(
        "--csv-out", type=Path, help="提取记录 CSV 输出路径（可选）"
    )

    search = commands.add_parser(
        "search",
        help="离线搜索研究报告和已保存的来源原文",
        description="在本地研究项目中查找词句，不联网、不调用模型。",
        epilog="查看全文时，保持搜索词、项目和筛选条件不变，追加 --show 编号。",
    )
    search.add_argument("query", nargs="?", metavar="搜索词", help="要查找的词句")
    run_selection = search.add_mutually_exclusive_group()
    run_selection.add_argument(
        "--project", metavar="项目", help="只搜索指定项目的报告和来源，填写 JSON 路径或项目 ID"
    )
    run_selection.add_argument("--run", metavar="项目", help="按原有方式搜索指定研究的来源，填写 JSON 路径或 ID")
    run_selection.add_argument(
        "--all-runs", action="store_true", help="按原有方式搜索项目目录中的所有来源"
    )
    search.add_argument(
        "--runs-dir",
        type=Path,
        metavar="目录",
        default=Path("runs"),
        help="研究项目目录（默认：runs），也用于查找项目 ID",
    )
    search.add_argument(
        "--type",
        dest="search_type",
        choices=("all", "report", "source"),
        help="按内容类型筛选：all 为报告和来源，report 仅报告，source 仅来源",
    )
    search.add_argument(
        "--show", type=int, metavar="编号", help="查看指定结果的全文，编号从 1 开始"
    )
    search.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="来源ID",
        help="按来源 ID 筛选，可重复指定（仅原有来源搜索）",
    )
    search.add_argument(
        "--domain",
        action="append",
        default=[],
        metavar="域名",
        help="按域名筛选，可重复指定（仅原有来源搜索）",
    )
    search.add_argument(
        "--limit",
        type=int,
        default=50,
        metavar="条数",
        help="最多显示或导出的排序结果数（默认：50）",
    )
    search.add_argument(
        "--format", choices=("markdown", "json"), default="markdown", help="输出格式"
    )
    search.add_argument("--out", type=Path, metavar="文件", help="导出结果清单（默认：Markdown）")
    search.add_argument(
        "--open", metavar="引用", help="配合 --run 按引用打开已保存的来源全文"
    )

    local_pdf = commands.add_parser(
        "local-pdf", help="导入本地 PDF、查看页原文并记录引用"
    )
    local_pdf_actions = local_pdf.add_subparsers(
        dest="local_pdf_action", required=True
    )
    local_pdf_import = local_pdf_actions.add_parser(
        "import", help="逐页提取 PDF 文本并加入研究项目"
    )
    local_pdf_import.add_argument("path", type=Path, help="本地 PDF 文件路径")
    local_pdf_import.add_argument(
        "--run", type=Path, required=True, help="研究项目 JSON 文件"
    )

    local_pdf_page = local_pdf_actions.add_parser(
        "page", help="查看本地 PDF 指定物理页的原文"
    )
    local_pdf_page.add_argument("source_id", help="本地 PDF 来源 ID")
    local_pdf_page.add_argument("page", type=int, help="物理页码，从 1 开始")
    local_pdf_page.add_argument(
        "--run", type=Path, required=True, help="研究项目 JSON 文件"
    )

    local_pdf_cite = local_pdf_actions.add_parser(
        "cite", help="将页内原文摘录和研究发现写入项目"
    )
    local_pdf_cite.add_argument("source_id", help="本地 PDF 来源 ID")
    local_pdf_cite.add_argument("--page", type=int, required=True, help="物理页码，从 1 开始")
    local_pdf_cite.add_argument("--quote", required=True, help="必须与该页原文完全一致的摘录")
    local_pdf_cite.add_argument("--finding", required=True, help="关联的研究发现")
    local_pdf_cite.add_argument(
        "--run", type=Path, required=True, help="研究项目 JSON 文件"
    )

    claims = commands.add_parser(
        "claims", help="对照已保存研究中的来源核查一项主张"
    )
    claims.add_argument("saved_run", help="已保存的研究运行 JSON 文件路径")
    claims.add_argument("--claim", help="要与已保存来源进行对照的主张")
    claims.add_argument(
        "--open", metavar="COMPARISON", help="打开已有对照结果以便离线审阅"
    )
    claims.add_argument("--comparison", help="审阅结果 JSON 文件路径")
    claims.add_argument(
        "--label",
        action="append",
        default=[],
        metavar="SOURCE_ID=LABEL",
        help="修正来源标签，可重复指定",
    )
    claims.add_argument(
        "--note",
        action="append",
        default=[],
        metavar="SOURCE_ID=TEXT",
        help="设置来源备注，可重复指定",
    )
    claims.add_argument("--export", metavar="MARKDOWN", help="导出审阅后的 Markdown")

    brief_export = commands.add_parser(
        "brief-export",
        help="将已保存的研究运行转换为带引用的 Markdown 或 HTML 简报",
    )
    brief_export.add_argument("run", type=Path, help="已保存的研究运行 JSON 文件")
    brief_export.add_argument(
        "--format",
        choices=("markdown", "html"),
        default="markdown",
        help="简报格式（默认：markdown）",
    )
    brief_export.add_argument(
        "--output",
        "--out",
        dest="output",
        type=Path,
        help="将简报写入此路径（否则输出到标准输出）",
    )
    brief_export.add_argument(
        "--title", help="简报标题（默认使用已保存的研究问题）"
    )
    brief_export.add_argument(
        "--section",
        action="append",
        choices=("question", "findings", "caveats", "sources"),
        help="要包含的简报栏目，可重复指定（默认包含全部栏目）",
    )
    brief_export.add_argument(
        "--source",
        "--source-id",
        dest="source_ids",
        action="append",
        metavar="ID",
        help="仅包含此已保存来源，可重复指定（默认包含全部来源）",
    )

    report_export = commands.add_parser(
        "report-export",
        help="将研究项目导出为带目录和引用的 Markdown 或 HTML 阅读报告",
        description="从已保存的研究项目整理问题、证据、结论和参考文献，并提示来源元数据缺失项。",
    )
    report_export.add_argument("project", type=Path, help="已保存的研究项目 JSON 文件")
    report_export.add_argument(
        "--format",
        choices=("markdown", "html"),
        default="markdown",
        help="报告格式（默认：markdown）",
    )
    report_export.add_argument(
        "--out", type=Path, help="报告输出路径（默认：<项目名>.report.md 或 .report.html）"
    )
    report_export.add_argument("--title", help="报告标题（默认使用研究问题）")
    report_export.add_argument(
        "--evidence",
        choices=("include", "omit"),
        default="include",
        help="是否包含原始证据摘录（默认：include）",
    )

    report_evidence = commands.add_parser(
        "report-evidence",
        help="离线查看研究项目中的结论、发现和已保存引用证据",
        description=(
            "只读取一个本地研究项目，列出报告中的结论、发现和引用，"
            "或按编号查看已保存的来源标题、链接、位置和原文。"
            "不会联网、调用模型或生成新内容。"
        ),
    )
    report_evidence.add_argument(
        "path", type=Path, metavar="项目", help="已保存的研究项目 JSON 文件"
    )
    report_evidence_selector = report_evidence.add_mutually_exclusive_group()
    report_evidence_selector.add_argument(
        "--citation", type=int, metavar="编号", help="查看指定引用及其已保存证据"
    )
    report_evidence_selector.add_argument(
        "--conclusion", type=int, metavar="编号", help="查看指定结论及关联引用"
    )
    report_evidence_selector.add_argument(
        "--finding", type=int, metavar="编号", help="查看指定发现及关联引用"
    )

    evidence_export = commands.add_parser(
        "evidence-export",
        aliases=["report-evidence-export"],
        help="将已保存报告中的结论、引用和摘录导出为证据清单",
        description=(
            "离线读取单个已保存研究项目，按报告章节和证据状态筛选，"
            "导出 Markdown 或 CSV；不会联网、调用模型或修改项目文件。"
        ),
    )
    evidence_export.add_argument("project", type=Path, metavar="项目", help="已保存的研究项目 JSON 文件")
    evidence_export.add_argument(
        "--format",
        choices=("markdown", "csv"),
        default="markdown",
        help="清单格式（默认：markdown）",
    )
    evidence_export.add_argument(
        "--section",
        choices=("全部", "结论", "发现"),
        default="全部",
        help="仅保留关联到指定报告章节的引用（默认：全部）",
    )
    evidence_export.add_argument(
        "--status",
        choices=("全部", "已保存", "缺失原文"),
        default="全部",
        help="按摘录是否已保存筛选（默认：全部）",
    )
    evidence_export.add_argument(
        "--out", type=Path, help="输出文件路径（默认：<项目名>.evidence.md 或 .evidence.csv）"
    )

    report_search = commands.add_parser(
        "report-search",
        help="离线搜索已保存记录和 Markdown 报告正文",
        description=(
            "在 --dir 指定的本地报告目录中搜索关键词或连续短语，递归扫描子目录中的 JSON/Markdown 文件，"
            "覆盖研究标题、结论、发现、已保存引用原文和 Markdown 正文，"
            "不联网或调用模型。结果仅显示命中片段明确关联的引用。"
            "终端与 Markdown 导出均直接显示来源链接，无关联时明确提示。"
        ),
    )
    report_search.add_argument(
        "keyword", metavar="关键词", help="要搜索的关键词或连续短语（含空格时请加引号）"
    )
    report_search.add_argument(
        "--dir",
        type=Path,
        required=True,
        metavar="报告目录",
        help="要搜索的本地报告目录，递归包含子目录",
    )
    report_search.add_argument(
        "--run",
        metavar="记录ID或报告路径",
        help="只搜索指定记录或 Markdown 文件，填写记录 ID 或报告目录中的 JSON/Markdown 路径",
    )
    report_search.add_argument(
        "--limit",
        type=int,
        metavar="条数",
        help="最多返回的命中条数，必须为正整数（默认：不限制）",
    )
    report_search.add_argument(
        "--context",
        type=int,
        default=1,
        metavar="行数",
        help="Markdown 命中行前后各显示的上下文行数，必须为非负整数（默认：1）",
    )
    report_search.add_argument(
        "--out", type=Path, metavar="Markdown路径", help="将命中清单和来源链接导出为 Markdown"
    )

    report_catalog = commands.add_parser(
        "report-catalog",
        help="按日期、标签和关键词筛选本地研究报告目录",
        description="离线列出指定目录中的研究报告，可按日期范围、标签和关键词筛选。",
    )
    report_catalog.add_argument(
        "directory", type=Path, metavar="报告目录", help="本地研究报告目录"
    )
    report_catalog.add_argument(
        "--from-date",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="仅显示此日期（含）之后的报告",
    )
    report_catalog.add_argument(
        "--to-date",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="仅显示此日期（含）之前的报告",
    )
    report_catalog.add_argument(
        "--tag",
        action="append",
        default=[],
        metavar="标签",
        help="按标签筛选，可重复指定",
    )
    report_catalog.add_argument(
        "--keyword", metavar="关键词", help="按关键词筛选报告"
    )

    report_comparison = commands.add_parser(
        "report-compare",
        aliases=["compare-reports"],
        help="离线比较两份 Markdown 报告或已保存的研究记录",
        description=(
            "离线对照两份报告中可见的内容与来源变化，供人工复核；"
            "展示正文逐行差异，并单独列出仅引用编号变化。"
            "位置参数依次为旧版、新版，不访问网络、不调用模型，也不修改输入报告。"
            "文本变化不代表报告结论已被证实。"
        ),
    )
    report_comparison.add_argument(
        "before_report",
        metavar="旧版报告",
        help="旧版（较早版本）的 Markdown 路径，或 --dir 中的记录 ID 或 JSON 路径",
    )
    report_comparison.add_argument(
        "after_report",
        metavar="新版报告",
        help="新版（较新版本）的 Markdown 路径，或 --dir 中的记录 ID 或 JSON 路径",
    )
    report_comparison.add_argument(
        "--dir",
        type=Path,
        metavar="报告目录",
        help="从本地报告目录中按记录 ID 或 JSON 路径选择两条研究记录",
    )
    report_comparison.add_argument(
        "--output",
        "--out",
        dest="out",
        type=Path,
        metavar="Markdown路径",
        help="Markdown 比较结果输出路径（省略时终端显示全文；--out 为兼容写法）",
    )

    report_matrix = commands.add_parser(
        "report-matrix",
        help="将多份 Markdown 报告汇总为对照表",
        description="读取一份或多份 Markdown 报告，生成便于横向查看的报告矩阵。",
    )
    report_matrix.add_argument(
        "reports",
        nargs="+",
        type=Path,
        metavar="报告.md",
        help="要汇总的 Markdown 报告路径（至少一份）",
    )
    report_matrix.add_argument(
        "--out",
        type=Path,
        required=True,
        metavar="输出.md",
        help="报告矩阵 Markdown 输出路径",
    )

    research_reading_pack = commands.add_parser(
        "research-reading-pack",
        aliases=["reading-pack"],
        help="将多份研究报告整理为一份阅读资料包",
        description="将多份本地研究报告汇总为一份便于连续阅读的 Markdown 资料包。",
    )
    research_reading_pack.add_argument(
        "reports",
        nargs="+",
        type=Path,
        metavar="报告",
        help="要整理的研究报告路径（至少一份；不能重复指定）",
    )
    research_reading_pack.add_argument(
        "--out",
        type=Path,
        required=True,
        metavar="输出.md",
        help="阅读资料包 Markdown 输出路径（不能覆盖输入报告）",
    )

    topic_reader_export = commands.add_parser(
        "topic-reader-export",
        aliases=["导出专题阅读册"],
        help="将多份研究报告导出为离线专题阅读册",
        description=(
            "从多份本地研究报告生成可离线阅读的专题阅读册，"
            "不联网、不调用模型，也不修改输入报告。"
        ),
    )
    topic_reader_export.add_argument(
        "reports",
        nargs="+",
        type=Path,
        metavar="报告",
        help="要整理的本地研究报告路径（至少一份，可用空格分隔多份）",
    )
    topic_reader_export.add_argument(
        "--title", required=True, metavar="专题标题", help="专题阅读册标题"
    )
    topic_reader_export.add_argument(
        "--out",
        type=Path,
        required=True,
        metavar="输出路径",
        help="专题阅读册输出路径（不能覆盖输入报告）",
    )

    research_source_audit = commands.add_parser(
        "research-source-audit",
        aliases=["来源核对"],
        help="离线核对一份或多份研究报告中的来源链接",
        description=(
            "读取已有 Markdown 研究报告，列出引用的 HTTP(S) 链接、重复来源和缺链接段落。"
            "全程离线，不访问外网、不调用模型，也不修改输入报告；"
            "不验证来源真实性或报告主张是否准确。"
        ),
    )
    research_source_audit.add_argument(
        "reports",
        nargs="+",
        type=Path,
        metavar="报告",
        help="要核对的本地 UTF-8 Markdown 报告路径（至少一份，可用空格分隔多份）",
    )
    research_source_audit.add_argument(
        "--out",
        type=Path,
        metavar="清单.md",
        help="将来源核对清单保存为 Markdown（默认显示在终端；不能覆盖任何输入报告）",
    )

    run_comparison = commands.add_parser(
        "run-compare",
        help="离线比较两次已保存的研究记录",
        description=(
            "比较两份本地研究运行 JSON 中新增、移除的来源和变化章节，"
            "保留两侧原始引用；不联网，也不调用模型。"
        ),
    )
    run_comparison.add_argument(
        "before_run", type=Path, metavar="比较前记录", help="较早版本的研究运行 JSON 文件"
    )
    run_comparison.add_argument(
        "after_run", type=Path, metavar="比较后记录", help="较新版本的研究运行 JSON 文件"
    )
    run_comparison.add_argument(
        "--out",
        "--output",
        dest="out",
        type=Path,
        metavar="Markdown路径",
        help="Markdown 比较结果输出路径（省略时仅显示在终端）",
    )

    report_html_export = commands.add_parser(
        "导出网页报告",
        aliases=["report-html-export"],
        help="将 Markdown 报告或研究项目导出为单文件离线 HTML",
        description=(
            "生成带目录、引用往返链接的单文件离线 HTML，不修改输入文件。"
            "Markdown 可用 --sources 关联来源项目 JSON；不提供时按报告自身参考文献导出。"
            "外部原文链接仍需联网。"
        ),
    )
    report_html_export.add_argument(
        "project",
        type=Path,
        metavar="报告或项目",
        help="Markdown 报告（.md、.markdown）或研究项目 JSON 文件",
    )
    report_html_export.add_argument(
        "--out",
        type=Path,
        metavar="HTML路径",
        help="输出路径（默认：<报告名>.html 或 <项目名>.report.html）",
    )
    report_html_export.add_argument(
        "--title", metavar="标题", help="自定义标题（默认使用报告标题或研究问题）"
    )
    report_html_export.add_argument(
        "--sources",
        type=Path,
        metavar="来源项目JSON",
        help="仅用于 Markdown 报告：关联已保存的研究项目 JSON，保留来源摘录和原文链接",
    )
    report_html_export.add_argument(
        "--evidence",
        choices=("include", "omit"),
        default="include",
        help="仅用于 JSON 项目：包含或省略原始证据摘录（默认：include）",
    )

    report_bookmarks = commands.add_parser(
        "report-bookmarks",
        help="将 Markdown 报告中的网页来源导出为浏览器书签",
        description=(
            "从本地 Markdown 报告提取有效 HTTP(S) 链接，按首次出现顺序去重，"
            "并导出为可导入浏览器的 Netscape Bookmark HTML；不会修改原报告。"
        ),
    )
    report_bookmarks.add_argument(
        "report", type=Path, metavar="报告.md", help="本地 Markdown 报告路径"
    )
    report_bookmarks.add_argument(
        "--out",
        type=Path,
        metavar="书签.html",
        help="书签 HTML 输出路径（默认：<报告名>.bookmarks.html）",
    )
    report_bookmarks.add_argument(
        "--title", metavar="标题", default="Bookmarks", help="书签文档标题（默认：Bookmarks）"
    )

    report_pdf_export = commands.add_parser(
        "report-pdf-export",
        help="将研究项目导出为适合打印和分享的中文 PDF 报告",
        description="从已保存的研究项目整理报告、目录和参考文献，保留可点击的来源链接并提示缺失的来源字段。",
    )
    report_pdf_export.add_argument(
        "project", type=Path, metavar="项目", help="已保存的研究项目 JSON 文件"
    )
    report_pdf_export.add_argument(
        "--out", type=Path, metavar="PDF路径", help="PDF 输出路径（默认：<项目名>.report.pdf）"
    )
    report_pdf_export.add_argument("--title", metavar="标题", help="报告标题（默认使用研究问题）")
    report_pdf_export.add_argument(
        "--evidence",
        choices=("include", "omit"),
        default="include",
        help="是否包含原始证据摘录（默认：include）",
    )

    outline = commands.add_parser(
        "outline",
        help="生成、编辑和导出带来源引用的研究报告大纲",
        description="从已保存研究项目生成可编辑的大纲 JSON，并导出带来源引用的 Markdown。",
    )
    outline_actions = outline.add_subparsers(dest="outline_action", required=True)
    outline_generate = outline_actions.add_parser("generate", help="从已保存研究项目生成大纲")
    outline_generate.add_argument("run", type=Path, help="已保存的研究项目 JSON 文件")
    outline_generate.add_argument("--title", help="报告标题（默认使用研究问题）")
    outline_generate.add_argument("--out", type=Path, required=True, help="大纲 JSON 输出路径")
    outline_edit = outline_actions.add_parser("edit", help="修改大纲中的一条要点")
    outline_edit.add_argument("outline", type=Path, help="大纲 JSON 文件")
    outline_edit.add_argument("--item", required=True, help="要点 ID")
    outline_edit.add_argument("--text", required=True, help="修订后的要点文字")
    outline_export = outline_actions.add_parser("export", help="导出带来源链接的 Markdown 大纲")
    outline_export.add_argument("outline", type=Path, help="大纲 JSON 文件")
    outline_export.add_argument("--out", type=Path, help="Markdown 输出路径（默认输出到终端）")

    report_site = commands.add_parser(
        "report-site",
        help="导出可离线搜索、浏览章节和跳转来源的单文件网页",
        description="将已有研究报告与保存的来源导出为单个 HTML，双击即可阅读，无需联网或启动服务。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：deep-research report-site examples/renewables-run.json --out report.html\n"
            "已有 Markdown 报告可加 --report 报告.md；可重复用 --section 章节标题 选择章节。\n"
            "省略 --report 时根据项目中已保存的研究内容整理报告；导出全程无需联网。"
        ),
    )
    report_site.add_argument(
        "run", type=Path, metavar="项目", help="已保存的研究项目 JSON 文件"
    )
    report_site.add_argument(
        "--out", type=Path, metavar="网页路径", help="网页输出路径（默认：<项目名>.site.html）"
    )
    report_site.add_argument(
        "--report",
        type=Path,
        metavar="报告路径",
        help="使用已有 Markdown 报告（默认根据研究项目整理报告）",
    )
    report_site.add_argument(
        "--section",
        action="append",
        metavar="章节",
        help="仅导出指定章节标题或 ID，可重复指定；保留原来源编号",
    )
    report_site.add_argument(
        "--title", metavar="标题", help="网页标题（默认使用报告标题或研究问题）"
    )

    citations = commands.add_parser(
        "citations",
        help="按报告正文中的引用顺序生成阅读清单或文献文件",
        description=(
            "按来源在 Markdown 正文中首次出现的顺序生成阅读清单、BibTeX 或 RIS，无需联网或模型密钥。\n"
            "根据正文链接、来源锚点、参考资料或项目中的明确编号匹配来源，不按列表顺序推测。\n"
            "同一来源合并展示，保留各处编号和位置；RIS 备注保留对应引用编号。\n"
            "文献导出仅使用已有标题、作者、日期、网址和 DOI；无法识别的来源会提示并跳过。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例（在仓库根目录运行）：\n"
            "  deep-research citations examples/citation_index/report.md "
            "--project examples/citation_index/run.json\n"
            "导出 BibTeX：在命令末尾加上 --format bibtex --out 引用.bib\n"
            "导出 RIS：在命令末尾加上 --format ris --out 引用.ris"
        ),
    )
    citations.add_argument("report", type=Path, metavar="报告", help="本地 Markdown 研究报告")
    citations.add_argument(
        "--project",
        type=Path,
        metavar="项目",
        help="研究项目 JSON 文件（省略时自动读取已有的 <报告文件名>.sources.json）",
    )
    citations.add_argument(
        "--format",
        choices=("markdown", "bibtex", "ris"),
        default="markdown",
        help="输出格式（默认：markdown）",
    )
    citations.add_argument(
        "--out", type=Path, metavar="文件", help="输出文件路径（默认显示在终端）"
    )

    citation_read = commands.add_parser(
        "citation-read",
        help="离线查看报告引用、正文段落和已保存原文上下文",
        description=(
            "只读取本地报告及已保存来源，按引用编号查看报告段落、来源标题、链接和原文上下文。"
            "多个编号用空格分隔；省略编号或使用 --list 列出可用引用。"
            "不会联网、调用模型、打开浏览器或修改文件。"
        ),
    )
    citation_read.add_argument("report", type=Path, metavar="报告", help="本地报告文件路径")
    citation_read.add_argument(
        "number",
        type=int,
        nargs="*",
        metavar="编号",
        help="要阅读的引用编号，可用空格分隔多个编号（省略时列出引用）",
    )
    citation_read.add_argument(
        "--list", action="store_true", dest="list_citations", help="列出报告中可查询的引用编号"
    )
    citation_read.add_argument(
        "--run", type=Path, metavar="项目", help="显式关联已保存的研究项目 JSON 文件"
    )

    citation_check = commands.add_parser(
        "citation-check",
        help="检查研究报告中的引用并生成待核对清单",
        description="检查报告章节中的引用、重复链接和无法打开的网页；修正报告后可重复运行。",
    )
    citation_check.add_argument(
        "project", type=Path, metavar="项目", help="已保存的研究项目 JSON 文件"
    )
    citation_check.add_argument(
        "--report", type=Path, required=True, metavar="报告", help="待检查的 Markdown 研究报告"
    )
    citation_check.add_argument(
        "--out", type=Path, metavar="清单", help="将简体中文核对清单写入此路径（默认显示在终端）"
    )
    citation_check.add_argument(
        "--timeout", type=float, default=5.0, metavar="秒", help="网页检查超时秒数（默认：5）"
    )

    citation_link_check = commands.add_parser(
        "citation-link-check",
        help="主动检查报告引用链接的可访问性并定位正文引用",
        description=(
            "读取本地 Markdown 报告中的引用链接，可选用已保存的研究项目补全编号引用，"
            "按 URL 去重检查，并列出所有关联引用编号及其正文位置。"
            "状态分为可访问、明确失效、需要身份验证、"
            "访问受限和请求失败；请求失败表示状态不确定、暂时无法判断，不等同于链接失效。"
            "仅在显式执行本命令时联网，不会随离线搜索或报告导出自动执行。"
            "本检查不核实页面内容真实性、来源可靠性或报告主张。"
            "仅向引用链接及其重定向目标发送 HTTP 请求，不会发送报告正文、项目 JSON "
            "或模型配置中的凭据；不支持 HEAD 的链接会使用限量读取的 GET 复核。"
        ),
    )
    citation_link_check.add_argument(
        "project",
        nargs="?",
        type=Path,
        metavar="项目",
        help="可选的已保存研究项目 JSON 文件；省略时仅检查报告内可解析的链接",
    )
    citation_link_check.add_argument(
        "--report",
        type=Path,
        required=True,
        metavar="报告",
        help="待检查的本地 UTF-8 Markdown 报告（必填；可不提供项目）",
    )
    citation_link_check.add_argument(
        "--out",
        type=Path,
        metavar="清单",
        help="将简体中文检查清单写入此路径并显示摘要（默认显示完整清单；不能覆盖项目或报告）",
    )
    citation_link_check.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        metavar="秒",
        help="单个网页请求的超时秒数（必须为正的有限数值；默认：5）",
    )

    citation_audit = commands.add_parser(
        "citation-audit",
        help="离线检查报告中的引用编号与来源条目",
        description=(
            "列出无对应来源的引用、重复编号、重复来源地址和正文未使用的来源，并定位报告行号。"
            "本检查不认证来源真实性，也不判断报告主张是否准确。"
        ),
    )
    citation_audit.add_argument("report", type=Path, metavar="报告", help="待检查的 Markdown 报告")
    citation_audit.add_argument(
        "--out", type=Path, metavar="结果", help="将简体中文检查结果保存到此路径（默认显示在终端）"
    )

    source_coverage = commands.add_parser(
        "source-coverage",
        aliases=["来源覆盖"],
        help="检查研究报告是否覆盖已保存的来源",
        description=(
            "对照本地 Markdown 报告与已保存的研究项目，列出已匹配引用、无法解析的引用和未引用来源，"
            "并标出报告中的引用位置。"
        ),
    )
    source_coverage.add_argument("report", type=Path, metavar="报告", help="本地 Markdown 研究报告")
    source_coverage.add_argument(
        "--sources", type=Path, required=True, metavar="项目", help="包含来源列表的研究项目 JSON 文件"
    )
    source_coverage.add_argument(
        "--out", type=Path, metavar="结果", help="将简体中文检查结果保存为 Markdown（默认显示在终端）"
    )

    claim_source_coverage = commands.add_parser(
        "claim-source-coverage",
        aliases=["结论来源覆盖"],
        help="按结论检查已保存来源覆盖",
        description=(
            "读取已保存研究项目中的结论与显式来源关联，汇总每条结论和每个来源的覆盖情况；"
            "不根据结论正文或引用编号推断来源关联。"
        ),
    )
    claim_source_coverage.add_argument(
        "project", type=Path, metavar="项目", help="已保存的研究项目 JSON 文件"
    )
    claim_source_coverage.add_argument(
        "--out", type=Path, metavar="结果", help="将简体中文检查结果保存为 Markdown（默认显示在终端）"
    )

    source_check = commands.add_parser(
        "source-check",
        aliases=["来源核验"],
        help="核验已保存研究运行中的来源并显示明细与汇总",
        description="只读取已保存研究运行，核验其中的来源并在终端显示逐项结果与汇总；不会修改文件。",
    )
    source_check.add_argument(
        "path", type=Path, metavar="研究运行", help="已保存的研究运行 JSON 文件"
    )
    source_check.add_argument(
        "--timeout", type=float, default=5.0, metavar="秒", help="每个来源的检查超时秒数（默认：5）"
    )

    citation_export = commands.add_parser(
        "citation-export",
        help="将研究项目来源导出为 BibTeX 或 CSL JSON",
        description=(
            "按项目、报告章节或指定来源导出引用，保留来源编号和链接；"
            "缺失作者或年份时省略相应字段并提示，不覆盖已有输出文件。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：deep-research citation-export examples/saved-run.json --format bibtex\n"
            "指定报告与输出文件：deep-research citation-export 项目.json --report 报告.md "
            "--format bibtex --out 文献.bib\n"
            "按报告章节导出：deep-research citation-export 项目.json --report 报告.md "
            "--section 结论 --format csl-json\n"
            "指定来源：deep-research citation-export 项目.json --source src-001 "
            "--source src-003 --format bibtex"
        ),
    )
    citation_export.add_argument(
        "project", type=Path, metavar="项目", help="已保存的研究项目 JSON 文件"
    )
    citation_export.add_argument(
        "--format",
        choices=("bibtex", "csl-json"),
        default="bibtex",
        help="引用格式（默认：bibtex）",
    )
    citation_export.add_argument(
        "--out", type=Path, metavar="输出路径", help="导出路径（默认：<项目名>.citations.bib 或 .citations.csl.json）"
    )
    citation_export.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="来源ID或编号",
        help="仅导出指定来源 ID 或编号，可重复指定",
    )
    citation_export.add_argument(
        "--report", type=Path, metavar="报告", help="按 Markdown 报告中的引用筛选来源"
    )
    citation_export.add_argument(
        "--section",
        action="append",
        default=[],
        metavar="章节标题或ID",
        help="仅导出指定报告章节引用的来源，需同时提供 --report，可重复指定",
    )

    return parser


def _assignments(values: list[str], option: str) -> list[tuple[str, str]]:
    assignments = []
    for value in values:
        source_id, separator, content = value.partition("=")
        if not separator or not source_id:
            raise ValueError(f"{option} must use SOURCE_ID=VALUE")
        assignments.append((source_id, content))
    return assignments


def _canonical_label(label: str) -> str:
    if label == "not-addressed":
        return "not_addressed"
    if label not in {"supports", "disputes", "mixed", "not_addressed"}:
        raise ValueError("labels must be supports, disputes, mixed, or not-addressed")
    return label


def _print_comparison(comparison: dict[str, Any], sources: list[dict[str, str]]) -> None:
    source_text = {source["id"]: source["text"] for source in sources}
    print(f"Claim: {comparison['claim']}\n")

    for item in comparison["sources"]:
        label = item["label"].replace("_", "-")
        print(f"[{label}] {item['title']} (source id: {item['id']})")
        print(f"  {item['url']}")
        if item.get("notes"):
            print(f"  Note: {item['notes']}")
        for passage in item["passages"]:
            excerpt = resolve_passage(source_text[item["id"]], passage)
            reference = passage["reference"]
            lines = f"lines {reference['line_start']}-{reference['line_end']}"
            characters = f"characters [{reference['start']}, {reference['end']})"
            print(f"  {passage['stance']} | {lines} | {characters}")
            print(f"    {excerpt}")
        if not item["passages"]:
            print("  No passage addresses the claim.")
        print()


def _claims(args: argparse.Namespace) -> int:
    if bool(args.open) == bool(args.claim):
        raise ValueError("provide exactly one of --claim or --open COMPARISON")

    run = load_saved_run(args.saved_run)
    if args.open:
        comparison = load_comparison(args.open)
        output_path = Path(args.comparison) if args.comparison else Path(args.open)
    else:
        claim = args.claim.strip()
        if not claim:
            raise ValueError("--claim must contain text")
        from .providers import analyze_source

        comparison = build_comparison(
            claim,
            run["sources"],
            lambda user_claim, source: analyze_source(user_claim, source),
        )
        default_name = Path(args.saved_run).stem + ".claims.json"
        output_path = (
            Path(args.comparison)
            if args.comparison
            else Path(args.saved_run).with_name(default_name)
        )

    for source_id, label in _assignments(args.label, "--label"):
        comparison = edit_comparison(
            comparison, source_id, label=_canonical_label(label)
        )
    for source_id, notes in _assignments(args.note, "--note"):
        comparison = edit_comparison(comparison, source_id, notes=notes)

    _print_comparison(comparison, run["sources"])
    save_comparison(output_path, comparison)
    print(f"Saved comparison: {output_path}")

    if args.export:
        export_path = Path(args.export)
        export_path.write_text(export_markdown(comparison), encoding="utf-8")
        print(f"Exported Markdown: {export_path}")
    return 0


def _render_project_search_markdown(result: dict[str, Any], show: int | None) -> str:
    summary = result["summary"]
    hits = result["hits"]
    lines = [
        f"# 搜索结果：{result['query']}",
        "",
        (
            f"共找到 {summary['total_hits']} 条命中；搜索了 "
            f"{len(summary['projects'])} 个项目中的 {summary['searched_reports']} 份报告和 "
            f"{summary['searched_sources']} 个来源。"
        ),
        "",
    ]
    if not hits:
        lines.extend(["未找到匹配内容，请尝试其他搜索词或调整筛选条件。", ""])
    if result["truncated"] and show is None:
        lines.extend([f"仅显示前 {len(hits)} 条结果，可用 --limit 增加条数。", ""])
    for hit in hits:
        lines.extend(
            [
                f"## {hit['rank']}. {hit['title']}",
                f"- 项目：{hit['project']}（`{hit['run_id']}`）",
                f"- 类型：{'报告' if hit['kind'] == 'report' else '来源'}",
            ]
        )
        if hit["kind"] == "report":
            lines.append(f"- 报告路径：`{hit['report_path']}`")
            if hit.get("line"):
                lines.append(f"- 行号：{hit['line']}")
        else:
            if hit.get("url"):
                lines.append(f"- 来源链接：{hit['url']}")
            if hit.get("reference"):
                lines.append(f"- 引用：`{hit['reference']}`")
            if hit.get("filename"):
                lines.append(f"- 文件名：`{hit['filename']}`")
            if hit.get("physical_pages"):
                pages = "、".join(f"第 {page} 页" for page in hit["physical_pages"])
                lines.append(f"- 页码：{pages}")
        lines.extend(["", hit["highlighted_excerpt"], ""])
    return "\n".join(lines)


def _search(args: argparse.Namespace) -> int:
    if args.open:
        if args.project is not None or args.search_type is not None or args.show is not None:
            raise ValueError("--open 只能与原有的 --run 来源搜索一起使用")
        if args.query:
            raise ValueError("搜索词不能与 --open 同时使用")
        if not args.run:
            raise ValueError("使用 --open 时请用 --run 指定项目")
        if args.out:
            raise ValueError("--out 不能与 --open 同时使用")
        run_path = resolve_run_paths(args.run, False, args.runs_dir)[0]
        opened = open_saved_match(run_path, args.open)
        if opened.get("filename"):
            pages = "、".join(
                f"第 {page} 页" for page in opened.get("physical_pages", [])
            )
            print(f"文件：{opened['filename']}")
            print(f"文档标题：{opened['title']}")
            if pages:
                print(f"页码：{pages}")
            print(f"匹配引用：{opened['reference']}")
            print("原文（匹配内容已加粗）：")
            print()
            print(opened["highlighted_text"])
            return 0
        source_label = opened["title"]
        if opened["url"]:
            source_label += f" — {opened['url']}"
        print(source_label)
        print(f"Run `{opened['run_id']}` · source `{opened['source_id']}`")
        print(f"Reference `{opened['reference']}` · match shown in bold")
        print()
        print(opened["highlighted_text"])
        return 0

    if not args.query:
        raise ValueError("请提供搜索词，或用 --run 项目 --open 引用查看来源原文")

    if (args.run is not None or args.all_runs) and args.search_type is None:
        if args.show is not None:
            raise ValueError("原有来源搜索请用 --run 项目 --open 引用；按编号查看请先用 --type source 重新搜索")
        run_paths = resolve_run_paths(args.run, args.all_runs, args.runs_dir)
        result = search_saved_runs(
            args.query,
            run_paths,
            source_ids=args.source,
            domains=args.domain,
            limit=args.limit,
        )
        markdown = render_search_markdown(result)
    else:
        if args.source or args.domain:
            raise ValueError("--source 和 --domain 仅适用于不带 --type 的 --run 或 --all-runs 来源搜索")
        result = search_projects(
            args.query,
            runs_dir=args.runs_dir,
            project=args.project if args.project is not None else args.run,
            kind=args.search_type or "all",
            limit=args.limit,
            show=args.show,
            output=args.out,
        )
        markdown = _render_project_search_markdown(result, args.show)
    if args.out:
        rendered = render_search_json(result) if args.format == "json" else markdown
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(markdown, end="")
        print(f"搜索结果已导出至：{args.out}")
    elif args.format == "json":
        print(render_search_json(result), end="")
    else:
        print(markdown, end="")
    return 0


def _local_pdf(args: argparse.Namespace) -> int:
    from .local_pdf_sources import import_pdf, read_pdf_page

    if args.local_pdf_action == "import":
        result = import_pdf(args.path, args.run)
        summary = result["summary"]
        source = result["source"]
        print(f"文档标题：{summary['title']}")
        print(f"文件名：{summary['filename']}")
        print(f"页数：{summary['page_count']}")
        print(summary["message"])
        print(f"来源 ID：{source['id']}")
        print(f"研究项目：{args.run}")
        return 0

    try:
        project = json.loads(args.run.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"研究项目不是有效的 JSON：{args.run}") from error
    if not isinstance(project, dict) or not isinstance(project.get("sources"), list):
        raise TypeError("研究项目必须是包含 sources 列表的 JSON 对象。")
    source = next(
        (
            item
            for item in project["sources"]
            if isinstance(item, dict) and item.get("id") == args.source_id
        ),
        None,
    )
    if source is None or source.get("source_type") != "local_pdf":
        raise ValueError(f"研究项目中不存在本地 PDF 来源：{args.source_id}")

    if args.local_pdf_action == "page":
        page = read_pdf_page(source, args.page)
        print(f"文件名：{page['filename']}")
        print(f"页码：第 {page['page']} 页")
        print()
        print(page["text"])
        return 0

    page = read_pdf_page(source, args.page)
    if not args.quote.strip():
        raise ValueError("引用摘录不能为空。")
    if args.quote not in page["text"]:
        raise ValueError(f"引用摘录与{page['filename']}第 {args.page} 页原文不一致。")
    finding = args.finding.strip()
    if not finding:
        raise ValueError("研究发现不能为空。")

    citations = project.setdefault("local_pdf_citations", [])
    if not isinstance(citations, list):
        raise TypeError("研究项目中的 local_pdf_citations 必须是列表。")
    citations.append(
        {
            "source_id": args.source_id,
            "filename": page["filename"],
            "page": page["page"],
            "quote": args.quote,
            "finding": finding,
        }
    )
    temporary = args.run.with_name(args.run.name + ".tmp")
    try:
        temporary.write_text(
            json.dumps(project, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, args.run)
    finally:
        if temporary.exists():
            temporary.unlink()
    print(f"已记录引用：{page['filename']}，第 {page['page']} 页")
    print(args.quote)
    print(f"关联发现：{finding}")
    return 0


def _import_documents(args: argparse.Namespace) -> int:
    folder = Path(args.path)
    files = discover_files(folder, recursive=args.recursive)
    print(f"支持的文件（{len(files)} 个）：")
    for file_path in files:
        print(f"  {file_path.relative_to(folder)}")

    saved_run, summary = import_folder(folder, args.name, recursive=args.recursive)
    output_path = args.output or Path(f"{args.name}.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(saved_run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    readable = summary["readable"]
    skipped = summary["skipped"]
    print(f"\n已读取 {len(readable)} 个文件，跳过 {len(skipped)} 个。")
    for relative_name in readable:
        print(f"  已读取：{relative_name}")
    for item in skipped:
        print(f"  已跳过：{item['path']}（{item['reason']}）")
    print(f"已保存研究项目：{output_path}")
    return 0


def _feed_project(path: Path) -> dict[str, Any]:
    """Read a saved project for inbox operations without changing its source records."""
    try:
        project = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"研究项目不是有效的 JSON 文件：{path}") from error
    if not isinstance(project, dict):
        raise TypeError("研究项目必须是 JSON 对象")
    if not isinstance(project.get("sources"), list):
        raise TypeError("研究项目的 sources 必须是列表")
    return project


def _show_feed_entries(entries: list[dict[str, Any]], state: dict[str, Any]) -> None:
    names = {
        item["id"]: item.get("name") or item.get("url", "订阅") for item in state["subscriptions"]
    }
    if not entries:
        print("没有符合条件的订阅条目。")
        return
    for entry in entries:
        print(
            f"[{entry['id']}] {names.get(entry.get('subscription_id'), '订阅')} · {entry['title']}"
        )
        print(f"  发布日期：{entry.get('published') or '未标注'}")
        print(f"  摘要：{entry.get('summary') or '未提供摘要'}")
        print(f"  原链接：{entry['url']}")
    print("摘要来自订阅元数据；更新时未读取链接全文，导入条目时才会抓取原链接正文。")


def _feed(args: argparse.Namespace) -> int:
    project = _feed_project(args.run)
    state = load_inbox(args.run)

    if args.feed_action == "add":
        record = add_subscription(state, args.url, args.name)
        save_inbox(args.run, state)
        print(f"已添加订阅：{record['name']}（{record['id']}）")
        print(f"订阅地址：{record['url']}")
        print("运行 `deep-research feed update` 读取文章列表。")
        return 0

    if args.feed_action == "list":
        if not state["subscriptions"]:
            print("尚无订阅。使用 `deep-research feed add` 添加 RSS 或 Atom 地址。")
            return 0
        for subscription in state["subscriptions"]:
            print(
                f"{subscription['id']}\t{subscription['name']}\t{subscription['url']}\t"
                f"上次更新：{subscription.get('last_checked_at') or '尚未更新'}"
            )
        return 0

    if args.feed_action == "remove":
        subscription = remove_subscription(state, args.subscription)
        save_inbox(args.run, state)
        print(f"已移除订阅 {subscription['id']}：{subscription['name']}。该订阅的缓存条目已删除。")
        print("已导入研究项目的来源保持不变。")
        return 0

    if args.feed_action == "update":
        if not state["subscriptions"]:
            print("尚无订阅。请先使用 `deep-research feed add` 添加 RSS 或 Atom 地址。")
            return 0
        result = update_inbox(state, args.subscription)
        save_inbox(args.run, state)
        visible = select_entries(
            state, subscription_id=args.subscription, keywords=args.keyword, new_only=True
        )
        print(
            f"本次成功检查 {result['checked_count']} 个订阅，新增 "
            f"{len(result['new_entries'])} 篇文章，按筛选条件显示 {len(visible)} 篇。"
        )
        _show_feed_entries(visible, state)
        print("历史条目可用 `deep-research feed entries` 查看。")
        for error in result["errors"]:
            print(f"更新失败：{error['name']}（{error['url']}）：{error['error']}", file=sys.stderr)
        return 1 if result["errors"] else 0

    if args.feed_action == "entries":
        entries = select_entries(
            state,
            subscription_id=args.subscription,
            keywords=args.keyword,
            new_only=args.new,
        )
        _show_feed_entries(entries, state)
        return 0

    if not args.entry and not args.keyword and not args.new:
        raise ValueError("导入时请至少指定 --entry、--keyword 或 --new")
    selected = select_entries(
        state,
        subscription_id=args.subscription,
        keywords=args.keyword,
        entry_ids=args.entry or None,
        new_only=args.new,
    )
    if not selected:
        print("没有符合条件的条目，无需导入。")
        return 0

    sources = project["sources"]
    if not all(isinstance(source, dict) for source in sources):
        raise ValueError("研究项目的 sources 列表必须只包含对象")
    used_ids: set[str] = set()
    # Reserve existing IDs before filling gaps so an earlier gap cannot take a later ID.
    for index, source in enumerate(sources, start=1):
        source_id = source.get("id")
        if not isinstance(source_id, str) or not source_id:
            source_id = source.get("source_id")
            if not isinstance(source_id, str) or not source_id:
                continue
            source["id"] = source_id
        if source_id in used_ids:
            raise ValueError("研究项目中的来源 ID 必须唯一")
        used_ids.add(source_id)

    for index, source in enumerate(sources, start=1):
        if isinstance(source.get("id"), str) and source["id"]:
            continue
        candidate = f"source-{index}"
        suffix = 2
        while candidate in used_ids:
            candidate = f"source-{index}-{suffix}"
            suffix += 1
        source["id"] = candidate
        used_ids.add(candidate)

    def source_url_key(url: str) -> str:
        try:
            return normalize_source_url(url)
        except ValueError:
            return url

    known_urls = {source_url_key(str(source.get("url", ""))) for source in sources}
    imported = []
    for entry in selected:
        url_key = source_url_key(entry["url"])
        if url_key in known_urls:
            print(f"已在研究项目中，跳过：{entry['title']}（{entry['url']}）")
            continue
        try:
            source = fetch_source(entry["url"])
        except HTTPError as error:
            raise ValueError(
                f"抓取订阅条目正文失败：原文服务器返回 HTTP {error.code} 错误（{entry['url']}）"
            ) from error
        except URLError as error:
            raise ValueError(
                f"抓取订阅条目正文失败：无法连接原文服务器，请检查网络连接和链接地址（{entry['url']}）"
            ) from error
        except OSError as error:
            raise ValueError(
                f"抓取订阅条目正文失败：读取原文时发生网络错误，请检查网络连接和链接地址（{entry['url']}）"
            ) from error
        except ValueError as error:
            raise ValueError(
                f"无法读取订阅条目的原文，请检查链接地址和页面内容：{entry['url']}"
            ) from error
        index = len(sources) + 1
        source_id = f"source-{index}"
        suffix = 2
        while source_id in used_ids:
            source_id = f"source-{index}-{suffix}"
            suffix += 1
        source["id"] = source_id
        if entry.get("published"):
            source["source_date"] = entry["published"]
            source["publication_date"] = entry["published"]
        sources.append(source)
        known_urls.add(url_key)
        used_ids.add(source_id)
        imported.append(source)

    if imported:
        from .research_timeline import record_event

        for source in imported:
            record_event(
                project,
                "来源添加",
                f"添加来源：{source.get('title') or source.get('id') or '未命名来源'}",
                [str(source["id"])],
            )
        args.run.write_text(
            json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    for source in imported:
        print(f"已加入来源 [{source['id']}] {source['title']}")
        print(f"  原链接：{source['url']}")
        if args.snapshot:
            snapshot = save_snapshot(args.run, source["id"])
            print(f"  快照保存时间：{snapshot['saved_at']}")
    print(f"本次导入 {len(imported)} 篇文章；已抓取链接正文并加入现有来源列表。")
    return 0


def _research(args: argparse.Namespace) -> int:
    sources: list[dict[str, str]] = []
    if args.source:
        for index, url in enumerate(args.source, 1):
            print(f"正在抓取来源 {index}/{len(args.source)}：{url}")
            sources.append(fetch_source(url))
    else:
        print(f"正在维基百科检索并抓取文章摘要：{args.topic}")
        sources = search_wikipedia(args.topic)
        print(f"找到 {len(sources)} 个维基百科来源。")

    for index, source in enumerate(sources, 1):
        source.setdefault("id", f"source-{index}")
        preview = source["quote"][:180]
        if len(source["quote"]) > 180:
            preview += "…"
        print(f"  [{index}] {source['title']} — {source['url']}\n      {preview}")

    if configured():
        print("正在使用已配置的 OpenAI 兼容服务撰写简报……")
        synthesis = synthesize(args.topic, sources)
    else:
        print("未配置 OPENAI_API_KEY，将以来源摘要模式保留原文证据。")
        synthesis = None

    output = Path(args.out)
    output_format = args.format or ("html" if output.suffix.lower() in {".html", ".htm"} else "markdown")
    rendered = render_briefing(args.topic, sources, synthesis=synthesis, output_format=output_format)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")

    bundle_path = Path(args.bundle) if args.bundle else output.with_name(output.name + ".sources.json")
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    bundle_path.write_text(json.dumps({"topic": args.topic, "sources": sources}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已保存研究简报：{output}")
    print(f"已保存来源集合：{bundle_path}")
    if args.snapshot:
        for source in sources:
            snapshot = save_snapshot(bundle_path, source["id"])
            print(f"已保存来源 [{source['id']}] 的本地快照：{snapshot['saved_at']}")
    return 0


def _resume_source_identity(source: dict[str, Any]) -> str:
    url = str(source.get("url") or source.get("link") or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme and parts.netloc:
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))
    return url


def _resume_summary(project: dict[str, Any], project_path: Path) -> None:
    session = project["resume_session"]
    summary = session_summary(project)
    questions = session["question_tree"].get("questions", [])
    labels = {"todo": "待处理", "in_progress": "进行中", "answered": "已完成"}
    print(f"研究项目：{project_path}")
    print(f"研究主题：{project.get('topic') or project.get('question')}")
    print(
        f"问题进度：{summary['answered']}/{summary['total']} 已完成，"
        f"{summary['in_progress']} 进行中，{summary['todo']} 待处理；"
        f"已收集 {summary['sources']} 个来源，保存 {summary['notes']} 条阶段性笔记。"
    )
    action_plan = build_action_plan(project)
    action_counts = {"open": 0, "in_progress": 0, "done": 0}
    for item in action_plan.items:
        action_counts[item.status] += 1
    print(
        f"行动进度：共 {len(action_plan.items)} 项，{action_counts['open']} 项待办，"
        f"{action_counts['in_progress']} 项进行中，{action_counts['done']} 项已完成。"
    )
    notes = session.get("notes", [])
    if notes:
        note_ids = [f"note-{index}（{note.get('question_id', '未知问题')}）" for index, note in enumerate(notes, 1)]
        print(f"可引用笔记：{'、'.join(note_ids)}")
    for question in questions:
        question_id = question.get("id", "未知")
        status = labels.get(question.get("status", "todo"), "待处理")
        print(f"  [{status}] {question_id}：{question.get('text', '')}")
    following = summary["next_question"]
    if following:
        print(f"下一个待处理问题：{following['id']} — {following['text']}")
    else:
        print("所有问题均已完成。")


def _note_by_id(project: dict[str, Any], note_id: str) -> dict[str, Any]:
    notes = project.get("resume_session", {}).get("notes", [])
    if not isinstance(notes, list):
        raise TypeError("研究项目的阶段性笔记格式无效")
    raw_index = note_id.removeprefix("note-")
    if not raw_index.isdigit() or int(raw_index) < 1 or int(raw_index) > len(notes):
        raise ValueError(
            f"研究项目中没有笔记 {note_id!r}；请运行 deep-research resume 项目.json 查看笔记编号"
        )
    note = notes[int(raw_index) - 1]
    if not isinstance(note, dict):
        raise TypeError(f"笔记 {note_id!r} 格式无效")
    return note


def _actions(args: argparse.Namespace) -> int:
    if args.actions_action == "add":
        conclusion = args.conclusion or ""
        source_ids = list(args.source)
        if args.from_note:
            project = load_session(args.run)
            note = _note_by_id(project, args.from_note)
            conclusion = str(note.get("text") or "").strip()
            note_sources = note.get("source_ids", [])
            if not isinstance(note_sources, list):
                raise TypeError(f"笔记 {args.from_note!r} 的来源列表格式无效")
            source_ids = list(dict.fromkeys([*note_sources, *source_ids]))
            if not conclusion:
                raise ValueError(f"笔记 {args.from_note!r} 没有可用结论文本")
        item = add_action_item(
            args.run,
            args.title,
            conclusion=conclusion,
            description=args.description or "",
            priority=args.priority,
            assignee=args.assignee,
            due_date=args.due_date,
            source_ids=source_ids,
        )
        print(f"已新增行动项 {item.id}：{item.title}")
        return 0

    if args.actions_action == "list":
        plan = load_action_plan(args.run)
        items = filter_action_items(plan, args.status, args.priority)
        if not items:
            print("暂无符合条件的行动项。")
            return 0
        labels = {"open": "待办", "in_progress": "进行中", "done": "已完成"}
        priorities = {"low": "低", "medium": "中", "high": "高"}
        for item in items:
            refs = "、".join(item.source_ids)
            details = [f"优先级：{priorities[item.priority]}"]
            if item.assignee:
                details.append(f"负责人：{item.assignee}")
            if item.due_date:
                details.append(f"截止：{item.due_date}")
            details.append(f"来源：{refs}")
            print(f"[{labels[item.status]}] {item.id} {item.title}（{'；'.join(details)}）")
        return 0

    if args.actions_action == "edit":
        item = edit_action_item(
            args.run,
            args.id,
            title=args.title,
            conclusion=args.conclusion,
            description=args.description,
            priority=args.priority,
            assignee=args.assignee,
            due_date=args.due_date,
            source_ids=args.sources,
        )
        print(f"已更新行动项 {item.id}：{item.title}")
        return 0

    if args.actions_action in {"status", "done"}:
        status = "已完成" if args.actions_action == "done" else args.status
        item = update_action_status(args.run, args.id, status)
        labels = {"open": "待办", "in_progress": "进行中", "done": "已完成"}
        print(f"行动项 {item.id} 状态已更新为：{labels[item.status]}")
        return 0

    if args.actions_action == "export":
        destination = export_actions_markdown(
            args.run, args.out, status=args.status, priority=args.priority
        )
        print(f"已导出 Markdown 行动清单：{destination}")
        return 0

    return 2


def _resume_add_sources(
    project: dict[str, Any],
    project_path: Path,
    question_id: str,
    fetched: Sequence[dict[str, Any]],
    refresh_existing: bool,
) -> list[dict[str, Any]]:
    sources = project.setdefault("sources", [])
    session = project["resume_session"]
    pending = session.setdefault("pending_sources", {})
    question_sources = pending.setdefault(question_id, [])
    used_ids = {str(source.get("id")) for source in sources if source.get("id")}
    attached: list[dict[str, Any]] = []

    for raw_source in fetched:
        source = dict(raw_source)
        identity = _resume_source_identity(source)
        existing_index = next(
            (
                index
                for index, existing in enumerate(sources)
                if identity and _resume_source_identity(existing) == identity
            ),
            None,
        )
        added_new_source = existing_index is None
        if existing_index is not None:
            existing = sources[existing_index]
            source_id = str(existing.get("id") or f"source-{existing_index + 1}")
            source["id"] = source_id
            if refresh_existing:
                sources[existing_index] = {**existing, **source}
            else:
                source = dict(existing)
                source["id"] = source_id
        else:
            source_id = str(source.get("id") or "")
            if not source_id or source_id in used_ids:
                base_id = f"source-{len(sources) + 1}"
                source_id = base_id
                suffix = 2
                while source_id in used_ids:
                    source_id = f"{base_id}-{suffix}"
                    suffix += 1
            source["id"] = source_id
            source.setdefault("title", source_id)
            source.setdefault("url", "")
            source.setdefault("text", source.get("quote") or source.get("snippet") or "")
            sources.append(source)
            used_ids.add(source_id)

        if source_id not in question_sources:
            question_sources.append(source_id)
        if added_new_source:
            from .research_timeline import record_event

            record_event(
                project,
                "来源添加",
                f"添加来源：{source.get('title') or source_id}",
                [source_id],
            )
        attached.append(source)
        save_session(project_path, project)

    return attached


def _resume_question_sources(
    project: dict[str, Any],
    project_path: Path,
    question: dict[str, Any],
    source_urls: Sequence[str],
) -> list[dict[str, Any]]:
    question_id = str(question["id"])
    if source_urls:
        fetched: list[dict[str, Any]] = []
        for index, url in enumerate(source_urls, 1):
            print(f"正在抓取问题 {question_id} 的来源 {index}/{len(source_urls)}：{url}")
            fetched.append(fetch_source(url))
            _resume_add_sources(
                project,
                project_path,
                question_id,
                fetched[-1:],
                refresh_existing=True,
            )
        pending_ids = project["resume_session"].get("pending_sources", {}).get(question_id, [])
        by_id = {str(source.get("id")): source for source in project.get("sources", [])}
        return [by_id[source_id] for source_id in pending_ids if source_id in by_id]

    pending_ids = project["resume_session"].get("pending_sources", {}).get(question_id, [])
    by_id = {str(source.get("id")): source for source in project.get("sources", [])}
    pending_sources = [by_id[source_id] for source_id in pending_ids if source_id in by_id]
    if pending_sources:
        print(f"问题 {question_id} 复用已保存的 {len(pending_sources)} 个来源。")
        return pending_sources

    question_evidence = question.get("evidence", [])
    evidence_ids = {
        str(item.get("source_id"))
        for item in question_evidence
        if isinstance(item, dict) and item.get("source_id")
    }
    existing_sources = project.get("sources", [])
    reusable = [
        source
        for source in existing_sources
        if str(source.get("id")) in evidence_ids
    ]
    if reusable:
        return _resume_add_sources(
            project,
            project_path,
            question_id,
            reusable,
            refresh_existing=False,
        )

    print(f"正在检索问题 {question_id} 的来源：{question['text']}")
    fetched = search_wikipedia(question["text"])
    return _resume_add_sources(
        project,
        project_path,
        question_id,
        fetched,
        refresh_existing=False,
    )


def _resume_note(question_text: str, sources: Sequence[dict[str, Any]]) -> str:
    lines = [f"问题：{question_text}", "", "已收集来源的证据摘录：", ""]
    for index, source in enumerate(sources, 1):
        quote = str(source.get("quote") or source.get("snippet") or source.get("text") or "").strip()
        if len(quote) > 420:
            quote = quote[:420].rstrip() + "…"
        lines.append(f"[{index}] {quote or '未提取到可引用摘录。'}")
        lines.append(f"    来源：{source.get('title', '未命名来源')}（{source.get('url', '')}）")
    return "\n".join(lines)


def _resume_create(args: argparse.Namespace) -> int:
    if args.project is None:
        raise ValueError("创建项目时必须提供 --project 保存路径")
    if not args.topic:
        raise ValueError("创建项目时必须提供 --topic 研究主题")
    if args.project.exists():
        raise ValueError(f"研究项目文件已存在：{args.project}")
    project = create_session(args.topic, args.question)
    project["resume_session"]["pending_sources"] = {}
    save_session(args.project, project)
    project = load_session(args.project)
    print("已创建研究项目。")
    _resume_summary(project, args.project)
    return 0


def _resume(args: argparse.Namespace) -> int:
    if args.project is None:
        raise ValueError("请提供研究项目 JSON 文件，或使用 resume create 创建项目")
    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit 必须是大于 0 的问题数")

    project = load_session(args.project)
    session = project["resume_session"]
    initial_notes = session.get("notes", [])
    initial_note_count = len(initial_notes) if isinstance(initial_notes, list) else 0
    session.setdefault("pending_sources", {})
    for index, source in enumerate(project.get("sources", []), 1):
        if not str(source.get("id") or "").strip():
            source["id"] = f"source-{index}"
    save_session(args.project, project)
    project = load_session(args.project)
    questions = project["resume_session"]["question_tree"].get("questions", [])
    questions_by_id = {str(question.get("id")): question for question in questions}

    if args.question:
        missing = [question_id for question_id in args.question if question_id not in questions_by_id]
        if missing:
            raise ValueError(f"研究项目中不存在问题 ID：{'、'.join(missing)}")
        selected_ids = list(dict.fromkeys(args.question))
        for question_id in selected_ids:
            project = reset_question(project, question_id)
        save_session(args.project, project)
    else:
        selected_ids = []

    print("已打开研究项目。")
    _resume_summary(project, args.project)

    completed_this_run = 0
    try:
        while args.limit is None or completed_this_run < args.limit:
            if selected_ids:
                if completed_this_run >= len(selected_ids):
                    break
                question = questions_by_id[selected_ids[completed_this_run]]
            else:
                question = next_question(project)
                if question is None:
                    break

            question_id = str(question["id"])
            project = set_question_status(project, question_id, "in_progress")
            project["resume_session"].setdefault("pending_sources", {}).setdefault(question_id, [])
            save_session(args.project, project)

            sources = _resume_question_sources(project, args.project, question, args.source)
            if not sources:
                raise ValueError(f"问题 {question_id} 没有可用来源，无法保存阶段性笔记")
            for source in sources:
                source.setdefault("text", source.get("quote") or source.get("snippet") or "")

            if configured():
                print(f"正在综合问题 {question_id} 的证据……")
                note = synthesize(question["text"], sources)
            else:
                print("未配置 OPENAI_API_KEY，将保存来源摘录作为阶段性笔记。")
                note = _resume_note(question["text"], sources)

            if completed_this_run == 0:
                for saved_note in project["resume_session"].get("notes", []):
                    if isinstance(saved_note, dict):
                        saved_note.pop("is_addition", None)
            project = record_result(project, question_id, note, sources)
            if initial_note_count == 0:
                project["resume_session"]["notes"][-1].pop("is_addition", None)
            project["resume_session"].setdefault("pending_sources", {}).pop(question_id, None)
            save_session(args.project, project)
            completed_this_run += 1
            print(f"已完成问题 {question_id}：{question['text']}")
    except KeyboardInterrupt:
        print("研究已暂停，当前进度已保存。", file=sys.stderr)
        project = load_session(args.project)
        _append_resume_report(args.project, project, initial_note_count)
        _resume_summary(project, args.project)
        return 130

    project = load_session(args.project)
    _append_resume_report(args.project, project, initial_note_count)
    print("本次研究已结束。")
    _resume_summary(project, args.project)
    return 0


def _prefix_markdown_report_anchors(report: str, prefix: str) -> str:
    return re.sub(
        r'(<a id="|href="#|\]\(#)([^\")]+)',
        lambda match: f"{match.group(1)}{prefix}-{match.group(2)}",
        report,
    )


def _resume_report_paths(project_path: Path, project: dict[str, Any]) -> list[Path]:
    project_directory = project_path.parent.resolve()
    candidate_paths = [
        project_path.with_name(f"{project_path.stem}.report.md"),
        project_path.with_name(f"{project_path.stem}.report.html"),
    ]
    timeline = project.get("research_timeline", [])
    if isinstance(timeline, list):
        for event in timeline:
            if (
                not isinstance(event, dict)
                or event.get("event_type") != "报告生成"
                or "研究报告" not in str(event.get("summary") or "")
            ):
                continue
            artifact = event.get("artifact")
            if not isinstance(artifact, str) or not artifact:
                continue
            artifact_path = Path(artifact)
            if not artifact_path.is_absolute():
                candidate_paths.append(project_directory / artifact_path)

    existing_paths = []
    seen_paths = set()
    for path in candidate_paths:
        try:
            resolved_path = path.resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if (
            not resolved_path.is_relative_to(project_directory)
            or resolved_path.suffix.lower() not in {".md", ".html"}
            or not resolved_path.is_file()
            or resolved_path in seen_paths
        ):
            continue
        existing_paths.append(resolved_path)
        seen_paths.add(resolved_path)
    return existing_paths


def _append_resume_report(
    project_path: Path, project: dict[str, Any], initial_note_count: int
) -> None:
    session = project.get("resume_session", {})
    notes = session.get("notes", []) if isinstance(session, dict) else []
    new_notes = notes[initial_note_count:] if isinstance(notes, list) else []
    if not new_notes:
        return

    existing_paths = _resume_report_paths(project_path, project)
    if not existing_paths:
        return

    from .report_export import compose_report, render_html, render_markdown

    update_project = dict(project)
    update_session = dict(session)
    update_session["notes"] = new_notes
    update_project["resume_session"] = update_session
    report = compose_report(update_project)
    rendered_markdown = render_markdown(report)
    rendered_html = render_html(report)

    for output in existing_paths:
        current = output.read_text(encoding="utf-8")
        update_number = len(re.findall(r"<!-- resume-update:\s*\d+ -->", current)) + 1
        prefix = f"resume-update-{update_number}"
        marker = f"<!-- resume-update: {update_number} -->"

        if output.suffix.lower() == ".md":
            update = _prefix_markdown_report_anchors(rendered_markdown, prefix)
            updated = f"{current.rstrip()}\n\n---\n\n{marker}\n\n## 续跑新增内容（更新 {update_number}）\n\n{update}"
        else:
            current_main_end = current.rfind("</main>")
            generated_main = re.search(r"<main>(.*?)</main>", rendered_html, re.DOTALL)
            if current_main_end < 0 or generated_main is None:
                print(f"无法安全追加续跑内容，保留现有报告：{output}", file=sys.stderr)
                continue
            fragment = generated_main.group(1)
            fragment = re.sub(
                r'\bid="([^"]+)"',
                lambda match, prefix=prefix: f'id="{prefix}-{match.group(1)}"',
                fragment,
            )
            fragment = re.sub(
                r'\bhref="#([^"]+)"',
                lambda match, prefix=prefix: f'href="#{prefix}-{match.group(1)}"',
                fragment,
            )
            addition = (
                f'\n<!-- resume-update: {update_number} -->\n'
                f'<section id="{prefix}-update"><h2>续跑新增内容（更新 {update_number}）</h2>'
                f"{fragment}</section>\n"
            )
            updated = current[:current_main_end] + addition + current[current_main_end:]

        output.write_text(updated, encoding="utf-8")
        _record_report_generation(
            project_path,
            output,
            "HTML" if output.suffix.lower() == ".html" else "Markdown",
        )
        print(f"已将本次续跑内容追加到研究报告：{output}")


def _snapshot(args: argparse.Namespace) -> int:
    if args.snapshot_action == "add":
        source = add_web_source(args.run, args.url)
        from .research_timeline import record_project_event

        record_project_event(
            args.run,
            "来源添加",
            f"添加来源：{source.get('title') or source['id']}",
            [source["id"]],
        )
        print(f"已添加来源 [{source['id']}] {source['title']}")
        print(f"原始链接：{source['url']}")
        print(f"快照保存时间：{source['snapshot']['saved_at']}")
        command = (
            f"deep-research snapshot open {shlex.quote(source['id'])} "
            f"--run {shlex.quote(str(args.run))}"
        )
        print(f"查看快照：{command}")
        return 0

    if args.snapshot_action == "list":
        snapshots = list_snapshots(args.run)
        if not snapshots:
            print("此研究项目尚无本地网页快照。")
            return 0
        for source in snapshots:
            print(f"[{source['id']}] {source['title']}")
            print(f"  保存时间：{source['saved_at']}")
            print(f"  原始链接：{source['url']}")
            command = (
                f"deep-research snapshot open {shlex.quote(source['id'])} "
                f"--run {shlex.quote(str(args.run))}"
            )
            print(f"  查看快照：{command}")
        return 0

    if args.snapshot_action == "open":
        sys.stdout.write(open_snapshot(args.run, args.source_id))
        return 0

    output = export_snapshot(args.run, args.source_id, args.out)
    print(f"已导出 Markdown 快照阅读稿：{output}")
    return 0


def _topic_sources(question: str, urls: list[str], limit: int) -> list[dict[str, Any]]:
    sources = [fetch_source(url) for url in urls] if urls else search_wikipedia(question, limit=limit)
    return sources


def _within_source_dates(
    sources: list[dict[str, Any]], since: str | None, until: str | None
) -> list[dict[str, Any]]:
    """Filter only publisher-dated sources; keep undated results visible."""
    start = date.fromisoformat(since) if since else None
    end = date.fromisoformat(until) if until else None
    if start and end and start > end:
        raise ValueError("--since 不能晚于 --until")
    selected = []
    for source in sources:
        published = source.get("source_date") or source.get("publication_date") or source.get("date")
        if published:
            try:
                published_day = date.fromisoformat(str(published)[:10])
            except ValueError:
                # Keep a publisher-provided date whose format is not ISO; do not guess its meaning.
                selected.append(source)
                continue
            if start and published_day < start:
                continue
            if end and published_day > end:
                continue
        selected.append(source)
    return selected


def _topic_create(args: argparse.Namespace) -> int:
    if args.run and args.source:
        raise ValueError("--run 不能与 --source 同时使用")
    if args.run:
        try:
            run = json.loads(args.run.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"研究来源文件不是有效的 JSON：{args.run}") from error
        if not isinstance(run, dict) or not isinstance(run.get("sources"), list):
            raise ValueError("研究来源文件必须包含 sources 列表")
        if not all(isinstance(source, dict) for source in run["sources"]):
            raise ValueError("研究来源列表的每一项都必须是对象")
        question = str(args.question or run.get("topic") or run.get("question") or "").strip()
        if not question:
            raise ValueError("已有研究文件不含研究问题，请通过 --question 指定")
        sources = run["sources"]
        run_id = str(run.get("run_id") or args.run.stem)
    else:
        question = (args.question or args.name).strip()
        sources = _topic_sources(question, args.source, 3)
        run_id = None
    sources = _within_source_dates(sources, args.since, args.until)
    topic = create_topic(
        args.dir,
        args.name,
        question,
        sources,
        since=args.since,
        until=args.until,
        run_id=run_id,
    )
    print(f"已创建追踪主题：{topic['name']}（ID：{topic['id']}）")
    print(f"追踪问题：{topic['question']}")
    print(f"已保存 {len(topic['sources'])} 个基准来源：{args.dir / (topic['id'] + '.json')}")
    return 0


def _topic_list(args: argparse.Namespace) -> int:
    topics = list_topics(args.dir)
    if not topics:
        print("尚无追踪主题。使用 `deep-research topic create` 创建主题。")
        return 0
    for topic in topics:
        print(
            f"{topic['id']}\t{topic['name']}\t{len(topic['sources'])} 个来源\t"
            f"上次检查：{topic.get('last_checked_at') or '尚未检查'}"
        )
    return 0


def _topic_brief_markdown(
    topic: dict[str, Any],
    update: dict[str, Any],
    previous_checked: str | None,
    new_sources: list[dict[str, Any]],
    duplicate_count: int,
    findings: str,
    watch: str,
) -> str:
    lines = [
        f"# 研究主题更新：{topic['name']}",
        "",
        f"- 追踪问题：{topic['question']}",
        f"- 上次检查时间：{previous_checked or '尚无历史检查记录'}",
        f"- 本次检查时间：{update['checked_at']}",
        f"- 来源日期范围：{topic.get('since') or '未限制'} 至 {topic.get('until') or '未限制'}",
        "",
        "## 新增来源",
        "",
    ]
    if not new_sources:
        lines.extend(["本次没有发现新增来源。", ""])
    else:
        for index, source in enumerate(new_sources, 1):
            source_date = source.get("source_date") or source.get("publication_date") or "未标注"
            lines.extend(
                [
                    f"### [{index}] {source['title']}",
                    "",
                    f"- 来源日期：{source_date}",
                    f"- 原文链接：[{source['url']}]({source['url']})",
                ]
            )
            quote = (source.get("quote") or source.get("text") or "").strip()
            if quote:
                lines.extend(["", f"> {quote[:700]}" + ("…" if len(quote) > 700 else "")])
            lines.append("")
    lines.extend(["## 相关发现", ""])
    if findings.strip():
        lines.extend([findings.strip(), ""])
    elif new_sources:
        lines.extend(["模型未生成分析；请结合上述来源原文核对进展。", ""])
    else:
        lines.extend(["没有新增来源，本次没有可供分析的新发现。", ""])
    lines.extend(["## 待继续关注", "", watch.strip() or "后续更新时继续检查该问题及来源是否出现新进展。", ""])
    lines.extend(["## 检索记录", "", f"本次检索中有 {duplicate_count} 个来源已在主题记录中，未重复计为新增。", ""])
    return "\n".join(lines)


def _topic_update(args: argparse.Namespace) -> int:
    topic = load_topic(args.dir, args.id)
    question = args.question.strip() if args.question else topic["question"]
    since = args.since if args.since is not None else topic.get("since")
    until = args.until if args.until is not None else topic.get("until")
    sources = _within_source_dates(_topic_sources(question, args.source, args.limit), since, until)
    previous_checked = topic.get("last_checked_at")
    # Keep a stable topic ID in each generated report for easy navigation.
    output_path = args.out or (args.dir / f"{args.id}.最新更新.md")
    comparison = compare_sources(topic, sources)
    new_sources = comparison["new_sources"]
    findings = ""
    watch = ""
    if new_sources:
        if configured():
            prompt = (
                f"{question}\n\n请根据本次新增来源撰写简短分析，按‘相关发现’和‘待继续关注’两个小节输出。"
                "只使用提供的来源，为事实标注 [n] 引用；未能确认的内容说明不确定性。"
            )
            analysis = synthesize(prompt, new_sources)
            marker = analysis.find("待继续关注")
            if marker >= 0:
                findings = analysis[:marker].strip().removeprefix("## 相关发现").strip(" ：:\n#*")
                watch = analysis[marker + len("待继续关注") :].strip(" ：:\n#*")
            else:
                findings = analysis
                watch = "继续检查上述来源所述变化是否持续，并在下一次更新中核对后续证据。"
        else:
            findings = "本次新增来源的可核查摘录：\n\n" + "\n\n".join(
                f"- {source['title']}：“{(source.get('quote') or source.get('text') or '')[:350]}”"
                for source in new_sources
            )
            watch = "尚未配置模型服务；可阅读来源原文并在下次更新中继续核对相关变化。"
    result = update_topic(
        args.dir,
        args.id,
        sources,
        since=args.since,
        until=args.until,
        question=args.question,
        findings=findings,
        watch=watch,
        briefing_path=str(output_path),
    )
    rendered = _topic_brief_markdown(
        result["topic"],
        result["update"],
        previous_checked,
        new_sources,
        len(comparison["duplicate_sources"]),
        findings,
        watch,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    print(f"本次发现 {len(new_sources)} 个新增来源，{len(result['duplicate_sources'])} 个已有来源未重复计入。")
    print(f"已保存更新简报：{output_path}")
    return 0


def _topic(args: argparse.Namespace) -> int:
    if args.topic_action == "create":
        return _topic_create(args)
    if args.topic_action == "list":
        return _topic_list(args)
    return _topic_update(args)


def _questions(args: argparse.Namespace) -> int:
    from .question_tree import (
        add_question,
        create_tree,
        edit_question,
        link_evidence,
        load_tree,
        progress_summary,
        render_markdown,
        reorder_question,
        save_tree,
    )

    if args.questions_action == "create":
        if args.out.resolve() == args.run.resolve():
            raise ValueError("问题树输出路径不能覆盖研究项目文件")
        run = load_saved_run(args.run)
        topic = args.topic or run.get("question") or run.get("topic") or run.get("query")
        tree = create_tree(topic, run)
        save_tree(args.out, tree)
        print(f"已创建问题树：{args.out}（已载入 {len(tree['sources'])} 个研究来源）")
        return 0

    if args.questions_action == "export" and args.out.resolve() == args.tree.resolve():
        raise ValueError("Markdown 提纲路径不能覆盖问题树 JSON 文件")

    tree = load_tree(args.tree)
    if args.questions_action == "add":
        previous_ids = {question["id"] for question in tree["questions"]}
        tree = add_question(tree, args.text, parent_id=args.parent)
        question_id = next(
            question["id"] for question in tree["questions"] if question["id"] not in previous_ids
        )
        save_tree(args.tree, tree)
        print(f"已添加问题 {question_id}：{args.text}")
        return 0

    if args.questions_action == "edit":
        tree = edit_question(tree, args.id, text=args.text)
        save_tree(args.tree, tree)
        print(f"已更新问题：{args.id}")
        return 0

    if args.questions_action == "move":
        tree = reorder_question(
            tree,
            args.id,
            args.position,
            parent_id=args.parent,
            move_to_root=args.root,
        )
        save_tree(args.tree, tree)
        print(f"已调整问题顺序：{args.id} → 第 {args.position} 位")
        return 0

    if args.questions_action == "link":
        source_text = None
        if args.run is not None:
            run = load_saved_run(args.run)
            source = next(
                (item for item in run["sources"] if item["id"] == args.source_id), None
            )
            if source is None:
                raise ValueError(f"研究项目中没有来源 ID {args.source_id!r}")
            source_text = source["text"]
        if args.quote and source_text is None:
            raise ValueError("使用 --quote 时必须通过 --run 提供来源正文")
        tree = link_evidence(
            tree,
            args.id,
            args.source_id,
            args.summary,
            quote=args.quote,
            source_text=source_text,
        )
        save_tree(args.tree, tree)
        print(f"已将来源 {args.source_id} 的证据关联到问题 {args.id}")
        return 0

    if args.questions_action == "status":
        tree = edit_question(tree, args.id, status=args.status)
        save_tree(args.tree, tree)
        print(f"已更新问题 {args.id} 的状态：{args.status}")
        return 0

    rendered = render_markdown(tree)
    if args.questions_action == "show":
        counts = progress_summary(tree)
        print(
            "问题进度："
            f"总计 {counts['total']} 项，待查 {counts['todo']} 项，"
            f"进行中 {counts['in_progress']} 项，已回答 {counts['answered']} 项。"
        )
        sys.stdout.write(rendered)
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(rendered, encoding="utf-8")
    print(f"已导出 Markdown 研究提纲：{args.out}")
    return 0


def _compare(args: argparse.Namespace) -> int:
    run_data = json.loads(args.run.read_text(encoding="utf-8"))
    matrix = compare_run(run_data)
    report = render_html(matrix) if args.format == "html" else render_markdown(matrix)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
        print(f"Wrote {args.format} claim matrix to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(report)
        if report and not report.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _compare_reports(args: argparse.Namespace) -> int:
    if args.dir is None:
        before_path, after_path = Path(args.before_report), Path(args.after_report)
    else:
        from .saved_report_search import load_saved_reports

        before_path, after_path = (
            load_saved_reports(args.dir, run=selector)[0].path
            for selector in (args.before_report, args.after_report)
        )

    if args.out:
        try:
            output_path = args.out.resolve()
            output_exists = args.out.exists()
            overwrites_input = any(
                output_path == path.resolve()
                or (output_exists and path.exists() and args.out.samefile(path))
                for path in (before_path, after_path)
            )
        except (OSError, RuntimeError) as error:
            raise ValueError("无法确认输出路径安全，请检查文件路径和权限") from error
        if overwrites_input:
            raise ValueError("Markdown 输出路径不能覆盖任一输入报告")

    try:
        if args.dir is None:
            comparison = compare_reports(before_path, after_path)
        else:
            from .report_export import compose_report, render_markdown

            before_text, after_text = (
                render_markdown(replace(compose_report(load_saved_run(path)), project_id=""))
                for path in (before_path, after_path)
            )
            comparison = compare_report_texts(
                before_text, after_text, before=before_path, after=after_path
            )
    except FileNotFoundError as error:
        raise ValueError(f"未找到报告文件：{error.filename}") from error
    except UnicodeDecodeError as error:
        raise ValueError("报告文件必须是有效的 UTF-8 文本") from error
    except OSError as error:
        raise ValueError("无法读取报告文件，请检查文件路径和权限") from error
    rendered = format_comparison_markdown(comparison)
    if args.out:
        try:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(rendered, encoding="utf-8")
        except OSError as error:
            raise ValueError(f"无法写入比较结果：{args.out}") from error
        print(f"已导出双报告比较 Markdown：{args.out}")
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _report_matrix(args: argparse.Namespace) -> int:
    try:
        output_path = args.out.resolve()
        output_exists = args.out.exists()
        overwrites_input = any(
            output_path == report_path.resolve()
            or (output_exists and report_path.exists() and args.out.samefile(report_path))
            for report_path in args.reports
        )
    except (OSError, RuntimeError) as error:
        raise ValueError("无法确认输出路径安全，请检查文件路径和权限") from error
    if overwrites_input:
        raise ValueError("Markdown 输出路径不能覆盖输入报告")

    rendered = generate_report_matrix(args.reports)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(rendered, encoding="utf-8")
    print(f"已生成报告矩阵：{args.out}")
    return 0


def _research_reading_pack(args: argparse.Namespace) -> int:
    from .research_reading_pack import render_reading_pack

    report_paths: list[Path] = []
    resolved_reports: list[tuple[Path, Path]] = []
    for report_path in args.reports:
        if not report_path.exists():
            raise ValueError(f"未找到输入报告：{report_path}")
        if not report_path.is_file():
            raise ValueError(f"输入报告不是文件：{report_path}")
        try:
            resolved_path = report_path.resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise ValueError(f"无法确认输入报告路径：{report_path}") from error
        for previous_path, previous_resolved in resolved_reports:
            try:
                is_duplicate = (
                    resolved_path == previous_resolved or report_path.samefile(previous_path)
                )
            except OSError as error:
                raise ValueError(f"无法确认输入报告是否重复：{report_path}") from error
            if is_duplicate:
                raise ValueError(f"输入报告重复：{report_path} 与 {previous_path} 指向同一文件")
        try:
            with report_path.open("rb"):
                pass
        except OSError as error:
            raise ValueError(f"无法读取输入报告，请检查路径和权限：{report_path}") from error
        report_paths.append(report_path)
        resolved_reports.append((report_path, resolved_path))

    try:
        output_resolved = args.out.resolve()
        output_exists = args.out.exists()
        if any(
            output_resolved == report_resolved
            or (output_exists and args.out.samefile(report_path))
            for report_path, report_resolved in resolved_reports
        ):
            raise ValueError("阅读资料包输出路径不能覆盖任何输入报告")
    except (OSError, RuntimeError) as error:
        raise ValueError("无法确认输出路径安全，请检查文件路径和权限") from error

    try:
        rendered = render_reading_pack(report_paths)
    except FileNotFoundError as error:
        raise ValueError(f"无法读取输入报告：{error.filename}") from error
    except UnicodeError as error:
        raise ValueError("输入报告必须是有效的 UTF-8 文本") from error
    except OSError as error:
        raise ValueError("无法读取输入报告，请检查文件路径和权限") from error

    try:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    except OSError as error:
        raise ValueError(f"无法写入阅读资料包：{args.out}") from error
    print(f"已生成研究阅读资料包：{args.out}")
    return 0


def _topic_reader_export(args: argparse.Namespace) -> int:
    from .topic_reader import export_topic_reader

    try:
        output = export_topic_reader(args.reports, args.out, title=args.title)
    except OSError as error:
        path = error.filename or args.out
        raise ValueError(f"无法读取或写入专题阅读册文件：{path}；请检查路径和访问权限") from error
    print(f"已导出专题阅读册：{output}")
    return 0


def _research_source_audit(args: argparse.Namespace) -> int:
    from .research_source_audit import audit_reports, render_markdown

    resolved_reports: list[tuple[Path, Path]] = []
    for report_path in args.reports:
        try:
            resolved_path = report_path.resolve(strict=True)
            is_file = report_path.is_file()
        except FileNotFoundError as error:
            raise ValueError(f"未找到输入报告：{report_path}") from error
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError(f"无法读取输入报告，请检查路径和权限：{report_path}") from error
        if not is_file:
            raise ValueError(f"输入报告不是文件：{report_path}")
        resolved_reports.append((report_path, resolved_path))

    if args.out:
        try:
            output_resolved = args.out.resolve()
            output_exists = args.out.exists()
            overwrites_input = any(
                output_resolved == report_resolved
                or (output_exists and args.out.samefile(report_path))
                for report_path, report_resolved in resolved_reports
            )
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError("无法确认输出路径安全，请检查文件路径和权限") from error
        if overwrites_input:
            raise ValueError("来源核对清单输出路径不能覆盖任何输入报告")

    try:
        result = audit_reports(args.reports)
    except FileNotFoundError as error:
        raise ValueError(f"未找到输入报告：{error.filename}") from error
    except UnicodeError as error:
        raise ValueError("输入报告必须是有效的 UTF-8 文本") from error
    except OSError as error:
        raise ValueError("无法读取输入报告，请检查文件路径和权限") from error

    rendered = render_markdown(result)
    if args.out:
        try:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(rendered, encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise ValueError(f"无法写入来源核对清单：{args.out}") from error
        print(f"已保存研究报告来源核对清单：{args.out}")
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _compare_saved_runs(args: argparse.Namespace) -> int:
    input_paths = (args.before_run, args.after_run)
    runs = []
    for input_path in input_paths:
        try:
            runs.append(load_saved_run(input_path))
        except FileNotFoundError as error:
            raise ValueError(f"未找到研究记录文件：{input_path}") from error
        except UnicodeDecodeError as error:
            raise ValueError(f"研究记录必须是有效的 UTF-8 文本：{input_path}") from error
        except json.JSONDecodeError as error:
            raise ValueError(f"研究记录不是有效的 JSON：{input_path}") from error
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"研究记录格式无效，请检查来源列表及唯一的来源 ID、标题和链接：{input_path}"
            ) from error
        except OSError as error:
            raise ValueError(f"无法读取研究记录文件，请检查路径和权限：{input_path}") from error

    if args.out:
        try:
            output_path = args.out.resolve()
            try:
                args.out.stat()
            except FileNotFoundError:
                output_exists = False
            else:
                output_exists = True
            overwrites_input = any(
                output_path == input_path.resolve()
                or (output_exists and args.out.samefile(input_path))
                for input_path in input_paths
            )
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError("无法确认输出路径安全，请检查文件路径和权限") from error
        if overwrites_input:
            raise ValueError("Markdown 输出路径不能覆盖任一输入研究记录")

    comparison = compare_runs(runs[0], runs[1])
    rendered = format_run_comparison_markdown(comparison)
    if args.out:
        try:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(rendered, encoding="utf-8")
        except OSError as error:
            raise ValueError(f"无法写入比较结果：{args.out}") from error

    sys.stdout.write(rendered)
    if rendered and not rendered.endswith("\n"):
        sys.stdout.write("\n")
    if args.out:
        print(f"已导出研究记录比较 Markdown：{args.out}")
    return 0


def _source_comparison(args: argparse.Namespace) -> int:
    run = json.loads(args.run.read_text(encoding="utf-8"))
    if not isinstance(run, dict):
        raise TypeError("研究项目必须是 JSON 对象")
    sources = run.get("sources", run.get("documents", run.get("results")))
    if not isinstance(sources, list):
        raise TypeError("研究项目必须包含来源列表")

    available_ids = list(
        dict.fromkeys(
            source_id
            for source in sources
            if isinstance(source, dict)
            for source_id in [source.get("id") or source.get("source_id")]
            if isinstance(source_id, str) and source_id
        )
    )
    source_ids = args.source or available_ids
    if len(source_ids) < 2:
        raise ValueError("至少要选择两个来源，项目中至少需要两个来源才能比较")
    if len(source_ids) != len(set(source_ids)):
        raise ValueError("来源 ID 不能重复")

    known_ids = set(available_ids)
    unknown_ids = [source_id for source_id in source_ids if source_id not in known_ids]
    if unknown_ids:
        raise ValueError(f"研究项目中找不到来源 ID：{', '.join(unknown_ids)}")

    matrix = compare_selected_sources(run, source_ids)
    report = render_source_comparison(matrix)
    if args.out:
        if args.out.resolve() == args.run.resolve():
            raise ValueError("Markdown 输出路径不能覆盖研究项目文件")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
        print(f"已导出来源观点对照 Markdown：{args.out}")
    else:
        sys.stdout.write(report)
        if report and not report.endswith("\n"):
            sys.stdout.write("\n")

    print(
        f"已比较 {len(matrix.sources)} 个来源，整理出 {len(matrix.claims)} 个主题。",
        file=sys.stderr,
    )
    return 0


def _claim_matrix(args: argparse.Namespace) -> int:
    if args.claim_matrix_action == "add":
        claim = add_claim(args.run, args.text)
        print(f"已新增主张 {claim.id}：{claim_matrix_path(args.run)}")
        return 0
    if args.claim_matrix_action == "edit":
        claim = edit_claim(args.run, args.claim_id, args.text)
        print(f"已更新主张 {claim.id}：{claim_matrix_path(args.run)}")
        return 0
    if args.claim_matrix_action == "link":
        link_evidence(args.run, args.claim_id, args.source_id, args.direction)
        print(f"已将来源 {args.source_id} 以“{args.direction}”方向关联到主张 {args.claim_id}")
        return 0

    rendered = render_saved_claim_matrix(args.run)
    if args.claim_matrix_action == "export" and args.out:
        protected_paths = {args.run.resolve(), claim_matrix_path(args.run).resolve()}
        if args.out.resolve() in protected_paths:
            raise ValueError("Markdown 输出路径不能覆盖研究项目或主张矩阵数据")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已导出主张证据对照表：{args.out}")
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _source_matrix(args: argparse.Namespace) -> int:
    from .source_matrix.core import (
        edit_source,
        filter_matrix,
        load_matrix,
        matrix_path,
        save_matrix,
    )
    from .source_matrix.render import render_csv, render_markdown

    run = json.loads(args.run.read_text(encoding="utf-8"))
    if args.source_matrix_action == "set":
        if args.viewpoint is None and args.evidence is None and args.note is None:
            raise ValueError("至少要指定 --viewpoint、--evidence 或 --note 之一")
        matrix = load_matrix(args.run, run)
        matrix = edit_source(
            matrix,
            args.source_id,
            viewpoint=args.viewpoint,
            evidence=args.evidence,
            notes=args.note,
        )
        save_matrix(args.run, matrix)
        print(f"已更新来源 [{args.source_id}] 的观点、证据或备注：{matrix_path(args.run)}")
        return 0

    matrix = load_matrix(args.run, run, source_ids=args.source or None)
    if args.viewpoint is not None:
        matrix = filter_matrix(matrix, viewpoint=args.viewpoint)
    rendered = (
        render_csv(matrix)
        if args.format == "csv"
        else render_markdown(matrix)
    )
    if args.out:
        protected_paths = {args.run.resolve(), matrix_path(args.run).resolve()}
        if args.out.resolve() in protected_paths:
            raise ValueError("对照表输出路径不能覆盖研究项目或来源矩阵备注文件")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8", newline="")
        print(f"已导出来源对照表（{args.format}）：{args.out}", file=sys.stderr)
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _source_evidence_matrix(args: argparse.Namespace) -> int:
    protected_paths = {args.run.resolve()}
    if args.questions is not None:
        protected_paths.add(args.questions.resolve())
    if args.out is not None and args.out.resolve() in protected_paths:
        raise ValueError("Markdown 输出路径不能覆盖研究项目或问题树文件")

    run = json.loads(args.run.read_text(encoding="utf-8"))
    question_tree = (
        json.loads(args.questions.read_text(encoding="utf-8"))
        if args.questions is not None
        else None
    )

    from .source_evidence_matrix.core import build_matrix
    from .source_evidence_matrix.render import render_markdown

    matrix = build_matrix(run, question_tree)
    rendered = render_markdown(matrix)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已导出来源证据矩阵：{args.out}")
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _bibliography(args: argparse.Namespace) -> int:
    if args.bibliography_action == "preview":
        print(preview_run(args.run, args.overrides))
        return 0
    result = export_run(args.run, args.format, args.out, args.overrides)
    if args.out is None:
        sys.stdout.write(result)
        if result and not result.endswith("\n"):
            sys.stdout.write("\n")
        return 0

    print(f"已导出 {args.format} 参考文献：{args.out}")
    print(f"来源编号对照表：{result}")
    return 0


def _literature_attachments(values: list[str]) -> dict[str, Path]:
    attachments = {}
    for value in values:
        key, separator, path = value.partition("=")
        if not separator or not key.strip() or not path.strip():
            raise ValueError("--attachment 格式应为 KEY=PATH")
        attachments[key.strip()] = Path(path.strip())
    return attachments


def _literature_content_label(value: str) -> str:
    return {
        "abstract": "摘要",
        "full_text": "全文",
        "local_text": "本地文本附件",
        "full_text_completeness_unverified": "附件是否为全文未核实",
        "metadata": "题录",
    }.get(value, value)


def _literature_preview(args: argparse.Namespace) -> int:
    from .literature_review import load_library, preview_library

    entries = load_library(args.bibtex, _literature_attachments(args.attachment))
    preview = preview_library(entries)
    items = preview["entries"]
    with_abstract = sum("abstract" in item["available_content"] for item in items)
    with_attachment = sum(
        bool({"local_text", "full_text"} & set(item["available_content"]))
        for item in items
    )
    metadata_only = sum(not item["available_content"] for item in items)
    print(
        f"文献条目 {len(items)} 条，含摘要 {with_abstract} 条，"
        f"含本地文本附件 {with_attachment} 条，仅有题录 {metadata_only} 条"
    )
    for entry in items:
        authors = entry["authors"]
        if isinstance(authors, list):
            authors = ", ".join(authors)
        print(f"\n[{entry['key']}] {entry['title']}")
        if authors:
            print(f"  作者 {authors}")
        if entry.get("year"):
            print(f"  年份 {entry['year']}")
        available = "、".join(
            _literature_content_label(item) for item in entry["available_content"]
        ) or "无可读内容"
        missing = "、".join(
            _literature_content_label(item) for item in entry["missing_content"]
        ) or "无"
        print(f"  可用内容 {available}")
        print(f"  缺失资料 {missing}")
    return 0


def _literature_create(args: argparse.Namespace) -> int:
    from .literature_review import (
        export_bibtex,
        generate_review,
        load_library,
        render_review_markdown,
        review_citation_keys,
    )

    attachments = _literature_attachments(args.attachment)
    entries = load_library(args.bibtex, attachments)
    review = generate_review(args.question, entries)
    selected_keys = list(dict.fromkeys(args.select)) or review_citation_keys(review)
    known_keys = {entry["key"] for entry in entries}
    unknown_keys = [key for key in selected_keys if key not in known_keys]
    if unknown_keys:
        raise ValueError(f"文献库中不存在这些引文键 {', '.join(unknown_keys)}")

    bibtex_path = args.bibtex_out or args.out.with_name(
        f"{args.out.stem}.selected.bib"
    )
    output_paths = {args.out.resolve(), bibtex_path.resolve()}
    if len(output_paths) != 2:
        raise ValueError("综述 Markdown 与选中文献 BibTeX 必须使用不同路径")
    input_paths = {args.bibtex.resolve(), *(path.resolve() for path in attachments.values())}
    if output_paths & input_paths:
        raise ValueError("输出路径不能覆盖 BibTeX 输入文件或本地文本附件")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    bibtex_path.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_review_markdown(review), encoding="utf-8")
    bibtex_path.write_text(export_bibtex(entries, selected_keys), encoding="utf-8")
    print(f"已生成综述 {args.out}")
    print(f"已导出 {len(selected_keys)} 条引用文献到 {bibtex_path}")
    return 0


def _literature(args: argparse.Namespace) -> int:
    if args.literature_action == "preview":
        return _literature_preview(args)
    return _literature_create(args)


def _decision(args: argparse.Namespace) -> int:
    output = build_board(args.run, args.criteria, args.out, args.edits)
    print(f"Created decision board: {output}")
    return 0


def _decision_matrix(args: argparse.Namespace) -> int:
    from . import decision_matrix
    from .providers import analyze_source

    if args.decision_matrix_action == "create":
        if not configured():
            raise ValueError("Set OPENAI_API_KEY to use the configured research provider")

        criteria_value = json.loads(args.criteria.read_text(encoding="utf-8"))
        criteria = (
            criteria_value.get("criteria")
            if isinstance(criteria_value, dict)
            else criteria_value
        )
        if not isinstance(criteria, list) or not criteria:
            raise ValueError("criteria file must contain a non-empty criteria array")
        options = [option.strip() for option in args.option]
        if any(not option for option in options):
            raise ValueError("option names must contain text")

        run = load_saved_run(args.run)
        matrix = decision_matrix.build_matrix(run, options, criteria, analyze_source)
        matrix_path = args.matrix or args.run.with_name(
            f"{args.run.stem}.decision-matrix.json"
        )
        markdown_path = args.markdown or matrix_path.with_suffix(".md")
        html_path = args.html or matrix_path.with_suffix(".html")
        output_paths = {matrix_path.resolve(), markdown_path.resolve(), html_path.resolve()}
        if len(output_paths) != 3:
            raise ValueError("matrix, Markdown, and HTML paths must be different files")
        if output_paths & {args.run.resolve(), args.criteria.resolve()}:
            raise ValueError("output paths must not overwrite the saved run or criteria file")

        decision_matrix.save_matrix(matrix_path, matrix)
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(decision_matrix.render_markdown(matrix), encoding="utf-8")
        html_path.write_text(decision_matrix.render_html(matrix), encoding="utf-8")
        print(f"Saved editable matrix: {matrix_path}")
        print(f"Wrote Markdown table: {markdown_path}")
        print(f"Wrote HTML view: {html_path}")
        return 0

    matrix_path = args.matrix
    matrix = decision_matrix.load_matrix(matrix_path)
    markdown_path = args.markdown or matrix_path.with_suffix(".md")
    html_path = args.html or matrix_path.with_suffix(".html")
    output_paths = {matrix_path.resolve(), markdown_path.resolve(), html_path.resolve()}
    if len(output_paths) != 3:
        raise ValueError("matrix, Markdown, and HTML paths must be different files")
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(decision_matrix.render_markdown(matrix), encoding="utf-8")
    html_path.write_text(decision_matrix.render_html(matrix), encoding="utf-8")
    print(f"Wrote Markdown table: {markdown_path}")
    print(f"Wrote HTML view: {html_path}")
    return 0


def _compare_options(args: argparse.Namespace) -> int:
    if not configured():
        raise ValueError("请先配置 OPENAI_API_KEY；未调用模型，选型表尚未生成")
    from .decision_tables import build_table, save_table
    from .providers import analyze_source

    try:
        value = json.loads(args.input.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"输入文件不是有效的 JSON：{args.input}") from error
    if args.input.resolve() == args.out.resolve():
        raise ValueError("输出路径不能覆盖输入文件")
    if not isinstance(value, dict):
        raise TypeError("输入文件顶层必须是 JSON 对象")

    table = build_table(value, fetch_source, analyze_source)
    save_table(args.out, table)
    print(f"已抓取并核对 {len(table['options'])} 个候选方案，共整理 {len(table['cells'])} 个资料单元格。")
    print(f"已保存可编辑决策文件：{args.out}")
    print("请先核对事实，再填写比较项权重和各单元格评分；权重与评分不会由模型代填。")
    return 0


def _export_decision(args: argparse.Namespace) -> int:
    from .decision_tables import load_table, render_decision_report

    if args.decision.resolve() == args.out.resolve():
        raise ValueError("报告路径不能覆盖决策 JSON 文件")
    report = render_decision_report(load_table(args.decision))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(f"已导出 Markdown 决策报告：{args.out}")
    return 0


def _show_answer(answer: Answer) -> None:
    print(render_answer(answer))


def _ask(args: argparse.Namespace) -> int:
    session = (
        load_followup_transcript(args.run, args.resume)
        if args.resume
        else load_followup_session(args.run)
    )
    if args.question:
        _show_answer(session.ask(args.question))
    else:
        print("Ask a follow-up question, use 'open N' to reopen a cited passage, or 'quit' to finish.")
        while True:
            command = input("ask> ").strip()
            if command.lower() in {"quit", "exit"}:
                break
            if command.lower().startswith("open "):
                number = int(command.split(maxsplit=1)[1])
                for passage in session.open_source(number):
                    print(
                        f"\n[{passage.source_number}:p{passage.passage_number}] "
                        f"{passage.title} — {passage.url}"
                    )
                    print(f"> {passage.text}")
                continue
            if command.lower().startswith("export "):
                output = session.export_markdown(Path(command.split(maxsplit=1)[1]))
                print(f"Exported Markdown transcript: {output}")
                continue
            if command:
                _show_answer(session.ask(command))
    if args.export:
        output = session.export_markdown(args.export)
        print(f"Exported Markdown transcript: {output}")
    return 0


def _brief_export(args: argparse.Namespace) -> int:
    from .brief_export import compose_brief, render_html, render_markdown

    if args.output and args.output.resolve() == args.run.resolve():
        raise ValueError("简报输出路径不能覆盖研究项目文件")

    run_data = json.loads(args.run.read_text(encoding="utf-8"))
    brief = compose_brief(
        run_data,
        title=args.title,
        sections=args.section,
        source_ids=args.source_ids,
    )
    rendered = render_html(brief) if args.format == "html" else render_markdown(brief)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        format_name = "HTML" if args.format == "html" else "Markdown"
        print(f"已导出{format_name}简报：{args.output}", file=sys.stderr)
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _reading_brief(args: argparse.Namespace) -> int:
    from .reading_brief import compose_reading_brief, render_markdown

    output = args.out or args.run.with_name(f"{args.run.stem}.reading-brief.md")
    if output.resolve() == args.run.resolve():
        raise ValueError("阅读简报输出路径不能覆盖研究项目文件")
    brief = compose_reading_brief(args.run, args.topic)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_markdown(brief), encoding="utf-8")
    print(f"已导出阅读简报：{output}")
    return 0


def _record_report_generation(project_path: Path, output: Path, format_name: str) -> None:
    from .research_timeline import record_project_event

    project = json.loads(project_path.read_text(encoding="utf-8"))
    if not isinstance(project, dict):
        raise TypeError("研究项目必须是 JSON 对象")
    sources = project.get("sources", [])
    if not isinstance(sources, list):
        sources = []
    source_ids = [
        str(source["id"])
        for source in sources
        if isinstance(source, dict)
        and source.get("id")
    ]
    try:
        artifact = output.resolve().relative_to(project_path.parent.resolve()).as_posix()
    except ValueError:
        artifact = None
    record_project_event(
        project_path,
        "报告生成",
        f"生成{format_name}研究报告：{output.name}",
        source_ids,
        artifact=artifact,
    )


def _report_export(args: argparse.Namespace) -> int:
    from .report_export import (
        compose_report,
        missing_source_fields,
        render_html,
        render_markdown,
    )

    project = json.loads(args.project.read_text(encoding="utf-8"))
    for source in missing_source_fields(project):
        missing = "、".join(source["missing"])
        label = source.get("title") or source.get("id") or "未命名来源"
        print(f"来源字段提示：{label} 缺少{missing}", file=sys.stderr)

    suffix = "html" if args.format == "html" else "md"
    output = args.out or args.project.with_name(f"{args.project.stem}.report.{suffix}")
    if output.resolve() == args.project.resolve():
        raise ValueError("报告输出路径不能覆盖研究项目文件")

    report = compose_report(
        project,
        title=args.title,
        include_evidence=args.evidence == "include",
    )
    rendered = render_html(report) if args.format == "html" else render_markdown(report)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    format_name = "HTML" if args.format == "html" else "Markdown"
    _record_report_generation(args.project, output, format_name)
    print(f"已导出{format_name}研究报告：{output}")
    return 0


def _format_report_evidence_source(source: Any) -> str:
    from .report_evidence_reader import NO_SAVED_EXCERPT

    lines = [
        f"引用 [{source.number}]",
        f"标题：{source.title}",
        f"来源 ID：{source.source_id}",
        f"URL：{source.url}",
    ]
    location = ""
    if source.filename and source.physical_page is not None:
        location = f"{source.filename}，第 {source.physical_page} 页"
    elif source.filename:
        location = source.filename
    elif source.physical_page is not None:
        location = f"第 {source.physical_page} 页"
    if location:
        lines.append(f"已保存位置：{location}")
    if source.excerpt:
        lines.extend(("原文：", source.excerpt))
    if source.saved_evidence:
        lines.append("已保存证据摘录：")
        for evidence in source.saved_evidence:
            evidence_location = ""
            if evidence.filename and evidence.physical_page is not None:
                evidence_location = f"（{evidence.filename}，第 {evidence.physical_page} 页）"
            elif evidence.filename:
                evidence_location = f"（{evidence.filename}）"
            elif evidence.physical_page is not None:
                evidence_location = f"（第 {evidence.physical_page} 页）"
            lines.append(f"{evidence_location}{evidence.text}")
    if not source.excerpt and not source.saved_evidence:
        lines.extend(("原文：", NO_SAVED_EXCERPT))
    return "\n".join(lines)


def _format_report_evidence_item(item: Any, label: str) -> str:
    citations = "、".join(f"[{number}]" for number in item.source_numbers) or "无"
    return f"{label} [{item.number}]\n内容：{item.text}\n关联引用：{citations}"


def _report_evidence(args: argparse.Namespace) -> int:
    from .report_evidence_reader import load_report_evidence

    reader = load_report_evidence(args.path)
    if args.citation is not None:
        print(_format_report_evidence_source(reader.citation(args.citation)))
        return 0

    if args.conclusion is not None:
        item = reader.conclusion(args.conclusion)
        sections = [_format_report_evidence_item(item, "结论")]
        sections.extend(
            _format_report_evidence_source(source)
            for source in reader.evidence_for_conclusion(args.conclusion)
        )
        print("\n\n".join(sections))
        return 0

    if args.finding is not None:
        item = reader.finding(args.finding)
        sections = [_format_report_evidence_item(item, "发现")]
        sections.extend(
            _format_report_evidence_source(source)
            for source in reader.evidence_for_finding(args.finding)
        )
        print("\n\n".join(sections))
        return 0

    sections = ["结论"]
    sections.extend(
        f"[{item.number}] {item.text}（引用："
        f"{'、'.join(f'[{number}]' for number in item.source_numbers) or '无'}）"
        for item in reader.conclusions
    )
    sections.append("\n发现")
    sections.extend(
        f"[{item.number}] {item.text}（引用："
        f"{'、'.join(f'[{number}]' for number in item.source_numbers) or '无'}）"
        for item in reader.findings
    )
    sections.append("\n引用")
    sections.extend(
        f"[{source.number}] {source.title}（来源 ID：{source.source_id}）"
        for source in reader.sources
    )
    print("\n".join(sections))
    return 0


def _evidence_export(args: argparse.Namespace) -> int:
    from .evidence_table_export import build_evidence_table, render_evidence_table
    from .report_evidence_reader import load_report_evidence

    reader = load_report_evidence(args.project)
    rows = build_evidence_table(reader, section=args.section, status=args.status)
    rendered = render_evidence_table(rows, format=args.format)
    suffix = "csv" if args.format == "csv" else "md"
    output = args.out or args.project.with_name(f"{args.project.stem}.evidence.{suffix}")
    same_path = output.resolve() == args.project.resolve()
    same_file = output.exists() and args.project.exists() and output.samefile(args.project)
    if same_path or same_file:
        raise ValueError("证据清单输出路径不能覆盖研究项目文件")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    format_name = "CSV" if args.format == "csv" else "Markdown"
    print(f"已导出{format_name}证据清单：{output}（{len(rows)} 条）")
    return 0


def _report_search_relative_path(report_path: Path, directory: Path) -> str:
    report_directory = directory.resolve()
    try:
        return report_path.relative_to(report_directory).as_posix()
    except ValueError:
        return Path(os.path.relpath(report_path, report_directory)).as_posix()


def _report_search_output_conflicts(output: Path, directory: Path, matches: Sequence[Any]) -> bool:
    output_path = output.resolve()
    report_paths = {Path(match.path).resolve() for match in matches}
    if directory.is_dir():
        for candidate in directory.rglob("*"):
            if candidate.suffix.lower() not in {".json", ".md", ".markdown"}:
                continue
            try:
                resolved = candidate.resolve(strict=True)
            except (OSError, RuntimeError, ValueError):
                continue
            if resolved.is_file():
                report_paths.add(resolved)

    if output_path in report_paths:
        return True
    return any(
        output.exists() and report_path.exists() and output.samefile(report_path)
        for report_path in report_paths
    )


def _report_search_markdown(
    keyword: str,
    matches: Sequence[Any],
    output: Path,
    no_hit_message: str | None = None,
) -> str:
    lines = ["# 报告搜索结果", "", f"关键词：{keyword}"]
    if not matches:
        if no_hit_message:
            lines.extend(("", no_hit_message))
        return "\n".join(lines) + "\n"

    output_directory = output.resolve().parent
    for index, match in enumerate(matches, start=1):
        report_path = Path(match.path).resolve()
        relative_path = Path(os.path.relpath(report_path, output_directory)).as_posix()
        link_target = quote(relative_path, safe="/-._~")
        link_label = relative_path.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        line_number = int(match.line_number)
        section = str(match.section).strip()
        lines.extend(
            (
                "",
                f"## 命中 {index}",
                f"- 报告链接：[{link_label}#L{line_number}]({link_target}#L{line_number})",
                f"- 路径：{report_path}",
                f"- 章节：{section}",
                f"- 行号：{line_number}",
                "- 上下文：",
            )
        )
        lines.extend(f"  > {context_line}" for context_line in (match.context.splitlines() or [""]))
        lines.extend(
            f"- 来源：{clue}"
            for clue in (match.source_clues or ("该片段未关联来源链接。",))
        )
    return "\n".join(lines) + "\n"


def _report_search(args: argparse.Namespace) -> int:
    from .saved_report_search import load_saved_reports, search_saved_reports

    search_options: dict[str, Any] = {}
    if args.run is not None:
        search_options["run"] = args.run
    if args.limit is not None:
        if args.limit < 1:
            raise ValueError("--limit 必须是正整数")
        search_options["limit"] = args.limit
    if args.context < 0:
        raise ValueError("--context 必须是非负整数")
    if args.context != 1:
        search_options["context_lines"] = args.context
    matches = search_saved_reports(args.dir, args.keyword, **search_options)
    no_hit_message = None
    if not matches:
        markdown_reports_exist = any(
            path.suffix.casefold() in {".md", ".markdown"}
            for path in args.dir.rglob("*")
        )
        if args.run is not None or load_saved_reports(args.dir) or markdown_reports_exist:
            no_hit_message = "未找到匹配内容。"
        else:
            no_hit_message = "报告目录中没有可搜索的研究记录。"
        print(no_hit_message)
        if args.out is None:
            return 0

    if args.out is not None:
        if _report_search_output_conflicts(args.out, args.dir, matches):
            raise ValueError("搜索结果输出路径不能覆盖报告文件")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            _report_search_markdown(args.keyword, matches, args.out, no_hit_message),
            encoding="utf-8",
        )
        print(f"已导出Markdown搜索结果：{args.out}（{len(matches)} 条）")
    if not matches:
        return 0

    evidence_options = {
        "结论": "--conclusion",
        "发现": "--finding",
        "引用": "--citation",
    }
    for match in matches:
        report_path = Path(match.path).resolve()
        section = str(match.section).strip()
        evidence_option = evidence_options.get(section)
        if not match.is_markdown and evidence_option is None and section != "标题":
            raise ValueError(f"无法为报告章节 {section!r} 生成 report-evidence 命令")
        citation_numbers = match.citation_numbers
        if section == "引用" and not citation_numbers:
            citation_numbers = (match.number,)
        report_title = match.report_title
        print(f"研究标题：{report_title or report_path.stem}")
        print(f"记录ID：{match.run_id or report_path.stem}")
        if match.title:
            print(f"标题：{match.title}")
        print(f"路径：{report_path}")
        relative_path = _report_search_relative_path(report_path, args.dir)
        print(f"相对路径：{relative_path}")
        print(f"行号：{match.line_number}")
        if match.is_markdown:
            print(f"章节：{section}")
        else:
            position = section if section == "标题" else f"{section} [编号 {match.number}]"
            print(f"位置：{position}")
        display_context = match.context.strip("\r\n")
        print(f"原文：{display_context}")
        for clue in match.source_clues or ("该片段未关联来源链接。",):
            print(f"来源：{clue}")
        if not match.is_markdown and citation_numbers:
            print("条目引用：" + "、".join(f"[{number}]" for number in citation_numbers))
            for citation_number in citation_numbers:
                print(
                    f"查看引用 [{citation_number}]：deep-research report-evidence "
                    f"{shlex.quote(str(report_path))} --citation {citation_number}"
                )
        elif not match.is_markdown:
            print("条目引用：该片段未标注引用")
        if not match.is_markdown and evidence_option is not None and section != "引用":
            print(
                f"查看证据：deep-research report-evidence {shlex.quote(str(report_path))} "
                f"{evidence_option} {match.number}"
            )
        print()
    return 0


def _report_catalog(args: argparse.Namespace) -> int:
    entries = list_reports(
        args.directory,
        start_date=args.from_date,
        end_date=args.to_date,
        tags=args.tag,
        keyword=args.keyword,
    )
    sys.stdout.write(format_report_catalog(entries))
    return 0


def _render_project_html(args: argparse.Namespace) -> str:
    from .report_html_export import render_project_html

    try:
        project = json.loads(args.project.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"研究项目 JSON 格式无效：{args.project}"
            f"（第 {error.lineno} 行，第 {error.colno} 列）"
        ) from error
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(
            f"无法读取研究项目：{args.project}；请检查路径和 UTF-8 编码"
        ) from error
    if not isinstance(project, dict):
        raise TypeError("研究项目必须是 JSON 对象")

    source_records = next(
        (project[key] for key in ("sources", "documents", "results") if key in project),
        None,
    )
    if source_records == []:
        raise ValueError("研究项目尚未保存来源，无法生成带引用的 HTML 报告")

    rendered, missing = render_project_html(
        project,
        title=args.title,
        include_evidence=args.evidence == "include",
    )
    for source in missing:
        fields = "、".join(source["missing"])
        label = source.get("title") or source.get("id") or "未命名来源"
        print(f"来源字段提示：{label} 缺少{fields}", file=sys.stderr)
    return rendered


def _report_html_export(args: argparse.Namespace) -> int:
    source = args.project
    is_markdown = source.suffix.lower() in {".md", ".markdown"}
    output = args.out or source.with_suffix(".html" if is_markdown else ".report.html")
    protected_inputs = [(source, "原始 Markdown 报告" if is_markdown else "研究项目文件")]
    if args.sources is not None:
        protected_inputs.append((args.sources, "来源项目文件"))
    for input_path, label in protected_inputs:
        if output.resolve() == input_path.resolve() or (
            output.exists() and input_path.exists() and output.samefile(input_path)
        ):
            raise ValueError(f"HTML 报告输出路径不能覆盖{label}")

    if is_markdown:
        from .offline_report_site import render_markdown_html

        if args.evidence == "omit":
            raise ValueError("--evidence omit 仅适用于 JSON 研究项目，请移除此选项")
        try:
            markdown = source.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            raise ValueError(
                f"无法读取 Markdown 报告：{source}；请检查路径和 UTF-8 编码"
            ) from error
        if args.sources is None:
            rendered = render_markdown_html(markdown, title=args.title)
        else:
            from .report_html_export import render_markdown_with_sources

            rendered, missing, warnings = render_markdown_with_sources(
                source,
                args.sources,
                title=args.title,
            )
            for source_metadata in missing:
                fields = "、".join(source_metadata["missing"])
                label = source_metadata.get("title") or source_metadata.get("id") or "未命名来源"
                print(f"来源字段提示：{label} 缺少{fields}", file=sys.stderr)
            for warning in warnings:
                print(f"来源摘录提示：{warning}", file=sys.stderr)
    else:
        if args.sources is not None:
            raise ValueError("--sources 仅适用于 Markdown 报告")
        rendered = _render_project_html(args)

    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
    except OSError as error:
        raise ValueError(f"无法写入 HTML 报告：{output}；请检查路径和写入权限") from error
    print(f"已导出离线 HTML 研究报告：{output}")
    return 0


def _report_bookmarks(args: argparse.Namespace) -> int:
    from .source_bookmarks import extract_markdown_bookmarks, render_netscape_html

    report = args.report
    output = args.out or report.with_name(f"{report.stem}.bookmarks.html")
    try:
        overwrites_report = output.resolve() == report.resolve() or (
            output.exists() and report.exists() and output.samefile(report)
        )
    except (OSError, RuntimeError) as error:
        raise ValueError("无法确认书签输出路径安全，请检查文件路径和权限") from error
    if overwrites_report:
        raise ValueError("书签输出路径不能覆盖原始 Markdown 报告")

    try:
        markdown = report.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"无法读取 Markdown 报告：{report}；请检查路径和 UTF-8 编码") from error

    rendered = render_netscape_html(
        extract_markdown_bookmarks(markdown),
        title=args.title,
    )
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
    except OSError as error:
        raise ValueError(f"无法写入书签 HTML：{output}；请检查路径和写入权限") from error
    print(f"已导出浏览器来源书签：{output}")
    return 0


def _report_pdf_export(args: argparse.Namespace) -> int:
    from .report_export import compose_report, missing_source_fields
    from .report_pdf_export import export_pdf

    project = json.loads(args.project.read_text(encoding="utf-8"))
    missing = missing_source_fields(project)
    for source in missing:
        fields = "、".join(source["missing"])
        label = source.get("title") or source.get("id") or "未命名来源"
        print(f"来源字段提示：{label} 缺少{fields}", file=sys.stderr)

    output = args.out or args.project.with_name(f"{args.project.stem}.report.pdf")
    if output.resolve() == args.project.resolve():
        raise ValueError("PDF 输出路径不能覆盖研究项目文件")

    report = compose_report(
        project,
        title=args.title,
        include_evidence=args.evidence == "include",
    )
    pages = export_pdf(report, output, missing_fields=missing)
    _record_report_generation(args.project, output, "PDF")
    print(f"已导出 PDF 研究报告：{output}（{pages} 页）")
    return 0


def _report_site(args: argparse.Namespace) -> int:
    from .offline_report_site import export_report_site

    output = args.out or args.run.with_name(f"{args.run.stem}.site.html")
    try:
        output = export_report_site(
            args.run,
            output,
            report_path=args.report,
            sections=args.section,
            title=args.title,
        )
    except OSError as error:
        path = error.filename or output
        raise ValueError(f"无法读取或写入文件：{path}；请检查路径和访问权限") from error
    _record_report_generation(args.run, output, "离线网页")
    print(f"已导出离线阅读网页：{output}")
    print("双击 HTML 文件即可离线搜索、浏览章节和跳转来源；访问原文链接需要联网。")
    return 0


def _citations(args: argparse.Namespace) -> int:
    from .citation_check.core import _valid_url
    from .citation_index import build_citation_index, render_export, render_markdown

    try:
        markdown = args.report.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"无法读取 Markdown 报告：{args.report}；请检查路径和 UTF-8 编码") from error

    sidecar_path = args.report.with_name(args.report.name + ".sources.json")
    project_path = args.project or sidecar_path
    project = None
    if args.project or project_path.exists():
        try:
            project = json.loads(project_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as error:
            raise ValueError(f"无法读取来源文件：{project_path}；请检查路径和 UTF-8 编码") from error
        except json.JSONDecodeError as error:
            raise ValueError(
                f"来源文件 JSON 格式无效：{project_path}（第 {error.lineno} 行，第 {error.colno} 列）"
            ) from error
        if not isinstance(project, dict):
            raise TypeError("研究项目必须是 JSON 对象")

    entries = build_citation_index(markdown, project)
    if args.format == "markdown":
        rendered = render_markdown(entries, args.report.name)
    else:
        rendered = render_export(entries, args.format)
        for entry in entries:
            number = entry.occurrences[0].number
            missing = []
            if not entry.title:
                missing.append("标题")
            if not _valid_url(entry.url):
                missing.append("链接")
            if not entry.authors:
                missing.append("作者")
            if not entry.year:
                missing.append("年份")
            if not entry.title and not _valid_url(entry.url):
                print(
                    f"来源字段提示：[{number}] 未识别来源，已跳过（缺少标题和有效链接）",
                    file=sys.stderr,
                )
            elif missing:
                print(
                    f"来源字段提示：[{number}] 未提供{'、'.join(missing)}，仅导出已有字段",
                    file=sys.stderr,
                )

    if not args.out:
        sys.stdout.write(rendered)
        return 0

    output = args.out.resolve()
    for path in {args.report, project_path, sidecar_path}:
        if output == path.resolve() or (
            output.exists() and path.exists() and output.samefile(path)
        ):
            raise ValueError("导出文件不能覆盖输入报告或来源文件")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(rendered, encoding="utf-8")
    label = {"markdown": "引用阅读清单", "bibtex": "BibTeX 引用", "ris": "RIS 引用"}[args.format]
    if args.format == "ris":
        count = sum(bool(entry.title or _valid_url(entry.url)) for entry in entries)
        print(f"已导出 {count} 条 RIS 引用：{args.out}")
    else:
        print(f"已导出{label}：{args.out}")
    return 0


def _render_citation_reading(citation) -> str:
    lines = [f"[{citation.number}] {citation.title}"]
    if citation.url:
        lines.append(f"来源链接：{citation.url}")
    else:
        lines.append("来源链接：未提供")

    if citation.status == "unresolved":
        lines.append("来源状态：未能唯一匹配报告引用与已保存来源；未显示其他来源原文。")
    elif citation.status == "missing":
        lines.append("原文状态：未保存原文。")
    elif citation.status == "summary_only":
        lines.append("原文状态：未保存原文；仅有摘要（非原文）。")
    elif citation.evidence and all(
        evidence.origin.startswith("保存摘录") for evidence in citation.evidence
    ):
        lines.append("原文状态：仅保存摘录，未保存可定位的原文。")
    else:
        lines.append("原文状态：已保存证据。")

    for passage in citation.passages:
        location = (
            f"第 {passage.line} 行"
            if passage.line == passage.end_line
            else f"第 {passage.line}–{passage.end_line} 行"
        )
        chapter = f"（{passage.chapter}，{location}）" if passage.chapter else f"（{location}）"
        lines.append(f"报告段落{chapter}：\n{passage.text}")

    for evidence in citation.evidence:
        if not evidence.matched and evidence.origin in {
            "保存原文",
            "本地快照原文",
            "保存的分页原文",
        }:
            lines.append("原文定位：未能定位到报告对应片段；以下仅显示该来源原文开头。")
        lines.append(f"{evidence.origin}：")
        if evidence.before:
            lines.append(f"……{evidence.before}")
        lines.append(evidence.text)
        if evidence.after:
            lines.append(f"{evidence.after}……")

    return "\n".join(lines)


def _citation_read(args: argparse.Namespace) -> int:
    from .citation_reader import load_citation_reader

    reader = load_citation_reader(args.report, run_path=args.run)
    if args.list_citations or not args.number:
        citations = reader.citations
    else:
        citations = tuple(reader.citation(number) for number in args.number)

    if not citations:
        print("报告正文中没有可查询的引用编号。")
        return 0

    sys.stdout.write("\n\n".join(_render_citation_reading(citation) for citation in citations))
    sys.stdout.write("\n")
    return 0


def _citation_check(args: argparse.Namespace) -> int:
    from .citation_check import check_report, render_markdown

    if args.timeout <= 0:
        raise ValueError("网页检查超时必须大于 0 秒")
    if args.out and args.out.resolve() in {args.project.resolve(), args.report.resolve()}:
        raise ValueError("核对清单输出路径不能覆盖研究项目或待检查报告")

    result = check_report(args.report, run_path=args.project, timeout=args.timeout)
    rendered = render_markdown(result)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已导出引用核对清单：{args.out}")
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _citation_link_check(args: argparse.Namespace) -> int:
    from .citation_link_check import check_report_links, render_markdown

    if args.out:
        output = args.out.resolve()
        for input_path, label in ((args.project, "研究项目"), (args.report, "待检查报告")):
            if input_path is None:
                continue
            if output == input_path.resolve() or (
                output.exists() and input_path.exists() and output.samefile(input_path)
            ):
                raise ValueError(f"检查清单输出路径不能覆盖{label}")

    result = check_report_links(args.report, run_path=args.project, timeout=args.timeout)
    rendered = render_markdown(result)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已导出引用链接检查清单：{args.out}")
        print(
            f"共检查 {result.checked_count} 个不同链接："
            f"可访问 {result.count('accessible')} 个、"
            f"明确失效 {result.count('clearly_broken')} 个、"
            f"需要身份验证 {result.count('authentication_required')} 个、"
            f"访问受限 {result.count('restricted')} 个、"
            f"请求失败 {result.count('request_failed')} 个（状态不确定，暂时无法判断）。"
        )
    else:
        sys.stdout.write(rendered)
        if rendered and not rendered.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def _citation_audit(args: argparse.Namespace) -> int:
    from .citation_check import audit_report
    from .citation_check.audit import render_markdown

    if args.out:
        output = args.out.resolve()
        if output == args.report.resolve() or (
            output.exists() and args.report.exists() and output.samefile(args.report)
        ):
            raise ValueError("检查结果不能覆盖待检查报告")
    result = audit_report(args.report)
    rendered = render_markdown(result)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已保存引用编号检查结果：{args.out}")
    else:
        sys.stdout.write(rendered)
    return 1 if result.issues else 0


def _source_coverage(args: argparse.Namespace) -> int:
    from .source_coverage import check_source_coverage, render_source_coverage_markdown

    if args.out:
        output = args.out.resolve()
        for input_path in (args.report, args.sources):
            if output == input_path.resolve() or (
                output.exists() and input_path.exists() and output.samefile(input_path)
            ):
                raise ValueError("检查结果不能覆盖报告或研究项目")

    result = check_source_coverage(args.report, args.sources)
    rendered = render_source_coverage_markdown(result)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已保存来源覆盖检查结果：{args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


def _claim_source_coverage(args: argparse.Namespace) -> int:
    from .report_evidence_reader import load_report_evidence
    from .source_coverage import render_claim_source_coverage

    if args.out:
        output = args.out.resolve()
        if output == args.project.resolve() or (
            output.exists() and args.project.exists() and output.samefile(args.project)
        ):
            raise ValueError("检查结果不能覆盖研究项目")

    reader = load_report_evidence(args.project)
    rendered = render_claim_source_coverage(reader)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已保存结论来源覆盖检查结果：{args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


def _source_check(args: argparse.Namespace) -> int:
    from .source_check import check_saved_run, render_markdown

    result = check_saved_run(args.path, timeout=args.timeout)
    rendered = render_markdown(result)
    sys.stdout.write(rendered)
    if rendered and not rendered.endswith("\n"):
        sys.stdout.write("\n")
    return 0


def _citation_export_report_sections(markdown: str) -> list[dict[str, Any]]:
    lines = markdown.splitlines()
    visible_lines: list[str] = []
    fence_char = ""
    fence_size = 0
    for line in lines:
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if not fence_char and fence:
            fence_char = fence.group(1)[0]
            fence_size = len(fence.group(1))
            visible_lines.append("")
        elif fence_char:
            visible_lines.append("")
            if re.match(rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_size},}}[ \t]*$", line):
                fence_char = ""
                fence_size = 0
        else:
            visible_lines.append(line)

    headings = []
    for line_number, line in enumerate(visible_lines):
        heading = re.match(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if heading:
            headings.append((line_number, len(heading.group(1)), heading.group(2).strip()))

    if headings and headings[0][1] == 1:
        headings = headings[1:]
    chapter_level = min((level for _, level, _ in headings), default=2)
    chapters = [heading for heading in headings if heading[1] == chapter_level]
    if not chapters:
        return [{"title": "报告正文", "keys": {"报告正文"}, "body": "\n".join(visible_lines)}]

    sections = []
    for index, (line_number, _, title) in enumerate(chapters):
        next_line = chapters[index + 1][0] if index + 1 < len(chapters) else len(visible_lines)
        anchor_id = None
        if line_number:
            anchor = re.fullmatch(
                r"\s*<a\s+id=[\"']([^\"']+)[\"']\s*>\s*</a>\s*",
                visible_lines[line_number - 1],
                flags=re.IGNORECASE,
            )
            if anchor:
                anchor_id = anchor.group(1)
        slug = re.sub(r"[`*_~]", "", title.lower())
        slug = re.sub(r"[^\w -]", "", slug, flags=re.UNICODE)
        slug = re.sub(r"[\s-]+", "-", slug).strip("-")
        ascii_slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        section_id = anchor_id or f"section-{ascii_slug or index + 1}"
        keys = {title, section_id}
        if slug:
            keys.add(slug)
        sections.append(
            {
                "title": title,
                "keys": keys,
                "body": "\n".join(visible_lines[line_number + 1 : next_line]),
            }
        )
    return sections


def _citation_export(args: argparse.Namespace) -> int:
    from .citation_export import missing_citation_fields, render_citations

    project = json.loads(args.project.read_text(encoding="utf-8"))
    if not isinstance(project, dict):
        raise TypeError("研究项目必须是 JSON 对象")
    source_records = project.get("sources")
    if not isinstance(source_records, list):
        source_records = project.get("documents", project.get("results"))
    if not isinstance(source_records, list):
        raise TypeError("研究项目必须包含 sources 列表")
    if not all(isinstance(source, dict) for source in source_records):
        raise TypeError("研究项目中的每条来源都必须是对象")

    sources = []
    number_to_indexes: dict[int, set[int]] = {}
    id_to_indexes: dict[str, set[int]] = {}
    for index, source in enumerate(source_records, 1):
        number_value = next(
            (
                source[key]
                for key in ("citation_number", "report_number", "source_number")
                if isinstance(source.get(key), (int, str))
            ),
            index,
        )
        number_text = str(number_value)
        if number_text.isdigit():
            number = int(number_text)
            if number in number_to_indexes and args.format != "bibtex":
                raise ValueError(f"研究项目中来源编号重复：{number}")
            number_to_indexes.setdefault(number, set()).add(index - 1)
        else:
            number = index
        record = dict(source)
        record["citation_number"] = number_value
        sources.append(record)
        source_id = source.get("id") or source.get("source_id")
        if source_id:
            source_id = str(source_id)
            if source_id in id_to_indexes and args.format != "bibtex":
                raise ValueError(f"研究项目中来源 ID 重复：{source_id}")
            id_to_indexes.setdefault(source_id, set()).add(index - 1)

    selected = set(range(len(sources)))
    if args.source:
        selected = set()
        unknown = []
        for value in args.source:
            if value in id_to_indexes:
                selected.update(id_to_indexes[value])
            elif value.isdigit() and int(value) in number_to_indexes:
                selected.update(number_to_indexes[int(value)])
            else:
                unknown.append(value)
        if unknown:
            raise ValueError(f"找不到指定来源：{'、'.join(unknown)}")

    if args.section and not args.report:
        raise ValueError("使用 --section 时必须同时提供 --report")
    if args.report:
        report_text = args.report.read_text(encoding="utf-8")
        if args.section:
            sections = _citation_export_report_sections(report_text)
            chosen_sections = []
            unknown_sections = []
            for requested in args.section:
                match = next(
                    (
                        section
                        for section in sections
                        if requested.casefold()
                        in {key.casefold() for key in section["keys"]}
                    ),
                    None,
                )
                if match is None:
                    unknown_sections.append(requested)
                elif match not in chosen_sections:
                    chosen_sections.append(match)
            if unknown_sections:
                available = "、".join(section["title"] for section in sections)
                raise ValueError(
                    f"找不到报告章节：{'、'.join(unknown_sections)}。可选章节：{available}"
                )
            report_text = "\n".join(section["body"] for section in chosen_sections)
        cited_numbers = {int(value) for value in re.findall(r"(?<!\[)\[(\d+)\]", report_text)}
        selected &= {
            index
            for number, indexes in number_to_indexes.items()
            if number in cited_numbers
            for index in indexes
        }

    output = args.out or args.project.with_name(
        f"{args.project.stem}.citations.{'bib' if args.format == 'bibtex' else 'csl.json'}"
    )
    if output.resolve() == args.project.resolve() or (
        args.report and output.resolve() == args.report.resolve()
    ):
        raise ValueError("引用导出路径不能覆盖研究项目或输入报告")

    selected_sources = [source for index, source in enumerate(sources) if index in selected]
    if not selected_sources:
        print("没有可导出的来源；未创建输出文件。", file=sys.stderr)
        return 1

    if output.exists():
        raise ValueError(f"输出文件已存在，未覆盖：{output}")

    if args.format == "bibtex":
        for source in selected_sources:
            number = source.get("citation_number", "?")
            source_id = source.get("id") or source.get("source_id") or "未知"
            title = source.get("title") or source.get("name") or "未命名来源"
            missing = missing_citation_fields(source)
            if "author" in missing:
                print(f"提示：来源 [{number}]（{source_id}，{title}）缺少作者，已省略 author 字段。", file=sys.stderr)
            if "year" in missing:
                print(f"提示：来源 [{number}]（{source_id}，{title}）缺少可用年份，已省略 year 字段。", file=sys.stderr)

    rendered = render_citations(selected_sources, args.format)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError as error:
        raise ValueError(f"输出文件已存在，未覆盖：{output}") from error
    print(f"已导出引用：{output}（{len(selected)} 条来源）")
    return 0


def _reading_list(args: argparse.Namespace) -> int:
    if args.reading_list_action in {"sources", "来源"}:
        run = load_saved_run(args.run)
        if not run["sources"]:
            print("此研究项目没有来源。")
            return 0
        print(f"研究项目来源（{len(run['sources'])} 个）：")
        snapshots_by_id = {source["id"]: source for source in list_snapshots(args.run)}
        reading_sources_by_id = {
            source["id"]: source for source in list_sources(args.run)
        }
        for source in run["sources"]:
            snapshot = snapshots_by_id.get(source["id"])
            reading_source = reading_sources_by_id.get(source["id"])
            title = (
                snapshot["title"]
                if snapshot
                else source.get("title") or "未命名来源"
            )
            status = reading_source.get("status", "未读") if reading_source else "未读"
            print(f"- [{source['id']}] {title}（{status}）")
            url = snapshot["url"] if snapshot else source.get("url")
            if url:
                print(f"  {url}")
            if snapshot:
                print(f"  本地快照：{snapshot['path']}")
                print(f"  快照保存时间：{snapshot['saved_at']}")
                command = (
                    f"deep-research snapshot open {shlex.quote(source['id'])} "
                    f"--run {shlex.quote(str(args.run))}"
                )
                print(f"  查看快照：{command}")
        return 0

    if args.reading_list_action in {"add", "加入"}:
        source = add_reading_source(args.run, args.source_id)
        if args.topic:
            source = update_reading_theme(args.run, args.source_id, args.topic)
        if args.priority:
            source = update_reading_priority(args.run, args.source_id, args.priority)
        if args.note is not None:
            source = update_reading_note(args.run, args.source_id, args.note)
        title = source.get("title") or "未命名来源"
        print(f"已将来源 [{source['id']}] {title} 加入阅读清单，状态为{source.get('status', '未读')}。")
        if source.get("theme"):
            print(f"主题：{source['theme']}")
        if source.get("priority"):
            print(f"优先级：{source['priority']}")
        if args.note is not None:
            print("已更新阅读备注。" if args.note else "已清除阅读备注。")
        return 0

    if args.reading_list_action in {"select", "筛选"}:
        sources = select_sources(args.run, args.source or None, topic=args.topic)
        print(f"已将 {len(sources)} 个来源加入阅读清单。")
        for source in sources:
            title = source.get("title") or "未命名来源"
            print(f"- [{source['id']}] {title}")
        return 0

    if args.reading_list_action in {"theme", "主题"}:
        source = update_reading_theme(args.run, args.source_id, args.topic)
        title = source.get("title") or "未命名来源"
        print(f"已将来源 [{source['id']}] {title} 归入主题“{args.topic}”。")
        return 0

    if args.reading_list_action in {"priority", "优先级"}:
        source = update_reading_priority(args.run, args.source_id, args.priority)
        title = source.get("title") or "未命名来源"
        print(f"已将来源 [{source['id']}] {title} 的优先级设为{args.priority}。")
        return 0

    if args.reading_list_action in {"export", "导出"}:
        project_path = args.run.resolve()
        output_path = args.out.resolve()
        if output_path in {project_path, Path(f"{project_path}.reading.json")}:
            raise ValueError("阅读清单输出路径不能覆盖研究项目或阅读清单数据")
        rendered = export_reading_list_markdown(
            args.run,
            source_ids=args.source or None,
            topics=args.topic or None,
            priorities=args.priority or None,
            group_by=args.group_by,
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已导出阅读清单：{args.out}")
        return 0

    if args.reading_list_action in {"set", "状态"}:
        source = update_status(args.run, args.source_id, args.status)
        if args.note is not None:
            source = update_reading_note(args.run, args.source_id, args.note)
        title = source.get("title") or "未命名来源"
        print(f"已将来源 [{source['id']}] {title} 标记为{source['status']}。")
        if args.note is not None:
            print("已更新阅读备注。" if args.note else "已清除阅读备注。")
        return 0

    if args.reading_list_action in {"note", "备注"}:
        source = update_reading_note(args.run, args.source_id, args.note)
        title = source.get("title") or "未命名来源"
        if args.note:
            print(f"已更新来源 [{source['id']}] {title} 的阅读备注。")
        else:
            print(f"已清除来源 [{source['id']}] {title} 的阅读备注。")
        return 0

    if args.reading_list_action in {"reorder", "move", "排序"}:
        sources = reorder_reading_source(args.run, args.source_id, args.position)
        source = next(source for source in sources if source["id"] == args.source_id)
        title = source.get("title") or "未命名来源"
        print(f"已将来源 [{source['id']}] {title} 调整到待读顺序第 {args.position} 位。")
        return 0

    if args.reading_list_action in {"next", "下一篇"}:
        source = next_reading_source(args.run)
        if source is None:
            print("阅读清单中没有未读来源。")
            return 0
        title = source.get("title") or "未命名来源"
        print(f"下一篇待读来源：[{source['id']}] {title}")
        print(f"状态：{source.get('status', '未读')}")
        if source.get("note"):
            print(f"阅读备注：{source['note']}")
        snapshot_path = source.get("snapshot_path")
        if snapshot_path:
            snapshot_file = Path(snapshot_path).resolve()
            try:
                snapshot_display = snapshot_file.relative_to(args.run.resolve().parent).as_posix()
            except ValueError:
                snapshot_display = str(snapshot_file)
            print(f"本地快照：{snapshot_display}")
        elif source.get("url"):
            print(f"原始链接：{source['url']}")
        return 0

    sources = list_sources(args.run, status=args.status)
    if not sources:
        if args.status:
            print(f"没有状态为“{args.status}”的来源。")
        else:
            print("此研究项目没有来源。")
        return 0
    status_label = f"{args.status}来源" if args.status else "项目来源"
    print(f"{status_label}（{len(sources)} 个）：")
    snapshots_by_id = {source["id"]: source for source in list_snapshots(args.run)}
    for source in sources:
        snapshot = snapshots_by_id.get(source["id"])
        title = (
            snapshot["title"]
            if snapshot
            else source.get("title") or "未命名来源"
        )
        print(f"- [{source['id']}] {title}（{source['status']}）")
        if source.get("note"):
            print(f"  阅读备注：{source['note']}")
        url = snapshot["url"] if snapshot else source.get("url")
        if url:
            print(f"  {url}")
        if snapshot:
            command = (
                f"deep-research snapshot open {shlex.quote(source['id'])} "
                f"--run {shlex.quote(str(args.run))}"
            )
            print(f"  快照保存时间：{snapshot['saved_at']}")
            print(f"  查看快照：{command}")
    return 0


def _source_bundle(args: argparse.Namespace) -> int:
    from .source_bundle import export_source_bundle

    output = export_source_bundle(args.run, args.out, source_ids=args.source or None)
    print(f"已生成离线来源资料包：{output}")
    return 0


def _source_timeline(args: argparse.Namespace) -> int:
    from .source_timeline import edit_source, load_timeline, render_markdown

    if args.source_timeline_action == "set":
        if args.date is None and args.note is None:
            raise ValueError("请至少提供 --date 或 --note")
        source = edit_source(
            args.run,
            args.source_id,
            event_date=args.date,
            event_note=args.note,
        )
        print(f"已更新来源 [{source.id}] 的事件日期和说明。")
        return 0

    if args.source_timeline_action == "show":
        rendered = render_markdown(load_timeline(args.run))
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(rendered, encoding="utf-8")
            print(f"已导出 Markdown 来源时间线：{args.out}")
        else:
            sys.stdout.write(rendered)
        return 0

    run = load_saved_run(args.run)
    source = next(
        (item for item in run["sources"] if item["id"] == args.source_id), None
    )
    if source is None:
        raise ValueError(f"研究项目中未找到来源：{args.source_id}")
    if args.snapshot:
        sys.stdout.write(open_snapshot(args.run, args.source_id))
        return 0

    if not source["url"]:
        raise ValueError(f"来源 {args.source_id} 没有可打开的原文链接")
    webbrowser.open(source["url"])
    print(f"已在浏览器中打开来源：{source['title']}")
    print(source["url"])
    return 0


def _research_timeline(args: argparse.Namespace) -> int:
    from .research_timeline import build_timeline, render_markdown

    if args.from_date and args.to_date and args.from_date > args.to_date:
        raise ValueError("--from 不能晚于 --to")
    if args.out and (
        args.out.resolve() == args.project.resolve()
        or (
            args.out.exists()
            and args.project.exists()
            and args.out.samefile(args.project)
        )
    ):
        raise ValueError("时间线输出路径不能覆盖研究项目文件")
    project = load_session(args.project)
    events = build_timeline(project, since=args.from_date, until=args.to_date)
    rendered = render_markdown(events, project=project)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已导出研究项目时间线：{args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


def _outline(args: argparse.Namespace) -> int:
    if args.outline_action == "generate":
        try:
            project = json.loads(args.run.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"研究项目不是有效的 JSON：{args.run}") from error
        outline = generate_outline(project, title=args.title)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        save_outline(outline, args.out)
        print(f"已生成研究报告大纲：{args.out}")
        return 0

    outline = load_outline(args.outline)
    if args.outline_action == "edit":
        text = args.text.strip()
        if not text:
            raise ValueError("要点文字不能为空")
        for section in outline["sections"]:
            for item in section["items"]:
                if item["id"] == args.item:
                    item["text"] = text
                    save_outline(outline, args.outline)
                    print(f"已更新大纲要点：{args.item}")
                    return 0
        raise ValueError(f"大纲中不存在要点 ID {args.item!r}")

    rendered = render_outline_markdown(outline)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"已导出 Markdown 大纲：{args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "research":
            return _research(args)
        if args.command == "resume":
            if args.target == "create":
                return _resume_create(args)
            if args.target is not None:
                if args.project is not None:
                    raise ValueError("继续项目时请将项目文件路径作为位置参数提供")
                args.project = Path(args.target)
            return _resume(args)
        if args.command in {"actions", "action-items"}:
            return _actions(args)
        if args.command == "topic":
            return _topic(args)
        if args.command == "outline":
            return _outline(args)
        if args.command in {"questions", "question-tree"}:
            return _questions(args)
        if args.command == "feed":
            return _feed(args)
        if args.command == "snapshot":
            return _snapshot(args)
        if args.command in {"reading-list", "阅读清单"}:
            return _reading_list(args)
        if args.command == "source-bundle":
            return _source_bundle(args)
        if args.command in {"source-timeline", "来源时间线"}:
            return _source_timeline(args)
        if args.command == "research-timeline":
            return _research_timeline(args)
        if args.command == "compare":
            return _compare(args)
        if args.command in {"report-compare", "compare-reports"}:
            return _compare_reports(args)
        if args.command == "report-matrix":
            return _report_matrix(args)
        if args.command in {"research-reading-pack", "reading-pack"}:
            return _research_reading_pack(args)
        if args.command in {"topic-reader-export", "导出专题阅读册"}:
            return _topic_reader_export(args)
        if args.command in {"research-source-audit", "来源核对"}:
            return _research_source_audit(args)
        if args.command == "run-compare":
            return _compare_saved_runs(args)
        if args.command in {"来源对照", "source-compare"}:
            return _source_comparison(args)
        if args.command in {"source-matrix", "来源矩阵"}:
            return _source_matrix(args)
        if args.command in {"source-evidence-matrix", "来源证据矩阵"}:
            return _source_evidence_matrix(args)
        if args.command in {"claim-matrix", "主张矩阵"}:
            return _claim_matrix(args)
        if args.command == "bibliography":
            return _bibliography(args)
        if args.command in {"literature-review", "literature"}:
            return _literature(args)
        if args.command == "decision":
            return _decision(args)
        if args.command == "decision-matrix":
            return _decision_matrix(args)
        if args.command == "compare-options":
            return _compare_options(args)
        if args.command == "export-decision":
            return _export_decision(args)
        if args.command == "timeline":
            from .event_timeline.cli import run_timeline

            return run_timeline(args)
        if args.command == "ask":
            return _ask(args)
        if args.command == "import":
            if not args.name.strip():
                raise ValueError("--name must contain text")
            return _import_documents(args)
        if args.command == "number-evidence":
            from .number_evidence import generate_table

            count = generate_table(args.run, args.out, args.csv_out)
            print(f"已生成数字摘录表：{args.out}（{count} 条记录）")
            if args.csv_out:
                print(f"已导出数字摘录 CSV：{args.csv_out}")
            return 0
        if args.command == "search":
            return _search(args)
        if args.command == "local-pdf":
            return _local_pdf(args)
        if args.command == "claims":
            return _claims(args)
        if args.command == "brief-export":
            return _brief_export(args)
        if args.command == "reading-brief":
            return _reading_brief(args)
        if args.command == "report-export":
            return _report_export(args)
        if args.command == "report-evidence":
            return _report_evidence(args)
        if args.command in {"evidence-export", "report-evidence-export"}:
            return _evidence_export(args)
        if args.command == "report-search":
            return _report_search(args)
        if args.command == "report-catalog":
            return _report_catalog(args)
        if args.command in {"导出网页报告", "report-html-export"}:
            return _report_html_export(args)
        if args.command == "report-bookmarks":
            return _report_bookmarks(args)
        if args.command == "report-pdf-export":
            return _report_pdf_export(args)
        if args.command == "report-site":
            return _report_site(args)
        if args.command == "citations":
            return _citations(args)
        if args.command == "citation-read":
            return _citation_read(args)
        if args.command == "citation-check":
            return _citation_check(args)
        if args.command == "citation-link-check":
            return _citation_link_check(args)
        if args.command == "citation-audit":
            return _citation_audit(args)
        if args.command in {"source-coverage", "来源覆盖"}:
            return _source_coverage(args)
        if args.command in {"claim-source-coverage", "结论来源覆盖"}:
            return _claim_source_coverage(args)
        if args.command in {"source-check", "来源核验"}:
            return _source_check(args)
        if args.command == "citation-export":
            return _citation_export(args)
        return 2
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RuntimeError,
        EOFError,
    ) as error:
        print(f"deep-research：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
