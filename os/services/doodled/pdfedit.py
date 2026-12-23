"""PDFs: sign, highlight, write on them, fill in forms, turn, sort, take out and join pages.

The page (shell/apps/pdf) only describes what should happen; the work is done here, in a process of its own
(`python3 pdfedit.py info|save`, JSON in, JSON out), because a PDF is a stranger's file and a broken one may take it down.

Places on a page are parts of the page as you see it: (0, 0) is the top left, (1, 1) the bottom right. Signatures, words and
drawings become part of the page. Highlights are real PDF notes, so this and other programs can take them away again.
When a file is saved, the one from before goes to the Trash."""
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

import store

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or store.HOME / ".cache") / "doodle" / "pdf"
PICS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".avif", ".bmp", ".tif", ".tiff"}
_lock = threading.Lock()

# ================================================================ the process that opens the PDF
class Sorry(Exception):
    pass

def _open(d):
    import pikepdf
    try:
        return pikepdf.open(d["path"], password=d.get("password") or "")
    except pikepdf.PasswordError:
        raise Sorry("password") from None
    except (pikepdf.PdfError, OSError) as e:
        raise Sorry(f"This PDF can't be opened: it may be broken. ({str(e).split(':')[-1].strip()[:80]})") from None

def _num(x, n=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return n

def _box(page):
    """The part that is seen, in the page's own units, and how it's turned."""
    m = [_num(x) for x in page.mediabox]
    c = [_num(x) for x in page.cropbox]
    m, c = ([min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])] for b in (m, c))
    b = [max(m[0], c[0]), max(m[1], c[1]), min(m[2], c[2]), min(m[3], c[3])]
    if b[2] - b[0] < 1 or b[3] - b[1] < 1:
        b = m if m[2] - m[0] >= 1 and m[3] - m[1] >= 1 else [0, 0, 612, 792]
    return b, int(_num(_up(page.obj, "/Rotate"), 0)) % 360 // 90 * 90

def _up(o, key):
    """What a page gets from the list it's in, when it doesn't say it itself."""
    for _ in range(40):
        if o is None:
            return None
        if key in o:
            return o[key]
        o = o.get("/Parent")
    return None

def _matrix(b, r):
    """From the page as you see it (points, from the bottom left) to the page's own units."""
    w, h = b[2] - b[0], b[3] - b[1]
    return {0: (1, 0, 0, 1, b[0], b[1]), 90: (0, 1, -1, 0, b[0] + w, b[1]), 180: (-1, 0, 0, -1, b[0] + w, b[1] + h), 270: (0, -1, 1, 0, b[0], b[1] + h)}[r]

def _seen(b, r, rect):
    """A rectangle in the page's units → parts of the page as you see it [x, y, w, h]."""
    a, bb, c, d, e, f = _matrix(b, r)
    k = a * d - bb * c
    w, h = (b[2] - b[0], b[3] - b[1]) if r % 180 == 0 else (b[3] - b[1], b[2] - b[0])
    q = [((d * (x - e) - c * (y - f)) / k, (-bb * (x - e) + a * (y - f)) / k) for x, y in ((rect[0], rect[1]), (rect[2], rect[3]))]
    x0, x1 = sorted(p[0] for p in q)
    y0, y1 = sorted(p[1] for p in q)
    return [round(v, 5) for v in (x0 / w, 1 - y1 / h, (x1 - x0) / w, (y1 - y0) / h)]

def _field(w, key):
    """A form's parts get their settings from above, too."""
    return _up(w, key)

def _name(w):
    out = []
    for _ in range(20):
        if w is None:
            break
        if "/T" in w:
            out.insert(0, str(w["/T"]))
        w = w.get("/Parent")
    return ".".join(out)

def _on(w):
    """What "ticked" is called in this box."""
    n = (w.get("/AP") or {}).get("/N") if "/AP" in w else None
    try:
        return next((k for k in n.keys() if k != "/Off"), None)
    except (AttributeError, TypeError, ValueError):
        return None

def _widgets(page):
    for i, a in enumerate(page.obj.get("/Annots") or []):
        try:
            if a.get("/Subtype") == "/Widget":
                yield i, a
        except (AttributeError, TypeError, ValueError):
            continue

