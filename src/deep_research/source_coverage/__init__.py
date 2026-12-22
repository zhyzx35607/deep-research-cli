"""Coverage reporting between Markdown citations and saved sources."""

from .core import (
    SourceCoverage,
    SourceCoverageCitation,
    SourceCoverageSource,
    check_source_coverage,
    render_claim_source_coverage,
    render_source_coverage_markdown,
)

__all__ = [
    "SourceCoverage",
    "SourceCoverageCitation",
    "SourceCoverageSource",
    "check_source_coverage",
    "render_claim_source_coverage",
    "render_source_coverage_markdown",
]
