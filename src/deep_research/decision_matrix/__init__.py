"""Cited option-by-criterion matrices from saved research runs."""

from .core import (
    MATRIX_VERSION,
    build_matrix,
    calculate_score,
    load_matrix,
    save_matrix,
    validate_matrix,
)
from .render import render_html, render_markdown

__all__ = [
    "MATRIX_VERSION",
    "build_matrix",
    "calculate_score",
    "load_matrix",
    "render_html",
    "render_markdown",
    "save_matrix",
    "validate_matrix",
]
