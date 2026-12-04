"""Read supported local documents without making network requests."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

SUPPORTED_SUFFIXES = frozenset({".md", ".markdown", ".txt", ".text", ".html", ".htm", ".pdf"})


class _HTMLText(HTMLParser):
    """Collect readable HTML text and the document title."""

    _BLOCKS = frozenset({"article", "blockquote", "br", "div", "h1", "h2", "h3", "li", "p"})
    _SKIP = frozenset({"script", "style", "noscript", "svg"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title_parts: list[str] = []
        self.in_title = False
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skip_depth:
            self.skip_depth += 1
        elif tag in self._SKIP:
            self.skip_depth = 1
        elif tag == "title":
            self.in_title = True
        elif tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.skip_depth:
            self.skip_depth -= 1
        elif tag == "title":
            self.in_title = False
        elif tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        if self.in_title:
            self.title_parts.append(data)
        else:
            self.parts.append(data)


def discover_files(path: str | Path, recursive: bool = False) -> list[Path]:
    """Return supported files in a folder, sorted by their relative names."""
    folder = Path(path)
    if not folder.exists():
        raise ValueError(f"Folder does not exist: {folder}")
    if not folder.is_dir():
        raise ValueError(f"Expected a folder: {folder}")

    candidates = folder.rglob("*") if recursive else folder.iterdir()
    return sorted(
        (
            item
            for item in candidates
            if item.is_file() and item.suffix.lower() in SUPPORTED_SUFFIXES
        ),
        key=lambda item: item.relative_to(folder).as_posix().casefold(),
    )


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _read_html(path: Path) -> tuple[str, str]:
    parser = _HTMLText()
    parser.feed(_read_text(path))
    title = " ".join("".join(parser.title_parts).split()) or path.name
    paragraphs = []
    for line in "".join(parser.parts).splitlines():
        normalized = " ".join(line.split())
        if normalized:
            paragraphs.append(normalized)
    text = "\n\n".join(paragraphs)
    if not text:
        raise ValueError("no readable text")
    return title, text


def _read_pdf(path: Path) -> str:
    reader = PdfReader(path, strict=False)
    if reader.is_encrypted:
        raise ValueError("encrypted PDFs are not supported")
    page_uri = path.resolve().as_uri()
    pages = []
    for page_number, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        if page_text:
            pages.append(
                f"[PDF page {page_number}: {page_uri}#page={page_number}]\n\n{page_text}"
            )
    if not pages:
        raise ValueError("no text extracted; scanned-PDF OCR is unsupported")
    return "\n\n".join(pages)


def _read_document(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return path.name, _read_pdf(path)
    if suffix in {".html", ".htm"}:
        return _read_html(path)

    text = _read_text(path).strip()
    if not text:
        raise ValueError("no readable text")
    return path.name, text


def import_folder(
    path: str | Path, name: str, recursive: bool = False
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Read supported files into a saved-run object and per-file import summary."""
    folder = Path(path)
    files = discover_files(folder, recursive=recursive)
    sources = []
    readable: list[str] = []
    skipped: list[dict[str, str]] = []

    for index, file_path in enumerate(files, start=1):
        relative_name = file_path.relative_to(folder).as_posix()
        try:
            title, text = _read_document(file_path)
        except (OSError, UnicodeError, ValueError, PdfReadError) as error:
            detail = (
                str(error).strip().splitlines()[0]
                if str(error).strip()
                else type(error).__name__
            )
            skipped.append({"path": relative_name, "reason": detail})
            continue

        sources.append(
            {
                "id": f"local-{index}",
                "title": relative_name if title == file_path.name else f"{relative_name} — {title}",
                "url": file_path.resolve().as_uri(),
                "text": text,
            }
        )
        readable.append(relative_name)

    saved_run = {"run_id": name, "topic": name, "sources": sources}
    return saved_run, {"readable": readable, "skipped": skipped}
