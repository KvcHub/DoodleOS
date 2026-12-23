#!/usr/bin/env python3
"""The DoodleOS 2.0 teaser, in the style of a game teaser: no slogans, only real footage of 2.0, a pen and a date.

  make-teaser.py CLIPS_DIR STARTUP.wav OUT.mp4 [--small] [--from SEC --to SEC]

  1. In the dark: someone types "see you on the 24th." Single frames of what's coming flash past.
  2. On paper: a pen draws the desktop. The real desktop appears under the lines and comes alive.
  3. Real 2.0, cut to the beat: Spotlight, Photos, dark mode, colours, window layouts, workspaces.
  4. Silence. The start-up drawing, the start-up sound, "2.0", the date.

CLIPS_DIR holds screen recordings of 2.0 at 2880x1800 (1440x900 at scale 2), 30 fps (wf-recorder): typing.mp4 (dark),
photos.mp4, look.mp4, layouts.mp4, workspace.mp4, widgets.mp4. The frame numbers below belong to those recordings. Everything else (the drawing, the
music, the sounds) is made here; the start-up sound is DoodleOS's own. Needs python3-cairo, python3-numpy,
fonts-inter and ffmpeg (Debian). --small makes a quick 640x360 test; --from/--to render only a part."""
import importlib.util
import math
import random
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import cairo
import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("boot", HERE.parent.parent / "packaging/make-boot-theme.py")
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)

class _Sharp:
    """The start-up drawing is made for a small screen: here it's drawn SHARP times as large, so it stays crisp."""
    SHARP = 3
    def __getattr__(self, name):
        return getattr(cairo, name)
    def ImageSurface(self, fmt, w, h):
        return cairo.ImageSurface(fmt, w * self.SHARP, h * self.SHARP)
    def Context(self, surf):
        cr = cairo.Context(surf)
        if surf.get_width() > boot.FW * 2:
            cr.scale(self.SHARP, self.SHARP)
        return cr
boot.cairo = _Sharp()

def opt(name, default):
    return float(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default

args = [a for i, a in enumerate(sys.argv[1:]) if not a.startswith("--") and sys.argv[i] not in ("--from", "--to")]
CLIPS, START_WAV, OUT = Path(args[0]), Path(args[1]), Path(args[2])
SMALL = "--small" in sys.argv
W, H = (640, 360) if SMALL else (1920, 1080)
K = W / 1920                                   # everything is laid out for 1920 wide
FPS, LEN, RATE = 30, 53.0, 48000
SW, SH = 2880, 1800                            # the recordings: 1440x900 shown twice as sharp
SIZES = {"iospad": (828, 1800)}                 # the iPhone Simulator recording
PX = 2                                         # their pixels per point; cameras below are in points
PW, PH = SW // PX, SH // PX                    # the screen in points

DARK = (0x14 / 255, 0x12 / 255, 0x06 / 255)
INK, YELLOW, PAPER = boot.INK, boot.YELLOW, boot.BG

def clamp(x):
    return max(0.0, min(1.0, x))

def seg(t, a, b):
    return clamp((t - a) / (b - a))

def ease(x):
    return x * x * (3 - 2 * x)

def lerp(a, b, p):
    return tuple(x + (y - x) * p for x, y in zip(a, b))

# ---------------------------------------------------------------- the recordings
class Clips:
    """Frames of the recordings as Cairo pictures, read in order through ffmpeg (one reader per recording)."""
    def __init__(self):
        self.readers, self.last = {}, {}

    def _open(self, name, f):
        r = self.readers.pop(name, None)
        if r:
            r[0].kill()
        while len(self.readers) >= 3:                    # a decoder holds a lot of memory: keep only a few open
            old = next(iter(self.readers))
            self.readers.pop(old)[0].kill()
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{f / FPS:.4f}", "-i", str(CLIPS / f"{name}.mp4"),
                              "-f", "rawvideo", "-pix_fmt", "bgra", "-"], stdout=subprocess.PIPE)
        self.readers[name] = [p, f]

    def get(self, name, f):
        f = max(0, int(f))
        if self.last.get(name, (None,))[0] == f:
            return self.last[name][1]
        r = self.readers.get(name)
        if not r or not (r[1] <= f < r[1] + 40):
            self._open(name, f)
            r = self.readers[name]
        cw, ch = SIZES.get(name, (SW, SH))
        size = cw * ch * 4
        data = None
        while r[1] <= f:
            chunk = r[0].stdout.read(size)
            if len(chunk) < size:                          # past the end: keep the last picture
                return self.last.get(name, (None, None))[1] or cairo.ImageSurface(cairo.FORMAT_RGB24, cw, ch)
            data = chunk
            r[1] += 1
        if data is None:
            self._open(name, f)
            return self.get(name, f)
        buf = bytearray(data)
        surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24, cw, ch, cw * 4)
        self.last[name] = (f, surf, buf)
        return surf

clips = Clips()

def view(cr, surf, cam, alpha=1.0, blur=0.0):
    """Shows a picture through a camera (cx, cy, width in points). blur > 0 smears it outwards, like a fast zoom."""
    cx, cy, w = cam
    copies = [(1.0, 1.0)] if blur <= 0 else [(1 + blur * i / 5, 0.42) for i in range(6)]
    for i, (z, a) in enumerate(copies):
        s = W / w * z / PX
        cr.save()
        cr.translate(W / 2, H / 2)
        cr.scale(s, s)
        cr.translate(-cx * PX, -cy * PX)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD if blur <= 0 else cairo.FILTER_FAST)
        cr.paint_with_alpha(alpha if i == 0 else alpha * a)
        cr.restore()

