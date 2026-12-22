import json
import math
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from phone import ALPHABET, MAX_FAILURES, PhoneTracker, make_phone_server, pairing_code
from webserver import make_server


def sample(x=0, y=0, z=0, heading=0, session="a", tracking="normal"):
    return dict(x=x, y=y, z=z, heading=heading, session=session, tracking=tracking)


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.tracker = PhoneTracker("code2345", "192.168.0.2:8767")

    def test_alignment_maps_arkit_axes_onto_the_survey(self):
        # Facing ARKit's −Z at (1, 1.2, 2), which the user says is (3, 4, 0.7).
        self.tracker.update(sample(1, 1.2, 2), 0)
        self.assertIsNone(self.tracker.snapshot(0)["position"])
        self.tracker.align(3, 4, 0.7, 0)
        self.assertEqual(self.tracker.snapshot(0)["position"], [3, 4, 0.7])
        # One metre forward is up the map (−Y), one to the right is +X, up is +Z.
        self.assertEqual(self.tracker.update(sample(1, 1.2, 1), 0)["position"], [3, 3, 0.7])
        self.assertEqual(self.tracker.update(sample(2, 1.7, 2), 0)["position"], [4, 4, 1.2])

    def test_alignment_uses_the_heading_faced(self):
        # Facing ARKit's +X: forward along +X is up the map, +Z is to the right.
        self.tracker.update(sample(heading=math.pi / 2), 0)
        self.tracker.align(0, 0, 0, 0)
        self.assertEqual(self.tracker.update(sample(2, 0, 0, math.pi / 2), 0)["position"], [0, -2, 0])
        self.assertEqual(self.tracker.update(sample(0, 0, 2, math.pi / 2), 0)["position"], [2, 0, 0])

    def test_stale_limited_or_restarted_tracking_gives_no_position(self):
        self.tracker.update(sample(), 0)
        self.tracker.align(0, 0, 0, 0)
        state = self.tracker.snapshot(5)
        self.assertEqual((state["connected"], state["aligned"], state["position"]), (False, False, None))
        self.assertIsNone(self.tracker.update(sample(tracking="limited"), 6)["position"])
        self.assertEqual(self.tracker.update(sample(), 6)["position"], [0, 0, 0])
        state = self.tracker.update(sample(session="b"), 6)
        self.assertEqual((state["aligned"], state["position"]), (False, None))
        with self.assertRaises(ValueError):
            self.tracker.update(sample(tracking="limited"), 7) and self.tracker.align(0, 0, 0, 7)

    def test_rejects_malformed_positions_and_commands(self):
        for bad in (None, [], {}, sample(x="1"), sample(x=float("nan")), sample(x=1e9), sample(session=""),
                    sample(session=5), sample(tracking="fine"), sample(heading=True)):
            with self.assertRaises(ValueError):
                self.tracker.update(bad, 0)
        self.tracker.update(sample(), 0)
        for bad in ({"action": "align"}, {"action": "align", "x": 0, "y": 0, "z": 900},
                    {"action": "align", "x": 0, "y": 0, "z": 0, "w": 0}, {"action": "nope"}, "align"):
            with self.assertRaises(ValueError):
                self.tracker.control(bad, 0)
        self.tracker.control({"action": "align", "x": 1, "y": 2, "z": 3}, 0)
        self.assertTrue(self.tracker.snapshot(0)["aligned"])
        self.tracker.control({"action": "release"}, 0)
        self.assertFalse(self.tracker.snapshot(0)["aligned"])

    def test_pairing_code_is_created_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "code.json"
            code = pairing_code(path)
            self.assertEqual(len(code), 8)
            self.assertLessEqual(set(code), set(ALPHABET))
            self.assertEqual(pairing_code(path), code)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


class ServerTests(unittest.TestCase):
    def serve(self, server):
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        self.tracker = PhoneTracker("code2345", "192.168.0.2:8767")
        self.phone = self.serve(make_phone_server(0, self.tracker, "127.0.0.1"))
        self.web = self.serve(make_server(0, dict, print, None, self.tracker))

    def request(self, server, method, path, body=None, **headers):
        connection = HTTPConnection(*server.server_address, timeout=2)
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def position(self, body=None, code="code2345"):
        body = json.dumps(sample()) if body is None else body
        return self.request(self.phone, "POST", "/api/position", body, Authorization=f"Bearer {code}")

    def test_phone_port_takes_positions_and_serves_nothing_else(self):
        self.assertEqual(self.position(), (200, b'{"aligned":false,"position":null}'))
        self.assertEqual(self.position("{")[0], 400)
        self.assertEqual(self.position("x" * 600)[0], 400)
        for path in ("/", "/survey", "/api/state", "/api/survey", "/api/phone"):
            self.assertEqual(self.request(self.phone, "GET", path)[0], 404)
            self.assertEqual(self.request(self.phone, "POST", path, "{}", Authorization="Bearer code2345")[0], 404)

    def test_wrong_codes_are_refused_then_throttled(self):
        self.assertEqual(self.request(self.phone, "POST", "/api/position", json.dumps(sample()))[0], 401)
        for _ in range(MAX_FAILURES - 1):
            self.assertEqual(self.position(code="wrong")[0], 401)
        self.assertEqual(self.position(code="wrong")[0], 429)
        self.assertEqual(self.position()[0], 429)
        self.assertFalse(self.tracker.snapshot(0)["connected"])

    def test_dashboard_reads_and_aligns_the_phone(self):
        origin = f"http://127.0.0.1:{self.web.server_port}"
        headers = {"Origin": origin, "X-Wisp": "1", "Content-Type": "application/json"}
        align = json.dumps({"action": "align", "x": 1, "y": 2, "z": 0.5})
        status, body = self.request(self.web, "POST", "/api/phone", align, **headers)
        self.assertEqual(status, 400)
        self.assertIn("not tracking", json.loads(body)["error"])
        self.position()
        self.assertEqual(self.request(self.web, "POST", "/api/phone", align, **headers)[0], 204)
        state = json.loads(self.request(self.web, "GET", "/api/phone")[1])
        self.assertEqual(state, {"connected": True, "tracking": "normal", "aligned": True, "position": [1, 2, 0.5],
                                 "address": "192.168.0.2:8767", "code": "code2345"})
        self.assertEqual(self.request(self.web, "POST", "/api/phone", align, Origin="http://evil.test",
                                      **{k: v for k, v in headers.items() if k != "Origin"})[0], 403)

    def test_dashboard_without_a_phone_has_no_endpoint(self):
        web = self.serve(make_server(0, dict, print))
        self.assertEqual(self.request(web, "GET", "/api/phone")[0], 404)


if __name__ == "__main__":
    unittest.main()
