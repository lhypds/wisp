"""Approximate a fixed AP's horizontal position from a receiver walk."""

from collections import defaultdict
from math import hypot, isfinite, log10
from statistics import median


MIN_POINTS = 5


def _stations(samples):
    # Revisiting one spot must not turn it into multiple spatial constraints.
    groups = defaultdict(list)
    for row in samples:
        x, y, rssi, mad = (row[key] for key in ("x", "y", "rssi", "mad"))
        if all(map(isfinite, (x, y, rssi, mad))) and -127 < rssi < 0 and mad >= 0:
            groups[round(x, 2), round(y, 2)].append((rssi, mad))
    points = []
    for (x, y), readings in sorted(groups.items()):
        level = median(r for r, _ in readings)
        noise = max(median(m for _, m in readings), median(abs(r - level) for r, _ in readings))
        # Allow for multipath even when all scans at a station were identical.
        sigma = max(1.5, 1.4826 * noise)
        points.append((x, y, level, 1 / (sigma * sigma)))
    return points


def _geometry(points, span):
    """Reject narrow walks and circular layouts with an inversion ambiguity."""
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    positions = [((x - mx) / span, (y - my) / span) for x, y, _, _ in points]
    xx = sum(x * x for x, y in positions)
    yy = sum(y * y for x, y in positions)
    xy = sum(x * y for x, y in positions)
    det = xx * yy - xy ** 2
    if det < 0.025 * (xx + yy) ** 2:
        return False

    # Points on a circle have x² + y² = a*x + b*y + c. An AP and its
    # inversion then have proportional distances at every station, which
    # unknown transmit power makes indistinguishable.
    squared = [x * x + y * y for x, y in positions]
    xr = sum(x * r for (x, y), r in zip(positions, squared))
    yr = sum(y * r for (x, y), r in zip(positions, squared))
    a = (xr * yy - yr * xy) / det
    b = (yr * xx - xr * xy) / det
    c = sum(squared) / n
    return max(abs(r - a * x - b * y - c) for (x, y), r in zip(positions, squared)) > 0.01


def _fit(points, x, y):
    # RSSI = offset - slope * log10(distance). Fit both nuisance parameters
    # at this candidate. Limit near-field gain at sub-metre distances.
    logs = [0.5 * log10(max(0.75 ** 2, (x - px) ** 2 + (y - py) ** 2))
            for px, py, _, _ in points]
    weights = [p[3] for p in points]
    for step in range(2):
        sw = sd = sr = sdd = sdr = 0.0
        for (_, _, r, _), d, w in zip(points, logs, weights):
            sw += w
            sd += w * d
            sr += w * r
            sdd += w * d * d
            sdr += w * d * r
        slope = (sd * sr - sw * sdr) / max(1e-12, sw * sdd - sd * sd)
        # Constrain the path loss exponent to 1.3–4.5.
        slope = min(45.0, max(13.0, slope))
        offset = (sr + slope * sd) / sw
        errors = [w * (r - offset + slope * d) ** 2
                  for (_, _, r, w), d in zip(points, logs)]
        if step == 0 and max(errors) > 4:
            # One robust re-fit limits the leverage of a blocked signal.
            weights = [p[3] / (1 + err / 4) for p, err in zip(points, errors)]
        else:
            break
    return sum(min(err, 9) for err in errors), sum(err <= 6.25 for err in errors)


def _search(points, cx, cy, step):
    # Search past the edges of the walk. Refine several separate basins so
    # the best local match cannot conceal a similarly good distant solution.
    trials = {}

    def score(position):
        if position not in trials:
            trials[position] = _fit(points, *position)[0]
        return trials[position]

    for i in range(-9, 10):
        for j in range(-9, 10):
            score((cx + i * step, cy + j * step))
    for x, y, _, _ in points:
        score((x, y))
    seeds = []
    for x, y in sorted(trials, key=trials.get):
        if all(hypot(x - sx, y - sy) >= 2 * step for sx, sy in seeds):
            seeds.append((x, y))
            if len(seeds) == 5:
                break
    for x, y in seeds:
        delta = step
        for _ in range(5):
            delta /= 2
            x, y = min(((x + i * delta, y + j * delta)
                        for i in (-1, 0, 1) for j in (-1, 0, 1)), key=score)
    return trials


def estimate(samples):
    """Fit in metres. Radius describes competing fits, without probability coverage."""
    points = _stations(samples)
    result = {"count": len(points)}
    if len(points) < MIN_POINTS:
        return dict(result, state="few")

    xs, ys, levels, _ = zip(*points)
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    if span < 2 or not _geometry(points, span):
        return dict(result, state="geometry")
    center = median(levels)
    flat = sum(min(9, w * (r - center) ** 2) for _, _, r, w in points)
    if max(levels) - min(levels) < 6 or flat < len(points):
        return dict(result, state="weak")

    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    step = span / 6
    trials = _search(points, cx, cy, step)
    x, y = min(trials, key=trials.get)
    cost, inliers = _fit(points, x, y)
    # Reject poor absolute fits, weak improvement over a constant signal,
    # and extrapolations far outside the surveyed area.
    if (cost > 2 * len(points) or cost > 0.55 * flat
            or inliers < max(MIN_POINTS, 0.75 * len(points))
            or max(abs(x - cx), abs(y - cy)) > span):
        return dict(result, state="uncertain")

    # Include all comparably good trials, with padding for grid spacing.
    radius = max(hypot(x - a, y - b) for (a, b), loss in trials.items() if loss <= cost + 2.5)
    if radius > span / 2:
        return dict(result, state="uncertain")
    return dict(result, state="located", x=round(x, 2), y=round(y, 2),
                radius=round(max(0.5, radius + step / 2), 2))
