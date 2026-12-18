"""Read the associated Wi-Fi link's signal strength in dBm."""

import re
import shutil
import subprocess
import sys
from typing import Callable, Optional

Reader = Callable[[], Optional[int]]


def _valid_rssi(value: Optional[int]) -> Optional[int]:
    # Some drivers report 0 or -127 when no measurement is available.
    return value if value is not None and -127 < value < 0 else None


def _mac_reader(interface: Optional[str]) -> Reader:
    try:
        import CoreWLAN
        import objc
    except ImportError as exc:
        raise RuntimeError("CoreWLAN is missing. Run ./setup.sh and use .venv/bin/python.") from exc

    client = CoreWLAN.CWWiFiClient.sharedWiFiClient()

    def read() -> Optional[int]:
        try:
            with objc.autorelease_pool():
                adapter = client.interfaceWithName_(interface) if interface else client.interface()
                return _valid_rssi(adapter.rssiValue()) if adapter is not None else None
        except objc.error as exc:
            raise OSError(f"CoreWLAN read failed: {exc}") from exc

    return read


def _iw(*args: str) -> str:
    try:
        result = subprocess.run(
            ["iw", "dev", *args], capture_output=True, text=True, errors="replace", timeout=1
        )
    except subprocess.TimeoutExpired as exc:
        raise OSError("iw timed out") from exc
    return result.stdout if result.returncode == 0 else ""


def _linux_reader(interface: Optional[str]) -> Reader:
    if not shutil.which("iw"):
        raise RuntimeError("Install 'iw' to read Wi-Fi signal strength on Linux.")

    selected = interface

    def read() -> Optional[int]:
        nonlocal selected
        names = [selected] if selected else re.findall(r"^\s*Interface\s+(\S+)", _iw(), re.M)
        for name in names:
            link = _iw(name, "link")
            match = re.search(r"^\s*signal:\s*(-?\d{1,3})\s+dBm\b", link, re.M)
            if match:
                value = _valid_rssi(int(match[1]))
                if value is not None:
                    selected = name
                    return value

        # Expose the gap before auto-selecting a different link on the next poll.
        selected = interface
        return None

    return read


def create_reader(interface: Optional[str] = None) -> Reader:
    """Return a poller that yields None on disconnect or raises OSError on a read failure."""
    if sys.platform == "darwin":
        return _mac_reader(interface)
    if sys.platform.startswith("linux"):
        return _linux_reader(interface)
    raise RuntimeError("Live Wi-Fi sensing requires macOS or Linux.")
