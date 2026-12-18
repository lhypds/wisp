import json
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

from webserver import STATIC, make_server


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.changes = []
        cls.server = make_server(0, lambda: {"rssi": -41}, cls.changes.append)
        cls.addClassCleanup(cls.server.server_close)
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"
        thread = threading.Thread(target=cls.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        self.changes.clear()

    def request(self, path, body=None, headers=None):
        connection = HTTPConnection(*self.server.server_address, timeout=2)
        try:
            connection.request("GET" if body is None else "POST", path, body, headers or {})
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    def control(self, body, **headers):
        defaults = {"Origin": self.origin, "X-Wisp": "1", "Content-Type": "application/json"}
        return self.request("/api/control", body, {**defaults, **headers})[0]

    def test_local_uncached_state(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        status, headers, body = self.request("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(json.loads(body), {"rssi": -41})
        self.assertEqual(self.request("/api/state", headers={"Host": "untrusted.test"})[0], 403)

    def test_static_allowlist(self):
        with patch("pathlib.Path.read_bytes", autospec=True, return_value=b"asset") as read:
            for name in ("index.html", "style.css", "app.js", "charts.js"):
                path = "/" if name == "index.html" else "/" + name
                status, _, body = self.request(path)
                self.assertEqual((status, body), (200, b"asset"))
                read.assert_called_with(STATIC / name)
            for path in ("/../wisp.log", "/main.py", "/api/control"):
                self.assertEqual(self.request(path)[0], 404)
            self.assertEqual(read.call_count, 4)

    def test_control(self):
        actions = [{"sensitivity": value} for value in ("low", "normal", "high")]
        actions.append({"calibrate": True})
        for action in actions:
            self.assertEqual(self.control(json.dumps(action)), 204)
        self.assertEqual(self.changes, actions)

    def test_reject_invalid_controls(self):
        for body in (b"{", b"\xff", b"[]", b'{"calibrate":1}', b'{"sensitivity":"max"}',
                     b'{"sensitivity":[]}', b'{"calibrate":true,"extra":1}'):
            self.assertEqual(self.control(body), 400, body)
        self.assertEqual(self.control("a" * 513), 413)
        self.assertEqual(self.control("{}", **{"Content-Type": "text/plain"}), 415)
        self.assertEqual(self.changes, [])

    def test_control_requires_same_origin_and_custom_header(self):
        body = '{"calibrate":true}'
        self.assertEqual(self.control(body, Origin="https://untrusted.test"), 403)
        self.assertEqual(self.control(body, Origin="http://untrusted.test", Host="untrusted.test"), 403)
        self.assertEqual(self.request("/api/control", body, {"Origin": self.origin})[0], 403)
        self.assertEqual(self.changes, [])
