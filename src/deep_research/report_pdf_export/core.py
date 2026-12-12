"""Create a print-ready Chinese PDF from a composed research report."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
)
from reportlab.platypus.tableofcontents import TableOfContents

from ..report_export.core import ReportEvidence, ReportFinding, ReportSource, ResearchReport

_FONT_NAME = "STSong-Light"


class _Heading(Paragraph):
    def __init__(self, text: str, style: ParagraphStyle, *, key: str, level: int) -> None:
        super().__init__(text, style)
        self.bookmark_key = key
        self.outline_level = level


class _ReportDocument(SimpleDocTemplate):
    def afterFlowable(self, flowable: Any) -> None:
        if not isinstance(flowable, _Heading):
            return

        title = flowable.getPlainText()
        self.canv.bookmarkPage(flowable.bookmark_key)
        self.canv.addOutlineEntry(title, flowable.bookmark_key, flowable.outline_level)
        self.notify(
            "TOCEntry",
            (flowable.outline_level, title, self.page, flowable.bookmark_key),
        )


def _safe_url(url: str) -> str:
    return url if url.lower().startswith(("https://", "http://")) else ""


def _styles() -> dict[str, ParagraphStyle]:
    pdfmetrics.registerFont(UnicodeCIDFont(_FONT_NAME))
    sample = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "ReportTitle",
            parent=sample["Title"],
            fontName=_FONT_NAME,
            fontSize=22,
            leading=30,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#18392e"),
            spaceAfter=12,
            wordWrap="CJK",
        ),
        "metadata": ParagraphStyle(
            "ReportMetadata",
            parent=sample["Normal"],
            fontName=_FONT_NAME,
            fontSize=9,
            leading=15,
            textColor=colors.HexColor("#66756d"),
            spaceAfter=8,
            wordWrap="CJK",
        ),
        "heading1": ParagraphStyle(
            "ReportHeading1",
            parent=sample["Heading1"],
            fontName=_FONT_NAME,
            fontSize=16,
            leading=23,
            textColor=colors.HexColor("#18392e"),
            spaceBefore=14,
            spaceAfter=8,
            keepWithNext=True,
            wordWrap="CJK",
        ),
        "heading2": ParagraphStyle(
            "ReportHeading2",
            parent=sample["Heading2"],
            fontName=_FONT_NAME,
            fontSize=12,
            leading=18,
            textColor=colors.HexColor("#315b49"),
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
            wordWrap="CJK",
        ),
        "body": ParagraphStyle(
            "ReportBody",
            parent=sample["BodyText"],
            fontName=_FONT_NAME,
            fontSize=10.5,
            leading=17,
            alignment=TA_LEFT,
            spaceAfter=7,
            wordWrap="CJK",
        ),
        "evidence": ParagraphStyle(
            "ReportEvidence",
            parent=sample["BodyText"],
            fontName=_FONT_NAME,
            fontSize=9.5,
            leading=15,
            leftIndent=12,
            rightIndent=8,
            borderColor=colors.HexColor("#c9d7cf"),
            borderWidth=1,
            borderPadding=7,
            backColor=colors.HexColor("#f4f7f5"),
            textColor=colors.HexColor("#46534c"),
            spaceAfter=8,
            wordWrap="CJK",
        ),
        "reference": ParagraphStyle(
            "ReportReference",
            parent=sample["BodyText"],
            fontName=_FONT_NAME,
            fontSize=9.5,
            leading=15,
            leftIndent=17,
            firstLineIndent=-17,
            spaceAfter=8,
            wordWrap="CJK",
        ),
        "warning": ParagraphStyle(
            "ReportWarning",
            parent=sample["BodyText"],
            fontName=_FONT_NAME,
            fontSize=9,
            leading=14,
            leftIndent=17,
            textColor=colors.HexColor("#8c4b1b"),
            spaceAfter=8,
            wordWrap="CJK",
        ),
        "toc_title": ParagraphStyle(
            "ReportTOCTitle",
            parent=sample["Heading1"],
            fontName=_FONT_NAME,
            fontSize=16,
            leading=23,
            textColor=colors.HexColor("#18392e"),
            spaceBefore=6,
            spaceAfter=8,
            wordWrap="CJK",
        ),
        "toc1": ParagraphStyle(
            "ReportTOC1",
            fontName=_FONT_NAME,
            fontSize=10.5,
            leading=18,
            leftIndent=0,
            firstLineIndent=0,
            textColor=colors.HexColor("#24352d"),
            wordWrap="CJK",
        ),
        "toc2": ParagraphStyle(
            "ReportTOC2",
            fontName=_FONT_NAME,
            fontSize=9.5,
            leading=16,
            leftIndent=16,
            firstLineIndent=0,
            textColor=colors.HexColor("#56665d"),
            wordWrap="CJK",
        ),
    }


def _on_page(canvas: Any, document: _ReportDocument) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#d8e0db"))
    canvas.setLineWidth(0.5)
    canvas.line(document.leftMargin, 34, A4[0] - document.rightMargin, 34)
    canvas.setFont(_FONT_NAME, 8)
    canvas.setFillColor(colors.HexColor("#68766e"))
    canvas.drawCentredString(A4[0] / 2, 20, f"第 {document.page} 页")
    canvas.restoreState()


def _heading(text: str, key: str, level: int, style: ParagraphStyle) -> _Heading:
    return _Heading(escape(text), style, key=key, level=level)


def _text_paragraphs(text: str, style: ParagraphStyle) -> list[Paragraph]:
    paragraphs = []
    for part in text.split("\n\n"):
        lines = [escape(line) for line in part.splitlines()]
        value = "<br/>".join(lines).strip()
        if value:
            paragraphs.append(Paragraph(value, style))
    return paragraphs


def _source_citation(source: ReportSource) -> str:
    anchor = escape(source.anchor, quote=True)
    return f'<link href="#{anchor}" color="#246548">[{source.number}]</link>'


def _finding_paragraph(
    finding: ReportFinding,
    sources: dict[str, ReportSource],
    style: ParagraphStyle,
) -> Paragraph:
    citations = " ".join(
        _source_citation(sources[source_id])
        for source_id in finding.source_ids
        if source_id in sources
    )
    text = escape(finding.text.strip())
    return Paragraph(f"{text} {citations}".strip(), style)


def _evidence_paragraph(
    evidence: ReportEvidence,
    sources: dict[str, ReportSource],
    style: ParagraphStyle,
) -> Paragraph:
    text = "<br/>".join(escape(line) for line in evidence.text.splitlines())
    citation = _source_citation(sources[evidence.source_id])
    if evidence.filename and evidence.physical_page is not None:
        location = (
            f'<font size="8">{escape(evidence.filename)}，'
            f'第 {evidence.physical_page} 页</font><br/>'
        )
        text = f"{location}{text}"
    return Paragraph(f"{text} {citation}", style)


def _missing_fields_by_id(
    missing_fields: list[dict[str, Any]] | None,
) -> dict[str, list[str]]:
    if not missing_fields:
        return {}
    return {
        str(item.get("id")): [str(value) for value in item.get("missing", [])]
        for item in missing_fields
        if isinstance(item, dict)
    }


def export_pdf(
    report: ResearchReport,
    output_path: str | Path,
    *,
    missing_fields: list[dict[str, Any]] | None = None,
) -> int:
    """Write a paginated PDF with a Chinese contents page and linked references.

    Return the number of PDF pages. ``missing_fields`` accepts the dictionaries
    returned by ``report_export.missing_source_fields`` and places each warning
    next to its reference entry.
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    document = _ReportDocument(
        str(output),
        pagesize=A4,
        rightMargin=54,
        leftMargin=54,
        topMargin=54,
        bottomMargin=48,
        title=report.title,
        author="deep-research-cli",
        pageCompression=1,
    )

    toc = TableOfContents()
    toc.levelStyles = [styles["toc1"], styles["toc2"]]
    toc.dotsMinLevel = 0
    story: list[Any] = [Paragraph(escape(report.title), styles["title"])]
    if report.project_id:
        story.append(Paragraph(f"项目 ID：{escape(report.project_id)}", styles["metadata"]))
    story.extend((Paragraph("目录", styles["toc_title"]), toc, PageBreak()))

    source_map = {source.id: source for source in report.sources}
    section_headings = (
        ("研究问题", "研究问题"),
        ("研究结论", "研究结论"),
        ("证据与发现", "证据与发现"),
        ("参考文献", "参考文献"),
    )
    for index, (section, label) in enumerate(section_headings, 1):
        story.append(_heading(label, f"section-{index}", 0, styles["heading1"]))
        if section == "研究问题":
            story.extend(_text_paragraphs(report.question, styles["body"]))
        elif section == "研究结论":
            if report.conclusions:
                for number, conclusion in enumerate(report.conclusions, 1):
                    story.extend(_text_paragraphs(f"{number}. {conclusion}", styles["body"]))
            else:
                story.append(Paragraph("项目尚未记录研究结论。", styles["body"]))
        elif section == "证据与发现":
            if report.evidence_omitted and report.findings:
                story.append(Paragraph("已按要求省略原始证据摘录。", styles["metadata"]))
            if report.findings:
                for number, finding in enumerate(report.findings, 1):
                    story.append(
                        _heading(
                            f"发现 {number}",
                            f"finding-{number}",
                            1,
                            styles["heading2"],
                        )
                    )
                    story.append(_finding_paragraph(finding, source_map, styles["body"]))
                    if report.include_evidence:
                        for evidence in finding.evidence:
                            if evidence.source_id in source_map:
                                story.append(
                                    _evidence_paragraph(evidence, source_map, styles["evidence"])
                                )
            else:
                message = (
                    "已按要求省略原始证据摘录，项目中没有单独保存的发现。"
                    if report.evidence_omitted
                    else "项目来源中没有可用的证据摘录。"
                )
                story.append(Paragraph(message, styles["body"]))
        else:
            missing_by_id = _missing_fields_by_id(missing_fields)
            if report.sources:
                for source in report.sources:
                    anchor = escape(source.anchor, quote=True)
                    url = _safe_url(source.url)
                    title = escape(source.title)
                    if url:
                        title = f'<link href="{escape(url, quote=True)}" color="#246548">{title}</link>'
                    author_date = " · ".join(value for value in (source.authors, source.date) if value)
                    metadata = f"。{escape(author_date)}" if author_date else ""
                    story.append(
                        Paragraph(
                            f'<a name="{anchor}"/>[{source.number}] {title}{metadata}',
                            styles["reference"],
                        )
                    )
                    missing = missing_by_id.get(source.id, [])
                    if missing:
                        story.append(
                            Paragraph(
                                f"待补充字段：{'、'.join(escape(field) for field in missing)}",
                                styles["warning"],
                            )
                        )
                    if source.url and not url:
                        story.append(Paragraph(f"网址：{escape(source.url)}", styles["metadata"]))
            else:
                story.append(Paragraph("尚无参考文献。", styles["body"]))

    document.multiBuild(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return document.page
