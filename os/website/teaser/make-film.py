#!/usr/bin/env python3
"""The long DoodleOS 2.0 film (about three minutes): the teaser grown into a full tour.

  make-film.py CLIPS_DIR STARTUP.wav OUT.mp4 [--small] [--from SEC --to SEC]

  1. The teaser's opening: the typing in the dark, then the pen drawing the desktop until it's real.
  2. The teaser's beat: Photos, colours, layouts, widgets, workspaces.
  3. Eight chapters, each with a title card and real recordings of what's new, with a caption for each.
  4. Why DoodleOS, and DoodleOS next to Windows 11 and macOS.
  5. The teaser's ending: a fast montage, silence, the start-up drawing, "2.0", the date.

It reuses make-teaser.py (its drawing, music and ending) and needs the same things, plus the feature recordings
(s_*.mp4) made with the test machine. Frame numbers below belong to those recordings."""
import importlib.util
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("teaser", HERE / "make-teaser.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
cairo, np = T.cairo, T.np
W, H, K, FPS, PX = T.W, T.H, T.K, T.FPS, T.PX
DARK, INK, YELLOW, PAPER = T.DARK, T.INK, T.YELLOW, T.PAPER
clamp, seg, ease, lerp = T.clamp, T.seg, T.ease, T.lerp
def mix(a, b, p):
    return a + (b - a) * p
BAR = 4 * T.BEAT                                     # 2 seconds

# ---------------------------------------------------------------- the chapters
WIN = (720, 450, 1300)                               # a window in the middle of the screen
SET = (790, 425, 1150)                                # the page side of Settings
def win(c, push=0.92):
    return (c, (c[0], c[1], c[2] * push))
CHAPTERS = [  # title, line under it, shots: (recording, first frame, seconds, speed, camera start, camera end, caption)
    ("Let it do the work.", "The AI and the tools around it", [
        ("s_jobs", 95, 3, 1, *win(WIN), "Jobs: say what you want done, see every change first, undo it in one click"),
        ("s_spotlight", 76, 2.5, 1, *win((720, 300, 900)), "Spotlight: apps, settings, files, sums and the AI"),
        ("s_commands", 72, 2.5, 1, *win((720, 300, 900)), "Super + K: everything DoodleOS can do"),
    ]),
    ("Your desktop, your way.", "Little things that add up", [
        ("s_capture", 58, 3, 1, (720, 450, 1440), (720, 470, 1300), "Screenshots and recordings of an area, a window or the screen"),
        ("s_bell", 72, 2, 1, *win((1150, 260, 720)), "Super + N: the notifications you missed"),
        ("s_control", 72, 2, 1, *win((1150, 260, 720)), "Control Center: Wi-Fi, sound, focus modes and dark mode"),
        ("s_emoji", 72, 3, 1, *win((720, 560, 820)), "Super + . : emoji and symbols"),
    ]),
    ("Your phone. Your computers.", "Doodle Phone Connect, Sync and backups", [
        ("PHONE", 0, 4, 1, None, None, None),
        ("s_settings", 630, 2, 0.5, *win(SET), "Sync: make another computer the same, over your own network"),
        ("s_settings", 692, 2, 0.5, *win(SET), "Backups to a USB drive that run by themselves"),
    ]),
    ("Plan the days.", "New apps for every day", [
        ("s_calendar", 85, 2, 1, *win(WIN), "Calendar, with repeats and reminders"),
        ("s_pad", 100, 4, 2, *win(WIN), "Doodle Pad, for drawing and handwriting"),
        ("s_maps", 85, 2, 1, *win(WIN), "Maps that work without the internet"),
        ("s_scanner", 85, 2, 1, *win(WIN), "Print & Scan: paper into a PDF you can search"),
    ]),
    ("Keep your secrets.", "Safe, and private by default", [
        ("s_passwords", 85, 2, 1, *win(WIN), "Passwords, locked with one password only you know"),
        ("s_lock", 58, 4, 1.8, (720, 450, 1440), (720, 450, 1240), "A new lock screen. Unlock with your fingerprint or your face"),
        ("s_admin", 30, 2.5, 1.6, *win((720, 470, 820)), "Changes to the system always ask first"),
        ("s_settings", 962, 2, 0.5, *win(SET), "Fingerprint & Face: both stay on this computer"),
        ("s_settings", 305, 1.5, 0.5, *win(SET), "App Permissions: take away what an app may use"),
    ]),
    ("Go back in time.", "Nothing is a dead end", [
        ("s_settings", 92, 3, 0.5, *win(SET), "Go Back: the whole computer as it was an hour ago. Your files stay"),
        ("s_versions", 85, 3, 1, *win(WIN), "Older Versions of every file, kept every hour"),
    ]),
    ("For everybody.", "Families, gamers, and every kind of computer", [
        ("s_settings", 160, 2, 0.5, *win(SET), "Family: screen time, bedtime and app limits"),
        ("s_settings", 482, 2, 0.5, *win(SET), "Accessibility: a screen reader, zoom, bigger text"),
        ("s_settings", 545, 2, 0.5, *win(SET), "Battery health and a low-power mode"),
        ("s_settings", 245, 2, 0.5, *win(SET), "Gaming: Steam on Intel and AMD PCs, and which games work"),
        ("s_settings", 432, 2, 0.3, *win(SET), "Check This Computer: does everything in it work?"),
        ("s_settings", 1022, 2, 0.5, *win(SET), "Health: what needs a look, in plain words"),
        ("s_settings", 1112, 2, 0.5, *win(SET), "A guest account that forgets everything, and kiosk mode"),
    ]),
    ("Moving in.", "Bring everything with you", [
        ("s_mover", 85, 3, 1, *win(WIN), "Bring Your Things: files, pictures and bookmarks from Windows, a Mac or Linux"),
        ("s_store", 90, 3, 1, *win(WIN), "One App Store, where developers can publish their own apps too"),
        ("s_whatsnew", 90, 2, 1, *win(WIN), "And a lot more. It's all in What's New"),
    ]),
]
REASONS = [("Free", "No ads, no subscription, no account"), ("No USB stick", "Install it from Windows or Linux"),
           ("One shortcut", "Super + Space finds anything"), ("Safe from the start", "Antivirus, sandboxes, firewall"),
           ("Undo any update", "Two clicks, every time"), ("A private AI", "It runs on your computer"),
           ("Your apps", "Thousands, and many Windows programs"), ("Older PCs too", "Most from the last ten years")]
ROWS = [("Price", "Free", "Paid licence", "Only with a Mac"),
        ("Runs on", "Most PCs, last 10 years", "TPM 2.0, mostly 2018+", "Macs only"),
        ("Account to set up", "None", "Microsoft account", "Optional"),
        ("Undo an update", "Any, in two clicks", "Some; big ones 10 days", "No simple way"),
        ("Built-in AI", "On your computer", "Mostly online", "Mac and Apple's servers"),
        ("Virus protection", "Built in", "Built in", "Built in"),
        ("Install", "No USB stick needed", "USB stick or installer", "Comes on the Mac"),
        ("Source code", "Open, on GitHub", "Closed", "Partly open")]

# ---------------------------------------------------------------- the timeline
CH_AT = 35.5                                         # the teaser's beat section ends here (a bar line)
plan, t = [], CH_AT                                  # (start, end, kind, data)
for ci, (title, sub, shots) in enumerate(CHAPTERS):
    plan.append((t, t + BAR, "title", (ci, title, sub)))
    t += BAR
    for s in shots:
        plan.append((t, t + s[2], "shot", s))
        t += s[2]
    t = CH_AT + math.ceil((t - CH_AT) / BAR - 1e-6) * BAR   # every chapter ends on a bar line
WHY_AT = t
WHY_LEN = BAR + len(REASONS) * T.BEAT * 2 + BAR      # title, a reason every beat pair, a hold
VS_AT = WHY_AT + WHY_LEN
VS_LEN = BAR + len(ROWS) * 3 * T.BEAT + 2 * BAR          # title, a row every 1.5 s, the fair note
MONTAGE_AT = VS_AT + VS_LEN
MONTAGE_AT = CH_AT + math.ceil((MONTAGE_AT - CH_AT) / BAR) * BAR
CUT = MONTAGE_AT + BAR
LOGO_AT, TWO_AT, DATE_AT = CUT + 0.8, CUT + 4.4, CUT + 6.0
LEN = DATE_AT + 5.5

# the teaser's own parts follow the film's times
T.MONTAGE_AT, T.CUT, T.LOGO_AT, T.TWO_AT, T.DATE_AT, T.LEN = MONTAGE_AT, CUT, LOGO_AT, TWO_AT, DATE_AT, LEN
T.BREAKS = {int(round((a - T.MUSIC_AT) / BAR)) for a, b, kind, _ in plan if kind == "title"} | \
           {int(round((x - T.MUSIC_AT) / BAR)) for x in (WHY_AT, VS_AT)}
T.EXTRA_HITS = [a for a, b, kind, _ in plan if kind == "shot"]
for a, b, kind, s in plan:
    if kind == "shot" and s[0] == "PHONE":
        T.PHONE_AT = a

# ---------------------------------------------------------------- drawing helpers
def font(cr, size, weight=cairo.FONT_WEIGHT_BOLD):
    cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, weight)
    cr.set_font_size(size * K)

