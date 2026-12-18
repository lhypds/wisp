"""Motion inference for a single Wi-Fi RSSI stream, sampled at 5 Hz."""

from collections import deque
from dataclasses import dataclass
from statistics import quantiles, stdev
from typing import Optional

INTERVAL = 0.2
WINDOW = 10
CALIBRATION = 40
SENSITIVITIES = {"low": 1.35, "normal": 1.0, "high": 0.75}


@dataclass(frozen=True)
class Reading:
    state: str
    rssi: Optional[int]
    variation: Optional[float] = None
    threshold: Optional[float] = None


def _clip(samples):
    """Limit one extreme on each side so a single glitch cannot create a swing."""
    ordered = sorted(samples)
    return [min(ordered[-2], max(ordered[1], v)) for v in samples]


def _swing(values):
    """Return the smaller of the largest rise and fall, in dB."""
    low = high = values[0]
    rise = fall = 0
    for value in values:
        rise = max(rise, value - low)
        fall = max(fall, high - value)
        low = min(low, value)
        high = max(high, value)
    return min(rise, fall)


class MotionDetector:
    def __init__(self, sensitivity="normal"):
        self.sensitivity = sensitivity
        self.reset()

    def reset(self, *, manual=False):
        self.samples = deque(maxlen=WINDOW)
        self.noise = deque(maxlen=300)  # About a minute of background windows.
        self.pending = deque(maxlen=WINDOW)
        self.remaining = CALIBRATION
        self.manual = manual
        self.calibrated_floor = 0.0
        self.last_time = None
        self.active = False
        self.fading = 0

    def _threshold(self):
        # Account for typical bursts of interference, not just the quietest
        # readings. A manual still-room calibration sets a lasting lower bound.
        background = max(self.calibrated_floor, quantiles(self.noise)[2])
        return max(2.0, background + 1.1) * SENSITIVITIES[self.sensitivity]

    def _confirmed(self, variation, swing, threshold):
        if variation < threshold:
            return False

        # Adjacent rolling windows share nine samples. Require independent
        # evidence instead: a full rise and fall in EACH one-second half.
        samples = list(self.samples)
        half = WINDOW // 2
        if all(_swing(_clip(part)) >= 2 * threshold
               for part in (samples[:half], samples[half:])):
            return True

        # Slower motion can take two seconds per swing. Require larger changes
        # in both the current window and the one ending ten readings earlier.
        if len(self.pending) < WINDOW:
            return False
        previous_variation, previous_swing = self.pending[0]
        return previous_variation >= threshold and min(previous_swing, swing) >= 3 * threshold

    def update(self, rssi: Optional[int], now: float) -> Reading:
        """Process one dBm measurement. 'now' is monotonic time in seconds."""
        if rssi is None or (self.last_time is not None and now - self.last_time > 1):
            self.reset()
        if rssi is None:
            return Reading("disconnected", None)

        self.last_time = now
        self.samples.append(rssi)
        values = _clip(self.samples) if len(self.samples) == WINDOW else None
        variation = stdev(values) if values is not None else None
        if self.remaining:
            self.remaining -= 1
            if variation is not None:
                self.noise.append(variation)
            if not self.remaining and self.manual:
                self.calibrated_floor = quantiles(self.noise)[2]
            return Reading("calibrating", rssi, variation)

        swing = _swing(values)
        threshold = self._threshold()
        if self.active:
            weak = variation < 0.8 * threshold or swing < 1.5 * threshold
            self.fading = self.fading + 1 if weak else 0
            if self.fading >= 5:
                self.active = False
                self.fading = 0
        elif self._confirmed(variation, swing, threshold):
            self.active = True
            self.pending.clear()
        else:
            # Delay learning until the window can no longer confirm motion.
            if len(self.pending) == WINDOW:
                self.noise.append(self.pending[0][0])
            self.pending.append((variation, swing))

        return Reading("motion" if self.active else "quiet", rssi, variation, threshold)
