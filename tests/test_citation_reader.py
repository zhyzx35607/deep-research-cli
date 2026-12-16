import json
from pathlib import Path

import pytest

from deep_research import cli
from deep_research.report_export import compose_report, render_markdown


@pytest.fixture(autouse=True)
def offline_reader(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("citation-read 不得联网、打开浏览器或调用模型")

    for name in ("fetch_source", "search_wikipedia", "synthesize"):
        monkeypatch.setattr(cli, name, fail)
    monkeypatch.setattr("socket.create_connection", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    monkeypatch.setattr("webbrowser.open", fail)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def _write_report(directory: Path, markdown: str, sources: list[dict]) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    report = directory / "夜读报告.md"
    report.write_text(markdown, encoding="utf-8")
    project = report.with_name(report.name + ".sources.json")
    project.write_text(
        json.dumps({"run_id": "night-reading", "sources": sources}, ensure_ascii=False),
        encoding="utf-8",
    )
    return report, project


@pytest.fixture
def saved_report(tmp_path):
    phrase = "原始记录显示晚八点前自习区通常满座。"
    sources = [
        {
            "id": "notes",
            "citation_number": 7,
            "title": "馆员值班原始记录",
            "url": "https://example.org/library/notes",
            "summary": "摘要不能替代保存的原文。",
            "text": (
                "无关背景资料。" * 180
                + "\n\n紧邻的上一句记录了观察时间。\n"
                + phrase
                + "\n紧邻的下一句记录了空位核验方法。\n\n"
                + "无关的附录资料。" * 180
            ),
        },
        {
            "id": "notice",
            "citation_number": 2,
            "title": "夜间开放通知",
            "url": "https://example.org/library/notice",
            "text": "通知原文独有内容：少儿阅览室仍在晚七点关闭。",
        },
    ]
    report, project = _write_report(
        tmp_path,
        "# 夜读报告\n\n## 使用情况\n\n"
        "原始记录显示晚八点前自习区通常满座。[7]\n"
        "同一段落还说明入口保留无障碍座位。\n\n"
        "对照观察同时核对通知和原始记录 [2, 7]。\n\n"
        "示例代码 `[88]` 不算引用。\n\n```text\n[89]\n```\n\n"
        "## 参考文献\n[99] 未在正文使用的来源。\n",
        sources,
    )
    return report, project, sources


def test_citation_read_help_exposes_report_number_list_and_saved_project(capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["citation-read", "--help"])

    assert error.value.code == 0
    output = capsys.readouterr().out
    assert "用法：" in output
    assert "--list" in output
    assert "--run" in output
    assert "引用" in output


def test_citation_read_lists_body_numbers_and_associated_paragraphs(saved_report, capsys):
    report, _, sources = saved_report
    assert cli.main(["citation-read", str(report), "--list"]) == 0
    listed = capsys.readouterr().out

    for number in (2, 7):
        assert f"[{number}]" in listed
    for source in sources:
        assert source["title"] in listed
    assert "原始记录显示晚八点前自习区通常满座" in listed
    assert "同一段落还说明入口保留无障碍座位" in listed
    assert "对照观察同时核对通知和原始记录" in listed
    assert "[88]" not in listed
    assert "[89]" not in listed
    assert "[99]" not in listed

    assert cli.main(["citation-read", str(report)]) == 0
    assert capsys.readouterr().out == listed


def test_citation_read_selects_sparse_number_and_saved_text_with_adjacent_context(
    saved_report, capsys
):
    report, _, _ = saved_report
    assert cli.main(["citation-read", str(report), "7"]) == 0

    output = capsys.readouterr().out
    assert "[7]" in output
    assert "馆员值班原始记录" in output
    assert "https://example.org/library/notes" in output
    assert "原始记录显示晚八点前自习区通常满座" in output
    assert "紧邻的上一句记录了观察时间" in output
    assert "紧邻的下一句记录了空位核验方法" in output
    assert "同一段落还说明入口保留无障碍座位" in output
    assert "对照观察同时核对通知和原始记录" in output
    assert "通知原文独有内容" not in output


def test_citation_read_does_not_resolve_sparse_numbers_by_source_array_order(saved_report, capsys):
    report, project, sources = saved_report
    assert cli.main(["citation-read", str(report), "2"]) == 0
    first = capsys.readouterr().out
    assert "夜间开放通知" in first
    assert "https://example.org/library/notice" in first
    assert "通知原文独有内容" in first
    assert "紧邻的上一句" not in first

    data = json.loads(project.read_text(encoding="utf-8"))
    data["sources"] = list(reversed(sources))
    project.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["citation-read", str(report), "2"]) == 0
    assert capsys.readouterr().out == first


@pytest.mark.parametrize("fields", [{}, {"summary": "只有摘要，不能标作保存的原文。"}])
def test_citation_read_explicitly_reports_missing_original_without_fetching(
    tmp_path, capsys, fields
):
    report, _ = _write_report(
        tmp_path,
        "# 结论\n\n报告中的待核验说法 [4]。\n",
        [
            {
                "id": "summary-only",
                "citation_number": 4,
                "title": "仅保留链接的来源",
                "url": "https://example.org/summary-only",
                **fields,
            }
        ],
    )

    assert cli.main(["citation-read", str(report), "4"]) == 0
    output = capsys.readouterr().out
    assert "报告中的待核验说法" in output
    assert "仅保留链接的来源" in output
    assert "https://example.org/summary-only" in output
    assert "未保存原文" in output


def test_citation_read_invalid_number_names_available_report_numbers(saved_report, capsys):
    report, _, _ = saved_report

    assert cli.main(["citation-read", str(report), "3"]) != 0
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert "3" in output
    assert "[2]" in output
    assert "[7]" in output
    assert "可" in output
    assert "Traceback" not in output


@pytest.mark.parametrize("target", ["#source-right", "https://example.org/right"])
def test_citation_read_explicit_target_takes_priority_over_saved_number(tmp_path, capsys, target):
    phrase = "正确来源记录了周末预约的实际开放时段。"
    report, _ = _write_report(
        tmp_path,
        f"# 核对\n\n{phrase} [7]({target})\n",
        [
            {
                "id": "wrong",
                "citation_number": 7,
                "title": "编号相同但并非链接目标",
                "url": "https://example.org/wrong",
                "text": "错误来源独有的保存正文，不得借用。",
            },
            {
                "id": "right",
                "citation_number": 42,
                "title": "链接明确指定的正确来源",
                "url": "https://example.org/right",
                "text": f"正确原文前一句提供观察条件。{phrase}正确原文后一句说明限制。",
            },
        ],
    )

    assert cli.main(["citation-read", str(report), "7"]) == 0
    output = capsys.readouterr().out
    assert "[7]" in output
    assert "链接明确指定的正确来源" in output
    assert "https://example.org/right" in output
    assert "正确原文前一句提供观察条件" in output
    assert "正确原文后一句说明限制" in output
    assert "编号相同但并非链接目标" not in output
    assert "https://example.org/wrong" not in output
    assert "错误来源独有的保存正文" not in output
    assert "[42]" not in output


def test_citation_read_unknown_anchor_never_falls_back_to_matching_saved_number(tmp_path, capsys):
    report, _ = _write_report(
        tmp_path,
        "# 核对\n\n仍未找到来源的报告说法 [7](#source-missing)。\n",
        [
            {
                "id": "known",
                "citation_number": 7,
                "title": "不能借用的同号来源",
                "url": "https://example.org/known",
                "text": "不能借用的另一份原文内容。",
            }
        ],
    )

    assert cli.main(["citation-read", str(report), "7"]) == 0
    output = capsys.readouterr().out
    assert "仍未找到来源的报告说法" in output
    assert "来源" in output
    assert "未" in output or "无法" in output
    assert "不能借用的同号来源" not in output
    assert "https://example.org/known" not in output
    assert "不能借用的另一份原文内容" not in output


def test_citation_read_conflicting_number_does_not_choose_a_source_by_array_order(tmp_path, capsys):
    sources = [
        {
            "id": source_id,
            "citation_number": 7,
            "title": title,
            "url": f"https://example.org/{source_id}",
            "text": text,
        }
        for source_id, title, text in (
            ("alpha", "有歧义的来源甲", "来源甲独有原文，不得默认选择。"),
            ("beta", "有歧义的来源乙", "来源乙独有原文，不得默认选择。"),
        )
    ]
    report, project = _write_report(
        tmp_path, "# 核对\n\n这一处同号引用无法唯一对应 [7]。\n", sources
    )

    assert cli.main(["citation-read", str(report), "7"]) == 0
    first = capsys.readouterr().out
    assert "这一处同号引用无法唯一对应" in first
    assert "来源甲独有原文" not in first
    assert "来源乙独有原文" not in first
    assert any(
        word in first
        for word in ("冲突", "歧义", "无法唯一", "未匹配", "未识别", "多条来源", "多个来源")
    )

    data = json.loads(project.read_text(encoding="utf-8"))
    data["sources"].reverse()
    project.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["citation-read", str(report), "7"]) == 0
    assert capsys.readouterr().out == first


