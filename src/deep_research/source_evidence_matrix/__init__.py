"""Question-oriented evidence matrices for saved research sources."""

from .core import Evidence, EvidenceMatrix, MatrixQuestion, MatrixSource, build_matrix
from .render import render_markdown

__all__ = [
    "Evidence",
    "EvidenceMatrix",
    "MatrixQuestion",
    "MatrixSource",
    "build_matrix",
    "render_markdown",
]
