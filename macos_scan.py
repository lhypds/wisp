"""Optional one-shot CoreWLAN scans. Only scan() can request authorization."""

import json
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "macos"
BUILD = ROOT / ".build"
APP = BUILD / "Wisp Scanner.app"
PERMISSION = (
    "Allow Wisp Scanner in System Settings → Privacy & Security → Location Services, "
    "then start scanning again."
)


def _run(args, timeout):
    try:
        return subprocess.run(args, capture_output=True, timeout=timeout, check=True).stdout
    except subprocess.TimeoutExpired as exc:
        raise OSError(f"Wisp Scanner timed out running {Path(args[0]).name}.") from exc
    except subprocess.CalledProcessError as exc:
        raise OSError(f"Wisp Scanner could not run {Path(args[0]).name}.") from exc


def build_helper() -> Optional[Path]:
    """Build and ad hoc sign locally, or use PyObjC if developer tools are absent."""
    if sys.platform != "darwin":
        raise OSError("Wisp Scanner requires macOS.")
    swift = SOURCE / "WispScanner.swift"
    plist = SOURCE / "Info.plist"
    contents = APP / "Contents"
    binary = contents / "MacOS" / "WispScanner"
    signature = contents / "_CodeSignature" / "CodeResources"
    if binary.is_file() and signature.is_file() and signature.stat().st_mtime_ns >= max(
        swift.stat().st_mtime_ns, plist.stat().st_mtime_ns
    ):
        return APP

    # Calling the swiftc shim with no tools installed can pop up an installer.
    try:
        _run(["/usr/bin/xcode-select", "-p"], timeout=5)
    except OSError:
        return None
    binary.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(plist, contents / "Info.plist")
    _run([
        "/usr/bin/swiftc", "-target", f"{platform.machine()}-apple-macos11.0",
        "-module-cache-path", BUILD / "ModuleCache", swift, "-o", binary,
    ], timeout=120)
    _run(["/usr/bin/codesign", "--force", "--sign", "-", APP], timeout=15)
    return APP


def _pyobjc_scan(interface):
    """Use an already-authorized Python process when Swift isn't installed."""
    try:
        import CoreWLAN
    except ImportError:
        return {"error": "Run ./setup.sh to install the CoreWLAN bindings."}
    client = CoreWLAN.CWWiFiClient.sharedWiFiClient()
    adapter = client.interfaceWithName_(interface) if interface else client.interface()
    if adapter is None or not adapter.powerOn():
        return {"error": "Wi-Fi is off or the interface is unavailable."}
    networks, error = adapter.scanForNetworksWithName_error_(None, None)
    if error is not None or networks is None:
        return {"error": "CoreWLAN scan failed. Check Wi-Fi and try again."}
    rows = []
    for network in networks:
        channel = network.wlanChannel()
        rows.append({
            "id": network.bssid() or "", "name": network.ssid() or "",
            "rssi": network.rssiValue(), "channel": channel.channelNumber() if channel else 0,
        })
    return {"networks": rows}


def _decode(raw, native):
    try:
        result = json.loads(raw)
        if result.get("error") == "permission":
            raise PermissionError(PERMISSION)
        if result.get("error"):
            raise OSError(result["error"])
        rows = result["networks"]
        strongest = {}
        has_id = False
        for row in rows:
            address = row["id"].lower()
            if not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", address):
                continue
            if address in ("00:00:00:00:00:00", "02:00:00:00:00:00", "ff:ff:ff:ff:ff:ff"):
                continue
            has_id = True
            rssi = row["rssi"]
            if -127 < rssi < 0 and (address not in strongest or rssi > strongest[address]["rssi"]):
                strongest[address] = {
                    "id": address, "name": row["name"], "rssi": rssi, "channel": row["channel"]
                }
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise OSError("Wisp Scanner returned an invalid response.") from exc
    if rows and not has_id:
        if not native:
            raise PermissionError(
                "macOS hid Wi-Fi identifiers. Install Xcode Command Line Tools with "
                "'xcode-select --install', then start scanning to authorize Wisp Scanner."
            )
        raise PermissionError(PERMISSION)
    return sorted(strongest.values(), key=lambda row: -row["rssi"])


def scan(interface: Optional[str] = None) -> list[dict]:
    """Request one scan. May prompt for Location Services on first explicit use."""
    app = build_helper()
    args = [interface] if interface else []
    if app is None:
        # Bound even a blocking CoreWLAN call in the fallback.
        raw = _run([sys.executable, __file__, "--pyobjc", *args], timeout=20)
    else:
        with tempfile.TemporaryDirectory(prefix="wisp-") as folder:
            output = Path(folder) / "scan.json"
            output.touch(mode=0o600)
            _run([
                "/usr/bin/open", "-n", "-W", "--stdout", output, app, "--args", "--scan", *args,
            ], timeout=60)
            raw = output.read_bytes()
    return _decode(raw, native=app is not None)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--pyobjc"]:
        print(json.dumps(_pyobjc_scan(sys.argv[2] if len(sys.argv) > 2 else None)))
    else:
        print(build_helper() or "No developer tools available. Scans will use PyObjC.")
