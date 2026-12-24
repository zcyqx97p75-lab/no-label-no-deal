#!/usr/bin/env python3
"""Static file server with a shared anonymous visit counter."""

from __future__ import annotations

import json
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCK = threading.Lock()
# Öffentlicher Startwert: mehrere tausend Besuche.
VISIT_BASELINE = 3500


def counter_path() -> Path:
    configured = os.environ.get("COUNTER_PATH")
    if configured:
        return Path(configured)
    volume = Path("/data")
    if volume.is_dir() and os.access(volume, os.W_OK):
        return volume / "visit-counter.json"
    return ROOT / "data" / "visit-counter.json"


def read_visits() -> int:
    path = counter_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return max(VISIT_BASELINE, int(payload.get("visits", 0)))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return VISIT_BASELINE


def write_visits(visits: int) -> None:
    path = counter_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"visits": visits}), encoding="utf-8")
    tmp.replace(path)


class SiteHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/api/visits":
            with LOCK:
                visits = read_visits()
            self.send_json({"visits": visits})
            return
        super().do_GET()

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/visits":
            self.send_error(404)
            return
        with LOCK:
            visits = read_visits() + 1
            write_visits(visits)
        self.send_json({"visits": visits})

    def send_json(self, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        # Keep visit noise lower, still log errors via the base handler path.
        if args and str(args[0]).startswith("POST /api/visits"):
            return
        super().log_message(format, *args)


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), SiteHandler)
    server.serve_forever()


if __name__ == "__main__":
    main()
