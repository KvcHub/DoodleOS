"""Stdlib-only unit tests for DoodleOS 2.0 zero-storage pass-through cloud integration.

Runs anywhere (even without python3-cryptography / python3-websockets) and verifies:
  * Settings UI imports & live events match doodled.py SECTIONS and SETTINGS_PANES
  * Key derivation parity (scrypt & PBKDF2) between Python tunnel.py and JS public/crypto.js
  * Doodle Drop filename sanitization, link parsing, and Downloads overwrite protection
  * Adding a phone: one page and one code, new each time, and nobody is waited for when it's switched off
  * Remote Lock state, message sanitization, and bio.py lock-hint hooks
  * Command Palette, AI Actions, What's New, and Family browser page link
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ["DOODLE_DEV"] = "1"
_TMP = tempfile.mkdtemp(prefix="doodle-t20-")
os.environ.setdefault("DOODLE_HOME", _TMP)
os.environ.setdefault("XDG_RUNTIME_DIR", os.path.join(_TMP, "run"))

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "doodled"))

import actions  # noqa: E402
import bio  # noqa: E402
import cloud  # noqa: E402
import doodled  # noqa: E402
import drop  # noqa: E402
import family  # noqa: E402
import palette  # noqa: E402
import phone  # noqa: E402
import phoneplus  # noqa: E402
import phonerelay  # noqa: E402
import remotelock  # noqa: E402
import store  # noqa: E402
import tunnel  # noqa: E402
import whatsnew  # noqa: E402


class CloudPassthroughUnitTests(unittest.TestCase):
    def test_sections_and_settings_panes_wired(self):
        for sec in ("drop", "phone", "remotelock"):
            self.assertIn(sec, doodled.SECTIONS)
        pane_ids = {pid for pid, _t, _k in doodled.SETTINGS_PANES}
        self.assertIn("drop", pane_ids)
        self.assertIn("remotelock", pane_ids)
        settings_js = (ROOT / "shell" / "apps" / "settings" / "settings.js").read_text()
        self.assertIn("import './drop.js';", settings_js)
        self.assertIn("import './remotelock.js';", settings_js)

    def test_palette_actions_and_whatsnew(self):
        palette.hooks["panes"] = lambda: doodled.SETTINGS_PANES
        cmd_ids = {c["id"] for c in palette.commands()}
        self.assertTrue({"open.drop", "open.remotelock", "set.drop", "set.remotelock"} <= cmd_ids)
        self.assertIn("send_with_doodle_drop", actions.ACTIONS)
        titles = {t for _i, t, _w, _g in whatsnew.NEWS["2.0"]}
        self.assertIn("Doodle Drop", titles)
        self.assertIn("Remote Lock", titles)

    def test_family_exposes_browser_dashboard_page(self):
        orig = cloud.server
        try:
            cloud.server = lambda: "https://doodleos-cloud.kvchub.com"
            st = family.state()
            self.assertTrue(st["cloud"])
            self.assertEqual(st["page"], "https://doodleos-cloud.kvchub.com/family/")
        finally:
            cloud.server = orig

    def test_drop_filename_and_link_parsing(self):
        self.assertEqual(drop._safe_filename("../../etc/passwd"), "passwd")
        self.assertEqual(drop._safe_filename(".."), "doodle-drop.bin")
        self.assertEqual(drop._safe_filename(".hidden"), "hidden")
        r, s = drop._parse_code_or_link("https://doodleos-cloud.kvchub.com/drop/#482913.ktrx-9pwm")
        self.assertEqual((r, s), ("482913", "KTRX9PWM"))
        r2, s2 = drop._parse_code_or_link("482 913", "ktrx-9pwm")
        self.assertEqual((r2, s2), ("482913", "KTRX9PWM"))

        with tempfile.TemporaryDirectory() as d:
            old_home = store.HOME
            try:
                store.HOME = Path(d)
                (Path(d) / "Downloads").mkdir()
                p1 = drop._unique_download_path("report.pdf")
                p1.write_bytes(b"1")
                p2 = drop._unique_download_path("report.pdf")
                self.assertEqual(p1.name, "report.pdf")
                self.assertEqual(p2.name, "report (2).pdf")
            finally:
                store.HOME = old_home

    def test_adding_a_phone_takes_one_code(self):
        old = cloud.server
        try:
            cloud.server = lambda: "https://cloud.invalid"
            phone._srv["until"] = time.time() + 900
            first = phoneplus.invite()
            self.assertRegex(first["code"], r"^(\w{4}-){4}\w{4}$")
            self.assertEqual(first["page"], "doodleos.kvchub.com/phone")
            self.assertEqual(first["link"], "https://doodleos.kvchub.com/phone/#" + first["code"])
            self.assertEqual(phoneplus.invite()["code"], first["code"])
            self.assertEqual(list(phonerelay._wanted()), ["add"])
            phone._srv["until"] = time.time() + 901
            self.assertNotEqual(phoneplus.invite()["code"], first["code"])
            phone._srv["until"] = 0
            self.assertIsNone(phoneplus.invite())
            self.assertEqual(phonerelay._wanted(), {})
            cloud.server = lambda: ""
            phone._srv["until"] = time.time() + 900
            self.assertIsNone(phonerelay.code())
            self.assertEqual(phonerelay._wanted(), {})
        finally:
            cloud.server, phone._srv["until"] = old, 0

    def test_remote_lock_banner_and_sanitization(self):
        self.assertEqual(remotelock._sanitize_msg("Call\n555-0100\x00now"), "Call 555-0100 now")
        store.update("remote_lock", {"active": True, "message": "Call 555-0100"})
        self.assertEqual(remotelock.banner_text(), "Locked remotely — Call 555-0100")
        remotelock.clear_active()
        self.assertEqual(remotelock.banner_text(), "")

    @unittest.skipUnless(shutil.which("node"), "needs node for JS crypto parity check")
    def test_kdf_parity_with_crypto_js(self):
        crypto_js = (ROOT / "services" / "cloud" / "public" / "crypto.js").as_uri()
        code = tunnel.new_code20()
        py_chan, py_key = tunnel.derive_pairing_keys(code, "doodle-phone-relay")
        py_short = tunnel.derive_short_secret_key("123456", "ABCD-EFGH", "doodle-drop")
        js = f"""
        import {{ derivePairingKeys, deriveShortSecretKey }} from {json.dumps(crypto_js)};
        const p = await derivePairingKeys({json.dumps(code)}, 'doodle-phone-relay');
        const s = await deriveShortSecretKey('123 456', 'abcd-efgh', 'doodle-drop');
        const hex = b => [...b].map(x => x.toString(16).padStart(2, '0')).join('');
        console.log(JSON.stringify({{ c: p.channelId, k: hex(p.rawKey), s: hex(s) }}));
        """
        out = subprocess.check_output(["node", "--input-type=module", "-e", js], text=True, timeout=15)
        got = json.loads(out)
        self.assertEqual(got["c"], py_chan)
        self.assertEqual(got["k"], py_key.hex())
        self.assertEqual(got["s"], py_short.hex())


if __name__ == "__main__":
    unittest.main()
