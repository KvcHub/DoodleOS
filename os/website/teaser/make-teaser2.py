#!/usr/bin/env python3
"""The DoodleOS 2.0 teaser, the quiet one: it shows almost nothing, on purpose.

  make-teaser2.py CLIPS_DIR STARTUP.wav OUT.mp4 [--small] [--from SEC --to SEC] [--still SEC,SEC,...]

  1. In the dark: someone types, then four soft flashes of colour.
  2. A pen draws a desktop on paper. It never turns real: the drawing glows and the camera falls into it.
  3. The beat: only split-second, blurred, dimmed glimpses, and two lines of words.
  4. Silence, the start-up drawing, "2.0", the date.

It reuses make-teaser.py (the typing, the drawing, the music, the ending); only the middle is new.
--still writes PNG frames instead of a film (for checking)."""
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
W, H, K, FPS = T.W, T.H, T.K, T.FPS
DARK, INK, YELLOW, PAPER = T.DARK, T.INK, T.YELLOW, T.PAPER
clamp, seg, ease, lerp = T.clamp, T.seg, T.ease, T.lerp
BEAT, MUSIC_AT = T.BEAT, T.MUSIC_AT

# ---------------------------------------------------------------- the times
T.CUT = CUT = 29.5
T.LOGO_AT = LOGO_AT = 30.3
T.TWO_AT = 33.9
T.DATE_AT = 35.5
T.LEN = LEN = 41.0
T.SHOTS = []
T.PHONE_AT = -10.0                                    # no phone section (its whooshes fall before the start)

# ---------------------------------------------------------------- soft pictures
def box(a, r, axis):
    c = np.cumsum(np.pad(a, [(r + 1, r) if i == axis else (0, 0) for i in range(a.ndim)], mode="edge"), axis=axis)
    n = a.shape[axis]
    return (np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis) - np.take(c, np.arange(n), axis=axis)) / (2 * r + 1)

def soft(cr, name, f, cam, alpha=1.0, r=6, dim=0.5, tint=0.0):
    """A recording through a camera, out of focus: drawn 192 pixels wide (whatever the film's size), blurred
    three times (nearly a Gaussian, r in those pixels), then blown up in two steps."""
    sw, sh = 192, 108
    small = cairo.ImageSurface(cairo.FORMAT_RGB24, sw, sh)
    c = cairo.Context(small)
    c.scale(sw / W, sh / H)
    T.view(c, T.clips.get(name, f), cam)
    small.flush()
    px = np.ndarray((sh, sw, 4), np.uint8, small.get_data()).astype(np.float32)
    for _ in range(3):
        px = box(box(px, r, 0), r, 1)
    np.ndarray((sh, sw, 4), np.uint8, small.get_data())[:] = np.clip(px, 0, 255).astype(np.uint8)
    small.mark_dirty()
    mid = cairo.ImageSurface(cairo.FORMAT_RGB24, sw * 4, sh * 4)
    m = cairo.Context(mid)
    m.scale(4, 4)
    m.set_source_surface(small, 0, 0)
    m.get_source().set_filter(cairo.FILTER_BILINEAR)
    m.paint()
    cr.save()
    cr.scale(W / (sw * 4), H / (sh * 4))
    cr.set_source_surface(mid, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_BILINEAR)
    cr.paint_with_alpha(alpha)
    cr.restore()
    if dim:
        cr.set_source_rgba(0, 0, 0, dim * alpha)
        cr.paint()

# ---------------------------------------------------------------- 1. in the dark
T.FLASHES = FLASHES = [(6.5, "photos", 300, (720, 500, 420)), (7.4, "look", 180, (840, 420, 300)),
                       (8.3, "widgets", 207, (1060, 300, 260)), (9.2, "photos", 410, (720, 500, 320))]
_act1 = T.act1