def keystrokes():
    """When each letter of typing.mp4 appears: the right end of the text moves on."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(CLIPS / "typing.mp4"), "-vf", "crop=2600:220:0:210,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, check=True)
    a = np.frombuffer(p.stdout, np.uint8).reshape(-1, 220, 2600)
    right = [(np.nonzero((fr > 140).any(axis=0))[0].max() if (fr > 140).any() else 0) for fr in a]   # light letters on dark
    out, best = [], 0
    for i, x in enumerate(right):
        if x > best + 8:
            out.append(i)
            best = x
    while len(out) > 1 and out[1] - out[0] > 20:           # something before the typing (the pointer, the cursor)
        out.pop(0)
    return out, len(a)

KEYS, TYPING_LEN = keystrokes()

# ---------------------------------------------------------------- 1. in the dark (0 - 10 s)
TYPE_AT = 1.0                                       # the typing shot
TYPE_F0 = max(0, KEYS[0] - 26)                       # its first frame: a moment before the first letter
TYPE_END = 6.2
FLASHES = [(6.5, "photos", 300, (720, 500, 760)), (7.3, "look", 75, (720, 430, 840)), (7.9, "layouts", 172, (720, 450, 1000)),
           (8.4, "widgets", 222, (1060, 280, 560)), (8.8, "photos", 365, (720, 500, 700)), (9.1, "workspace", 80, (720, 300, 800)),
           (9.35, "look", 240, (780, 360, 460)), (9.55, "photos", 410, (720, 500, 600)), (9.72, "photos", 100, (720, 220, 520))]

def flash_len(i):
    return (6 if i < 4 else 4 if i < 7 else 3) / FPS

def grain(cr, t, amount=0.10, n=160):
    rnd = np.random.default_rng(int(t * FPS) + 3)
    for x, y, a in zip(rnd.random(n) * W, rnd.random(n) * H, rnd.random(n) * amount):
        cr.set_source_rgba(1, 1, 1, a)
        cr.rectangle(x, y, 1.6 * K + 0.5, 1.6 * K + 0.5)
        cr.fill()

def vignette(cr, inner=0.15, outer=0.62, strength=1.0, color=(0, 0, 0)):
    g = cairo.RadialGradient(W / 2, H / 2, W * inner, W / 2, H / 2, W * outer)
    g.add_color_stop_rgba(0, *color, 0)
    g.add_color_stop_rgba(1, *color, strength)
    cr.set_source(g)
    cr.paint()

def act1(cr, t):
    cr.set_source_rgb(0, 0, 0)
    cr.paint()
    if TYPE_AT <= t < TYPE_END:
        d = t - TYPE_AT
        surf = clips.get("typing", TYPE_F0 + d * FPS)
        p = ease(seg(d, 0.6, 4.4))                         # close on the first word, then following the line
        w = 760 + 560 * p
        cam = (max(w / 2 + 4, 330 + 320 * p), 160, w)
        view(cr, surf, cam, ease(seg(t, TYPE_AT, TYPE_AT + 1.2)) * (1 - seg(t, TYPE_END - 0.08, TYPE_END)))
        s = W / w                                           # above the text (the editor's bar) goes dark
        y0, y1 = H / 2 + (58 - cam[1]) * s, H / 2 + (102 - cam[1]) * s
        g = cairo.LinearGradient(0, y0, 0, y1)
        g.add_color_stop_rgba(0, 0, 0, 0, 1)
        g.add_color_stop_rgba(1, 0, 0, 0, 0)
        cr.set_source(g)
        cr.rectangle(0, 0, W, y1)
        cr.fill()
        vignette(cr, 0.22, 0.7, 0.85)
    for i, (at, name, f, cam) in enumerate(FLASHES):
        if at <= t < at + flash_len(i):
            d = (t - at) * FPS
            view(cr, clips.get(name, f + d), (cam[0], cam[1], cam[2] * (1 - 0.035 * d)), blur=0.08 if d < 1 else 0)
            vignette(cr, 0.2, 0.7, 0.7)
    grain(cr, t, 0.07)

# ---------------------------------------------------------------- 2. the drawing (10 - 21 s)
DRAW_AT = 10.0
REAL_AT = 17.0                                      # photos.mp4 frame 0 is here: the empty desktop
CAM_PAPER = (720, 517, 2110)

def wobbly(pts, seed, amp=2.2, step=14):
    """A polyline made hand-drawn: points every few pixels, pushed sideways by a smooth wobble."""
    dense = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.dist((x0, y0), (x1, y1)) / step))
        for i in range(n):
            dense.append((x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n))
    dense.append(pts[-1])
    w = boot.wobble(seed, len(dense), amp)
    out = []
    for i, ((x, y), d) in enumerate(zip(dense, w)):
        a, b = dense[max(0, i - 1)], dense[min(len(dense) - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1
        out.append((x - dy / ln * d, y + dx / ln * d))
    return out

def rrect(x, y, w, h, r, over=0.06):
    pts = []
    for cx, cy, a0, (ax, ay) in ((x + w - r, y + r, -math.pi / 2, (x + r, y)), (x + w - r, y + h - r, 0, (x + w, y + r)),
                                  (x + r, y + h - r, math.pi / 2, (x + w - r, y + h)), (x + r, y + r, math.pi, (x, y + h - r))):
        pts.append((ax, ay))
        for i in range(9):
            a = a0 + math.pi / 2 * i / 8
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append(pts[0])
    n = max(2, int(len(pts) * over))
    return pts + [(px + 3, py - 2) for px, py in pts[1:n]]

def circle(cx, cy, r, turns=1.08):
    n = max(12, int(r * 1.2))
    return [(cx + r * math.cos(-2.2 + 2 * math.pi * turns * i / n), cy + r * math.sin(-2.2 + 2 * math.pi * turns * i / n)) for i in range(n + 1)]

def scribble(cx, cy, rx, ry, seed, rows=9):
    r = random.Random(seed)
    pts, left = [], True
    for i in range(rows):
        y = cy - ry + 2 * ry * i / (rows - 1)
        span = rx * math.sqrt(max(0.05, 1 - ((y - cy) / ry) ** 2))
        pts.append((cx + (-span if left else span) + r.uniform(-12, 12), y + r.uniform(-6, 6)))
        left = not left
    return pts

DOCK = [541, 599, 657, 715, 773, 831, 900]
STROKES = []                                         # (start, end, points, kind)
def stroke(a, b, pts, kind="ink", seed=None, amp=2.2):
    sd = seed if seed is not None else len(STROKES) * 7 + 1
    # three slightly different wobbles that take turns: the lines "boil" like a hand-drawn cartoon
    STROKES.append((DRAW_AT + a, DRAW_AT + b, [wobbly(pts, sd + 1000 * v, amp) for v in range(3)] if kind == "ink" else [pts], kind))

stroke(0.15, 1.15, rrect(-34, -34, PW + 68, PH + 68, 42), amp=3)                     # the screen
stroke(1.2, 1.6, [(650, PH + 34), (622, PH + 150), (520, PH + 168), (920, PH + 168), (818, PH + 150), (790, PH + 34)])   # its stand
stroke(1.65, 1.95, [(0, 33), (PW, 33)], amp=1.2)                                     # the top bar
stroke(2.0, 2.15, circle(27, 16, 9))                                                 # the menu
stroke(2.2, 2.45, rrect(126, 4, 94, 24, 10), amp=1)                                  # workspaces
for i, x in enumerate((138, 161, 184, 207)):
    stroke(2.45 + i * 0.07, 2.52 + i * 0.07, circle(x, 16, 5))
stroke(2.8, 2.95, circle(1166, 14, 7) + [(1171, 20), (1177, 26)], amp=0.6)           # search
stroke(3.0, 3.1, circle(1203, 16, 7))
stroke(3.15, 3.3, [(1257, 24), (1257, 12), (1263, 6), (1269, 12), (1269, 24), (1254, 24)], amp=0.6)   # the bell
stroke(3.35, 3.75, [(1294, 18), (1310, 10), (1322, 22), (1336, 9), (1350, 21), (1366, 10), (1380, 22), (1396, 11), (1420, 18)], amp=1)   # the clock
stroke(3.85, 4.45, rrect(506, 826, 429, 64, 20), amp=1.5)                            # the dock
for i, x in enumerate(DOCK):
    stroke(4.5 + i * 0.2, 4.68 + i * 0.2, rrect(x - 23, 835, 46, 46, 12), amp=1.1)
stroke(5.95, 6.05, [(866, 836), (866, 880)], amp=0.6)
stroke(6.15, 6.75, scribble(1270, 70, 250, 120, 3), "marker")                       # the yellow light, top right
stroke(6.75, 7.05, scribble(70, 840, 140, 60, 5, 5), "marker")                       # and bottom left
stroke(7.05, 7.25, scribble(DOCK[3], 858, 26, 22, 9, 6), "marker")                   # the App Store is yellow
stroke(7.25, 7.4, scribble(DOCK[5], 858, 26, 22, 11, 6), "marker")                   # and Settings
PEN_OFF = DRAW_AT + 7.5

def path_until(cr, pts, frac):
    return boot.polyline(cr, pts, frac)

def drawing(cr, t, alpha=1.0, upto=None):
    """The sketch in the recording's pixels (the camera is already set); returns where the pen is."""
    tip = None
    boil = int(t * FPS / 4) % 3
    for a, b, variants, kind in STROKES:
        if t < a:
            break
        pts = variants[boil % len(variants)]
        p = ease(seg(t, a, b)) if kind == "ink" else seg(t, a, b)
        cr.new_path()
        at = path_until(cr, pts, p)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        if kind == "ink":
            cr.set_source_rgba(*INK, 0.92 * alpha)
            cr.set_line_width(5.2)
        else:
            cr.set_source_rgba(*YELLOW, 0.62 * alpha)
            cr.set_line_width(34)
        cr.stroke()
        if a <= t < b:
            tip = at
    return tip

