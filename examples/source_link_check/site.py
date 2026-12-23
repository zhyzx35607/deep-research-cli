"""为报告引用链接检查提供原创的本地 HTTP 响应样例。"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from typing import cast

PAGES = {
    "/": (200, "来源链接检查样例", "本站仅提供本地验收用的虚构资料和 HTTP 响应。"),
    "/success": (200, "西港市树荫观测", "虚构观测资料：行道树为步行空间提供树荫。"),
    "/redirect": (302, "资料地址已更新", "请转到更新后的本地资料地址。"),
    "/redirect-target": (200, "西港市更新后的观测资料", "这是重定向后的虚构资料页。"),
    "/missing": (404, "资料不存在", "样例服务器明确返回 HTTP 404。"),
    "/restricted": (403, "资料访问受限", "样例服务器返回 HTTP 403，不表示资料不存在。"),
    "/timeout": (200, "延迟返回的资料", "响应故意延迟，用来演示超时并不代表链接失效。"),
}


class SourceLinkServer(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, address: tuple[str, int]) -> None:
        self.requests: list[tuple[str, str]] = []
        self.stopping = Event()
        super().__init__(address, SourceLinkHandler)

    def server_close(self) -> None:
        self.stopping.set()
        super().server_close()


class SourceLinkHandler(BaseHTTPRequestHandler):
    def _respond(self, *, include_body: bool) -> None:
        server = cast(SourceLinkServer, self.server)
        server.requests.append((self.command, self.path))
        if self.path == "/timeout":
            server.stopping.wait(2.0)
        status, title, paragraph = PAGES.get(self.path, PAGES["/missing"])
        body = (
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            f"<title>{title}</title></head><body><h1>{title}</h1>"
            f"<p>{paragraph}</p></body></html>"
        ).encode()
        try:
            self.send_response(status)
            if self.path == "/redirect":
                self.send_header("Location", "/redirect-target")
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if include_body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_HEAD(self) -> None:
        self._respond(include_body=False)

    def do_GET(self) -> None:
        self._respond(include_body=True)

    def log_message(self, *_arguments: object) -> None:
        pass


def start_site() -> tuple[SourceLinkServer, Thread]:
    """在本地空闲端口启动样例站，调用方负责关闭服务器并等待线程。"""
    server = SourceLinkServer(("127.0.0.1", 0))
    worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    worker.start()
    return server, worker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8769, help="本地端口（默认：8769）")
    arguments = parser.parse_args()
    server = SourceLinkServer(("127.0.0.1", arguments.port))
    print(f"来源链接检查样例站：http://127.0.0.1:{server.server_port}", flush=True)
    print("提供正常、重定向、404、403 和延迟 2 秒的响应；按 Ctrl+C 停止。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
