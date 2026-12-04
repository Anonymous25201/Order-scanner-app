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
import subprocess
import shutil
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

PORT      = 8080
DIRECTORY = os.path.dirname(os.path.abspath(__file__))
IDLE_TIMEOUT_S = 3600  # 1 hour – sessions auto-expire after this
CONFIG_PATH = os.path.join(DIRECTORY, "config.json")


def get_server_config() -> dict:
    cfg = {"gemini_api_key": "", "default_model": "gemini-3.5-flash-lite"}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    cfg.update(loaded)
        except Exception as e:
            print(f"[CONFIG] Error loading {CONFIG_PATH}: {e}", flush=True)
    env_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if env_key:
        cfg["gemini_api_key"] = env_key.strip()
    return cfg


def save_server_config(cfg: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        print(f"[CONFIG] Saved config to {CONFIG_PATH}", flush=True)
    except Exception as e:
        print(f"[CONFIG] Error saving {CONFIG_PATH}: {e}", flush=True)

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
                "phone_frame_cond": threading.Condition(),
                "phone_cap_cond": threading.Condition(),
            }
            print(f"[SESSION] Created: {sid!r}  (total active: {len(sessions)})", flush=True)
        else:
            sessions[sid]["last_seen"] = time.time()
            if "preview_cond" not in sessions[sid]:
                sessions[sid]["preview_cond"] = threading.Condition()
            if "phone_frame_cond" not in sessions[sid]:
                sessions[sid]["phone_frame_cond"] = threading.Condition()
            if "phone_cap_cond" not in sessions[sid]:
                sessions[sid]["phone_cap_cond"] = threading.Condition()
        return sessions[sid]


