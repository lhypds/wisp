import unittest

from detector import CALIBRATION, INTERVAL
from main import Monitor, demo_reader, format_reading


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
