"""Compare a claim with source passages from a saved research run."""

from .comparison import (
    LABELS,
    build_comparison,
    edit_comparison,
    export_markdown,
    load_comparison,
    resolve_passage,
    save_comparison,
)

__all__ = [
    "LABELS",
    "build_comparison",
    "edit_comparison",
    "export_markdown",
    "load_comparison",
    "resolve_passage",
    "save_comparison",
]
