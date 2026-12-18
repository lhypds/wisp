
import subprocess
import sys
import re
import time
from datetime import datetime
import statistics
from collections import deque

INTERFACE = "wlan0"
INTERVAL = 0.2
WINDOW = 20
THRESHOLD = 4

samples = deque(maxlen=WINDOW)


def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    print(f"[{timestamp}] {message}", flush=True)


def get_rssi_linux():
    result = subprocess.run(
        ["iw", "dev", INTERFACE, "link"],
        capture_output=True,
        text=True
    )

    match = re.search(r"signal:\s*(-?\d+)", result.stdout)

    return int(match.group(1)) if match else None


def get_rssi_macos():
    rssi = _wifi_interface.rssiValue()

    # CoreWLAN reports 0 when not associated with a network.
    return rssi if rssi != 0 else None


if sys.platform == "darwin":
    import CoreWLAN

    _wifi_interface = CoreWLAN.CWWiFiClient.sharedWiFiClient().interface()
    if _wifi_interface is None:
        sys.exit("No Wi-Fi interface found")
    get_rssi = get_rssi_macos
else:
    get_rssi = get_rssi_linux


while True:
    rssi = get_rssi()

    if rssi is None:
        log("Wi-Fi disconnected")
        time.sleep(1)
        continue

    samples.append(rssi)

    if len(samples) == WINDOW:
        deviation = statistics.stdev(samples)
        detected = deviation > THRESHOLD

        status = "MOTION DETECTED" if detected else "QUIET"

        log(
            f"RSSI: {rssi:4d} dBm | "
            f"Deviation: {deviation:.2f} | "
            f"{status}"
        )

    time.sleep(INTERVAL)
