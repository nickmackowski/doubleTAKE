"""Saved networks for the NAS (nas.py, 1.1.3c)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from doubletake import nas  # noqa: E402


class SavedNetworkTests(unittest.TestCase):
    """1.1.3c: Visiting / Keep / Trust for a week / Trust always, and forgetting after 7 days."""

    DAY = 86400

    def nets(self, now):
        return [
            {"name": "Home", "uuid": "aaaaaaaa-1", "kind": "wifi", "device": "", "secured": True, "last_used": now - 40 * self.DAY},
            {"name": "Mike", "uuid": "bbbbbbbb-1", "kind": "wifi", "device": "", "secured": True, "last_used": now - 40 * self.DAY},
            {"name": "Hotel", "uuid": "cccccccc-1", "kind": "wifi", "device": "", "secured": True, "last_used": now - 8 * self.DAY},
            {"name": "Cafe", "uuid": "dddddddd-1", "kind": "wifi", "device": "", "secured": False, "last_used": now - 3 * self.DAY},
            {"name": "Here", "uuid": "eeeeeeee-1", "kind": "wifi", "device": "wlan0", "secured": True, "last_used": now - 30 * self.DAY},
            {"name": "Wired", "uuid": "ffffffff-1", "kind": "cable", "device": "", "secured": True, "last_used": 0},
        ]

    def test_modes_and_the_first_run(self):
        now = 1_800_000_000
        cfg = {"nas_trusted": ["Home", "Hotel"], "nas_kept": [], "nas_rules_since": 0}
        with mock.patch.object(nas.time, "time", lambda: now):
            self.assertTrue(nas.start_rules(cfg))
            self.assertFalse(nas.start_rules(cfg))  # once only
        # trusted until now: Trust always; the rest counted from the update
        self.assertEqual(cfg["nas_kept"], ["Home", "Hotel"])
        cfg["nas_kept"] = ["Home", "Mike"]  # Mike: Keep; Hotel: a week
        nets = {n["name"]: n for n in self.nets(now)}
        self.assertEqual(nas.network_mode(nets["Home"], cfg), "always")
        self.assertEqual(nas.network_mode(nets["Mike"], cfg), "keep")
        self.assertEqual(nas.network_mode(nets["Hotel"], cfg), "week")
        self.assertEqual(nas.network_mode(nets["Cafe"], cfg), "visiting")
        self.assertAlmostEqual(nas.days_left(nets["Hotel"], cfg, now), 7)  # from the update, not 8 days ago
        self.assertIsNone(nas.days_left(nets["Home"], cfg, now))
        self.assertIsNone(nas.days_left(nets["Here"], cfg, now))  # in use now

    def test_forget_after_seven_days(self):
        now = 1_800_000_000
        cfg = {"nas_trusted": ["Home", "Hotel"], "nas_kept": ["Home", "Mike"], "nas_rules_since": now - 30 * self.DAY}
        deleted = []
        with mock.patch.object(nas, "forget", lambda uuid: deleted.append(uuid) or True):
            gone = nas.forget_old(cfg, self.nets(now), now)
        self.assertEqual(gone, ["Hotel"])  # Home and Mike kept, Cafe 3 days, Here in use, cable never
        self.assertEqual(deleted, ["cccccccc-1"])
        self.assertEqual(cfg["nas_trusted"], ["Home"])

    def test_forget_checks_the_id(self):
        self.assertFalse(nas.forget("x; rm -rf /"))


if __name__ == "__main__":
    unittest.main()


class VolumeIconTests(unittest.TestCase):
    def test_icon_and_flag_in_the_share(self):
        import os, tempfile, shutil
        from doubletake import station
        root = Path(tempfile.mkdtemp(prefix="doubletake-vol-"))
        self.addCleanup(shutil.rmtree, root, True)
        station.volume_icon(root)
        icon = root / ".VolumeIcon.icns"
        self.assertTrue(icon.read_bytes().startswith(b"icns"))
        try:
            data = os.getxattr(root, "user.DosStream.AFP_AfpInfo:$DATA")
        except OSError:
            self.skipTest("no user xattrs here")
        self.assertEqual(len(data), 61)
        self.assertEqual(data[:4], b"AFP\x00")
        self.assertEqual(data[16 + 8:16 + 10], b"\x04\x00")
        station.volume_icon(root)  # again: nothing changes, no error
