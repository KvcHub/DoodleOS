"""packaging/publish-github.sh and github-release.py, against a pretend GitHub on this computer."""
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "github_pat_" + "x" * 40


class GitHub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_a):
        pass

    def say(self, code, d):
        b = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_ANY(self):
        s, n = self.server, int(self.headers.get("Content-Length") or 0)
        body, path = self.rfile.read(n), self.path.split("?")[0]
        if self.headers.get("Authorization") != "Bearer " + TOKEN:
            return self.say(401, {"message": "Bad credentials"})
        s.log.append(f"{self.command} {path}")
        base = "/repos/ada/DoodleOS"
        if path == base:
            return self.say(200, {"private": s.private, "permissions": {"push": s.push}})
        if path == base + "/releases" and self.command == "GET":
            return self.say(200, s.releases)
        if path == base + "/releases":
            r = {**json.loads(body), "id": 7, "upload_url": f"http://127.0.0.1:{s.server_port}/upload{{?name,label}}", "html_url": "https://github.com/x"}
            s.releases.append(r)
            return self.say(201, r)
        if path == base + "/releases/7/assets":
            return self.say(200, list(s.assets.values()))
        if path == "/upload":
            name = self.path.split("name=")[1]
            if s.stalls > 0:
                s.stalls -= 1
                s.ids += 1
                s.assets[name] = {"id": s.ids, "name": name, "size": 10, "state": "starter", "digest": None}
                return self.say(408, {"message": "Upload body timed out due to inactivity"})
            s.ids += 1
            a = {"id": s.ids, "name": name, "size": len(body) - s.lose, "state": "uploaded", "digest": "sha256:" + hashlib.sha256(body).hexdigest()}
            s.assets[name] = a
            return self.say(201, a)
        if self.command == "DELETE":
            i = int(path.rsplit("/", 1)[1])
            s.assets = {k: a for k, a in s.assets.items() if a["id"] != i}
            return self.say(200, None)
        if path == base + "/releases/7" and self.command == "PATCH":
            s.releases[0].update(json.loads(body))
            return self.say(200, s.releases[0])
        self.say(404, {"message": "Not Found"})
    do_GET = do_POST = do_PATCH = do_DELETE = do_ANY


