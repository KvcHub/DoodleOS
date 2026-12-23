"""PDFs: marks land where the person put them, on turned and cut pages too; forms, highlights and pages that move.
Runs on Linux with python3-pikepdf, cairo and poppler-utils; elsewhere only the small things are tested."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["DOODLE_DEV"] = "1"
os.environ.setdefault("DOODLE_HOME", tempfile.mkdtemp())
os.environ.setdefault("XDG_CACHE_HOME", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "services/doodled"))
import pdfedit as P  # noqa: E402
import store  # noqa: E402
try:
    import cairo
    import pikepdf
    import gi
    gi.require_version("PangoCairo", "1.0")
    from pikepdf import Array, Dictionary, Name, String
    FULL = True
except (ImportError, ValueError):
    FULL = False
OUT = Path(os.environ.get("PDF_OUT") or tempfile.mkdtemp())

def paper(to, pages):
    """pages: [(words, /Rotate, CropBox or None)] on A5."""
    f = io.BytesIO()
    s = cairo.PDFSurface(f, 420, 595)
    c = cairo.Context(s)
    for t, _r, _b in pages:
        c.set_font_size(16)
        for i in range(12):
            c.move_to(40, 60 + i * 40)
            c.show_text(f"{t} line {i} with some words")
        c.show_page()
    s.finish()
    with pikepdf.open(io.BytesIO(f.getvalue())) as p:
        for x, (_t, r, b) in zip(p.pages, pages):
            if r:
                x.obj["/Rotate"] = r
            if b:
                x.obj["/CropBox"] = Array(b)
        p.save(to)

def form(to):
    paper(to, [("Form", 0, None)])
    with pikepdf.open(to, allow_overwriting_input=True) as p:
        def field(**k):
            return p.make_indirect(Dictionary({"/Type": Name.Annot, "/Subtype": Name.Widget, "/F": 4, "/DA": String("/Helv 0 Tf 0 0 .6 rg"), "/MK": Dictionary({"/BC": Array([0, 0, 0])}), **{"/" + a: b for a, b in k.items()}}))
        empty = lambda: p.make_stream(b"", {"/Type": Name.XObject, "/Subtype": Name.Form, "/BBox": Array([0, 0, 14, 14])})
        tick = lambda: p.make_stream(b"2 w 2 2 m 12 12 l 2 12 m 12 2 l S", {"/Type": Name.XObject, "/Subtype": Name.Form, "/BBox": Array([0, 0, 14, 14])})
        f = [field(FT=Name.Tx, T=String("name"), Rect=Array([250, 520, 400, 540]), MaxLen=40),
             field(FT=Name.Tx, T=String("notes"), Rect=Array([250, 420, 400, 500]), Ff=1 << 12),
             field(FT=Name.Tx, T=String("code"), Rect=Array([250, 390, 400, 410]), Ff=1 << 24, MaxLen=8),
             field(FT=Name.Btn, T=String("agree"), Rect=Array([250, 360, 264, 374]), AS=Name.Off, AP=Dictionary({"/N": Dictionary({"/Yes": tick(), "/Off": empty()})})),
             field(FT=Name.Ch, T=String("town"), Rect=Array([250, 330, 400, 350]), Ff=1 << 17, Opt=Array([Array([String("b"), String("Berlin")]), Array([String("p"), String("Paris")])])),
             field(FT=Name.Tx, T=String("fixed"), V=String("no"), Rect=Array([250, 300, 400, 320]), Ff=1)]
        g = p.make_indirect(Dictionary({"/FT": Name.Btn, "/Ff": 1 << 15, "/T": String("size"), "/Kids": Array([])}))
        for i, n in enumerate(("/S", "/L")):
            k = field(Rect=Array([250 + i * 30, 270, 264 + i * 30, 284]), AS=Name.Off, AP=Dictionary({"/N": Dictionary({n: tick(), "/Off": empty()})}))
            k["/Parent"] = g
            g["/Kids"].append(k)
        p.pages[0].obj["/Annots"] = Array([*f, *g["/Kids"]])
        p.Root["/AcroForm"] = Dictionary({"/Fields": Array([*f, g]), "/NeedAppearances": True, "/DR": Dictionary({"/Font": Dictionary({"/Helv": Dictionary({"/Type": Name.Font, "/Subtype": Name.Type1, "/BaseFont": Name.Helvetica})})})})
        p.save()

_seen = {}
def dark(f, n, x, y):
    """The colour at a place of the page as it's seen."""
    k = (str(f), n, os.stat(f).st_mtime_ns)
    if k not in _seen:
        r = subprocess.run(["pdftoppm", "-cropbox", "-f", str(n), "-l", str(n), "-scale-to-x", "600", "-scale-to-y", "-1", "-singlefile", str(f)], capture_output=True, check=True).stdout
        h = r.split(b"\n", 3)
        _seen[k] = (*map(int, h[1].split()), h[3])
    W, H, d = _seen[k]
    i = (min(H - 1, int(y * H)) * W + min(W - 1, int(x * W))) * 3
    return tuple(d[i:i + 3])

