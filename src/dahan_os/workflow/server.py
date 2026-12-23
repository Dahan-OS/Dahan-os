"""Tiny webhook receiver for website/Zapier form leads.

POST /lead   JSON or form-encoded body; header X-Dahan-Secret must equal $LEAD_WEBHOOK_SECRET
GET  /health
Leads are processed with the same Intake as `dahan-os lead` (dry run unless --live).
"""
from __future__ import annotations

import hmac
import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .leads import Intake, from_fields, load_config

MAX_BODY = 64 * 1024


def make_handler(intake: Intake, secret: str):
    class H(BaseHTTPRequestHandler):
        def _send(self, code: int, obj: dict):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):  # noqa: N802
            if self.path == "/health":
                return self._send(200, {"ok": True, "live": intake.live})
            self._send(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802
            if self.path != "/lead":
                return self._send(404, {"error": "not found"})
            given = self.headers.get("X-Dahan-Secret", "").encode("utf-8", "replace")
            if not hmac.compare_digest(given, secret.encode()):
                return self._send(401, {"error": "bad secret"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send(400, {"error": "bad Content-Length"})
            if n < 0:
                return self._send(400, {"error": "bad Content-Length"})
            if n > MAX_BODY:
                return self._send(413, {"error": "too large"})
            raw = self.rfile.read(n)
            ctype = self.headers.get("Content-Type", "")
            try:
                fields = (dict(urllib.parse.parse_qsl(raw.decode())) if "x-www-form-urlencoded" in ctype
                          else json.loads(raw or b"{}"))
                if not isinstance(fields, dict):
                    raise ValueError("expected an object")
            except ValueError as e:
                return self._send(400, {"error": f"bad body: {e}"})
            try:
                lead, steps = intake.process(from_fields(fields, source=str(fields.get("source", "web"))))
            except Exception as e:  # always answer, so the sender doesn't retry blindly
                return self._send(500, {"error": f"processing failed: {type(e).__name__}"})
            self._send(202, {"score": lead.score, "spam": lead.spam, "type": lead.project_type,
                             "steps": [s.__dict__ for s in steps]})

        def log_message(self, fmt, *args):
            print("webhook:", fmt % args)

    return H


def serve(host: str, port: int, live: bool, config: str) -> None:
    secret = os.environ.get("LEAD_WEBHOOK_SECRET")
    if not secret:
        raise SystemExit("set $LEAD_WEBHOOK_SECRET (any long random string, shared with the form/Zapier)")
    intake = Intake(load_config(config), live=live)
    srv = ThreadingHTTPServer((host, port), make_handler(intake, secret))
    print(f"listening on http://{host}:{port}/lead ({'LIVE' if live else 'dry run'})")
    srv.serve_forever()
