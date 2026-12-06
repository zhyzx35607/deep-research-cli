"""为决策表冒烟流程提供原创的本地候选产品介绍页。"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

PAGES = {
    "/aurora": (
        "Aurora 1000 便携电源",
        ("Aurora 1000 便携电源的额定容量为 1024 Wh。制造商公布的电芯循环寿命为 "
         "3000 次，达到剩余容量 80% 时计为一个循环寿命终点。该产品提供 5 年有限质保。"),
    ),
    "/beacon": (
        "Beacon 800 便携电源",
        ("Beacon 800 便携电源的额定容量为 768 Wh。制造商公布的电芯循环寿命为 "
         "2500 次，达到剩余容量 80% 时计为一个循环寿命终点。该产品提供 3 年有限质保。"),
    ),
    "/cedar": (
        "Cedar 900 便携电源",
        ("Cedar 900 便携电源的额定容量为 900 Wh。该产品提供 4 年有限质保，并支持 "
         "USB-C 与交流电输出。"),
    ),
}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        page = PAGES.get(self.path)
        if page is None:
            self.send_error(404)
            return
        title, paragraph = page
        body = (
            "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            f"<title>{title}</title></head><body><main><h1>{title}</h1>"
            f"<p>{paragraph}</p></main></body></html>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        pass


def start_site() -> tuple[ThreadingHTTPServer, Thread]:
    """Start the local pages on an unused port and return the server and thread."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    arguments = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", arguments.port), _Handler)
    print(f"本地候选产品资料页：http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
