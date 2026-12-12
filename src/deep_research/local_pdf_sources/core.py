"""Import searchable, page-addressable text from local PDF files."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def extract_pdf_pages(path: str | Path) -> dict[str, Any]:
    """Extract each physical page and document metadata from a text-based PDF."""
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise ValueError(f"PDF 文件不存在：{pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"文件不是 PDF：{pdf_path}")

    try:
        reader = PdfReader(pdf_path, strict=False)
        if reader.is_encrypted:
            raise ValueError("暂不支持加密 PDF。")
        pages = [
            {"number": number, "text": (page.extract_text() or "").strip()}
            for number, page in enumerate(reader.pages, start=1)
        ]
    except PdfReadError as error:
        raise ValueError(f"无法读取 PDF：{error}") from error

    if not any(page["text"] for page in pages):
        raise ValueError("未能提取到 PDF 文本；本轮不提供扫描件 OCR。")

    metadata_title = ""
    if reader.metadata and reader.metadata.title:
        metadata_title = str(reader.metadata.title).strip()

    return {
        "filename": pdf_path.name,
        "title": metadata_title or pdf_path.stem,
        "page_count": len(pages),
        "pages": pages,
    }


def make_pdf_source(
    path: str | Path, source_id: str, extracted: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Build a saved-run-compatible source while keeping physical page boundaries."""
    pdf_path = Path(path)
    document = extracted or extract_pdf_pages(pdf_path)
    page_records = []
    text_parts = []
    offset = 0
    for page_index, page in enumerate(document["pages"]):
        if page_index:
            text_parts.append(" ")
            offset += 1
        page_text = page["text"]
        start = offset
        end = start + len(page_text)
        page_records.append(
            {"number": page["number"], "text": page_text, "start": start, "end": end}
        )
        text_parts.append(page_text)
        offset = end

    title = document["title"]
    return {
        "id": source_id,
        "title": title,
        "url": pdf_path.resolve().as_uri(),
        "text": "".join(text_parts),
        "filename": document["filename"],
        "file_name": document["filename"],
        "document_title": title,
        "page_count": document["page_count"],
        "pages": page_records,
        "source_type": "local_pdf",
    }


def pdf_pages_for_match(source: dict[str, Any], start: int, end: int) -> list[int]:
    """Return physical page numbers containing characters in a saved-text match."""
    if start < 0 or end <= start or end > len(source.get("text", "")):
        raise ValueError("匹配范围超出来源文本。")
    return [
        page["number"]
        for page in source.get("pages", [])
        if page["start"] < end and page["end"] > start
    ]


def read_pdf_page(source: dict[str, Any], page_number: int) -> dict[str, Any]:
    """Return the saved original text for a one-indexed physical page."""
    for page in source.get("pages", []):
        if page["number"] == page_number:
            return {
                "filename": source.get("filename", source["title"]),
                "page": page_number,
                "text": page["text"],
            }
    raise ValueError(f"PDF 不包含第 {page_number} 页。")


def import_pdf(
    pdf_path: str | Path,
    run_path: str | Path,
    *,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Add a local PDF to a saved research run and atomically persist the run."""
    destination = Path(run_path)
    if destination.exists():
        try:
            run = json.loads(destination.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"无法读取研究项目：{destination}") from error
        if not isinstance(run, dict) or not isinstance(run.get("sources"), list):
            raise ValueError("研究项目必须是包含 sources 列表的 JSON 对象。")
    else:
        resolved_run_id = run_id or destination.stem
        run = {"run_id": resolved_run_id, "topic": resolved_run_id, "sources": []}

    source_ids = {
        source.get("id")
        for source in run["sources"]
        if isinstance(source, dict) and isinstance(source.get("id"), str)
    }
    index = 1
    while f"local-pdf-{index}" in source_ids:
        index += 1
    source = make_pdf_source(pdf_path, f"local-pdf-{index}")
    run["sources"].append(source)
    run.setdefault("run_id", run_id or destination.stem)
    run.setdefault("topic", run["run_id"])

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        temporary.write_text(
            json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()

    extracted_pages = sum(bool(page["text"]) for page in source["pages"])
    return {
        "run": run,
        "source": source,
        "summary": {
            "filename": source["filename"],
            "title": source["document_title"],
            "page_count": source["page_count"],
            "extracted_pages": extracted_pages,
            "message": (
                f"已导入 {source['filename']}：提取 {extracted_pages} / "
                f"{source['page_count']} 页文本。"
            ),
        },
    }
