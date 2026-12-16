"""Export a saved research project as a linked, standalone HTML report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..offline_report_site.core import build_report_site
from ..offline_report_site.render import render_html as render_report_site_html
from ..report_export import compose_report, missing_source_fields, render_html


def render_project_html(
    project: dict[str, Any],
    *,
    title: str | None = None,
    include_evidence: bool = True,
) -> tuple[str, list[dict[str, Any]]]:
    """Render a project and return HTML plus any incomplete source metadata."""
    missing = missing_source_fields(project)
    report = compose_report(project, title=title, include_evidence=include_evidence)
    return render_html(report), missing


def render_markdown_with_sources(
    report_path: str | Path,
    sources_path: str | Path,
    *,
    title: str | None = None,
) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Render a Markdown report with its saved project sources and review notices."""
    data = build_report_site(sources_path, report_path=report_path, title=title)
    project = json.loads(Path(sources_path).read_text(encoding="utf-8"))
    return (
        render_report_site_html(data),
        missing_source_fields(project),
        data["warnings"],
    )


__all__ = ["render_markdown_with_sources", "render_project_html"]
