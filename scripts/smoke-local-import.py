"""Exercise local import and search through the installed CLI with networking blocked."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlparse

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_FOLDER = ROOT / "examples" / "local_import"
KNOWN_PHRASE = "willow creek cooling network"


def _block_network() -> None:
    def denied(*args: object, **kwargs: object) -> None:
        raise RuntimeError("network access is disabled during this smoke check")

    socket.create_connection = denied
    socket.getaddrinfo = denied
    socket.socket.connect = denied
    socket.socket.connect_ex = denied
    socket.socket.sendto = denied


def main() -> None:
    _block_network()
    executable = shutil.which("deep-research")
    if executable is None:
        raise SystemExit("Install deep-research-cli first to run this installed-CLI smoke check.")

    with tempfile.TemporaryDirectory(prefix="local-import-", dir=ROOT) as temporary_directory:
        temporary = Path(temporary_directory)
        network_guard = temporary / "network_guard"
        network_guard.mkdir()
        (network_guard / "sitecustomize.py").write_text(
            "import socket\n"
            "def denied(*args, **kwargs):\n"
            "    raise RuntimeError('network access is disabled during this smoke check')\n"
            "socket.create_connection = denied\n"
            "socket.getaddrinfo = denied\n"
            "socket.socket.connect = denied\n"
            "socket.socket.connect_ex = denied\n"
            "socket.socket.sendto = denied\n",
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment["PYTHONPATH"] = os.pathsep.join(
            part
            for part in (str(network_guard), environment.get("PYTHONPATH", ""))
            if part
        )
        environment.pop("OPENAI_API_KEY", None)
        imported = subprocess.run(
            [executable, "import", str(EXAMPLE_FOLDER), "--name", "willow-creek"],
            cwd=temporary,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        if "Supported files (5):" not in imported.stdout:
            raise AssertionError("The import preview did not list all supported example files")
        if "Imported 5 readable file(s), skipped 0." not in imported.stdout:
            raise AssertionError("The import summary did not report all example documents")

        search_results = temporary / "search-results.json"
        subprocess.run(
            [
                executable,
                "search",
                KNOWN_PHRASE,
                "--run",
                "willow-creek.json",
                "--format",
                "json",
                "--out",
                str(search_results),
            ],
            cwd=temporary,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        result_data = json.loads(search_results.read_text(encoding="utf-8"))
        pdf_hit = next(
            hit for hit in result_data["hits"] if hit["title"].startswith("cooling-pilot.pdf")
        )
        if KNOWN_PHRASE not in pdf_hit["match"].casefold():
            raise AssertionError("Search did not return the known phrase from the local PDF")
        source_url = pdf_hit["url"]
        if not source_url.startswith("file://"):
            raise AssertionError("Search did not preserve the PDF's local source link")
        source_path = Path(unquote(urlparse(source_url).path))
        if not source_path.is_file() or source_path.suffix.lower() != ".pdf":
            raise AssertionError(f"The preserved source link did not open a PDF: {source_url}")

        opened = subprocess.run(
            [
                executable,
                "search",
                "--run",
                "willow-creek.json",
                "--open",
                pdf_hit["reference"],
            ],
            cwd=temporary,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        if "PDF page 1" not in opened.stdout or "#page=1" not in opened.stdout:
            raise AssertionError("Opening the saved PDF source did not show its page anchor")

        with source_path.open("rb") as pdf_file:
            pdf_page = PdfReader(pdf_file).pages[0]
            page_text = pdf_page.extract_text() or ""
        if KNOWN_PHRASE not in page_text.casefold():
            raise AssertionError("The local PDF page reference did not open the searched text")

    print("Local import smoke passed through the installed CLI with network access disabled.")


if __name__ == "__main__":
    main()
