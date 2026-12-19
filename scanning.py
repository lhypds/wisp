"""Obtain complete Wi-Fi scans separately from the fast associated-link reader."""

import re
import subprocess
import sys


def parse_scan(output):
    """Parse the relevant parts of an iw scan, one row per BSSID."""
    rows = {}
    for entry in re.split(r"^BSS ", output, flags=re.M)[1:]:
        address = re.match(r"((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})[ (]", entry)
        signal = re.search(r"^\s*signal:\s+(-\d+(?:\.\d+)?) dBm", entry, re.M)
        if not (address and signal):
            continue
        value = float(signal[1])
        if not -127 < value < 0:
            continue
        rssi = round(value)
        if rssi in (-127, 0):
            continue
        name = re.search(r"^\s*SSID: ([^\r\n]*)", entry, re.M)
        channel = re.search(r"^\s*(?:\* primary channel:|DS Parameter set: channel) (\d{1,3})\b", entry, re.M)
        key = address[1].lower()
        if key in rows and rows[key]["rssi"] >= rssi:
            continue
        rows[key] = dict(id=key, name=name[1] if name else "", rssi=rssi,
                         channel=int(channel[1]) if channel else 0)
    return sorted(rows.values(), key=lambda ap: -ap["rssi"])


def scan(interface=None):
    if sys.platform == "darwin":
        from macos_scan import scan as native_scan
        return native_scan(interface)
    if not sys.platform.startswith("linux"):
        raise OSError("Wi-Fi scans require macOS or Linux.")
    if not interface:
        devices = subprocess.run(["iw", "dev"], text=True, capture_output=True, timeout=3)
        adapters = re.findall(r"^\s*Interface\s+(\S+)", devices.stdout, re.M)
        if not adapters:
            raise OSError("No Wi-Fi adapter found.")
        interface = adapters[0]
    result = subprocess.run(["iw", "dev", interface, "scan"], capture_output=True,
                            text=True, errors="replace", timeout=12)
    if result.returncode:
        if "permitted" in result.stderr or "denied" in result.stderr:
            raise PermissionError("Linux requires permission for iw scan on this interface.")
        raise OSError("Wi-Fi scan failed. Check the selected adapter and retry.")
    return parse_scan(result.stdout)