def left(cr, s, size, x, y, color, alpha=1.0, weight=cairo.FONT_WEIGHT_BOLD):
    font(cr, size, weight)
    cr.set_source_rgba(*color, alpha)
    cr.move_to(x * K, y * K)
    cr.show_text(s)
    return cr.text_extents(s).x_advance / K

def width(cr, s, size, weight=cairo.FONT_WEIGHT_BOLD):
    font(cr, size, weight)
    return cr.text_extents(s).x_advance / K

def underline(cr, x0, x1, y, p, color=YELLOW, lw=14, seed=0):
    """A marker line that draws itself from left to right (p from 0 to 1)."""
    if p <= 0:
        return
    pts = T.wobbly([(x0, y), (x1, y - 4)], seed, amp=2.5)
    n = max(2, int(len(pts) * p))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(pts[0][0] * K, pts[0][1] * K)
    for x, y2 in pts[1:n]:
        cr.line_to(x * K, y2 * K)
    cr.set_source_rgba(*color, 0.95)
    cr.set_line_width(lw * K)
    cr.stroke()

def caption(cr, s, a):
    """The name of what's on screen, in a dark pill at the bottom."""
    if a <= 0:
        return
    size = 30
    w = width(cr, s, size, cairo.FONT_WEIGHT_NORMAL)
    x, y, h = 960 - w / 2 - 28, 960, 64
    T.rounded(cr, x * K, y * K, (w + 56) * K, h * K, 32 * K)
    cr.set_source_rgba(*DARK, 0.82 * a)
    cr.fill()
    left(cr, s, size, 960 - w / 2, y + 42, PAPER, a, cairo.FONT_WEIGHT_NORMAL)

