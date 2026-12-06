#!/usr/bin/env python3
"""启动一个可供主题更新示例使用的本地原创资料站。"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


class ArticleSite(BaseHTTPRequestHandler):
    """Serve a small directory of standalone HTML articles."""

    articles_dir = Path(__file__).with_name("articles")

    def do_GET(self) -> None:
        path = unquote(urlsplit(self.path).path)
        if path in {"/", "/articles"}:
            articles = sorted(self.articles_dir.glob("*.html"))
            links = "\n".join(
                f'<li><a href="/articles/{article.name}">{article.stem}</a></li>'
                for article in articles
            )
            body = (
                "<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\">"
                "<title>研究资料站</title><h1>研究资料站</h1><ul>"
                f"{links}</ul></html>"
            ).encode()
            self._send(body)
            return

        name = Path(path).name
        article = self.articles_dir / name
        if path.startswith("/articles/") and article.is_file() and article.suffix == ".html":
            self._send(article.read_bytes())
            return
        self.send_error(404, "找不到这篇资料")

    def _send(self, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> int:
    parser = argparse.ArgumentParser(description="启动本地原创资料站，供 deep-research topic 演示抓取。")
    parser.add_argument("--host", default="localhost", help="监听地址（默认：localhost）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认：8765）")
    parser.add_argument(
        "--content-dir",
        type=Path,
        default=Path(__file__).with_name("articles"),
        help="HTML 文章目录（默认：本目录下的 articles）",
    )
    args = parser.parse_args()
    args.content_dir.mkdir(parents=True, exist_ok=True)
    ArticleSite.articles_dir = args.content_dir
    server = ThreadingHTTPServer((args.host, args.port), ArticleSite)
    print(f"资料站已启动：http://{args.host}:{server.server_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
