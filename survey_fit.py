"""Approximate a fixed AP's position from a planar or multi-height survey."""

from collections import defaultdict
from math import hypot, isfinite, log10
from statistics import median


MIN_POINTS = 5
MIN_POINTS_3D = 8
MIN_HEIGHT_SPAN = 1.5


def _stations(samples, three_d):
    # Revisiting one spot must not turn it into multiple spatial constraints.
    groups = defaultdict(list)
    for row in samples:
        x, y, rssi, mad = (row[key] for key in ("x", "y", "rssi", "mad"))
        z = row.get("z") if three_d else 0
        if not isinstance(z, (float, int)) or not isfinite(z):
            continue
        if all(map(isfinite, (x, y, rssi, mad))) and -127 < rssi < 0 and mad >= 0:
            groups[round(x, 2), round(y, 2), round(z, 2)].append((rssi, mad))
    points = []
    for (x, y, z), readings in sorted(groups.items()):
        level = median(r for r, _ in readings)
        noise = max(median(m for _, m in readings), median(abs(r - level) for r, _ in readings))
        # Allow for multipath even when all scans at a station were identical.
        sigma = max(1.5, 1.4826 * noise)
        points.append((x, y, z, level, 1 / (sigma * sigma)))
    return points


def _geometry(points, span, height):
    """Check the station geometry independently of the incoming RSSI."""
    if height is not None and height < MIN_HEIGHT_SPAN:
        return "height"
    if span < 2:
        return "geometry"
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    positions = [((x - mx) / span, (y - my) / span) for x, y, _, _, _ in points]
    xx = sum(x * x for x, y in positions)
    yy = sum(y * y for x, y in positions)
    xy = sum(x * y for x, y in positions)
    det = xx * yy - xy ** 2
    if det < 0.025 * (xx + yy) ** 2:
        return "geometry"

    def remove_plane(values):
        xr = sum(x * r for (x, y), r in zip(positions, values))
        yr = sum(y * r for (x, y), r in zip(positions, values))
        a = (xr * yy - yr * xy) / det
        b = (yr * xx - xr * xy) / det
        c = sum(values) / n
        return [r - a * x - b * y - c for (x, y), r in zip(positions, values)]

    # Heights on a tilted plane leave two mirror solutions. Also require
    # multiple stations at different elevations to avoid relying on one scan.
    zs = [p[2] for p in points]
    mz = sum(zs) / n
    squared = [x * x + y * y + ((z - mz) / span) ** 2 for (x, y), z in zip(positions, zs)]
    residual = remove_plane(squared)
    if height is not None:
        ordered = sorted(zs)
        z_residual = remove_plane(zs)
        energy = sum(z * z for z in z_residual)
        if ordered[-2] - ordered[1] < 1 or energy < n * (0.16 * height) ** 2:
            return "height"
        slope = sum(z * r for z, r in zip(z_residual, residual)) / energy
        residual = [r - slope * z for r, z in zip(residual, z_residual)]

    # On a circle or sphere, squared radius is affine in the coordinates.
    # Two inverted source positions then give proportional distances, which
    # the unknown transmit power makes indistinguishable.
    if max(map(abs, residual)) <= 0.01:
        return "geometry"
    return None


def _fit(points, x, y, z):
    # RSSI = offset - slope * log10(distance). Fit both nuisance parameters
    # at this candidate. Limit near-field gain at sub-metre distances.
    logs = [0.5 * log10(max(0.75 ** 2, (x - px) ** 2 + (y - py) ** 2 + (z - pz) ** 2))
            for px, py, pz, _, _ in points]
    weights = [p[4] for p in points]
    for step in range(2):
        sw = sd = sr = sdd = sdr = 0.0
        for (_, _, _, r, _), d, w in zip(points, logs, weights):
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
                  for (_, _, _, r, w), d in zip(points, logs)]
        if step == 0 and max(errors) > 4:
            # One robust re-fit limits the leverage of a blocked signal.
            weights = [p[4] / (1 + err / 4) for p, err in zip(points, errors)]
        else:
            break
    return sum(min(err, 9) for err in errors), sum(err <= 6.25 for err in errors)


def _search(points, cx, cy, cz, step, z_step):
    # Search past the edges of the walk. Refine several separate basins so
    # the best local match cannot conceal a similarly good distant solution.
    trials = {}

    def score(position):
        if position not in trials:
            trials[position] = _fit(points, *position)[0]
        return trials[position]

    grid = range(-5, 6) if z_step else range(-9, 10)
    heights = range(-4, 5) if z_step else (0,)
    for i in grid:
        for j in grid:
            for k in heights:
                score((cx + i * step, cy + j * step, cz + k * z_step))
    for x, y, z, _, _ in points:
        score((x, y, z))

    seeds = []
    for x, y, z in sorted(trials, key=trials.get):
        if all(hypot((x - sx) / step, (y - sy) / step, (z - sz) / (z_step or 1)) >= 2
               for sx, sy, sz in seeds):
            seeds.append((x, y, z))
            if len(seeds) == (6 if z_step else 5):
                break
    adjacent = (-1, 0, 1)
    for x, y, z in seeds:
        delta, dz = step, z_step
        for _ in range(5):
            delta /= 2
            dz /= 2
            x, y, z = min(((x + i * delta, y + j * delta, z + k * dz)
                           for i in adjacent for j in adjacent
                           for k in (adjacent if dz else (0,))), key=score)
    return trials


def _estimate(samples, three_d):
    minimum = MIN_POINTS_3D if three_d else MIN_POINTS
    points = _stations(samples, three_d)
    result = {"count": len(points)}
    if len(points) < minimum:
        return dict(result, state="few")

    xs, ys, zs, levels, _ = zip(*points)
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    height = max(zs) - min(zs) if three_d else None
    issue = _geometry(points, span, height)
    if issue:
        return dict(result, state=issue)
    center = median(levels)
    flat = sum(min(9, w * (r - center) ** 2) for _, _, _, r, w in points)
    if max(levels) - min(levels) < 6 or flat < len(points):
        return dict(result, state="weak")

    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    cz = (min(zs) + max(zs)) / 2
    step = span / (4 if three_d else 6)
    z_step = height / 3 if three_d else 0
    trials = _search(points, cx, cy, cz, step, z_step)
    x, y, z = min(trials, key=trials.get)
    cost, inliers = _fit(points, x, y, z)
    # Reject poor absolute fits, weak improvement over a constant signal,
    # and extrapolations far outside the surveyed area.
    if (cost > 2 * len(points) or cost > 0.55 * flat
            or inliers < max(minimum, 0.75 * len(points))
            or max(abs(x - cx), abs(y - cy)) > span):
        return dict(result, state="uncertain")

    # Include all comparably good trials, with padding for grid spacing.
    nearby = [p for p, loss in trials.items() if loss <= cost + 2.5]
    radius = max(hypot(x - a, y - b) for a, b, _ in nearby)
    if radius > span / 2:
        return dict(result, state="uncertain")
    if three_d:
        vertical = max(abs(z - c) for _, _, c in nearby)
        if abs(z - cz) > 1.2 * height or vertical > height / 2:
            return dict(result, state="height")
        result.update(z=round(z, 2), vertical=round(max(0.35, vertical + z_step / 4), 2))
    return dict(result, state="located", x=round(x, 2), y=round(y, 2),
                radius=round(max(0.5, radius + step / 2), 2))


def estimate(samples):
    """Fit in metres. Radius describes competing fits, without probability coverage."""
    return _estimate(samples, False)


def estimate3d(samples):
    """Fit from labelled XYZ stations and report separate horizontal and vertical spread."""
    return _estimate(samples, True)
