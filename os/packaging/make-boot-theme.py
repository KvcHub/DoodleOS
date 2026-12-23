#!/usr/bin/env python3
"""Makes the start-up screen (plymouth theme "doodleos") into DIR: the logo picture is drawn here,
the spinner and password-box pictures come from plymouth's own "spinner" theme.
With --grub it makes the start-up menu theme for the USB stick instead (GRUB gfxmenu).
Usage: make-boot-theme.py DIR | make-boot-theme.py --grub DIR"""
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import cairo

BG = (0xF2 / 255, 0xF1 / 255, 0xE6 / 255)       # light, like the desktop and the login screen
YELLOW = (0xF5 / 255, 0xE6 / 255, 0x36 / 255)
INK = (0x40 / 255, 0x3A / 255, 0x1B / 255)
MARKER = (0xE8 / 255, 0xD5 / 255, 0x14 / 255)   # the yellow for thin lines, which the real one is too pale for here

def rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()

def logo(path, W=320, H=190, S=96, name_size=40):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    x0 = (W - S) / 2
    rounded(cr, x0, 0, S, S, S * 0.27)
    cr.set_source_rgb(*YELLOW)
    cr.fill()
    # the sun from the app icons
    cx, cy = x0 + S / 2, S / 2
    cr.set_source_rgb(*INK)
    k = S / 96
    cr.set_line_width(6 * k)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(cx, cy, 13 * k, 0, 2 * math.pi)
    cr.stroke()
    for i in range(8):
        a = i * math.pi / 4
        cr.move_to(cx + math.cos(a) * 23 * k, cy + math.sin(a) * 23 * k)
        cr.line_to(cx + math.cos(a) * 30 * k, cy + math.sin(a) * 30 * k)
        cr.stroke()
    # the name
    cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(name_size)
    ext = cr.text_extents("DoodleOS")
    cr.move_to((W - ext.x_advance) / 2, S + name_size * 1.6)
    cr.set_source_rgb(*INK)
    cr.show_text("DoodleOS")
    surf.write_to_png(str(path))

def password_box(out, W=340, H=40, cap=40):
    """The disk-password field: one rounded box, cut into lock.png (left end, with the lock)
    and entry.png (where the dots go), because plymouth draws them side by side."""
    box = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(box)
    rounded(cr, 1, 1, W - 2, H - 2, (H - 2) / 2)
    cr.set_source_rgb(1, 1, 1)
    cr.fill_preserve()
    cr.set_source_rgba(*INK, .35)
    cr.set_line_width(1.5)
    cr.stroke()
    # lock: body and shackle
    cx, cy = cap / 2 + 3, H / 2
    cr.set_source_rgb(*INK)
    rounded(cr, cx - 7, cy - 2, 14, 11, 2.5)
    cr.fill()
    cr.set_line_width(2.2)
    cr.arc(cx, cy - 4, 4.5, math.pi, 2 * math.pi)
    cr.line_to(cx + 4.5, cy - 1)
    cr.move_to(cx - 4.5, cy - 1)
    cr.line_to(cx - 4.5, cy - 4)
    cr.stroke()
    for name, x, w in (("lock.png", 0, cap), ("entry.png", cap, W - cap)):
        part = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, H)
        pc = cairo.Context(part)
        pc.set_source_surface(box, -x, 0)
        pc.paint()
        part.write_to_png(str(out / name))
    dot = cairo.ImageSurface(cairo.FORMAT_ARGB32, 12, 12)
    dc = cairo.Context(dot)
    dc.arc(6, 6, 4, 0, 2 * math.pi)
    dc.set_source_rgb(*INK)
    dc.fill()
    dot.write_to_png(str(out / "bullet.png"))

# ---- The start-up animation ---------------------------------------------------------------
# The icon draws itself like a doodle: a wobbly pen outline, marker scribbles that colour it in, the sun's
# circle, rays popping out one by one, a little bounce with sparkles, then the name with a squiggle under it.
# After that a wave runs round the rays until the login screen is ready. Lines "boil" (are redrawn with a
# slightly different wobble every few frames) the way hand-drawn cartoons do. Every frame is a picture
# (d-N.png, then the loop i-N.png); doodleos.script only picks which one to show.
FPS = 30
INTRO_S, LOOP_S = 3.5, 1.8
FW, FH = 280, 270                     # frame size
ICX, ICY, S = FW / 2, 100, 120        # icon centre and size
K = S / 96                            # the sun is drawn in the app icon's 96-unit grid
NAME_Y = 232                          # baseline of the name

