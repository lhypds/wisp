import json
import math
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from survey_demo import demo_survey, survey_example
from survey_monitor import STALE, SurveyMonitor
from survey import MAX_TARGETS, SCANS, TIMEOUT, load


IDS = [f"02:12:34:56:78:{i:02x}" for i in range(4)]
LEVELS = (-42, -54, -61, -70)


def networks(levels=LEVELS):
    return [dict(id=key, name="Local network", rssi=rssi, channel=1)
            for key, rssi in zip(IDS, levels) if rssi is not None]


class SurveyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / ".wisp-survey.json"
        self.now = 100
        self.clock = Mock()
        self.clock.monotonic.side_effect = lambda: self.now
        timer = patch("survey_monitor.time", self.clock)
        timer.start()
        self.addCleanup(timer.stop)
        self.monitor = SurveyMonitor(None, self.file)

    def command(self, action, **values):
        self.monitor.control(dict(action=action, **values))
        return self.monitor.snapshot()

    def feed(self, levels=LEVELS, duration=2):
        start = self.now
        self.now += duration
        self.monitor._accept(networks(levels), start, self.now)
        return self.monitor.snapshot()

    def select(self, ids=None):
        self.command("start")
        self.feed()
        self.command("targets", ids=IDS[:2] if ids is None else ids)

    def capture(self, x, y, levels=LEVELS, z=0):
        self.command("measure", x=x, y=y, z=z)
        for _ in range(SCANS):
            self.feed(levels)
        return self.monitor.snapshot()

    def run_once(self, scanner):
        self.assertTrue(self.monitor.ready.is_set())
        self.monitor.scanner = scanner
        self.clock.sleep.side_effect = StopIteration
        with self.assertRaises(StopIteration):
            self.monitor.run()

    def test_scanning_runs_only_between_start_and_end(self):
        for action in ("end", "cancel", "measure", "targets"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.command(action)
        self.assertFalse(self.monitor.ready.is_set())
        self.select()
        self.assertTrue(self.command("start")["running"])
        self.assertTrue(self.monitor.ready.is_set())
        self.assertEqual(len(self.monitor.snapshot()["networks"]), len(IDS))
        state = self.command("end")
        self.assertFalse(state["active"])
        self.assertFalse(state["running"])
        self.assertEqual(state["networks"], [])
        self.assertFalse(self.monitor.running)
        self.assertFalse(self.monitor.ready.is_set())

    def test_invalid_targets_coordinates_and_stale_or_missing_signal(self):
        self.command("start")
        with self.assertRaises(ValueError):
            self.command("targets", ids=IDS)
        self.feed()
        extra = [f"02:12:34:56:78:{i:02x}" for i in range(MAX_TARGETS + 1)]
        for ids in (None, [], IDS[0], [IDS[0]] * 2, ["bad"], [42], extra):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                self.command("targets", ids=ids)
        self.command("targets", ids=IDS[:1])
        for x in (True, None, "3", float("nan"), float("inf"), -501, 501):
            for axis in "xyz":
                with self.subTest(axis=axis, value=x), self.assertRaises(ValueError):
                    self.command("measure", **{**dict(x=0, y=0, z=0), axis: x})
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "measure", "x": 0, "y": 0})  # height is required
        self.now += STALE + 1
        self.assertEqual(self.monitor.snapshot()["networks"], [])
        with self.assertRaises(ValueError):
            self.command("measure", x=0, y=0, z=0)
        self.feed((None, -45))
        with self.assertRaises(ValueError):
            self.command("measure", x=0, y=0, z=0)
        self.assertIsNone(self.monitor.snapshot()["recording"])

    def test_partial_readings_private_reload_and_target_order(self):
        targets = [IDS[2], IDS[0], IDS[1]]
        self.select(targets)
        self.command("measure", x=-2, y=3, z=0)
        for sample in [(-41, -54, -66, -74), (-45, None, -67), (-49, -53), (-43, None, -68)]:
            state = self.feed(sample)
        self.assertIsNone(state["recording"])
        self.assertEqual(state["points"], [dict(x=-2, y=3, z=0, levels=[-67, -44, None])])
        self.assertEqual([result["count"] for result in state["estimates"]], [1, 1, 0])
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        # Only the chosen routers keep their network names.
        self.assertEqual(load(self.file)[2], dict.fromkeys(targets, "Local network"))
        self.assertEqual(state["names"], ["Local network"] * 3)
        self.assertNotIn(IDS[3], self.file.read_text())
        self.assertEqual(load(self.file)[:2], (targets, [dict(x=-2, y=3, z=0, readings={
            IDS[2]: [-66, -67, -68], IDS[0]: [-41, -45, -49, -43],
        })]))
        restored = SurveyMonitor(None, self.file).snapshot()
        self.assertFalse(restored["active"])
        for key in ("targets", "points", "estimates", "names"):
            self.assertEqual(restored[key], state[key])

    def test_cancel_and_confirm_clear_preserve_previous_points_until_confirmed(self):
        self.select()
        first = self.capture(0, 0)
        before = self.file.read_bytes()
        with self.assertRaises(ValueError):
            self.command("measure", x=0.2, y=0.1, z=0.3)
        self.command("measure", x=2, y=1, z=0)
        self.feed()
        for action in (dict(action="end"), dict(action="remove", x=0, y=0, z=0),
                       dict(action="clear", confirm=True), dict(action="measure", x=4, y=3, z=0)):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.monitor.control(action)
        cancelled = self.command("cancel")
        self.assertIsNone(cancelled["recording"])
        self.assertEqual(cancelled["points"], first["points"])
        with self.assertRaises(ValueError):
            self.command("targets", ids=IDS[1:])
        for value in (False, None, "yes", 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.command("clear", confirm=value)
        self.assertEqual(self.file.read_bytes(), before)
        self.command("clear", confirm=True)
        self.assertEqual(load(self.file)[:2], (IDS[:2], []))
        self.command("targets", ids=IDS[1:])
        self.assertEqual(load(self.file)[:2], (IDS[1:], []))

    def test_short_replies_and_timeout_do_not_save_a_station(self):
        self.select()
        self.command("measure", x=1, y=2, z=0)
        with patch("survey_monitor.sys.platform", "darwin"):
            state = self.feed((-42, -56), duration=0.2)
            self.assertTrue(state["repeated"])
            self.assertEqual(state["recording"]["count"], 0)
        with patch("survey_monitor.sys.platform", "linux"):
            self.assertTrue(self.feed(duration=0.2)["repeated"])
            self.assertEqual(self.feed(duration=2)["recording"]["count"], 1)
            self.now += TIMEOUT
            state = self.feed(duration=0.2)
        self.assertIsNone(state["recording"])
        self.assertIn("timed out", state["notice"])
        self.assertEqual(load(self.file)[1], [])

    def test_each_target_needs_enough_readings_at_the_same_station(self):
        self.select()
        self.command("measure", x=0, y=0, z=0)
        for sample in [(-42,), (None, -55), (), LEVELS]:
            state = self.feed(sample)
        self.assertIsNone(state["recording"])
        self.assertTrue(state["notice"])
        self.assertEqual(state["points"], [])
        self.assertEqual(load(self.file)[1], [])

    def test_permission_error_aborts_partial_point_until_explicit_retry(self):
        self.select()
        self.command("measure", x=0, y=0, z=0)
        self.feed()
        self.run_once(Mock(side_effect=PermissionError("Location Services denied")))
        state = self.monitor.snapshot()
        self.assertTrue(state["active"])
        self.assertFalse(state["running"])
        self.assertIn("Location Services", state["error"])
        self.assertIsNone(state["recording"])
        self.assertEqual(load(self.file)[1], [])
        with self.assertRaises(ValueError):
            self.command("measure", x=0, y=0, z=0)
        self.assertIsNone(self.command("start")["error"])
        self.assertEqual(len(self.feed()["networks"]), len(IDS))
        self.command("end")
        self.assertFalse(self.monitor.running)

    def test_in_flight_scans_cannot_cross_mode_or_station_boundaries(self):
        def during(action, **params):
            self.command(action, **params)
            self.now += 2
            return networks()

        self.select()
        self.run_once(lambda: during("measure", x=1, y=2, z=0))
        self.assertEqual(self.monitor.snapshot()["recording"]["count"], 0)
        self.command("cancel")
        self.run_once(lambda: during("end"))
        self.assertFalse(self.monitor.running)
        self.assertEqual(self.monitor.snapshot()["networks"], [])

    def test_failed_save_and_corrupt_file_are_non_destructive(self):
        self.select()
        saved = self.file.read_bytes()
        with patch("storage.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.capture(0, 0)
        self.assertEqual(self.monitor.snapshot()["points"], [])
        self.assertEqual(self.file.read_bytes(), saved)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        invalid = dict(version=1, targets=IDS, points=[dict(x=1, y=2, readings={IDS[0]: [-41]})])
        self.file.write_text(json.dumps(invalid))
        self.monitor = SurveyMonitor(None, self.file)
        self.assertTrue(self.monitor.snapshot()["error"])
        with self.assertRaises(ValueError):
            self.command("start")
        self.assertEqual(json.loads(self.file.read_text()), invalid)

    def test_fitted_coordinates_follow_target_order_after_reload_and_removal(self):
        self.select([IDS[1], IDS[0]])
        sources = [(2, 4), (6, 2)]
        for station in [(0, 0), (0, 6), (8, 6), (8, 0), (4, 3)]:
            levels = [round(-41 - 25 * math.log10(math.dist(station, ap))) for ap in sources]
            state = self.capture(*station, levels)
        self.assertEqual(len(state["estimates"]), 2)
        for result, position in zip(state["estimates"], reversed(sources)):
            self.assertEqual(result["state"], "located")
            self.assertLess(math.dist((result["x"], result["y"]), position), 0.5)
        self.monitor = SurveyMonitor(None, self.file)
        self.assertEqual(self.command("start")["estimates"], state["estimates"])
        removed = self.command("remove", x=4, y=3, z=0)
        self.assertEqual(removed["estimates"], [dict(state="few", count=4)] * 2)
        self.assertEqual(len(load(self.file)[1]), 4)

    def test_heights_are_fitted_once_stations_cover_several_levels(self):
        self.select(IDS[:1])
        source = (2, 4, 1.6)
        walk = [(0, 0), (0, 6), (8, 6), (8, 0), (4, 3)]

        def measure(z):
            for x, y in walk:
                level = round(-41 - 25 * math.log10(math.dist((x, y, z), source)))
                state = self.capture(x, y, [level], z=z)
            return state["estimates"][0]

        flat = measure(0.7)
        self.assertEqual(flat["state"], "located")
        self.assertNotIn("z", flat)
        measure(0)
        result = measure(2.2)
        self.assertEqual(result["state"], "located")
        self.assertLess(math.dist((result["x"], result["y"], result["z"]), source), 0.6)
        self.assertGreater(result["vertical"], 0)
        self.assertEqual(self.monitor.snapshot()["points"][-1]["z"], 2.2)
        # The same top-view spot at another height is a separate station.
        self.assertEqual(len(self.command("remove", x=4, y=3, z=0)["points"]), 14)
        with self.assertRaises(ValueError):
            self.command("remove", x=4, y=3, z=1)

    def test_stations_saved_without_heights_load_on_one_level(self):
        old = dict(version=1, targets=IDS[:1], points=[dict(x=1, y=2, readings={IDS[0]: [-41, -42, -43]})])
        self.file.write_text(json.dumps(old))
        self.assertEqual(load(self.file)[1], [dict(x=1, y=2, z=0, readings={IDS[0]: [-41, -42, -43]})])
        self.assertEqual(json.loads(self.file.read_text()), old)
        self.assertEqual(SurveyMonitor(None, self.file).snapshot()["names"], [None])

    def test_synthetic_demo_and_example_never_touch_live_survey(self):
        self.select()
        self.capture(0, 0)
        saved = self.file.read_bytes()
        demo = demo_survey()
        with patch("survey.write_private") as write:
            example = survey_example()
            demo.control({"action": "start"})
            demo._accept(demo.scanner(), self.now, self.now)
            demo.control({"action": "targets", "ids": example["targets"][:1]})
            demo.control({"action": "measure", "x": 1, "y": 2, "z": 1})
            for _ in range(SCANS):
                demo._accept(demo.scanner(), self.now, self.now)
            write.assert_not_called()
        self.assertTrue(example["demo"])
        self.assertFalse(example["active"])
        self.assertTrue(any(result["state"] == "located" for result in example["estimates"]))
        self.assertTrue(demo.snapshot()["demo"])
        self.assertEqual(len(demo.snapshot()["points"]), 1)
        self.assertTrue(set(self.monitor.survey.targets).isdisjoint(example["targets"]))
        self.assertEqual(self.file.read_bytes(), saved)
