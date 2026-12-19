"""Multi-position receiver survey. Independent of fixed-receiver room profiles."""

import json
import math
import re
from statistics import median

from storage import write_private
from survey_fit import estimate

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
        raise ValueError(f"请选择 1 至 {MAX_TARGETS} 个不同的 Wi-Fi 标识。")


def check_location(x, y, points):
    if not all(type(v) in (float, int) and -500 <= v <= 500 for v in (x, y)):
        raise ValueError("请按米填写 X 和 Y，范围为 −500 到 500。")
    if len(points) >= MAX_POINTS:
        raise ValueError(f"最多保留 {MAX_POINTS} 个测点。请先移除不需要的点。")
    if any(math.hypot(x - p["x"], y - p["y"]) < MIN_SPACING for p in points):
        raise ValueError("离已有测点太近。请换个位置，建议相隔 2 米以上。")


def load(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Invalid survey")
    targets, points = data["targets"], data["points"]
    check_targets(targets)
    if not isinstance(points, list) or len(points) > MAX_POINTS:
        raise ValueError("Invalid stations")
    for i, p in enumerate(points):
        if not isinstance(p, dict) or set(p) != {"x", "y", "readings"}:
            raise ValueError("Invalid station")
        check_location(p["x"], p["y"], points[:i])
        readings = p["readings"]
        if not isinstance(readings, dict) or not readings or not set(readings) <= set(targets):
            raise ValueError("Invalid targets")
        for levels in readings.values():
            if (not isinstance(levels, list) or not MIN_READINGS <= len(levels) <= SCANS
                    or not all(type(v) is int and -127 < v < 0 for v in levels)):
                raise ValueError("Invalid levels")
    return targets, points


def fit(targets, points):
    results = []
    for key in targets:
        samples = []
        for point in points:
            values = point["readings"].get(key)
            if values:
                level = median(values)
                samples.append(dict(x=point["x"], y=point["y"], rssi=level,
                                    mad=median(abs(v - level) for v in values)))
        results.append(estimate(samples))
    return results


class Survey:
    """All calls run under the owning RoomMonitor's lock. Never save partial scans."""

    def __init__(self, path):
        self.path = path
        self.active = self.resume = False
        self.recording = None
        self.notice = self.error = None
        self.targets, self.points = [], []
        if path is not None and path.exists():
            try:
                self.targets, self.points = load(path)
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                self.error = "无法读取 .wisp-survey.json，已保护原文件。请备份并检查文件后重启。"
        self.estimates = fit(self.targets, self.points)

    def _commit(self, targets, points):
        estimates = fit(targets, points)
        if self.path is not None:
            write_private(self.path, dict(version=1, targets=targets, points=points))
        self.targets, self.points, self.estimates = targets, points, estimates

    def control(self, command, now, seen):
        if command == {"action": "cancel"}:
            self.recording = None
            self.notice = "已取消本次采集，之前的测点已保留。"
            return
        if self.recording:
            raise ValueError("请先等待当前测点完成，或取消本次采集。")
        action = command.get("action")
        if action == "targets" and set(command) == {"action", "ids"}:
            targets = command["ids"]
            check_targets(targets)
            if self.points:
                raise ValueError("已有测点，请先清空测点再更换路由器。")
            if not set(targets) <= set(seen) | set(self.targets):
                raise ValueError("请选择本次扫描发现的 Wi-Fi。")
            self._commit(targets, [])
        elif action == "measure" and set(command) == {"action", "x", "y"}:
            if not self.targets:
                raise ValueError("请先选择至少一个固定的 Wi-Fi。")
            x, y = command["x"], command["y"]
            check_location(x, y, self.points)
            self.recording = dict(x=x, y=y, start=now, scans=[])
        elif action == "remove" and set(command) == {"action", "x", "y"}:
            if not all(type(command[k]) in (int, float) for k in ("x", "y")):
                raise ValueError("无效的测点坐标。")
            points = [p for p in self.points if (p["x"], p["y"]) != (command["x"], command["y"])]
            if len(points) == len(self.points):
                raise ValueError("测点已经不存在。")
            self._commit(self.targets, points)
        elif (action == "clear" and set(command) == {"action", "confirm"}
              and command["confirm"] is True and self.targets):
            self._commit(self.targets, [])
        else:
            raise ValueError("无效的测绘操作。")
        self.notice = None

    def accept(self, frame, start, now):
        pending = self.recording
        if pending is None or start < pending["start"]:
            return
        if now - pending["start"] > TIMEOUT:
            self.recording = None
            self.notice = "采集超时，该点未保存。请检查所选信号后重试。"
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
            self.notice = "没有路由器达到 3 次有效读数，该点未保存。请在信号稳定处重试。"
            return
        point = dict(x=pending["x"], y=pending["y"], readings=readings)
        self._commit(self.targets, [*self.points, point])
        self.notice = f"P{len(self.points)} 已保存，{len(readings)}/{len(self.targets)} 个目标有足够读数。"

    def snapshot(self):
        recording = None
        if self.recording:
            recording = dict(x=self.recording["x"], y=self.recording["y"],
                             count=len(self.recording["scans"]), target=SCANS)
        points = [dict(x=p["x"], y=p["y"], levels=[median(p["readings"][key])
                  if key in p["readings"] else None for key in self.targets]) for p in self.points]
        return dict(active=self.active, targets=self.targets, points=points, estimates=self.estimates,
                    recording=recording, notice=self.notice, error=self.error)
