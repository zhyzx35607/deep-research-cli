import json
from pathlib import Path

from deep_research import cli
from deep_research.report_catalog import list_reports


def _write_report(
    directory: Path,
    name: str,
    *,
    date: str,
    title: str,
    summary: str,
    tags: list[str],
    sources: list[dict[str, str]],
) -> Path:
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "date": date,
                "title": title,
                "summary": summary,
                "tags": tags,
                "sources": sources,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _catalog_reports(directory: Path) -> tuple[Path, Path, Path]:
    matching = _write_report(
        directory,
        "nested/储能研究.json",
        date="2026-04-15",
        title="电网储能采购研究",
        summary="比较储能采购方案与电网灵活性。",
        tags=["能源", "政策", "能源"],
        sources=[
            {"id": "source-1", "title": "能源统计", "url": "https://example.org/1"},
            {"id": "source-2", "title": "电网报告", "url": "https://example.org/2"},
        ],
    )
    outside_date = _write_report(
        directory,
        "日期不符.json",
        date="2025-12-31",
        title="电网储能采购研究",
        summary="日期范围以外的报告。",
        tags=["能源"],
        sources=[{"id": "source-3", "title": "旧报告", "url": "https://example.org/3"}],
    )
    keyword_miss = _write_report(
        directory,
        "关键词不符.json",
        date="2026-04-16",
        title="城市热岛观察",
        summary="城市绿地与热环境的观察。",
        tags=["政策"],
        sources=[{"id": "source-4", "title": "城市观察", "url": "https://example.org/4"}],
    )
    return matching, outside_date, keyword_miss


def test_list_reports_combines_date_tag_and_keyword_filters(tmp_path):
    matching, _, _ = _catalog_reports(tmp_path)

    results = list_reports(
        tmp_path,
        start_date="2026-04-01",
        end_date="2026-04-30",
        tags=("能源", "政策"),
        keyword="采购",
    )

    assert len(results) == 1
    assert results[0].path == matching


def test_list_reports_normalizes_duplicate_requested_and_report_tags(tmp_path):
    matching, _, _ = _catalog_reports(tmp_path)

    with_duplicates = list_reports(tmp_path, tags=("能源", "能源", "政策"))
    without_duplicates = list_reports(tmp_path, tags=("能源", "政策"))

    assert with_duplicates == without_duplicates
    assert len(with_duplicates) == 1
    assert with_duplicates[0].path == matching
    assert with_duplicates[0].tags == ("能源", "政策")


def test_list_reports_skips_source_only_json(tmp_path):
    _catalog_reports(tmp_path)
    source_only = tmp_path / "来源集合.json"
    source_only.write_text(
        json.dumps({"sources": [{"id": "source-1", "title": "仅来源数据"}]}),
        encoding="utf-8",
    )

    results = list_reports(tmp_path)

    assert all(entry.path != source_only for entry in results)


def test_report_catalog_cli_prints_no_results_message(tmp_path, capsys):
    _catalog_reports(tmp_path)

    assert (
        cli.main(["report-catalog", str(tmp_path), "--keyword", "不存在的内容"])
        == 0
    )

    assert "未找到" in capsys.readouterr().out


def test_report_catalog_cli_prints_source_count_summary_and_path(tmp_path, capsys):
    matching, _, _ = _catalog_reports(tmp_path)
    originals = {path: path.read_bytes() for path in tmp_path.rglob("*.json")}

    assert (
        cli.main(
            [
                "report-catalog",
                str(tmp_path),
                "--from-date",
                "2026-04-01",
                "--to-date",
                "2026-04-30",
                "--tag",
                "能源",
                "--tag",
                "政策",
                "--keyword",
                "采购",
            ]
        )
        == 0
    )

    output = capsys.readouterr().out
    assert str(matching.resolve()) in output
    assert "电网储能采购研究" in output
    assert "比较储能采购方案与电网灵活性。" in output
    assert "来源数" in output
    assert "| 2 |" in output
    assert {path: path.read_bytes() for path in originals} == originals
