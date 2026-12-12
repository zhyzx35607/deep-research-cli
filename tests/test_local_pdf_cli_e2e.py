import json
import os
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
TITLE = "区域能源研究白皮书"
FILENAME = f"{TITLE}.pdf"
QUOTE = "reliability by 27 percent in the regional study."
CROSS_PAGE_QUERY = "Grid storage improves reliability by 27 percent"


def _run_cli(*arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *arguments],
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


def _write_pdf(path: Path) -> None:
    if "STSong-Light" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    pdf = Canvas(str(path))
    pdf.setTitle(TITLE)
    pdf.setFont("STSong-Light", 12)
    pdf.drawString(48, 790, "中文摘要：本报告研究风电储能与电网稳定性。")
    pdf.drawString(48, 760, "研究发现，储能配置应结合区域需求。")
    pdf.drawString(48, 730, "Grid storage improves")
    pdf.showPage()
    pdf.setFont("STSong-Light", 12)
    pdf.drawString(48, 760, "reliability by 27 percent in the regional study.")
    pdf.drawString(48, 730, "并与调峰策略一并评估，关注项目周期。")
    pdf.save()


def test_real_cli_import_search_open_cite_export_and_reopen(tmp_path):
    pdf_path = tmp_path / FILENAME
    project_path = tmp_path / "区域能源研究.json"
    report_path = tmp_path / "区域能源研究报告.md"
    html_report_path = tmp_path / "区域能源研究报告.html"
    pdf_report_path = tmp_path / "区域能源研究报告.pdf"
    _write_pdf(pdf_path)

    imported = _run_cli(
        "local-pdf", "import", str(pdf_path), "--run", str(project_path)
    )
    assert FILENAME in imported.stdout
    assert TITLE in imported.stdout
    assert "2" in imported.stdout
    assert "local-pdf-1" in imported.stdout

    searched = _run_cli(
        "search", CROSS_PAGE_QUERY, "--run", str(project_path),
        "--format", "json",
    )
    hit = json.loads(searched.stdout)["hits"][0]
    assert hit["filename"] == FILENAME
    assert hit["physical_pages"] == [1, 2]

    opened = _run_cli(
        "search", "--run", str(project_path), "--open", hit["reference"]
    )
    assert FILENAME in opened.stdout
    assert "第 1 页" in opened.stdout
    assert "第 2 页" in opened.stdout
    assert "[PDF 第" not in opened.stdout
    assert f"**{CROSS_PAGE_QUERY}** in the regional study." in opened.stdout

    page = _run_cli("local-pdf", "page", "local-pdf-1", "2", "--run", str(project_path))
    assert FILENAME in page.stdout
    assert "第 2 页" in page.stdout
    assert QUOTE in page.stdout

    _run_cli(
        "local-pdf", "cite", "local-pdf-1", "--page", "2", "--quote", QUOTE,
        "--finding", "储能提升该区域电网可靠性。", "--run", str(project_path),
    )
    _run_cli("report-export", str(project_path), "--out", str(report_path))
    report = report_path.read_text(encoding="utf-8")
    assert FILENAME in report
    assert "第 2 页" in report
    assert QUOTE in report
    assert "[PDF 第" not in report

    _run_cli(
        "report-export", str(project_path), "--format", "html", "--out", str(html_report_path)
    )
    html_report = html_report_path.read_text(encoding="utf-8")
    assert FILENAME in html_report
    assert "第 2 页" in html_report
    assert QUOTE in html_report

    _run_cli("report-pdf-export", str(project_path), "--out", str(pdf_report_path))
    pdf_report = "\n".join(page.extract_text() or "" for page in PdfReader(pdf_report_path).pages)
    assert FILENAME in pdf_report
    assert "第 2 页" in pdf_report
    assert QUOTE in pdf_report

    reopened = _run_cli(
        "search", CROSS_PAGE_QUERY, "--run", str(project_path),
        "--format", "json",
    )
    reloaded_hit = json.loads(reopened.stdout)["hits"][0]
    assert reloaded_hit["physical_pages"] == [1, 2]


def test_import_explains_scanned_pdf_has_no_ocr(tmp_path):
    pdf_path = tmp_path / "扫描件.pdf"
    Canvas(str(pdf_path)).save()

    result = _run_cli(
        "local-pdf", "import", str(pdf_path), "--run", str(tmp_path / "项目.json"),
        check=False,
    )
    assert result.returncode == 1
    assert "本轮不提供扫描件 OCR" in result.stderr
