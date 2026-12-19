import unittest

from fingerprint import FingerprintTracker, calibration_issue


def scan(*levels):
    return dict(zip("abcde", levels))


EMPTY = scan(-43, -52, -58, -62)
A1 = scan(-53, -54, -58, -60)
B1 = scan(-44, -63, -56, -64)
L12 = scan(-42, -55, -69, -60)


def train(center):
    return [{ap: value + offset for ap, value in center.items()}
            for offset in (-1, 0, 0, 0, 1, 0)]


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        self.profiles = {zone: train(center) for zone, center in
                         [("empty", EMPTY), ("A1", A1), ("B1", B1), ("L12", L12)]}
        self.tracker = FingerprintTracker()

    def check(self, frame, now, state, zone=None):
        result = self.tracker.update(self.profiles, frame, now)
        self.assertEqual(result["state"], state)
        self.assertEqual(result["zone"], zone)
        if zone is None:
            self.assertEqual(result["scores"], {})
        else:
            self.assertEqual(set(result["scores"]), set(self.profiles) - {"empty"})
            self.assertEqual(result["scores"][zone], 1.0)
            self.assertTrue(all(0 <= x <= 1 for x in result["scores"].values()))
        return result["support"]

    def test_requires_complete_training(self):
        self.profiles.pop("empty")
        self.check(A1, 0, "untrained")
        self.profiles = {"empty": train(EMPTY), "A1": train(A1)}
        self.check(A1, 1, "untrained")
        self.profiles["B1"] = train(B1)[:5]
        self.check(A1, 2, "untrained")

    def test_empty_and_confirmed_location(self):
        self.check(EMPTY, 0, "empty")
        self.check(A1, 2, "uncertain")
        self.assertEqual(self.check(scan(-52, -55, -58, -60), 4, "located", "A1"), 4)
        self.check(EMPTY, 6, "empty")
        self.check(A1, 8, "uncertain")

    def test_overlap_and_invalid_values(self):
        # One missing link is tolerable. A missing link in the training
        # data for even one zone must not be silently compared elsewhere.
        for frame in self.profiles["B1"][:3]:
            del frame["d"]
        self.assertEqual(self.check(A1, 0, "uncertain"), 3)
        self.assertEqual(self.check(A1, 1, "located", "A1"), 3)
        self.assertEqual(self.check(scan(-53, -54, 0, -60), 2, "insufficient"), 2)
        self.check(A1, 3, "uncertain")
        self.assertEqual(self.check(scan(-53, -54, -127), 4, "insufficient"), 2)
        self.assertEqual(self.check({}, 5, "insufficient"), 0)
        for frames in self.profiles.values():
            for frame in frames:
                frame["e"] = -67
        self.assertEqual(self.check(A1, 6, "insufficient"), 3)  # Only 3 of 5.

    def test_uncertain_matches_never_accumulate_into_a_fix(self):
        self.check(A1, 0, "uncertain")
        self.check(A1, 1, "located", "A1")
        self.check(scan(-49, -59, -57, -62), 2, "uncertain")  # Between A1 and B1.
        self.check(A1, 3, "uncertain")
        self.check(scan(-80, -81, -82, -83), 4, "uncertain")
        self.profiles["A2"] = train(scan(-52, -54, -58, -60))
        for t in range(5, 10):
            self.check(A1, t, "uncertain")

    def test_robust_center_and_per_link_noise(self):
        self.profiles["A1"][0]["a"] = -95
        for frames in self.profiles.values():
            for frame, jitter in zip(frames, (-7, 6, -6, 7, -6, 6)):
                frame["d"] += jitter
        noisy = scan(-52, -55, -58, -73)
        self.check(noisy, 0, "uncertain")
        self.check(noisy, 2, "located", "A1")

    def test_stale_or_duplicate_scans_and_reset(self):
        for t in (0, 0, 16):
            self.check(A1, t, "uncertain")
        self.check(A1, 18, "located", "A1")
        self.tracker.reset()
        self.check(A1, 20, "uncertain")
        self.profiles["B1"] = train(scan(-40, -65, -56, -64))
        self.check(A1, 22, "uncertain")

    def test_nearby_move_and_distant_jump(self):
        self.check(A1, 0, "uncertain")
        self.check(A1, 2, "located", "A1")
        self.check(B1, 4, "uncertain")
        self.check(B1, 6, "located", "B1")
        self.check(L12, 8, "uncertain")
        self.check(L12, 10, "uncertain")
        self.check(L12, 12, "located", "L12")

    def test_one_router_cannot_establish_occupancy(self):
        single = scan(-54, -52, -58, -62)
        for t in range(4):
            self.check(single, t, "uncertain")
        self.assertIsNone(calibration_issue(self.profiles, 3))
        self.profiles["A1"] = train(single)
        self.assertEqual(calibration_issue(self.profiles, 3),
                         dict(reason="similar", pair=["A1", "empty"]))
        for t in range(4, 8):
            self.check(single, t, "uncertain")

    def test_calibration_warns_on_confusable_zones_or_missing_links(self):
        self.profiles["C1"] = train(scan(-52, -54, -58, -60))
        self.assertEqual(calibration_issue(self.profiles, 3),
                         dict(reason="similar", pair=["A1", "C1"]))
        self.assertEqual(calibration_issue(self.profiles, 5),
                         dict(reason="overlap", count=4, required=5))
        self.assertEqual(self.tracker.update(self.profiles, A1, 0, required=5)["state"],
                         "insufficient")