def the_pen(cr, x, y, t):
    """A yellow felt-tip pen whose tip is at x, y (output pixels)."""
    cr.save()
    cr.translate(x, y)
    cr.rotate(-0.95 + 0.05 * math.sin(t * 9))
    s = K * 1.15
    cr.scale(s, s)
    cr.set_source_rgba(0, 0, 0, 0.12)                     # its shadow on the paper
    cr.move_to(14, 18); cr.line_to(330, 30); cr.line_to(330, 62); cr.line_to(40, 40); cr.close_path(); cr.fill()
    cr.set_source_rgb(*INK)                               # the tip
    cr.move_to(0, 0); cr.line_to(30, -9); cr.line_to(30, 9); cr.close_path(); cr.fill()
    cr.set_source_rgb(0.86, 0.84, 0.78)
    cr.rectangle(30, -12, 22, 24); cr.fill()
    g = cairo.LinearGradient(0, -20, 0, 20)
    g.add_color_stop_rgb(0, 1, 0.95, 0.45); g.add_color_stop_rgb(0.5, *YELLOW); g.add_color_stop_rgb(1, 0.78, 0.7, 0.1)
    cr.set_source(g)
    boot.rounded(cr, 52, -19, 300, 38, 12); cr.fill()
    cr.set_source_rgb(*INK)
    cr.rectangle(320, -19, 10, 38); cr.fill()
    cr.restore()

