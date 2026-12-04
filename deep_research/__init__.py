"""Tools for reviewing saved deep-research runs."""

from pathlib import Path

# Keep the checkout's saved-run CLI and src/ feature modules importable together.
_src_package = Path(__file__).resolve().parents[1] / "src" / "deep_research"
if _src_package.is_dir():
    __path__.append(str(_src_package))
