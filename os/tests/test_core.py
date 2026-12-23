"""Run: python3 -m unittest discover -s os/tests   (from the repo root)"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The SDK library from this folder, not one an older DoodleOS installed in /usr/lib/doodle/sdk (doodled prefers that one)
os.environ.setdefault("DOODLE_SDK_LIB", str(ROOT / "sdk" / "lib"))
sys.path.insert(0, str(ROOT / "services" / "doodled"))
from router import route, safe_math  # noqa: E402

# doodle-open is a Rust program now (os/rust/open): $DOODLE_OPEN, or the installed one
OPEN = os.environ.get("DOODLE_OPEN") or "/usr/bin/doodle-open"

class RouterTests(unittest.TestCase):
    def test_math(self):
        self.assertEqual(safe_math("12 × 7 + 3"), 87)
        self.assertEqual(safe_math("2^10"), 1024)
        self.assertEqual(safe_math("10 / 4"), 2.5)
        self.assertIsNone(safe_math("__import__('os')"))
        self.assertIsNone(safe_math("1/0"))
        self.assertIsNone(safe_math("9**9**9"))

    def test_instant(self):
        self.assertEqual(route("what is 6 x 7?")["text"], "6 x 7 = 42")
        self.assertEqual(route("5 km in miles")["text"], "5 km = 3.11 miles")
        self.assertEqual(route("open notes", ["Notes", "Files"])["app"], "Notes")
        self.assertEqual(route("timer 10 min")["seconds"], 600)
        self.assertEqual(route("turn wifi off")["action"], "wifi")
        self.assertEqual(route("volume 40")["value"], "40")
        self.assertEqual(route("dark mode")["value"], "dark")

    def test_goes_to_ai(self):
        for q in ["write a poem about frogs", "summarize this page", "why is the sky blue", "open the pod bay doors"]:
            self.assertIsNone(route(q, ["Notes"]), q)

@unittest.skipUnless(os.access(OPEN, os.X_OK), "set DOODLE_OPEN to the built doodle-open")
class DetectTests(unittest.TestCase):
    def detect(self, data, name="f"):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, name)
            if data is None:
                os.makedirs(p)
            else:
                Path(p).write_bytes(data)
            return subprocess.run([OPEN, "--detect", p], capture_output=True, text=True).stdout.strip()

    def test_types(self):
        self.assertEqual(self.detect(b"MZ\x90\x00" + b"\0" * 60, "setup.exe"), "windows")
        self.assertEqual(self.detect(b"\x7fELF\x02\x01\x01\x00" + b"\0" * 8), "linux")
        self.assertEqual(self.detect(b"\x7fELF\x02\x01\x01\x00AI\x02" + b"\0" * 8, "x.AppImage"), "appimage")
        self.assertEqual(self.detect(b"\xcf\xfa\xed\xfe" + b"\0" * 12), "mac")
        self.assertEqual(self.detect(b"\xca\xfe\xba\xbe\x00\x00\x00\x02" + b"\0" * 8), "mac")
        self.assertEqual(self.detect(b"\xca\xfe\xba\xbe\x00\x00\x00\x34" + b"\0" * 8, "A.class"), "unknown")
        self.assertEqual(self.detect(None, "Sketchbook.app"), "mac")
        self.assertEqual(self.detect(b"hello", "notes.txt"), "unknown")

class AIAppPermissionTests(unittest.TestCase):
    """Apps reaching the AI through the socket: one decision per app, kept and revocable."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        import perms
        import store
        self.perms, self._conf = perms, store.CONF
        store.CONF = Path(self.tmp.name)
        perms.AI_FILE = store.CONF / "ai-apps.json"

    def tearDown(self):
        import store
        store.CONF = self._conf
        self.tmp.cleanup()

    def test_decisions(self):
        p = self.perms
        self.assertIsNone(p.ai_decision("flatpak:com.example.Browser"))
        p.ai_set("flatpak:com.example.Browser", "Browser", True)
        p.ai_set("exe:/usr/bin/curl", "curl", False)
        self.assertTrue(p.ai_decision("flatpak:com.example.Browser"))
        self.assertFalse(p.ai_decision("exe:/usr/bin/curl"))
        self.assertEqual({a["app"] for a in p.ai_listing()}, {"flatpak:com.example.Browser", "exe:/usr/bin/curl"})
        p.ai_revoke("exe:/usr/bin/curl")
        self.assertIsNone(p.ai_decision("exe:/usr/bin/curl"))