def cam2(t):
    """The camera of act 2: over the paper (held by a hand), then into the screen as it comes alive."""
    hand = 1 - ease(seg(t, REAL_AT, REAL_AT + 1.5))
    paper = (CAM_PAPER[0] + hand * 6 * math.sin(t * 0.9), CAM_PAPER[1] + 10 * seg(t, DRAW_AT, REAL_AT) + hand * 5 * math.sin(t * 1.3 + 1),
             CAM_PAPER[2] - 110 * seg(t, DRAW_AT, REAL_AT))
    c = lerp(paper, (720, 330, 1150), ease(seg(t, 18.5, 19.6)))
    c = lerp(c, (720, 450, 1440), ease(seg(t, 21.15, 21.85)))
    return lerp(c, (790, 440, 1300), seg(t, 21.85, ACT2_END))

ACT2_END = 23.5

_paper = None
def paper_grain():
    """Paper fibres: soft blotches and fine specks, made once."""
    global _paper
    if _paper is None:
        rng = np.random.default_rng(11)
        fine = rng.standard_normal((H, W))
        fine = (fine + np.roll(fine, 1, 1) + np.roll(fine, 2, 1)) / 3      # fibres run a little sideways
        v = np.clip(0.5 + 0.09 * fine, 0, 1)
        a = np.zeros((H, W, 4), np.uint8)
        dark = (v < 0.5)
        a[..., 3] = (np.abs(v - 0.5) * 2 * 255 * 0.5).astype(np.uint8)
        col = np.where(dark, 0, 255).astype(np.uint8)
        for c in range(3):
            a[..., c] = (col * a[..., 3] / 255).astype(np.uint8)       # premultiplied
        buf = bytearray(a.tobytes())
        _paper = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, W, H, W * 4), buf)
    return _paper[0]

def act2(cr, t):
    cam = cam2(t)
    cr.set_source_rgb(*PAPER)
    cr.paint()
    s = W / cam[2]
    tex = 1 - seg(t, REAL_AT, REAL_AT + 1.2)
    if tex > 0:
        cr.set_source_surface(paper_grain(), 0, 0)
        cr.paint_with_alpha(0.5 * tex)
    real = seg(t, REAL_AT - 0.2, REAL_AT + 0.9)
    if real > 0:
        f = (t - REAL_AT) * FPS if t < MUSIC_AT else PHOTOS_READY + (t - MUSIC_AT) * FPS   # on the first beat: Photos, loaded
        view(cr, clips.get("photos", f), cam, ease(real), blur=0.08 if 0 <= t - MUSIC_AT < 2 / FPS else 0)
    lines = 1 - ease(seg(t, REAL_AT + 0.6, REAL_AT + 1.7))
    if lines > 0:
        cr.save()
        cr.translate(W / 2, H / 2)
        cr.scale(s, s)
        cr.translate(-cam[0], -cam[1])
        tip = drawing(cr, t, lines)
        cr.restore()
        if t < PEN_OFF + 0.6:                             # the pen, also coming in and going away
            if tip is None:
                last = [st for st in STROKES if st[0] <= t]
                tip = last[-1][2][0][-1] if last else STROKES[0][2][0][0]
            x, y = W / 2 + (tip[0] - cam[0]) * s, H / 2 + (tip[1] - cam[1]) * s
            come = 1 - ease(seg(t, DRAW_AT - 0.3, DRAW_AT + 0.15))
            go = ease(seg(t, PEN_OFF, PEN_OFF + 0.6))
            the_pen(cr, x + (come + go) * 900 * K, y - (come + go) * 520 * K, t)
    if t < DRAW_AT + 0.25:                                # out of the dark
        cr.set_source_rgba(0, 0, 0, 1 - seg(t, DRAW_AT, DRAW_AT + 0.25))
        cr.paint()

