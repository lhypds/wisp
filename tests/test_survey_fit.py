import json
import math
import unittest

from survey_fit import estimate


GRID = [(x, y) for x in (0, 4, 8) for y in (0, 3, 6)]
FIVE = [(0, 0), (0, 6), (8, 6), (8, 0), (4, 3)]


def survey(points=GRID, source=(2, 4), power=-36, slope=24, mad=0):
    rows = []
    for x, y in points:
        distance = math.hypot(x - source[0], y - source[1])
        level = power - slope * math.log10(max(1, distance))
        rows.append(dict(x=x, y=y, rssi=level, mad=mad))
    return rows


class SurveyFitTests(unittest.TestCase):
    def check_location(self, rows, source, tolerance):
        result = estimate(rows)
        self.assertEqual(result["state"], "located", result)
        self.assertEqual(result["count"], len(rows))
        self.assertLess(math.hypot(result["x"] - source[0], result["y"] - source[1]), tolerance)
        self.assertGreater(result["radius"], 0)
        json.dumps(result, allow_nan=False)
        return result

    def test_repeated_and_invalid_readings_cannot_replace_distinct_positions(self):
        self.assertEqual(estimate([]), {"state": "few", "count": 0})
        rows = survey(FIVE)
        invalid = [dict(rows[-1], rssi=v) for v in (0, -127, float("nan"))]
        self.assertEqual(estimate(rows[:4] * 3 + invalid), {"state": "few", "count": 4})
        self.check_location(rows, (2, 4), 0.3)

    def test_degenerate_walks_do_not_produce_coordinates(self):
        walks = [
            [(i, 2 * i) for i in range(7)],
            [(i, 0.01 * (i % 2)) for i in range(7)],
            [(x / 10, y / 10) for x, y in GRID],
            [(5, 0), (3, 4), (-3, 4), (-5, 0), (-3, -4), (3, -4)],
        ]
        for points in walks:
            with self.subTest(points=points):
                self.assertEqual(estimate(survey(points)), {"state": "geometry", "count": len(points)})

    def test_flat_or_noise_dominated_signals(self):
        for rows in (survey(slope=0), survey(slope=5), survey(mad=12)):
            self.assertEqual(estimate(rows), {"state": "weak", "count": len(rows)})

    def test_power_and_attenuation_are_fitted(self):
        source = (2.4, 4.7)
        for power, slope in ((-25, 15), (-42, 24), (-34, 38)):
            with self.subTest(power=power, slope=slope):
                rows = survey(source=source, power=power, slope=slope)
                self.check_location(rows, source, 0.3)

    def test_receiver_noise_and_a_blocked_station(self):
        source = (2.4, 4.7)
        rows = survey(source=source)
        for row, noise in zip(rows, (0.4, 0.7, -0.2, -0.8, 0.2, 0, 0.1, 0.5, -0.4)):
            row["rssi"] += noise
        rows[1]["rssi"] -= 18
        self.check_location(rows, source, 0.8)
        rows[1]["mad"] = 6
        self.check_location(rows, source, 0.8)

    def test_reduced_signal_precision_widens_the_competing_region(self):
        source = (2.4, 4.7)
        quiet = self.check_location(survey(source=source), source, 0.3)
        noisy = self.check_location(survey(source=source, mad=2), source, 0.3)
        self.assertGreater(noisy["radius"], quiet["radius"])

    def test_nearby_external_ap_and_unsupported_extrapolation(self):
        source = (-1.3, 2.7)
        self.check_location(survey(source=source), source, 0.4)
        self.assertEqual(estimate(survey(source=(-6, 3))), {"state": "uncertain", "count": 9})

    def test_inconsistent_levels_and_competing_solutions(self):
        rows = survey()
        for row, level in zip(rows, (-30, -80, -40, -71, -32, -81, -42, -83, -32)):
            row["rssi"] = level
        self.assertEqual(estimate(rows), {"state": "uncertain", "count": 9})
        # A sparse walk can fit more than one source near a corner.
        ambiguous = survey(FIVE, (0.5, 1))
        self.assertEqual(estimate(ambiguous), {"state": "uncertain", "count": 5})