def _rect(a):
    r = [_num(x) for x in a["/Rect"]]
    return [min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])]

def _fields(page, pn, b, r):
    import pikepdf
    out = []
    for i, w in _widgets(page):
        kind, ff = str(_field(w, "/FT") or ""), int(_num(_field(w, "/Ff")))
        if int(_num(w.get("/F"))) & 2 or "/Rect" not in w:              # hidden
            continue
        v = _field(w, "/V")
        x = {"id": f"{pn}:{i}", "name": _name(w), "box": _seen(b, r, _rect(w)), "fixed": bool(ff & 1), "tip": str(_field(w, "/TU") or "")[:200]}
        if kind == "/Tx":
            x.update(kind="text", value="" if v is None or isinstance(v, pikepdf.Stream) else str(v), many=bool(ff & 1 << 12), secret=bool(ff & 1 << 13), max=int(_num(_field(w, "/MaxLen"))), comb=bool(ff & 1 << 24))
        elif kind == "/Btn" and not ff & 1 << 16:
            on = _on(w)
            if not on:
                continue
            x.update(kind="radio" if ff & 1 << 15 else "check", on=on, value=str(w.get("/AS") or v or "/Off") == on)
        elif kind == "/Ch":
            o = [(str(e[0]), str(e[1])) if isinstance(e, pikepdf.Array) and len(e) > 1 else (str(e), str(e)) for e in (_field(w, "/Opt") or [])]
            x.update(kind="choice", options=[b for _a, b in o][:500], value=next((b for a, b in o if v is not None and a == str(v)), "" if v is None or isinstance(v, pikepdf.Array) else str(v)), free=bool(ff & 1 << 18))
        else:
            continue                                                     # buttons that do something, and digital signatures
        out.append(x)
    return out

def _rights(pdf):
    a = pdf.allow
    free = not pdf.is_encrypted or pdf.owner_password_matched
    return {"pages": free or a.modify_assembly and a.modify_other, "marks": free or a.modify_annotation and a.modify_other, "form": free or a.modify_form}

def info(d):
    pdf = _open(d)
    pages = []
    for n, p in enumerate(pdf.pages):
        if n >= 3000:
            raise Sorry("This PDF has more than 3,000 pages.")
        b, r = _box(p)
        w, h = b[2] - b[0], b[3] - b[1]
        lights = []
        for i, a in enumerate(p.obj.get("/Annots") or []):
            try:
                if a.get("/Subtype") in ("/Highlight", "/Underline", "/StrikeOut") and "/Rect" in a:
                    lights.append({"i": i, "box": _seen(b, r, _rect(a))})
            except (AttributeError, TypeError, ValueError):
                continue
        try:
            fields = _fields(p, n, b, r)
        except (AttributeError, TypeError, ValueError, KeyError, IndexError):
            fields = []
        pages.append({"w": w if r % 180 == 0 else h, "h": h if r % 180 == 0 else w, "fields": fields, "lights": lights})
    form = pdf.Root.get("/AcroForm")
    signed = bool(form is not None and int(_num(form.get("/SigFlags"))) & 1 and any(f.get("/FT") == "/Sig" and "/V" in f for f in form.get("/Fields") or []))
    return {"pages": pages, "signed": signed, "xfa": form is not None and "/XFA" in form and not any(p["fields"] for p in pages), "locked": pdf.is_encrypted, "rights": _rights(pdf)}

# ---- drawing
def _surface(w, h):
    import cairo
    f = io.BytesIO()
    s = cairo.PDFSurface(f, w, h)
    return f, s, cairo.Context(s)

def _ink(c, strokes, w, h, width):
    import cairo
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_line_width(width)
    for s in strokes:
        p = [(s[i] * w, s[i + 1] * h) for i in range(0, len(s) - 1, 2)]
        if not p:
            continue
        c.move_to(*p[0])
        x0, y0 = p[0]
        for i in range(1, len(p) - 1):                                   # through the middles, bent at the points: the same as in the window
            (qx, qy), mx, my = p[i], (p[i][0] + p[i + 1][0]) / 2, (p[i][1] + p[i + 1][1]) / 2
            c.curve_to(x0 + 2 / 3 * (qx - x0), y0 + 2 / 3 * (qy - y0), mx + 2 / 3 * (qx - mx), my + 2 / 3 * (qy - my), mx, my)
            x0, y0 = mx, my
        c.line_to(*p[-1])
        c.stroke()

