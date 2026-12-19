"""Local room layout, labelled RSSI captures and fresh multi-AP estimates."""

import json
import math
import re
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from fingerprint import (MIN_LINKS, MIN_SCANS as FRAMES, STALE_SECONDS as STALE,
                         FingerprintTracker, calibration_issue)
from storage import write_private
from survey import Survey

ROOM_PATH = Path(__file__).with_name(".wisp-room.json")
CAPTURE_DELAY = 8


def default_layout():
    return dict(width=6, depth=4, cols=3, rows=2, receiver=dict(x=3, y=2, z=1), aps=[])


def zones(room):
    return ["empty"] + [f"{chr(65 + x)}{y + 1}" for y in range(room["rows"])
                        for x in range(room["cols"])]


def _number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def validate_layout(room):
    if (not isinstance(room, dict) or set(room) != {"width", "depth", "cols", "rows", "receiver", "aps"}
            or not all(_number(room[k], 1, 100) for k in ("width", "depth"))
            or not all(type(room[k]) is int and 1 <= room[k] <= 12 for k in ("cols", "rows"))
            or room["cols"] * room["rows"] < 2 or not isinstance(room["aps"], list)
            or len(room["aps"]) > 32):
        raise ValueError("Check the map size, zone count and number of routers.")

    receiver = room["receiver"]
    if (not isinstance(receiver, dict) or set(receiver) != {"x", "y", "z"}
            or not _number(receiver["x"], 0, room["width"])
            or not _number(receiver["y"], 0, room["depth"])
            or not _number(receiver["z"], 0, 6)):
        raise ValueError("The receiver must be inside the room, 0 to 6 m above the floor.")

    ids = set()
    for ap in room["aps"]:
        if (not isinstance(ap, dict) or set(ap) not in ({"id"}, {"id", "x", "y", "z"})
                or not all(_number(ap[axis], -500, 500) for axis in "xyz" if axis in ap)):
            raise ValueError("Leave access point coordinates empty, or fill in all of x, y and z between -500 and 500 m.")
        key = ap["id"]
        if (not isinstance(key, str) or not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", key)
                or key in ids):
            raise ValueError("Invalid or duplicate access point ID.")
        ids.add(key)
    return ids


