import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from deep_research.cli import main
from deep_research.feed_inbox import parse_feed, select_entries


def test_rss_atom_parsing_and_article_keyword_selection():
    rss = """<rss version="2.0"><channel><title>水岸研究</title>
      <item><guid>note-1</guid><title>潮汐变化</title><link>/tide</link>
      <pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate>
      <description><![CDATA[<p>河口水位的长期观测记录。</p>]]></description></item>
    </channel></rss>""".encode()
    rss_title, rss_entries = parse_feed(rss, "https://feed.example.org/rss.xml")
    assert rss_title == "水岸研究"
    assert rss_entries[0]["url"] == "https://feed.example.org/tide"
    assert rss_entries[0]["summary"] == "河口水位的长期观测记录。"

    atom = """<feed xmlns="http://www.w3.org/2005/Atom" xml:base="/updates/">
      <title>能源观察</title><entry><id>tag:example.org,2026:storage</id>
      <title>储能进展</title><link rel="alternate" href="storage"/>
      <updated>2026-12-08T09:00:00Z</updated>
      <summary type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml">
      <p>电池储能</p><p>成本变化</p></div></summary>
      </entry></feed>""".encode()
    atom_title, atom_entries = parse_feed(atom, "https://feed.example.org/atom.xml")
    assert atom_title == "能源观察"
    assert atom_entries[0]["url"] == "https://feed.example.org/updates/storage"
    assert atom_entries[0]["summary"] == "电池储能 成本变化"
    entries = [
        {"id": str(index), **entry}
        for index, entry in enumerate(rss_entries + atom_entries)
    ]
    selected = select_entries(
        {
            "subscriptions": [],
            "entries": entries,
            "latest_new_ids": [],
        },
        keywords=["成本变化"],
    )
    assert [entry["title"] for entry in selected] == ["储能进展"]


@pytest.mark.parametrize(
    "feed",
    [
        (
            b"<rss><channel><title>Test</title><item><guid isPermaLink=\"false\">missing-link</guid>"
            b"<title>No link</title><link>  </link></item></channel></rss>"
        ),
        (
            b'<feed xmlns="http://www.w3.org/2005/Atom"><title>Test</title><entry>'
            b"<id>missing-link</id><title>No link</title><link href=\"  \"/>"
            b"</entry></feed>"
        ),
    ],
    ids=["rss", "atom"],
)
def test_parse_feed_skips_entries_without_article_link(feed):
    _, entries = parse_feed(feed, "https://feed.example.org/rss.xml")

    assert entries == []


