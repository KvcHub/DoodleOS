"""What Apps Did: telling a microphone from a speaker, a camera from a shared screen, and keeping a tidy log."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ["DOODLE_DEV"] = "1"
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "services/doodled"))
import traces  # noqa: E402

def node(i, cls, state="running", **p):
    return {"id": i, "type": "PipeWire:Interface:Node", "info": {"state": state, "props": {"media.class": cls, **{k.replace("_", "."): v for k, v in p.items()}}}}

def link(i, a, b):
    return {"id": i, "type": "PipeWire:Interface:Link", "info": {"output-node-id": a, "input-node-id": b}}

class T(unittest.TestCase):
    def kinds(self, *o):
        return [(k, p.get("application.name")) for k, p, _c in traces.uses({x["id"]: x for x in o})]

    def test_uses(self):
        mic, spk = node(1, "Audio/Source"), node(2, "Audio/Sink")
        cam, shared = node(3, "Video/Source"), node(4, "Video/Source", node_name="xdg-desktop-portal-wlr")
        a = lambda c, **k: node(9, c, application_name="Zoom", **k)
        self.assertEqual(self.kinds(mic, a("Stream/Input/Audio"), link(20, 1, 9)), [("mic", "Zoom")])
        self.assertEqual(self.kinds(spk, a("Stream/Input/Audio"), link(20, 2, 9)), [])
        self.assertEqual(self.kinds(mic, a("Stream/Input/Audio", state="suspended"), link(20, 1, 9)), [])
        self.assertEqual(self.kinds(mic, a("Stream/Input/Audio"), ), [])
        self.assertEqual(self.kinds(cam, a("Stream/Input/Video"), link(20, 3, 9)), [("cam", "Zoom")])
        self.assertEqual(self.kinds(shared, a("Stream/Input/Video"), link(20, 4, 9)), [("screen", "Zoom")])
        self.assertEqual(self.kinds(mic, node(9, "Stream/Input/Audio", **{"node_link-group": "x"}), link(20, 1, 9)), [])

    def test_log(self):
        traces._log.clear()
        t, real = [time.mktime((2026, 12, 14, 12, 0, 0, 0, 0, -1))], time.time
        traces.time.time = lambda: t[0]
        try:
            d = "2026-12-14"
            traces.put("pipewire", {("prog:x", "mic")})
            t[0] += 100
            traces.put("pipewire", set())
            t[0] += 10
            traces.put("device", {("prog:x", "mic")})            # a hiccup: the same one goes on
            self.assertEqual(len(traces._log[d]["prog:x"]["mic"]), 1)
            t[0] += 50
            traces.put("pipewire", {("prog:x", "mic")})          # known twice, counted once
            traces.put("device", set())
            self.assertIn(("prog:x", "mic"), traces._now)
            traces.put("pipewire", set())
            self.assertEqual([b - a for a, b in traces._log[d]["prog:x"]["mic"]], [160])
            t[0] += 60
            traces.put("pipewire", {("prog:x", "mic")})
            self.assertEqual(len(traces._log[d]["prog:x"]["mic"]), 2)
            t[0] += 13 * 3600                                    # past midnight
            traces.save()
            self.assertEqual(len(traces._log["2026-12-15"]["prog:x"]["mic"]), 1)
        finally:
            traces.time.time = real

    def test_names(self):
        for unit, app in (("flatpak:us.zoom.Zoom", "us.zoom.Zoom.desktop"), ("app:chromium.desktop", "chromium.desktop"), ("unit:foot-server", "foot.desktop"),
                          ("unit:doodled", "doodleos"), ("app:doodle:org.ada.Dice", "doodle:org.ada.Dice"), ("unit:whatever", "prog:whatever")):
            self.assertEqual(traces._net_app(unit), app)

if __name__ == "__main__":
    unittest.main()
