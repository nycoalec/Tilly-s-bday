"""Local site for Tilly's fairy-first birthday invitation.

Run:  python app.py
Then open the address it prints. Replies are saved in data/rsvps.json.
Edit the wording in data/invitation.json.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
INVITATION = ROOT / "data" / "invitation.json"
RSVPS = ROOT / "data" / "rsvps.json"
HOST = "127.0.0.1"
PORT = 8080


class InvitationHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/invitation":
            self._send(200, INVITATION.read_bytes(), "application/json; charset=utf-8")
            return
        if path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/rsvp":
            self.send_error(404)
            return

        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 8000:
            self._send_json(413, {"ok": False, "error": "That reply is too large."})
            return

        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"ok": False, "error": "Could not read that reply."})
            return

        name = " ".join(str(payload.get("name", "")).split())[:80]
        attending = str(payload.get("attending", "")).strip()
        attending_answer = " ".join(str(payload.get("attending_answer", "")).split())[:120]
        song = " ".join(str(payload.get("song", "")).split())[:140]
        if not name or attending not in {"yes", "no"}:
            self._send_json(400, {"ok": False, "error": "Please add your name and let us know if you can come."})
            return

        rows = []
        if RSVPS.exists():
            try:
                loaded = json.loads(RSVPS.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    rows = loaded
            except json.JSONDecodeError:
                rows = []

        rows.append(
            {
                "name": name,
                "attending": attending,
                "attending_answer": attending_answer,
                "song": song,
                "submitted_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        RSVPS.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        self._send_json(200, {"ok": True})

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code: int, payload: dict) -> None:
        self._send(code, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:
        print("[%s] %s" % (self.log_date_time_string(), fmt % args))


def main() -> None:
    if not INVITATION.exists():
        raise SystemExit(f"Missing {INVITATION}")
    server = ThreadingHTTPServer((HOST, PORT), InvitationHandler)
    print(f"Invitation is ready at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