def clamp01(x):
    return max(0.0, min(1.0, x))

def seg(t, a, b):
    return clamp01((t - a) / (b - a))

def smooth(t):
    return t * t * (3 - 2 * t)

def back_out(t, s=2.2):
    t -= 1
    return 1 + (s + 1) * t ** 3 + s * t ** 2

def wobble(seed, n, amp):
    """Smooth hand-drawn wobble: n offsets along a closed path."""
    import random
    r = random.Random(seed)
    p = [r.uniform(0, 2 * math.pi) for _ in range(3)]
    return [amp * (0.62 * math.sin(3 * u + p[0]) + 0.28 * math.sin(7 * u + p[1]) + 0.14 * math.sin(13 * u + p[2]))
            for u in (2 * math.pi * i / n for i in range(n))]

def square_path(seed, amp=1.3, extra=0.05):
    """The icon's rounded square as a wobbly polyline, starting near the top-left and going round
    clockwise, a little past the start like a quick pen stroke."""
    x0, y0, s, r = ICX - S / 2, ICY - S / 2, S, S * 0.27
    pts = []
    def edge(ax, ay, bx, by, nx, ny, n=24):
        for i in range(n):
            t = i / n
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t, nx, ny))
    def arc(cx, cy, a0, n=10):
        for i in range(n):
            a = a0 + math.pi / 2 * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), math.cos(a), math.sin(a)))
    edge(x0 + r, y0, x0 + s - r, y0, 0, -1); arc(x0 + s - r, y0 + r, -math.pi / 2)
    edge(x0 + s, y0 + r, x0 + s, y0 + s - r, 1, 0); arc(x0 + s - r, y0 + s - r, 0)
    edge(x0 + s - r, y0 + s, x0 + r, y0 + s, 0, 1); arc(x0 + r, y0 + s - r, math.pi / 2)
    edge(x0, y0 + s - r, x0, y0 + r, -1, 0); arc(x0 + r, y0 + r, math.pi)
    w = wobble(seed, len(pts), amp)
    out = [(x + nx * d, y + ny * d) for (x, y, nx, ny), d in zip(pts, w)]
    over = out[:int(len(out) * extra)]                   # the overshoot drifts outwards a little
    out += [(x + (x - ICX) * 0.02 * (i + 1) / len(over), y + (y - ICY) * 0.02 * (i + 1) / len(over)) for i, (x, y) in enumerate(over)]
    return out

def polyline(cr, pts, frac=1.0, closed=False):
    """Adds the first frac of a polyline to the path; returns where the pen is."""
    if frac <= 0:
        return pts[0]
    lens = [0.0]
    for a, b in zip(pts, pts[1:]):
        lens.append(lens[-1] + math.dist(a, b))
    stop = lens[-1] * frac
    cr.move_to(*pts[0])
    for i in range(1, len(pts)):
        if lens[i] >= stop:
            a = (stop - lens[i - 1]) / max(lens[i] - lens[i - 1], 1e-6)
            x, y = pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * a, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * a
            cr.line_to(x, y)
            return x, y
        cr.line_to(*pts[i])
    if closed:
        cr.close_path()
    return pts[-1]

def scribble_path(seed):
    """Back-and-forth marker strokes that colour the square in."""
    import random
    r = random.Random(seed)
    x0, x1, y, h = ICX - S / 2 - 10, ICX + S / 2 + 10, ICY - S / 2 - 6, 10.5
    pts, left = [], True
    while y < ICY + S / 2 + 14:
        pts.append(((x0 if left else x1) + r.uniform(-3, 3), y + r.uniform(-1.5, 1.5)))
        y += h
        left = not left
    return pts

def circle_path(seed, amp=0.4):
    n = 48
    w = wobble(seed + 7, n, amp)
    rad = 13 * K
    return [(ICX + (rad + d) * math.cos(-math.pi / 2 + 2 * math.pi * i / n),
             ICY + (rad + d) * math.sin(-math.pi / 2 + 2 * math.pi * i / n)) for i, d in enumerate(w)] + \
           [(ICX + rad * math.cos(-math.pi / 2 + 0.25), ICY + rad * math.sin(-math.pi / 2 + 0.25))]

def pen(cr, x, y, color):
    g = cairo.RadialGradient(x, y, 0, x, y, 11)
    g.add_color_stop_rgba(0, *color, .45)
    g.add_color_stop_rgba(1, *color, 0)
    cr.set_source(g)
    cr.arc(x, y, 11, 0, 2 * math.pi)
    cr.fill()
    cr.set_source_rgb(*color)
    cr.arc(x, y, 3.6, 0, 2 * math.pi)
    cr.fill()