# ---------------------------------------------------------------- the parts
def title_card(cr, t, a, data):
    ci, title, sub = data
    d = t - a
    cr.set_source_rgb(*DARK)
    cr.paint()
    T.grain(cr, t, 0.06)
    al = clamp(d / 0.25) * clamp((BAR - d) / 0.2)
    left(cr, f"{ci + 1:02d}", 26, 960 - width(cr, f"{ci + 1:02d}", 26) / 2, 400, YELLOW, al * 0.9)
    w = width(cr, title, 96)
    x = 960 - w / 2
    underline(cr, x - 10, x + w + 10, 560, ease(seg(d, 0.2, 0.9)), seed=ci + 3, lw=22)
    left(cr, title, 96, x, 545, PAPER, al)
    ws = width(cr, sub, 30, cairo.FONT_WEIGHT_NORMAL)
    left(cr, sub, 30, 960 - ws / 2, 640, PAPER, al * 0.6 * clamp((d - 0.4) / 0.3), cairo.FONT_WEIGHT_NORMAL)

def shot(cr, t, a, b, s):
    name, f0, length, speed, c0, c1, cap = s
    d = t - a
    if name == "PHONE":
        T.phone_section(cr, t)
        T.vignette(cr, 0.35, 0.85, 0.2)
        return
    cr.set_source_rgb(*DARK)
    cr.paint()
    T.view(cr, T.clips.get(name, f0 + d * FPS * speed), lerp(c0, c1, ease(seg(t, a, b))), blur=0.09 * (1 - d * FPS / 3) if d * FPS < 3 else 0)
    T.vignette(cr, 0.35, 0.85, 0.2)
    caption(cr, cap, clamp((d - 0.15) / 0.2) * clamp((b - t) / 0.15))