def act1(cr, t):
    T.FLASHES = []
    _act1(cr, t)                                      # the typing
    T.FLASHES = FLASHES
    for at, name, f, (cx, cy, w) in FLASHES:
        d = t - at
        if 0 <= d < 0.22:
            soft(cr, name, f + d * FPS, (cx, cy, w * (1 - 0.15 * d)), (1 - d / 0.22) ** 0.7, r=4, dim=0.35)
            T.vignette(cr, 0.12, 0.6, 0.9)
    T.grain(cr, t, 0.07)

# ---------------------------------------------------------------- 2. the drawing, glowing
FALL = 20.9                                           # the camera is inside the drawing; then white, then the beat

def cam(t):
    if t < T.REAL_AT:
        return T.cam2(t)
    c0 = T.cam2(T.REAL_AT - 1e-3)
    p = seg(t, T.REAL_AT, FALL + 0.5)
    p = p ** 2.6                                      # slow at first, then falling in
    return (c0[0] + (720 - c0[0]) * p, c0[1] + (440 - c0[1]) * p, c0[2] * (1 - p) + 70 * p)

def act2(cr, t):
    if t >= MUSIC_AT:
        return act3(cr, t)
    c = cam(t)
    cr.set_source_rgb(*PAPER)
    cr.paint()
    cr.set_source_surface(T.paper_grain(), 0, 0)
    cr.paint_with_alpha(0.5)
    s = W / c[2]
    cr.save()
    cr.translate(W / 2, H / 2)
    cr.scale(s, s)
    cr.translate(-c[0], -c[1])
    tip = T.drawing(cr, t, 1.0)
    cr.restore()
    if t < T.PEN_OFF + 0.6:                           # the pen, as in the first teaser
        if tip is None:
            last = [st for st in T.STROKES if st[0] <= t]
            tip = last[-1][2][0][-1] if last else T.STROKES[0][2][0][0]
        x, y = W / 2 + (tip[0] - c[0]) * s, H / 2 + (tip[1] - c[1]) * s
        come = 1 - ease(seg(t, T.DRAW_AT - 0.3, T.DRAW_AT + 0.15))
        go = ease(seg(t, T.PEN_OFF, T.PEN_OFF + 0.6))
        T.the_pen(cr, x + (come + go) * 900 * K, y - (come + go) * 520 * K, t)
    glow = seg(t, T.REAL_AT + 0.5, FALL + 0.4)        # light from inside the drawn screen
    if glow > 0:
        g = cairo.RadialGradient(W / 2, H / 2, 0, W / 2, H / 2, W * (0.08 + 0.7 * glow ** 1.5))
        g.add_color_stop_rgba(0, 1, 1, 0.92, min(1, 1.4 * glow))
        g.add_color_stop_rgba(0.45, *YELLOW, 0.55 * glow)
        g.add_color_stop_rgba(1, *YELLOW, 0)
        cr.set_source(g)
        cr.paint()
        pulse = 0.5 + 0.5 * math.sin(2 * math.pi * (t - T.REAL_AT) * 1.1)   # breathing, a little
        cr.set_source_rgba(*YELLOW, 0.05 * glow * pulse)
        cr.paint()
    white = seg(t, FALL, MUSIC_AT - 0.05)
    if white > 0:
        cr.set_source_rgba(1, 1, 0.94, ease(white))
        cr.paint()
    if t < T.DRAW_AT + 0.25:                          # out of the dark
        cr.set_source_rgba(0, 0, 0, 1 - seg(t, T.DRAW_AT, T.DRAW_AT + 0.25))
        cr.paint()

