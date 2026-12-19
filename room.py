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
        raise ValueError("检查地图尺寸、分区数和路由器数量。")

    receiver = room["receiver"]
    if (not isinstance(receiver, dict) or set(receiver) != {"x", "y", "z"}
            or not _number(receiver["x"], 0, room["width"])
            or not _number(receiver["y"], 0, room["depth"])
            or not _number(receiver["z"], 0, 6)):
        raise ValueError("接收端应在房间内，高度为 0 至 6 米。")

    ids = set()
    for ap in room["aps"]:
        if (not isinstance(ap, dict) or set(ap) not in ({"id"}, {"id", "x", "y", "z"})
                or not all(_number(ap[axis], -500, 500) for axis in "xyz" if axis in ap)):
            raise ValueError("接入点坐标可留空，或完整填写 x、y、z，范围为 -500 至 500 米。")
        key = ap["id"]
        if (not isinstance(key, str) or not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", key)
                or key in ids):
            raise ValueError("接入点标识无效或重复。")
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
                self.error = "无法读取本地地图文件。请先备份 .wisp-room.json，再重新设置。"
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
                raise ValueError("无效的测绘操作。")
            if self.capture:
                raise ValueError("请先完成或取消空间定位的采集。")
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
                raise ValueError("请先开始测绘。")
            elif command == {"action": "end"}:
                if survey.recording:
                    raise ValueError("请先完成或取消当前测点。")
                survey.active = False
                survey.notice = None
                self._stop()
                if survey.resume:
                    self._start()
            elif not self.running:
                raise ValueError("扫描已暂停，请先重试。")
            else:
                if command.get("action") == "measure" and (
                        not self._current(time.monotonic()) or not self._frame()):
                    raise ValueError("暂未收到所选 Wi-Fi，请等待新一轮扫描。")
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
                raise ValueError("正在测绘路由器，请先将 Mac 放回原位并结束测绘。")
            if command == {"action": "start"}:
                if not self.running:
                    self._start()
            elif command == {"action": "stop"}:
                self._stop()
            elif command == {"action": "cancel"}:
                self._reset("waiting" if self.running else "idle")
            elif not isinstance(command, dict):
                raise ValueError("无效指令")
            elif self.capture:
                raise ValueError("请先完成或取消当前采集。")
            elif command.get("action") == "layout" and set(command) <= {"action", "room", "clear"}:
                layout = command.get("room")
                ids = validate_layout(layout)
                # AP selection can take several scans. Do not invalidate the
                # form if a row disappears while its coordinates are entered.
                selected = {ap["id"] for ap in self.layout["aps"]}
                known = self.seen.keys() | selected
                if not ids <= known:
                    raise ValueError("请先扫描并选择可识别的接入点。")
                if layout != self.layout:
                    # Fingerprints use BSSIDs. Map markers and display order
                    # can change without interrupting an active estimate.
                    compatible = ids == selected and all(
                        layout[key] == self.layout[key]
                        for key in ("width", "depth", "cols", "rows", "receiver")
                    )
                    if self.profiles and not compatible and command.get("clear") is not True:
                        raise ValueError("改变布局需要重新采集。请确认清除已有指纹。")
                    self._commit(layout, self.profiles if compatible else {}, reset=not compatible)
            elif command.get("action") == "capture" and set(command) == {"action", "zone"}:
                zone = command["zone"]
                if zone not in zones(self.layout):
                    raise ValueError("分区不存在。")
                if not self.running or not self._current(now) or len(self._frame()) < self._required():
                    raise ValueError("至少需要 3 个接入点，且已选信号中至少有三分之二可用。")
                if zone != "empty" and "empty" not in self.profiles:
                    raise ValueError("请先采集空房基线。")
                self._reset("capturing")
                self.capture = dict(zone=zone, start=now + (1 if self.demo else CAPTURE_DELAY), frames=[])
            elif command.get("action") == "forget" and set(command) == {"action", "zone"}:
                zone = command["zone"]
                if not isinstance(zone, str) or zone not in self.profiles:
                    raise ValueError("没有该分区的指纹。")
                self._commit(self.layout, {k: v for k, v in self.profiles.items() if k != zone})
            else:
                raise ValueError("无效指令")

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
                        self.error = str(exc)[:300] or "扫描失败，请重试。"
            finally:
                with self.lock:
                    self.busy = False
            time.sleep(0.85 if self.demo else 1.5)