# ---------------------------------------------------------------- 3. real 2.0, to the beat (21 - 35 s)
BPM = 120
BEAT = 60 / BPM
MUSIC_AT = 21.5                                     # the first beat: Photos opens
PHOTOS_READY = 160                                  # the frame of photos.mp4 where its window has the pictures
SHOTS = [  # start, end, recording, its frame at start, camera at start, camera at end (points)
    (23.5, 25.0, "photos", 285, (720, 470, 1240), (720, 470, 1040)),
    (25.0, 25.5, "photos", 362, (720, 470, 1000), (720, 470, 940)),
    (25.5, 26.0, "photos", 405, (720, 470, 940), (720, 470, 880)),
    (26.0, 27.5, "look", 55, (720, 430, 1180), (720, 430, 1040)),
    (27.5, 28.0, "look", 138, (840, 430, 760), (840, 430, 720)),
    (28.0, 28.5, "look", 178, (880, 420, 700), (880, 420, 660)),
    (28.5, 29.0, "look", 228, (800, 440, 760), (800, 440, 720)),
    (29.0, 29.5, "look", 288, (720, 430, 980), (720, 430, 920)),
    (29.5, 31.5, "layouts", 40, (720, 420, 1440), (720, 400, 1240)),
    (31.5, 32.5, "layouts", 150, (720, 450, 1300), (720, 450, 1440)),
    (32.5, 33.5, "widgets", 107, (330, 230, 640), (330, 230, 560)),
    (33.5, 34.0, "widgets", 207, (1060, 300, 600), (1060, 300, 560)),
    (34.0, 35.0, "workspace", 80, (720, 300, 1180), (720, 330, 1000)),
    (35.0, 35.5, "workspace", 110, (720, 440, 900), (720, 440, 760)),
]
PHONE_AT = 35.5                                     # two bars of Doodle Phone Connect: the iPhone, then the web
MONTAGE_AT, MONTAGE = 39.5, [("photos", 170, (900, 450, 900)), ("photos", 410, (720, 500, 800)), ("look", 76, (720, 430, 900)),
                             ("look", 236, (840, 400, 620)), ("layouts", 175, (720, 450, 1300)), ("typing", None, (640, 160, 1300)),
                             ("widgets", 230, (1060, 300, 640)), ("photos", 100, (720, 300, 820))]
CUT = 41.5
BREAKS, EXTRA_HITS = set(), []                    # for the long film: bars without drums, and more whooshes

def place(cr, surf, src, dst, r=0.0, alpha=1.0):
    """Shows the part src (x, y, w, h in the recording's pixels) of a picture in dst (x, y, w, h on screen), corners rounded by r."""
    sx, sy, sw, sh = src
    dx, dy, dw, dh = dst
    cr.save()
    rounded(cr, dx, dy, dw, dh, r)
    cr.clip()
    cr.translate(dx, dy)
    cr.scale(dw / sw, dh / sh)
    cr.translate(-sx, -sy)
    cr.set_source_surface(surf, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.paint_with_alpha(alpha)
    cr.restore()

def rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()

def phone_body(cr, x, y, w, h, alpha=1.0):
    """A plain dark phone around a screen at x, y, w, h."""
    b = 16 * K
    cr.set_source_rgba(0, 0, 0, 0.45 * alpha)               # a soft shadow
    rounded(cr, x - b + 10 * K, y - b + 24 * K, w + 2 * b, h + 2 * b, 70 * K)
    cr.fill()
    cr.set_source_rgba(0.06, 0.06, 0.06, alpha)
    rounded(cr, x - b, y - b, w + 2 * b, h + 2 * b, 70 * K)
    cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.22 * alpha)
    cr.set_line_width(2.5 * K)
    cr.stroke()

IOS_F0, PAD_F0 = 98, 126                              # the finger moves in iospad from about 105, the pointer in phonepad from about 133
WEB_SRC = (940, 236, 1000, 1414)                      # the page in web.mp4, without the browser's bar (2x pixels)

def web_frame(d):
    """web.mp4: Connect is tapped at 72, the code is up at 88, the phone is connected at 120, a browser prompt comes at 132."""
    if d < 0.6:
        return 70 + d / 0.6 * 18
    if d < 0.9:
        return 88 + (d - 0.6) / 0.3 * 30
    return min(130, 118 + (d - 0.9) * FPS)

def phone_section(cr, t):
    cr.set_source_rgb(*DARK)
    cr.paint()
    d = t - PHONE_AT
    if d < 2 * 2 * BEAT:                                # the iPhone moves the computer's pointer
        z = 1 + 0.03 * ease(d / 2)
        sh = 880 * K * z
        sw = sh * 828 / 1800
        x, y = 330 * K - sw / 2, H / 2 - sh / 2
        phone_body(cr, x, y, sw, sh)
        place(cr, clips.get("iospad", IOS_F0 + d * FPS), (0, 0, 828, 1800), (x, y, sw, sh), 56 * K * z)
        cw, ch = 1220 * K, 1220 * K * 9 / 16 * 1.12     # the computer, close to the pointer
        cx0, cy0 = 640 * K, H / 2 - ch / 2
        srcw = (700 - 60 * ease(d / 2)) * PX
        srch = srcw * ch / cw
        place(cr, clips.get("phonepad", PAD_F0 + d * FPS), (950 * PX - srcw / 2, 420 * PX - srch / 2, srcw, srch), (cx0, cy0, cw, ch), 18 * K)
        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(2 * K)
        rounded(cr, cx0, cy0, cw, ch, 18 * K)
        cr.stroke()
        caption = "iPHONE"
    else:                                               # the web version, in any phone's browser
        d -= 2
        z = 1 + 0.04 * ease(d / 2)
        sh = 880 * K * z
        sw = sh * WEB_SRC[2] / WEB_SRC[3]
        x, y = W / 2 - sw / 2, H / 2 - sh / 2
        phone_body(cr, x, y, sw, sh)
        place(cr, clips.get("web", web_frame(d)), WEB_SRC, (x, y, sw, sh), 40 * K * z)
        caption = "WEB"
    if d < 1 / FPS:
        cr.set_source_rgba(1, 1, 1, 0.25)
        cr.paint()
    a = clamp(d / 0.2)
    if caption == "iPHONE":
        text(cr, "DOODLE PHONE CONNECT", 22, 1250, 120, PAPER, a * 0.8, spacing=7)
        text(cr, caption, 22, 330, 1040, PAPER, a * 0.6, spacing=7)
    else:
        text(cr, "DOODLE PHONE CONNECT", 22, 1610, 540, PAPER, a * 0.8, spacing=7)
        text(cr, "IN ANY BROWSER", 22, 1610, 580, PAPER, a * 0.5, spacing=7)

