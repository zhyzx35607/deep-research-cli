import os
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"
SOURCE_URLS = {
    "https://www.iea.org/reports/renewables-2024",
    "https://www.irena.org/Publications/2024/Mar/Renewable-capacity-statistics-2024",
    "https://www.cop28.com/en/global-renewables-and-energy-efficiency-pledge",
}


def _run_cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        path for path in (source_path, env.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


def test_cli_exports_chinese_pdf_with_contents_pages_and_source_links(tmp_path):
    output = tmp_path / "renewables-report.pdf"
    result = _run_cli(
        "report-pdf-export",
        PROJECT,
        "--out",
        output,
        "--title",
        "可再生能源研究报告",
    )

    reader = PdfReader(output)
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n".join(pages)

    assert len(pages) > 1
    for number, page_text in enumerate(pages, 1):
        assert f"第 {number} 页" in page_text
    for heading in ("目录", "研究问题", "研究结论", "证据与发现", "参考文献"):
        assert heading in text
    assert "可再生能源研究报告" in text
    assert "Renewables 2024" in text
    assert reader.outline

    linked_urls = set()
    for page in reader.pages:
        for annotation_ref in page.get("/Annots", []):
            annotation = annotation_ref.get_object()
            action = annotation.get("/A")
            if action and action.get("/URI"):
                linked_urls.add(str(action["/URI"]))
    assert SOURCE_URLS <= linked_urls

    assert "作者" in result.stderr
    assert "发布日期" in result.stderr
