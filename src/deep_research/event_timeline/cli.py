"""CLI workflow for extracting, reviewing, and exporting saved-run timelines."""

from __future__ import annotations

from pathlib import Path

from .core import extract_timeline, load_review, load_saved_run, write_review
from .render import render_html, render_markdown


def run_timeline(args: object) -> int:
    """Create a review file or resume one to export without reading sources again."""
    review_path: Path = args.review_path
    if review_path.exists():
        timeline = load_review(review_path)
    elif args.run_path:
        run = load_saved_run(args.run_path)
        timeline = extract_timeline(run, args.model, use_model=not args.offline)
        write_review(timeline, review_path)
        print(f"Created review file: {review_path}")
    else:
        raise ValueError("Provide a saved run for extraction or an existing --review file to resume")

    if not args.output_path:
        if review_path.exists():
            print(f"Review file ready: {review_path}")
        return 0

    output_path: Path = args.output_path
    output_format = args.format or (
        "html" if output_path.suffix.lower() in {".html", ".htm"} else "markdown"
    )
    rendered = render_html(timeline) if output_format == "html" else render_markdown(timeline)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    print(f"Exported {output_format} timeline: {output_path}")
    return 0
