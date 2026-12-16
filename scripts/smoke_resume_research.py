"""Verify resumed local research preserves findings and citation links."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from deep_research.report_evidence_reader import load_report_evidence

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "/first": (
        "初始研究来源",
        "初始研究资料指出，社区花园的滴灌试点可降低夏季用水量，并应优先覆盖缺水街区。",
    ),
    "/second": (
        "续跑研究来源",
        "续跑研究资料显示，土壤湿度传感器可帮助园丁按需浇灌，并减少不必要的补水。",
    ),
}


class _ResearchPage(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        page = PAGES.get(self.path)
        if page is None:
            self.send_error(404)
            return
        title, text = page
        body = (
            "<!doctype html><html lang=\"zh-CN\"><head>"
            f"<title>{title}</title></head><body><h1>{title}</h1><p>{text}</p></body></html>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *args: object) -> None:
        pass


def _run_cli(*args: object) -> str:
    environment = os.environ.copy()
    environment.pop("OPENAI_API_KEY", None)
    environment.pop("OPENAI_BASE_URL", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if value
    )
    result = subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    return result.stdout


def _assert_citations(markdown: str, project: dict[str, object]) -> None:
    sources = project.get("sources")
    if not isinstance(sources, list) or len(sources) != 2:
        raise AssertionError("续跑后的项目应保留两条来源")

    references = re.findall(
        r'^<a id="([^"]+)"></a>\n\[(\d+)\]\.', markdown, re.MULTILINE
    )
    reference_anchors = {anchor for anchor, _number in references}
    citations = re.findall(r"\[(\d+)\]\(#([^)]+)\)", markdown)
    if len(citations) < 2:
        raise AssertionError("报告中的研究发现缺少来源引用")
    if len(reference_anchors) < len(sources):
        raise AssertionError("报告没有保留续跑前后的参考文献锚点")
    if any(anchor not in reference_anchors for _number, anchor in citations):
        raise AssertionError("报告正文引用没有对应的参考文献锚点")


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ResearchPage)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix="resume-research-smoke-") as directory:
            workspace = Path(directory)
            project = workspace / "研究项目.json"
            report = workspace / "研究项目.report.md"
            base_url = f"http://127.0.0.1:{server.server_port}"
            first_url = f"{base_url}/first"
            second_url = f"{base_url}/second"
            first_finding = PAGES["/first"][1]
            second_finding = PAGES["/second"][1]

            _run_cli(
                "resume", "create", "--project", project,
                "--topic", "社区花园节水措施",
                "--question", "滴灌试点能带来什么变化？",
                "--question", "如何进一步减少不必要的浇水？",
            )
            _run_cli("resume", project, "--limit", "1", "--source", first_url)
            _run_cli("report-export", project)

            baseline = report.read_text(encoding="utf-8")
            if first_finding not in baseline:
                raise AssertionError("初始报告没有保留首个问题的来源发现")
            if second_finding in baseline:
                raise AssertionError("初始报告意外包含尚未回答问题的来源发现")

            resumed = _run_cli("resume", project, "--source", second_url)
            if "已将本次续跑内容追加到研究报告" not in resumed:
                raise AssertionError("续跑没有自动更新项目对应的默认研究报告")
            saved = json.loads(project.read_text(encoding="utf-8"))
            notes = saved.get("resume_session", {}).get("notes", [])
            if (
                len(notes) != 2
                or notes[0].get("is_addition") is True
                or notes[1].get("is_addition") is not True
            ):
                raise AssertionError("续跑笔记没有保留初始内容并标记新增结果")

            markdown = report.read_text(encoding="utf-8")
            if first_finding not in markdown or second_finding not in markdown:
                raise AssertionError("续跑报告未同时保留初始发现和新增发现")
            if "## 续跑新增内容（更新 1）" not in markdown:
                raise AssertionError("续跑报告没有清楚标出新增章节")
            _assert_citations(markdown, saved)

            resumed_findings = [
                finding
                for finding in load_report_evidence(project).findings
                if second_finding in finding.text and "本次新增：" in finding.text
            ]
            if len(resumed_findings) != 1:
                raise AssertionError("保存项目中应有且仅有一条关联续跑来源的新增发现")

            finding_readback = _run_cli(
                "report-evidence", project, "--finding", resumed_findings[0].number
            )
            citation_readback = _run_cli("report-evidence", project, "--citation", "2")
            if (
                second_finding not in finding_readback
                or "续跑研究来源" not in finding_readback
                or "续跑研究来源" not in citation_readback
            ):
                raise AssertionError(
                    "续跑结论或引用无法从保存项目中回读："
                    f"发现匹配={second_finding in finding_readback}，"
                    f"发现来源匹配={'续跑研究来源' in finding_readback}，"
                    f"引用匹配={'续跑研究来源' in citation_readback}"
                )

            print("续跑研究冒烟验证通过：初始发现保留、新增笔记已标记、两条来源引用均可回跳。")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    try:
        main()
    except (OSError, AssertionError, subprocess.SubprocessError) as error:
        raise SystemExit(f"续跑研究冒烟验证失败：{error}") from error
