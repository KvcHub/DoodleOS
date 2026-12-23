"""Run: python3 -m unittest tests/test_round2.py      The parts of the later 2.0 features that can be checked without a desktop."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["DOODLE_DEV"] = "1"
os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp())
os.environ.setdefault("XDG_DATA_HOME", tempfile.mkdtemp())
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "doodled"))
import appstore  # noqa: E402
import bootmenu  # noqa: E402
import calendar_  # noqa: E402
import daylight  # noqa: E402
import dstore  # noqa: E402
import maps  # noqa: E402
import netapps  # noqa: E402
import notifs  # noqa: E402
import passwords  # noqa: E402
import session  # noqa: E402
import smart  # noqa: E402
import startup  # noqa: E402
import store  # noqa: E402
import winapps  # noqa: E402

D = dt.date

class OneStore(unittest.TestCase):
    """The App Store is one store: apps from developers are in the same lists as Flathub's."""
    F = [{"id": f"org.f.A{n}", "name": n} for n in ("Writer", "Paint", "Notes", "Chess", "Maps")]
    M = [{"id": f"com.m.{n}", "name": n, "made": True} for n in ("Doodle Notes", "Sums")]

    def names(self, l):
        return [a["name"] for a in l]

    def test_lists_are_mixed(self):
        self.assertEqual(self.names(appstore._mix(self.F, self.M)), ["Writer", "Paint", "Doodle Notes", "Notes", "Chess", "Sums", "Maps"])
        self.assertEqual(self.names(appstore._mix(self.F, [])), self.names(self.F))
        self.assertEqual(self.names(appstore._mix([], self.M)), self.names(self.M))

    def test_the_best_name_is_first(self):
        self.assertEqual(self.names(appstore._found(self.F[:1], self.M, "sums"))[-1], "Sums")
        self.assertEqual(self.names(appstore._found(self.F[:1], self.M[1:], "sums")), ["Sums", "Writer"])

    def test_a_namesake_stays_behind_the_known_app(self):
        fake = [{"id": "com.bad.Paint", "name": "Paint", "made": True}]
        self.assertEqual([a["id"] for a in appstore._found(self.F[1:2], fake, "paint")], ["org.f.APaint", "com.bad.Paint"])

    def test_without_our_server_there_are_just_fewer_apps(self):
        with mock.patch.object(dstore.cloud, "server", return_value=""):
            self.assertEqual(dstore.cards(), [])
        with mock.patch.object(dstore.cloud, "server", return_value="http://127.0.0.1:9"):
            self.assertEqual(dstore.cards("x"), [])
            self.assertTrue(any(a["id"] == "org.gimp.GIMP" for a in appstore.everything()))

    def test_only_doodle_files_are_sent(self):
        with self.assertRaises(ValueError):
            dstore.publish_file("photo.png", b"x")

