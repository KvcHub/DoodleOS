"""Pick up where you left off: the right address for a window's title, never a private one, and files only from the person's own folder."""
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ["DOODLE_DEV"] = "1"
os.environ.setdefault("DOODLE_HOME", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "services/doodled"))
import apps  # noqa: E402
import phone  # noqa: E402
import phoneplus  # noqa: E402
import pickup as P  # noqa: E402
import store  # noqa: E402

def chrome(where, rows):
    p = store.HOME / where
    p.parent.mkdir(parents=True, exist_ok=True)
    p.unlink(missing_ok=True)
    c = sqlite3.connect(p)
    c.execute("create table urls(id integer primary key, url text, title text, last_visit_time integer)")
    c.executemany("insert into urls(url, title, last_visit_time) values (?,?,?)", [(u, t, int((a + 11644473600) * 1e6)) for u, t, a in rows])
    c.commit()
    c.close()

class T(unittest.TestCase):
    def setUp(self):
        phoneplus._locked = lambda: self.locked
        self.locked = False
        n = time.time()
        chrome(".config/chromium/Default/History", [("https://www.example.org/old", "Recipes", n - 900), ("https://www.example.org/new", "Recipes", n - 9), ("https://mail.example.org/", "Inbox", n - 5), ("chrome://settings", "Settings", n), ("https://a.example/ancient", "Ancient", n - 90 * 86400)])
        P._now.update(key=None, item=None, path=None, tries=0, at=0)

    def win(self, title, app="chromium", **k):
        apps._windows = [{"id": 7, "app_id": app, "title": title, "activated": True, "minimized": False, **k}]
        return P.now(True)

    def test_pages(self):
        i = self.win("Recipes - Chromium")
        self.assertEqual((i["kind"], i["url"], i["sub"], i["title"]), ("web", "https://www.example.org/new", "example.org", "Recipes"))
        self.assertEqual(self.win("(3) Inbox - Chromium")["url"], "https://mail.example.org/")
        for t in ("Recipes - Chromium (Incognito)", "Settings - Chromium", "Ancient - Chromium", "New Tab - Chromium", "Recipes"):
            self.assertIsNone(self.win(t), t)
        self.locked = True
        self.assertIsNone(self.win("Recipes - Chromium"))

    def test_written_down_later(self):
        """The browser notes the visit a few seconds after the title shows: the newer page wins once it's there."""
        first = self.win("Recipes - Chromium")
        n = time.time()
        chrome(".config/chromium/Default/History", [("https://www.example.org/new", "Recipes", n - 9), ("https://www.example.org/newest", "Recipes", n)])
        self.assertEqual(P.now(True)["url"], "https://www.example.org/newest")
        self.assertNotEqual(P.now(True)["id"], first["id"])          # so the phones hear about it again
        same = P.now(True)["id"]
        self.assertEqual(P.now(True)["id"], same)                   # and not again and again
        for _ in range(10):
            P.now(True)
        time.sleep(.02)                                              # much later, another page with the same title
        chrome(".config/chromium/Default/History", [("https://www.example.org/newest", "Recipes", n), ("https://www.example.org/again", "Recipes", n + 1)])
        self.assertEqual(P.now(True)["url"], "https://www.example.org/again")

    def test_firefox(self):
        p = store.HOME / ".mozilla/firefox/x.default/places.sqlite"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.unlink(missing_ok=True)
        c = sqlite3.connect(p)
        c.execute("pragma journal_mode=wal")
        c.execute("create table moz_places(url text, title text, last_visit_date integer)")
        c.execute("insert into moz_places values ('https://fox.example/', 'A fox', ?)", (int(time.time() * 1e6),))
        c.commit()                                                           # still open, so the row is only in the -wal file
        self.assertEqual(self.win("A fox — Mozilla Firefox", "firefox")["url"], "https://fox.example/")
        self.assertIsNone(self.win("A fox — Mozilla Firefox Private Browsing", "firefox"))
        c.close()

    def test_films(self):
        y = "https://www.youtube.com/watch?v=abc&t=5s"
        self.assertEqual(P._second(y, "Song - YouTube - Chromium", "95000000\tSong\n"), "https://www.youtube.com/watch?v=abc&t=95s")
        self.assertEqual(P._second(y, "Song - YouTube", "95000000\tOther\n3000000\tSong"), y)

    def test_files(self):
        d = store.HOME / "Documents"
        d.mkdir(exist_ok=True)
        (d / "letter to Sam.odt").write_text("x" * 50)
        (store.HOME / ".secret.txt").write_text("x")
        x = store.HOME / ".local/share/recently-used.xbel"
        x.parent.mkdir(parents=True, exist_ok=True)
        x.write_text(f'<xbel><bookmark href="file://{d}/letter%20to%20Sam.odt" modified="2026-01-02T00:00:00Z"/><bookmark href="file://{store.HOME}/.secret.txt" modified="2026-01-03T00:00:00Z"/><bookmark href="file:///etc/hosts" modified="2026-01-03T00:00:00Z"/></xbel>')
        i = self.win("letter to Sam.odt — LibreOffice Writer", "libreoffice-writer")
        self.assertEqual((i["kind"], i["title"], i["size"]), ("file", "letter to Sam.odt", 50))
        sent = []
        phone.send_files = lambda l, to: sent.append((l, to))
        X = type("X", (), {"id": "p1"})()
        P.give(X, {"id": i["id"]})
        self.assertEqual(sent, [([str((d / "letter to Sam.odt").resolve())], "p1")])
        self.assertIsNone(self.win(".secret.txt - Text Editor", "org.gnome.TextEditor"))
        self.assertIsNone(self.win("hosts - Text Editor", "org.gnome.TextEditor"))
        with self.assertRaises(ValueError):
            P.give(X, {"id": i["id"]})

    def test_from_the_phone(self):
        P.came("Ada's phone", "web", "", "https://a.example/")
        P.came("Ada's phone", "web", "Again", "https://a.example/")
        l = P.state()["items"]
        self.assertEqual([(i["title"], i["from"]) for i in l], [("Again", "Ada's phone")])
        self.assertNotIn("where", l[0])
        self.assertTrue(P.post({"action": "drop", "id": l[0]["id"]})["ok"])
        self.assertEqual(P.state()["items"], [])
        self.assertFalse(P.post({"action": "open", "id": "x"})["ok"])

if __name__ == "__main__":
    unittest.main()