def why(cr, t):
    d = t - WHY_AT
    cr.set_source_rgb(*PAPER)
    cr.paint()
    T.grain(cr, t, 0.05)
    al = clamp(d / 0.3) * clamp((WHY_LEN - d) / 0.3)
    w = width(cr, "Why DoodleOS?", 88)
    up = ease(seg(d, BAR - 0.6, BAR))             # the title moves up to make room for the reasons
    y = mix(560, 190, up)
    size = mix(88, 64, up)
    w = width(cr, "Why DoodleOS?", size)
    underline(cr, 960 - w / 2 - 8, 960 + w / 2 + 8, y + 14, ease(seg(d, 0.3, 1.0)), seed=21, lw=20 * mix(1, 0.75, up))
    left(cr, "Why DoodleOS?", size, 960 - w / 2, y, INK, al)
    for i, (big, small) in enumerate(REASONS):
        at = BAR + i * T.BEAT * 2
        p = ease(seg(d, at, at + 0.35))
        if p <= 0:
            continue
        col, row = i % 4, i // 4
        x, y0 = 150 + col * 415, 300 + row * 330 + (1 - p) * 40
        T.rounded(cr, x * K, y0 * K, 385 * K, 290 * K, 28 * K)
        cr.set_source_rgba(1, 1, 1, 0.92 * p * al)
        cr.fill_preserve()
        cr.set_source_rgba(*INK, 0.10 * p * al)
        cr.set_line_width(2 * K)
        cr.stroke()
        cr.arc((x + 60) * K, (y0 + 70) * K, 26 * K, 0, 2 * math.pi)
        cr.set_source_rgba(*YELLOW, p * al)
        cr.fill()
        tick = ease(seg(d, at + 0.15, at + 0.45))
        if tick > 0:
            pts = [(x + 47, y0 + 71), (x + 57, y0 + 81), (x + 75, y0 + 59)]
            cr.move_to(pts[0][0] * K, pts[0][1] * K)
            cr.line_to(pts[1][0] * K, pts[1][1] * K)
            if tick > 0.4:
                k2 = (tick - 0.4) / 0.6
                cr.line_to((pts[1][0] + (pts[2][0] - pts[1][0]) * k2) * K, (pts[1][1] + (pts[2][1] - pts[1][1]) * k2) * K)
            cr.set_source_rgba(*INK, al)
            cr.set_line_width(5 * K)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.stroke()
        left(cr, big, 34, x + 34, y0 + 160, INK, p * al)
        wrap(cr, small, 24, x + 34, y0 + 205, 330, (*INK,), 0.7 * p * al)

def wrap(cr, s, size, x, y, maxw, color, a, weight=cairo.FONT_WEIGHT_NORMAL):
    words, line, yy = s.split(), "", y
    for wd in words:
        trial = (line + " " + wd).strip()
        if width(cr, trial, size, weight) > maxw and line:
            left(cr, line, size, x, yy, color, a, weight)
            line, yy = wd, yy + size * 1.35
        else:
            line = trial
    if line:
        left(cr, line, size, x, yy, color, a, weight)

