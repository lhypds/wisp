import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from room import FRAMES, STALE, RoomMonitor, default_layout, load_room, validate_layout, zones
from room_demo import ROUTE, _sample, demo_room
from scanning import parse_scan


IDS = [f"02:00:00:00:00:{index:02x}" for index in range(6)]
EMPTY = (-43, -52, -58, -62, -65, -71)
A1 = (-53, -54, -58, -60, -65, -71)
B1 = (-44, -63, -56, -64, -65, -71)


def networks(levels):
    return [dict(id=key, name="Test network", rssi=rssi, channel=1)
            for key, rssi in zip(IDS, levels)]


def layout():
    # The sixth nearby network is deliberately excluded.
    points = [dict(id=key, x=i, y=0, z=1) for i, key in enumerate(IDS[:5])]
    return dict(default_layout(), aps=points)


class LayoutTests(unittest.TestCase):
    def test_bounds_and_unique_access_points(self):
        room = layout()
        self.assertEqual(validate_layout(room), set(IDS[:5]))
        self.assertEqual(zones(room), ["empty", "A1", "B1", "C1", "A2", "B2", "C2"])
        self.assertEqual(zones(dict(room, rows=12, cols=12))[-1], "L12")
        for change in (
            dict(cols=1, rows=1), dict(rows=13), dict(cols=True), dict(width=float("nan")),
            dict(depth=-1), dict(receiver=dict(x=7, y=0, z=1)), dict(unexpected=True),
            dict(aps=room["aps"] * 2), dict(aps=[dict(room["aps"][0], id="bad")]),
            dict(aps=[dict(room["aps"][0], z=501)]),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_layout(dict(room, **change))

    def test_routers_can_be_outside_the_measured_floor(self):
        room = layout()
        room["aps"][0].update(x=-12, y=30, z=-3)
        self.assertEqual(validate_layout(room), set(IDS[:5]))

    def test_ap_markers_are_optional_but_coordinates_must_be_complete(self):
        unplaced = {"id": IDS[0]}
        placed = layout()["aps"][1]
        room = dict(layout(), aps=[unplaced, placed])
        self.assertEqual(validate_layout(room), set(IDS[:2]))
        for ap in (
            {}, None, {"id": "invalid"}, dict(unplaced, x=1), dict(unplaced, x=1, y=2),
            dict(unplaced, x=None, y=None, z=None), dict(unplaced, name="unexpected"),
            dict(placed, id=IDS[0], z=float("inf")), {"id": placed["id"]},
        ):
            with self.subTest(ap=ap), self.assertRaises(ValueError):
                validate_layout(dict(room, aps=[ap, placed]))
        for receiver in ({}, {"x": 1, "y": 1}, unplaced):
            with self.subTest(receiver=receiver), self.assertRaises(ValueError):
                validate_layout(dict(room, receiver=receiver))

    def test_parse_iw_scan(self):
        output = """BSS 02:00:00:00:00:AA(on wlan0)
    signal: -61.25 dBm
    DS Parameter set: channel 6
BSS 02:00:00:00:00:bb (on wlan0)
    signal: -44.75 dBm
    SSID: Test network
    * primary channel: 36
BSS 02:00:00:00:00:cc(on wlan0)
    signal: -127.00 dBm
BSS 02:00:00:00:00:dd(on wlan0)
    SSID: signal: -33 dBm
BSS 02:00:00:00:00:ee(on wlan0)
    signal: -60.0.1 dBm
BSS 02:00:00:00:00:bb(on wlan0)
    signal: -70 dBm
"""
        self.assertEqual(parse_scan(output + output), [
            dict(id="02:00:00:00:00:bb", name="Test network", rssi=-45, channel=36),
            dict(id="02:00:00:00:00:aa", name="", rssi=-61, channel=6),
        ])

    def test_simulated_room_uses_tracker_without_touching_saved_room(self):
        with patch("room.save_room") as save:
            monitor = demo_room()
            self.assertIsNone(monitor.path)
            for index, zone in enumerate(ROUTE):
                start = index * 2
                monitor._accept(_sample(zone, start), start, start+1)
                self.assertIsNone(monitor.fix["zone"])
                monitor._accept(_sample(zone, start+1), start+1, start+2)
                self.assertEqual(monitor.fix["zone"], zone)
            monitor.control({"action": "forget", "zone": "A1"})
            save.assert_not_called()


class RoomMonitorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "room.json"
        self.now = 100
        clock = patch("room.time")
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.clock.monotonic.side_effect = lambda: self.now
        self.monitor = RoomMonitor(None, self.path)
        self.monitor.control({"action": "start"})
        self.feed(EMPTY)
        self.monitor.control({"action": "layout", "room": layout()})

    def feed(self, levels, duration=1):
        start = self.now
        self.now += duration
        self.monitor._accept(networks(levels), start, self.now)
        return self.monitor.snapshot()

    def capture(self, zone, levels):
        self.monitor.control({"action": "capture", "zone": zone})
        self.now += self.monitor.snapshot()["capture"]["wait"]
        for _ in range(FRAMES):
            self.feed(levels)
        self.assertIsNone(self.monitor.snapshot()["capture"])

    def locate(self):
        for zone, levels in (("empty", EMPTY), ("A1", A1), ("B1", B1)):
            self.capture(zone, levels)
        self.assertIsNone(self.feed(A1)["fix"]["zone"])
        self.assertEqual(self.feed(A1)["fix"]["zone"], "A1")

    def test_commit_only_selected_links_and_reload_privately(self):
        self.locate()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertNotIn("Test network", self.path.read_text())
        self.assertNotIn(IDS[-1], self.path.read_text())
        room, profiles = load_room(self.path)
        self.assertEqual(room, layout())
        self.assertEqual(profiles["A1"], [dict(zip(IDS[:5], A1))] * FRAMES)
        self.monitor = RoomMonitor(None, self.path)
        restored = self.monitor.snapshot()
        self.assertFalse(restored["running"])
        self.assertIsNone(restored["fix"]["zone"])
        self.assertEqual(restored["trained"], ["empty", "A1", "B1"])
        self.monitor.control({"action": "start"})
        self.feed(B1)
        self.assertEqual(self.feed(B1)["fix"]["zone"], "B1")

    def test_discovery_with_fewer_than_three_links_and_unplaced_training(self):
        for count in range(4):
            room = dict(layout(), aps=[{"id": key} for key in IDS[:count]])
            self.monitor.control({"action": "layout", "room": room})
            state = self.feed(EMPTY[:count])
            self.assertEqual(len(state["networks"]), count)
            self.assertEqual(state["required"], 3)
            self.assertEqual(load_room(self.path), (room, {}))
            if count < 3:
                with self.assertRaises(ValueError):
                    self.monitor.control({"action": "capture", "zone": "empty"})
        self.locate()
        self.monitor = RoomMonitor(None, self.path)
        self.assertEqual(self.monitor.snapshot()["room"], room)
        self.monitor.control({"action": "start"})
        self.feed(B1)
        self.assertEqual(self.feed(B1)["fix"]["zone"], "B1")

    def test_marker_and_order_edits_preserve_old_calibration_and_live_fix(self):
        self.locate()
        original, profiles = load_room(self.path)
        unplaced = [{"id": key} for key in IDS[:5]]
        moved = dict(original["aps"][0], x=-5, y=10, z=0)
        for aps in (list(reversed(original["aps"])), unplaced, [moved, *unplaced[1:]], original["aps"]):
            updated = dict(original, aps=aps)
            self.monitor.control({"action": "layout", "room": updated})
            self.assertEqual(load_room(self.path), (updated, profiles))
            self.assertEqual(self.monitor.snapshot()["fix"]["zone"], "A1")

    def test_invalid_file_preserved_on_load_and_failed_save_is_atomic(self):
        before = self.path.read_bytes()
        with patch("storage.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.monitor.control({"action": "layout", "room": dict(layout(), width=7)})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.monitor.snapshot()["room"], layout())
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.path.write_text("{")
        restored = RoomMonitor(None, self.path).snapshot()
        self.assertTrue(restored["error"])
        self.assertEqual(restored["room"], default_layout())
        self.assertEqual(self.path.read_text(), "{")

    def test_count_only_fresh_adequate_scans_and_cancel_replacement(self):
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "capture", "zone": "A1"})
        self.capture("empty", EMPTY)
        before = self.path.read_bytes()
        self.monitor.control({"action": "capture", "zone": "empty"})
        wait = self.monitor.snapshot()["capture"]["wait"]
        # This scan finished after the countdown but began too early.
        self.assertEqual(self.feed(A1, wait + 1)["capture"]["count"], 0)
        for missing in ([], A1[:2], A1[:3]):
            state = self.feed(missing)
            self.assertEqual(state["capture"]["count"], 0)
            self.assertEqual(state["fix"]["state"], "insufficient")
        self.assertEqual(self.feed(A1[:4])["capture"]["count"], 1)
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "forget", "zone": "empty"})
        self.monitor.control({"action": "cancel"})
        self.assertIsNone(self.monitor.snapshot()["capture"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.monitor.profiles, load_room(self.path)[1])

    def test_fast_repeats_cannot_confirm_a_zone_or_refresh_its_age(self):
        self.locate()
        self.assertIsNone(self.feed(B1)["fix"]["zone"])
        # A nearby unselected radio changes but all selected RSSIs repeat.
        state = self.feed((*B1[:5], -62), duration=0.2)
        self.assertTrue(state["repeated"])
        self.assertIsNone(state["fix"]["zone"])
        self.assertEqual(state["age"], 0.2)
        self.assertEqual(self.feed(B1, duration=4)["fix"]["zone"], "B1")
        self.now += STALE
        self.assertEqual(self.feed(B1, duration=0.2)["fix"]["state"], "stale")

    def test_fast_repeats_do_not_train_even_when_new_radios_appear(self):
        self.feed(EMPTY[:4])
        self.monitor.control({"action": "capture", "zone": "empty"})
        self.now += self.monitor.snapshot()["capture"]["wait"]
        self.assertEqual(self.feed(EMPTY, duration=0.2)["capture"]["count"], 0)
        self.assertEqual(self.feed(EMPTY, duration=4)["capture"]["count"], 1)
        self.assertEqual(self.feed(EMPTY, duration=0.2)["capture"]["count"], 1)
        self.assertEqual(self.feed(A1, duration=0.7)["capture"]["count"], 2)

    def test_stale_and_missing_scans_clear_fix_and_block_training(self):
        self.locate()
        self.now += STALE + 1
        state = self.monitor.snapshot()
        self.assertEqual(state["networks"], [])
        self.assertEqual(state["fix"]["state"], "stale")
        self.assertEqual(state["fix"]["scores"], {})
        self.assertIsNone(state["fix"]["zone"])
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "capture", "zone": "B1"})
        self.assertIsNone(self.feed(A1)["fix"]["zone"])
        self.assertEqual(self.feed(A1)["fix"]["zone"], "A1")
        self.assertEqual(self.feed(A1[:3])["fix"]["state"], "insufficient")
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "capture", "zone": "empty"})

    def test_layout_change_requires_confirmation_and_clears_estimates(self):
        self.locate()
        original = layout()
        replaced = [{"id": key} for key in IDS[1:]]
        for change in (
            dict(width=7), dict(depth=5), dict(cols=4), dict(rows=3),
            dict(receiver=dict(x=2, y=2, z=1)), dict(aps=original["aps"][:4]), dict(aps=replaced),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.monitor.control({"action": "layout", "room": dict(original, **change)})
        self.assertEqual(self.monitor.snapshot()["fix"]["zone"], "A1")
        changed = dict(original, aps=replaced)
        self.monitor.control({"action": "layout", "room": changed, "clear": True})
        state = self.monitor.snapshot()
        self.assertIsNone(state["fix"]["zone"])
        self.assertEqual(state["trained"], [])
        self.assertEqual(load_room(self.path), (changed, {}))

    def test_unknown_network_and_out_of_grid_cell_are_rejected(self):
        unknown = layout()
        unknown["aps"][0]["id"] = "02:00:00:00:00:ff"
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "layout", "room": unknown})
        self.capture("empty", EMPTY)
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "capture", "zone": "C3"})
        self.assertIsNone(self.monitor.snapshot()["capture"])
        self.assertEqual(self.monitor.snapshot()["room"], layout())

    def test_forget_invalidates_fix_and_persists(self):
        self.locate()
        self.monitor.control({"action": "forget", "zone": "A1"})
        self.assertIsNone(self.monitor.snapshot()["fix"]["zone"])
        self.assertEqual(self.feed(A1)["fix"]["state"], "untrained")
        self.assertNotIn("A1", load_room(self.path)[1])

    def test_selection_can_outlast_one_scan_but_not_a_stop(self):
        self.feed(EMPTY[:4])
        updated = layout()
        updated["aps"].append(dict(id=IDS[-1], x=-3, y=8, z=1))
        self.monitor.control({"action": "layout", "room": updated})
        self.monitor.control({"action": "layout", "room": layout()})
        self.monitor.control({"action": "stop"})
        with self.assertRaises(ValueError):
            self.monitor.control({"action": "layout", "room": updated})

    def test_recent_visibility_is_bounded_and_cleared_on_stop(self):
        for _ in range(11):
            self.feed(EMPTY[:4])
        latest = self.feed(EMPTY)["networks"]
        self.assertEqual([(a["seen"], a["total"]) for a in latest], [(10, 10)] * 4 + [(1, 10)] * 2)
        self.monitor.control({"action": "stop"})
        self.monitor.control({"action": "start"})
        self.assertEqual(self.feed(EMPTY)["networks"][0]["total"], 1)

    def test_scan_completing_after_stop_is_discarded(self):
        def in_flight():
            self.monitor.control({"action": "stop"})
            return networks(A1)

        self.monitor.scanner = in_flight
        self.clock.sleep.side_effect = StopIteration  # Run exactly one simulated scan.
        with self.assertRaises(StopIteration):
            self.monitor.run()
        state = self.monitor.snapshot()
        self.assertFalse(state["running"])
        self.assertFalse(state["busy"])
        self.assertEqual(state["networks"], [])
        self.assertIsNone(state["age"])
        self.assertEqual(state["fix"]["state"], "idle")
