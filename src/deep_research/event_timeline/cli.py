"""CLI workflow for extracting, reviewing, and exporting saved-run timelines."""

from __future__ import annotations

from pathlib import Path

from ..source_search import resolve_run_paths
from .core import extract_timeline, load_review, load_saved_run, write_review
from .render import render_csv, render_html, render_markdown


def run_timeline(args: object) -> int:
    """Create a review file or resume one to export without reading sources again."""
    review_path: Path = args.review_path
    if review_path.exists():
        timeline = load_review(review_path)
    elif args.run_path:
        run_path = args.run_path
        if not run_path.is_file():
            run_path = resolve_run_paths(str(run_path), False, args.runs_dir)[0]
        run = load_saved_run(run_path)
        timeline = extract_timeline(run, args.model, use_model=not args.offline)
        write_review(timeline, review_path)
        print(f"已创建可编辑时间线：{review_path}")
    else:
        raise ValueError("首次提取时请提供研究运行文件；重新导出时请指定已有的 --review 文件")

    if not args.output_path:
        if review_path.exists():
            print(f"可编辑时间线已就绪：{review_path}")
        return 0

    output_path: Path = args.output_path
    output_format = args.format or (
        "csv"
        if output_path.suffix.lower() == ".csv"
        else "html"
        if output_path.suffix.lower() in {".html", ".htm"}
        else "markdown"
    )
    if output_format == "html":
        rendered = render_html(timeline)
    elif output_format == "csv":
        rendered = render_csv(timeline)
    else:
        rendered = render_markdown(timeline)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    format_label = {"markdown": "Markdown", "csv": "CSV", "html": "HTML"}[output_format]
    print(f"已导出 {format_label} 时间线：{output_path}")
    return 0
