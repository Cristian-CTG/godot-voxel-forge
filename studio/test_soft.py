#!/usr/bin/env python3
"""Checks the characters with skin. Needs native/soft built; with Godot, also how they are seen there:   python3 studio/test_soft.py"""
import json, os, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(HERE))
import soft
from studio import Server, Trouble

CONE = """from soft.shape import *
PAINT = {"red": "#c04030", "blue": "#3050c0", "white": "#ffffff"}
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0)), "Body": ("Root", (0, 0, .1), (0, 0, .5)), "Neck": ("Body", (0, 0, .5), (0, 0, .6)), "Head": ("Neck", (0, 0, .6), (0, 0, .9))}
STRIPES = [("cone", "z", .2, .4, [(1, "blue")])]
def build():
    b = Body()
    skin(b, [level(z, 0, r, -r, r, 12, 2) for z, r in ((0, .3), (.2, .25), (.4, .2), (.9, .05))], "red", {"Body": 1}, "cone", ends=(False, False))      # open at both ends
    return b
"""


def glb(path):
    d = Path(path).read_bytes()
    n = struct.unpack("<I", d[12:16])[0]
    return json.loads(d[20:20 + n]), d[28 + n:]


def read(j, b, i):
    a = j["accessors"][i]
    v = j["bufferViews"][a["bufferView"]]
    k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    c = {5126: "f", 5123: "H", 5125: "I", 5121: "B"}[a["componentType"]]
    o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    l = struct.unpack_from(f"<{a['count'] * k}{c}", b, o)
    return [l[x:x + k] for x in range(0, len(l), k)]