def doodle_frame(t, frame, loop_t=None):
    """One frame. t: seconds into the drawing (the loop uses the finished drawing); loop_t: seconds into
    the waiting loop, or None."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, FW, FH)
    cr = cairo.Context(surf)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    seed = 11 + (frame // 3) % 3                         # line boil: a new wobble every 3 frames
    heads = []

    # a little bounce once the sun is done
    b = seg(t, 2.30, 2.80)
    scale = 1 + 0.085 * math.sin(2 * math.pi * b) * math.exp(-3.2 * b) if 0 < b < 1 else 1
    cr.save()
    cr.translate(ICX, ICY); cr.scale(scale, scale); cr.translate(-ICX, -ICY)

    sq = square_path(seed)
    fill = smooth(seg(t, 1.15, 1.40))
    pa, pb = smooth(seg(t, 0.0, 0.75)), smooth(seg(t, 0.50, 1.30))
    if fill > 0:
        polyline(cr, sq, closed=True)
        cr.set_source_rgba(*YELLOW, fill)
        cr.fill()
    if 0 < pb and fill < 1:                              # marker scribbles, kept inside the outline
        cr.save()
        polyline(cr, sq, closed=True)
        cr.clip()
        polyline(cr, scribble_path(seed), pb)
        cr.set_source_rgb(*YELLOW)
        cr.set_line_width(25)
        cr.stroke()
        cr.restore()
    if pa > 0:
        hx, hy = polyline(cr, sq, pa)
        cr.set_source_rgb(*(i + (y - i) * fill for i, y in zip(INK, YELLOW)))    # drawn with a pen; the marker covers it
        cr.set_line_width(4)
        cr.stroke()
        if pa < 1:
            heads.append((hx, hy, INK))

    pc = smooth(seg(t, 1.25, 1.75))
    if pc > 0:
        hx, hy = polyline(cr, circle_path(seed), pc)
        cr.set_source_rgb(*INK)
        cr.set_line_width(6 * K)
        cr.stroke()
        if pc < 1:
            heads.append((hx, hy, INK))

    import random
    jit = random.Random(seed * 31)
    for i in range(8):
        a = -math.pi / 2 + i * math.pi / 4
        g = back_out(seg(t, 1.65 + i * 0.06, 1.95 + i * 0.06))
        if g <= 0:
            continue
        grow, width = 1.0, 6 * K
        if loop_t is not None:                           # a wave runs round the rays while waiting
            d = (2 * math.pi * loop_t / LOOP_S - math.pi / 8 - i * math.pi / 4) % (2 * math.pi)
            d = d - 2 * math.pi if d > math.pi else d
            bump = math.cos(4 * d) ** 2 if abs(d) < math.pi / 8 else 0
            grow, width = 1 + 0.45 * bump, 6 * K * (1 + 0.15 * bump)
        r1 = 23 * K
        r2 = r1 + 7 * K * g * grow
        j = jit.uniform(-0.6, 0.6)
        cr.move_to(ICX + math.cos(a) * r1 + j, ICY + math.sin(a) * r1 - j)
        cr.line_to(ICX + math.cos(a) * r2 - j, ICY + math.sin(a) * r2 + j)
        cr.set_source_rgb(*INK)
        cr.set_line_width(width)
        cr.stroke()

    # sparkles off two corners during the bounce
    sp = seg(t, 2.35, 2.90)
    if 0 < sp < 1:
        e = smooth(sp)
        for (cx, cy), base in (((ICX + S / 2 + 4, ICY - S / 2 - 4), -math.pi / 4), ((ICX - S / 2 - 4, ICY + S / 2 + 4), 3 * math.pi / 4)):
            for k in (-1, 0, 1):
                a = base + k * 0.55
                d0, d1 = 6 + 16 * e, 6 + 16 * e + 11 * (1 - e) + 2
                cr.move_to(cx + math.cos(a) * d0, cy + math.sin(a) * d0)
                cr.line_to(cx + math.cos(a) * d1, cy + math.sin(a) * d1)
                cr.set_source_rgba(*MARKER, 1 - e * e)
                cr.set_line_width(3.2)
                cr.stroke()
    cr.restore()

    # the name, written left to right
    pn = smooth(seg(t, 2.55, 3.15))
    if pn > 0:
        cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(31)
        ext = cr.text_extents("DoodleOS")
        tx = (FW - ext.x_advance) / 2
        rise = 6 * (1 - pn)
        cr.save()
        cr.rectangle(0, 0, tx + ext.x_bearing + (ext.width + 4) * pn, FH)
        cr.clip()
        cr.move_to(tx, NAME_Y + rise)
        cr.set_source_rgb(*INK)
        cr.show_text("DoodleOS")
        cr.restore()
        if pn < 1:
            heads.append((tx + ext.x_bearing + ext.width * pn, NAME_Y - 11 + rise, INK))
        pu = smooth(seg(t, 2.95, 3.45))
        if pu > 0:
            u0, u1, uy = tx + ext.width * 0.18, tx + ext.width * 0.82, NAME_Y + 13
            w = wobble(seed + 3, 40, 0.6)
            pts = [(u0 + (u1 - u0) * i / 39, uy + 2.6 * math.sin(i / 39 * 5 * math.pi) + w[i]) for i in range(40)]
            hx, hy = polyline(cr, pts, pu)
            cr.set_source_rgb(*MARKER)
            cr.set_line_width(3.6)
            cr.stroke()
            if pu < 1:
                heads.append((hx, hy, INK))

    for hx, hy, col in heads:
        pen(cr, hx, hy, col)
    return surf

def doodle(out):
    """Writes the frames; returns (number of intro frames, number of loop frames)."""
    n_intro, n_loop = round(INTRO_S * FPS), round(LOOP_S * FPS)
    for f in range(n_intro):
        doodle_frame(f / FPS, f).write_to_png(str(out / f"d-{f + 1}.png"))
    for f in range(n_loop):
        doodle_frame(INTRO_S + 1, n_intro + f, loop_t=f / FPS).write_to_png(str(out / f"i-{f + 1}.png"))
    return n_intro, n_loop

SCRIPT = r"""# DoodleOS start-up screen (made by make-boot-theme.py). The doodle draws itself (d-N.png), then a wave
# runs round the sun (i-N.png) until the login screen takes over. No text from the system is ever shown.
Window.SetBackgroundTopColor(@BG@);
Window.SetBackgroundBottomColor(@BG@);

