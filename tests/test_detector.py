import unittest
from statistics import stdev

from detector import CALIBRATION, INTERVAL, WINDOW, MotionDetector


STILL = [-40] * CALIBRATION
BURST = [-40, -44] * WINDOW


def replay(samples, sensitivity="normal"):
    detector = MotionDetector(sensitivity)
    return [detector.update(value, i * INTERVAL) for i, value in enumerate(samples)]


class MotionDetectorTests(unittest.TestCase):
    def test_initial_calibration_and_small_jitter(self):
        readings = replay(STILL + [-40, -41, -39, -40] * 20)
        self.assertTrue(all(r.state == "calibrating" for r in readings[:CALIBRATION]))
        self.assertTrue(all(r.state == "quiet" for r in readings[CALIBRATION:]))
        self.assertGreater(readings[-1].threshold, readings[-1].variation)

    def test_reject_isolated_spikes_level_changes_and_drift(self):
        traces = {
            "drop": [-72] + STILL,
            "peak": [-16] + STILL,
            "step": [-55] * CALIBRATION,
            "drift": list(range(-40, -65, -1)) + [-65] * WINDOW,
        }
        for name, trace in traces.items():
            with self.subTest(name=name):
                readings = replay(STILL + trace)
                self.assertTrue(all(r.state == "quiet" for r in readings[CALIBRATION:]))

    def test_detect_moderate_repeated_swings_below_old_threshold(self):
        self.assertLess(stdev(BURST), 4)
        burst = replay(STILL + BURST)[CALIBRATION:]
        self.assertIn("motion", [r.state for r in burst[:WINDOW]])
        self.assertEqual(burst[-1].state, "motion")

    def test_replay_stationary_fluctuations(self):
        # Two alerts in a reported still period. Only relative dB changes are
        # relevant, so use offsets from a reference level.
        offsets = [
            -2, -2, -2, 0, 0, 0, -3, -5, -3, -3, -3, 0, -1, 0, -6, -5, -7,
            -4, -3, -6, -5, -4, -3, 0, 0, 0, -5, -6, -4, 0, -2, -4, -5, -2,
            -2, 0, 0, 0, -8, -4, -5, -2, -2, -3, -3, -2, -2, -1, -1, -1, -1,
            0, -6, -5, -5, -2, -6, -8, -4, -6, -5, -2, -2, -2, -1, -1, -1,
            -7, -5, -7, -8, -7, -12, -9, -1, -1, 0, -2, -6, -3, -2, -1, 0,
            -6, -6, -2, 1, -1, -5, -3, -1, -1, -1, -1, 1, 1, 0, 1, 0, 1, 0, 0, 0,
        ]
        for level in ("normal", "low"):
            trace = STILL + [-40 + x for x in offsets]
            readings = replay(trace, level)[CALIBRATION:]
            self.assertTrue(all(r.state == "quiet" for r in readings), level)

    def test_single_deep_dip_or_two_isolated_glitches_do_not_confirm(self):
        for interference in ([-54] * 4, [-58, -40, -40, -40, -40, -58]):
            readings = replay(STILL + interference + STILL)
            self.assertNotIn("motion", [r.state for r in readings])

    def test_slow_repeated_fades_can_trigger(self):
        cycle = [-40, -40, -43, -47, -49, -49, -47, -44, -40, -40]
        readings = replay(STILL + cycle * 4)[CALIBRATION:]
        self.assertNotIn("motion", [r.state for r in readings[:WINDOW]])
        self.assertIn("motion", [r.state for r in readings[:2 * WINDOW]])
        self.assertEqual(readings[-1].state, "motion")

    def test_hold_through_short_pause_release_and_retrigger(self):
        readings = replay(STILL + BURST + STILL + BURST)
        pause_start = CALIBRATION + len(BURST)
        pause = readings[pause_start:pause_start + len(STILL)]
        # Once the entire window has gone flat, briefly hold the alert.
        self.assertEqual(pause[WINDOW - 1].variation, 0)
        self.assertEqual(pause[WINDOW - 1].state, "motion")
        self.assertEqual(pause[-1].state, "quiet")
        self.assertEqual(readings[-1].state, "motion")

    def test_learn_background_noise_and_adapt_to_quieter_link(self):
        noisy = [-42, -40, -40, -41, -39] * 20
        quiet = [-40] * int(120 / INTERVAL)
        readings = replay(noisy + BURST + quiet + BURST)
        before = readings[len(noisy) + len(BURST) - 1]
        self.assertNotIn("motion", [r.state for r in readings[:len(noisy) + len(BURST)]])
        self.assertGreater(before.threshold, readings[-1].threshold)
        self.assertEqual(readings[-1].state, "motion")

    def test_sensitivity_controls_response_to_weak_changes(self):
        trace = STILL + [-40, -43] * WINDOW
        low = replay(trace, "low")[-1]
        high = replay(trace, "high")[-1]
        self.assertGreater(low.threshold, high.threshold)
        self.assertEqual(low.state, "quiet")
        self.assertEqual(high.state, "motion")

    def test_disconnect_or_time_gap_discards_motion_and_recalibrates(self):
        for disconnected in (True, False):
            with self.subTest(disconnected=disconnected):
                detector = MotionDetector()
                for i, rssi in enumerate(STILL + BURST):
                    reading = detector.update(rssi, i * INTERVAL)
                self.assertEqual(reading.state, "motion")
                now = (i + 1) * INTERVAL
                if disconnected:
                    self.assertEqual(detector.update(None, now).state, "disconnected")
                    now += INTERVAL
                else:
                    now += 5
                for i in range(CALIBRATION):
                    self.assertEqual(detector.update(-65, now + i * INTERVAL).state, "calibrating")
                self.assertEqual(detector.update(-65, now + CALIBRATION * INTERVAL).state, "quiet")
