"""Bring Your Things with the real SwitchToDoodleOS program, between two made-up home folders on this computer.
   SWITCH_BIN=switch/dist/helper-arm64 python3 tests/test_mover.py        (any program of switch/app that runs here)"""
import json
import os
import random
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

OS = Path(__file__).resolve().parent.parent
W = Path(tempfile.mkdtemp(prefix="doodle-mover-")).resolve()
OLD, NEW = W / "old", W / "new"
NEW.mkdir()
os.environ.update(DOODLE_DEV="1", DOODLE_HOME=str(NEW), DOODLE_MOVER_PORT=os.environ.get("DOODLE_MOVER_PORT", "18230"), DOODLE_CHROMIUM=str(NEW / ".config/chromium"), DOODLE_MOVER_DRIVES=str(W / "media"), DOODLE_NAME="New computer")
sys.path.insert(0, str(OS / "services/doodled"))
import mover  # noqa: E402
import moverplus  # noqa: E402
import store  # noqa: E402

BIN = os.environ.get("SWITCH_BIN")
MAC = sys.platform == "darwin"

def write(name, data, t=1_600_000_000):
    p = OLD / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode())
    os.utime(p, (t, t))
    return p

def chrome(dir_, bar, other):
    u = lambda x: {"type": "url", "name": x, "url": f"https://{x}.example/", "id": "9", "guid": "x"}
    write(f"{dir_}/Default/Bookmarks", json.dumps({"checksum": "0", "version": 1, "roots": {"bookmark_bar": {"type": "folder", "name": "b", "id": "1", "children": [*map(u, bar), {"type": "folder", "name": "Inner", "id": "5", "children": [u("deep"), {"type": "url", "name": "bad", "url": "javascript:alert(1)"}]}]},
                                                                                            "other": {"type": "folder", "name": "o", "id": "2", "children": [*map(u, other)]}, "synced": {"type": "folder", "name": "s", "id": "3", "children": []}}}))

def firefox(dir_):
    p = OLD / dir_ / "ab12.default/places.sqlite"
    p.parent.mkdir(parents=True)
    db = sqlite3.connect(p)
    db.executescript("""create table moz_places(id integer primary key, url text); create table moz_bookmarks(id integer primary key, type int, fk int, parent int, position int, title text, guid text);
      insert into moz_places values(1,'https://deep.example/'),(2,'https://fox.example/'),(3,'place:sort=8');
      insert into moz_bookmarks values(1,2,null,0,0,'','root________'),(2,2,null,1,0,'menu','menu________'),(3,2,null,1,1,'toolbar','toolbar_____'),(4,1,1,3,0,'Deep again','a'),(5,1,2,2,0,'Fox','b'),(6,1,3,2,1,'Recent','c');""")
    db.commit()
    db.close()

