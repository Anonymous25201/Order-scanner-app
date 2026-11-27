"""
Order Scanner – Multi-Session Shutter Server
============================================
Routes:
  GET  /api/shutter/<session_id>          -> poll latest event for this session
  POST /api/shutter/<session_id>          -> phone sends CAPTURE/PING
  GET  /api/sessions                      -> list all active session IDs (admin)
  *    everything else                    -> serve static files from app directory

Session IDs are created on first contact and expire after IDLE_TIMEOUT_S of
inactivity so the dict never grows unbounded during long use.
"""

import json
import time
import threading
import os
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

PORT      = 8080
DIRECTORY = os.path.dirname(os.path.abspath(__file__))
IDLE_TIMEOUT_S = 3600  # 1 hour – sessions auto-expire after this

sessions: dict[str, dict] = {}  # { session_id: { latest_event, last_seen } }
sessions_lock = threading.Lock()


def get_or_create_session(sid: str) -> dict:
    with sessions_lock:
        if sid not in sessions:
            sessions[sid] = {
                "latest_event": {"type": "INIT", "timestamp": time.time() * 1000},
                "last_seen": time.time(),
                "cond": threading.Condition(),
                "preview_cond": threading.Condition(),
                "preview_jpeg": None,
                "preview_ts": 0.0,
            }
            print(f"[SESSION] Created: {sid!r}  (total active: {len(sessions)})", flush=True)
        else:
            sessions[sid]["last_seen"] = time.time()
            if "preview_cond" not in sessions[sid]:
                sessions[sid]["preview_cond"] = threading.Condition()
        return sessions[sid]


def prune_idle_sessions():
    """Remove sessions that haven't been touched for IDLE_TIMEOUT_S seconds."""
    cutoff = time.time() - IDLE_TIMEOUT_S
    with sessions_lock:
        stale = [sid for sid, s in sessions.items() if s["last_seen"] < cutoff]
        for sid in stale:
            del sessions[sid]
            print(f"[SESSION] Expired: {sid!r}", flush=True)

    threading.Timer(300, prune_idle_sessions).start()   # re-run every 5 min


class ShutterHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    # ------------------------------------------------------------------ helpers

    def log_message(self, fmt, *args):
        """Suppress noisy static-file and preview-frame lines; keep shutter/session API + errors."""
        msg = str(args[0]) if args else ""
        if "/api/preview/" in msg:
            return
        if "/api/" in msg:
            super().log_message(fmt, *args)
        # else: drop it

    def _send_json(self, code: int, data: dict):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def _session_id_from_path(self, prefix: str = "shutter") -> str | None:
        """
        Parse /api/<prefix>/<session_id> and return the session ID,
        or None if the path doesn't match.
        """
        parsed = urlparse(self.path)
        parts  = parsed.path.strip("/").split("/")
        # expected: ["api", prefix, "<sid>"]
        if len(parts) == 3 and parts[0] == "api" and parts[1] == prefix:
            sid = parts[2].strip()
            return sid if sid else None
        return None

    # ------------------------------------------------------------------ OPTIONS

    def do_OPTIONS(self):
        self._send_json(200, {})

    # ------------------------------------------------------------------ GET

    def do_GET(self):
        parsed = urlparse(self.path)

        # --- list active sessions (admin / debug) ---
        if parsed.path.rstrip("/") == "/api/sessions":
            with sessions_lock:
                info = {
                    sid: {
                        "latest_event": s["latest_event"],
                        "idle_s": round(time.time() - s["last_seen"], 1),
                    }
                    for sid, s in sessions.items()
                }
            self._send_json(200, {"sessions": info, "count": len(info)})
            return

        # --- poll a specific session (supports optional ?since=<ms>&wait=<s> long-polling) ---
        sid = self._session_id_from_path()
        if sid is not None:
            session = get_or_create_session(sid)
            qs = parse_qs(parsed.query)
            try:
                since = float(qs.get("since", ["0"])[0])
                wait_s = min(float(qs.get("wait", ["0"])[0]), 25.0)
            except ValueError:
                since, wait_s = 0.0, 0.0

            if wait_s > 0:
                cond = session["cond"]
                with cond:
                    if session["latest_event"]["timestamp"] <= since:
                        cond.wait(timeout=wait_s)
                session["last_seen"] = time.time()

            self._send_json(200, {
                "connected":    True,
                "session_id":   sid,
                "latest_event": session["latest_event"],
                "server_time":  time.time() * 1000,
            })
            return

        # --- get latest live preview JPEG for a session (supports long-polling ?since=<ms>&wait=<s>) ---
        prev_sid = self._session_id_from_path("preview")
        if prev_sid is not None:
            session = get_or_create_session(prev_sid)
            qs = parse_qs(parsed.query)
            try:
                since = float(qs.get("since", ["0"])[0])
                wait_s = min(float(qs.get("wait", ["1.5"])[0]), 3.0)
            except ValueError:
                since, wait_s = 0.0, 0.0

            cond = session["preview_cond"]
            if wait_s > 0 and session.get("preview_ts", 0) <= since:
                with cond:
                    if session.get("preview_ts", 0) <= since:
                        cond.wait(timeout=wait_s)

            jpeg = session.get("preview_jpeg")
            pts = session.get("preview_ts", 0)
            if not jpeg:
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                return

            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Expose-Headers", "X-Frame-Time")
            self.send_header("X-Frame-Time", str(pts))
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            self.wfile.write(jpeg)
            return

        # --- static file serving ---
        super().do_GET()

    # ------------------------------------------------------------------ POST

    def do_POST(self):
        # --- receive live preview JPEG frame from PC ---
        prev_sid = self._session_id_from_path("preview")
        if prev_sid is not None:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0 or content_length > 2_000_000:
                self.send_error(400, "Invalid preview frame size")
                return
            body = self.rfile.read(content_length)
            session = get_or_create_session(prev_sid)
            with session["preview_cond"]:
                session["preview_jpeg"] = body
                session["preview_ts"] = time.time() * 1000
                session["preview_cond"].notify_all()
            self._send_json(200, {"status": "ok", "ts": session["preview_ts"]})
            return

        sid = self._session_id_from_path()
        if sid is None:
            self.send_error(404, "Not Found")
            return

        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length > 0 else b"{}"
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            payload = {"type": "CAPTURE"}

        ts    = time.time() * 1000
        event = {
            "type":      payload.get("type", "CAPTURE"),
            "timestamp": ts,
            "client":    self.client_address[0],
            "session":   sid,
        }

        session = get_or_create_session(sid)
        with session["cond"]:
            session["latest_event"] = event
            session["cond"].notify_all()

        print(
            f"[SHUTTER] {event['type']:10s}  session={sid!r}  from={self.client_address[0]}",
            flush=True,
        )

        self._send_json(200, {"status": "ok", "event": event, "session_id": sid})


def run():
    prune_idle_sessions()          # start the expiry loop
    server = ThreadingHTTPServer(("0.0.0.0", PORT), ShutterHandler)
    print(
        f"Order Scanner Multi-Session Server  →  http://0.0.0.0:{PORT}\n"
        f"  API: GET/POST  /api/shutter/<session_id>\n"
        f"  Admin:         /api/sessions\n",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    run()