def _words(c, text, size, font="Inter", width=None):
    import gi
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    l = PangoCairo.create_layout(c)
    f = Pango.FontDescription(font)
    f.set_absolute_size(size * Pango.SCALE)
    l.set_font_description(f)
    if width:
        l.set_width(int(width * Pango.SCALE))
        l.set_wrap(Pango.WrapMode.WORD_CHAR)
    l.set_text(text, -1)
    return l, PangoCairo

def _color(c, v):
    v = v if re.fullmatch(r"#[0-9a-fA-F]{6}", str(v or "")) else "#111111"
    c.set_source_rgb(*(int(v[i:i + 2], 16) / 255 for i in (1, 3, 5)))

def _mark(c, m, W, H):
    """One signature, text or drawing. x, y: its middle; w, h: its size; turn: quarter turns."""
    c.save()
    c.translate(m["x"] * W, m["y"] * H)
    c.rotate(math.pi / 2 * (int(m.get("turn") or 0) % 4))
    w, h = m["w"] * W, m["h"] * H
    if int(m.get("turn") or 0) % 2:                                      # its size is measured along the page
        w, h = m["w"] * H, m["h"] * W
    c.translate(-w / 2, -h / 2)
    _color(c, m.get("color"))
    if m["kind"] == "ink":
        _ink(c, m["strokes"], w, h, max(.3, _num(m.get("pen"), 2)))
    elif m["kind"] == "text":
        s = max(2, min(400, _num(m.get("size"), 12)))
        for i, line in enumerate(str(m.get("text") or "")[:20000].split("\n")):
            l, P = _words(c, line, s)
            c.move_to(0, s * (1.25 * i + .989) - l.get_baseline() / 1024)
            P.show_layout(c, l)
    elif m["kind"] == "tick":
        c.set_line_width(max(1, w * .13))
        c.set_line_cap(1)
        c.set_line_join(1)
        c.move_to(w * .12, h * .55)
        c.line_to(w * .4, h * .84)
        c.line_to(w * .9, h * .16)
        c.stroke()
    c.restore()

def _form(pdf, data):
    """A drawn page as something that can be put on another page."""
    import pikepdf
    with pikepdf.open(io.BytesIO(data)) as o:
        return pdf.copy_foreign(o.pages[0].as_form_xobject())

def _stamp(pdf, page, b, r, marks):
    import pikepdf
    W, H = (b[2] - b[0], b[3] - b[1]) if r % 180 == 0 else (b[3] - b[1], b[2] - b[0])
    f, s, c = _surface(W, H)
    for m in marks:
        _mark(c, m, W, H)
    s.finish()
    x = _form(pdf, f.getvalue())
    if "/Resources" not in page.obj:
        page.obj["/Resources"] = _up(page.obj, "/Resources") or pikepdf.Dictionary()
    res = pikepdf.Dictionary({k: v for k, v in page.obj["/Resources"].items()})         # its own copy: others may share it
    xs = pikepdf.Dictionary({k: v for k, v in (res.get("/XObject") or pikepdf.Dictionary()).items()})
    n = f"/Doodle{uuid.uuid4().hex[:8]}"
    xs[n] = x
    res["/XObject"] = xs
    page.obj["/Resources"] = res
    page.contents_add(b"q\n", prepend=True)
    page.contents_add(("\nQ\nq %s cm %s Do Q\n" % (" ".join(f"{v:.4f}" for v in _matrix(b, r)), n)).encode())