def old_home():
    global BIG
    rnd = random.Random(7)
    write("Documents/Letter.txt", "hello")
    write("Documents/empty.txt", "")
    write("Documents/Work/Plan é ü 日本.md", "plan")
    write("Documents/Work/" + "long" * 40 + ".txt", "long name")
    write("Documents/run.sh", "#!/bin/sh\n").chmod(0o755)
    write("Documents/Thumbs.db", "junk")
    for i in range(1300):
        write(f"Pictures/Many/{i}.txt", f"picture {i}", 1_500_000_000 + i)
    BIG = rnd.randbytes(30_000_000)
    write("Movies/Film.mp4" if MAC else "Videos/Film.mp4", BIG)
    write("Music/a.mp3", b"\0" * 1000)
    write("Desktop/On the desktop.txt", "x")
    write("Downloads/d.zip", "x")
    write("Projects/code/main.c", "int main;")
    write("Projects/code/.hidden", "kept")
    write(".ssh/id_test", "KEY").chmod(0o600)
    write(".ssh/authorized_keys", "no")
    write(("Library/Fonts/" if MAC else ".local/share/fonts/") + "Mine.ttf", "font")
    s = "Library/Application Support/" if MAC else ".config/"
    chrome(s + ("Google/Chrome" if MAC else "google-chrome"), ["one", "two"], ["three"])
    firefox(s + "Firefox/Profiles" if MAC else ".mozilla/firefox")
    write("wall.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100)

def run(*a, wait=True):
    env = {**os.environ, "HOME": str(OLD), "SWITCH_WALLPAPER": str(OLD / "wall.png"), "XDG_CONFIG_HOME": "", "XDG_DATA_HOME": ""}
    p = subprocess.Popen([BIN, *a], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if not wait:
        return p
    out = p.communicate(timeout=120)[0]
    return p.returncode, out

def ready(*states, t=60):
    for _ in range(t * 20):
        j = mover.S["job"]
        if j and j.get("state") in states:
            return j
        time.sleep(0.05)
    raise AssertionError(mover.S["job"])

VID = "Videos/Film.mp4"

class Parts(unittest.TestCase):
    def test_names(self):
        p = mover.Place("0" * 16)
        for bad in ("Documents", "Documents/../../x", "/etc/passwd", "Documents//x", "Home/.bashrc", "Home/.config/x", "@dev/.ssh/authorized_keys", "@dev/.bashrc", "@fonts/x.sh", "Other/x", "Documents/a\0b", "Documents/./x", "@browser/../x"):
            with self.assertRaises(ValueError, msg=bad):
                p(bad)
        self.assertEqual(p("Documents/a/b.txt")[0], NEW / "Documents/a/b.txt")
        self.assertEqual(p("Documents/é.txt")[0].name, "é.txt")
        n = p("Documents/" + "日" * 100 + ".txt")[0].name
        self.assertTrue(n.endswith(".txt") and len(n.encode()) <= 240)

    def test_lz4(self):
        self.assertEqual(moverplus.lz4(b"\x50hello", 5), b"hello")
        self.assertEqual(moverplus.lz4(b"\x1fa\x01\x00\x05\x00", 25), b"a" * 25)
        with self.assertRaises(ValueError):
            moverplus.lz4(b"\x10a\x09\x00\x00", 20)
        d = W / "fx"
        (d / "browser/firefox/p").mkdir(parents=True)
        j = json.dumps({"children": [{"root": "toolbarFolder", "typeCode": 2, "children": [{"typeCode": 1, "title": "T", "uri": "https://t.example/"}]}]}).encode()
        n, ext = len(j) - 15, b""
        while n >= 255:
            ext, n = ext + b"\xff", n - 255
        (d / "browser/firefox/p/backup.jsonlz4").write_bytes(b"mozLz40\0" + struct.pack("<I", len(j)) + b"\xf0" + ext + bytes([n]) + j)
        self.assertEqual(moverplus.read(d)[0][1]["bar"][0]["url"], "https://t.example/")

    def test_safari(self):
        import plistlib
        d = W / "sf"
        (d / "browser/safari/Safari").mkdir(parents=True)
        leaf = {"WebBookmarkType": "WebBookmarkTypeLeaf", "URLString": "https://s.example/", "URIDictionary": {"title": "S"}}
        (d / "browser/safari/Safari/Bookmarks.plist").write_bytes(plistlib.dumps({"Children": [{"Title": "BookmarksBar", "WebBookmarkType": "WebBookmarkTypeList", "Children": [leaf]}, {"Title": "com.apple.ReadingList", "WebBookmarkType": "WebBookmarkTypeList", "Children": [leaf]}]}, fmt=plistlib.FMT_BINARY))
        r = moverplus.read(d)[0]
        self.assertEqual((r[0], r[1]["bar"][0]["name"], r[1]["other"][0]["name"]), ("Safari", "S", "Reading List"))

    def test_apps(self):
        r = moverplus.apps_for({"apps": ["Spotify", "Google Chrome", "Zoom Workplace (64-bit)", "Microsoft 365 - en-us", "Adobe Photoshop 2025", "Minecraft Launcher", "Weird Tool", "Steam", "Mozilla Firefox (x64 en-US)", "GIMP 2.10"], "flatpaks": ["org.foo.Bar", "com.spotify.Client"]})
        ids = {a["id"] for a in r["get"]}
        self.assertTrue({"com.spotify.Client", "us.zoom.Zoom", "org.libreoffice.LibreOffice", "org.prismlauncher.PrismLauncher", "com.valvesoftware.Steam", "org.mozilla.firefox", "org.foo.Bar"} <= ids, ids)
        self.assertEqual((r["other"], r["here"], len(ids)), (1, ["GIMP"], 7))

@unittest.skipUnless(BIN, "SWITCH_BIN isn't set")
class Whole(unittest.TestCase):
    """In order: each one goes on from where the one before left the two computers."""
    @classmethod
    def setUpClass(cls):
        old_home()
        mover.open_()
        cls.code = mover.state()["code"]
        cls.at = f"127.0.0.1:{mover.PORT}"

    def test_1_everything(self):
        own = NEW / "Documents/Letter.txt"
        own.parent.mkdir(parents=True)
        own.write_text("already here")
        st, out = run("-code", self.code.lower(), "-address", self.at)
        self.assertEqual(st, 0, out)
        j = ready("done")
        self.assertEqual((j["lost"] if "lost" in j else len(j["missed"]), j["files"], j["bytes"]), (0, j["total"], j["all"]), j)
        self.assertEqual(own.read_text(), "already here")
        self.assertEqual((NEW / "Documents/Letter (2).txt").read_text(), "hello")
        self.assertEqual((NEW / "Documents/Work/Plan é ü 日本.md").read_text(), "plan")
        self.assertEqual((NEW / "Documents/empty.txt").stat().st_size, 0)
        self.assertTrue(os.access(NEW / "Documents/run.sh", os.X_OK))
        self.assertFalse(os.access(NEW / "Documents/Work/Plan é ü 日本.md", os.X_OK))
        self.assertFalse((NEW / "Documents/Thumbs.db").exists())
        self.assertEqual(len(list((NEW / "Pictures/Many").iterdir())), 1300)
        self.assertEqual((NEW / "Pictures/Many/7.txt").stat().st_mtime, 1_500_000_007)
        self.assertEqual((NEW / VID).read_bytes(), BIG)
        self.assertEqual((NEW / "Projects/code/.hidden").read_text(), "kept")
        self.assertFalse((NEW / ".ssh").exists())                       # only when it's asked for
        self.assertTrue((NEW / ".local/share/fonts/Mine.ttf").exists())
        self.assertFalse(list((mover.DIR / "parts").iterdir()))
        b = json.loads((NEW / ".config/chromium/Default/Bookmarks").read_text())["roots"]
        self.assertEqual([x["name"] for x in b["bookmark_bar"]["children"]][:3], ["one", "two", "Inner"])
        self.assertNotIn("javascript", json.dumps(b))
        self.assertEqual(json.dumps(b).count("https://deep.example/"), 1)
        self.assertIn("https://fox.example/", json.dumps(b))
        self.assertEqual(j["result"]["bookmarks"]["added"], 5)
        if MAC:
            self.assertTrue(store.get("look")["wallpaper"].endswith(".png"), store.get("look"))

    def test_2_again_only_brings_whats_new(self):
        write("Documents/New.txt", "new")
        write("Documents/Letter.txt", "hello, changed", 1_600_000_100)
        before = (NEW / VID).stat().st_ino
        self.assertEqual(run("-code", self.code, "-address", self.at)[0], 0)
        ready("done")
        self.assertEqual((NEW / "Documents/New.txt").read_text(), "new")
        self.assertEqual((NEW / "Documents/Letter (2).txt").read_text(), "hello, changed")
        self.assertFalse((NEW / "Documents/Letter (3).txt").exists())
        self.assertEqual((NEW / VID).stat().st_ino, before)
        self.assertEqual(len(list((NEW / "Pictures/Many").iterdir())), 1300)

    def test_3_wrong_code(self):
        st, out = run("-code", self.code[:-1] + ("2" if self.code[-1] != "2" else "3"), "-address", self.at)
        self.assertEqual(st, 1)
        self.assertIn("isn't the code", out)
        st, out = run("-code", "2222-2222-2222", "-address", self.at)
        self.assertIn("isn't the code", out)

    def test_4_line_breaks_in_the_middle(self):
        big = os.urandom(150_000_000)
        write("Documents/Big.bin", big)
        cut = [0]
        old = mover._step
        def step(name, n, whole):
            old(name, n, whole)
            if name.endswith("Big.bin") and not cut[0] and mover.S["job"]["bytes"] > 60_000_000:
                cut[0] = 1
                threading.Thread(target=lambda: mover.S["line"][1].s.shutdown(2)).start()
        mover._step = step
        starts = []
        one = mover._one
        mover._one = lambda l, h, name, size, t, x, at: (starts.append((name, at)), one(l, h, name, size, t, x, at))[1]
        try:
            st, out = run("-code", self.code, "-address", self.at)
        finally:
            mover._step, mover._one = old, one
        self.assertEqual(st, 0, out)
        ready("done")
        self.assertEqual((NEW / "Documents/Big.bin").read_bytes(), big)
        mine = [a for n, a in starts if n.endswith("Big.bin")]
        self.assertEqual((cut[0], len(mine)), (1, 2))
        self.assertGreater(mine[1], 1_000_000, "it started again from the beginning")

    def test_5_stop_here(self):
        write("Documents/Big2.bin", os.urandom(200_000_000))
        p = run("-code", self.code, "-address", self.at, wait=False)
        ready("running")
        while not any((mover.DIR / "parts").iterdir()):
            time.sleep(0.01)
        mover.act({"do": "stop"})
        out = p.communicate(timeout=30)[0]
        self.assertEqual(p.returncode, 1, out)
        self.assertEqual(ready("failed")["why"], "you")
        self.assertFalse((NEW / "Documents/Big2.bin").exists())
        self.assertEqual(run("-code", self.code, "-address", self.at)[0], 0)
        self.assertTrue((NEW / "Documents/Big2.bin").exists())

    def test_6_full(self):
        write("Documents/Too big.bin", b"1" * 5_000_000)
        old, mover._free = mover._free, lambda: 201 << 20
        try:
            st, out = run("-code", self.code, "-address", self.at)
        finally:
            mover._free = old
        self.assertEqual(st, 1, out)
        self.assertFalse((NEW / "Documents/Too big.bin").exists())

    def test_7_keys_when_asked(self):
        self.assertEqual(run("-code", self.code, "-address", self.at, "-only", "dev")[0], 0)
        ready("done")
        k = NEW / ".ssh/id_test"
        self.assertEqual((k.read_text(), k.stat().st_mode & 0o777, k.parent.stat().st_mode & 0o777), ("KEY", 0o600, 0o700))
        self.assertFalse((NEW / ".ssh/authorized_keys").exists())

    def test_8_guessing_changes_the_code(self):
        for x in "23456":
            run("-code", self.code[:-1] + (x if self.code[-1] != x else "7"), "-address", self.at)
        self.assertNotEqual(mover.state()["code"], self.code)

    def test_9_usb_drive(self):
        d = W / "media/STICK"
        d.mkdir(parents=True)
        st, out = run("-drive", str(d))
        self.assertEqual(st, 0, out)
        shutil.rmtree(NEW / "Documents")
        (NEW / VID).unlink()
        shutil.rmtree(mover.DIR)
        mover.act({"do": "again"})
        l = mover.state()["drives"]
        self.assertEqual(len(l), 1)
        mover.act({"do": "drive", "path": l[0]["path"]})
        j = ready("done", "failed")
        self.assertEqual((j["state"], len(j["missed"])), ("done", 0), j)
        self.assertEqual((NEW / VID).read_bytes(), BIG)
        self.assertEqual((NEW / "Documents/Work/Plan é ü 日本.md").read_text(), "plan")
        self.assertTrue(os.access(NEW / "Documents/run.sh", os.X_OK))
        with self.assertRaises(ValueError):
            mover.act({"do": "drive", "path": "/etc"})

def tearDownModule():
    """Over a gigabyte of made-up files: gone afterwards, whichever way the tests were started."""
    mover.close()
    shutil.rmtree(W, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