@unittest.skipUnless((KIT / "native/soft/target/release" / ("soft.exe" if os.name == "nt" else "soft")).is_file(), "needs native/soft built")
class Soft(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="soft-test-"))
        self.addCleanup(shutil.rmtree, self.dir)

    def make(self, code, **a):
        (self.dir / "piece.py").write_text(code, encoding="utf-8")
        return soft.build(self.dir / "piece.py", **a)[0]

    def test_an_open_shape_looks_outwards(self):
        for style in soft.STYLES:
            with self.subTest(style):
                s = self.make(CONE, style=style, save=self.dir / "a.glb", still=True)
                self.assertTrue(s["ok"] and not s["fix"], s)
                j, b = glb(self.dir / "a.glb")
                p = j["meshes"][0]["primitives"][0]
                v, t = read(j, b, p["attributes"]["POSITION"]), [x[0] for x in read(j, b, p["indices"])]
                out = 0
                for i in range(0, len(t), 3):
                    a, c, d = (v[x] for x in t[i:i + 3])
                    e, f = [c[k] - a[k] for k in range(3)], [d[k] - a[k] for k in range(3)]
                    out += (e[1] * f[2] - e[2] * f[1]) * a[0] + (e[0] * f[1] - e[1] * f[0]) * a[2] > 0      # away from the axis
                n = len(t) // 3
                self.assertEqual(out, n if style == "lowpoly" else n // 2)      # in a drawing the other half is the line, turned around
                self.assertEqual(s["line"], 0 if style == "lowpoly" else n // 2)
                self.assertEqual("toon" in j["materials"][0].get("extras", {}), style == "toon")

    def test_errors_say_where(self):
        for change, said in (("\"red\", {\"Body\": 1}|\"green\", {\"Body\": 1}", "part 'cone': the colour 'green' is not in PAINT"), ("{\"Body\": 1}|{\"Boby\": 1}", "the bone 'Boby', and it is not in BONES"), ("    b = Body()|    b = Body(); 1 / 0", "line 6: b = Body(); 1 / 0"),
                             ("def build():|def build(:", "line 5"), ("def build|def other", "needs a function build()"), ("\"Head\": (\"Neck\"|\"Head\": (\"Nek\"", "its parent Nek")):
            with self.subTest(said):
                s = self.make(CONE.replace(*change.split("|")), still=True)
                self.assertFalse(s["ok"])
                self.assertIn(said, s["text"])

    def test_measures_what_a_person_would_say(self):
        bad = CONE.replace("((0, .3)", "((.05, .3)") + """CLIPS = {"stare": {"seconds": .5, "loop": True, "keys": {0: {"Head": (25, 0, 0)}}}, "fixed": {"seconds": .5, "face": 0, "keys": {0: {"Head": (25, 0, 0)}}}, "dive": {"seconds": .5, "keys": {0: {"Body.loc": (0, 0, 0)}, .5: {"Body.loc": (0, 0, -.2)}}}}
"""
        fix = "\n".join(self.make(bad)["fix"])
        self.assertIn("its lowest point is at 0.050 m", fix)
        self.assertIn("clip stare: the face looks 25 degrees down", fix)
        self.assertNotIn("clip fixed", fix)
        self.assertRegex(fix, "clip dive: something sinks 15 cm")

    def test_the_example_in_both_styles(self):
        server = Server(str(self.dir))
        for style in soft.STYLES:
            with self.subTest(style):
                text, pic, ok = server.call("soft", {"target": str(KIT / "examples/gnome.py"), "style": style, "save": f"{style}.glb"})
                self.assertTrue(ok and pic and "gnome.py: OK" in text, text)      # its jump bends the knees: with the feet hanging from the hips it would sink
                j, _ = glb(self.dir / f"{style}.glb")
                self.assertEqual(sorted(a["name"] for a in j["animations"]), ["idle", "jump", "walk", "wave"])
                self.assertEqual(next(m for m in j["meshes"] if m["name"] == "face")["extras"]["targetNames"], ["blink", "happy", "angry", "surprise"])
        # its own .glb serves as a library for another
        code = (KIT / "examples/gnome.py").read_text(encoding="utf-8") + '\nCLIPS = {"walk": {"from": "walk", "loop": True}, "lost": {"from": "walk"}}\n'
        s = self.make(code, library=str(self.dir / "lowpoly.glb"), style="lowpoly")
        self.assertEqual((s["fix"], sorted(s["clips"])), ([], ["lost", "walk"]))
        self.assertEqual(self.make(code, style="lowpoly")["lack"], ["walk", "lost"])
        if shutil.which("godot") or shutil.which("godot4"):
            (self.dir / "project.godot").write_text("config_version=5\n", encoding="utf-8")
            self.addCleanup(server.end)
            for style in soft.STYLES:
                text = server.call("show", {"target": f"{style}.glb"})[0]
                self.assertNotIn("FIX", text)

    def test_it_is_plain_data_and_always_the_same(self):
        a, b = (soft.build(KIT / "examples/gnome.py", save=self.dir / f"{n}.glb")[1] for n in "ab")
        self.assertEqual(a, b)
        self.assertEqual((self.dir / "a.glb").read_bytes(), (self.dir / "b.glb").read_bytes())
        for wrong, said in ((CONE.replace(".9, .05", ".9, float('nan')"), "not JSON compliant"), (CONE.replace('"#ffffff"', '"white"'), "PAINT 'white': 'white' is not a colour"), (CONE + 'CLIPS = {"a": {"seconds": 1, "keys": {0: {"Tail": (1, 0, 0)}}}}\n', "there is no bone Tail"), ("import sys; sys.exit(3)", "ended before it was read")):
            with self.subTest(said):
                try: text = self.make(wrong)["text"]
                except soft.Trouble as e: text = str(e)
                self.assertIn(said, text)

    def test_what_is_not_ours_stays(self):
        server = Server(str(self.dir))
        (self.dir / "mine.glb").write_bytes(b"mine")
        (self.dir / "piece.py").write_text(CONE, encoding="utf-8")
        for a in ({"save": "mine.glb"}, {"save": "../out.glb"}, {"style": "clay"}, {"size": 300}, {"library": "none.glb"}):
            with self.subTest(a), self.assertRaises(Trouble):
                server.call("soft", {"target": "piece.py", **a})
        self.assertEqual((self.dir / "mine.glb").read_bytes(), b"mine")


if __name__ == "__main__":
    unittest.main()
