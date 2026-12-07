"""Tests for reading the tablet's batteries, one or two."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from doubletake import station  # noqa: E402


class TabletBatteryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="doubletake-power-"))
        self.addCleanup(shutil.rmtree, self.root, True)

    def supply(self, name, **values):
        d = self.root / name
        d.mkdir()
        for key, value in values.items():
            (d / key).write_text(f"{value}\n")

    def test_two_batteries_are_taken_together(self):
        # As on the 5175: one battery full, one nearly empty, on the charger.
        self.supply("BAT0", type="Battery", status="Full", present=1, capacity=100,
                    energy_now=21090000, energy_full=21090000)
        self.supply("BAT1", type="Battery", status="Discharging", present=1, capacity=10,
                    energy_now=1864000, energy_full=18640000)
        self.supply("AC", type="Mains", online=1)
        got = station._tablet_battery(str(self.root))
        self.assertEqual((got["battery"], got["batteries"], got["on_power"]), (58, 2, True))
        self.assertEqual([(x["label"], x["level"]) for x in got["packs"]], [("Battery 1", 100), ("Battery 2", 10)])
        self.assertEqual(got["swap"], "")  # on the charger: nothing to swap

    def test_the_7212s_packs_report_no_watts_or_cycles(self):
        """Nick, 2026-11-29: the 7212's packs report charge (µAh), power 0 W and 0 cycles. The
        time left is worked out from how fast the charge moves; no '0 cycles'; each pack's serial."""
        from unittest import mock

        self.supply("BAT0", type="Battery", status="Discharging", present=1, capacity=100, charge_now=4230000,
                    charge_full=4230000, charge_full_design=4500000, current_now=0, cycle_count=0, serial_number=88)
        self.supply("BAT1", type="Battery", status="Discharging", present=1, capacity=38, charge_now=1250000,
                    charge_full=3285000, charge_full_design=4500000, current_now=0, cycle_count=0, serial_number=805)
        self.supply("AC", type="Mains", online=0)
        station._BATTERY_SEEN.clear()
        clock = [1000.0]
        with mock.patch.object(station.time, "monotonic", lambda: clock[0]):
            got = station._tablet_battery(str(self.root))
            self.assertIsNone(got["minutes"])  # nothing to go by yet
            self.assertEqual([(p["serial"], p["health"], p["cycles"]) for p in got["packs"]], [("88", 94, None), ("805", 73, None)])
            clock[0] += 600  # ten minutes on, a tenth of an amp-hour... 0.25 Ah gone
            (self.root / "BAT1" / "charge_now").write_text("1000000\n")
            got = station._tablet_battery(str(self.root))
        # 0.25 Ah in 10 min = 1.5 A; 5.23 Ah left -> about 209 minutes
        self.assertEqual(got["minutes"], round(5230000 / 1500000 * 60))
        station._BATTERY_SEEN.clear()

    def test_says_which_one_to_swap(self):
        self.supply("BAT0", type="Battery", status="Discharging", present=1, capacity=80,
                    energy_now=16000000, energy_full=20000000, energy_full_design=25000000)
        self.supply("BAT1", type="Battery", status="Discharging", present=1, capacity=8,
                    energy_now=1600000, energy_full=20000000, energy_full_design=25000000)
        self.supply("AC", type="Mains", online=0)
        got = station._tablet_battery(str(self.root))
        self.assertEqual((got["battery"], got["swap"]), (44, "Battery 2"))
        self.assertEqual(got["packs"][0]["health"], 80)

    def test_cycles_and_time_left(self):
        # Two packs on battery, 30 Wh left between them, drawing 10 W: three hours.
        self.supply("BAT0", type="Battery", status="Discharging", present=1, capacity=50,
                    energy_now=20000000, energy_full=40000000, power_now=6000000, cycle_count=112)
        self.supply("BAT1", type="Battery", status="Discharging", present=1, capacity=25,
                    energy_now=10000000, energy_full=40000000, power_now=4000000, cycle_count=0)
        self.supply("AC", type="Mains", online=0)
        got = station._tablet_battery(str(self.root))
        self.assertEqual([x["cycles"] for x in got["packs"]], [112, None])  # 0: the battery does not say
        self.assertEqual(got["minutes"], 180)

    def test_a_bay_left_empty_during_a_swap(self):
        self.supply("BAT0", type="Battery", status="Discharging", present=1, capacity=40,
                    charge_now=1600000, charge_full=4000000)
        self.supply("BAT1", type="Battery", status="Unknown", present=0)
        self.supply("AC", type="Mains", online=0)
        got = station._tablet_battery(str(self.root))
        self.assertEqual((got["battery"], got["batteries"], got["on_power"]), (40, 1, False))

    def test_the_keyboard_charging_the_tablet_is_not_the_charger(self):
        # The 5175 unplugged: the keyboard's battery charges the tablet's.
        self.supply("BAT0", type="Battery", status="Charging", present=1, capacity=60,
                    energy_now=12000000, energy_full=20000000)
        self.supply("BAT1", type="Battery", status="Discharging", present=1, capacity=50,
                    energy_now=9000000, energy_full=18000000)
        self.supply("AC", type="Mains", online=0)
        self.assertFalse(station._tablet_battery(str(self.root))["on_power"])
        (self.root / "AC" / "online").write_text("1\n")
        self.assertTrue(station._tablet_battery(str(self.root))["on_power"])

    def test_no_charger_entry_goes_by_the_battery(self):
        self.supply("BAT0", type="Battery", status="Charging", present=1, capacity=60)
        self.assertTrue(station._tablet_battery(str(self.root))["on_power"])

    def test_a_pen_is_not_the_tablet(self):
        self.supply("hid-pen-battery", type="Battery", scope="Device", status="Discharging", capacity=5)
        self.assertEqual(station._tablet_battery(str(self.root)), {})