def load_room(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Invalid file")
    room, profiles = data["room"], data["profiles"]
    ids = validate_layout(room)
    if not isinstance(profiles, dict) or not set(profiles).issubset(zones(room)):
        raise ValueError("Invalid zones")
    for frames in profiles.values():
        if not isinstance(frames, list) or len(frames) != FRAMES:
            raise ValueError("Invalid capture")
        for frame in frames:
            if (not isinstance(frame, dict) or len(frame) < MIN_LINKS or not set(frame) <= ids
                    or not all(type(v) is int and -127 < v < 0 for v in frame.values())):
                raise ValueError("Invalid frame")
    return room, profiles


def save_room(path, room, profiles):
    """Commit the entire layout and fingerprints together, with user-only access."""
    write_private(path, dict(version=1, room=room, profiles=profiles))


def no_fix(state):
    return dict(state=state, zone=None, scores={}, support=0)


class RoomMonitor:
    """Serialize scans on a worker. HTTP and the 5 Hz detector never wait for a scan."""

    def __init__(self, scanner, path=ROOM_PATH, *, demo=False):
        self.scanner = scanner
        self.path = path
        self.survey = Survey(path.with_name(".wisp-survey.json") if path is not None else None)
        self.demo = demo
        self.lock = threading.RLock()
        self.ready = threading.Event()
        self.running = False
        self.busy = False
        self.repeated = False
        self.generation = 0
        self.error = None
        self.networks = []
        self.seen = {}
        self.recent = deque(maxlen=10)
        self.last = self.period = self.duration = None
        self.capture = None
        self.tracker = FingerprintTracker()
        self.fix = no_fix("idle")
        self.layout, self.profiles = default_layout(), {}
        if path is not None and path.exists():
            try:
                self.layout, self.profiles = load_room(path)
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                self.error = "Cannot read the local map file. Back up .wisp-room.json, then set up the room again."
        self.issue = calibration_issue(self.profiles, self._required())

    def _reset(self, state):
        self.generation += 1
        self.repeated = False
        self.capture = None
        self.tracker.reset()
        self.fix = no_fix(state)

    def _commit(self, layout, profiles, *, reset=True):
        if self.path is not None:
            save_room(self.path, layout, profiles)
        self.layout, self.profiles = layout, profiles
        self.issue = calibration_issue(profiles, self._required())
        if reset:
            self._reset("waiting" if self.running else "idle")

    def _current(self, now):
        return self.last is not None and now - self.last <= STALE

    def _frame(self, networks=None):
        ids = self.survey.targets if self.survey.active else {a["id"] for a in self.layout["aps"]}
        return {a["id"]: a["rssi"] for a in (self.networks if networks is None else networks)
                if a["id"] in ids}

    def _required(self):
        return max(MIN_LINKS, math.ceil(len(self.layout["aps"]) * 2 / 3))

    def _start(self):
        self.error = None
        self.running = True
        self._reset("waiting")
        self.ready.set()

    def _stop(self):
        self.running = False
        self.ready.clear()
        self.networks = []
        self.seen.clear()
        self.recent.clear()
        self.last = self.period = self.duration = None
        self.survey.recording = None
        self._reset("idle")

    def survey_control(self, command):
        with self.lock:
            survey = self.survey
            if not isinstance(command, dict):
                raise ValueError("Invalid survey action.")
            if self.capture:
                raise ValueError("Finish or cancel the room map capture first.")
            if survey.error:
                raise ValueError(survey.error)
            if command == {"action": "start"}:
                if not survey.active:
                    survey.resume = self.running
                    survey.active = True
                    survey.notice = None
                    self._start()
                elif not self.running:
                    self._start()
                else:
                    return
            elif not survey.active:
                raise ValueError("Start the survey first.")
            elif command == {"action": "end"}:
                if survey.recording:
                    raise ValueError("Finish or cancel the current station first.")
                survey.active = False
                survey.notice = None
                self._stop()
                if survey.resume:
                    self._start()
            elif not self.running:
                raise ValueError("Scanning is paused. Retry it first.")
            else:
                if command.get("action") == "measure" and (
                        not self._current(time.monotonic()) or not self._frame()):
                    raise ValueError("The selected Wi-Fi has not been seen yet. Wait for the next scan.")
                survey.control(command, time.monotonic(), self.seen)
            # An in-flight scan might have started while the laptop was moving.
            self._reset("surveying" if survey.active else "waiting" if self.running else "idle")

    def survey_snapshot(self):
        with self.lock:
            info = self.survey.snapshot()
            current = self.survey.active and self._current(time.monotonic())
            info.update(demo=self.demo, running=self.survey.active and self.running,
                        networks=self.networks if current else [], repeated=self.repeated,
                        blocked=bool(self.capture))
            if self.survey.active and self.error:
                info["error"] = self.error
            return info

    def control(self, command):
        with self.lock:
            now = time.monotonic()
            if self.survey.active:
                raise ValueError("A router survey is in progress. Put the Mac back in place and end the survey first.")
            if command == {"action": "start"}:
                if not self.running:
                    self._start()
            elif command == {"action": "stop"}:
                self._stop()
            elif command == {"action": "cancel"}:
                self._reset("waiting" if self.running else "idle")
            elif not isinstance(command, dict):
                raise ValueError("Invalid command.")
            elif self.capture:
                raise ValueError("Finish or cancel the current capture first.")
            elif command.get("action") == "layout" and set(command) <= {"action", "room", "clear"}:
                layout = command.get("room")
                ids = validate_layout(layout)
                # AP selection can take several scans. Do not invalidate the
                # form if a row disappears while its coordinates are entered.
                selected = {ap["id"] for ap in self.layout["aps"]}
                known = self.seen.keys() | selected
                if not ids <= known:
                    raise ValueError("Scan and select identifiable access points first.")
                if layout != self.layout:
                    # Fingerprints use BSSIDs. Map markers and display order
                    # can change without interrupting an active estimate.
                    compatible = ids == selected and all(
                        layout[key] == self.layout[key]
                        for key in ("width", "depth", "cols", "rows", "receiver")
                    )
                    if self.profiles and not compatible and command.get("clear") is not True:
                        raise ValueError("Changing the layout requires new captures. Confirm to clear the existing fingerprints.")
                    self._commit(layout, self.profiles if compatible else {}, reset=not compatible)
            elif command.get("action") == "capture" and set(command) == {"action", "zone"}:
                zone = command["zone"]
                if zone not in zones(self.layout):
                    raise ValueError("That zone does not exist.")
                if not self.running or not self._current(now) or len(self._frame()) < self._required():
                    raise ValueError("At least 3 access points are needed, and at least two thirds of the selected signals must be usable.")
                if zone != "empty" and "empty" not in self.profiles:
                    raise ValueError("Capture the empty-room baseline first.")
                self._reset("capturing")
                self.capture = dict(zone=zone, start=now + (1 if self.demo else CAPTURE_DELAY), frames=[])
            elif command.get("action") == "forget" and set(command) == {"action", "zone"}:
                zone = command["zone"]
                if not isinstance(zone, str) or zone not in self.profiles:
                    raise ValueError("No fingerprint for that zone.")
                self._commit(self.layout, {k: v for k, v in self.profiles.items() if k != zone})
            else:
                raise ValueError("Invalid command.")

    def _accept(self, networks, start, now):
        # CoreWLAN sometimes returns within ~0.2 s with the same RSSIs
        # plus a few newly discovered radios. Do not let that extend the
        # age of a fix or count as a second independent observation.
        frame = self._frame(networks)
        self.repeated = False
        if not self.demo and self.survey.active and self.survey.recording and now - start < 1:
            # Fast CoreWLAN replies can carry readings from the previous station,
            # even if a different AP changed. Ignore the entire short sweep.
            if sys.platform == "darwin" or frame == self._frame():
                self.repeated = True
                self.survey.accept(None, start, now)
                return
        if not self.survey.active and not self.demo and now - start < 1 and len(frame) >= self._required():
            previous = self._frame()
            common = previous.keys() & frame.keys()
            if len(common) >= self._required() and all(frame[k] == previous[k] for k in common):
                self.repeated = True
                return
        self.period = round(now - self.last, 1) if self.last is not None else None
        self.duration = round(now - start, 1)
        self.last = now
        self.recent.append({ap["id"] for ap in networks})
        self.seen = {key: t for key, t in self.seen.items() if now - t <= 900}
        self.seen.update(dict.fromkeys(self.recent[-1], now))
        self.networks = [
            dict(ap, seen=sum(ap["id"] in scan for scan in self.recent), total=len(self.recent))
            for ap in networks
        ]
        if self.survey.active:
            self.survey.accept(frame, start, now)
            return
        if self.capture:
            if start < self.capture["start"]:
                return
            if len(frame) < self._required():
                self.fix = no_fix("insufficient")
                return
            self.fix = no_fix("capturing")
            frames = self.capture["frames"]
            frames.append(frame)
            if len(frames) == FRAMES:
                profiles = {**self.profiles, self.capture["zone"]: frames}
                self._commit(self.layout, profiles)
            return
        self.fix = self.tracker.update(self.profiles, frame, now, required=self._required())

    def snapshot(self):
        with self.lock:
            now = time.monotonic()
            current = self._current(now)
            capture = None
            if self.capture:
                capture = dict(zone=self.capture["zone"], target=FRAMES,
                               count=len(self.capture["frames"]),
                               wait=max(0, math.ceil(self.capture["start"] - now)))
            fix = self.fix if current or not self.running or self.last is None else no_fix("stale")
            return dict(demo=self.demo, room=self.layout, trained=list(self.profiles),
                        surveying=self.survey.active,
                        issue=self.issue, required=self._required(), frames=FRAMES,
                        delay=1 if self.demo else CAPTURE_DELAY,
                        capture=capture, fix=fix, error=self.error, running=self.running,
                        busy=self.busy, repeated=self.repeated,
                        networks=self.networks if current and not self.survey.active else [],
                        period=self.period, duration=self.duration,
                        age=None if self.last is None else round(now - self.last, 1))

    def run(self):
        while True:
            self.ready.wait()
            with self.lock:
                if not self.running:
                    continue
                generation = self.generation
                self.busy = True
                start = time.monotonic()
            try:
                networks = self.scanner()
                with self.lock:
                    if generation == self.generation:
                        self._accept(networks, start, time.monotonic())
            except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
                with self.lock:
                    if generation == self.generation:
                        self._stop()
                        self.error = str(exc)[:300] or "Scan failed. Please retry."
            finally:
                with self.lock:
                    self.busy = False
            time.sleep(0.85 if self.demo else 1.5)
