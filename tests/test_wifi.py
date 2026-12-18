import subprocess
import sys
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

import wifi


class LinuxReaderTests(unittest.TestCase):
    def setUp(self):
        for target, value in (
            ("wifi.sys.platform", "linux"),
            ("wifi.shutil.which", Mock(return_value="/usr/bin/iw")),
            ("wifi.subprocess.run", Mock()),
        ):
            override = patch(target, value)
            override.start()
            self.addCleanup(override.stop)
        self.run_iw = wifi.subprocess.run

    def test_discover_connected_adapter_and_cache_until_gap(self):
        listing = "phy#0\n\tInterface wlan0\n\tInterface wlp2s0\n"
        self.run_iw.side_effect = [
            subprocess.CompletedProcess([], 0, output)
            for output in (
                listing, "Not connected.", "\tsignal: -61 dBm\n",
                "signal: -60 dBm", "Not connected.", listing, "signal: -38 dBm",
            )
        ]
        read = wifi.create_reader()
        self.assertEqual([read() for _ in range(4)], [-61, -60, None, -38])
        self.assertEqual(
            [call.args[0][2:] for call in self.run_iw.call_args_list],
            [[], ["wlan0", "link"], ["wlp2s0", "link"], ["wlp2s0", "link"],
             ["wlp2s0", "link"], [], ["wlan0", "link"]],
        )

    def test_skip_bad_measurements_and_recover_after_timeout(self):
        read = wifi.create_reader("wlp1s0")
        for line in ("SSID: signal: -42 dBm", "signal: -127 dBm", "signal: 0 dBm",
                     "signal: 12 dBm", "signal: -450 dBm", "signal: -42%"):
            self.run_iw.return_value = subprocess.CompletedProcess([], 0, line)
            self.assertIsNone(read(), line)
        self.run_iw.return_value = subprocess.CompletedProcess([], 1, "signal: -51 dBm")
        self.assertIsNone(read())
        self.run_iw.side_effect = [
            subprocess.TimeoutExpired("iw", 1),
            subprocess.CompletedProcess([], 0, "signal: -51 dBm"),
        ]
        with self.assertRaises(OSError):
            read()
        self.assertEqual(read(), -51)
        self.assertEqual(self.run_iw.call_args.args[0], ["iw", "dev", "wlp1s0", "link"])
        self.assertGreater(self.run_iw.call_args.kwargs["timeout"], 0)

    def test_missing_iw(self):
        wifi.shutil.which.return_value = None
        with self.assertRaisesRegex(RuntimeError, "iw"):
            wifi.create_reader()


@patch("wifi.sys.platform", "darwin")
class MacReaderTests(unittest.TestCase):
    def setUp(self):
        core = Mock()
        self.client = core.CWWiFiClient.sharedWiFiClient.return_value
        objc = SimpleNamespace(autorelease_pool=nullcontext, error=RuntimeError)
        modules = patch.dict(sys.modules, CoreWLAN=core, objc=objc)
        modules.start()
        self.addCleanup(modules.stop)

    def test_default_adapter_and_reconnect(self):
        adapter = Mock()
        adapter.rssiValue.side_effect = [0, -46]
        self.client.interface.side_effect = [None, adapter, adapter]
        read = wifi.create_reader()
        self.assertEqual([read(), read(), read()], [None, None, -46])

    def test_named_adapter_and_transient_failure(self):
        self.client.interfaceWithName_.return_value.rssiValue.side_effect = [
            RuntimeError("unavailable"), -41,
        ]
        read = wifi.create_reader("en1")
        with self.assertRaises(OSError):
            read()
        self.assertEqual(read(), -41)
        self.client.interfaceWithName_.assert_called_with("en1")
        self.client.interface.assert_not_called()

    def test_missing_framework(self):
        with patch.dict(sys.modules, CoreWLAN=None):
            with self.assertRaisesRegex(RuntimeError, "setup.sh"):
                wifi.create_reader()