def _light(pdf, page, b, r, m):
    """A highlight: a real note with the places of the lines."""
    import pikepdf
    W, H = (b[2] - b[0], b[3] - b[1]) if r % 180 == 0 else (b[3] - b[1], b[2] - b[0])
    a, bb, c, d, e, f = _matrix(b, r)
    at = lambda x, y: (a * x + c * y + e, bb * x + d * y + f)
    v = str(m.get("color") or "")
    rgb = [int(v[i:i + 2], 16) / 255 for i in (1, 3, 5)] if re.fullmatch(r"#[0-9a-fA-F]{6}", v) else [1, .93, .25]
    quads, pts, draw = [], [], ["/G gs", " ".join(f"{x:.3f}" for x in rgb) + " rg"]
    for x, y, w, h in m["boxes"][:400]:
        q = [at(x * W, H - y * H), at((x + w) * W, H - y * H), at(x * W, H - (y + h) * H), at((x + w) * W, H - (y + h) * H)]
        quads += [round(k, 3) for p in q for k in p]
        pts += q
        draw.append("%.3f %.3f m %.3f %.3f l %.3f %.3f l %.3f %.3f l f" % (*q[0], *q[1], *q[3], *q[2]))
    rect = [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]
    look = pdf.make_stream("\n".join(draw).encode(), {"/Type": pikepdf.Name.XObject, "/Subtype": pikepdf.Name.Form, "/BBox": pikepdf.Array(rect), "/Group": pikepdf.Dictionary({"/S": pikepdf.Name.Transparency}),
                           "/Resources": pikepdf.Dictionary({"/ExtGState": pikepdf.Dictionary({"/G": pikepdf.Dictionary({"/BM": pikepdf.Name.Multiply})})})})
    note = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name.Annot, "/Subtype": pikepdf.Name.Highlight, "/Rect": pikepdf.Array(rect), "/QuadPoints": pikepdf.Array(quads), "/C": pikepdf.Array(rgb), "/F": 4,
                                                 "/M": pikepdf.String(time.strftime("D:%Y%m%d%H%M%SZ", time.gmtime())), "/NM": pikepdf.String(uuid.uuid4().hex), "/AP": pikepdf.Dictionary({"/N": look})}))
    page.obj["/Annots"] = pikepdf.Array([*(page.obj.get("/Annots") or []), note])

def _size(w, h, many):
    """The size of the letters in a field: what the form says, or what fits."""
    m = re.search(r"([\d.]+)\s+Tf", str(_field(w, "/DA") or ""))
    s = _num(m[1]) if m else 0
    return s if s > 0 else (12 if many else max(4, min(h * .68, 14 if h < 30 else 24)))

def _write(pdf, w, text):
    """How a filled-in field looks. Drawn here, so it has every letter and looks the same everywhere."""
    import pikepdf
    r, ff = _rect(w), int(_num(_field(w, "/Ff")))
    W, H, many, comb = r[2] - r[0], r[3] - r[1], bool(ff & 1 << 12), int(_num(_field(w, "/MaxLen"))) if ff & 1 << 24 else 0
    mk = w.get("/MK") or pikepdf.Dictionary()
    turn = int(_num(mk.get("/R"))) % 360 // 90
    if turn % 2:
        W, H = H, W
    if W < 1 or H < 1:
        return
    f, s, c = _surface(W, H)
    for k, fill in (("/BG", True), ("/BC", False)):
        col = [_num(x) for x in mk.get(k) or []]
        col = col * 3 if len(col) == 1 else [(1 - min(1, x + col[3])) for x in col[:3]] if len(col) == 4 else col
        if len(col) == 3:
            c.set_source_rgb(*col)
            c.rectangle(0, 0, W, H) if fill else c.rectangle(.5, .5, W - 1, H - 1)
            c.fill() if fill else (c.set_line_width(1), c.stroke())
    da = re.findall(r"([\d.\s]+)\s(rg|g)\b", str(_field(w, "/DA") or ""))
    n = [_num(x) for x in da[-1][0].split()] if da else [0]
    c.set_source_rgb(*(n[-3:] if da and da[-1][1] == "rg" and len(n) >= 3 else [n[-1]] * 3))
    if ff & 1 << 13:
        text = "•" * len(text)
    size, q = _size(w, H, many), int(_num(_field(w, "/Q")))
    if comb and len(text) <= comb:
        for i, ch in enumerate(text):
            l, P = _words(c, ch, min(size, W / comb * 1.3))
            lw, lh = l.get_pixel_size()
            c.move_to(W / comb * (i + .5) - lw / 2, (H - lh) / 2)
            P.show_layout(c, l)
    else:
        auto = not re.search(r"[1-9][\d.]*\s+Tf", str(_field(w, "/DA") or ""))
        while True:
            l, P = _words(c, text, size, width=W - 4 if many else None)
            lw, lh = l.get_pixel_size()
            if size < 5 or not (lh > H + 1 if many else lw > W - 4) or not auto and many:
                break
            size *= .93                                                   # too long: a little smaller rather than cut off
        l.set_alignment({0: 0, 1: 1, 2: 2}.get(q, 0))
        c.rectangle(0, 0, W, H)
        c.clip()
        c.move_to(2 if many or q == 0 else (W - lw) / 2 if q == 1 else W - lw - 2, 2 if many else (H - lh) / 2)
        P.show_layout(c, l)
    s.finish()
    x = _form(pdf, f.getvalue())
    if turn:
        x["/Matrix"] = pikepdf.Array([[0, 1, -1, 0, H, 0], [-1, 0, 0, -1, W, H], [0, -1, 1, 0, 0, W]][turn - 1])
    w["/AP"] = pikepdf.Dictionary({"/N": x})

