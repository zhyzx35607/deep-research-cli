import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from deep_research.cli import main
from deep_research.retrieval import extract_html, search_wikipedia
from deep_research.briefing import render_briefing


QUOTE = "SQLite uses a write-ahead log to record changes before they are written to the database file."


class ResearchTests(unittest.TestCase):
    def test_extraction_skips_navigation_and_preserves_verbatim_evidence(self):
        title, text = extract_html(
            f"<html><head><title>SQLite docs</title></head><body><nav>Menu text</nav><p>{QUOTE}</p></body></html>"
        )
        self.assertEqual(title, "SQLite docs")
        self.assertIn(QUOTE, text)
        self.assertNotIn("Menu text", text)

    def test_wikipedia_discovery_maps_fetched_extract_to_numbered_citation(self):
        responses = [
            json.dumps({"query": {"search": [{"title": "SQLite", "pageid": 123}]}}).encode(),
            json.dumps({"query": {"pages": {"123": {"title": "SQLite", "extract": QUOTE}}}}).encode(),
        ]
        with patch("deep_research.retrieval._request", side_effect=responses):
            sources = search_wikipedia("SQLite")
        report = render_briefing("SQLite", sources)
        self.assertEqual(sources[0]["url"], "https://en.wikipedia.org/wiki/SQLite")
        self.assertIn(sources[0]["quote"], sources[0]["text"])
        self.assertIn(f"> {QUOTE}", report)
        self.assertIn("[1] [SQLite](https://en.wikipedia.org/wiki/SQLite)", report)

    def test_cli_fetches_source_and_saves_cited_briefing_and_bundle(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = f"<html><title>SQLite docs</title><p>{QUOTE}</p></html>".encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(("localhost", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / "briefing.md"
                with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
                    status = main(["research", "SQLite WAL tradeoffs", "--source", f"http://localhost:{server.server_port}/wal", "--out", str(output)])
                self.assertEqual(status, 0)
                report = output.read_text()
                bundle = json.loads(Path(str(output) + ".sources.json").read_text())
                self.assertIn("Source digest (no LLM configured)", report)
                self.assertIn(f"> {QUOTE}", report)
                self.assertIn("[1] [SQLite docs](http://localhost:", report)
                source = bundle["sources"][0]
                self.assertIn(source["quote"], source["text"])
                self.assertEqual(source["quote"], QUOTE)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
