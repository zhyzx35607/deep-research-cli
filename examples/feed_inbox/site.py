"""用标准库启动可手动修改内容的 RSS、Atom 与文章示例站。"""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar


class ChineseArgumentParser(argparse.ArgumentParser):
    def format_usage(self) -> str:
        return super().format_usage().replace("usage:", "用法：")

    def format_help(self) -> str:
        return (
            super()
            .format_help()
            .replace("usage:", "用法：")
            .replace("positional arguments:", "位置参数：")
            .replace("options:", "选项：")
            .replace("show this help message and exit", "显示此帮助信息并退出")
        )


class FeedRequestHandler(SimpleHTTPRequestHandler):
    extensions_map: ClassVar[dict[str, str]] = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".atom": "application/atom+xml; charset=utf-8",
        ".rss": "application/rss+xml; charset=utf-8",
    }


def main() -> int:
    parser = ChineseArgumentParser(description="启动 RSS、Atom 和原创文章的本地示例站。")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认：127.0.0.1）")
    parser.add_argument("--port", type=int, default=8766, help="监听端口（默认：8766）")
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path(__file__).with_name("site"),
        help="要通过 HTTP 提供的内容目录（默认：本目录下的 site）",
    )
    args = parser.parse_args()
    args.dir.mkdir(parents=True, exist_ok=True)
    handler = partial(FeedRequestHandler, directory=str(args.dir))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"示例订阅站已启动：http://{args.host}:{server.server_port}/", flush=True)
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
