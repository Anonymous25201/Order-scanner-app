import sys
import json
import time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import os

PORT = 8080
DIRECTORY = os.path.dirname(os.path.abspath(__file__))

latest_event = {"type": "INIT", "timestamp": time.time() * 1000}

class ShutterHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def log_message(self, format, *args):
        # Suppress routine log messages except shutter API calls
        if "/api/shutter" in str(args[0]):
            return
        super().log_message(format, *args)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/api/shutter"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            data = {
                "connected": True,
                "latest_event": latest_event,
                "server_time": time.time() * 1000
            }
            self.wfile.write(json.dumps(data).encode("utf-8"))
            return
        super().do_GET()

    def do_POST(self):
        global latest_event
        if self.path.startswith("/api/shutter"):
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            try:
                payload = json.loads(body.decode("utf-8"))
            except Exception:
                payload = {"type": "CAPTURE"}
            
            ts = time.time() * 1000
            latest_event = {
                "type": payload.get("type", "CAPTURE"),
                "timestamp": ts,
                "client": self.client_address[0]
            }
            print(f"[SHUTTER API] {latest_event['type']} from {self.client_address[0]} at {ts}", flush=True)
            
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "event": latest_event}).encode("utf-8"))
            return
        self.send_error(404, "Not Found")

def run():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), ShutterHandler)
    print(f"Order Scanner Shutter Server running on http://0.0.0.0:{PORT}", flush=True)
    server.serve_forever()

if __name__ == "__main__":
    run()
