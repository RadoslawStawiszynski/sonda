"""Tiny fixture HTTP server (stdlib only) for tests and demos.

Serves ./www, substitutes {{BASE}} / {{ALT}} placeholders, implements a 301 redirect
(/stary-adres) and a 500 (/blad.html), and records every request for rate-limit tests.
Run standalone: python fixture_site/server.py --port 8791
"""

from __future__ import annotations

import argparse
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

WWW = Path(__file__).parent / "www"
TYPES = {".html": "text/html; charset=utf-8", ".xml": "application/xml", ".txt": "text/plain; charset=utf-8",
         ".pdf": "application/pdf"}  # fmt: skip


class FixtureServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.log: list[tuple[float, str, str]] = []  # (time, user-agent, path)
        self.thread: threading.Thread | None = None

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    @property
    def alt(self) -> str:
        return f"http://localhost:{self.server_address[1]}"

    def start(self) -> FixtureServer:
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self) -> None:
        self.shutdown()
        self.server_close()


class _Handler(BaseHTTPRequestHandler):
    server: FixtureServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        self.server.log.append((time.monotonic(), self.headers.get("User-Agent", ""), self.path))
        if path == "/stary-adres":
            self.send_response(301)
            self.send_header("Location", "/o-nas.html")
            self.end_headers()
            return
        if path == "/blad.html":
            self.send_error(500, "fixture error")
            return
        rel = path.lstrip("/") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        file = (WWW / rel).resolve()
        if not file.is_file() or WWW.resolve() not in file.parents:
            self.send_error(404)
            return
        data = file.read_bytes()
        if file.suffix in (".html", ".xml", ".txt"):
            data = (
                data.decode("utf-8").replace("{{BASE}}", self.server.base).replace("{{ALT}}", self.server.alt)
            ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(file.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8791)
    srv = FixtureServer(ap.parse_args().port)
    print(f"fixture site on {srv.base} (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
