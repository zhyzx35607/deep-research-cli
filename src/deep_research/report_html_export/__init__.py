"""Export a saved research project as a linked, standalone HTML report."""

from __future__ import annotations

from typing import Any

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


__all__ = ["render_project_html"]