class PrintingTests(unittest.TestCase):
    """Super + P and Settings › Printers."""
    LPSTAT = {"-l": "Office_Printer network none ipps://Office%20Printer._ipps._tcp.local/\nOld_Laser permanent ipp://localhost/printers/Old_Laser usb://HP/LaserJet\n",
              "-o": "Office_Printer-12        ada              1024   Sat 12 Dec 2026\n"}

    def setUp(self):
        import system
        self.system, self._quiet, self._sh, self.ran = system, system.quiet, system.sh, []
        system.quiet = lambda *a, **k: self.LPSTAT.get(a[3], "") if a[2:3] == ("lpstat",) else ""
        system.sh = lambda *a, **k: self.ran.append(a) or ""

    def tearDown(self):
        self.system.quiet, self.system.sh = self._quiet, self._sh

    def test_lists_printers_and_jobs(self):
        d = self.system.printers_get()
        self.assertEqual([(p["name"], p["added"]) for p in d["printers"]], [("Office Printer", False), ("Old Laser", True)])
        self.assertEqual(d["jobs"], [{"id": "Office_Printer-12", "printer": "Office Printer"}])

    def test_choosing_a_printer(self):
        with tempfile.TemporaryDirectory() as d:
            f, old = Path(d) / ".cups/lpoptions", self.system._lpoptions
            self.system._lpoptions = lambda: f
            try:
                self.assertEqual(self.system.printer_chosen(), "")
                self.system.only_printer()                                   # two printers: the person chooses
                self.assertFalse(f.exists())
                self.system.printers_act("choose", {"id": "Office_Printer"})
                self.assertEqual([p["chosen"] for p in self.system.printers_get()["printers"]], [True, False])
                f.write_text("Default Office_Printer sides=two-sided\nDest Old_Laser media=A4\n")
                self.system.choose_printer("Old_Laser")                      # saved options stay with their printer
                self.assertEqual(f.read_text(), "Default Old_Laser media=A4\nDest Office_Printer sides=two-sided\n")
                with self.assertRaises(self.system.Fail):
                    self.system.printers_act("choose", {"id": "Nope"})
                self.LPSTAT = {"-l": "Solo network none ipps://Solo._ipps._tcp.local/\n"}
                self.system.only_printer()
                self.assertEqual(self.system.printer_chosen(), "Solo")
            finally:
                self.system._lpoptions = old

    def test_only_real_printers_and_jobs(self):
        self.system.printers_act("test", {"id": "Office_Printer"})
        self.assertEqual(self.ran[0][:3], ("lp", "-d", "Office_Printer"))
        self.system.printers_act("cancel", {"id": "Office_Printer-12"})
        self.assertEqual(self.ran[1], ("cancel", "Office_Printer-12"))
        for action, bad in (("test", "Nope"), ("test", "-oraw"), ("cancel", "-a"), ("cancel", "x"), ("cancel", "a b-1"), ("cancel", None)):
            with self.assertRaises(self.system.Fail):
                self.system.printers_act(action, {"id": bad})
        self.assertEqual(len(self.ran), 2)

    def test_super_p(self):
        import session
        keys = {k: c for k, c, _ in session.SHORTCUTS}
        self.assertEqual(keys["W-p"], "doodlectl print")
        self.assertEqual(len(keys), len(session.SHORTCUTS))       # no shortcut twice