global.INTRO = @INTRO@;
global.LOOP = @LOOP@;
global.CX = Window.GetX() + Window.GetWidth() / 2;
global.CY = Window.GetY() + Window.GetHeight() * 0.42;

global.frames[1] = Image("d-1.png");
global.FW = global.frames[1].GetWidth();
global.FH = global.frames[1].GetHeight();
global.doodle = Sprite(global.frames[1]);
global.doodle.SetPosition(Math.Int(global.CX - global.FW / 2), Math.Int(global.CY - global.FH / 2), 1);

# Shutting down, restarting, updating: no drawing, straight to the finished doodle.
if (Plymouth.GetMode() == "boot") { global.first = 1; } else { global.first = global.INTRO; }
global.tick = 0;
global.shown = 0;
global.asks = 0;
global.state = "normal";
global.shake = 0;
global.checking = 0;
global.ready = 0;

# Pictures are loaded the first time they're needed, so the screen appears at once.
fun picture(n) {
  if (n <= global.INTRO) {
    if (!global.frames[n]) global.frames[n] = Image("d-" + n + ".png");
    return global.frames[n];
  }
  local.k = n - global.INTRO;
  if (!global.loops[k]) global.loops[k] = Image("i-" + k + ".png");
  return global.loops[k];
}

# ---- password (an encrypted disk) ----
global.DY = global.CY + global.FH / 2 + 34;
fun dialog_setup() {
  global.lock_img = Image("lock.png");
  global.entry_img = Image("entry.png");
  global.bullet_img = Image("bullet.png");
  global.BOXW = global.lock_img.GetWidth() + global.entry_img.GetWidth();
  global.lock = Sprite(global.lock_img);
  global.entry = Sprite(global.entry_img);
  global.label = Sprite();
  global.hint = Sprite();
  global.MAXB = Math.Int((global.entry_img.GetWidth() - 24) / 16);
  for (i = 0; i < global.MAXB; i++) global.dots[i] = Sprite(global.bullet_img);
  global.label.SetImage(Image.Text("Enter your password to start", 0.25, 0.227, 0.106, 1, "Inter 13"));
  global.hint.SetImage(Image.Text("That wasn't right. Try again.", 0.72, 0.16, 0.1, 1, "Inter 12"));
  global.ready = 1;
  place(0);
}

