"""1.1.3c speed work for the FZ-M1: the speed log (test builds only) and Performance mode while
heavy work runs."""

from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from doubletake import powerctl, speedlog, station  # noqa: E402


class SpeedLogTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="doubletake-speed-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(setattr, speedlog, "_file", None)

    def test_only_in_test_builds(self):
        with unittest.mock.patch.object(speedlog, "__version__", "1.1.3c"):
            speedlog.start(self.root)
            speedlog.note("export", 1.5, "3 photos")
        self.assertFalse((self.root / "timings.log").exists())
        with unittest.mock.patch.object(speedlog, "__version__", "1.1.3c~test2"):
            speedlog.start(self.root)
            speedlog.note("export", 1.5, "3 photos")
            with speedlog.timed("thumb made", "DSC_1.NEF"):
                pass
        lines = (self.root / "timings.log").read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("export", lines[0])
        self.assertIn("1.500 s  3 photos", lines[0])
        self.assertIn("thumb made", lines[1])

    def test_kept_small(self):
        with unittest.mock.patch.object(speedlog, "__version__", "1.1.3c~test2"), \
                unittest.mock.patch.object(speedlog, "MAX_BYTES", 2000):
            speedlog.start(self.root)
            for i in range(200):
                speedlog.note("thumb made", 0.1, f"photo {i}")
        log = (self.root / "timings.log").read_text()
        self.assertLess(len(log), 2200)
        self.assertIn("photo 199", log)
        self.assertTrue(log.splitlines()[0].startswith("20"))  # whole lines only


class BoostTests(unittest.TestCase):
    """Performance while a backup, the second copy or an export runs; the mode before, after."""

    def make(self, mode):
        self.mode = [mode]
        self.calls = []
        fake = station.Station.__new__(station.Station)
        fake._boost_lock = threading.Lock()
        fake._boost_count = 0
        fake._boost_saved = ""
        get = unittest.mock.patch.object(powerctl, "get_mode", lambda: self.mode[0])
        def set_mode(m):
            self.calls.append(m)
            self.mode[0] = m
            return True
        put = unittest.mock.patch.object(powerctl, "set_mode", set_mode)
        get.start(); put.start()
        self.addCleanup(get.stop); self.addCleanup(put.stop)
        return fake

    def test_balanced_goes_to_performance_and_back(self):
        s = self.make("balanced")
        with s._boosted():
            self.assertEqual(self.mode[0], "performance")
            with s._boosted():  # an export during a backup: one switch, not two
                pass
            self.assertEqual(self.mode[0], "performance")
        self.assertEqual(self.mode[0], "balanced")
        self.assertEqual(self.calls, ["performance", "balanced"])

    def test_power_saver_is_left_alone(self):
        s = self.make("power-saver")
        with s._boosted():
            self.assertEqual(self.mode[0], "power-saver")
        self.assertEqual(self.calls, [])

    def test_a_mode_changed_by_hand_meanwhile_stays(self):
        s = self.make("balanced")
        with s._boosted():
            self.mode[0] = "power-saver"  # chosen in Settings during the backup
        self.assertEqual(self.mode[0], "power-saver")
        self.assertEqual(self.calls, ["performance"])


if __name__ == "__main__":
    unittest.main()
