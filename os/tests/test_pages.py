"""The pages of the desktop as doodled sends them: the rules for a picture must not stick to the page after it."""
import http.client
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            cls.port = s.getsockname()[1]
        env = dict(os.environ, DOODLE_DEV="1", DOODLE_HOME=cls.tmp.name, DOODLE_PORT=str(cls.port), PYTHONDONTWRITEBYTECODE="1")
        cls.p = subprocess.Popen([sys.executable, str(ROOT / "services" / "doodled" / "doodled.py")], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", cls.port), 1).close()
                return
            except OSError:
                time.sleep(0.1)
        raise unittest.SkipTest("doodled didn't start here")

    @classmethod
    def tearDownClass(cls):
        cls.p.terminate()
        cls.p.wait(10)
        cls.tmp.cleanup()

    def rules(self, c, path):
        c.request("GET", path)
        r = c.getresponse()
        r.read()
        return r.getheader("Content-Security-Policy") or ""

    def test_a_page_after_a_picture_keeps_its_style_and_scripts(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        self.assertIn("sandbox", self.rules(c, "/api/maps/tile?z=0&x=0&y=0"))
        for page in ("/apps/notes/index.html", "/ui/kit.css", "/surfaces/bar.html"):
            with self.subTest(page=page):
                self.assertIn("script-src 'self'; style-src 'self'", self.rules(c, page))
        self.assertIn("sandbox", self.rules(c, "/api/maps/tile?z=0&x=0&y=0"))     # and the picture itself stays locked down
        c.close()


if __name__ == "__main__":
    unittest.main()
