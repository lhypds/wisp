"""Loopback-only dashboard and controls for the Wi-Fi monitor."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/charts.js": ("charts.js", "text/javascript"),
}


def _valid_control(data):
    if not isinstance(data, dict) or len(data) != 1:
        return False
    return data.get("calibrate") is True or data.get("sensitivity") in ("low", "normal", "high")


def make_server(port, snapshot, configure):
    """Return an unstarted HTTP server. Callbacks may run on different threads."""
    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass  # Keep dashboard polling out of the sensor log.

        def local_host(self):
            port = self.server.server_port
            host = self.headers.get("Host")
            return host in (f"127.0.0.1:{port}", f"localhost:{port}") or (
                port == 80 and host in ("127.0.0.1", "localhost")
            )

        def do_GET(self):
            if not self.local_host():
                return self.send_error(403)
            path = self.path.partition("?")[0]
            if path == "/api/state":
                content_type = "application/json"
                body = json.dumps(snapshot(), separators=(",", ":")).encode()
            elif path in ASSETS:
                filename, content_type = ASSETS[path]
                try:
                    body = (STATIC / filename).read_bytes()
                except OSError:
                    return self.send_error(404)
            else:
                return self.send_error(404)

            self.send_response(200)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if not self.local_host() or self.headers.get("Origin") != f"http://{self.headers['Host']}":
                return self.send_error(403)
            if self.path != "/api/control":
                return self.send_error(404)
            if self.headers.get("X-Wisp") != "1":
                return self.send_error(403)
            if self.headers.get_content_type() != "application/json":
                return self.send_error(415)
            if "Transfer-Encoding" in self.headers or len(self.headers.get_all("Content-Length", [])) != 1:
                return self.send_error(400)
            length = self.headers["Content-Length"]
            if not length.isdecimal() or len(length) > 3 or int(length) > 512:
                return self.send_error(413)
            try:
                data = json.loads(self.rfile.read(int(length)).decode())
            except ValueError:
                return self.send_error(400)
            if not _valid_control(data):
                return self.send_error(400)
            configure(data)
            self.send_response(204)
            self.end_headers()

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
