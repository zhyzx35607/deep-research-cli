"""启动事件时间线示例的本地资料站。"""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="启动事件时间线的原创本地资料站。")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认：127.0.0.1）")
    parser.add_argument("--port", type=int, default=8767, help="监听端口（默认：8767）")
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path(__file__).with_name("site"),
        help="要提供的资料目录（默认：本目录下的 site）",
    )
    args = parser.parse_args()
    args.dir.mkdir(parents=True, exist_ok=True)
    handler = partial(SimpleHTTPRequestHandler, directory=str(args.dir))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"事件时间线示例资料站已启动：http://{args.host}:{server.server_port}/", flush=True)
    print(f"服务目录：{args.dir.resolve()}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
