"""Photos: when a picture was taken, the search for dates, albums, and edits that keep the original and the camera's data."""
import datetime as dt
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["DOODLE_DEV"] = "1"
os.environ.setdefault("DOODLE_HOME", tempfile.mkdtemp())
os.environ["XDG_CACHE_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "services/doodled"))
import photos  # noqa: E402
import store  # noqa: E402

def camera(turn=6, when=b"2021:07:04 10:20:30"):
    """A JPEG's head with Exif: camera, orientation, time. Enough for everything that doesn't draw."""
    make, at = b"DoodleCam\0", 8 + 2 + 3 * 12 + 4
    x = b"II*\0" + struct.pack("<IH", 8, 3) + struct.pack("<HHII", 0x10f, 2, len(make), at) + struct.pack("<HHIHH", 0x112, 3, 1, turn, 0) + struct.pack("<HHII", 0x132, 2, 20, at + len(make)) + struct.pack("<I", 999) + make + when + b"\0"
    x = b"Exif\0\0" + x
    return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(x) + 2) + x + b"\xff\xdb\0\4ab" + b"\xff\xda" + b"old" * 900

NEW = b"\xff\xd8\xff\xe0\0\x07JFIF\0" + b"\xff\xdb\0\4cd" + b"\xff\xda" + b"new" * 900

class T(unittest.TestCase):
    def setUp(self):
        self.dir = store.HOME / "Pictures"
        self.dir.mkdir(parents=True, exist_ok=True)
        photos.look = lambda p, m, f: (40, 30)
        photos.store.broadcast = lambda *_a: None

    def pic(self, name, data=None):
        p = self.dir / name
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(data or camera())
        return p, photos._again(p)["id"]

    def test_when_taken(self):
        self.assertEqual(photos.taken(str(self.pic("a.jpg")[0]), 5), dt.datetime(2021, 7, 4, 10, 20, 30).timestamp())
        self.assertEqual(photos.taken("/x/IMG_20230812_101500.mp4", 5), dt.datetime(2023, 8, 12, 10, 15).timestamp())
        self.assertEqual(photos.taken("/x/Screenshot 2024-02-30.png", 5), 5)
        self.assertEqual(photos.taken("/x/1234202301019999.gif", 5), 5)

    def test_dates_in_search(self):
        rest, t = photos.when("beach in August 2025")
        self.assertEqual(rest, "beach")
        self.assertTrue(t(dt.datetime(2025, 8, 3).timestamp()))
        self.assertFalse(t(dt.datetime(2024, 8, 3).timestamp()))
        self.assertEqual(photos.when("red car"), ("red car", None))
        self.assertEqual(photos.when("yesterday")[0], "")

    def test_edit_and_back(self):
        p, i = self.pic("trip.jpg")
        old = p.read_bytes()
        r = photos.save("x", NEW, {"id": str(i)})
        self.assertEqual((r["path"], r["id"]), ("Pictures/trip.jpg", i))
        x = photos.exif(p.read_bytes())
        self.assertEqual(photos._text(x, 0x10f), "DoodleCam")
        e, l, n = photos._ifd(x)
        self.assertEqual((x[l[0x112] + 8], x[n:n + 4]), (1, b"\0\0\0\0"))
        self.assertIn(b"newnew", p.read_bytes())
        self.assertNotIn(b"JFIF", p.read_bytes())
        self.assertEqual(photos.taken(str(p), 5), dt.datetime(2021, 7, 4, 10, 20, 30).timestamp())
        photos.save("x", NEW, {"id": str(i)})                           # twice: the first one stays the original
        photos.post({"action": "revert", "ids": [i]})
        self.assertEqual(p.read_bytes(), old)
        with self.assertRaises(ValueError):
            photos.post({"action": "revert", "ids": [i]})

    def test_other_kinds_stay(self):
        p, i = self.pic("phone.heic", b"heic" * 900)
        self.assertEqual(photos.save("x", NEW, {"id": i})["path"], "Pictures/phone edited.jpg")
        self.assertEqual(photos.save("x", NEW, {"id": i})["path"], "Pictures/phone edited 2.jpg")
        self.assertEqual(p.read_bytes(), b"heic" * 900)
        with self.assertRaises(ValueError):
            photos.save("x", b"<html>", {"id": i})

    def test_albums_and_search(self):
        (_p, a), (_q, b) = self.pic("sea.jpg"), self.pic("Trip/hill.jpg")
        al = photos.post({"action": "album-new", "ids": [a], "name": " Our  summer "})["album"]
        photos.post({"action": "album-add", "ids": [a, b], "album": al})
        ids = lambda **q: [x[0] for x in photos.listing(q)["items"]]
        self.assertEqual(ids(album=al), [a, b])
        self.assertIn(b, ids(q="our summer"))
        self.assertEqual(ids(q="hill july 2021"), [b])
        self.assertEqual(ids(q="hill 2020"), [])
        photos.post({"action": "fav", "ids": [b], "on": True})
        self.assertEqual(ids(album="favs"), [b])
        self.assertEqual(ids(album="dir:Pictures/Trip"), [b])
        photos.post({"action": "album-delete", "ids": [], "album": al})
        self.assertTrue(_p.exists())

    def test_only_pictures(self):
        out = store.HOME / "secret.jpg"
        out.write_bytes(camera())
        with self.assertRaises(ValueError):
            photos._row({"id": photos._again(out)["id"]})
        (self.dir / "way.jpg").unlink(missing_ok=True)
        (self.dir / "way.jpg").symlink_to(out)
        with self.assertRaises(ValueError):
            photos._row({"id": photos._again(self.dir / "way.jpg")["id"]})
        self.assertNotIn(str(self.dir / "way.jpg"), photos.found())

if __name__ == "__main__":
    unittest.main()
