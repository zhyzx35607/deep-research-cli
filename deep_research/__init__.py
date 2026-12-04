"""Tools for reviewing saved deep-research runs."""

from pathlib import Path

# Expose the repository's source-tree modules in editable checkouts.
_source_tree = Path(__file__).resolve().parent.parent / "src" / "deep_research"
if _source_tree.is_dir():
    __path__.append(str(_source_tree))
