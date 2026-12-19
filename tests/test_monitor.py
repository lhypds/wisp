import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from detector import CALIBRATION, INTERVAL
from main import Monitor, demo_reader, format_reading, sample_link


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.monitor = Monitor()
        self.t = 0.0

    def feed(self, samples):
        for rssi in samples:
            self.t += INTERVAL
            self.monitor.record(rssi, self.t, 1000 + self.t)
        return self.monitor.snapshot()

    def test_groups_motion_and_keeps_snapshot_stable(self):
        active = self.feed([-40] * CALIBRATION + [-40, -47] * 12)
        self.assertEqual(len(active["events"]), 1)
        self.assertIsNone(active["events"][0]["end"])
        final = self.feed([-40] * 30)
        self.assertIsNone(active["events"][0]["end"])
        event = final["events"][0]
        self.assertGreater(event["end"], event["start"])
        self.assertLess(event["end"], final["history"][-1]["t"])

    def test_recalibration_and_gap_end_active_events(self):
        for interrupt in ("manual", "gap", "offline"):
            with self.subTest(interrupt=interrupt):
                active = self.feed([-40] * CALIBRATION + [-40, -47] * 12)
                self.assertIsNone(active["events"][0]["end"])
                if interrupt == "manual":
                    self.monitor.configure({"calibrate": True})
                elif interrupt == "gap":
                    self.t += 30
                else:
                    self.feed([None])
                restarted = self.feed([-60])
                self.assertEqual(restarted["history"][-1]["state"], "calibrating")
                self.assertEqual(restarted["events"][0]["end"], active["history"][-1]["t"])

    @patch("main.log")
    def test_survey_closes_motion_and_resumes_with_fresh_calibration(self, log):
        self.monitor.configure({"sensitivity": "high"})
        active = self.feed([-40] * CALIBRATION + [-40, -47] * 12)
        self.assertFalse(active["surveying"])
        self.assertIsNone(active["events"][0]["end"])
        room = SimpleNamespace(survey=SimpleNamespace(active=True))
        read = Mock(return_value=-62)
        for _ in range(5):
            self.assertEqual(sample_link(self.monitor, read, room), INTERVAL)
        read.assert_not_called()
        log.assert_not_called()
        paused = self.monitor.snapshot()
        self.assertTrue(paused["surveying"])
        self.assertEqual(paused["history"], [])
        self.assertEqual(paused["events"][0]["end"], active["history"][-1]["t"])

        room.survey.active = False
        sample_link(self.monitor, read, room)
        resumed = self.monitor.snapshot()
        self.assertFalse(resumed["surveying"])
        self.assertEqual(resumed["events"], paused["events"])
        self.assertEqual(resumed["sensitivity"], "high")
        self.assertEqual(len(resumed["history"]), 1)
        self.assertEqual(resumed["history"][0]["state"], "calibrating")
        self.assertEqual(resumed["remaining"], (CALIBRATION - 1) * INTERVAL)
        self.assertIn("CALIBRATING", log.call_args.args[0])

    @patch("main.log")
    def test_survey_starting_during_read_drops_the_sample(self, log):
        room = SimpleNamespace(survey=SimpleNamespace(active=False))

        def read():
            room.survey.active = True
            return -82

        sample_link(self.monitor, read, room)
        self.assertTrue(self.monitor.snapshot()["surveying"])
        self.assertEqual(self.monitor.snapshot()["history"], [])
        log.assert_not_called()

    @patch("main.log")
    def test_no_web_needs_no_survey_and_preserves_demo_logs(self, log):
        monitor = Monitor(demo=True)
        self.assertEqual(sample_link(monitor, lambda: -40), INTERVAL)
        self.assertIn("DEMO | RSSI", log.call_args.args[0])
        self.assertEqual(sample_link(monitor, lambda: None), 1)
        self.assertFalse(monitor.snapshot()["surveying"])
        self.assertEqual(monitor.snapshot()["history"][-1]["state"], "disconnected")

    def test_settings_and_logs(self):
        self.feed([-40] * CALIBRATION)
        normal = self.feed([-40])["history"][-1]
        self.monitor.configure({"sensitivity": "low"})
        result = self.feed([-40])
        self.assertEqual(result["sensitivity"], "low")
        self.assertGreater(result["history"][-1]["threshold"], normal["threshold"])
        self.assertIn("disconnected", format_reading(self.monitor.record(None, 20, 20)))
        self.assertIn("CALIBRATING", format_reading(self.monitor.record(-45, 21, 21)))

    def test_manual_noise_floor_survives_quiet_period_until_recalibration(self):
        self.monitor.configure({"calibrate": True})
        self.feed([-40, -45] * (CALIBRATION // 2))
        initial = self.feed([-40])["history"][-1]["threshold"]
        later = self.feed([-40] * 400)["history"][-1]["threshold"]
        self.assertGreaterEqual(later, initial)
        self.monitor.configure({"calibrate": True})
        reset = self.feed([-40] * (CALIBRATION + 1))["history"][-1]["threshold"]
        self.assertLess(reset, initial)

    def test_demo_history_and_events_are_bounded(self):
        monitor = Monitor(demo=True)
        read = demo_reader(monitor)
        initial = monitor.snapshot()
        self.assertTrue(initial["demo"])
        self.assertTrue(initial["events"])
        self.assertEqual({s["state"] for s in initial["history"]}, {"quiet", "motion"})
        start = monitor.detector.last_time
        for i in range(1, 700):
            monitor.record(read(), start + i * INTERVAL, initial["history"][-1]["t"] + i * INTERVAL)
        final = monitor.snapshot()
        self.assertEqual(len(final["history"]), len(initial["history"]))
        self.assertEqual(len(final["events"]), 5)