def versus(cr, t):
    d = t - VS_AT
    cr.set_source_rgb(*PAPER)
    cr.paint()
    T.grain(cr, t, 0.05)
    al = clamp(d / 0.3) * clamp((VS_LEN - d) / 0.3)
    head = "DoodleOS, Windows and macOS"
    w = width(cr, head, 56)
    left(cr, head, 56, 960 - w / 2, 120, INK, al)
    underline(cr, 960 - w / 2, 960 + w / 2, 134, ease(seg(d, 0.2, 0.9)), seed=31, lw=16)
    cols = [(150, 380), (540, 420), (970, 400), (1380, 400)]  # x, width
    top, rh = 190, 86
    hp = ease(seg(d, 0.5, 1.0))
    T.rounded(cr, cols[1][0] * K, (top - 6) * K, (cols[1][1] - 20) * K, (rh * (len(ROWS) + 1) + 12) * K, 22 * K)
    cr.set_source_rgba(*YELLOW, 0.35 * hp * al)
    cr.fill()
    for name, (x, cw) in zip(["", "DoodleOS", "Windows 11", "macOS"], cols):
        if name:
            left(cr, name, 34, x + 22, top + 52, INK, hp * al)
    for i, row in enumerate(ROWS):
        at = BAR + i * 3 * T.BEAT
        p = ease(seg(d, at, at + 0.4))
        if p <= 0:
            continue
        y = top + rh * (i + 1)
        cr.rectangle(150 * K, (y + 2) * K, 1620 * K, 1.5 * K)
        cr.set_source_rgba(*INK, 0.12 * p * al)
        cr.fill()
        left(cr, row[0], 27, cols[0][0] + 10, y + 52, INK, p * al)
        left(cr, row[1], 28, cols[1][0] + 22, y + 52, INK, p * al)
        for j in (2, 3):
            q = ease(seg(d, at + 0.25 * (j - 1), at + 0.25 * (j - 1) + 0.35))
            left(cr, row[j], 27, cols[j][0] + 22, y + 52, INK, 0.62 * q * al, cairo.FONT_WEIGHT_NORMAL)
    note_at = BAR + len(ROWS) * 3 * T.BEAT
    q = clamp((d - note_at) / 0.4)
    if q > 0:
        s1 = "To be fair: many anti-cheat games, Office, Adobe and Final Cut Pro still need Windows or a Mac."
        s2 = "Compared in December 2026."
        w1, w2 = width(cr, s1, 26, cairo.FONT_WEIGHT_NORMAL), width(cr, s2, 22, cairo.FONT_WEIGHT_NORMAL)
        left(cr, s1, 26, 960 - w1 / 2, 1000, INK, 0.75 * q * al, cairo.FONT_WEIGHT_NORMAL)
        left(cr, s2, 22, 960 - w2 / 2, 1040, INK, 0.5 * q * al, cairo.FONT_WEIGHT_NORMAL)

LINES = [(11.0, 14.6, "Every computer starts with a doodle."), (18.2, 20.9, "Ours just grew up.")]
def opening_words(cr, t):
    for a, b, s in LINES:
        if a <= t < b:
            al = clamp((t - a) / 0.4) * clamp((b - t) / 0.4)
            w = width(cr, s, 44, cairo.FONT_WEIGHT_NORMAL if s[0] == "E" else cairo.FONT_WEIGHT_BOLD)
            y = 1000
            if True:                                          # on a light band, so it reads over the drawing and the desktop
                T.rounded(cr, (960 - w / 2 - 30) * K, (y - 56) * K, (w + 60) * K, 80 * K, 40 * K)
                cr.set_source_rgba(*PAPER, 0.9 * al)
                cr.fill()
            underline(cr, 960 - w / 2, 960 + w / 2, y + 10, ease(seg(t, a + 0.2, a + 1.0)), seed=41 + len(s), lw=10)
            left(cr, s, 44, 960 - w / 2, y, INK, al, cairo.FONT_WEIGHT_NORMAL if s[0] == "E" else cairo.FONT_WEIGHT_BOLD)

def frame(t):
    if t < CH_AT:
        if t < T.ACT2_END:
            surf = T.frame(t)
            cr = cairo.Context(surf)
            opening_words(cr, t)
            return surf
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        T.act3(cairo.Context(surf), t)
        return surf
    if t >= MONTAGE_AT:
        return T.frame(t)
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    if t >= VS_AT:
        versus(cr, t)
    elif t >= WHY_AT:
        why(cr, t)
    else:
        for a, b, kind, data in plan:
            if a <= t < b:
                (title_card(cr, t, a, data) if kind == "title" else shot(cr, t, a, b, data))
                break
        else:
            cr.set_source_rgb(*DARK)
            cr.paint()
    return surf

def main():
    t0, t1 = T.opt("--from", 0.0), T.opt("--to", LEN)
    print(f"film: {LEN:.1f} s; chapters {CH_AT}-{WHY_AT:.1f}, why {WHY_AT:.1f}, versus {VS_AT:.1f}, montage {MONTAGE_AT:.1f}, logo {LOGO_AT:.1f}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        snd = Path(tmp) / "sound.wav"
        T.sound(snd)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                               "-ss", f"{t0}", "-i", str(snd), "-c:v", "libx264", "-preset", "slow" if not T.SMALL else "veryfast",
                               "-crf", "18" if not T.SMALL else "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
                               "-movflags", "+faststart", "-shortest", str(T.OUT)], stdin=subprocess.PIPE)
        for f in range(int(t0 * FPS), int(t1 * FPS)):
            ff.stdin.write(frame(f / FPS).get_data())
        ff.stdin.close()
        if ff.wait():
            sys.exit("ffmpeg failed")
    print(T.OUT)

if __name__ == "__main__":
    main()
