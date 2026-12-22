"""Multi-position, multi-height receiver survey of fixed routers."""

import json
import math
import re
from statistics import median

from storage import write_private
from survey_fit import estimate, estimate3d

MAX_TARGETS = 16
MAX_POINTS = 32
SCANS = 4
MIN_READINGS = 3
MIN_SPACING = 0.5
TIMEOUT = 120


def check_targets(ids):
    if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_TARGETS
            or not all(isinstance(key, str) and re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", key)
                       for key in ids) or len(set(ids)) != len(ids)):
        raise ValueError(f"Select 1 to {MAX_TARGETS} different Wi-Fi IDs.")


def check_location(x, y, z, points):
    if not all(type(v) in (float, int) and -500 <= v <= 500 for v in (x, y, z)):
        raise ValueError("Enter X, Y and Z in metres, between −500 and 500.")
    if len(points) >= MAX_POINTS:
        raise ValueError(f"Keep at most {MAX_POINTS} stations. Remove stations you no longer need first.")
    if any(math.dist((x, y, z), (p["x"], p["y"], p["z"])) < MIN_SPACING for p in points):
        raise ValueError("Too close to an existing station. Choose another spot or height, ideally at least 2 m away.")


def load(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Invalid survey")
    targets, points, names = data["targets"], data["points"], data.get("names", {})
    check_targets(targets)
    if (not isinstance(names, dict) or not set(names) <= set(targets)
            or not all(isinstance(name, str) and 0 < len(name) <= 64 for name in names.values())):
        raise ValueError("Invalid names")
    if not isinstance(points, list) or len(points) > MAX_POINTS:
        raise ValueError("Invalid stations")
    for i, p in enumerate(points):
        if not isinstance(p, dict) or set(p) not in ({"x", "y", "readings"}, {"x", "y", "z", "readings"}):
            raise ValueError("Invalid station")
        # Stations saved before heights were recorded share one level.
        p = points[i] = dict(x=p["x"], y=p["y"], z=p.get("z", 0), readings=p["readings"])
        check_location(p["x"], p["y"], p["z"], points[:i])
        readings = p["readings"]
        if not isinstance(readings, dict) or not readings or not set(readings) <= set(targets):
            raise ValueError("Invalid targets")
        for levels in readings.values():
            if (not isinstance(levels, list) or not MIN_READINGS <= len(levels) <= SCANS
                    or not all(type(v) is int and -127 < v < 0 for v in levels)):
                raise ValueError("Invalid levels")
    return targets, points, names


def fit(targets, points):
    results = []
    for key in targets:
        samples = []
        for point in points:
            values = point["readings"].get(key)
            if values:
                level = median(values)
                samples.append(dict(x=point["x"], y=point["y"], z=point["z"], rssi=level,
                                    mad=median(abs(v - level) for v in values)))
        # Without enough height variation, keep the top-view fix and leave z out.
        solid = estimate3d(samples)
        results.append(solid if solid["state"] == "located" else estimate(samples))
    return results


class Survey:
    """All calls run under the owning SurveyMonitor's lock. Never save partial scans."""

    def __init__(self, path):
        self.path = path
        self.active = False
        self.recording = None
        self.notice = self.error = None
        self.targets, self.points, self.names = [], [], {}
        if path is not None and path.exists():
            try:
                self.targets, self.points, self.names = load(path)
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                self.error = "Cannot read .wisp-survey.json. The original file was left untouched. Back it up, check it, then restart."
        self.estimates = fit(self.targets, self.points)

    def _commit(self, targets, points):
        estimates = fit(targets, points)
        if self.path is not None:
            # Keep the network name of each chosen router, and no other names.
            names = {key: self.names[key] for key in targets if key in self.names}
            write_private(self.path, dict(version=1, targets=targets, points=points, names=names))
        self.targets, self.points, self.estimates = targets, points, estimates

    def learn(self, networks):
        """Remember names from the latest scan so chosen routers stay labelled later."""
        names = {key: name for key, name in self.names.items() if key in self.targets}
        names.update((ap["id"], ap["name"][:64]) for ap in networks
                     if isinstance(ap.get("name"), str) and ap["name"])
        self.names = names

    def control(self, command, now, seen):
        if command == {"action": "cancel"}:
            self.recording = None
            self.notice = "Capture cancelled. Earlier stations were kept."
            return
        if self.recording:
            raise ValueError("Wait for the current station to finish, or cancel this capture first.")
        action = command.get("action")
        if action == "targets" and set(command) == {"action", "ids"}:
            targets = command["ids"]
            check_targets(targets)
            if self.points:
                raise ValueError("Stations already exist. Clear them before changing routers.")
            if not set(targets) <= set(seen) | set(self.targets):
                raise ValueError("Select Wi-Fi found in this scan.")
            self._commit(targets, [])
        elif action == "measure" and set(command) == {"action", "x", "y", "z"}:
            if not self.targets:
                raise ValueError("Select at least one fixed Wi-Fi first.")
            x, y, z = command["x"], command["y"], command["z"]
            check_location(x, y, z, self.points)
            self.recording = dict(x=x, y=y, z=z, start=now, scans=[])
        elif action == "remove" and set(command) == {"action", "x", "y", "z"}:
            if not all(type(command[k]) in (int, float) for k in "xyz"):
                raise ValueError("Invalid station coordinates.")
            spot = tuple(command[k] for k in "xyz")
            points = [p for p in self.points if (p["x"], p["y"], p["z"]) != spot]
            if len(points) == len(self.points):
                raise ValueError("That station no longer exists.")
            self._commit(self.targets, points)
        elif (action == "clear" and set(command) == {"action", "confirm"}
              and command["confirm"] is True and self.targets):
            self._commit(self.targets, [])
        else:
            raise ValueError("Invalid survey action.")
        self.notice = None

    def accept(self, frame, start, now):
        pending = self.recording
        if pending is None or start < pending["start"]:
            return
        if now - pending["start"] > TIMEOUT:
            self.recording = None
            self.notice = "Capture timed out and the station was not saved. Check the selected signals and retry."
            return
        if frame is None:
            return
        scans = pending["scans"]
        scans.append(frame)
        if len(scans) < SCANS:
            return
        self.recording = None
        readings = {}
        for key in self.targets:
            values = [s[key] for s in scans if key in s]
            if len(values) >= MIN_READINGS:
                readings[key] = values
        if not readings:
            self.notice = "No router reached 3 valid readings, so the station was not saved. Retry where the signal is steady."
            return
        point = dict(x=pending["x"], y=pending["y"], z=pending["z"], readings=readings)
        self._commit(self.targets, [*self.points, point])
        self.notice = f"P{len(self.points)} saved. {len(readings)}/{len(self.targets)} targets have enough readings."

    def snapshot(self):
        recording = None
        if self.recording:
            recording = dict(x=self.recording["x"], y=self.recording["y"], z=self.recording["z"],
                             count=len(self.recording["scans"]), target=SCANS)
        points = [dict(x=p["x"], y=p["y"], z=p["z"], levels=[median(p["readings"][key])
                  if key in p["readings"] else None for key in self.targets]) for p in self.points]
        return dict(active=self.active, targets=self.targets, points=points, estimates=self.estimates,
                    names=[self.names.get(key) for key in self.targets],
                    recording=recording, notice=self.notice, error=self.error)