class AppShortcutTests(unittest.TestCase):
    """Shortcuts of .doodle apps: who gets one, and when DoodleOS asks."""

    def setUp(self):
        import session
        import shortcuts
        import store
        self.sc, self.tmp, self.said, self.may = shortcuts, tempfile.TemporaryDirectory(), [], {}
        pkg = shortcuts.pkg
        self.apps = []
        self._saved = [(o, n, getattr(o, n)) for o, n in ((store, "CONF"), (store, "broadcast"), (pkg, "installed"), (pkg, "may_open"), (session, "labwc"), (session, "APP_SHORTCUTS"))]
        store.CONF, store.broadcast = Path(self.tmp.name), self.said.append
        pkg.installed, pkg.may_open = lambda: self.apps, lambda a: (self.may.get(a, True), None)
        session.labwc = lambda: None
        shortcuts._bound, self.session = {}, session
        shortcuts._asked.clear()

    def tearDown(self):
        for o, n, v in self._saved:
            setattr(o, n, v)
        self.tmp.cleanup()

    def app(self, name, keys="Super+Shift+N", sid="go"):
        return {"id": f"com.example.{name}", "name": name, "manifest": {"shortcuts": [{"id": sid, "keys": keys, "title": "Go"}]}}

    def holder(self, keys="W-S-n"):
        return (self.sc._bound.get(keys) or ("",))[0].rsplit(".", 1)[-1]

    def test_our_shortcuts_are_the_reserved_ones(self):
        r = self.sc.pkg.RESERVED_SHORTCUTS
        ours = {k for k, _c, _d in self.session.SHORTCUTS if not k.startswith("XF86")} | {k for k, *_ in self.session.WINDOW_KEYS}
        self.assertEqual(ours - set(r), set(), "add these to RESERVED_SHORTCUTS")
        self.assertEqual({k for k in r if not k.startswith("C-A-")} - ours, set())

    def test_free_then_taken(self):
        self.apps = [self.app("Notes")]
        self.sc.sync()
        self.assertEqual((self.holder(), self.said), ("Notes", []))               # free: no question
        self.assertIn('key="W-S-n"', self.session.rc_xml())
        self.assertIn("doodlectl app-shortcut com.example.Notes go", self.session.rc_xml())
        self.apps = [self.app("Alpha")] + self.apps                               # sorts first, but came later
        self.sc.sync()
        self.sc.sync()
        self.assertEqual(self.holder(), "Notes")
        self.assertEqual([(m["cmd"], m["arg"]["name"], m["arg"]["has"]) for m in self.said], [("app-shortcut", "Alpha", "Notes")])   # once
        self.sc.answer("com.example.Alpha", "go", False)
        self.sc._asked.clear()                                                    # the next login
        self.sc.sync()
        self.assertEqual((self.holder(), len(self.said)), ("Notes", 1))           # "keep it" is remembered
        self.sc.switch("com.example.Alpha", "go", True)                           # Settings: the person changed their mind
        self.sc._asked.clear()
        self.sc.sync()
        self.assertEqual((self.holder(), len(self.said)), ("Alpha", 1))
        self.apps = [self.app("Notes")]                                           # Alpha is removed
        self.sc.sync()
        self.assertEqual(self.holder(), "Notes")

    def test_giving_it_away(self):
        self.apps = [self.app("Notes")]
        self.sc.sync()
        self.apps.append(self.app("Zed"))
        self.sc.sync()
        self.sc.answer("com.example.Zed", "go", True)
        self.assertEqual((self.holder(), len(self.said)), ("Zed", 1))

    def test_off_blocked_and_not_allowed(self):
        self.apps = [self.app("Notes"), self.app("Bad", "Super+P"), self.app("New", "Super+Shift+J")]
        self.may["com.example.New"] = False                                       # waiting for Open Anyway
        self.sc.sync()
        self.assertEqual(set(self.sc._bound), {"W-S-n"})
        self.sc.switch("com.example.Notes", "go", False)
        self.assertEqual(self.sc._bound, {})
        with self.assertRaises(ValueError):
            self.sc.pressed("com.example.Notes", "go")                            # off means off
        for a, i in (("com.example.Bad", "go"), ("com.example.Notes", "nope"), ("x; rm -rf", "go"), (None, None)):
            with self.assertRaises(ValueError):
                self.sc.switch(a, i, True)
        self.may.clear()
        self.sc.sync()
        self.assertEqual(self.holder("W-S-j"), "New")


