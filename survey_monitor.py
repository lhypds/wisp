"""Scan nearby Wi-Fi on a worker while one receiver is moved through a survey."""

import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from survey import Survey

SURVEY_PATH = Path(__file__).with_name(".wisp-survey.json")
STALE = 15


class SurveyMonitor:
    """Serialize scans on a worker. HTTP and the 5 Hz detector never wait for a scan."""

    def __init__(self, scanner, path=SURVEY_PATH, *, demo=False):
        self.scanner = scanner
        self.survey = Survey(path)
        self.demo = demo
        self.lock = threading.RLock()
        self.ready = threading.Event()
        self.running = False
        self.repeated = False
        self.generation = 0
        self.error = None
        self.networks = []
        self.seen = {}
        self.recent = deque(maxlen=10)
        self.last = None

    def _reset(self):
        # Results from a scan that began before this point are discarded.
        self.generation += 1
        self.repeated = False

    def _current(self, now):
        return self.last is not None and now - self.last <= STALE

    def _frame(self, networks=None):
        ids = self.survey.targets
        return {a["id"]: a["rssi"] for a in (self.networks if networks is None else networks)
                if a["id"] in ids}

    def _start(self):
        self.error = None
        self.running = True
        self._reset()
        self.ready.set()

    def _stop(self):
        self.running = False
        self.ready.clear()
        self.networks = []
        self.seen.clear()
        self.recent.clear()
        self.last = None
        self.survey.recording = None
        self._reset()

    def control(self, command):
        with self.lock:
            survey = self.survey
            if not isinstance(command, dict):
                raise ValueError("Invalid survey action.")
            if survey.error:
                raise ValueError(survey.error)
            if command == {"action": "start"}:
                if not survey.active:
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
            elif not self.running:
                raise ValueError("Scanning is paused. Retry it first.")
            else:
                if command.get("action") == "measure" and (
                        not self._current(time.monotonic()) or not self._frame()):
                    raise ValueError("The selected Wi-Fi has not been seen yet. Wait for the next scan.")
                survey.control(command, time.monotonic(), self.seen)
            # An in-flight scan might have started while the laptop was moving.
            self._reset()

    def snapshot(self):
        with self.lock:
            info = self.survey.snapshot()
            current = self.survey.active and self._current(time.monotonic())
            info.update(demo=self.demo, running=self.survey.active and self.running,
                        networks=self.networks if current else [], repeated=self.repeated)
            if self.survey.active and self.error:
                info["error"] = self.error
            return info

    def _accept(self, networks, start, now):
        frame = self._frame(networks)
        self.repeated = False
        if not self.demo and self.survey.recording and now - start < 1:
            # Fast CoreWLAN replies can carry readings from the previous station,
            # even if a different AP changed. Ignore the entire short sweep.
            if sys.platform == "darwin" or frame == self._frame():
                self.repeated = True
                self.survey.accept(None, start, now)
                return
        self.last = now
        self.recent.append({ap["id"] for ap in networks})
        self.seen = {key: t for key, t in self.seen.items() if now - t <= 900}
        self.seen.update(dict.fromkeys(self.recent[-1], now))
        self.networks = [
            dict(ap, seen=sum(ap["id"] in scan for scan in self.recent), total=len(self.recent))
            for ap in networks
        ]
        self.survey.learn(networks)
        self.survey.accept(frame, start, now)

    def run(self):
        while True:
            self.ready.wait()
            with self.lock:
                if not self.running:
                    continue
                generation = self.generation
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
            time.sleep(0.85 if self.demo else 1.5)