class Calendar(unittest.TestCase):
    def days(self, a, b, **e):
        e = calendar_.clean({"title": "x", **e})
        return [d.isoformat() for d in calendar_.occurs(e, D.fromisoformat(a), D.fromisoformat(b))]

    def test_repeats(self):
        self.assertEqual(self.days("2027-01-01", "2027-04-30", day="2027-01-31", repeat="month"), ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"])
        self.assertEqual(self.days("2027-01-01", "2028-12-31", day="2024-02-29", repeat="year"), ["2027-02-28", "2028-02-29"])
        self.assertEqual(self.days("2026-12-18", "2026-12-22", day="2026-12-01", repeat="weekday"), ["2026-12-18", "2026-12-21", "2026-12-22"])
        self.assertEqual(self.days("2026-12-20", "2027-01-20", day="2026-12-01", repeat="two-weeks", until="2026-12-31"), ["2026-12-29"])
        self.assertEqual(self.days("2026-01-01", "2026-12-31", day="2026-06-01"), ["2026-06-01"])

    def test_past_midnight(self):
        self.assertEqual(calendar_.clean({"title": "Party", "day": "2026-12-31", "from": "21:00", "to": "02:00"})["last"], "2027-01-01")

    def test_goes_on(self):
        e = {**calendar_.clean({"title": "Trip", "day": "2026-12-10", "last": "2026-12-20"}), "id": "a"}
        self.assertEqual([x["on"] for x in calendar_.between([e], D(2026, 12, 15), D(2026, 12, 16))], ["2026-12-10"])

    def test_ics_there_and_back(self):
        e = {**calendar_.clean({"title": "Tea, cake; more", "day": "2026-12-14", "from": "16:00", "to": "17:30", "repeat": "week", "until": "2027-02-01", "remind": 15, "where": "Café", "note": "a\nb " + "long " * 40}), "id": "abc"}
        back = calendar_.from_ics(calendar_.to_ics([e]))
        self.assertEqual(len(back), 1)
        for k in ("title", "day", "from", "to", "repeat", "until", "where", "note"):
            self.assertEqual(back[0][k], e[k].strip() if k == "note" else e[k], k)

    def test_wrong_input(self):
        for b in ({"title": ""}, {"title": "x", "day": "soon"}, {"title": "x", "day": "2026-12-14", "from": "25:00"}):
            self.assertRaises(ValueError, calendar_.clean, b)

class Passwords(unittest.TestCase):
    def test_codes(self):                                           # the answers in RFC 6238, appendix B
        t = passwords.totp_parts("otpauth://totp/x?secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ&digits=8")
        for at, code in ((59, "94287082"), (1111111109, "07081804"), (20000000000, "65353130")):
            self.assertEqual(passwords.totp(t, at)["code"], code)
        self.assertRaises(ValueError, passwords.totp_parts, "not a key 189")
        self.assertIsNone(passwords.totp_parts(""))

class Maps(unittest.TestCase):
    def test_places_on_the_line(self):                              # from the PMTiles specification
        self.assertEqual([maps.tile_id(*t) for t in ((0, 0, 0), (1, 0, 0), (1, 0, 1), (1, 1, 1), (1, 1, 0), (2, 0, 0))], [0, 1, 2, 3, 4, 5])
        self.assertEqual(maps.tile_id(12, 3423, 1763), 19078479)

    def test_each_once(self):
        self.assertEqual(sorted(maps.tile_id(4, x, y) for x in range(16) for y in range(16)), list(range(85, 85 + 256)))

class Boot(unittest.TestCase):
    TEXT = ("BootCurrent: 0003\nTimeout: 0 seconds\nBootOrder: 0003,0000,0001\nBoot0000* Windows Boot Manager\tHD(1,GPT,x)/File(\\EFI\\MICROSOFT\\BOOT\\BOOTMGFW.EFI)\n"
            "Boot0001* ubuntu\tHD(1,GPT,x)/File(\\EFI\\UBUNTU\\SHIMX64.EFI)\nBoot0002  UEFI: USB Stick\tPciRoot(0x0)\nBoot0003* DoodleOS\tHD(1,GPT,y)/File(\\EFI\\debian\\shimx64.efi)\n")

    def test_parse(self):
        p = bootmenu.parse(self.TEXT)
        self.assertEqual((p["now"], p["order"], p["next"]), ("0003", ["0003", "0000", "0001"], None))
        self.assertEqual({e["id"]: e["kind"] for e in p["entries"]} | {"0002": None}, {"0000": "windows", "0001": "linux", "0002": None, "0003": "doodleos"})
        self.assertTrue(bootmenu.SKIP.search("UEFI: USB Stick"))
        self.assertFalse(bootmenu.SKIP.search("Windows Boot Manager"))

class Smart(unittest.TestCase):
    def test_rules(self):
        r = smart.clean({"name": "a/b", "kind": "pictures", "age": "week", "words": "beach", "bigger": 2})
        self.assertEqual(r["name"], "a b")
        now = 1_000_000_000
        ok = lambda p, size=3_000_000, old=0: smart.fits(p, size, now - old * 86400, r, now)
        self.assertTrue(ok("/h/Beach day.JPG"))
        self.assertFalse(ok("/h/Beach day.pdf"))
        self.assertFalse(ok("/h/beach.jpg", 1000))
        self.assertFalse(ok("/h/beach.jpg", old=8))
        self.assertRaises(ValueError, smart.clean, {"name": "x", "where": "../.."})

class Apps(unittest.TestCase):
    ENTRY = "[Desktop Entry]\nName=X\nDBusActivatable=true\nExec=x %U\n\n[Desktop Action new]\nExec=x --new\n"

    def test_offline_wrapping(self):
        w = netapps.wrap(self.ENTRY)
        self.assertEqual(w.count("Exec=" + netapps.OFFLINE + " x"), 2)
        self.assertNotIn("DBusActivatable=true", w)
        self.assertEqual(netapps.wrap(w).count(netapps.OFFLINE), 2)
        self.assertNotIn(netapps.OFFLINE, netapps.unwrap(w))

    def test_startup_command(self):
        self.assertEqual(startup.command('env A=1 "my app" --x=%% %U'), ["env", "A=1", "my app", "--x=%"])
        self.assertEqual(startup.command('broken "'), [])

    def test_windows_shortcut(self):
        self.assertEqual(winapps.shortcut(r'env WINEPREFIX="/b" wine C:\\\\ProgramData\\\\Menu\\\\My\\ App.lnk'), r"C:\ProgramData\Menu\My App.lnk")
        self.assertIsNone(winapps.shortcut("env wine nothing"))

class Windows(unittest.TestCase):
    def tearDown(self):
        store.update("window_rules", [])

    def test_on_top_goes_in_pairs(self):
        """labwc takes "on top" from windows on every workspace when the workspace changes: see session.TOP."""
        store.update("window_rules", [{"app": "a.desktop", "ids": ["a"], "ws": 3, "place": "right", "top": True, "all": False, "bar": True}])
        rule = next(l for l in session._rules_xml().splitlines() if 'identifier="a"' in l)
        self.assertEqual((rule.count("ToggleAlwaysOnTop"), rule.count("ToggleOmnipresent")), (1, 1))
        self.assertLess(rule.index("ToggleAlwaysOnTop"), rule.index("SendToDesktop"))
        self.assertIn('<query omnipresent="yes" identifier="a"/>', session._hidden_xml())

    def test_dark_hours(self):
        at = lambda h: dt.datetime(2026, 12, 13, h, 30).timestamp()
        look = {"dark_when": "fixed", "dark_from": "19:00", "dark_to": "07:00"}
        self.assertEqual([daylight.is_dark(look, None, at(h)) for h in (6, 7, 12, 18, 19, 23)], [True, False, False, False, True, True])

class Notifications(unittest.TestCase):
    def test_words_only(self):
        self.assertEqual(notifs.plain('<b>Hi</b> &lt;you&gt; <a href="x">link</a><br>2 &amp; 3'), "Hi <you> link\n2 & 3")
        self.assertIsNone(notifs.read("not json"))

if __name__ == "__main__":
    unittest.main()
