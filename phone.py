"""Position of a phone carried with the Mac, so stations need no typed coordinates.

The Wisp iPhone app tracks itself with ARKit and posts its position several
times a second. This is the only part of Wisp that listens beyond loopback: a
separate server that accepts position posts carrying the pairing code and
serves nothing else.
"""

import hmac
import json
import math
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from storage import write_private

CODE_PATH = Path(__file__).with_name(".wisp-phone.json")
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # Nothing that reads as another: no i, l, o, 0, 1.
FRESH = 1.5
TRACKING = ("normal", "limited", "none")
MAX_FAILURES = 20


def pairing_code(path=CODE_PATH):
    """Return the saved pairing code, creating one on first use."""
    try:
        code = json.loads(path.read_text())
        if isinstance(code, str) and len(code) == 8 and set(code) <= set(ALPHABET):
            return code
    except (OSError, ValueError):
        pass
    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    write_private(path, code)
    return code


def lan_address():
    """Best guess at this computer's address on the local network."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))  # Picks a route. Nothing is sent.
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


class PhoneTracker:
    """Latest phone position, and how its frame maps onto the survey's.

    ARKit reports metres in a frame of its own: Y up, origin and heading where
    the session began. Aligning records the phone's pose at a spot whose survey
    coordinates the user entered, facing the top of the map. From then on
    positions are in survey coordinates: X right, Y down the map, Z up.
    """

    def __init__(self, code, address):
        self.code = code
        self.address = address
        self.lock = threading.Lock()
        self.sample = None
        self.received = None
        self.frame = None

    def update(self, data, now):
        if not isinstance(data, dict):
            raise ValueError("Invalid position.")
        values = [data.get(key) for key in ("x", "y", "z", "heading")]
        if not all(type(v) in (float, int) and math.isfinite(v) and abs(v) <= 10000 for v in values):
            raise ValueError("Invalid position.")
        session = data.get("session")
        if not isinstance(session, str) or not 1 <= len(session) <= 64:
            raise ValueError("Invalid position.")
        if data.get("tracking") not in TRACKING:
            raise ValueError("Invalid position.")
        with self.lock:
            # A new AR session has a new origin, so the old alignment is void.
            if self.sample and self.sample["session"] != session:
                self.frame = None
            self.sample = dict(zip(("x", "y", "z", "heading"), map(float, values)),
                               session=session, tracking=data["tracking"])
            self.received = now
            return self._state(now)

    def _position(self):
        s, f = self.sample, self.frame
        if f is None:
            return None
        dx, dz = s["x"] - f["x"], s["z"] - f["z"]
        sin, cos = math.sin(f["heading"]), math.cos(f["heading"])
        # Heading is clockwise from ARKit's −Z, seen from above.
        point = (f["X"] + dx * cos + dz * sin, f["Y"] - dx * sin + dz * cos, f["Z"] + s["y"] - f["y"])
        return [round(v, 1) + 0.0 for v in point]

    def _state(self, now):
        connected = self.received is not None and now - self.received <= FRESH
        tracking = self.sample["tracking"] if connected else None
        position = self._position() if tracking == "normal" else None
        if position and not all(abs(v) <= 500 for v in position):
            position = None
        return {"connected": connected, "tracking": tracking,
                "aligned": connected and self.frame is not None, "position": position}

    def align(self, x, y, z, now):
        if not all(type(v) in (float, int) and -500 <= v <= 500 for v in (x, y, z)):
            raise ValueError("Enter X, Y and Z in metres, between −500 and 500.")
        with self.lock:
            if self._state(now)["tracking"] != "normal":
                raise ValueError("The phone is not tracking. Check the Wisp app, then align again.")
            self.frame = dict(self.sample, X=x, Y=y, Z=z)

    def release(self):
        with self.lock:
            self.frame = None

    def control(self, command, now):
        if command == {"action": "release"}:
            return self.release()
        if isinstance(command, dict) and command.get("action") == "align" and len(command) == 4:
            return self.align(command.get("x"), command.get("y"), command.get("z"), now)
        raise ValueError("Invalid phone action.")

    def snapshot(self, now):
        with self.lock:
            return dict(self._state(now), address=self.address, code=self.code)


def make_phone_server(port, tracker, host="0.0.0.0"):
    """Return an unstarted server that only accepts position posts with the code."""
    failures = []
    guard = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass

        def reply(self, status, payload=None):
            body = b"" if payload is None else json.dumps(payload, separators=(",", ":")).encode()
            self.send_response(status)
            if body:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply(404)

        def do_POST(self):
            now = time.monotonic()
            if self.path != "/api/position":
                return self.reply(404)
            with guard:
                failures[:] = [t for t in failures if now - t < 60]
                if len(failures) >= MAX_FAILURES:
                    return self.reply(429)
                given = self.headers.get("Authorization", "")
                if not hmac.compare_digest(given.encode(), f"Bearer {tracker.code}".encode()):
                    failures.append(now)
                    return self.reply(401)
            length = self.headers.get("Content-Length", "")
            if "Transfer-Encoding" in self.headers or not length.isdecimal() or int(length) > 512:
                return self.reply(400)
            try:
                state = tracker.update(json.loads(self.rfile.read(int(length)).decode()), now)
            except (ValueError, RecursionError):
                return self.reply(400)
            self.reply(200, {"aligned": state["aligned"], "position": state["position"]})

    return ThreadingHTTPServer((host, port), Handler)
