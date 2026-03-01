from __future__ import annotations

import json
import mimetypes
import os
import socket
import threading
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
STORAGE_DIR = BASE_DIR / "storage"
DATA_FILE = STORAGE_DIR / "data.json"

HTTP_HOST = "0.0.0.0"
HTTP_PORT = 3000

UDP_HOST = "127.0.0.1"
UDP_PORT = 5000


def ensure_storage() -> None:
    """Ensure storage directory and data.json exist (useful for Docker volumes)."""
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    if not DATA_FILE.exists():
        DATA_FILE.write_text("{}", encoding="utf-8")


def read_json_file() -> dict:
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        return {}


def write_json_file(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            return self._send_html("index.html")

        if self.path in ("/message", "/message.html"):
            return self._send_html("message.html")

        # Static resources
        if self.path.startswith("/static/"):
            return self._send_static(self.path.removeprefix("/static/"))

        # Convenience: allow /style.css and /logo.png directly
        if self.path in ("/style.css", "/logo.png"):
            return self._send_static(self.path.lstrip("/"))

        return self._send_404()

    def do_POST(self) -> None:
        if self.path not in ("/message", "/message.html"):
            return self._send_404()

        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8", errors="ignore")

        # Expect classic HTML form: application/x-www-form-urlencoded
        form = parse_qs(raw_body)

        username = (form.get("username", [""])[0] or "").strip()
        message = (form.get("message", [""])[0] or "").strip()

        payload = {"username": username, "message": message}

        # Send to UDP socket server as JSON bytes
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.sendto(json.dumps(payload, ensure_ascii=False).encode("utf-8"), (UDP_HOST, UDP_PORT))
        except OSError:
            # If UDP server is down, still respond gracefully
            pass

        # PRG pattern: redirect after POST
        self.send_response(302)
        self.send_header("Location", "/")
        self.end_headers()

    def _send_html(self, filename: str, status: int = 200) -> None:
        path = TEMPLATES_DIR / filename
        if not path.exists():
            return self._send_404()

        content = path.read_bytes()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_static(self, filename: str) -> None:
        path = STATIC_DIR / filename
        if not path.exists() or not path.is_file():
            return self._send_404()

        ctype, _ = mimetypes.guess_type(str(path))
        ctype = ctype or "application/octet-stream"

        content = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_404(self) -> None:
        # Must return error.html for 404
        path = TEMPLATES_DIR / "error.html"
        if path.exists():
            content = path.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        else:
            self.send_error(404, "Not Found")


def run_http_server() -> None:
    httpd = HTTPServer((HTTP_HOST, HTTP_PORT), WebHandler)
    print(f"HTTP server running on http://{HTTP_HOST}:{HTTP_PORT}")
    httpd.serve_forever()


def run_udp_server() -> None:
    ensure_storage()

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind((UDP_HOST, UDP_PORT))
        print(f"UDP server running on {UDP_HOST}:{UDP_PORT}")

        while True:
            data, _addr = server.recvfrom(65535)
            try:
                payload = json.loads(data.decode("utf-8", errors="ignore"))
                if not isinstance(payload, dict):
                    continue
            except json.JSONDecodeError:
                continue

            timestamp = str(datetime.now())
            store = read_json_file()
            store[timestamp] = {
                "username": str(payload.get("username", "")),
                "message": str(payload.get("message", "")),
            }
            write_json_file(store)


def main() -> None:
    ensure_storage()

    http_thread = threading.Thread(target=run_http_server, daemon=True)
    udp_thread = threading.Thread(target=run_udp_server, daemon=True)

    udp_thread.start()
    http_thread.start()

    # Keep main thread alive
    udp_thread.join()


if __name__ == "__main__":
    main()