def _fill(pdf, values):
    """{"page:note": value}. The same field can be on several pages: all of them change."""
    import pikepdf
    by, where = {}, {}
    for pn, p in enumerate(pdf.pages):
        for i, w in _widgets(p):
            by.setdefault(_name(w), []).append(w)
            where[f"{pn}:{i}"] = w
    for k, v in sorted(values.items(), key=lambda x: bool(x[1])):          # of several round ones, the chosen one last
        w = where.get(k)
        if w is None or int(_num(_field(w, "/Ff"))) & 1:
            continue
        top = w                                                          # the one that has the name holds the value
        while "/T" not in top and "/Parent" in top:
            top = top["/Parent"]
        kind = str(_field(w, "/FT"))
        if kind == "/Btn":
            on = _on(w)
            if not on:
                continue
            name = pikepdf.Name(on if v else "/Off")
            top["/V"] = name
            for x in by[_name(w)]:
                o = _on(x)
                x["/AS"] = pikepdf.Name(o if v and o == on else "/Off")
        else:
            v = str(v)[:20000].replace("\r\n", "\n")
            most = int(_num(_field(w, "/MaxLen")))
            if kind == "/Tx" and most:
                v = v[:most]
            real = v
            if kind == "/Ch":
                for e in _field(w, "/Opt") or []:
                    if isinstance(e, pikepdf.Array) and len(e) > 1 and str(e[1]) == v:
                        real = str(e[0])
                top.pop("/I", None) if hasattr(top, "pop") else top.__contains__("/I") and top.__delitem__("/I")
            top["/V"] = pikepdf.String(real)
            for x in by[_name(w)]:
                _write(pdf, x, v)
    form = pdf.Root.get("/AcroForm")
    if form is not None and "/NeedAppearances" in form:
        del form["/NeedAppearances"]

