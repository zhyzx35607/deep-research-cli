"""Import and inspect page-addressable local PDF sources."""

from .core import (
    extract_pdf_pages,
    import_pdf,
    make_pdf_source,
    pdf_pages_for_match,
    read_pdf_page,
)

__all__ = [
    "extract_pdf_pages",
    "import_pdf",
    "make_pdf_source",
    "pdf_pages_for_match",
    "read_pdf_page",
]
