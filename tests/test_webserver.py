import json
import threading
import time
import unittest
from http.client import HTTPConnection
from unittest.mock import Mock, patch

from room import RoomMonitor
from room_demo import demo_room
from webserver import STATIC, make_server


class ServerTestCase(unittest.TestCase):
    room = preview = None

    @classmethod
    def setUpClass(cls):
        cls.changes = []
        cls.server = make_server(0, lambda: {"rssi": -41}, cls.changes.append, cls.room, cls.preview)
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

    def post(self, path, body, **headers):
        defaults = {"Origin": self.origin, "X-Wisp": "1", "Content-Type": "application/json"}
        return self.request(path, body, {**defaults, **headers})


class DashboardTests(ServerTestCase):
    def control(self, body, **headers):
        return self.post("/api/control", body, **headers)[0]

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
            for path in ("/../wisp.log", "/main.py", "/api/control", "/.wisp-room.json"):
                self.assertEqual(self.request(path)[0], 404)
            self.assertEqual(read.call_count, 4)

    def test_room_and_signal_assets(self):
        for path, mime in (("/?preview", "text/html"), ("/signal", "text/html"),
                           ("/survey", "text/html"), ("/survey.css", "text/css"),
                           ("/survey.js", "text/javascript"), ("/survey-map.js", "text/javascript"),
                           ("/base.css", "text/css"), ("/guide.mjs", "text/javascript"),
                           ("/room.css", "text/css"), ("/room.js", "text/javascript"),
                           ("/room-map.js", "text/javascript")):
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertTrue(body)
                self.assertEqual(headers.get_content_type(), mime)
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
                self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
                self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_optional_apis_disabled_without_sources(self):
        for path in ("/api/room", "/api/preview", "/api/survey", "/api/survey-example"):
            self.assertEqual(self.request(path)[0], 404)
            self.assertEqual(self.post(path, '{"action":"start"}')[0], 404)
        self.assertEqual(self.changes, [])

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


