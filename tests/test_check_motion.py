import unittest
from unittest.mock import patch

from check_motion import measure
from detector import CALIBRATION


@patch("check_motion.time.sleep")
@patch("check_motion.print")
class GuidedCheckTests(unittest.TestCase):
    def test_all_settings_share_the_same_samples(self, *_):
        quiet = [-40] * 60
        walk = [-40, -44] * 30
        samples = iter([-40] * CALIBRATION + (quiet + walk) * 2)
        counts, totals = measure(lambda: next(samples))
        self.assertEqual(totals, [80, 80])
        self.assertEqual(counts["original"], [0, 0])
        self.assertEqual(counts["normal"], [0, totals[1]])

    def test_no_scores_for_a_broken_capture(self, *_):
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            measure(lambda: None)
