"""Match fresh multi-link RSSI scans to the user's recorded grid cells."""

from collections import defaultdict, deque
from math import exp, sqrt
from statistics import mean, median


MIN_SCANS = 6
MIN_LINKS = 3
STALE_SECONDS = 15
MIN_MARGIN = 0.85


def _valid(value):
    return isinstance(value, int) and -127 < value < 0


def _summarize(scans):
    """Per-link median and median absolute deviation for a single cell."""
    readings = defaultdict(list)
    for scan in scans:
        for ap, value in scan.items():
            if _valid(value):
                readings[ap].append(value)

    result = {}
    for ap, values in readings.items():
        if 3 * len(values) >= 2 * len(scans):
            center = median(values)
            result[ap] = (center, median(abs(v - center) for v in values))
    return result


def _shared(model):
    return set.intersection(*(set(cell) for cell in model.values()))


def _scales(model, links):
    # Use the same scale for every cell so a noisy cell cannot win just
    # because its tolerance is wider. A 2 dB floor covers quantization and
    # small environmental changes even for a perfectly flat training sample.
    return {
        ap: max(2.0, 1.4826 * median(cell[ap][1] for cell in model.values()))
        for ap in links
    }


def _distances(model, frame, scales):
    distances = {}
    for zone, cell in model.items():
        # Cap the contribution of a single bad link to the RMS distance.
        distances[zone] = sqrt(mean(
            min(4.0, abs(frame[ap] - cell[ap][0]) / scales[ap]) ** 2
            for ap in scales
        ))
    return distances


def _corroborated(model, frame, scales, winner):
    # A power change on just one router should never establish occupancy.
    return sum(
        abs(frame[ap] - model["empty"][ap][0]) >= scale
        and abs(frame[ap] - model[winner][ap][0]) < abs(frame[ap] - model["empty"][ap][0])
        for ap, scale in scales.items()
    ) >= 2


def calibration_issue(profiles, required):
    """Flag an indistinguishable pair even at its training medians, not an accuracy score."""
    if "empty" not in profiles or len(profiles) < 2:
        return None
    model = {zone: _summarize(scans) for zone, scans in profiles.items()}
    links = _shared(model)
    if len(links) < required:
        return dict(reason="overlap", count=len(links), required=required)
    scales = _scales(model, links)
    for zone in model:
        if zone == "empty":
            continue
        center = {ap: model[zone][ap][0] for ap in links}
        if not _corroborated(model, center, scales, zone):
            return dict(reason="similar", pair=[zone, "empty"])
        for other, distance in _distances(model, center, scales).items():
            if other != zone and distance < MIN_MARGIN:
                return dict(reason="similar", pair=[zone, other])
    return None


def _neighbors(a, b):
    return abs(ord(a[0]) - ord(b[0])) <= 1 and abs(int(a[1:]) - int(b[1:])) <= 1


def _result(state, support=0, zone=None, scores=None):
    return {"state": state, "zone": zone, "scores": scores or {}, "support": support}


class FingerprintTracker:
    """One update per fresh scan. Scores measure relative similarity."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.model = None
        self.last_time = None
        self.last_zone = None
        self.last_fix = None
        self.candidate = None
        self.history = deque(maxlen=3)

    def update(self, profiles, frame, now, required=MIN_LINKS):
        if ("empty" not in profiles or len(profiles) < 3
                or any(len(scans) < MIN_SCANS for scans in profiles.values())):
            self.reset()
            return _result("untrained")
        if not frame:
            self.reset()
            return _result("insufficient")

        model = {zone: _summarize(scans) for zone, scans in profiles.items()}
        # Compare every cell on identical links. Missing signals are not
        # evidence of attenuation and must never become synthetic RSSI values.
        trained = set().union(*model.values())
        links = {ap for ap in _shared(model) if _valid(frame.get(ap))}
        support = len(links)
        if support < required or 3 * support < 2 * len(trained):
            self.reset()
            return _result("insufficient", support)

        if self.last_time is not None and (
                model != self.model or not 0 < now - self.last_time <= STALE_SECONDS):
            self.reset()
        self.model = model
        self.last_time = now
        scales = _scales(model, links)
        distances = _distances(model, frame, scales)
        winner, runner = sorted(distances, key=distances.get)[:2]
        # Both an absolute match and a margin over the next closest cell
        # (including the empty baseline) are required on every scan.
        if (distances[winner] > 2.0 or distances[runner] - distances[winner] < MIN_MARGIN
                or winner != "empty" and not _corroborated(model, frame, scales, winner)):
            self.history.clear()
            return _result("uncertain", support)
        if winner == "empty":
            self.reset()
            return _result("empty", support)

        if winner != self.candidate:
            self.candidate = winner
            self.history.clear()
        self.history.append(distances)

        # A recent fix favors staying put or moving to an adjacent cell.
        # Require one extra fresh match for a jump, never invent a path.
        distant = (self.last_zone is not None and now - self.last_fix <= STALE_SECONDS
                   and not _neighbors(self.last_zone, winner))
        if len(self.history) < (3 if distant else 2):
            return _result("uncertain", support)

        self.last_zone, self.last_fix = winner, now
        # Average evidence over the current streak before normalizing the map.
        scores = {
            zone: exp(0.5 * mean(d[winner] ** 2 - d[zone] ** 2 for d in self.history))
            for zone in model if zone != "empty"
        }
        return _result("located", support, winner, scores)
