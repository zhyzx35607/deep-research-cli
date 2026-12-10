"""精简验证真实 CLI 可将研究来源打包并离线解包阅读。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"


def _run_cli(*args: str | Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    source_path = str(ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        item for item in (source_path, env.get("PYTHONPATH", "")) if item
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", *map(str, args)],
        cwd=ROOT,
        env=env,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def _extract_bundle(bundle: Path, directory: Path) -> set[str]:
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
        archive.extractall(directory)
    return names


def test_real_research_sources_export_as_offline_bundle_and_filter_by_id():
    with TemporaryDirectory(prefix="source-bundle-smoke-") as temporary:
        work = Path(temporary)
        run = work / "renewables-run.json"
        shutil.copyfile(PROJECT, run)
        project_data = json.loads(run.read_text(encoding="utf-8"))
        sources = project_data["sources"]
        sources[0]["type"] = "web"
        run.write_text(json.dumps(project_data, ensure_ascii=False), encoding="utf-8")

        _run_cli("reading-list", "add", sources[0]["id"], "--run", run)
        _run_cli(
            "reading-list",
            "note",
            sources[0]["id"],
            "--run",
            run,
            "--note",
            "核对年度新增容量数据",
        )

        selected_bundle = work / "selected.zip"
        _run_cli("source-bundle", run, "--out", selected_bundle)
        selected_dir = work / "selected"
        selected_names = _extract_bundle(selected_bundle, selected_dir)

        assert {"来源目录.html", "引用信息.html", "引用信息.ris", "sources/01.html"} <= selected_names
        index_html = (selected_dir / "来源目录.html").read_text(encoding="utf-8")
        citations_html = (selected_dir / "引用信息.html").read_text(encoding="utf-8")
        citations_ris = (selected_dir / "引用信息.ris").read_text(encoding="utf-8")
        source_html = (selected_dir / "sources" / "01.html").read_text(encoding="utf-8")

        assert sources[0]["title"] in index_html
        assert sources[0]["url"] in citations_html
        assert "TY  - ELEC" in citations_ris
        assert sources[0]["id"] in citations_ris
        assert "核对年度新增容量数据" in citations_ris
        assert sources[0]["text"] in source_html
        assert all(f"sources/{number:02d}.html" not in selected_names for number in (2, 3))

        reading_list = Path(f"{run}.reading.json")
        saved_reading_list = reading_list.read_text(encoding="utf-8")
        failed_export = _run_cli("source-bundle", run, "--out", reading_list, check=False)
        assert failed_export.returncode != 0
        assert reading_list.read_text(encoding="utf-8") == saved_reading_list

        filtered_bundle = work / "filtered.zip"
        _run_cli(
            "source-bundle",
            run,
            "--source",
            sources[1]["id"],
            "--out",
            filtered_bundle,
        )
        filtered_dir = work / "filtered"
        filtered_names = _extract_bundle(filtered_bundle, filtered_dir)
        filtered_index = (filtered_dir / "来源目录.html").read_text(encoding="utf-8")
        filtered_source = (filtered_dir / "sources" / "01.html").read_text(encoding="utf-8")

        assert "sources/01.html" in filtered_names
        assert sources[1]["title"] in filtered_index
        assert sources[1]["text"] in filtered_source
        assert sources[0]["id"] not in filtered_index
