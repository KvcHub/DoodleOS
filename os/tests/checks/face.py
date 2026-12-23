#!/usr/bin/env python3
"""Face login from the camera to the yes, on Linux with python3-onnxruntime, python3-pil, python3-gst-1.0 and gstreamer1.0-plugins-good.

  face.py LFW-FOLDER     (http://vis-www.cs.umass.edu/lfw; the pictures aren't part of DoodleOS)

The "camera" plays pictures one after the other: somebody turning their head is made of pictures of one person, sorted by
how far the head is turned. Runs doodle-bio and doodle-face as they are, in their test mode."""
import glob
import importlib.machinery
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[2]
MODELS = HERE / "session/root/usr/share/doodle/face"
os.environ["DOODLE_FACE_MODELS"] = str(MODELS)
LFW, W = Path(sys.argv[1]), Path(tempfile.mkdtemp())
l = importlib.machinery.SourceFileLoader("face", str(HERE / "services/bio/doodle-face"))
face = importlib.util.module_from_spec(importlib.util.spec_from_loader("face", l))
l.exec_module(face)
eyes, bad = face.Eyes(), 0

def check(what, ok, more=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", what, more, flush=True)

def people(n, least):
    """People with enough pictures, the ones with the widest turns first."""
    out = []
    for d in sorted(LFW.iterdir()):
        ps = sorted(d.glob("*.jpg"))[:60]
        if len(ps) < least:
            continue
        got = []
        for p in ps:
            a = np.array(Image.open(p).convert("RGB").resize((480, 480), Image.BICUBIC))[:, :, ::-1]
            f = eyes.find(a)
            if f and (len(f) == 1 or f[1].width < f[0].width * .5) and abs(f[0].center - 240).max() < 60:
                got.append((f[0].turn, p, eyes.know(a, f[0]), eyes.real(a, f[0])))
        if got:
            mid = np.mean([g[2] for g in got if abs(g[0]) < .12] or [got[0][2]], axis=0)
            got = [g for g in got if g[2] @ mid / np.linalg.norm(mid) > .6]       # some pictures there have the wrong name
            out.append((d.name, sorted(got, key=lambda g: g[0])))
        if len(out) >= n:
            break
    return out

def film(name, pics, each=6):
    """A folder of frames, as the camera source of doodle-face."""
    d = W / name
    d.mkdir()
    for i, p in enumerate(x for p in pics for x in [p] * each):
        im = Image.new("RGB", (640, 480), (120, 118, 110))
        im.paste(Image.open(p).convert("RGB").resize((480, 480), Image.BICUBIC), (80, 0))
        im.save(d / f"{i:04d}.jpg", quality=92)
    return f"multifilesrc location={d}/%04d.jpg loop=true caps=image/jpeg,framerate=12/1 ! jpegdec ! videoconvert ! identity sync=true"

class Bio:
    """The service in its test mode, with one film as its camera."""
    def __init__(self, src, dir_):
        for x in ("yes", "known", "tries", "face"):
            (W / "run" / x).mkdir(parents=True, exist_ok=True)
        (W / "run/known" / str(os.getuid())).touch()
        self.sock = str(W / "s")
        self.p = subprocess.Popen([sys.executable, str(HERE / "services/bio/doodle-bio")], env={**os.environ, "DOODLE_BIO_ANY": "1", "DOODLE_BIO_DIR": str(dir_), "DOODLE_BIO_RUN": str(W / "run"),
                                  "DOODLE_BIO_SOCK": self.sock, "DOODLE_BIO_FACE": str(HERE / "services/bio/doodle-face"), "DOODLE_FACE_TEST": src}, stdout=subprocess.DEVNULL)
        for _ in range(100):
            if os.path.exists(self.sock):
                break
            time.sleep(.1)
        time.sleep(.3)

    def ask(self, q):
        out = []
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(90)
            s.connect(self.sock)
            s.sendall(json.dumps(q).encode() + b"\n")
            for line in s.makefile():
                out.append(json.loads(line))
        return out

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self.p.kill()
        self.p.wait()
        os.unlink(self.sock)

def worker(q, src):
    r = subprocess.run([sys.executable, str(HERE / "services/bio/doodle-face")], input=json.dumps(q) + "\n", env={**os.environ, "DOODLE_FACE_TEST": src}, capture_output=True, text=True, timeout=120)
    if r.returncode:
        print(r.stderr[-600:])
    return [json.loads(x) for x in r.stdout.splitlines()]

who = [(n, g) for n, g in people(6, 40) if g and g[0][0] < -.30 and g[-1][0] > .30 and sum(abs(x[0]) < .08 for x in g) >= 4]
check("test people found", len(who) >= 2, ", ".join(n for n, _ in who))
(me, mine), (other, theirs) = who[0], who[1]
front = [g for g in sorted(mine, key=lambda g: abs(g[0])) if g[3] > .8]
def step(g, a, b, n=4):
    """n pictures with the head turned from a to b."""
    return [min(g, key=lambda x: abs(x[0] - t))[1] for t in np.linspace(a, b, n)]
turning = lambda g: step(g, 0, g[-1][0], 6) + step(g, g[-1][0], 0, 4) + step(g, 0, g[0][0], 6) + step(g, g[0][0], 0, 4)

r = worker({"do": "enroll"}, film("setup", [front[0][1], front[1][1]] + turning(mine)))
check("setting up", r[-1].get("end") == "yes" and len(r[-1]["known"]) >= 4, str({k: v for k, v in r[-1].items() if k != "known"}) + f" {len(r[-1].get('known', []))} looks")
check("the preview has the right size", any(len(x.get("picture", "")) == 57600 for x in r))
known = r[-1].get("known", [])
uses = [f[1] for f in front[2:5]]

Path(W / "data").mkdir()
import pwd
name = pwd.getpwuid(os.getuid()).pw_name
def conf(turn):
    (W / "data" / f"{os.getuid()}.json").write_text(json.dumps({"name": name, "known": known, "face": {"unlock": True, "turn": turn}, "finger": {}}))
def unlock(src, face_=True):
    with Bio(src, W / "data") as b:
        return b.ask({"do": "verify", "purpose": "unlock", "face": face_})

conf(False)
r = unlock(film("me", uses))
check("the right person, without turning", r[-1].get("end") == "yes", str(r[-1]))
r = unlock(film("other", step(theirs, -.1, .1, 4)))
check("somebody else", r[-1].get("end") != "yes", str(r[-1]) + str([x.get("hint") for x in r if "hint" in x][-3:]))
conf(True)
r = unlock(film("still", uses))
check("a picture that can't turn its head", r[-1].get("end") != "yes" and any(str(x.get("hint")).startswith("turn-") for x in r), str([x.get("hint") for x in r if "hint" in x][-3:]))
r = unlock(film("turns", uses[:2] + turning(mine)))
check("the right person turns the head", r[-1].get("end") == "yes", str([x.get("hint") for x in r if "hint" in x]))
r = unlock(film("swap", uses[:2] + turning(theirs)))
check("a photo first, then somebody else turns", r[-1].get("end") != "yes", str([x.get("hint") for x in r if "hint" in x][-4:]))
r = unlock(film("me2", uses), False)
check("the camera stays off until somebody is there", r == [{"end": "rest", "with": ["face"]}], str(r))
with Bio(film("me3", uses), W / "data") as b:
    check("no face for installing apps", b.ask({"do": "verify", "purpose": "admin", "face": True}) == [{"end": "none"}])
    check("no face for Passwords", b.ask({"do": "verify", "purpose": "vault", "face": True}) == [{"end": "none"}])
    (W / "run/known" / str(os.getuid())).unlink()
    check("after a start the password first", b.ask({"do": "verify", "purpose": "unlock", "face": True})[-1] == {"end": "password", "why": "restart"})
subprocess.run(["rm", "-r", str(W)], check=False)
sys.exit(bool(bad))