fun place(dx) {
  local.x = Math.Int(global.CX - global.BOXW / 2 + dx);
  local.y = Math.Int(global.DY);
  global.lock.SetPosition(x, y, 10);
  global.entry.SetPosition(x + global.lock_img.GetWidth(), y, 10);
  for (i = 0; i < global.MAXB; i++)
    global.dots[i].SetPosition(x + global.lock_img.GetWidth() + 10 + i * 16, y + (global.entry_img.GetHeight() - global.bullet_img.GetHeight()) / 2, 11);
  global.label.SetPosition(Math.Int(global.CX - global.label.GetImage().GetWidth() / 2), y + global.entry_img.GetHeight() + 14, 10);
  global.hint.SetPosition(Math.Int(global.CX - global.hint.GetImage().GetWidth() / 2), y + global.entry_img.GetHeight() + 40, 10);
}

fun show_dialog(o) {
  global.lock.SetOpacity(o);
  global.entry.SetOpacity(o);
  global.label.SetOpacity(o);
  if (global.asks > 1) global.hint.SetOpacity(o); else global.hint.SetOpacity(0);
}

fun bullets(count, o) {
  for (i = 0; i < global.MAXB; i++) {
    if (i < count) global.dots[i].SetOpacity(o); else global.dots[i].SetOpacity(0);
  }
}

fun password(prompt, count) {
  if (!global.ready) dialog_setup();
  if (global.state != "password") {
    global.asks = global.asks + 1;
    if (global.asks > 1) global.shake = 0.001;       # asked again: the last one was wrong
  }
  global.state = "password";
  global.checking = 0;
  global.typed = count;
  show_dialog(1);
  bullets(count, 1);
}

# The password was sent: the box stays, dimmed, while it's checked. If it isn't asked for again (it was
# right) the box goes away; if it is, it shakes.
fun normal() {
  if (global.ready && global.state == "password") {
    global.checking = 0.001;
    show_dialog(0.45);
    global.label.SetOpacity(0);
    global.hint.SetOpacity(0);
    bullets(global.typed, 0.45);
  }
  global.state = "normal";
}

Plymouth.SetDisplayPasswordFunction(password);
Plymouth.SetDisplayNormalFunction(normal);

# ---- updates ----
global.update = Sprite();
fun update_progress(p) {
  global.update.SetImage(Image.Text("Installing updates, " + Math.Int(p) + "%. Keep the computer on.", 0.25, 0.227, 0.106, 1, "Inter 13"));
  global.update.SetPosition(Math.Int(global.CX - global.update.GetImage().GetWidth() / 2), Math.Int(global.DY), 10);
}
Plymouth.SetSystemUpdateFunction(update_progress);

# ---- 50 times a second ----
fun refresh() {
  global.tick++;
  local.n = Math.Int(global.tick * 30 / 50) + global.first;
  if (n > global.INTRO) n = global.INTRO + 1 + (n - global.INTRO - 1) % global.LOOP;
  if (n != global.shown) {
    global.doodle.SetImage(picture(n));
    global.shown = n;
  }
  if (global.checking > 0) {
    global.checking += 1 / 50;
    if (global.checking > 3) { global.checking = 0; show_dialog(0); bullets(0, 0); }
  }
  if (global.shake > 0) {
    global.shake += 1 / 50;
    if (global.shake > 0.5) { global.shake = 0; place(0); }
    else place(14 * Math.Sin(global.shake * 42) * (1 - global.shake / 0.5));   # no Math.Exp in plymouth
  }
}
Plymouth.SetRefreshFunction(refresh);
"""

def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    password_box(out)
    n_intro, n_loop = doodle(out)
    bg = ", ".join("%.4f" % c for c in BG)
    (out / "doodleos.script").write_text(SCRIPT.replace("@BG@", bg).replace("@INTRO@", str(n_intro)).replace("@LOOP@", str(n_loop)))
    (out / "doodleos.plymouth").write_text("""[Plymouth Theme]
Name=DoodleOS
Description=DoodleOS start-up screen
ModuleName=script

