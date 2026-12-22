"""Isolated synthetic radios for the built-in survey example and --demo mode."""

import math
from functools import lru_cache

from survey import Survey, SCANS
from survey_monitor import SurveyMonitor

POINTS = [(0.3, 0.4), (2, 0.2), (4, 0.2), (5.8, 0.4), (5.9, 2.3),
          (5.6, 3.8), (3.9, 3.9), (2.1, 3.8), (0.3, 3.6), (0.2, 2)]


def _height(i):
    return 1.3 + (i % 3) * 0.3


def _networks():
    return [dict(id=f"02:57:15:00:00:{i:02x}", name=f"Wisp Lab {i+1:02}", rssi=-43 - 3 * i,
                 channel=[1, 6, 11, 36, 48][i % 5]) for i in range(len(POINTS))]


def _survey_sample(x, y, z, tick):
    rows = _networks()
    for i, (row, (a, b)) in enumerate(zip(rows, POINTS)):
        distance = max(0.75, math.dist((x, y, z), (a, b, _height(i))))
        row["rssi"] = round(-40 - 25 * math.log10(distance)) + (0, 1, 0, -1)[(tick+i) % 4]
    return rows


@lru_cache(maxsize=1)
def survey_example():
    """Use the same capture summary and solver as live surveys, without disk or radios."""
    survey = Survey(None)
    survey.targets = [row["id"] for row in _networks()[:4]]
    survey.learn(_networks())
    # Height needs the same walk repeated at clearly different levels.
    for x, y, z in [(x, y, z) for z in (0, 1, 2) for x, y in [(0, 0), (6, 0), (6, 4), (0, 4), (3, 2)]]:
        survey.control(dict(action="measure", x=x, y=y, z=z), 0, {})
        for tick in range(SCANS):
            rows = _survey_sample(x, y, z, tick)
            survey.accept({row["id"]: row["rssi"] for row in rows}, tick, tick+1)
    return dict(survey.snapshot(), demo=True, active=False, running=False,
                networks=[], notice=None, repeated=False)


def demo_survey():
    def scan():
        station = monitor.survey.recording
        if station:
            return _survey_sample(station["x"], station["y"], station["z"], len(station["scans"]))
        return _networks()

    monitor = SurveyMonitor(scan, path=None, demo=True)
    return monitor
