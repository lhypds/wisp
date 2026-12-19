import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import macos_scan


def network(bssid="AA:BB:CC:DD:EE:FF", rssi=-40, name="Office"):
    return {"id": bssid, "name": name, "channel": 11, "rssi": rssi}


class MacScanTests(unittest.TestCase):
    @patch("macos_scan.build_helper", return_value=macos_scan.APP)
    def test_fresh_private_output_and_interface_forwarding(self, build):
        files = []

        def launch(args, **kwargs):
            self.assertEqual(args[:4], ["/usr/bin/open", "-n", "-W", "--stdout"])
            self.assertEqual(args[5:], [build.return_value, "--args", "--scan", "en1"])
            self.assertGreater(kwargs["timeout"], 0)
            output = args[4]
            self.assertEqual(stat.S_IMODE(output.parent.stat().st_mode) & 0o077, 0)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode) & 0o077, 0)
            files.append(output)
            output.write_text(json.dumps({"networks": [network(rssi=-40 - len(files))]}))
            return subprocess.CompletedProcess(args, 0)

        with patch("macos_scan.subprocess.run", side_effect=launch):
            self.assertEqual(macos_scan.scan("en1")[0]["rssi"], -41)
            self.assertEqual(macos_scan.scan("en1")[0]["rssi"], -42)
        self.assertNotEqual(*files)
        self.assertFalse(any(path.exists() for path in files))

    def test_unique_strongest_valid_readings(self):
        raw = json.dumps({"networks": [
            network(rssi=-66), network(""), network("02:00:00:00:00:00"),
            network(rssi=-127), network(rssi=0), network(), network(rssi=-41),
            network("00:22:33:44:55:66", -54, ""),
        ]})
        self.assertEqual(macos_scan._decode(raw, native=True), [
            network("aa:bb:cc:dd:ee:ff"), network("00:22:33:44:55:66", -54, ""),
        ])
        self.assertEqual(macos_scan._decode(b'{"networks":[]}', native=True), [])

    def test_denied_or_redacted_results(self):
        redacted = json.dumps({"networks": [network(""), network("00:00:00:00:00:00")]})
        for raw in (redacted, b'{"error":"permission"}'):
            with self.assertRaisesRegex(PermissionError, "Location Services"):
                macos_scan._decode(raw, native=True)
        with self.assertRaisesRegex(PermissionError, "Xcode"):
            macos_scan._decode(redacted, native=False)

    def test_scan_failure_or_bad_response(self):
        for raw in (b"", b"{}", b'{"networks":[{}]}', b'{"error":"Wi-Fi is off"}'):
            with self.assertRaises(OSError):
                macos_scan._decode(raw, native=True)

    @patch("macos_scan.build_helper", return_value=macos_scan.APP)
    def test_timeouts_and_launch_errors(self, build):
        for error in (subprocess.TimeoutExpired("open", 60), subprocess.CalledProcessError(1, "open")):
            with patch("macos_scan.subprocess.run", side_effect=error):
                with self.assertRaises(OSError):
                    macos_scan.scan()

    @patch("macos_scan.sys.platform", "darwin")
    def test_missing_tools_use_bounded_python_fallback(self):
        outputs = [
            subprocess.CalledProcessError(2, "xcode-select"),
            subprocess.CompletedProcess([], 0, json.dumps({"networks": [network()]})),
        ]
        with tempfile.TemporaryDirectory() as folder, patch("macos_scan.APP", Path(folder)):
            with patch("macos_scan.subprocess.run", side_effect=outputs) as run:
                self.assertEqual(macos_scan.scan()[0]["id"], "aa:bb:cc:dd:ee:ff")
                self.assertEqual(run.call_args.args[0][-1], "--pyobjc")
                self.assertGreater(run.call_args.kwargs["timeout"], 0)

    def test_authorized_python_reader(self):
        core = Mock()
        link = core.CWWiFiClient.sharedWiFiClient.return_value.interface.return_value
        radio = Mock()
        radio.bssid.return_value = "00:11:22:33:44:55"
        radio.ssid.return_value = None
        radio.rssiValue.return_value = -46
        radio.wlanChannel.return_value.channelNumber.return_value = 11
        link.scanForNetworksWithName_error_.return_value = ([radio], None)
        with patch.dict(sys.modules, CoreWLAN=core):
            self.assertEqual(macos_scan._pyobjc_scan(None), {
                "networks": [network("00:11:22:33:44:55", -46, "")]
            })
            link.scanForNetworksWithName_error_.assert_called_once_with(None, None)
