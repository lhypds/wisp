"""Sample the local Wi-Fi link and publish Wisp's motion estimates."""

import argparse
import random
import threading
import time
from collections import deque
from datetime import datetime

from detector import CALIBRATION, INTERVAL, SENSITIVITIES, MotionDetector, Reading
from room import RoomMonitor
from room_demo import demo_room
from scanning import scan
from webserver import make_server
from wifi import create_reader


def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    print(f"[{timestamp}] {message}", flush=True)


def format_reading(reading: Reading):
    if reading.rssi is None:
        return "Wi-Fi disconnected"
    signal = f"RSSI: {reading.rssi:4d} dBm"
    if reading.state == "calibrating":
        return f"{signal} | CALIBRATING"
    status = "MOTION DETECTED" if reading.state == "motion" else "QUIET"
    return (
        f"{signal} | Variation: {reading.variation:.2f} dB | "
        f"Threshold: {reading.threshold:.2f} dB | {status}"
    )


class Monitor:
    """Synchronize the sampler with dashboard reads and controls."""

    def __init__(self, sensitivity="normal", demo=False):
        self.detector = MotionDetector(sensitivity)
        self.demo = demo
        self.surveying = False
        self.lock = threading.Lock()
        self.history = deque(maxlen=int(62 / INTERVAL))
        self.events = deque(maxlen=5)

    def pause_for_survey(self):
        """End the stationary session before the receiver moves."""
        with self.lock:
            if self.surveying:
                return
            self.surveying = True
            if self.events and self.events[0]["end"] is None:
                self.events[0]["end"] = self.history[-1]["t"]
            self.history.clear()
            self.detector.reset()

    def record(self, rssi, now, wall_time):
        with self.lock:
            self.surveying = False
            reading = self.detector.update(rssi, now)
            stamp = round(wall_time, 3)
            sample = {
                "t": stamp, "rssi": rssi, "state": reading.state,
                "variation": round(reading.variation, 3) if reading.variation is not None else None,
                "threshold": round(reading.threshold, 3) if reading.threshold is not None else None,
            }
            self.history.append(sample)
            active = bool(self.events) and self.events[0]["end"] is None
            if reading.state == "motion" and not active:
                self.events.appendleft({"start": stamp, "end": None})
            elif reading.state != "motion" and active:
                # Don't count time spent asleep or disconnected as motion.
                self.events[0]["end"] = stamp if reading.state == "quiet" else self.history[-2]["t"]
            return reading

    def configure(self, command):
        with self.lock:
            if command.get("calibrate"):
                self.detector.reset(manual=True)
            if "sensitivity" in command:
                self.detector.sensitivity = command["sensitivity"]

    def snapshot(self):
        with self.lock:
            return {
                "demo": self.demo,
                "surveying": self.surveying,
                "sensitivity": self.detector.sensitivity,
                "remaining": self.detector.remaining * INTERVAL,
                "history": list(self.history),
                "events": [event.copy() for event in self.events],
            }


def demo_reader(monitor):
    """Generate a reproducible stream with quiet periods and short bursts."""
    rng = random.Random(17)
    index = 0

    def read():
        nonlocal index
        index += 1
        if 60 <= index % 110 < 84:
            return rng.choice([-39, -40, -41, -44, -46, -49])
        return rng.choice([-41, -41, -41, -40, -42])

    now, wall = time.monotonic(), time.time()
    for i in range(CALIBRATION + monitor.history.maxlen, 0, -1):
        monitor.record(read(), now - i * INTERVAL, wall - i * INTERVAL)
    return read


def sample_link(monitor, read, room=None):
    """Poll the stationary receiver once and return the delay until its next poll."""
    if room is None or not room.survey.active:
        try:
            rssi = read()
        except OSError as exc:
            log(f"Wi-Fi read error: {exc}")
            rssi = None
        # A survey can start during a blocking radio read. Drop that sample too.
        if room is None or not room.survey.active:
            reading = monitor.record(rssi, time.monotonic(), time.time())
            log(("DEMO | " if monitor.demo else "") + format_reading(reading))
            return INTERVAL if rssi is not None else 1
    monitor.pause_for_survey()
    return INTERVAL


def run(args):
    monitor = Monitor(args.sensitivity, args.demo)
    read = demo_reader(monitor) if args.demo else create_reader(args.interface)
    server = room = None
    if not args.no_web:
        preview = demo_room()
        room = preview if args.demo else RoomMonitor(lambda: scan(args.interface))
        server = make_server(args.port, monitor.snapshot, monitor.configure, room, preview)
        for source in {room, preview}:
            threading.Thread(target=source.run, daemon=True).start()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        log(f"Dashboard at http://127.0.0.1:{server.server_port}/")

    if args.demo:
        log("DEMO mode — using simulated RSSI")
    else:
        log(f"Calibrating — keep the area still for {CALIBRATION * INTERVAL:g} seconds")
    try:
        while True:
            start = time.monotonic()
            period = sample_link(monitor, read, room)
            time.sleep(max(0, start + period - time.monotonic()))
    finally:
        if server:
            server.shutdown()
            server.server_close()


def main():
    parser = argparse.ArgumentParser(description="Wisp Wi-Fi motion monitor")
    parser.add_argument("--port", type=int, default=8765, help="local dashboard port (default 8765)")
    parser.add_argument("--no-web", action="store_true", help="only log to the terminal")
    parser.add_argument("--sensitivity", choices=SENSITIVITIES, default="normal")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--interface", help="Wi-Fi interface name (default: automatic)")
    source.add_argument("--demo", action="store_true", help="simulate signal changes without Wi-Fi")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    try:
        run(args)
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"Wisp: {exc}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