def act3(cr, t):
    if PHONE_AT <= t < MONTAGE_AT:
        phone_section(cr, t)
        vignette(cr, 0.35, 0.85, 0.2)
        return
    cr.set_source_rgb(*DARK)
    cr.paint()
    if t < MONTAGE_AT:
        for a, b, name, f0, c0, c1 in SHOTS:
            if a <= t < b:
                d = (t - a) * FPS
                view(cr, clips.get(name, f0 + d), lerp(c0, c1, ease(seg(t, a, b))), blur=0.09 * (1 - d / 3) if d < 3 else 0)
    else:
        i = min(len(MONTAGE) - 1, int((t - MONTAGE_AT) / (BEAT / 2)))
        name, f, (cx, cy, w) = MONTAGE[i]
        d = t - MONTAGE_AT - i * BEAT / 2
        if f is None:
            f = KEYS[-1] + 20
        view(cr, clips.get(name, f + d * FPS), (cx, cy, w * (1 - 0.18 * d)), blur=0.06 if d < 1 / FPS else 0)
        if d < 1 / FPS:
            cr.set_source_rgba(1, 1, 1, 0.3)
            cr.paint()
    vignette(cr, 0.35, 0.85, 0.2)

# ---------------------------------------------------------------- 4. the end (35 - 46 s)
LOGO_AT = 42.3
TWO_AT = 45.9
DATE_AT = 47.5

def text(cr, s, size, x, y, color, alpha=1.0, weight=cairo.FONT_WEIGHT_BOLD, spacing=0.0):
    cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, weight)
    cr.set_font_size(size * K)
    width = sum(cr.text_extents(ch).x_advance for ch in s) + spacing * K * (len(s) - 1)
    x0 = x * K - width / 2
    cr.set_source_rgba(*color, alpha)
    for ch in s:
        cr.move_to(x0, y * K)
        cr.show_text(ch)
        x0 += cr.text_extents(ch).x_advance + spacing * K

