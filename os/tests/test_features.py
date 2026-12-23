"""Bigger checks of what came with DoodleOS 2.0: each file in checks/ plays one feature through with a pretend other side
(a phone, a second computer, a helper) and prints a line per thing it looked at, then "ALL OK".
Run: python3 -m unittest tests/test_features.py      or one of them alone: python3 tests/checks/phone.py"""
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

CHECKS = Path(__file__).resolve().parent / "checks"
has = lambda m: importlib.util.find_spec(m) is not None

class FeatureTests(unittest.TestCase):
    def check(self, name):
        r = subprocess.run([sys.executable, "-u", "-W", "ignore", str(CHECKS / name)], capture_output=True, text=True, timeout=300, check=False)
        self.assertIn("ALL OK", r.stdout, "\n".join(l for l in (r.stdout + r.stderr).splitlines() if not l.startswith("ok  ")))

    @unittest.skipUnless(has("cryptography"), "needs python3-cryptography")
    def test_phone_link(self):
        self.check("phone.py")

    @unittest.skipUnless(has("cryptography"), "needs python3-cryptography")
    def test_sync_between_computers(self):
        self.check("sync.py")

    @unittest.skipUnless(has("cryptography") and has("websockets"), "needs python3-cryptography and python3-websockets")
    def test_remote_help(self):
        self.check("help_.py")

    @unittest.skipUnless(has("cryptography") and has("websockets"), "needs python3-cryptography and python3-websockets")
    def test_cloud_passthrough(self):
        self.check("cloud_passthrough.py")

    def test_gaming(self):
        self.check("gaming.py")

if __name__ == "__main__":
    unittest.main()
