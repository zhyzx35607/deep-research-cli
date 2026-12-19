"""Audit research report sources locally without accessing their URLs."""

from .core import (
    DuplicateSource,
    ReportParagraph,
    SourceAudit,
    SourceLink,
    audit_reports,
    render_markdown,
    render_source_audit,
)

__all__ = [
    "DuplicateSource",
    "ReportParagraph",
    "SourceAudit",
    "SourceLink",
    "audit_reports",
    "render_markdown",
    "render_source_audit",
]
