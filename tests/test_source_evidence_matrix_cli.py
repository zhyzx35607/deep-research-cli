import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "renewables-run.json"


def _run_cli(*args):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in (str(ROOT / "src"), environment.get("PYTHONPATH", "")) if path
    )
    return subprocess.run(
        [sys.executable, "-m", "deep_research", "source-evidence-matrix", *map(str, args)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_cli_exports_project_source_links_and_evidence_excerpts(tmp_path):
    output = tmp_path / "renewables-evidence.md"

    _run_cli(PROJECT, "--out", output)

    markdown = output.read_text(encoding="utf-8")
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    assert "| 来源 | 摘要 | 证据摘录 |" in markdown
    for source in project["sources"]:
        assert source["url"] in markdown

    assert "Global renewable capacity additions reached almost 510 gigawatts in 2023" in markdown
    assert "Global renewable power capacity increased by 473 gigawatts in 2023" in markdown


def test_cli_groups_explicit_question_evidence_and_keeps_project_source_urls(tmp_path):
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    questions_path = tmp_path / "questions.json"
    output = tmp_path / "question-evidence.md"
    questions_path.write_text(
        json.dumps(
            {
                "version": 1,
                "topic": project["topic"],
                "sources": [
                    {
                        "id": "iea-renewables-2024",
                        "title": "Renewables 2024",
                        "url": "https://example.invalid/stale-iea-url",
                    },
                    {
                        "id": "irena-statistics-2024",
                        "title": "Renewable Capacity Statistics 2024",
                        "url": "https://example.invalid/stale-irena-url",
                    },
                ],
                "questions": [
                    {
                        "id": "q1",
                        "text": "How much renewable capacity did IEA report?",
                        "parent_id": None,
                        "position": 1,
                        "status": "todo",
                        "evidence": [
                            {
                                "source_id": "iea-renewables-2024",
                                "summary": "IEA reports almost 510 gigawatts of additions.",
                                "quote": "Global renewable capacity additions reached almost 510 gigawatts in 2023",
                            }
                        ],
                    },
                    {
                        "id": "q2",
                        "text": "How much renewable capacity did IRENA report?",
                        "parent_id": None,
                        "position": 2,
                        "status": "todo",
                        "evidence": [
                            {
                                "source_id": "irena-statistics-2024",
                                "summary": "IRENA reports 473 gigawatts of additions.",
                                "quote": "Global renewable power capacity increased by 473 gigawatts in 2023",
                            }
                        ],
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    _run_cli(PROJECT, "--questions", questions_path, "--out", output)

    markdown = output.read_text(encoding="utf-8")
    assert "How much renewable capacity did IEA report?" in markdown
    assert "How much renewable capacity did IRENA report?" in markdown
    iea_quote = "Global renewable capacity additions reached almost 510 gigawatts in 2023"
    irena_quote = "Global renewable power capacity increased by 473 gigawatts in 2023"
    assert iea_quote in markdown and irena_quote in markdown
    iea_position = markdown.index("How much renewable capacity did IEA report?")
    irena_position = markdown.index("How much renewable capacity did IRENA report?")
    assert iea_position < markdown.index(iea_quote) < irena_position
    assert markdown.index(irena_quote) > irena_position
    assert "数值不同" not in markdown

    for source in project["sources"][:2]:
        assert source["url"] in markdown
    assert "https://example.invalid/stale-iea-url" not in markdown
    assert "https://example.invalid/stale-irena-url" not in markdown


def test_cli_flags_comparable_differences_only_within_the_same_question(tmp_path):
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    questions_path = tmp_path / "questions.json"
    output = tmp_path / "question-evidence.md"
    questions_path.write_text(
        json.dumps(
            {
                "topic": project["topic"],
                "questions": [
                    {
                        "id": "additions",
                        "text": "2023 年新增可再生能源装机容量是多少？",
                        "evidence": [
                            {
                                "source_id": "iea-renewables-2024",
                                "quote": "Global renewable capacity additions reached almost 510 gigawatts in 2023.",
                            },
                            {
                                "source_id": "irena-statistics-2024",
                                "quote": "Global renewable power capacity increased by 473 gigawatts in 2023.",
                            },
                        ],
                    },
                    {
                        "id": "total",
                        "text": "2023 年末总装机容量是多少？",
                        "evidence": [
                            {
                                "source_id": "irena-statistics-2024",
                                "quote": "At the end of 2023, total renewable power capacity stood at 3,870 gigawatts.",
                            }
                        ],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    _run_cli(PROJECT, "--questions", questions_path, "--out", output)

    markdown = output.read_text(encoding="utf-8")
    assert markdown.count("需核对统计口径与范围") == 1
    assert "约 510 GW" in markdown
    assert "473 GW" in markdown
    assert "3,870 GW" not in markdown


def test_cli_preserves_local_file_source_links(tmp_path):
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    local_source = tmp_path / "原始报告.pdf"
    project["sources"][0]["url"] = local_source.as_uri()
    project_path = tmp_path / "project.json"
    output = tmp_path / "matrix.md"
    project_path.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")

    _run_cli(project_path, "--out", output)

    markdown = output.read_text(encoding="utf-8")
    assert f"<{local_source.as_uri()}>" in markdown


def test_cli_writes_markdown_to_stdout_when_only_project_is_given():
    completed = _run_cli(PROJECT)

    assert (
        "Global renewable capacity additions reached almost 510 gigawatts in 2023"
        in completed.stdout
    )
    assert "https://www.iea.org/reports/renewables-2024" in completed.stdout
