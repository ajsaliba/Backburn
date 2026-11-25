"""WATCHTOWER's UI door: the HTTP API LOOKOUT uses, plus the built LOOKOUT page itself (D228).

Standard library (`http.server`, Server-Sent Events), like BEACON: the browser only needs to RECEIVE updates, and its
few actions are plain POST requests.

    GET  /api/health                      → {"ok": true, "hub": name}
    GET  /api/state                       → the snapshot (Watchtower.snapshot)
    GET  /api/events                      → text/event-stream: event `state` = a snapshot, once now and after every
                                            change (at most every ui.push_min_interval_s); `: keepalive` comments
    POST /api/pcs/<name>/command {cmd, args}  → the PC's reply {ok, id, message, data} (waits ≤ 5 s; `pending` if not)
    GET  /<anything else>                 → the built page from fleet-ui/dist (index.html for unknown paths)

Why the extra checks on POST: the page can stop a 72-hour run, and a web page from ANY site open in the admin's
browser could try to POST to 127.0.0.1:8791 (cross-site request forgery) or reach it through a DNS name that points
to 127.0.0.1 (DNS rebinding). So a command needs (1) a Host header naming this hub's own address, (2) no foreign
Origin, and (3) the header `X-Fleet-UI: 1`, which a cross-site page cannot add without a CORS preflight that this
server never approves.
"""

from __future__ import annotations

import json
import mimetypes
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

_MAX_BODY = 64 * 1024
_LOCAL_NAMES = {"localhost", "127.0.0.1", "[::1]", "::1"}


def _serve_ui(hub) -> ThreadingHTTPServer:
    """An HTTP server bound to hub.ui_address whose handler talks to `hub`. Not started (the hub starts it)."""

    class Handler(_Handler):
        pass

    Handler.hub = hub
    server = ThreadingHTTPServer(hub.ui_address, Handler)
    server.daemon_threads = True
    return server


class _Handler(BaseHTTPRequestHandler):
    hub = None  # set per server by _serve_ui
    server_version = "WATCHTOWER/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # the hub prints its own short lines; no access log
        return

    # ---- routing --------------------------------------------------------------------------------------------------
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._json({"ok": True, "hub": self.hub.name})
        elif path == "/api/state":
            self._json(self.hub.snapshot())
        elif path == "/api/events":
            self._stream()
        elif path.startswith("/api/"):
            self._json({"error": "not found"}, 404)
        else:
            self._static(path)

    def do_POST(self):
        parts = urlsplit(self.path).path.strip("/").split("/")
        if len(parts) != 4 or parts[:2] != ["api", "pcs"] or parts[3] != "command":
            return self._json({"error": "not found"}, 404)
        refusal = self._refuse_foreign()
        if refusal:
            return self._json({"ok": False, "message": refusal}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > _MAX_BODY:
                raise ValueError("body too large")
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
        except ValueError as err:
            return self._json({"ok": False, "message": f"bad request: {err}"}, 400)
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        reply = self.hub.send_command(unquote(parts[2]), str(body.get("cmd", "")), args)
        self._json(reply, 200 if reply.get("ok") or reply.get("pending") else 409)

    # ---- safety ---------------------------------------------------------------------------------------------------
    def _refuse_foreign(self) -> str | None:
        """Why this POST may not come from LOOKOUT on this PC, or None if it may."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        allowed = _LOCAL_NAMES | {str(self.hub.ui_address[0]).lower()}
        if host not in allowed:
            return f"unexpected Host {host!r}"
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).hostname not in {h.strip("[]") for h in allowed}:
            return f"cross-site request from {origin!r} refused"
        if self.headers.get("X-Fleet-UI") != "1":
            return "missing X-Fleet-UI header"
        return None

    # ---- responses ------------------------------------------------------------------------------------------------
    def _json(self, obj, status: int = 200) -> None:
        data = json.dumps(obj, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _stream(self) -> None:
        """Server-Sent Events: a snapshot now, then one per change, rate-limited; keepalive comments in between."""
        ui = self.hub.cfg["ui"]
        min_gap, keepalive = float(ui["push_min_interval_s"]), float(ui["keepalive_s"])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        version, last_push = -1, 0.0
        try:
            while not self.hub._closing.is_set():
                current = self.hub._wait_change(version, keepalive)
                if current == version:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                wait = min_gap - (time.monotonic() - last_push)
                if wait > 0:  # coalesce bursts: several changes in a short time → one push
                    time.sleep(wait)
                snapshot = self.hub.snapshot()
                version = snapshot["version"]
                self.wfile.write(
                    b"event: state\ndata: " + json.dumps(snapshot, separators=(",", ":")).encode() + b"\n\n"
                )
                self.wfile.flush()
                last_push = time.monotonic()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return  # the browser went away

    def _static(self, path: str) -> None:
        root: Path = self.hub.ui_dir.resolve()
        target = (root / unquote(path).lstrip("/")).resolve()
        if not target.is_relative_to(root) or not target.is_file():  # outside the folder, or a page route
            target = root / "index.html"
        if not target.is_file():
            page = (
                b"<!doctype html><meta charset=utf-8><title>WATCHTOWER</title><body style='font-family:sans-serif'>"
                b"<h1>WATCHTOWER is running</h1><p>LOOKOUT (the page) is not built yet: "
                b"<code>cd fleet-ui &amp;&amp; npm ci &amp;&amp; npm run build</code>, then reload.</p>"
                b"<p>Raw state: <a href='/api/state'>/api/state</a></p>"
            )
            return self._bytes(page, "text/html; charset=utf-8", 200)
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript", "image/svg+xml"):
            kind += "; charset=utf-8"
        self._bytes(target.read_bytes(), kind, 200, cache=target.name != "index.html")

    def _bytes(self, data: bytes, kind: str, status: int, cache: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if cache else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)