class ModelDownloadTests(unittest.TestCase):
    """A model download survives dropped connections and restarts, and a stop is final."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        import models
        import store
        self.m, self.store = models, store
        self.saved = (models.DIR, models._fetch, models._RETRY_WAITS, models.choose, store.DEV)
        models.DIR = Path(self.tmp.name)
        models._RETRY_WAITS = (0, 0)
        store.DEV = False
        self.chosen = []
        models.choose = self.chosen.append
        self.entry = next(m for m in models.CATALOG if "vision" in m)

    def tearDown(self):
        self.m.DIR, self.m._fetch, self.m._RETRY_WAITS, self.m.choose, self.store.DEV = self.saved
        self.m._jobs.clear()
        self.m._cancel.clear()
        self.tmp.cleanup()

    def fake_fetch(self, fail_times):
        calls = {"n": 0}
        def fetch(mid, repo, name, dest, done_before, total):
            calls["n"] += 1
            if calls["n"] <= fail_times:
                import urllib.error
                raise urllib.error.URLError("network is down")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"x")
            return 1
        self.m._fetch = fetch
        return calls

    def test_retries_then_finishes(self):
        calls = self.fake_fetch(fail_times=2)
        self.m._download(self.entry, True)
        self.assertEqual(self.m._jobs[self.entry["id"]]["state"], "done")
        self.assertEqual(calls["n"], 4)              # model: 2 failures + 1 success, then the vision part
        self.assertEqual(self.chosen, [self.entry["id"]])
        self.assertFalse(self.m._wanted(self.entry).exists())

    def test_gives_up_but_resumes_next_start(self):
        self.fake_fetch(fail_times=99)
        self.m._download(self.entry, True)
        self.assertEqual(self.m._jobs[self.entry["id"]]["state"], "error")
        self.assertEqual(self.m._wanted(self.entry).read_text(), "activate")
        started, real = [], self.m.download
        self.m.download = lambda mid, activate=False: started.append((mid, activate))
        try:
            self.m.resume_unfinished()
        finally:
            self.m.download = real
        self.assertEqual(started, [(self.entry["id"], True)])

    def test_stop_is_final(self):
        self.m.cancel(self.entry["id"])
        def fetch(mid, *a):
            raise InterruptedError
        self.m._fetch = fetch
        self.m._download(self.entry, False)
        self.assertEqual(self.m._jobs[self.entry["id"]]["state"], "cancelled")
        self.assertFalse(self.m._wanted(self.entry).exists())

class InstallerPlanTests(unittest.TestCase):
    """doodle-install checks every field of the plan before touching a disk."""
    @classmethod
    def setUpClass(cls):
        import importlib.machinery
        import importlib.util
        os.environ["DOODLE_INSTALL_DRYRUN"] = "1"
        path = str(ROOT / "services" / "installer" / "doodle-install")
        spec = importlib.util.spec_from_loader("doodle_install", importlib.machinery.SourceFileLoader("doodle_install", path))
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def plan(self, **kw):
        p = {"mode": "erase", "disk": "/dev/nvme0n1", "hostname": "alex-pc", "timezone": "Europe/Helsinki",
             "locale": "en_US.UTF-8", "layout": "us", "variant": "", "encrypt": False,
             "user": {"name": "alex", "full": "Alex", "password": "secret1", "autologin": False}}
        for k, v in kw.items():
            if k in p["user"]:
                p["user"][k] = v
            else:
                p[k] = v
        return p

    def test_good_plan(self):
        self.m.validate(self.plan())
        self.m.validate(self.plan(mode="free", encrypt=True, passphrase="long enough"))

    def test_bad_plans(self):
        for bad in (self.plan(mode="format"), self.plan(name="Root"), self.plan(name="root"), self.plan(password="1"),
                    self.plan(hostname="my pc"), self.plan(timezone="../../etc/passwd"), self.plan(locale="en_US; rm"),
                    self.plan(layout="us;x"), self.plan(encrypt=True, passphrase="short"), self.plan(full="A:B")):
            with self.assertRaises(self.m.Fail):
                self.m.validate(bad)

    def test_installer_app_hidden_and_unpinned_when_not_live(self):
        import apps, store
        with tempfile.TemporaryDirectory() as td:
            desk = Path(td) / "doodle-installer.desktop"
            desk.write_text("[Desktop Entry]\nType=Application\nName=Install DoodleOS\nExec=doodle-app installer\nIcon=doodle-installer\n")
            with mock.patch.object(store, "is_live", return_value=False):
                self.assertIsNone(apps._parse(desk))
            with mock.patch.object(store, "is_live", return_value=True):
                parsed = apps._parse(desk)
                self.assertIsNotNone(parsed)
                self.assertEqual(parsed["name"], "Install DoodleOS")
            conf = Path(td) / "conf"
            conf.mkdir()
            (conf / "settings.json").write_text('{"dock": {"pinned": ["doodle-installer.desktop", "foot.desktop"]}}')
            with mock.patch.object(store, "CONF", conf), mock.patch.object(store, "DEV", False), mock.patch.object(store, "is_live", return_value=False):
                store.reload()
                self.assertEqual(store.get("dock")["pinned"], ["foot.desktop"])
            store.reload()

class NetworkTest(unittest.TestCase):
    def test_share_address(self):
        import system
        for typed, uri in (("192.168.1.20", "smb://192.168.1.20/"), ("\\\\PC\\My Share", "smb://PC/My%20Share"), ("smb://nas.local", "smb://nas.local/"),
                           ("ssh://me@10.0.0.2", "sftp://me@10.0.0.2/"), (" nas/Photos ", "smb://nas/Photos")):
            self.assertEqual(system.share_uri(typed), uri)
        for bad in ("", "two words", "javascript://x", "file:///etc"):
            with self.assertRaises(system.Fail):
                system.share_uri(bad)

    def test_wrong_wifi_password_is_not_kept(self):
        import system
        calls, saved = [], []
        def sh(*a, **k):
            calls.append(a)
            if "connect" in a:
                saved.append("Home")
                raise system.Fail("Error: Connection activation failed: (7) Secrets were required, but not provided.")
            return ""
        with mock.patch.object(system, "sh", sh), mock.patch.object(system, "wifi_saved", lambda: list(saved)), mock.patch.object(system, "wifi_get", lambda: {"networks": [{"ssid": "Home"}]}):
            with self.assertRaisesRegex(system.Fail, "password"):
                system.wifi_connect("Home", "wrong")
        self.assertIn(("nmcli", "con", "delete", "id", "Home"), calls)

class UpdateTest(unittest.TestCase):
    """Updates need an administrator: everything that installs must go through doodle-admin, which may ask for the password."""
    def setUp(self):
        import system
        self.s, self.calls = system, []
        system._jobs.clear()

    def run_install(self, known, admin=None):
        if known is not None:
            self.s._jobs["updates"] = {"state": "done", "result": {"system": known, "apps": [], "count": len(known)}}
        def ask(*a, **k):
            self.calls.append(a)
            if admin:
                raise self.s.Fail(admin)
        with mock.patch.object(self.s, "admin", ask), mock.patch.object(self.s, "quiet", lambda *a, **k: ""), mock.patch.object(self.s, "sh", lambda *a, **k: self.fail(f"{a} without asking")):
            return self.s._install()

    def test_asks_once_and_forgets_the_old_list(self):
        self.run_install([{"name": "doodleos-desktop"}])
        self.assertEqual(self.calls, [("update",)])
        self.assertEqual(self.s._jobs["updates"]["result"]["count"], 0)

    def test_only_apps_need_no_password(self):
        self.run_install([])
        self.assertEqual(self.calls, [])

    def test_says_what_is_wrong(self):
        with self.assertRaisesRegex(self.s.Fail, "administrator"):
            self.run_install(None, admin="Error executing command as another user: Request dismissed")

    def test_no_internet_is_not_up_to_date(self):
        def sh(*a, **k):
            raise self.s.Fail("Fatal error: Cannot refresh cache whilst offline")
        with mock.patch.object(self.s, "sh", sh), mock.patch.object(self.s, "quiet", lambda *a, **k: "none"):
            with self.assertRaisesRegex(self.s.Fail, "online"):
                self.s._check()

if __name__ == "__main__":
    unittest.main()