def test_citation_read_same_url_keeps_each_report_number_and_its_paragraphs(tmp_path, capsys):
    url = "https://example.org/shared"
    report, _ = _write_report(
        tmp_path,
        f"# 核对\n\n第一处报告段落记录了上午的开放情况。 [7]({url})\n\n"
        f"第二处报告段落记录了傍晚的预约情况。 [12]({url})\n",
        [
            {
                "id": "shared",
                "title": "两处引用共用的来源",
                "url": url,
                "text": "上午的开放情况已记录。傍晚的预约情况也已记录。",
            }
        ],
    )

    assert cli.main(["citation-read", str(report), "--list"]) == 0
    listing = capsys.readouterr().out
    assert "[7]" in listing
    assert "[12]" in listing

    for number, present, absent in (
        (7, "第一处报告段落", "第二处报告段落"),
        (12, "第二处报告段落", "第一处报告段落"),
    ):
        assert cli.main(["citation-read", str(report), str(number)]) == 0
        output = capsys.readouterr().out
        assert f"[{number}]" in output
        assert "两处引用共用的来源" in output
        assert url in output
        assert present in output
        assert absent not in output


def test_citation_read_real_report_export_resolves_anchors_after_source_reordering(
    tmp_path, capsys
):
    sources = [
        {
            "id": "export-one",
            "title": "导出来源甲",
            "url": "https://example.org/export-one",
            "text": "导出来源甲独有原文：儿童活动安排在周六上午。",
        },
        {
            "id": "export-two",
            "title": "导出来源乙",
            "url": "https://example.org/export-two",
            "text": "导出来源乙独有原文：成人活动安排在周日下午。",
        },
    ]
    markdown = render_markdown(
        compose_report({"question": "核对两个活动的时间", "sources": sources})
    )
    assert "[2](#source-export-two)" in markdown
    assert '<a id="source-export-two"></a>' in markdown
    report, _ = _write_report(tmp_path, markdown, list(reversed(sources)))

    assert cli.main(["citation-read", str(report), "2"]) == 0
    output = capsys.readouterr().out
    assert "导出来源乙" in output
    assert "https://example.org/export-two" in output
    assert "导出来源乙独有原文" in output
    assert "导出来源甲独有原文" not in output
    assert "https://example.org/export-one" not in output