class RoomApiTests(ServerTestCase):
    room = Mock(spec=RoomMonitor)
    preview = Mock(spec=RoomMonitor)

    def setUp(self):
        super().setUp()
        # In-memory controls only. No worker, scanner, or saved room file.
        monitor = RoomMonitor(None, path=None)
        self.room.reset_mock()
        self.room.snapshot.side_effect = monitor.snapshot
        self.room.control.side_effect = monitor.control
        self.room.survey_snapshot.side_effect = monitor.survey_snapshot
        self.room.survey_control.side_effect = monitor.survey_control
        self.preview.reset_mock()
        self.preview.snapshot.return_value = {"demo": True, "fix": {"zone": "B1"}}

    def test_survey_requires_local_origin_and_excludes_fixed_capture(self):
        cmd = '{"action":"start"}'
        self.assertEqual(self.post("/api/survey", cmd, Origin="http://untrusted.test")[0], 403)
        self.assertEqual(self.post("/api/survey", cmd, **{"X-Wisp": "0"})[0], 403)
        self.room.survey_control.assert_not_called()
        self.assertEqual(self.post("/api/survey", cmd)[0], 204)
        self.assertTrue(json.loads(self.request("/api/survey")[2])["active"])
        self.assertTrue(json.loads(self.request("/api/room")[2])["surveying"])
        self.assertEqual(self.post("/api/room", '{"action":"stop"}')[0], 400)
        self.assertEqual(self.post("/api/survey", '{"action":"measure","x":0,"y":0}')[0], 400)
        self.assertEqual(self.post("/api/survey", '{"action":"end"}')[0], 204)
        self.assertFalse(json.loads(self.request("/api/room")[2])["surveying"])
        self.assertEqual(self.request("/.wisp-survey.json")[0], 404)

    def test_survey_example_is_read_only_and_separate(self):
        status, _, data = self.request("/api/survey-example")
        self.assertEqual(status, 200)
        sample = json.loads(data)
        self.assertTrue(sample["demo"])
        self.assertFalse(sample["active"])
        self.assertEqual(len(sample["points"]), 8)
        self.assertTrue(any(e["state"] == "located" for e in sample["estimates"]))
        self.assertEqual(self.post("/api/survey-example", '{"action":"start"}')[0], 404)
        self.assertEqual(self.room.mock_calls, [])

    def test_moving_one_receiver_through_a_complete_demo_survey(self):
        # Simulate the worker without starting a radio, sleeping or saving files.
        monitor = demo_room()
        self.room.survey_snapshot.side_effect = monitor.survey_snapshot
        self.room.survey_control.side_effect = monitor.survey_control

        def command(action, **params):
            status, _, body = self.post("/api/survey", json.dumps(dict(action=action, **params)))
            self.assertEqual(status, 204, body)
            return json.loads(self.request("/api/survey")[2])

        def scan():
            start = time.monotonic()
            monitor._accept(monitor.scanner(), start, time.monotonic())

        command("start")
        scan()
        key = monitor.networks[1]["id"]
        command("targets", ids=[key])
        for x, y in [(0, 0), (6, 0), (6, 4), (0, 4), (3, 2), (2, 1), (4, 3), (1, 3)]:
            station = command("measure", x=x, y=y)
            for _ in range(station["recording"]["target"]):
                scan()
        state = command("end")
        self.assertFalse(state["active"])
        result, = state["estimates"]
        self.assertEqual(result["state"], "located")
        self.assertEqual(result["count"], 8)
        self.assertAlmostEqual(result["x"], 2, delta=0.5)
        self.assertAlmostEqual(result["y"], 0.2, delta=0.5)

    def test_preview_is_separate_and_read_only(self):
        status, headers, body = self.request("/api/preview?refresh=1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), self.preview.snapshot.return_value)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.room.snapshot.assert_not_called()
        self.assertEqual(self.post("/api/preview", '{"action":"start"}')[0], 404)
        self.preview.control.assert_not_called()
        self.room.control.assert_not_called()

    def test_room_controls_target_only_live_room(self):
        for action, expected in (("start", True), ("stop", False)):
            command = {"action": action}
            # Room bodies can be larger than the 512-byte signal controls.
            status, _, body = self.post("/api/room", json.dumps(command).ljust(8192))
            self.assertEqual((status, body), (204, b""))
            self.room.control.assert_called_with(command)
            status, headers, body = self.request("/api/room")
            self.assertEqual(status, 200)
            self.assertEqual(headers.get_content_type(), "application/json")
            state = json.loads(body)
            self.assertEqual(state["running"], expected)
            self.assertFalse(state["demo"])
        self.assertEqual(self.preview.mock_calls, [])
        self.assertEqual(self.changes, [])

    def test_room_rejects_cross_origin_and_malformed_requests(self):
        body = '{"action":"start"}'
        for path in ("/api/room", "/api/preview"):
            self.assertEqual(self.request(path, headers={"Host": "untrusted.test"})[0], 403)
        for headers, status in (
            ({"Origin": "http://untrusted.test"}, 403),
            ({"Origin": "http://untrusted.test", "Host": "untrusted.test"}, 403),
            ({"X-Wisp": "0"}, 403),
            ({"Content-Type": "text/plain"}, 415),
            ({"Transfer-Encoding": "chunked"}, 400),
        ):
            with self.subTest(headers=headers):
                self.assertEqual(self.post("/api/room", body, **headers)[0], status)
        self.assertEqual(self.request("/api/room", body, {"X-Wisp": "1"})[0], 403)
        self.assertEqual(self.post("/api/room", body.ljust(8193))[0], 413)
        self.assertEqual(self.post("/api/room", b"{")[0], 400)
        self.room.control.assert_not_called()
        self.room.snapshot.assert_not_called()
        self.preview.snapshot.assert_not_called()

    def test_control_errors_report_validation_and_redact_io_details(self):
        for body in ("[]", '{"action":"unknown"}', '{"action":"capture","zone":"A1"}'):
            status, headers, payload = self.post("/api/room", body)
            self.assertEqual(status, 400)
            self.assertEqual(headers.get_content_type(), "application/json")
            self.assertTrue(json.loads(payload)["error"])
        self.room.control.side_effect = OSError("private/path/.wisp-room.json")
        status, _, payload = self.post("/api/room", '{"action":"layout"}')
        self.assertEqual(status, 500)
        self.assertTrue(json.loads(payload)["error"])
        self.assertNotIn(b"private/path", payload)


class NoPreviewTests(ServerTestCase):
    room = Mock(spec=RoomMonitor)

    def test_missing_preview_does_not_fall_back_to_live_data(self):
        self.room.snapshot.return_value = {"demo": False}
        self.assertEqual(self.request("/api/preview")[0], 404)
        self.room.snapshot.assert_not_called()
