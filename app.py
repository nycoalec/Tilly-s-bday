"""Tilly's fairy-first birthday invitation.

Local:  python app.py
Then open the address it prints. RSVP answers are saved in Supabase.

Vercel imports the Flask app named `app` in this file. Set SUPABASE_URL and
SUPABASE_KEY in the Vercel project, same as the local .env file.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
INVITATION = ROOT / "data" / "invitation.json"
RSVPS = ROOT / "data" / "rsvps.json"
HOST = "127.0.0.1"
PORT = 8080


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv()
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://phcgaclahjsxxquhysrj.supabase.co").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()


def supabase_request(method: str, query: str, payload: dict | None = None):
    if not SUPABASE_KEY:
        raise RuntimeError("Add SUPABASE_KEY to the .env file.")
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        SUPABASE_URL + "/rest/v1/rsvps" + query,
        data=body,
        method=method,
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": "Bearer " + SUPABASE_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Prefer": "return=minimal" if method == "POST" else "return=representation",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(detail or "Supabase could not save that reply.") from exc
    if not raw:
        return None
    return json.loads(raw.decode("utf-8"))


def load_rsvps() -> list:
    rows = supabase_request(
        "GET",
        "?select=name,attending,attending_answer,song,submitted_at&order=submitted_at.asc",
    )
    return rows if isinstance(rows, list) else []


def save_rsvp(payload: dict) -> tuple[int, dict]:
    name = " ".join(str(payload.get("name", "")).split())[:80]
    attending = str(payload.get("attending", "")).strip()
    attending_answer = " ".join(str(payload.get("attending_answer", "")).split())[:120]
    song = " ".join(str(payload.get("song", "")).split())[:140]
    if not name or attending not in {"yes", "no"}:
        return 400, {"ok": False, "error": "Please add your name and let us know if you can come."}

    supabase_request(
        "POST",
        "",
        {
            "name": name,
            "attending": attending,
            "attending_answer": attending_answer,
            "song": song,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return 200, {"ok": True}


class InvitationHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/invitation":
            self._send(200, INVITATION.read_bytes(), "application/json; charset=utf-8")
            return
        if path == "/api/rsvps":
            try:
                rows = load_rsvps()
            except (OSError, RuntimeError, urllib.error.URLError) as exc:
                self._send_json(500, {"ok": False, "error": str(exc) or "The guest list could not be loaded."})
                return
            self._send(200, json.dumps(rows, indent=2).encode("utf-8"), "application/json; charset=utf-8")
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

        try:
            code, body = save_rsvp(payload)
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            self._send_json(500, {"ok": False, "error": str(exc) or "The guest list could not be saved."})
            return
        self._send_json(code, body)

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


try:
    from flask import Flask, request, send_from_directory
except ImportError:
    Flask = None

if Flask is not None:
    app = Flask(__name__)

    @app.get("/api/invitation")
    def invitation_api():
        return send_from_directory(INVITATION.parent, INVITATION.name, mimetype="application/json")

    @app.get("/api/rsvps")
    def rsvps_api():
        try:
            rows = load_rsvps()
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            return {"ok": False, "error": str(exc) or "The guest list could not be loaded."}, 500
        body = json.dumps(rows, indent=2)
        return body, 200, {"Content-Type": "application/json; charset=utf-8"}

    @app.post("/api/rsvp")
    def rsvp_api():
        raw = request.get_data(cache=True) or b""
        if len(raw) <= 0 or len(raw) > 8000:
            return {"ok": False, "error": "That reply is too large."}, 413
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return {"ok": False, "error": "Could not read that reply."}, 400
        try:
            code, body = save_rsvp(payload)
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            return {"ok": False, "error": str(exc) or "The guest list could not be saved."}, 500
        return body, code

    @app.get("/")
    def home():
        return send_from_directory(ROOT, "index.html")

    @app.get("/<path:filename>")
    def site_file(filename: str):
        target = (ROOT / filename).resolve()
        if (
            filename.startswith(".")
            or ROOT not in target.parents
            or not target.is_file()
            or target.resolve() == RSVPS.resolve()
        ):
            return {"ok": False, "error": "Not found."}, 404
        return send_from_directory(target.parent, target.name)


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