def act4(cr, t):
    cr.set_source_rgb(*PAPER)
    cr.paint()
    d = t - LOGO_AT
    frame = boot.doodle_frame(min(d, boot.INTRO_S + 1), int(d * FPS))
    s = 2.6 * K
    cr.save()
    cr.translate(W / 2 - boot.FW * s / 2, 40 * K)
    cr.scale(s / _Sharp.SHARP, s / _Sharp.SHARP)
    cr.set_source_surface(frame, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.paint()
    cr.restore()
    d = t - TWO_AT
    if d >= 0:
        pop = 1 + 0.25 * math.exp(-6 * d) * math.cos(14 * d)
        cr.save()
        cr.translate(960 * K, 790 * K)
        cr.scale(pop, pop)
        cr.translate(-960 * K, -790 * K)
        p = ease(seg(d, 0, 0.35))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(820 * K, 770 * K)
        cr.line_to((820 + 280 * p) * K, (762 - 4 * p) * K)
        cr.set_source_rgba(*YELLOW, 0.95)
        cr.set_line_width(70 * K)
        cr.stroke()
        text(cr, "2.0", 150, 960, 822, INK, clamp(d / 0.15))
        cr.restore()
    d = t - DATE_AT
    if d >= 0:
        a = clamp(d / 0.5)
        text(cr, "DECEMBER 24", 54, 960, 940, INK, a, spacing=10)
        text(cr, "doodleos.kvchub.com", 28, 960, 992, INK, a * 0.65, weight=cairo.FONT_WEIGHT_NORMAL)
    if t < LOGO_AT + 0.12:
        cr.set_source_rgba(0, 0, 0, 1 - seg(t, LOGO_AT, LOGO_AT + 0.12))
        cr.paint()

def frame(t):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    if t < DRAW_AT:
        act1(cr, t)
    elif t < ACT2_END:
        act2(cr, t)
    elif t < CUT:
        act3(cr, t)
    elif t < LOGO_AT:
        cr.set_source_rgb(0, 0, 0)
        cr.paint()
    else:
        act4(cr, t)
    fade = seg(t, LEN - 1.2, LEN)
    if fade:
        cr.set_source_rgba(*PAPER, fade)
        cr.paint()
    return surf

# ---------------------------------------------------------------- sound
def sound(path):
    n = int(LEN * RATE)
    tt = np.arange(n) / RATE
    music, fx, bed = np.zeros((n, 2)), np.zeros((n, 2)), np.zeros((n, 2))
    rng = np.random.default_rng(7)

    def add(buf, sig, at, pan=0.0, gain=1.0):
        i = int(at * RATE)
        if i >= n or i + len(sig) <= 0:
            return
        sig = sig[max(0, -i):]
        i = max(0, i)
        j = min(n, i + len(sig))
        buf[i:j, 0] += gain * sig[:j - i] * math.sqrt((1 - pan) / 2) * 1.414
        buf[i:j, 1] += gain * sig[:j - i] * math.sqrt((1 + pan) / 2) * 1.414

    def band(sig, lo, hi):
        f = np.fft.rfft(sig)
        fr = np.fft.rfftfreq(len(sig), 1 / RATE)
        f[(fr < lo) | (fr > hi)] = 0
        return np.fft.irfft(f, len(sig))

    def env(length, attack, decay):
        k = np.arange(int(length * RATE)) / RATE
        return np.minimum(1, k / max(attack, 1e-4)) * np.exp(-k * decay), k

    def kick(level=0.9):
        e, k = env(0.45, 0.002, 7)
        f = 45 + 110 * np.exp(-k * 28)
        return level * np.sin(2 * np.pi * np.cumsum(f) / RATE) * e

    def hat(level=0.12, length=0.05, decay=90):
        e, k = env(length, 0.001, decay)
        return level * band(rng.standard_normal(len(k)), 6500, 15000) * e

    def clap(level=0.35):
        e, k = env(0.25, 0.001, 18)
        s = band(rng.standard_normal(len(k)), 900, 5000) * e
        for d in (0.011, 0.022):                                   # a clap is a few hands
            s[int(d * RATE):] += 0.7 * s[:len(s) - int(d * RATE)]
        return level * s

    def boom(length=1.6, f0=110, f1=34, level=0.8):
        e, k = env(length, 0.003, 2.6)
        f = f1 + (f0 - f1) * np.exp(-k * 5)
        body = np.sin(2 * np.pi * np.cumsum(f) / RATE) * e
        crack = band(rng.standard_normal(len(k)), 200, 3000) * np.exp(-k * 20)
        return level * (body + 0.35 * crack)

    def whoosh(length=0.5, level=0.25, rev=True):
        e, k = env(length, length * 0.85 if rev else 0.01, 0 if rev else 8)
        s = band(rng.standard_normal(len(k)), 400, 6000) * (k / length) ** 2 if rev else band(rng.standard_normal(len(k)), 400, 6000) * e
        return level * s

    def key_click():
        e, k = env(0.06, 0.0005, 120)
        return 0.55 * band(rng.standard_normal(len(k)), 1500, 9000) * e + 0.4 * np.sin(2 * np.pi * 180 * k) * np.exp(-k * 90)

    def note(f, length, level, bright=0.3):
        e, k = env(length, 0.004, 3.5 / length)
        return level * e * (np.sin(2 * np.pi * f * k) + bright * np.sin(2 * np.pi * 2 * f * k) + 0.12 * np.sin(2 * np.pi * 3 * f * k))

    # 1. the dark: a room, the keys, a heartbeat, the flashes
    room = band(rng.standard_normal(n), 60, 400) * 0.05
    room_env = np.clip(tt / 1.0, 0, 1) * np.clip((DRAW_AT - tt) / 0.3, 0, 1)
    fx += (room * room_env)[:, None]
    for f in KEYS:
        at = TYPE_AT + (f - TYPE_F0) / FPS
        if TYPE_AT < at < TYPE_END:
            add(fx, key_click(), at, pan=rng.uniform(-0.25, 0.25), gain=rng.uniform(0.7, 1.0))
    sub = np.sin(2 * np.pi * 36.7 * tt) * np.clip((tt - 2) / 4, 0, 1) * np.clip((DRAW_AT - tt) / 0.2, 0, 1) * 0.16
    fx += sub[:, None]
    for i, (at, *_r) in enumerate(FLASHES):
        add(fx, whoosh(0.3, 0.16), at - 0.3)
        add(fx, boom(1.0 if i < len(FLASHES) - 1 else 2.4, 120, 34, 0.75 if i < 6 else 0.55), at)
    for at in (6.25, 7.15, 7.95):
        add(fx, boom(0.3, 70, 40, 0.35), at)
        add(fx, boom(0.3, 70, 40, 0.25), at + 0.22)

    # 2. the drawing: the pen on paper, a chord that slowly opens
    for a, b, pts, kind in STROKES:
        k = np.arange(int((b - a) * RATE)) / RATE
        speed = 0.6 + 0.4 * np.abs(np.sin(2 * np.pi * k * (7 if kind == "ink" else 5) + rng.uniform(0, 6)))
        if kind == "ink":
            s = band(rng.standard_normal(len(k)), 2500, 9000) * 0.09
        else:
            s = band(rng.standard_normal(len(k)), 700, 2600) * 0.12
        fade = np.minimum(1, np.minimum(k, k[-1] - k) / 0.02)
        add(fx, s * speed * fade, a, pan=rng.uniform(-0.3, 0.3))
    chord = [110, 164.8, 220, 246.9, 329.6]                   # A, E, A, B, E: open, unsettled
    pad = sum(np.sin(2 * np.pi * f * tt + 0.4 * np.sin(2 * np.pi * 0.13 * tt * (i + 1))) for i, f in enumerate(chord)) / len(chord)
    pad_env = np.clip((tt - DRAW_AT - 0.5) / 5, 0, 1) * 0.10 * np.clip((CUT - tt) / 0.02, 0, 1)
    bed += (pad * pad_env)[:, None]
    add(fx, whoosh(0.6, 0.15, rev=False), REAL_AT + 1.95)        # Spotlight opens

    # 3. the beat: 120 a minute, A minor, F, C, G
    bars = int((CUT - MUSIC_AT) / (4 * BEAT))
    roots = [55.0, 43.65, 65.41, 49.0]
    for bar in range(bars):
        t0 = MUSIC_AT + bar * 4 * BEAT
        last = bar == bars - 1
        for b in range(4):
            at = t0 + b * BEAT
            if not (last and b >= 2) and bar not in BREAKS:
                add(music, kick(), at)
            if b in (1, 3) and not last and bar not in BREAKS:
                add(music, clap(), at, pan=0.1)
            for h in range(2):
                add(music, hat(0.10 if h == 0 else 0.07), at + h * BEAT / 2, pan=-0.35)
            if b % 2 == 1:
                add(music, hat(0.06, 0.18, 18), at + BEAT / 2, pan=0.35)
        r = roots[bar % 4]
        for e8 in range(8 if not last else 4):
            add(bed, note(r * (2 if e8 % 4 == 3 else 1), BEAT / 2 * 0.9, 0.34, 0.5), t0 + e8 * BEAT / 2)
        if bar >= 2:                                         # a small tune on top from the third bar
            tune = [(0, 4), (1.5, 2), (2, 3), (3, 0)] if bar % 2 == 0 else [(0, 3), (1, 2), (2, 0), (3.5, 1)]
            scale = [440, 493.9, 523.3, 587.3, 659.3]
            for pos, deg in tune:
                add(bed, note(scale[deg], BEAT * 0.9, 0.08, 0.15), t0 + pos * BEAT, pan=0.25)
    roll_at = CUT - 2 * BEAT                                 # the last two beats: a roll that climbs
    for i in range(16):
        add(music, clap(0.12 + 0.25 * i / 16), roll_at + i * BEAT / 8)
    k = np.arange(int(2 * BEAT * RATE)) / RATE
    add(music, 0.12 * np.sin(2 * np.pi * np.cumsum(200 + 900 * (k / k[-1]) ** 2) / RATE) * (k / k[-1]) ** 2, roll_at)
    for a in [s[0] for s in SHOTS] + [PHONE_AT, PHONE_AT + 2] + EXTRA_HITS:
        add(fx, whoosh(0.25, 0.08), a - 0.25)
    duck = np.ones(n)                                        # the bed makes room for every kick
    for bar in range(bars):
        for b in range(4):
            i = int((MUSIC_AT + (bar * 4 + b) * BEAT) * RATE)
            k = np.arange(min(n - i, int(0.3 * RATE))) / RATE
            duck[i:i + len(k)] = np.minimum(duck[i:i + len(k)], 1 - 0.55 * np.exp(-k * 12))
    music += bed * duck[:, None]
    k = np.arange(int(2.0 * RATE)) / RATE                    # a riser into the first beat
    add(music, (band(rng.standard_normal(len(k)), 800, 8000) * 0.09 + 0.05 * np.sin(2 * np.pi * np.cumsum(120 + 500 * (k / k[-1]) ** 2) / RATE)) * (k / k[-1]) ** 2.5, MUSIC_AT - 2.0)
    add(music, boom(1.8, 120, 36, 0.8), MUSIC_AT)
    music[int(CUT * RATE):int(LOGO_AT * RATE)] = 0           # the cut: nothing at all

    # a little room around the music
    ir_len = int(0.9 * RATE)
    ir = rng.standard_normal(ir_len) * np.exp(-np.arange(ir_len) / RATE * 6) * 0.025
    for c in range(2):
        m = len(music) + ir_len
        size = 1 << (m - 1).bit_length()
        wet = np.fft.irfft(np.fft.rfft(music[:, c], size) * np.fft.rfft(np.roll(ir, c * 97), size), size)[:len(music)]
        music[:, c] += wet
    music[int(CUT * RATE):int(LOGO_AT * RATE)] = 0

    # 4. DoodleOS's own start-up sound, a soft chord, a last low hit with "2.0"
    with wave.open(str(START_WAV)) as w:
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768
        raw = raw.reshape(-1, w.getnchannels())
        if raw.shape[1] == 1:
            raw = np.repeat(raw, 2, axis=1)
        if w.getframerate() != RATE:
            idx = np.arange(0, len(raw), w.getframerate() / RATE).astype(int)
            raw = raw[idx[idx < len(raw)]]
    i = int(LOGO_AT * RATE)
    j = min(n, i + len(raw))
    fx[i:j] += raw[:j - i] * 0.9
    end_pad = sum(np.sin(2 * np.pi * f * tt) for f in (220, 277.2, 329.6, 440)) / 4
    music += (0.06 * end_pad * np.clip((tt - LOGO_AT - 1.5) / 2, 0, 1) * np.clip((LEN - tt) / 2.5, 0, 1))[:, None]
    add(fx, boom(2.5, 100, 40, 0.55), TWO_AT)
    add(fx, hat(0.05, 0.3, 10), DATE_AT)

    out = music + fx
    out = np.tanh(out * 1.1) / np.tanh(1.1)                  # gently keeps the peaks in
    out /= max(1.0, np.abs(out).max() / 0.89)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((out * 32767).astype(np.int16).tobytes())

def main():
    t0, t1 = opt("--from", 0.0), opt("--to", LEN)
    with tempfile.TemporaryDirectory() as tmp:
        snd = Path(tmp) / "sound.wav"
        sound(snd)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                               "-ss", f"{t0}", "-i", str(snd), "-c:v", "libx264", "-preset", "slow" if not SMALL else "veryfast",
                               "-crf", "18" if not SMALL else "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
                               "-movflags", "+faststart", "-shortest", str(OUT)], stdin=subprocess.PIPE)
        for f in range(int(t0 * FPS), int(t1 * FPS)):
            ff.stdin.write(frame(f / FPS).get_data())
        ff.stdin.close()
        if ff.wait():
            sys.exit("ffmpeg failed")
    print(OUT)

if __name__ == "__main__":
    main()
