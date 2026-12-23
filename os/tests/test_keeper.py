#!/usr/bin/env python3
"""Restore points and older versions (services/keeper): which ones stay, and settings that go back."""
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

l = importlib.machinery.SourceFileLoader("keeper", str(Path(__file__).resolve().parents[1] / "services/keeper/doodle-keeper"))
sys.dont_write_bytecode = True
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keeper", l))
l.exec_module(k)
H, D = 3600, 86400

class Keeper(unittest.TestCase):
    def test_keep(self):
        now, times = 2_000_000_000, []
        for h in range(100 * 24):                                # a hundred days, hour by hour, as the timer does it
            times = sorted(k.keep(times + [now + h * H], now + h * H, 14, 9))
        end = now + 2399 * H
        age = [(end - t) / D for t in times]
        self.assertEqual(sum(a < 1 for a in age), 24)
        self.assertTrue(14 <= sum(1 <= a <= 15 for a in age) + 1 <= 17, age)
        self.assertTrue(4 <= sum(a > 15 for a in age) <= 8, age)
        self.assertLess(len(times), 52)
        self.assertGreater(max(age), 45)

    def test_clock_goes_back(self):
        self.assertEqual(k.keep([5000, 9000], 6000, 7), {5000, 9000})

    @unittest.skipIf(sys.platform == "darwin", "needs GNU cp")
    def test_settings_back(self):
        d = Path(tempfile.mkdtemp())
        old, home = d / "old", d / "home"
        def w(p, t):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(t)
        w(old / ".config/gtk-3.0/settings.ini", "old")
        w(home / ".config/gtk-3.0/settings.ini", "new")
        w(home / ".config/new-app/x", "came later")
        w(old / ".config/chromium/History", "old")
        w(home / ".config/chromium/History", "new")
        w(old / ".config/doodle/settings.json", "old")
        w(home / ".config/doodle/settings.json", "new")
        w(home / ".config/doodle/pairing.json", "new")
        w(home / "Documents/letter.txt", "new")
        w(old / "Documents/letter.txt", "old")
        w(d / "elsewhere/flatpak/x", "theirs")
        (home / ".local").mkdir()
        os.symlink(d / "elsewhere", home / ".local/share")       # a way out of the home folder: root mustn't follow it
        w(old / ".local/share/flatpak/y", "old")
        k.settings_back(old, home, os.getuid(), os.getgid())
        r = lambda p: (home / p).read_text()
        self.assertEqual(r(".config/gtk-3.0/settings.ini"), "old")
        self.assertEqual(r(".config/doodle/settings.json"), "old")
        self.assertFalse((home / ".config/new-app").exists())
        for p in (".config/chromium/History", ".config/doodle/pairing.json", "Documents/letter.txt"):
            self.assertEqual(r(p), "new")
        self.assertEqual((d / "elsewhere/flatpak/x").read_text(), "theirs")
        self.assertFalse((d / "elsewhere/flatpak/y").exists())
        self.assertFalse(list(home.rglob("*.doodle-old")))
        shutil.rmtree(d)

if __name__ == "__main__":
    unittest.main()