def test_feed_help_and_update_errors_use_simplified_chinese(tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["feed", "update", "--help"])
    assert exit_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "用法：" in help_text
    assert "选项：" in help_text
    assert "仅更新此订阅" in help_text
    assert "按标题或摘要匹配任一关键词筛选" in help_text
    assert "options:" not in help_text

    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "管理研究项目的 RSS 和 Atom 订阅" in help_text

    with pytest.raises(SystemExit) as exit_info:
        main(["feed", "--help"])
    assert exit_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "手动更新订阅并显示本次新增条目" in help_text

    with pytest.raises(SystemExit) as exit_info:
        main(["feed"])
    assert exit_info.value.code == 2
    error_text = capsys.readouterr().err
    assert "缺少必需参数：子命令" in error_text
    assert "error:" not in error_text

    class MissingFeed(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/articles.rss":
                item_url = f"http://127.0.0.1:{self.server.server_port}/article"
                body = (
                    "<rss version='2.0'><channel><title>研究来源</title><item>"
                    "<guid>entry-1</guid><title>可导入文章</title>"
                    f"<link>{item_url}</link><description>文章摘要</description>"
                    "</item></channel></rss>"
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/rss+xml")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), MissingFeed)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    project_path = tmp_path / "研究.json"
    project_path.write_text(json.dumps({"sources": []}), encoding="utf-8")
    feed_url = f"http://127.0.0.1:{server.server_port}/missing.rss"
    try:
        assert main(["feed", "add", feed_url, "--run", str(project_path)]) == 0
        capsys.readouterr()
        assert main(["feed", "update", "--run", str(project_path)]) == 1
        error_text = capsys.readouterr().err
        assert "更新失败：" in error_text
        assert "订阅服务器返回 HTTP 404 错误" in error_text
        assert "HTTP Error" not in error_text

        articles_url = f"http://127.0.0.1:{server.server_port}/articles.rss"
        assert main(["feed", "add", articles_url, "--run", str(project_path)]) == 0
        capsys.readouterr()
        assert (
            main(
                [
                    "feed",
                    "update",
                    "--subscription",
                    "feed-2",
                    "--run",
                    str(project_path),
                ]
            )
            == 0
        )
        capsys.readouterr()
        assert (
            main(
                [
                    "feed",
                    "import",
                    "--subscription",
                    "feed-2",
                    "--entry",
                    "entry-1",
                    "--run",
                    str(project_path),
                ]
            )
            == 1
        )
        import_error = capsys.readouterr().err
        assert "原文服务器返回 HTTP 404 错误" in import_error
        assert "HTTP Error" not in import_error
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_rss_guid_permalink_fallback_and_keyword_whitespace():
    rss_with_guid_links = """<rss version="2.0"><channel><title>链接回退</title>
      <item><guid>https://feed.example.org/from-guid</guid><title>GUID 链接</title></item>
      <item><guid isPermaLink="false">opaque-id</guid><title>没有文章链接</title><link> </link></item>
      </channel></rss>""".encode()
    _, fallback_entries = parse_feed(rss_with_guid_links, "https://feed.example.org/rss.xml")
    assert [entry["url"] for entry in fallback_entries] == [
        "https://feed.example.org/from-guid"
    ]
    assert [
        entry["id"]
        for entry in select_entries(
            {
                "subscriptions": [],
                "entries": [{"id": "entry-1", "title": "储能动态", "summary": "成本变化"}],
                "latest_new_ids": [],
            },
            keywords=[" 储能 "],
        )
    ] == ["entry-1"]


def test_cli_updates_history_filters_and_imports_selected_article(tmp_path, capsys):
    class Site(BaseHTTPRequestHandler):
        feed = b""

        def do_GET(self):
            if self.path == "/rss.xml":
                payload, content_type = self.feed, "application/rss+xml"
            else:
                slug = self.path.rsplit("/", 1)[-1].split(".", 1)[0]
                payload = (
                    f"<html><head><title>{slug} 研究</title></head><body><h1>{slug} 研究</h1>"
                    "<p>这是一段用于研究来源的原创说明，记录技术背景、观察方法和主要发现，"
                    "可以帮助研究者核对来源正文并将资料与项目中的其他证据进行比较。</p></body></html>"
                ).encode()
                content_type = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    project_path = tmp_path / "研究.json"
    project_path.write_text(
        json.dumps(
            {
                "run_id": "研究",
                "topic": "研究主题",
                "sources": [
                    {
                        "title": "旧版来源（缺少编号）",
                        "url": f"{base_url}/seed.html",
                        "text": "原有正文",
                    },
                    {
                        "id": "source-1",
                        "title": "已有编号来源",
                        "url": f"{base_url}/seed-two.html",
                        "text": "已有编号正文",
                    },
                    {
                        "source_id": "custom-source",
                        "title": "旧字段编号来源",
                        "url": f"{base_url}/seed-three.html",
                        "text": "自定义编号正文",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    try:
        Site.feed = _rss(
            base_url,
            [
                ("tide-1", "潮汐观测", "tide.html", "河口的水位观察"),
                ("wind-1", "风场变化", "wind.html", "沿岸风速与季节"),
            ],
        )
        assert (
            main(
                [
                    "feed",
                    "add",
                    f"{base_url}/rss.xml",
                    "--name",
                    "本地研究订阅",
                    "--run",
                    str(project_path),
                ]
            )
            == 0
        )
        assert main(["feed", "list", "--run", str(project_path)]) == 0
        assert "feed-1\t本地研究订阅" in capsys.readouterr().out
        assert main(["feed", "update", "--run", str(project_path)]) == 0
        first_update = capsys.readouterr().out
        assert "新增 2 篇文章" in first_update
        assert "本地研究订阅 · 潮汐观测" in first_update
        assert "发布日期：Mon, 07 Dec 2026 10:00:00 GMT" in first_update
        assert "摘要：河口的水位观察" in first_update
        assert f"原链接：{base_url}/tide.html" in first_update

        Site.feed = _rss(
            base_url,
            [
                ("tide-1", "潮汐观测", "tide.html", "河口的水位观察"),
                ("wind-1", "风场变化", "wind.html", "沿岸风速与季节"),
                ("storage-1", "储能研究动态", "storage.html", "电池储能材料与成本"),
            ],
        )
        assert main(["feed", "update", "--run", str(project_path)]) == 0
        second_update = capsys.readouterr().out
        assert "新增 1 篇文章" in second_update
        assert "储能研究动态" in second_update
        assert "潮汐观测" not in second_update
        assert main(["feed", "entries", "--run", str(project_path)]) == 0
        history = capsys.readouterr().out
        assert all(title in history for title in ("潮汐观测", "风场变化", "储能研究动态"))

        # A feed may revise its GUID while keeping the same article URL. It is still
        # the same article for this subscription and must not appear as new.
        Site.feed = _rss(
            base_url,
            [
                ("tide-1", "潮汐观测", "tide.html", "河口的水位观察"),
                ("wind-1", "风场变化", "wind.html", "沿岸风速与季节"),
                (
                    "storage-revised",
                    "储能研究动态（修订）",
                    "storage.html",
                    "电池储能材料与成本",
                ),
            ],
        )
        assert main(["feed", "update", "--run", str(project_path)]) == 0
        same_link_update = capsys.readouterr().out
        assert "新增 0 篇文章" in same_link_update
        assert "储能研究动态（修订）" not in same_link_update

        # A stable RSS GUID identifies the same article even if its link changes.
        Site.feed = _rss(
            base_url,
            [
                ("tide-1", "潮汐观测", "tide.html", "河口的水位观察"),
                ("wind-1", "风场变化", "wind.html", "沿岸风速与季节"),
                (
                    "storage-1",
                    "储能研究动态（迁移链接）",
                    "storage-moved.html",
                    "电池储能材料与成本",
                ),
            ],
        )
        assert main(["feed", "update", "--run", str(project_path)]) == 0
        changed_link_update = capsys.readouterr().out
        assert "新增 0 篇文章" in changed_link_update
        assert "储能研究动态（迁移链接）" not in changed_link_update

        assert main(["feed", "import", "--run", str(project_path), "--keyword", "储能"]) == 0
        imported = capsys.readouterr().out
        assert "已加入来源 [source-4]" in imported
        project = json.loads(project_path.read_text(encoding="utf-8"))
        source = project["sources"][3]
        assert source["url"] == f"{base_url}/storage.html"
        assert "主要发现" in source["text"]
        assert [item["id"] for item in project["sources"]] == [
            "source-1-2",
            "source-1",
            "custom-source",
            "source-4",
        ]

        assert main(["feed", "remove", "feed-1", "--run", str(project_path)]) == 0
        assert "缓存条目已删除" in capsys.readouterr().out
        inbox = json.loads(Path(f"{project_path}.feeds.json").read_text(encoding="utf-8"))
        assert inbox["subscriptions"] == []
        assert inbox["entries"] == []
        assert len(json.loads(project_path.read_text(encoding="utf-8"))["sources"]) == 4
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def _rss(base_url, entries):
    items = "".join(
        f"<item><guid>{identifier}</guid><title>{title}</title>"
        f"<link>{base_url}/{path}</link><pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate>"
        f"<description><![CDATA[<p>{summary}</p>]]></description></item>"
        for identifier, title, path, summary in entries
    )
    return (
        f"<rss version='2.0'><channel><title>本地研究订阅</title>{items}</channel></rss>".encode()
    )
