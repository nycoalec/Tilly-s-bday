"""Tilly's fairy-first birthday invitation.

Local:  python app.py
Then open the address it prints. RSVP answers are saved in Supabase.

Vercel imports the Flask app named `app` in this file. Set SUPABASE_URL and
SUPABASE_KEY in the Vercel project, same as the local .env file.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import socket
from pathlib import Path
from urllib.parse import urlparse

import requests

# Vercel's runtime fails a normal IPv4+IPv6 lookup with "Device or resource busy".
os.environ["RES_OPTIONS"] = "single-request"
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    return _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)


socket.getaddrinfo = _ipv4_getaddrinfo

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
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://phcgaciahjsxxquhysrj.supabase.co").rstrip("/")
SUPABASE_URL = SUPABASE_URL.replace("phcgaclahjsxxquhysrj", "phcgaciahjsxxquhysrj")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()


def supabase_request(method: str, query: str, payload: dict | None = None):
    if not SUPABASE_KEY:
        raise RuntimeError("Add SUPABASE_KEY to the .env file.")
    try:
        response = requests.request(
            method,
            SUPABASE_URL + "/rest/v1/rsvps" + query,
            json=payload,
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": "Bearer " + SUPABASE_KEY,
                "Accept": "application/json",
                "Prefer": "return=minimal" if method == "POST" else "return=representation",
            },
            timeout=20,
        )
    except requests.RequestException as exc:
        raise RuntimeError("Supabase could not be reached.") from exc
    if response.status_code >= 400:
        detail = response.text.strip() or "Supabase could not save that reply."
        raise RuntimeError(detail[:300])
    if not response.content:
        return None
    return response.json()


def build_guest_pdf(rows: list) -> bytes:
    from fpdf import FPDF

    class Page(FPDF):
        def header(self):
            self.set_fill_color(254, 242, 239)
            self.rect(0, 0, self.w, self.h, "F")

    pdf = Page(format="A5")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_font("Script", "", str(ROOT / "assets" / "fonts" / "GreatVibes-Regular.ttf"))
    pdf.add_font("Text", "", str(ROOT / "assets" / "fonts" / "CormorantGaramond.ttf"))
    pdf.add_page()
    pdf.set_text_color(243, 149, 164)
    pdf.set_font("Script", size=42)
    pdf.cell(0, 18, "Tilly's", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(187, 171, 122)
    pdf.set_font("Text", size=13)
    pdf.cell(0, 8, "FAIRY FIRST BIRTHDAY", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(243, 149, 164)
    pdf.set_line_width(0.4)
    mid = pdf.w / 2
    pdf.line(mid - 28, pdf.get_y() + 2, mid + 28, pdf.get_y() + 2)
    pdf.ln(8)
    pdf.set_text_color(159, 114, 96)
    pdf.set_font("Text", size=16)
    pdf.cell(0, 8, "Guest list", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    if not rows:
        pdf.set_font("Text", size=13)
        pdf.multi_cell(0, 7, "No names have been saved yet.", align="C")
    else:
        for row in rows:
            if pdf.get_y() > pdf.h - 36:
                pdf.add_page()
            name = str(row.get("name") or "Guest")
            coming = "Coming" if row.get("attending") == "yes" else "Can't make it"
            answer = str(row.get("attending_answer") or "").strip()
            song = str(row.get("song") or "").strip()
            top = pdf.get_y()
            pdf.set_fill_color(255, 250, 247)
            pdf.set_draw_color(243, 195, 203)
            pdf.rect(14, top, pdf.w - 28, 24, "DF")
            pdf.set_xy(18, top + 3)
            pdf.set_text_color(159, 114, 96)
            pdf.set_font("Text", size=14)
            pdf.cell(pdf.w - 36, 6, name, new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(18)
            pdf.set_font("Text", size=11)
            detail = coming if not answer else coming + "  ·  " + answer
            if song:
                detail += "  ·  " + song
            pdf.cell(pdf.w - 36, 6, detail)
            pdf.set_y(top + 28)

    return bytes(pdf.output())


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
        if path == "/api/rsvps.pdf":
            try:
                pdf = build_guest_pdf(load_rsvps())
            except (OSError, RuntimeError) as exc:
                self._send_json(500, {"ok": False, "error": str(exc) or "The guest list could not be loaded."})
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", "attachment; filename=tilly-guest-list.pdf")
            self.send_header("Content-Length", str(len(pdf)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(pdf)
            return
        if path == "/api/rsvps":
            try:
                rows = load_rsvps()
            except (OSError, RuntimeError) as exc:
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
        except (OSError, RuntimeError) as exc:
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


from flask import Flask, Response, request, send_from_directory

app = Flask(__name__)


@app.get("/api/invitation")
def invitation_api():
    return send_from_directory(INVITATION.parent, INVITATION.name, mimetype="application/json")


@app.get("/api/rsvps.pdf")
def rsvps_pdf():
    try:
        pdf = build_guest_pdf(load_rsvps())
    except (OSError, RuntimeError) as exc:
        return {"ok": False, "error": str(exc) or "The guest list could not be loaded."}, 500
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=tilly-guest-list.pdf"},
    )


@app.get("/api/rsvps")
def rsvps_api():
    try:
        rows = load_rsvps()
    except (OSError, RuntimeError) as exc:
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
    except (OSError, RuntimeError) as exc:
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