[script]
ImageDir=/usr/share/plymouth/themes/doodleos
ScriptFile=/usr/share/plymouth/themes/doodleos/doodleos.script
""")

# ---- GRUB: the menu on the stick ----------------------------------------------------------
# GRUB draws at 800x600 on most firmware, so sizes here are in those pixels.
def pill(out, r=8):
    """The selected menu item: a yellow rounded box in 9 pieces (GRUB stretches the edges).
    GRUB draws the corners outside the item, so the pill is item_height + 2r tall."""
    full = 2 * r + 1
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, full, full)
    cr = cairo.Context(surf)
    rounded(cr, 0, 0, full, full, r)
    cr.set_source_rgb(*YELLOW)
    cr.fill()
    surf.flush()
    parts = {"nw": (0, 0, r, r), "n": (r, 0, 1, r), "ne": (r + 1, 0, r, r),
             "w": (0, r, r, 1), "c": (r, r, 1, 1), "e": (r + 1, r, r, 1),
             "sw": (0, r + 1, r, r), "s": (r, r + 1, 1, r), "se": (r + 1, r + 1, r, r)}
    for name, (x, y, w, h) in parts.items():
        piece = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        c = cairo.Context(piece)
        c.set_source_surface(surf, -x, -y)
        c.paint()
        piece.write_to_png(str(out / f"select_{name}.png"))

def pf2_name(path):
    """The font name GRUB knows a .pf2 file by (its NAME section)."""
    data = Path(path).read_bytes()
    pos = 12
    while pos + 8 <= len(data):
        tag, size = data[pos:pos + 4], struct.unpack(">I", data[pos + 4:pos + 8])[0]
        if tag == b"NAME":
            return data[pos + 8:pos + 8 + size].rstrip(b"\0").decode()
        pos += 8 + size
    return None

def grub_font(out, style, size):
    """Inter for GRUB, only the letters a menu needs, so it loads fast. None if it can't be made."""
    src = Path(f"/usr/share/fonts/opentype/inter/Inter-{style}.otf")
    dst = out / f"inter-{style.lower()}-{size}.pf2"
    if not src.exists() or not shutil.which("grub-mkfont"):
        return None
    r = subprocess.run(["grub-mkfont", "-s", str(size), "-r", "0x20-0x7E,0xA0-0x17F,0x2010-0x2027,0x2190-0x2193",
                        "-o", str(dst), str(src)], capture_output=True)
    return pf2_name(dst) if r.returncode == 0 and dst.exists() else None

def grub_splash(path, W=1440, H=900):
    """Full-screen light paper splash with the DoodleOS logo at 42% height (matching Plymouth) for silent GRUB handoff."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    cr.set_source_rgb(*BG)
    cr.paint()
    mark = doodle_frame(INTRO_S + 1, 0, loop_t=0.0)
    cr.set_source_surface(mark, round(W / 2 - FW / 2), round(H * 0.42 - FH / 2))
    cr.paint()
    surf.write_to_png(str(path))

def grub(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    logo(out / "logo.png", W=240, H=150, S=72, name_size=30)
    grub_splash(out / "splash.png")
    pill(out)
    menu = grub_font(out, "Medium", 18) or "Unifont Regular 16"
    small = grub_font(out, "Regular", 14) or "Unifont Regular 16"
    hexc = lambda c: "#%02X%02X%02X" % tuple(round(x * 255) for x in c)
    (out / "theme.txt").write_text(f"""# DoodleOS start-up menu (made by make-boot-theme.py)
desktop-color: "{hexc(BG)}"
title-text: ""
message-font: "{small}"
message-color: "#403A1B"
terminal-font: "Unifont Regular 16"

+ image {{
    left = 50%-120
    top = 50%-230
    width = 240
    height = 150
    file = "logo.png"
}}

+ boot_menu {{
    left = 50%-280
    top = 50%-50
    width = 560
    height = 270
    item_font = "{menu}"
    selected_item_font = "{menu}"
    item_color = "#5E573A"
    selected_item_color = "{hexc(INK)}"
    item_height = 24
    item_padding = 12
    item_spacing = 18
    icon_width = 0
    icon_height = 0
    item_icon_space = 0
    selected_item_pixmap_style = "select_*.png"
    scrollbar = false
}}

+ label {{
    id = "__timeout__"
    left = 0
    top = 100%-64
    width = 100%
    height = 20
    align = "center"
    font = "{small}"
    color = "#6B6650"
    text = "Starting in %d seconds"
}}

+ label {{
    left = 0
    top = 100%-38
    width = 100%
    height = 20
    align = "center"
    font = "{small}"
    color = "#6B6650"
    text = "↑ ↓ to choose, Enter to start"
}}
""")
    fonts = sorted(p.name for p in out.glob("*.pf2"))
    (out / "fonts.txt").write_text("".join(f + "\n" for f in fonts))

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--grub":
        grub(sys.argv[2])
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else "doodleos")