def _find_adb_path() -> str | None:
    adb = shutil.which("adb")
    if adb:
        return adb
    winget_root = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages")
    if os.path.isdir(winget_root):
        for root, _, files in os.walk(winget_root):
            if "adb.exe" in files:
                return os.path.join(root, "adb.exe")
    return None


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
        try:
            msg = str(args[0]) if args else ""
            if "/api/preview/" in msg:
                return
            if "/api/" in msg:
                super().log_message(fmt, *args)
        except Exception:
            pass

    def _send_json(self, code: int, data: dict):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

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

        # --- built-in USB Phone Camera connector (ADB reverse tcp:8080 -> zero 3rd party apps) ---
        if parsed.path.rstrip("/") == "/api/usb-cam/connect":
            qs = parse_qs(parsed.query)
            sid = (qs.get("session", ["default"])[0] or "default").strip()
            adb_exe = _find_adb_path()
            if not adb_exe:
                self._send_json(200, {
                    "connected": False,
                    "error": "ADB not found on PC. You can still scan the QR code or open phone-cam.html over Wi-Fi."
                })
                return
            try:
                dev_out = subprocess.check_output([adb_exe, "devices"], text=True, timeout=5)
                lines = [l.strip() for l in dev_out.splitlines()[1:] if l.strip()]
                ready = [l.split()[0] for l in lines if l.endswith("\tdevice") or " device" in l]
                unauth = [l.split()[0] for l in lines if "unauthorized" in l]
                if not ready:
                    msg = "Please tap 'Allow USB Debugging' on your phone screen!" if unauth else "No USB Android phone detected. Enable USB Debugging on phone and plug in USB cable."
                    self._send_json(200, {"connected": False, "error": msg, "raw": dev_out})
                    return

                serial = ready[0]
                subprocess.check_call([adb_exe, "-s", serial, "reverse", f"tcp:{PORT}", f"tcp:{PORT}"], timeout=5)
                phone_url = f"http://localhost:{PORT}/phone-cam.html?session={sid}"
                subprocess.Popen([
                    adb_exe, "-s", serial, "shell", "am", "start",
                    "-a", "android.intent.action.VIEW",
                    "-d", phone_url
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                self._send_json(200, {
                    "connected": True,
                    "device": serial,
                    "phone_url": phone_url
                })
            except Exception as ex:
                self._send_json(200, {"connected": False, "error": str(ex)})
            return

        # --- get latest live preview frame from USB Phone Camera (long-polling for zero duplicate frames) ---
        if parsed.path.startswith("/api/phone-cam/frame/"):
            sid = parsed.path.split("/api/phone-cam/frame/", 1)[1].strip("/")
            session = get_or_create_session(sid)
            qs = parse_qs(parsed.query)
            try:
                since = float(qs.get("since", ["0"])[0])
                wait_s = min(float(qs.get("wait", ["2.0"])[0]), 3.0)
            except ValueError:
                since, wait_s = 0.0, 0.0

            cond = session["phone_frame_cond"]
            if wait_s > 0 and session.get("phone_frame_ts", 0) <= since:
                with cond:
                    if session.get("phone_frame_ts", 0) <= since:
                        cond.wait(timeout=wait_s)

            jpeg = session.get("phone_frame_jpeg")
            pts = session.get("phone_frame_ts", 0)
            if not jpeg or pts <= since:
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Expose-Headers", "X-Frame-Time")
            self.send_header("X-Frame-Time", str(pts))
            self.end_headers()
            self.wfile.write(jpeg)
            return

        # --- poll latest captured high-res photo from USB Phone Camera (instant wakeup via Condition) ---
        if parsed.path.startswith("/api/phone-cam/capture/"):
            sid = parsed.path.split("/api/phone-cam/capture/", 1)[1].strip("/")
            session = get_or_create_session(sid)
            qs = parse_qs(parsed.query)
            try:
                since = float(qs.get("since", ["0"])[0])
                wait_s = min(float(qs.get("wait", ["15.0"])[0]), 25.0)
            except ValueError:
                since, wait_s = 0.0, 0.0

            cond = session["phone_cap_cond"]
            if wait_s > 0 and session.get("phone_cap_ts", 0) <= since:
                with cond:
                    if session.get("phone_cap_ts", 0) <= since:
                        cond.wait(timeout=wait_s)

            jpeg = session.get("phone_cap_jpeg")
            cts = session.get("phone_cap_ts", 0)
            if not jpeg or cts <= since:
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Expose-Headers", "X-Capture-Time")
            self.send_header("X-Capture-Time", str(cts))
            self.end_headers()
            self.wfile.write(jpeg)
            return

        # --- server config status (safe, no secret key returned) ---
        if parsed.path.rstrip("/") == "/api/config":
            cfg = get_server_config()
            self._send_json(200, {
                "has_key": bool(cfg.get("gemini_api_key")),
                "model": cfg.get("default_model", "gemini-3.5-flash-lite")
            })
            return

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
        parsed = urlparse(self.path)

        # --- save or update server config ---
        if parsed.path.rstrip("/") == "/api/config":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            try:
                data = json.loads(body.decode("utf-8"))
            except Exception:
                data = {}
            new_key = data.get("gemini_api_key", "").strip()
            cfg = get_server_config()
            if new_key:
                cfg["gemini_api_key"] = new_key
            if data.get("default_model"):
                cfg["default_model"] = data.get("default_model")
            save_server_config(cfg)
            self._send_json(200, {
                "status": "ok",
                "has_key": bool(cfg.get("gemini_api_key")),
                "model": cfg.get("default_model", "gemini-3.5-flash-lite")
            })
            return

        # --- proxy Gemini AI generation with hidden server API key ---
        if parsed.path.rstrip("/") == "/api/gemini/generate":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            try:
                req_data = json.loads(body.decode("utf-8"))
            except Exception as e:
                self._send_json(400, {"error": f"Invalid JSON body: {e}"})
                return

            gemini_payload = req_data.get("payload")
            client_override_key = req_data.get("api_key", "").strip()
            
            cfg = get_server_config()
            api_key = client_override_key or cfg.get("gemini_api_key", "").strip()

            if not api_key:
                self._send_json(400, {
                    "error": "Gemini API key is not configured on the backend server. Please configure it in server settings.",
                    "code": "KEY_MISSING"
                })
                return

            # Models to try in sequence for automatic fallback
            requested_model = req_data.get("model") or cfg.get("default_model", "gemini-3.5-flash-lite")
            models_to_try = [
                requested_model,
                "gemini-3.5-flash-lite",
                "gemini-flash-lite-latest",
                "gemini-3.1-flash-lite",
                "gemini-3.5-flash",
                "gemini-3.8-flash",
                "gemini-flash-latest"
            ]
            # Deduplicate while preserving order
            models_to_try = list(dict.fromkeys([m for m in models_to_try if m]))

            last_error = None
            payload_bytes = json.dumps(gemini_payload).encode("utf-8")

            for model in models_to_try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                try:
                    req = urllib.request.Request(
                        url,
                        data=payload_bytes,
                        headers={"Content-Type": "application/json"}
                    )
                    with urllib.request.urlopen(req, timeout=25) as resp:
                        resp_bytes = resp.read()
                        resp_json = json.loads(resp_bytes.decode("utf-8"))
                        self._send_json(200, {
                            "success": True,
                            "model_used": model,
                            "response": resp_json
                        })
                        return
                except urllib.error.HTTPError as he:
                    err_body = he.read().decode("utf-8", errors="ignore")
                    print(f"[GEMINI] HTTP {he.code} on model {model}: {err_body[:200]}", flush=True)
                    last_error = f"HTTP {he.code} ({model}): {err_body}"
                    # If quota/rate limit or model not found, try next model
                    if he.code in (404, 429, 503):
                        continue
                    # If 400 or 403, don't keep trying others unless it's model specific
                    if he.code == 403:
                        break
                except Exception as ex:
                    print(f"[GEMINI] Exception on model {model}: {ex}", flush=True)
                    last_error = str(ex)
                    continue

            self._send_json(500, {
                "error": f"Failed to generate with Gemini AI: {last_error}",
                "code": "GEMINI_ERROR"
            })
            return

        # --- receive live preview frame from USB Phone Camera ---
        if parsed.path.startswith("/api/phone-cam/frame/"):
            sid = parsed.path.split("/api/phone-cam/frame/", 1)[1].strip("/")
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0 or content_length > 3_000_000:
                self.send_error(400, "Invalid frame size")
                return
            body = self.rfile.read(content_length)
            session = get_or_create_session(sid)
            with session["phone_frame_cond"]:
                session["phone_frame_jpeg"] = body
                session["phone_frame_ts"] = time.time() * 1000
                session["phone_frame_cond"].notify_all()
            self._send_json(200, {"status": "ok", "ts": session["phone_frame_ts"]})
            return

        # --- receive high-res captured page from USB Phone Camera shutter ---
        if parsed.path.startswith("/api/phone-cam/capture/"):
            sid = parsed.path.split("/api/phone-cam/capture/", 1)[1].strip("/")
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0 or content_length > 15_000_000:
                self.send_error(400, "Invalid capture size")
                return
            body = self.rfile.read(content_length)
            session = get_or_create_session(sid)
            with session["phone_cap_cond"]:
                session["phone_cap_jpeg"] = body
                session["phone_cap_ts"] = time.time() * 1000
                session["phone_cap_cond"].notify_all()
            self._send_json(200, {"status": "ok", "ts": session["phone_cap_ts"]})
            return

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