if __name__ == "__main__":
    unittest.main()


class StayAwakeTests(unittest.TestCase):
    def test_holds_sleep_off_only_while_busy(self):
        from doubletake import awake

        made = []

        class Proc:
            def __init__(self):
                self.alive = True

            def poll(self):
                return None if self.alive else 0

            def terminate(self):
                self.alive = False

        def start():
            made.append(Proc())
            return made[-1]

        keeper = awake.StayAwake(start)
        keeper.hold(True)
        keeper.hold(True)  # once is enough
        self.assertEqual(len(made), 1)
        self.assertTrue(keeper.holding)
        keeper.hold(False)
        self.assertFalse(made[0].alive)
        self.assertFalse(keeper.holding)


class BatteryIdTests(unittest.TestCase):
    """1.1.3c: a pack's ID and note from Battery Drain's file, read only; the serial without it."""

    def setUp(self):
        import json, tempfile, shutil
        self.root = Path(tempfile.mkdtemp(prefix="doubletake-ids-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.ids = self.root / "battery-ids.json"
        self.product = self.root / "product_name"
        self.product.write_text("Latitude 7212 Rugged Extreme Tablet\n")
        self.ids.write_text(json.dumps({
            "format": "battery-drain battery IDs, version 1",
            "packs": [
                {"id": "CKT9AE", "note": "85E0", "manufacturer": "SMP", "model_name": "DELL 2JT7D713", "serial_number": "88"},
                {"id": "J37KXA", "note": "", "manufacturer": "SMP", "model_name": "DELL 2JT7D713", "serial_number": "88"},
                {"id": "MPR4TW", "note": "Dell OEM", "manufacturer": "SMP", "model_name": "DELL 2JT7D713", "serial_number": "805"}],
            "bays": [{"machine": "Latitude 7212 Rugged Extreme Tablet", "battery": "BAT1", "id": "J37KXA",
                      "since": "2026-12-03T18:02:51-0500"}]}))
        station._ids_cache.update(key=None, data=None)

    def tag(self, bat, serial):
        return station.battery_tag(bat, "SMP", "DELL 2JT7D713", serial, self.ids, self.product)

    def test_one_pack_with_that_serial(self):
        self.assertEqual(self.tag("BAT0", "805"), ("MPR4TW", "Dell OEM"))

    def test_twins_told_apart_by_the_bay_answer(self):
        self.assertEqual(self.tag("BAT1", "88"), ("J37KXA", ""))
        self.assertEqual(self.tag("BAT0", "88"), ("CKT9AE or J37KXA?", ""))  # no answer for this bay

    def test_not_registered_or_no_file(self):
        self.assertEqual(self.tag("BAT0", "1234"), ("", ""))
        self.ids.unlink()
        self.assertEqual(self.tag("BAT0", "805"), ("", ""))
        self.ids.write_text('{"format": "something else", "packs": []}')
        self.assertEqual(self.tag("BAT0", "805"), ("", ""))
        self.ids.write_text("half a fi")
        self.assertEqual(self.tag("BAT0", "805"), ("", ""))


class SettleTwinsTests(unittest.TestCase):
    def test_the_other_twin_by_elimination(self):
        packs = [{"tag": "CKT9AE or J37KXA?", "note": "", "choices": [("CKT9AE", "85E0"), ("J37KXA", "Dell OEM")]},
                 {"tag": "J37KXA", "note": "Dell OEM", "choices": []}]
        station.settle_twins(packs)
        self.assertEqual([(p["tag"], p["note"]) for p in packs], [("CKT9AE", "85E0"), ("J37KXA", "Dell OEM")])
        self.assertTrue(all("choices" not in p for p in packs))

    def test_one_twin_alone_stays_a_question(self):
        packs = [{"tag": "CKT9AE or J37KXA?", "note": "", "choices": [("CKT9AE", ""), ("J37KXA", "")]},
                 {"tag": "MPR4TW", "note": "", "choices": []}]
        station.settle_twins(packs)
        self.assertEqual(packs[0]["tag"], "CKT9AE or J37KXA?")
