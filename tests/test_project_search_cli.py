import json

import pytest
from reportlab.pdfgen.canvas import Canvas

from deep_research.cli import main


@pytest.fixture
def projects(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    project = tmp_path / "coast.json"
    data = {
        "run_id": "alpha",
        "topic": "沿海电网",
        "conclusions": ["调度建议：Storage can reduce peak demand."],
        "sources": [
            {
                "id": "survey",
                "title": "电站调查",
                "url": "https://example.org/survey",
                "text": "初步调查。",
            }
        ],
    }
    project.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    report = tmp_path / "reports" / "custom.md"
    args = ["report-export", str(project), "--out", str(report), "--title", "调度简报"]
    assert main(args) == 0
    data = json.loads(project.read_text(encoding="utf-8"))
    data["sources"][0]["text"] = (
        "调查背景：" + "沿海电站的统计数据。" * 15 + "实测结果：storage loss fell."
    )
    project.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    path = tmp_path / "容量统计.pdf"
    pdf = Canvas(str(path))
    pdf.setTitle("Inland survey")
    pdf.drawString(48, 790, "Cover")
    pdf.showPage()
    pdf.drawString(48, 790, "Storage capacity doubled.")
    pdf.save()
    assert main(["local-pdf", "import", str(path), "--run", "beta.json"]) == 0
    path.unlink()
    capsys.readouterr()
    return project, report


def test_search_across_projects_and_export_markdown(projects, capsys):
    project, report = projects
    args = ["search", "storage", "--runs-dir", str(project.parent)]
    assert main([*args, "--out", "matches.md"]) == 0
    for output in (
        capsys.readouterr().out,
        (project.parent / "matches.md").read_text(encoding="utf-8"),
    ):
        assert "沿海电网" in output and "beta" in output
        assert "调度简报" in output and str(report) in output
        assert "调度建议" in output and "**Storage** can reduce peak demand" in output
        assert "电站调查" in output and "https://example.org/survey" in output
        assert "实测结果" in output and "**storage** loss fell" in output
        assert "Inland survey" in output and "**Storage** capacity doubled" in output
        assert "容量统计.pdf" in output and "第 2 页" in output


def test_search_filters_by_project_id_and_type(projects, capsys):
    project, _ = projects
    args = ["search", "storage", "--runs-dir", str(project.parent), "--format", "json"]
    assert main([*args, "--project", "alpha"]) == 0
    hits = json.loads(capsys.readouterr().out)["hits"]
    assert [(hit["run_id"], hit["kind"]) for hit in hits] == [
        ("alpha", "report"),
        ("alpha", "source"),
    ]

    assert main([*args, "--type", "source"]) == 0
    hits = json.loads(capsys.readouterr().out)["hits"]
    assert sorted(hit["title"] for hit in hits) == ["Inland survey", "电站调查"]
    pdf_hit = next(hit for hit in hits if hit["title"] == "Inland survey")
    assert pdf_hit["filename"] == "容量统计.pdf"
    assert pdf_hit["physical_pages"] == [2]


def test_search_project_path_without_runs_directory_and_show_context(projects, capsys):
    project, report = projects
    args = ["search", "storage", "--project", str(project)]
    assert main([*args, "--type", "report"]) == 0
    reports = capsys.readouterr().out
    assert str(report) in reports and "调度建议" in reports
    assert "实测结果" not in reports and "capacity doubled" not in reports

    assert main(args) == 0
    listing = capsys.readouterr().out
    assert "实测结果" in listing and "调查背景" not in listing
    assert main([*args, "--show", "2"]) == 0
    detail = capsys.readouterr().out
    assert "调查背景" in detail and "**storage** loss fell" in detail
    assert "调度建议" not in detail and "capacity doubled" not in detail


def test_search_rejects_missing_result_and_protects_project_from_export(projects, capsys):
    project, _ = projects
    original = project.read_bytes()
    args = ["search", "storage", "--project", str(project)]

    assert main([*args, "--show", "99"]) == 1
    assert "不存在编号 99" in capsys.readouterr().err

    assert main([*args, "--out", str(project)]) == 1
    assert "不能覆盖研究项目" in capsys.readouterr().err
    assert project.read_bytes() == original
