"""Isolated synthetic room for the built-in preview and --demo mode."""

import math
import time
from functools import lru_cache

from room import FRAMES, RoomMonitor, default_layout, zones
from survey import Survey, SCANS

POINTS = [(0.3, 0.4), (2, 0.2), (4, 0.2), (5.8, 0.4), (5.9, 2.3),
          (5.6, 3.8), (3.9, 3.9), (2.1, 3.8), (0.3, 3.6), (0.2, 2)]
ROUTE = ["A1", "B1", "C1", "C2", "B2", "A2"]


def _survey_sample(x, y, tick):
    rows = _sample("empty", tick)
    for i, (row, (a, b)) in enumerate(zip(rows, POINTS)):
        distance = max(0.75, math.hypot(x - a, y - b))
        row["rssi"] = round(-40 - 25 * math.log10(distance)) + (0, 1, 0, -1)[(tick+i) % 4]
    return rows


@lru_cache(maxsize=1)
def survey_example():
    """Use the same capture summary and solver as live surveys, without disk or radios."""
    survey = Survey(None)
    survey.targets = [row["id"] for row in _sample("empty", 0)[:4]]
    for x, y in [(0, 0), (6, 0), (6, 4), (0, 4), (3, 2), (2, 1), (4, 3), (1, 3)]:
        survey.control(dict(action="measure", x=x, y=y), 0, {})
        for tick in range(SCANS):
            rows = _survey_sample(x, y, tick)
            survey.accept({row["id"]: row["rssi"] for row in rows}, tick, tick+1)
    return dict(survey.snapshot(), demo=True, active=False, blocked=False, running=False,
                networks=[], notice=None, repeated=False)


def _sample(zone, tick):
    # Deterministic levels for testing classification. No radio propagation model.
    rows = []
    for i in range(len(POINTS)):
        key = f"02:57:15:00:00:{i:02x}"
        strength = -43 - 3 * i + round(math.sin(tick + i))
        if zone != "empty":
            seed = (ord(zone[0]) - 65) + (int(zone[1:]) - 1) * 3
            if i in (seed % 10, (seed + 3) % 10, (seed + 5) % 10):
                strength -= 9
        rows.append(dict(id=key, name=f"Wisp Lab {i+1:02}", rssi=strength,
                         channel=[1, 6, 11, 36, 48][i % 5]))
    return rows


def demo_room():
    def scan():
        tick = int(time.monotonic())
        station = room.survey.recording
        if station:
            return _survey_sample(station["x"], station["y"], len(station["scans"]))
        capture = room.capture
        zone = capture["zone"] if capture else ROUTE[(tick // 8) % len(ROUTE)]
        return _sample(zone, tick)

    room = RoomMonitor(scan, path=None, demo=True)
    room.layout = default_layout()
    room.layout["aps"] = [dict(id=row["id"], x=x, y=y, z=1.3 + (i % 3) * 0.3)
                          for i, (row, (x, y)) in enumerate(zip(_sample("empty", 0), POINTS))]
    for zone in zones(room.layout):
        room.profiles[zone] = [
            {row["id"]: row["rssi"] for row in _sample(zone, tick)} for tick in range(FRAMES)
        ]
    room.control({"action": "start"})
    return room
