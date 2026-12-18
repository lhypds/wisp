"""Guided, local comparison of the detector settings on the same Wi-Fi samples."""

import argparse
import time
from collections import deque
from statistics import stdev

from detector import CALIBRATION, INTERVAL, SENSITIVITIES, MotionDetector
from wifi import create_reader


def measure(read):
    """Count active samples in still and walking intervals, excluding transitions."""
    detectors = {level: MotionDetector(level) for level in SENSITIVITIES}
    original = deque(maxlen=20)
    counts = {name: [0, 0] for name in ["original", *detectors]}
    totals = [0, 0]
    last = None
    for phase in ("calibrate", "still", "walk", "still", "walk"):
        walking = phase == "walk"
        length = CALIBRATION if phase == "calibrate" else 60
        instruction = "Walk between the computer and router" if walking else "Keep the area still"
        print(f"{instruction} for {length * INTERVAL:g} seconds.", flush=True)
        for i in range(length):
            start = time.monotonic()
            rssi = read()
            now = time.monotonic()
            if rssi is None or (last is not None and now - last > 1):
                raise RuntimeError("Wi-Fi signal interrupted. Reconnect and run the check again.")
            last = now
            original.append(rssi)
            results = {name: d.update(rssi, now) for name, d in detectors.items()}
            # Give the operator and all detectors four seconds after each cue.
            if phase != "calibrate" and i * INTERVAL >= 4:
                totals[walking] += 1
                counts["original"][walking] += stdev(original) > 4
                for name, result in results.items():
                    counts[name][walking] += result.state == "motion"
            time.sleep(max(0, start + INTERVAL - time.monotonic()))
    return counts, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", help="Wi-Fi interface name (default: automatic)")
    args = parser.parse_args()
    try:
        counts, totals = measure(create_reader(args.interface))
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"Wisp: {exc}\n")
    except KeyboardInterrupt:
        parser.exit(1, "Check cancelled.\n")
    print("\nShare of samples marked as motion during each instruction")
    print("Setting      Still    Walking")
    for name, (still, walking) in counts.items():
        print(f"{name:10} {still / totals[0]:7.1%} {walking / totals[1]:10.1%}")
    print("Look for low activity while still and high activity while walking.")


if __name__ == "__main__":
    main()
