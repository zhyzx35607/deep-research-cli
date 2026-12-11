import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "renewables-run.json"


def _run_cli(*args):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_claim_matrix_cli_links_and_exports_research_evidence(tmp_path):
    run = tmp_path / FIXTURE.name
    shutil.copyfile(FIXTURE, run)
    original_run = run.read_bytes()
    sources = json.loads(run.read_text(encoding="utf-8"))["sources"]
    claim_matrix = tmp_path / "renewables-run.claim-matrix.json"
    output = tmp_path / "主张证据对照表.md"
    draft = "全球可再生能源装机正在增长。"
    final_claim = "全球可再生能源装机增长正在加快。"

    _run_cli("claim-matrix", "add", run, draft)
    saved = json.loads(claim_matrix.read_text(encoding="utf-8"))
    claim_id = saved["claims"][0]["id"]
    _run_cli("claim-matrix", "edit", run, claim_id, final_claim)
    _run_cli(
        "claim-matrix", "link", run, claim_id, sources[0]["id"], "--direction", "支持"
    )
    _run_cli(
        "claim-matrix", "link", run, claim_id, sources[1]["id"], "--direction", "反对"
    )
    _run_cli("claim-matrix", "export", run, "--out", output)

    saved = json.loads(claim_matrix.read_text(encoding="utf-8"))
    claim = saved["claims"][0]
    assert claim["text"] == final_claim
    assert {item["direction"] for item in claim["evidence"]} == {"support", "oppose"}
    markdown = output.read_text(encoding="utf-8")
    assert "主张" in markdown and "证据方向" in markdown
    assert final_claim in markdown and "支持" in markdown and "反对" in markdown
    assert "存在相反观点" in markdown
    for source in sources[:2]:
        assert source["title"] in markdown
        assert source["url"] in markdown
    assert run.read_bytes() == original_run
