"""Test a room-specific RSSI classifier locally, without changing the running Wisp monitor."""

import argparse
import cmath
import math
import time
from collections import deque
from statistics import mean, pstdev, quantiles

from detector import CALIBRATION, INTERVAL, MotionDetector
from wifi import create_reader

WINDOW = 20  # about four seconds
TRAIN_ROUNDS = 4
TEST_ROUNDS = 2
WINDOWS_PER_PHASE = 3


def features(samples):
    """Describe fluctuations independently of the absolute signal level."""
    if len(samples) != WINDOW:
        raise ValueError(f"Expected {WINDOW} samples")
    center = mean(samples)
    values = [v - center for v in samples]
    changes = [abs(b - a) for a, b in zip(values, values[1:])]
    q1, _, q3 = quantiles(values)

    # Positive-frequency DFT, excluding DC. The Nyquist bin has no mirror.
    power = []
    for k in range(1, WINDOW // 2 + 1):
        coefficient = sum(v * cmath.exp(-2j * math.pi * k * j / WINDOW)
                          for j, v in enumerate(values))
        power.append(abs(coefficient) ** 2)
    power[-1] *= 0.5
    total = sum(power) or 1.0
    return (
        pstdev(values), q3 - q1, mean(changes), mean(d >= 3 for d in changes),
        max(power) / total, sum(power[:2]) / total,
    )


def fit(examples):
    """Fit regularized logistic regression using only the training rounds."""
    vectors = [features(samples) for samples, _ in examples]
    centers = [mean(column) for column in zip(*vectors)]
    scales = [pstdev(column) for column in zip(*vectors)]

    def normalize(vector):
        return [1.0] + [(v - c) / s if s > 1e-8 else 0.0
                        for v, c, s in zip(vector, centers, scales)]

    inputs = [normalize(v) for v in vectors]
    weights = [0.0] * len(inputs[0])

    def score(row):
        return sum(w * x for w, x in zip(weights, row))

    for _ in range(200):
        # Penalize large coefficients on this small dataset, except the intercept.
        gradient = [0.0] + [0.1 * w for w in weights[1:]]
        for row, (_, walking) in zip(inputs, examples):
            probability = (1 + math.tanh(score(row) / 2)) / 2
            for i, x in enumerate(row):
                gradient[i] += x * (probability - walking) / len(inputs)
        for i, g in enumerate(gradient):
            weights[i] -= 0.25 * g

    def predict(samples):
        return score(normalize(features(samples))) > 0

    return predict


def evaluate(rounds):
    """Hold out entire later trials, including their feature normalization."""
    if len(rounds) != TRAIN_ROUNDS + TEST_ROUNDS:
        raise ValueError("Incomplete experiment")
    predict = fit([example for trial in rounds[:TRAIN_ROUNDS] for example in trial])
    counts = [0, 0]
    for trial in rounds[TRAIN_ROUNDS:]:
        for samples, walking in trial:
            counts[walking] += predict(samples)
    return predict, counts[0], counts[1]


def readings(read):
    previous = None
    while True:
        start = time.monotonic()
        value = read()
        now = time.monotonic()
        if value is None or (previous is not None and now - previous > 2 * INTERVAL):
            raise RuntimeError("Wi-Fi sampling interrupted. Repeat the experiment with a stable link.")
        previous = now
        yield value, now
        time.sleep(max(0, start + INTERVAL - time.monotonic()))


def capture(read):
    """Compare the normal detector and the classifier at identical window endpoints."""
    stream = readings(read)
    baseline = MotionDetector()
    print("准备校准，请保持静止 8 秒。 / Stay still for 8 seconds.", flush=True)
    for _ in range(CALIBRATION):
        baseline.update(*next(stream))

    rounds = []
    baseline_counts = [0, 0]
    total = TRAIN_ROUNDS + TEST_ROUNDS
    for index in range(total):
        trial = []
        for walking in (False, True):
            cue = "在电脑和路由器之间来回走动 / Walk" if walking else "保持静止 / Stay still"
            phase = (1 + WINDOWS_PER_PHASE) * WINDOW
            samples = []
            for i in range(phase):
                if i % 5 == 0:
                    remaining = round((phase - i) * INTERVAL)
                    print(f"\r{index + 1}/{total}  {cue}  {remaining:2}s   ", end="", flush=True)
                value, now = next(stream)
                result = baseline.update(value, now)
                if i < WINDOW:  # allow four seconds to respond to the cue
                    continue
                samples.append(value)
                if len(samples) == WINDOW:
                    trial.append((samples, walking))
                    samples = []
                    if index >= TRAIN_ROUNDS:
                        baseline_counts[walking] += result.state == "motion"
            print()
        rounds.append(trial)
    return rounds, baseline_counts


def live(read, predict):
    print("实验模式 / Experimental estimates · Ctrl+C to stop", flush=True)
    samples = deque(maxlen=WINDOW)
    for i, (value, _) in enumerate(readings(read), 1):
        samples.append(value)
        if len(samples) == WINDOW and i % 5 == 0:
            print("可能在走动 / Walking" if predict(samples) else "静止 / Still", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", help="Wi-Fi interface name (default: automatic)")
    parser.add_argument("--live", action="store_true", help="continue with experimental terminal estimates")
    args = parser.parse_args()
    try:
        read = create_reader(args.interface)
        rounds, baseline = capture(read)
        predict, false_alarms, hits = evaluate(rounds)
        n = TEST_ROUNDS * WINDOWS_PER_PHASE
        print("\n留出测试 / Held-out trials   静止误报 / False alarms   走动命中 / Hits")
        for name, (fp, tp) in [("Wisp (Normal)", baseline), ("Experimental", (false_alarms, hits))]:
            print(f"{name:<24} {fp}/{n:<22} {tp}/{n}")
        print("仅供初步比较，结果取决于是否按提示行动。 / Small, cue-labelled test only.")
        if hits <= false_alarms:
            print("本次测试未能区分走动和静止。 / No separation on the test rounds.")
        if args.live:
            live(read, predict)
    except (RuntimeError, OSError) as exc:
        parser.exit(1, f"Wisp: {exc}\n")
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
