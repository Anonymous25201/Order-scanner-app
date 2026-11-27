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
            }
            print(f"[SESSION] Created: {sid!r}  (total active: {len(sessions)})", flush=True)
        else:
            sessions[sid]["last_seen"] = time.time()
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
        """Suppress noisy GET static-file lines; keep API + error lines."""
        msg = str(args[0]) if args else ""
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

    def _session_id_from_path(self) -> str | None:
        """
        Parse /api/shutter/<session_id> and return the session ID,
        or None if the path doesn't match.
        """
        parsed = urlparse(self.path)
        parts  = parsed.path.strip("/").split("/")
        # expected: ["api", "shutter", "<sid>"]
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "shutter":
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

        # --- poll a specific session ---
        sid = self._session_id_from_path()
        if sid is not None:
            session = get_or_create_session(sid)
            self._send_json(200, {
                "connected":    True,
                "session_id":   sid,
                "latest_event": session["latest_event"],
                "server_time":  time.time() * 1000,
            })
            return

        # --- static file serving ---
        super().do_GET()

    # ------------------------------------------------------------------ POST

    def do_POST(self):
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
        session["latest_event"] = event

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
