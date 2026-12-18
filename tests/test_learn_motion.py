import math
import unittest
from unittest.mock import patch

from learn_motion import capture, evaluate, features, fit


STILL = [-40, -40, -41, -40, -39] * 4
WALK = [-40, -46, -49, -43, -39] * 4


class LearnMotionTests(unittest.TestCase):
    @patch("learn_motion.time.sleep")
    @patch("learn_motion.print")
    def test_capture_skips_transitions_and_compares_the_same_windows(self, *_):
        transition = [-65] * 20
        samples = iter([-40] * 40 + (transition + STILL * 3 + transition + WALK * 3) * 6)
        rounds, baseline = capture(lambda: next(samples))
        self.assertEqual(rounds, [[(STILL, False)] * 3 + [(WALK, True)] * 3] * 6)
        self.assertEqual(baseline, [0, 6])
        self.assertEqual(evaluate(rounds)[1:], (0, 6))

    @patch("learn_motion.print")
    def test_disconnect_invalidates_capture(self, _):
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            capture(lambda: None)

    def test_constant_and_offset_invariant_features(self):
        values = features([-45] * 20)
        self.assertTrue(values)
        self.assertTrue(all(math.isfinite(x) for x in values))
        for a, b in zip(features(WALK), features([x - 17 for x in WALK])):
            self.assertAlmostEqual(a, b)

    def test_separable_signals(self):
        predict = fit([(STILL, False), (WALK, True)] * 4)
        self.assertIs(predict([x - 15 for x in STILL]), False)
        self.assertIs(predict([x - 15 for x in WALK]), True)

    def test_last_two_rounds_are_only_used_for_scoring(self):
        # Reverse both labels in the held-out rounds. Both predictions should miss.
        rounds = [
            [([v - i for v in STILL], i >= 4), ([v - i for v in WALK], i < 4)]
            for i in range(6)
        ]
        with patch("learn_motion.fit", wraps=fit) as train:
            predict, false_positives, true_positives = evaluate(rounds)
        train.assert_called_once()
        training = [example for batch in rounds[:4] for example in batch]
        self.assertCountEqual(train.call_args.args[0], training)
        self.assertEqual((false_positives, true_positives), (2, 0))
        self.assertTrue(predict(WALK))

    def test_identical_signals_cannot_separate_contradictory_labels(self):
        rounds = [[(STILL, False), (STILL, True)] for _ in range(6)]
        _, false_positives, true_positives = evaluate(rounds)
        self.assertEqual(false_positives, true_positives)
