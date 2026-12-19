"""Loopback-only dashboard and controls for the Wi-Fi monitor."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/signal": ("signal.html", "text/html"),
    "/survey": ("survey.html", "text/html"),
    "/survey.css": ("survey.css", "text/css"),
    "/survey.js": ("survey.js", "text/javascript"),
    "/survey-map.js": ("survey-map.js", "text/javascript"),
    "/base.css": ("base.css", "text/css"),
    "/guide.mjs": ("guide.mjs", "text/javascript"),
    "/room.css": ("room.css", "text/css"),
    "/room.js": ("room.js", "text/javascript"),
    "/room-map.js": ("room-map.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/charts.js": ("charts.js", "text/javascript"),
    "/i18n.js": ("i18n.js", "text/javascript"),
    "/i18n/common.js": ("i18n/common.js", "text/javascript"),
    "/i18n/room.js": ("i18n/room.js", "text/javascript"),
    "/i18n/survey.js": ("i18n/survey.js", "text/javascript"),
    "/i18n/signal.js": ("i18n/signal.js", "text/javascript"),
    "/i18n/server.js": ("i18n/server.js", "text/javascript"),
    "/fonts/fira-code-700.woff2": ("fonts/fira-code-700.woff2", "font/woff2"),
}


def _valid_control(data):
    if not isinstance(data, dict) or len(data) != 1:
        return False
    return data.get("calibrate") is True or data.get("sensitivity") in ("low", "normal", "high")


def make_server(port, snapshot, configure, room=None, preview=None):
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
            if path == "/api/survey-example" and preview is not None:
                from room_demo import survey_example
                content_type = "application/json"
                body = json.dumps(survey_example(), separators=(",", ":"), allow_nan=False).encode()
            elif path == "/api/survey" and room is not None:
                content_type = "application/json"
                body = json.dumps(room.survey_snapshot(), separators=(",", ":"), allow_nan=False).encode()
            elif path in ("/api/room", "/api/preview"):
                source = preview if path == "/api/preview" else room
                if source is None:
                    return self.send_error(404)
                content_type = "application/json"
                body = json.dumps(source.snapshot(), separators=(",", ":")).encode()
            elif path == "/api/state":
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
            charset = "" if content_type.startswith("font/") else "; charset=utf-8"
            self.send_header("Content-Type", content_type + charset)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if not self.local_host() or self.headers.get("Origin") != f"http://{self.headers['Host']}":
                return self.send_error(403)
            is_room = self.path in ("/api/room", "/api/survey") and room is not None
            if self.path != "/api/control" and not is_room:
                return self.send_error(404)
            if self.headers.get("X-Wisp") != "1":
                return self.send_error(403)
            if self.headers.get_content_type() != "application/json":
                return self.send_error(415)
            if "Transfer-Encoding" in self.headers or len(self.headers.get_all("Content-Length", [])) != 1:
                return self.send_error(400)
            length = self.headers["Content-Length"]
            limit = 8192 if is_room else 512
            if not length.isdecimal() or len(length) > 4 or int(length) > limit:
                return self.send_error(413)
            try:
                data = json.loads(self.rfile.read(int(length)).decode())
            except (ValueError, RecursionError):
                return self.send_error(400)
            if is_room:
                try:
                    if self.path == "/api/survey":
                        room.survey_control(data)
                    else:
                        room.control(data)
                except (ValueError, OSError) as exc:
                    message = str(exc) if isinstance(exc, ValueError) else "Cannot save. Check file permissions."
                    body = json.dumps({"error": message}).encode()
                    self.send_response(400 if isinstance(exc, ValueError) else 500)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
            elif not _valid_control(data):
                return self.send_error(400)
            else:
                configure(data)
            self.send_response(204)
            self.end_headers()

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