class Small(unittest.TestCase):
    def test_places(self):
        for r in (0, 90, 180, 270):
            b = [10, 20, 310, 620]
            a, bb, c, d, e, f = P._matrix(b, r)
            W, H = (300, 600) if r % 180 == 0 else (600, 300)
            at = lambda x, y: (a * x + c * y + e, bb * x + d * y + f)
            p, q = at(.1 * W, H - .2 * H), at(.3 * W, H - .5 * H)
            got = P._seen(b, r, [min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])])
            for g, w in zip(got, (.1, .2, .2, .3)):
                self.assertAlmostEqual(g, w, 4)

    def test_words(self):
        w = P._bbox('<page width="100.0" height="200.0">\n<word xMin="10.0" yMin="20.0" xMax="30.0" yMax="30.0">A&amp;B</word>')
        self.assertEqual(w, [[10, 20, 30, 30, "A&B"]])

    def test_signatures(self):
        s = P.post({"action": "signature", "strokes": [[0, 0, .5, 2], [1]], "ratio": 3})["signature"]
        self.assertEqual(s["strokes"], [[0, 0, .5, 1]])
        self.assertEqual(P._file().stat().st_mode & 0o77, 0)
        self.assertEqual(P.post({"action": "forget-signature", "id": s["id"]}), {"signatures": []})
        with self.assertRaises(ValueError):
            P.post({"action": "signature", "strokes": [], "ratio": 3})

    def test_only_pdfs(self):
        f = store.HOME / "x.pdf"
        f.write_text("hello")
        with self.assertRaises(ValueError):
            P._path(str(f))
        with self.assertRaises(ValueError):
            P._path("add:../../etc/passwd")