class GitHubTests(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t)
        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
        self.s.private, self.s.push, self.s.lose, self.s.stalls, self.s.ids, self.s.log, self.s.releases, self.s.assets = False, True, 0, 0, 0, [], [], {}
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        (self.t / "token").write_text(TOKEN + "\n")
        (self.t / "a.iso").write_bytes(b"iso" * 1000)
        (self.t / "a.iso.sha256").write_text("sum")
        (self.t / "notes").write_text("Hello")
        self.env = {**os.environ, "GITHUB_API": f"http://127.0.0.1:{self.s.server_port}", "DOODLE_GITHUB_TOKEN_FILE": str(self.t / "token"), "PYTHONDONTWRITEBYTECODE": "1"}

    def run_(self, *a):
        r = subprocess.run([sys.executable, str(ROOT / "packaging" / "github-release.py"), *a], env=self.env, capture_output=True, text=True)
        self.assertNotIn(TOKEN, r.stdout + r.stderr)
        return r

    def release(self):
        return self.run_("release", "ada/DoodleOS", "v1.0", "DoodleOS 1.0", str(self.t / "notes"), str(self.t / "a.iso"), str(self.t / "a.iso.sha256"))

    def test_a_release_appears_only_when_complete_and_is_not_sent_twice(self):
        self.s.lose = 1                                          # an upload that arrives cut short
        r = self.release()
        self.assertIn("didn't arrive whole", r.stderr)
        self.assertTrue(self.s.releases[0]["draft"])
        self.s.lose = 0
        r = self.release()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.s.releases[0]["draft"])
        self.assertEqual(len(self.s.releases), 1)
        self.assertEqual(sorted(self.s.assets), ["a.iso", "a.iso.sha256"])
        self.s.log.clear()
        self.assertIn("already there", self.release().stdout)
        self.assertNotIn("POST /upload", self.s.log)

    def test_retries_408_upload_timeout_and_cleans_partial_asset(self):
        self.s.stalls = 2
        r = self.release()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("retrying (2/5)", r.stdout)
        self.assertIn("retrying (3/5)", r.stdout)
        self.assertEqual(sorted(self.s.assets), ["a.iso", "a.iso.sha256"])

    def test_says_what_is_wrong(self):
        self.s.private = True
        self.assertIn("is private", self.run_("check", "ada/DoodleOS").stderr)
        self.s.private, self.s.push = False, False
        self.assertIn("Contents: Read and write", self.run_("check", "ada/DoodleOS").stderr)
        self.assertIn("404", self.run_("check", "ada/Other").stderr)
        (self.t / "token").write_text("github_pat_" + "y" * 40)
        self.assertIn("expired", self.run_("check", "ada/DoodleOS").stderr)
        (self.t / "token").write_text("pbpaste > token")          # the wrong thing was on the clipboard
        self.assertIn("doesn't hold a GitHub token", self.run_("check", "ada/DoodleOS").stderr)
        self.env["GITHUB_API"] = "https://example.com"
        (self.t / "token").write_text(TOKEN)
        self.assertIn("refusing to send the token", self.run_("check", "ada/DoodleOS").stderr)

    @unittest.skipUnless(shutil.which("shasum"), "needs shasum")
    def test_downloads(self):
        """The whole command, in a UTF-8 terminal: both ISOs, their checksums and the two scripts; a damaged ISO isn't sent."""
        os_, isos = self.t / "os", self.t / "isos"
        for d in (os_ / "packaging", os_ / "install", isos):
            d.mkdir(parents=True)
        for f in ("packaging/publish-github.sh", "packaging/github-release.py", "install/from-windows.ps1", "install/from-linux.sh"):
            shutil.copy(ROOT / f, os_ / f)
        conf = os_ / "packaging" / "release.conf"
        conf.write_text("GITHUB_REPO=ada/DoodleOS\nRELEASE=1.0\nVERSION=1.02\nSITE_URL=https://example.com/\n")
        for a in ("amd64", "arm64"):
            iso = isos / f"doodleos-1.0-{a}.iso"
            iso.write_bytes(a.encode() * 1000)
            (isos / (iso.name + ".sha256")).write_text(f"{hashlib.sha256(iso.read_bytes()).hexdigest()}  {iso.name}\n")
        run = lambda: subprocess.run(["/bin/sh", str(os_ / "packaging" / "publish-github.sh"), "downloads", str(isos)],
                                     env={**self.env, "LC_ALL": "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"}, capture_output=True, text=True)
        r = run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.s.releases[0]["draft"])
        self.assertEqual(sorted(self.s.assets), ["doodleos-1.0-amd64.iso", "doodleos-1.0-amd64.iso.sha256", "doodleos-1.0-arm64.iso",
                                                 "doodleos-1.0-arm64.iso.sha256", "from-linux.sh", "from-windows.ps1"])
        self.s.log.clear()
        (isos / "doodleos-1.0-arm64.iso").write_bytes(b"damaged")
        r = run()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("doesn't match", r.stderr)
        self.assertEqual(self.s.log, [])
        conf.write_text("GITHUB_REPO=ada/DoodleOS\nRELEASE=1.0\n")          # stopping on an unset variable is a failure too
        self.assertNotEqual(run().returncode, 0)

    @unittest.skipUnless(shutil.which("git") and shutil.which("awk"), "needs git")
    def test_source(self):
        """An empty repository gets one commit, the same source isn't sent twice, and somebody else's repository stays as it was."""
        os_ = self.t / "os"
        (os_ / "packaging").mkdir(parents=True)
        for f in ("publish-github.sh", "github-release.py"):
            shutil.copy(ROOT / "packaging" / f, os_ / "packaging" / f)
        (os_ / "packaging" / "release.conf").write_text("GITHUB_REPO=ada/DoodleOS\nRELEASE=1.0\nVERSION=1.02\nSITE_URL=https://example.com/\nDEV_SITE_URL=https://dev.example.com/\nDOWNLOADS_URL=https://example.com/d\n")
        (os_ / "docs" / "front").mkdir(parents=True)
        (os_ / "docs" / "front" / "page.md").write_text("# %%VERSION%% %%REPO%% %%SITE%%/x\n%%NEWS%%\n")
        (os_ / "docs" / "CHANGELOG.md").write_text("# Changelog\n\n" + "".join(f"## DoodleOS 1.0{n}\n\n* new {n}\n\n" for n in (4, 3, 2, 1)) + "## The SDK\n\nsdk\n")
        fake = os_ / "packaging" / "publish-source.sh"
        fake.write_text('#!/bin/sh\nmkdir -p "$2/os/packaging"; echo old > "$2/README.md"; echo x > "$2/os/packaging/release.conf"; echo "2 files"\n')
        fake.chmod(0o755)
        git = lambda *a, d=self.t: subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True, text=True).stdout
        git("init", "-q", "--bare", "up.git")
        env = {**self.env, "GITHUB_GIT_URL": str(self.t / "up.git")}
        run = lambda: subprocess.run(["sh", str(os_ / "packaging" / "publish-github.sh"), "source"], env=env, capture_output=True, text=True)
        r = run()
        self.assertEqual(r.returncode, 0, r.stderr)
        up = self.t / "up.git"
        self.assertEqual(git("show", "main:README.md", d=up), "# 1.02 https://github.com/ada/DoodleOS https://example.com/x\n" +
                         "\n\n".join(f"### DoodleOS 1.0{n}\n\n* new {n}" for n in (4, 3, 2)) + "\n")
        self.assertRegex(git("log", "main", "--format=%an %ae", d=up), r"^DoodleOS noreply@")
        self.assertIn("up to date", run().stdout)
        self.assertEqual(len(re.findall("commit", git("log", "main", d=up))), 1)
        git("init", "-q", "-b", "main", "other")
        (self.t / "other" / "theirs.txt").write_text("mine")
        git("add", "-A", d=self.t / "other")
        git("-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "x", d=self.t / "other")
        env["GITHUB_GIT_URL"] = str(self.t / "other")
        self.assertIn("holds something else", run().stderr)


if __name__ == "__main__":
    unittest.main()