# ---------------------------------------------------------------- 3. glimpses on the beat
B = lambda bar, beat: MUSIC_AT + (bar * 4 + beat) * BEAT
GLIMPSES = [  # when, how long, recording, frame, camera (points: centre and width; small = very close)
    (B(0, 2), 0.36, "photos", 300, (700, 470, 300)),
    (B(0, 3), 0.36, "look", 138, (840, 430, 300)),
    (B(1, 0), 0.36, "widgets", 107, (330, 230, 300)),
    (B(1, 2), 0.36, "layouts", 172, (720, 450, 420)),
    (B(1, 3), 0.36, "s_lock", 100, (720, 380, 340)),
    (B(2, 2), 0.36, "photos", 365, (720, 500, 280)),
    (B(2, 3), 0.36, "s_emoji", 110, (720, 560, 260)),
    (B(3, 2), 0.2, "workspace", 80, (720, 300, 400)),
    (B(3, 2.5), 0.2, "photos", 410, (720, 500, 220)),
    (B(3, 3), 0.2, "look", 236, (840, 400, 200)),
    (B(3, 3.5), 0.2, "widgets", 230, (1060, 300, 220)),
]
WORDS = [(B(2, 0), B(2, 2) - 0.1, "SOMETHING NEW"), (B(3, 0), B(3, 2) - 0.1, "IS BEING DRAWN")]
T.EXTRA_HITS = [g[0] for g in GLIMPSES]

def act3(cr, t):
    cr.set_source_rgb(0, 0, 0)
    cr.paint()
    flare = 1 - seg(t, MUSIC_AT, MUSIC_AT + 0.9)      # the white of the drawing dies away on the first beat
    if flare > 0:
        g = cairo.RadialGradient(W / 2, H / 2, 0, W / 2, H / 2, W * 0.6)
        g.add_color_stop_rgba(0, *YELLOW, 0.8 * flare ** 2)
        g.add_color_stop_rgba(1, *YELLOW, 0)
        cr.set_source(g)
        cr.paint()
    for at, length, name, f, (cx, cy, w) in GLIMPSES:
        d = t - at
        if 0 <= d < length:
            a = clamp(d / 0.03) * (1 - seg(d, length * 0.55, length)) ** 1.5
            soft(cr, name, f + d * FPS, (cx + 30 * d, cy, w * (1 - 0.25 * d)), a, r=3, dim=0.4)
            T.vignette(cr, 0.1, 0.55, 0.95)
    for a, b, s in WORDS:
        if a <= t < b:
            d = t - a
            on = clamp(d / 0.25) * (1 - seg(t, b - 0.3, b))
            flick = 0.65 if 0.06 < d < 0.1 else 1.0             # a flicker as it comes on
            T.text(cr, s, 62, 960, 560, (0.96, 0.95, 0.9), on * flick, weight=cairo.FONT_WEIGHT_NORMAL, spacing=24)
            cr.set_source_rgba(*YELLOW, 0.8 * on)               # a thin line under it, drawing itself
            p = ease(seg(d, 0.1, 0.9))
            cr.set_line_width(3 * K)
            cr.move_to((960 - 220 * p) * K, 600 * K)
            cr.line_to((960 + 220 * p) * K, 600 * K)
            cr.stroke()
    T.grain(cr, t, 0.08)

T.act1, T.act2, T.act3 = act1, act2, act3

def main():
    if "--still" in sys.argv:
        out = Path(T.OUT)
        out.mkdir(parents=True, exist_ok=True)
        for s in sys.argv[sys.argv.index("--still") + 1].split(","):
            T.frame(float(s)).write_to_png(str(out / f"t{float(s):05.2f}.png"))
        return
    t0, t1 = T.opt("--from", 0.0), T.opt("--to", LEN)
    with tempfile.TemporaryDirectory() as tmp:
        snd = Path(tmp) / "sound.wav"
        T.sound(snd)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                               "-ss", f"{t0}", "-i", str(snd), "-c:v", "libx264", "-preset", "slow" if not T.SMALL else "veryfast",
                               "-crf", "18" if not T.SMALL else "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
                               "-af", "volume=0.92", "-movflags", "+faststart", "-shortest", str(T.OUT)], stdin=subprocess.PIPE)
        for f in range(int(t0 * FPS), int(t1 * FPS)):
            ff.stdin.write(T.frame(f / FPS).get_data())
        ff.stdin.close()
        if ff.wait():
            sys.exit("ffmpeg failed")
    print(T.OUT)

if __name__ == "__main__":
    main()