@unittest.skipUnless(FULL, "needs pikepdf and cairo")
class Full(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)

    def save(self, f, pages, copy="out", **k):
        return P.post({"action": "save", "docs": {"0": str(f), **k.pop("docs", {})}, "pages": pages, "copy": copy, **k})["path"]

    def test_marks_land_right(self):
        f = OUT / "turned.pdf"
        paper(f, [("Up", 0, None), ("Quarter", 90, None), ("Over", 180, [20, 30, 400, 500]), ("Three", 270, [20, 30, 400, 500])])
        box = lambda x, y, w, h, c: {"kind": "light", "boxes": [[x, y, w, h]], "color": c}
        blot = {"kind": "ink", "x": .75, "y": .9, "w": .1, "h": .05, "color": "#1030c0", "pen": 12, "strokes": [[0, .5, 1, .5]]}
        text = {"kind": "text", "x": .5, "y": .5, "w": .5, "h": .1, "size": 20, "text": "Grüße, 日本\nline two", "color": "#c01010"}
        sign = {"kind": "ink", "x": .3, "y": .8, "w": .4, "h": .1, "color": "#111111", "pen": 2, "strokes": [[0, 1, .1, 0, .2, 1, .3, .2, .4, .9, .6, .3, 1, .5]]}
        o = self.save(f, [{"d": "0", "n": n, "marks": [box(.1, .02, .2, .04, "#20ff20"), blot, text, sign, {"kind": "tick", "x": .9, "y": .1, "w": .06, "h": .04}]} for n in range(4)], "turned out")
        for n in range(1, 5):
            self.assertEqual([x > 128 for x in dark(o, n, .12, .03)], [False, True, False], f"highlight on page {n}")
            r, g, b = dark(o, n, .75, .9)
            self.assertTrue(b > 150 and r < 60, f"drawing on page {n}: {r} {g} {b}")
        i = P.look({"path": o})
        self.assertEqual([[round(v, 2) for v in p["lights"][0]["box"]] for p in i["pages"]], [[.1, .02, .2, .04]] * 4)
        o2 = self.save(o, [{"d": "0", "n": n, "gone": [0]} for n in range(4)], "turned gone")
        self.assertEqual([p["lights"] for p in P.look({"path": o2})["pages"]], [[]] * 4)
        self.assertEqual(dark(o2, 1, .12, .03), (255, 255, 255))

    def test_words_found(self):
        f = OUT / "w.pdf"
        cut = [10, 30, 400, 560]
        paper(f, [("Up", 0, None), ("Up", 0, cut), ("Quarter", 90, None), ("Quarter", 90, cut), ("Over", 180, cut), ("Three", 270, None), ("Three", 270, cut)])
        for n in range(7):
            a = P.words({"path": str(f), "n": n})["words"]
            for k in (0, 7, 30, 50):                                       # there is ink where each word is, and none right beside the line
                x, y, w, h, t = a[k]
                r = min(dark(f, n + 1, x + w * i / 30, y + h * j / 30)[0] for i in range(1, 30) for j in range(1, 30))
                self.assertTrue(r < 90, f"page {n}: {t} at {x, y, w, h}")
            lines = sorted((round(b[1 if n in (0, 1, 4) else 0], 3), round(b[3 if n in (0, 1, 4) else 2], 3)) for b in a if b[4] in ("Up", "Quarter", "Over", "Three"))
            at, size = lines[3]
            gap = (at + size + lines[4][0]) / 2
            self.assertEqual({dark(f, n + 1, *((i / 50, gap) if n in (0, 1, 4) else (gap, i / 50))) for i in range(50)}, {(255, 255, 255)}, f"page {n}")

    def test_pages(self):
        f, g = OUT / "a.pdf", OUT / "b.pdf"
        paper(f, [("One", 0, None), ("Two", 0, None), ("Three", 0, None)])
        form(g)
        add = P.add("b.pdf", g.read_bytes(), {})["path"]
        o = self.save(f, [{"d": "0", "n": 2}, {"d": "1", "n": 0}, {"d": "0", "n": 0, "turn": 1}], "joined", docs={"1": add}, values={"1": {"0:0": "From the other file"}})
        t = [subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), o, "-"], capture_output=True, text=True).stdout for n in (1, 2, 3)]
        self.assertEqual([x.split()[0] for x in t], ["Three", "Form", "One"])
        self.assertIn("From the other file", t[1])
        p = P.look({"path": o})["pages"]
        self.assertEqual([round(x["w"]) for x in p], [420, 420, 595])
        for bad in ([], [{"d": "0", "n": 9}], [{"d": "0", "n": 0}] * 2):
            with self.assertRaises(ValueError):
                self.save(f, bad)

    def test_form(self):
        f = OUT / "form.pdf"
        form(f)
        x = {v["name"]: v for v in P.look({"path": str(f)})["pages"][0]["fields"] if v["kind"] != "radio"}
        self.assertEqual([x[k]["kind"] for k in ("name", "notes", "code", "agree", "town")], ["text", "text", "text", "check", "choice"])
        self.assertTrue(x["fixed"]["fixed"])
        v = {x["name"]["id"]: "Žofie Müller 山田", x["notes"]["id"]: "A longer text that has to go over several lines.\nAnd a new one.", x["code"]["id"]: "DE12345678", x["agree"]["id"]: True, x["town"]["id"]: "Paris", x["fixed"]["id"]: "yes", "0:7": True}
        o = self.save(f, [{"d": "0", "n": 0}], "form out", values={"0": v})
        y = {a["name"] + (a.get("on") or ""): a["value"] for a in P.look({"path": o})["pages"][0]["fields"]}
        self.assertEqual(y, {"name": "Žofie Müller 山田", "notes": "A longer text that has to go over several lines.\nAnd a new one.", "code": "DE123456", "agree/Yes": True, "town": "Paris", "fixed": "no", "size/S": False, "size/L": True})
        with pikepdf.open(o) as p:
            self.assertEqual(str(p.Root.AcroForm.Fields[4].V), "p")
            self.assertNotIn("/NeedAppearances", p.Root.AcroForm)
        o = self.save(o, [{"d": "0", "n": 0}], "form off", values={"0": {x["agree"]["id"]: False, "0:6": True}})
        y = {a["name"] + (a.get("on") or ""): a["value"] for a in P.look({"path": o})["pages"][0]["fields"]}
        self.assertEqual([y["agree/Yes"], y["size/S"], y["size/L"]], [False, True, False])

    def test_password(self):
        f = OUT / "locked.pdf"
        paper(OUT / "l0.pdf", [("Secret", 0, None)])
        with pikepdf.open(OUT / "l0.pdf") as p:
            p.save(f, encryption=pikepdf.Encryption(owner="cat", user="cat", R=6))
        self.assertTrue(P.look({"path": str(f)})["password"])
        self.assertTrue(P.look({"path": str(f), "password": "dog"})["wrong"])
        self.assertEqual(len(P.look({"path": str(f), "password": "cat"})["pages"]), 1)
        o = self.save(f, [{"d": "0", "n": 0, "turn": 1}], "locked out")
        with self.assertRaises(pikepdf.PasswordError):
            pikepdf.open(o)
        self.assertTrue(P.page({"path": o, "n": "0"})[0])

    def test_not_allowed(self):
        paper(OUT / "l0.pdf", [("Rules", 0, None)])
        f = OUT / "rules.pdf"
        with pikepdf.open(OUT / "l0.pdf") as p:
            p.save(f, encryption=pikepdf.Encryption(owner="boss", user="", R=6, allow=pikepdf.Permissions(modify_other=False, modify_assembly=False, modify_annotation=False, modify_form=False)))
        self.assertEqual(P.look({"path": str(f)})["rights"], {"pages": False, "marks": False, "form": False})
        with self.assertRaises(ValueError):
            self.save(f, [{"d": "0", "n": 0, "turn": 1}])

    def test_saving_over(self):
        f = OUT / "over.pdf"
        paper(f, [("One", 0, None), ("Two", 0, None)])
        was, st = f.read_bytes(), P.look({"path": str(f)})["stamp"]
        r = P.post({"action": "save", "docs": {"0": str(f)}, "pages": [{"d": "0", "n": 1}], "stamp": st})
        self.assertEqual((r["path"], len(P.look({"path": str(f)})["pages"])), (str(f.resolve()), 1))
        self.assertEqual((OUT / "over (before).pdf").read_bytes(), was)
        with self.assertRaises(ValueError):
            P.post({"action": "save", "docs": {"0": str(f)}, "pages": [{"d": "0", "n": 0}], "stamp": st - 5})
        self.assertFalse(list(OUT.glob(".doodle-*")))

if __name__ == "__main__":
    unittest.main()