def test_citation_read_explicit_run_resolves_snapshot_relative_to_project_not_cwd(
    tmp_path, monkeypatch, capsys
):
    phrase = "本地快照记录了培训教室每周三下午开放。"
    report, _ = _write_report(
        tmp_path / "reports",
        f"# 快照核对\n\n{phrase} [6]\n",
        [
            {
                "id": "sidecar",
                "citation_number": 6,
                "title": "显式项目应覆盖这份自动元数据",
                "url": "https://example.org/sidecar",
                "text": "不得使用自动侧车来源的原文。",
            }
        ],
    )
    saved_directory = tmp_path / "saved-project"
    snapshot_directory = saved_directory / "project.json.snapshots"
    snapshot_directory.mkdir(parents=True)
    snapshot = snapshot_directory / "raw.md"
    snapshot.write_text(
        "# 培训教室本地快照\n\n原始链接：<https://example.org/snapshot>\n\n"
        "保存时间：2026-01-03T09:30:00Z\n\n---\n\n"
        f"快照中紧邻前句说明了记录范围。\n{phrase}\n快照中紧邻后句保留了适用条件。\n",
        encoding="utf-8",
    )
    project = saved_directory / "project.json"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "snapshot",
                        "citation_number": 6,
                        "title": "培训教室本地快照",
                        "url": "https://example.org/snapshot",
                        "summary": "这是来源摘要，不是保存原文。",
                        "snapshot": {"path": "project.json.snapshots/raw.md"},
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    unrelated_directory = tmp_path / "unrelated-cwd"
    unrelated_directory.mkdir()
    monkeypatch.chdir(unrelated_directory)

    assert cli.main(["citation-read", str(report), "6", "--run", str(project)]) == 0
    output = capsys.readouterr().out
    assert "培训教室本地快照" in output
    assert "https://example.org/snapshot" in output
    assert "快照中紧邻前句说明了记录范围" in output
    assert "快照中紧邻后句保留了适用条件" in output
    assert "显式项目应覆盖这份自动元数据" not in output
    assert "不得使用自动侧车来源的原文" not in output


