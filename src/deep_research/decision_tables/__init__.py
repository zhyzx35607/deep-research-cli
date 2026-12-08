"""Source-backed candidate option decision tables."""

from .core import build_table, calculate_score, load_table, save_table, validate_table
from .render import render_decision_report

__all__ = [
    "build_table",
    "calculate_score",
    "load_table",
    "render_decision_report",
    "save_table",
    "validate_table",
]