def _bbox(t):
    import html
    return [[*map(float, m[:4]), html.unescape(m[4])] for m in re.findall(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>', t)[:20000]]

def words_(d):
    """The page alone, not turned and not cut, goes to pdftotext: with both it gets the places wrong."""
    import pikepdf
    with _open(d) as pdf, pikepdf.new() as one:
        b, r = _box(pdf.pages[d["n"]])
        one.pages.append(pdf.pages[d["n"]])
        o = one.pages[0].obj
        o["/MediaBox"] = pikepdf.Array(b)
        o["/Rotate"] = 0
        for k in ("/CropBox", "/Annots"):
            if k in o:
                del o[k]
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            one.save(f.name)
            t = subprocess.run(["pdftotext", "-bbox", f.name, "-"], capture_output=True, text=True, errors="replace", timeout=60, check=False).stdout
    out = []
    for x0, y0, x1, y1, w in _bbox(t):
        x = _seen(b, r, [b[0] + x0, b[3] - y1, b[0] + x1, b[3] - y0])
        if x[0] < 1 and x[1] < 1 and x[0] + x[2] > 0 and x[1] + x[3] > 0:            # not what was cut off
            out.append([*x, w])
    return {"words": out}

def save(d):
    import pikepdf
    docs = {k: _open(v) for k, v in d["docs"].items()}
    main = docs["0"]
    plan = d["pages"]
    if not plan:
        raise Sorry("A PDF needs at least one page.")
    can = _rights(main)
    same = [(p["d"], p["n"]) for p in plan] == [("0", n) for n in range(len(main.pages))] and not any(p.get("turn") for p in plan)
    if not same and not can["pages"]:
        raise Sorry("Whoever made this PDF doesn't allow changing its pages.")
    if any(p.get("marks") or p.get("gone") for p in plan) and not can["marks"]:
        raise Sorry("Whoever made this PDF doesn't allow writing on it.")
    if d.get("values", {}).get("0") and not can["form"]:
        raise Sorry("Whoever made this PDF doesn't allow filling it in.")
    for k, v in (d.get("values") or {}).items():
        if v:
            _fill(docs[k], v)
    seen, order = set(), []
    for p in plan:
        pdf, n = docs[p["d"]], int(p["n"])
        if (p["d"], n) in seen or not 0 <= n < len(pdf.pages):
            raise Sorry("That page isn't there.")
        seen.add((p["d"], n))
        page = pdf.pages[n]
        b, r = _box(page)
        if p.get("gone"):
            gone = set(map(int, p["gone"]))
            page.obj["/Annots"] = pikepdf.Array([a for i, a in enumerate(page.obj.get("/Annots") or []) if i not in gone])
        for m in p.get("marks") or []:
            if m["kind"] == "light" and m.get("boxes"):
                _light(pdf, page, b, r, m)
        own = [m for m in p.get("marks") or [] if m["kind"] in ("ink", "text", "tick")]
        if own:
            _stamp(pdf, page, b, r, own)
        if int(p.get("turn") or 0) % 4:
            page.obj["/Rotate"] = (r + 90 * int(p["turn"])) % 360
        order.append((p["d"], page))
    for k, pdf in docs.items():
        if k != "0":                                                     # forms of other files become part of their pages
            for n, p in enumerate(pdf.pages):
                for key in ("/Resources", "/MediaBox", "/CropBox", "/Rotate"):
                    v = _up(p.obj, key)
                    if key not in p.obj and v is not None:
                        p.obj[key] = v
            if "/AcroForm" in pdf.Root:
                pdf.flatten_annotations("all")
    if not same:
        while len(main.pages):
            del main.pages[0]
        for _k, page in order:
            main.pages.append(page)
    pw = d["docs"]["0"].get("password")
    main.save(d["to"], encryption=pikepdf.Encryption(owner=pw, user=pw, R=6) if pw and main.is_encrypted else False)
    with pikepdf.open(d["to"], password=pw or "") as t:                   # can it be read again?
        if len(t.pages) != len(plan):
            raise Sorry("Saving didn't work. Nothing was changed.")
    return {"pages": len(plan)}

# ================================================================ in doodled
opened = {}                                                              # the PDF that was opened last (pickup.py)
_locks = {}                                                              # path → password, as long as doodled runs

def _run(what, d, timeout=180):
    r = subprocess.run([sys.executable, os.path.abspath(__file__), what], input=json.dumps(d), capture_output=True, text=True, timeout=timeout, check=False,
                       env={**os.environ, "PYTHONPATH": os.path.dirname(os.path.abspath(__file__))})
    try:
        o = json.loads(r.stdout.strip().split("\n")[-1])
    except ValueError:
        print("pdf:", r.stderr[-600:], flush=True)
        raise ValueError("This PDF has something in it that can't be handled here.") from None
    if "sorry" in o:
        raise ValueError(o["sorry"])
    return o

def _path(p):
    """A PDF the person has, or one that was just added."""
    if re.fullmatch(r"add:[0-9a-f]{32}", str(p or "")):
        f = CACHE / f"{p[4:]}.pdf"
    else:
        f = Path(os.path.expanduser(str(p or "")))
        if not f.is_absolute():
            f = store.HOME / f
        f = f.resolve()
    if not f.is_file():
        raise ValueError("That file isn't there any more.")
    with open(f, "rb") as x:
        if b"%PDF-" not in x.read(1100):
            raise ValueError("That isn't a PDF.")
    return f

def _doc(p):
    f = _path(p)
    return {"path": str(f), "password": _locks.get(str(f))}

def look(q):
    if not q.get("path"):
        return {"recent": recent()}
    f = _path(q["path"])
    if q.get("password"):
        _locks[str(f)] = q["password"]
    try:
        i = _run("info", _doc(q["path"]))
    except ValueError as e:
        if str(e) != "password":
            raise
        wrong = _locks.pop(str(f), None)
        return {"password": True, "wrong": bool(wrong), "name": f.name}
    if not str(q["path"]).startswith("add:"):
        opened["path"] = str(f)
    return {**i, "path": q["path"] if str(q["path"]).startswith("add:") else str(f), "name": f.name, "folder": str(f.parent).replace(str(store.HOME), "Home", 1), "stamp": f.stat().st_mtime_ns // 1000000, "writable": os.access(f.parent, os.W_OK)}

def recent():
    out, end = [], time.time() + 2
    for d in ("Documents", "Downloads", "Desktop", "Scans", "Pictures"):
        for r, ds, fs in os.walk(store.HOME / d):
            ds[:] = [x for x in ds if not x.startswith(".")][:60]
            for f in fs:
                if f.lower().endswith(".pdf") and not f.startswith("."):
                    try:
                        out.append((os.stat(os.path.join(r, f)).st_mtime, os.path.join(r, f)))
                    except OSError:
                        pass
            if time.time() > end or r.count("/") > 12:
                break
    return [{"path": p, "name": os.path.basename(p), "folder": os.path.dirname(p).replace(str(store.HOME) + "/", ""), "at": int(t)} for t, p in sorted(out, reverse=True)[:80]]

def page(q):
    """One page as a picture, w dots wide. Password-protected PDFs are decrypted via pikepdf so passwords never appear in /proc/<pid>/cmdline."""
    d, n = _doc(q.get("path")), max(1, int(q.get("n") or 0) + 1)
    scale_x = str(max(60, min(4000, int(q.get("w") or 900))))
    bare = ["-hide-annotations"] if q.get("bare") else []
    if d.get("password"):
        import pikepdf
        with _open(d) as pdf, pikepdf.new() as one, tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            os.chmod(f.name, 0o600)
            one.pages.append(pdf.pages[n - 1])
            one.save(f.name)
            r = subprocess.run(["pdftoppm", "-cropbox", "-jpeg", "-jpegopt", "quality=88", "-singlefile", "-scale-to-x", scale_x, "-scale-to-y", "-1", "-f", "1", "-l", "1", *bare, f.name], capture_output=True, timeout=90, check=False)
    else:
        r = subprocess.run(["pdftoppm", "-cropbox", "-jpeg", "-jpegopt", "quality=88", "-singlefile", "-scale-to-x", scale_x, "-scale-to-y", "-1", "-f", str(n), "-l", str(n), *bare, d["path"]], capture_output=True, timeout=90, check=False)
    if not r.stdout:
        raise ValueError("This page can't be shown.")
    return r.stdout, "image/jpeg"

def words(q):
    """Where the words are, to highlight them."""
    return _run("words", {**_doc(q.get("path")), "n": int(q.get("n") or 0)})

def add(name, data, _q):
    """Another PDF or a picture whose pages come into this one."""
    CACHE.mkdir(parents=True, exist_ok=True, mode=0o700)
    for old in CACHE.glob("*"):
        if time.time() - old.stat().st_mtime > 2 * 86400:
            old.unlink(missing_ok=True)
    n = uuid.uuid4().hex
    f = CACHE / f"{n}.pdf"
    if b"%PDF-" in data[:1100]:
        f.write_bytes(data)
    elif os.path.splitext(name)[1].lower() in PICS:
        import jobs
        s = CACHE / f"{n}{os.path.splitext(name)[1].lower()}"
        s.write_bytes(data)
        try:
            jobs._joined([s], f)
        except Exception:
            raise ValueError("This picture can't be opened.") from None
        finally:
            s.unlink(missing_ok=True)
    else:
        raise ValueError("Only PDFs and pictures can be added.")
    return {"path": f"add:{n}", "name": name}

# ---- signatures: drawn once, kept for this person only
def _file():
    return store.DATA / "signatures.json"

def signatures(_q=None):
    try:
        return {"signatures": json.loads(_file().read_text())}
    except (OSError, ValueError):
        return {"signatures": []}

def _keep(l):
    store.DATA.mkdir(parents=True, exist_ok=True)
    t = _file().with_suffix(".new")
    t.touch(mode=0o600)
    t.write_text(json.dumps(l))
    os.replace(t, _file())

def _strokes(s):
    out = [[round(min(1, max(0, float(x))), 4) for x in l[:4000]] for l in s[:400] if len(l) >= 4]
    if not out:
        raise ValueError("Draw your signature first.")
    return out

def _save(b):
    ids = {str(k): _doc(p) for k, p in b["docs"].items()}
    f = Path(ids["0"]["path"])
    if f.parent == CACHE:
        raise ValueError("unknown file")
    if b.get("stamp") and f.stat().st_mtime_ns // 1000000 != b["stamp"] and not b.get("copy"):
        raise ValueError("Another program changed this file in the meantime. Save a copy instead.")
    to = f
    if b.get("copy"):
        name = re.sub(r'[/\0]', "-", str(b["copy"])).strip().removesuffix(".pdf").strip(". ")[:150] or f.stem + " copy"
        to, n = f.with_name(name + ".pdf"), 2
        while to.exists():
            to, n = f.with_name(f"{name} {n}.pdf"), n + 1
    if not os.access(to.parent, os.W_OK):
        raise ValueError("You can't save in this folder.")
    fd, tmp = tempfile.mkstemp(prefix=".doodle-", suffix=".pdf", dir=to.parent)
    os.close(fd)
    try:
        _run("save", {"docs": ids, "pages": b["pages"], "values": b.get("values") or {}, "to": tmp}, 600)
        os.chmod(tmp, f.stat().st_mode & 0o777)
        trashed = True
        if to == f:
            trashed = not subprocess.run(["gio", "trash", "--", str(f)], capture_output=True, timeout=60, check=False).returncode if not store.DEV else False
            if not trashed and f.exists():                               # no Trash here (a USB stick): the old one stays next to it
                old, n = f.with_name(f.stem + " (before).pdf"), 2
                while old.exists():
                    old, n = f.with_name(f"{f.stem} (before {n}).pdf"), n + 1
                shutil.copy2(f, old)
        os.replace(tmp, to)
    finally:
        Path(tmp).unlink(missing_ok=True)
    if str(f) in _locks:
        _locks[str(to)] = _locks[str(f)]
    return {"path": str(to), "name": to.name, "trash": to == f and trashed}

def post(b):
    a = b.get("action")
    if a == "save":
        with _lock:
            return _save(b)
    if a == "signature":
        l = signatures()["signatures"]
        s = {"id": uuid.uuid4().hex[:8], "strokes": _strokes(b["strokes"]), "ratio": max(.2, min(20, float(b["ratio"])))}
        _keep([s, *l][:8])
        return {"signature": s, **signatures()}
    if a == "forget-signature":
        _keep([s for s in signatures()["signatures"] if s["id"] != b.get("id")])
        return signatures()
    if a == "show":
        subprocess.Popen(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1", "--object-path", "/org/freedesktop/FileManager1", "--method", "org.freedesktop.FileManager1.ShowItems", json.dumps([_path(b["path"]).as_uri()]), ""], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}
    raise ValueError("unknown action")

def files_menu():
    """Files: right-click › Scripts › Sign or edit this PDF."""
    f = store.HOME / ".local/share/nautilus/scripts/Sign or edit this PDF"
    want = '#!/bin/sh\n[ -f "$1" ] || exit 0\nexec doodle-app pdf "$(realpath -s -- "$1")"\n'
    try:
        if not store.DEV and (not f.exists() or f.read_text() != want):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            f.chmod(0o755)
    except OSError as e:
        print(f"pdf: {e}", flush=True)

GET = {"pdf": look, "pdf/words": words, "pdf/signatures": signatures}
POST = {"pdf": post}
RAW = {"pdf/page": page}
UPLOAD = {"pdf": add}

if __name__ == "__main__":
    try:
        print(json.dumps({"info": info, "save": save, "words": words_}[sys.argv[1]](json.load(sys.stdin))))
    except Sorry as e:
        print(json.dumps({"sorry": str(e)}))