def test_citation_read_preserves_all_existing_files_and_creates_no_artifacts(
    saved_report, tmp_path, capsys
):
    report, _, _ = saved_report
    snapshot_directory = tmp_path / "existing.snapshots"
    snapshot_directory.mkdir()
    snapshot = snapshot_directory / "原文.md"
    snapshot.write_text("已有的本地快照不得改写。", encoding="utf-8")
    before = {
        path.relative_to(tmp_path): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in tmp_path.rglob("*")
        if path.is_file()
    }

    for selection, expected_status in ((["--list"], 0), (["7"], 0), (["2"], 0), (["3"], 1)):
        assert cli.main(["citation-read", str(report), *selection]) == expected_status
        capsys.readouterr()

    after = {
        path.relative_to(tmp_path): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in tmp_path.rglob("*")
        if path.is_file()
    }
    assert after == before


def test_citation_read_preserves_requested_order_for_multiple_numbers(saved_report, capsys):
    report, _, _ = saved_report

    for requested, expected_titles in (
        (("2", "7"), ("夜间开放通知", "馆员值班原始记录")),
        (("7", "2"), ("馆员值班原始记录", "夜间开放通知")),
    ):
        assert cli.main(["citation-read", str(report), *requested]) == 0
        output = capsys.readouterr().out
        positions = [output.index(title) for title in expected_titles]
        assert positions == sorted(positions)


def test_citation_read_labels_summary_as_non_original(tmp_path, capsys):
    report, _ = _write_report(
        tmp_path,
        "# 核对\n\n报告中的待核验说法 [4]。\n",
        [
            {
                "id": "summary-only",
                "citation_number": 4,
                "title": "仅有摘要的来源",
                "url": "https://example.org/summary-only",
                "summary": "这里保存的是摘要，不是来源原文。",
            }
        ],
    )

    assert cli.main(["citation-read", str(report), "4"]) == 0
    output = capsys.readouterr().out
    assert "原文状态：未保存原文；仅有摘要（非原文）。" in output
    assert "摘要（非原文）：" in output
    assert "这里保存的是摘要，不是来源原文。" in output


def test_citation_read_labels_unmatched_original_as_beginning_only(tmp_path, capsys):
    report, _ = _write_report(
        tmp_path,
        "# 核对\n\n报告中的独特说法没有出现在来源中 [5]。\n",
        [
            {
                "id": "long-original",
                "citation_number": 5,
                "title": "保存了较长原文的来源",
                "url": "https://example.org/long-original",
                "text": "原文开头标记。" + "无关背景资料。" * 120 + "原文末尾标记。",
            }
        ],
    )

    assert cli.main(["citation-read", str(report), "5"]) == 0
    output = capsys.readouterr().out
    assert "原文定位：未能定位到报告对应片段；以下仅显示该来源原文开头。" in output
    assert "原文开头标记。" in output
    assert "原文末尾标记。" not in output


@pytest.mark.parametrize("snapshot_kind", ["path_escape", "symlink"])
def test_citation_read_rejects_snapshot_paths_outside_snapshot_directory(
    tmp_path, capsys, snapshot_kind
):
    report, _ = _write_report(
        tmp_path / "reports",
        "# 核对\n\n报告中的待核验说法 [6]。\n",
        [],
    )
    project_directory = tmp_path / "project"
    project_directory.mkdir()
    project = project_directory / "project.json"
    snapshot_directory = project.with_name(project.name + ".snapshots")
    snapshot_directory.mkdir()
    external = tmp_path / "external.md"
    external.write_text("不应读取的外部快照机密内容。", encoding="utf-8")
    if snapshot_kind == "path_escape":
        snapshot_path = "../external.md"
    else:
        (snapshot_directory / "linked.md").symlink_to(external)
        snapshot_path = "project.json.snapshots/linked.md"
    project.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "external-snapshot",
                        "citation_number": 6,
                        "title": "尝试指向目录外的快照",
                        "url": "https://example.org/external-snapshot",
                        "snapshot": {"path": snapshot_path},
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    assert cli.main(["citation-read", str(report), "6", "--run", str(project)]) == 0
    output = capsys.readouterr().out
    assert "尝试指向目录外的快照" in output
    assert "未保存原文" in output
    assert "不应读取的外部快照机密内容。" not in output
