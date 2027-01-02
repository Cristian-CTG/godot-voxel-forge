#!/usr/bin/env python3
"""Checks the characters with skin. Needs native/soft built; with Godot, also how they are seen there:   python3 studio/test_soft.py"""
import json, math, os, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["SOFT_TWEAKS"] = tempfile.mkdtemp(prefix="tweaks")      # the parts as the code has them, whatever was moved by hand in this copy
KIT = HERE.parent
sys.path.insert(0, str(HERE))
import soft
from studio import Server, Trouble, godot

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
        self.assertRegex(fix, "clip dive: cone sinks 15 cm")

    def test_what_goes_wrong_when_it_moves(self):
        arm = '''from soft.shape import *
PAINT = {"red": "#c04030", "blue": "#3050c0"}
FLOOR = False
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0)), "Body": ("Root", (0, 0, .1), (0, 0, .5)), "UpperArm.L": ("Body", (.3, 0, .9), (.3, 0, .6)), "LowerArm.L": ("UpperArm.L", (.3, 0, .6), (.3, 0, .3))}
CLIPS = {"bend": {"seconds": .5, "keys": {0: {"LowerArm.L": (0, 0, 0)}, .5: {"LowerArm.L": (-80, 0, 0)}}}, "hit": {"seconds": .5, "keys": {0: {"UpperArm.L": (0, 0, 0)}, .5: {"UpperArm.L": (0, 40, 0)}}}, "hit2": {"seconds": .5, "keys": {0: {"UpperArm.L": (0, 0, 0)}, .5: {"UpperArm.L": (0, -40, 0)}}}}
def build():
    b = Body()
    skin(b, [level(z, 0, .15, -.15, .15, 12, 2) for z in (.1, .3, .5, .7, .9)], "red", {"Body": 1}, "trunk")
    ARM
    return b
'''
        one = self.make(arm.replace("ARM", 'limb(b, BONES, ["UpperArm.L", "LowerArm.L"], [(0, .05), (1, .04)], "blue", "arm")'))
        hits = [f for f in one["fix"] if "goes through" in f]
        self.assertEqual(len(hits), 1, one["fix"])      # towards the body it goes in, and away from it it does not
        self.assertRegex(hits[0], r"clip hit2?: goes through: arm.* into trunk")
        self.assertFalse([f for f in one["fix"] if "joint" in f and "in the air" not in f], one["fix"])      # limb() gives the loops. Here the arm is apart on purpose
        straw = self.make(arm.replace("ARM", 'skin(b, across([(.3, 0, .9), (.3, 0, .3)], [.05, .04], 10), "blue", [{"UpperArm.L": 1}, {"LowerArm.L": 1}], "arm")'))
        self.assertRegex("\n".join(straw["fix"]), "joint LowerArm.L bends 80 degrees in bend, and 'arm.*' has 0 loops there. It needs 3")
        two = self.make(arm.replace("ARM", 'skin(b, across([(.3, 0, .9), (.3, 0, .6)], [.05, .05], 10), "blue", {"UpperArm.L": 1}, "upper"); skin(b, across([(.3, 0, .6), (.3, 0, .3)], [.05, .04], 10), "blue", {"LowerArm.L": 1}, "lower")'))
        self.assertRegex("\n".join(two["fix"]), "'lower.*' and 'upper.*' touch when still and come apart")

    def test_what_hangs_leans_on_the_body_without_jumps(self):
        code = '''from soft.shape import *
PAINT = {"red": "#c04030", "blue": "#3050c0"}
FLOOR = False
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0)), "Body": ("Root", (0, 0, .1), (0, 0, .5)), "Tail": ("Body", (0, .2, .9), (0, .2, .4))}
CLIPS = {"lean": {"seconds": 2, "loop": True, "keys": {0: {"Body": (0, 0, 0)}, 1: {"Body": (-35, 0, 0)}}}}
HANGS
def build():
    b = Body()
    skin(b, [level(z, 0, .15, -.15, .15, 12, 2) for z in (.1, .3, .5, .7, .9)], "red", {"Body": 1}, "trunk")
    skin(b, across([(0, .2, .88), (0, .2, .4)], [.03, .03], 8), "blue", {"Tail": 1}, "rope")
    return b
'''
        stiff = self.make(code.replace("HANGS", "HANG = {}").replace('"keys": {0: {"Body": (0, 0, 0)}, 1: {"Body": (-35, 0, 0)}}', '"keys": {0: {"Body": (0, 0, 0)}, 1: {"Body": (-35, 0, 0), "Tail": (35, 0, 0)}}'))
        self.assertRegex("\n".join(stiff["fix"]), "rope .* into trunk")      # straight down, it goes into the trunk
        s = self.make(code.replace("HANGS", 'HANG = {"Tail": (1.5, .3, 60, 0)}'), save=self.dir / "a.glb")
        self.assertFalse([f for f in s["fix"] if "goes through" in f], s["fix"])
        j, b = glb(self.dir / "a.glb")
        tail = next(i for i, n in enumerate(j["nodes"]) if n["name"] == "Tail")
        a = j["animations"][0]
        k = next(a["samplers"][c["sampler"]] for c in a["channels"] if c["target"] == {"node": tail, "path": "rotation"})
        t, q = [x[0] for x in read(j, b, k["input"])], read(j, b, k["output"])
        fast = max(2 * math.degrees(math.acos(min(1, abs(sum(x * y for x, y in zip(*p)))))) / max((u - v) * 30, 1) for p, u, v in zip(zip(q, q[1:]), t[1:], t))
        self.assertLess(fast, 8)

    def test_a_closed_mouth_has_normals(self):
        code = CONE + "def face(open=0):\n    b = Body(); v = [(-.02, .3, .5), (.02, .3, .5), (.02, .3, .5 + open), (-.02, .3, .5 + open)]\n    b.add(v, [[0, 1, 2], [0, 2, 3]], 'white', {'Head': 1}, True, 'mouth', turn=False)\n    return b\nLOOKS = {'shout': {'open': .03}}\n"
        self.assertTrue(self.make(code, style="lowpoly", still=True, save=self.dir / "a.glb")["ok"])
        j, b = glb(self.dir / "a.glb")
        for m in j["meshes"]:
            for n in read(j, b, m["primitives"][0]["attributes"]["NORMAL"]):
                self.assertAlmostEqual(math.hypot(*n), 1, 3)

    def test_a_bone_that_turns_half_keeps_the_joint_wide(self):
        arm = '''from soft.shape import *
PAINT = {"blue": "#3050c0"}
FLOOR = False
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0)), "UpperArm.L": ("Root", (.3, 0, .9), (.3, -.01, .6)), "LowerArm.L": ("UpperArm.L", (.3, -.01, .6), (.3, 0, .3))}
CLIPS = {"bend": {"seconds": .5, "keys": {0: {"LowerArm.L": (0, 0, 0)}, .5: {"LowerArm.L": (-150, 0, 0)}}}}
def build():
    b = Body(); limb(b, BONES, ["UpperArm.L", "LowerArm.L"], [(0, .05), (1, .05)], "blue", "arm", n=8, pinched=PINCHED); return b
'''
        thin = lambda r: [f for f in r["fix"] if "gets thin" in f]
        straight = self.make(arm.replace("PINCHED", "False"), still=True, fine=0)
        pinched = self.make(arm.replace("PINCHED", "True"), still=True, fine=0)
        self.assertEqual(sum(n for _, n in straight["parts"]) - sum(n for _, n in pinched["parts"]), 8)
        was = self.make(arm.replace("PINCHED", "True"))
        self.assertRegex(" ".join(thin(was)), "Put 'LowerArm.L' in HALF")
        now = self.make(arm.replace("PINCHED", "True") + 'HALF = {"LowerArm.L"}\n', save=self.dir / "half.glb", look="joints")
        self.assertFalse(thin(now), now["fix"])
        j, b = glb(self.dir / "half.glb"); names = [n.get("name") for n in j["nodes"]]
        self.assertEqual(names.count("HalfLowerArm.L") + names.count("HalfLowerArm.R"), 2)
        a = j["animations"][0]; turn = lambda n: read(j, b, a["samplers"][next(c["sampler"] for c in a["channels"] if c["target"]["path"] == "rotation" and names[c["target"]["node"]] == n)]["output"])
        ang = lambda q: 2 * math.degrees(math.acos(min(1, abs(q[3]))))
        self.assertAlmostEqual(max(map(ang, turn("LowerArm.L"))), 150, delta=1)
        self.assertAlmostEqual(max(map(ang, turn("HalfLowerArm.L"))), 75, delta=1)      # it is written in the clip: any engine plays it
        self.assertIn("HALF names the bone 'Tail'", self.make(arm.replace("PINCHED", "True") + 'HALF = {"Tail"}\n')["text"])

    def test_an_arm_that_begins_in_the_air(self):
        code = '''from soft.shape import *
PAINT = {"blue": "#3050c0"}
FLOOR = False
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0)), "Chest": ("Root", (0, 0, .5), (0, 0, 1)), "UpperArm.L": ("Chest", (.25, 0, .9), (.32, -.01, .6)), "LowerArm.L": ("UpperArm.L", (.32, -.01, .6), (.34, 0, .3))}
CLIPS = {"lift": {"seconds": .5, "keys": {0: {"UpperArm.L": (0, 0, 0)}, .5: {"UpperArm.L": (0, -60, 0)}}}}
def build():
    b = Body(); skin(b, [level(z, 0, .2, -.12, .12, 10, 2.5) for z in (.5, .8, 1)], "blue", {"Chest": 1}, "trunk")
    limb(b, BONES, ["UpperArm.L", "LowerArm.L"], [(0, .05), (1, .04)], "blue", "arm", n=8, into=INTO); return b
'''
        air = lambda s: [f for f in s["fix"] if "begins in the air" in f or "comes out of the body" in f]
        self.assertRegex(" ".join(air(self.make(code.replace("INTO", "None")))), "joint UpperArm.L: 'arm.*' begins in the air: 0 %")
        self.assertFalse(air(self.make(code.replace("INTO", "(.1, 0, .9)"))))

    def test_moves_without_a_library(self):
        every = set("idle walk run sprint crouch sneak punch hurt interact repair swing jump_start jump_air jump_land death wave".split())
        code = '''from soft.shape import *
from soft import moves
PAINT = {"skin": "#7fa35c"}
K = SIZE
at = lambda *p: tuple(v * K for v in p)
BONES = {"Root": ("", at(0, 0, 0), at(0, .2, 0)), "Body": ("Root", at(0, 0, .95), at(0, 0, 1.1)), "Chest": ("Body", at(0, 0, 1.2), at(0, 0, 1.45)), "Head": ("Chest", at(0, 0, 1.5), at(0, 0, 1.75)),
 "UpperArm.L": ("Chest", at(.2, 0, 1.4), at(.27, -.01, 1.12)), "LowerArm.L": ("UpperArm.L", at(.27, -.01, 1.12), at(.30, .04, .86)), "Wrist.L": ("LowerArm.L", at(.30, .04, .86), at(.30, .05, .76)),
 "UpperLeg.L": ("Body", at(.1, 0, .9), at(.11, .01, .5)), "LowerLeg.L": ("UpperLeg.L", at(.11, .01, .5), at(.11, -.02, .09)), "Foot.L": ("LowerLeg.L", at(.11, -.02, .09), at(.12, .13, .03))}
CLIPS = {n: {"move": n} for n in moves.ALL}
def build():
    b = Body(); skin(b, [level(z * K, 0, h * K, -.1 * K, .1 * K, 8, 2.3) for z, h in ((.86, .15), (1.15, .14), (1.45, .15))], "skin", [{"Body": 1}, {"Body": .5, "Chest": .5}, {"Chest": 1}], "trunk")
    skin(b, [level(z * K, 0, .09 * K, -.1 * K, .1 * K, 8, 2) for z in (1.48, 1.75)], "skin", {"Head": 1}, "head"); a = b.mark()
    limb(b, BONES, ["UpperArm.L", "LowerArm.L"], [(0, .05 * K), (1, .04 * K)], "skin", "arm", n=8, root="Chest"); limb(b, BONES, ["UpperLeg.L", "LowerLeg.L"], [(0, .08 * K), (1, .05 * K)], "skin", "leg", n=8, root="Body")
    skin(b, [level(z * K, .115 * K, .05 * K, -.08 * K, .15 * K, 8, 3) for z in (0, .07)], "skin", {"Foot.L": 1}, "foot"); b.mirror(*a); return b
'''
        long = []
        for k in ("1", ".3"):
            s = self.make(code.replace("SIZE", k))
            self.assertEqual(set(s["clips"]), every)
            self.assertFalse([f for f in s["fix"] if "sinks" in f or "repeat" in f or "looks" in f], s["fix"])      # feet on the ground, whole turns and the face ahead
            long.append(s["clips"]["walk"])
        self.assertLess(long[1], long[0] * .7)      # short legs take quicker steps
        s = self.make(code.replace("SIZE", "1") + 'CLIPS = {"run": {"from": "Jog_Fwd_Loop", "loop": True}, "dance": {"from": "Dance_Loop"}}\n')
        self.assertEqual((s["lent"], s["lack"]), (["run"], ["dance"]))      # what is known is made here, and the rest is said
        self.assertIn("there is no move 'fly'", self.make(code.replace("SIZE", "1") + 'CLIPS = {"a": {"move": "fly"}}\n')["text"])
        self.assertIn("Missing: Chest", self.make(CONE + 'CLIPS = {"a": {"move": "walk"}}\n')["text"])

    def test_a_folded_face_is_seen(self):
        code = '''from soft.shape import *
import math
PAINT, STYLE, FLOOR = {"c": "#806040"}, "lowpoly", False
BONES = {"Root": ("", (0,0,0), (0,.1,0)), "Body": ("Root", (0,0,.2), (0,0,.5))}
CLIPS = {"a": {"seconds": .4, "keys": {0: {"Body": (0,0,0)}, .4: {"Body": (5,0,0)}}}}
def build():
    b = Body(); H, W, S = FOLD
    v = [(-.2,0,.3),(0,W,.3+H),(.2+S,0,.3),(0,-W,.3+H)]; v += [(x,f,0) for x,f,z in v]
    b.add(v, [[0,1,2,3],[7,6,5,4],[0,4,5,1],[1,5,6,2],[2,6,7,3],[3,7,4,0]], "c", {"Body": 1}, name="box"); return b
'''
        for p in ((-.12, .3, 0), (.12, .05, 0), (.25, .12, .2)):      # its middle is under its own fold: it was taken for hidden, and left a hole
            self.assertEqual(self.make(code.replace('FOLD', str(p)))['unseen'], 0, p)

    def test_clothes_that_are_taken_off(self):
        code = '''from soft.person import *
from soft.shape import *
P = Person(tall=1.65, heads=5.8, bust=.014, cuts={"arm": [.25], "leg": [.24]}); BONES, HALF, HEAD = P.BONES, P.HALF, P.HEAD; STYLE, QUADS = "lowpoly", True
PAINT = {"skin": "#d99a78", "top": "#cfcac2", "short": "#2f3b55", "hem": "#43506d"}; TAKE_OFF = {"top", "shorts"}
CLIPS = {n: {"move": n} for n in ("walk", "crouch", "punch", "wave")}
def build():
    b = Body(); m = P.mesh("skin"); m.nose(b, "skin"); m.ears(b, "skin")
    m.wear("top", m.torso(.3) | m.arms(0, .25), "top", .008); m.wear("shorts", m.hips() | m.torso(0, .1) | m.legs(0, .24), "short", .009, edge="hem")
    return {"body": b, **m.into(b, apart={"top", "shorts"})}
'''
        s = self.make(code)
        self.assertEqual((s['ok'], s['fix'], set(s['triangles'])), (True, [], {'body', 'top', 'shorts'}))
        self.assertIn('no garment is called hat', self.make(code.replace('apart={"top", "shorts"}', 'apart={"hat"}'))['text'])

    def test_a_person_of_one_skin(self):
        code = '''from soft.person import *
from soft.shape import *
P = Person(tall=2.05, heads=7.2, legs=.44, shoulders=.150, chest=.118, waist=.098, hips=.100, deep=.082, belly=.010, thigh=.064, calf=.045)
BONES, HALF, STYLE, PAINT = P.BONES, P.HALF, "lowpoly", {"skin": "#808080", "cloth": "#604030"}
CLIPS = {"run": {"move": "run"}}
def build():
    b = Body(); m = P.mesh("skin"); m.wear("trousers", m.hips() | m.legs(0, .47), "cloth", lambda p: .012 + .012 * (p.z < P.crotch)); m.into(b); return b
'''
        s = self.make(code)
        self.assertEqual(s["unseen"], 0)      # a folded face is not under itself: the seat of the trousers went away
        self.assertFalse([f for f in s["fix"] if "joint" in f or "air" in f], s["fix"])
        closed = '''from soft.person import *
from soft.shape import *
import collections
PAINT, STYLE = {"skin": "#808080"}, "lowpoly"
def build():
    for own in ({}, dict(tall=2.05, heads=7.2, shoulders=.15, arm=.046, fingers=3), dict(tall=.9, heads=3, legs=.3)):
        m = Person(**own).mesh(); e = collections.Counter((min(a, b), max(a, b)) for q in m.f for a, b in zip(q, q[1:] + q[:1]))
        assert set(e.values()) == {2}, f"open: {own}"
        assert all(len(q) == 4 for q, t in zip(m.f, m.tag) if t[0] in ("torso", "neck")), "a face of the trunk without four sides"
        assert sum(len(q) != 4 for q, t in zip(m.f, m.tag) if t[0] == "hips") == 4, "only the two ends of the strip between the legs are points"
        assert all(abs(sum(w.values()) - 1) < 1e-6 for w in m.w), "shares"
    b = Body(); P = Person(); BONES.update(P.BONES); P.mesh().into(b); return b
BONES = dict(Person().BONES)
'''
        self.assertTrue(self.make(closed, still=True)["ok"], self.make(closed, still=True))
        self.assertIn("there is no measure wings", self.make(closed + "Person(wings=2)\n", still=True)["text"])

    def test_cloth_is_stretched_and_hair_ends_in_points(self):
        code = '''from soft.person import *
from soft.shape import *
PAINT, STYLE, QUADS = {"skin": "#808080"}, "lowpoly", True
P = Person(bust=.03, cuts={"leg": [.185]}); BONES = P.BONES
def build():
    m = P.mesh(); faces = m.torso(.35, .65); m.wear("top", faces, "skin", .008, taut=1.0); l = m.layers[0]; taut, loose = m.stretch(l), m.shell(l["out"])
    front = [k for k in {k for i in faces for k in m.f[i]} if m.normal[k].y > .2]
    assert all(taut(k).y >= loose(k).y - 1e-9 for k in front), "the cloth went in"
    assert any(taut(k).y > loose(k).y + .005 for k in front if abs(m.v[k].x) < 1e-6), "the valley is not covered"
    hem = [r for r in m.rings["leg"] if max(m.v[k].z for k in r) - min(m.v[k].z for k in r) < .006 * P.T]
    assert hem, "no straight loop"
    b = Body(); m.into(b)
    try: strands(b, [[(0, 0, 1), (.1, 0, 1)], [(0, 0, .9), (.1, 0, .9)]], [], "skin", {"Head": 1})
    except ValueError as e: assert "1 columns, and 0 tips" in str(e)
    else: assert False, "tips are not counted"
    return b
'''
        s = self.make(code, still=True); self.assertTrue(s["ok"], s)

    def test_a_shoulder_with_a_neck(self):
        code = '''from soft.person import *
from soft.shape import *
PAINT, STYLE, QUADS = {"skin": "#808080"}, "lowpoly", True
P = Person(); BONES, HALF = P.BONES, P.HALF
CLIPS = {n: {"move": n} for n in ("wave", "punch")}
def build():
    b = Body(); m = P.mesh(); SPOIL; m.into(b); return b
'''
        self.assertEqual(self.make(code.replace("SPOIL", "pass"))["fix"], [])
        # the points around the shoulder half and half, and the joint too deep
        code = code.replace("SPOIL", "m.w = [{k: .6 if k.startswith('Shoulder') else .4 for k in w} if {k[:-2] for k in w} == {'Shoulder', 'UpperArm'} else w for w in m.w]")
        bad = self.make(code.replace("BONES, HALF = P.BONES, P.HALF", "P.sh = V((P.sh.x * .6, P.sh.y, P.sh.z)); HALF = P.HALF; BONES = {k: (p, tuple(P.sh) if k == 'UpperArm.L' else a, tuple(P.sh) if k == 'Shoulder.L' else b) for k, (p, a, b) in P.BONES.items()}"))["fix"]
        self.assertTrue(any("UpperArm" in f and "gets a neck" in f for f in bad), bad)

    def test_the_outline_of_a_drawing(self):
        code = '''from soft.person import *
from soft.shape import *
from soft.fit import Fit
PAINT, STYLE, QUADS = {"skin": "#808080"}, "lowpoly", True
P = Person(); BONES = P.BONES
def rows(wide):      # the drawing: the same person, with the hips and the belly so many times wider
    b = Body(); Person().mesh().into(b); f = Fit({"front": [[]] * 201, "side": [[]] * 201}, P); have = f.now([b]); out = {"front": [], "side": []}
    for r in range(201):
        k = 1 + (wide - 1) * max(0, 1 - abs(1 - r / 200 - .58) / .06); x = have.get(("trunk", "x"), {}).get(r); y = have.get(("body", "y"), {}).get(r)
        out["front"].append([[-x[1] * k, x[1] * k]] if x else []); out["side"].append([[y[0] * k, y[1] * k]] if y else [])
    return out
def build():
    b = Body(); P.mesh().into(b); was = list(b.v); head = [i for i, w in enumerate(b.w) if w.get("Head", 0) > .5]; want = rows(1.15); f = Fit(want, P).learn([b]); before = f.now([b]); f(b); after = f.now([b])
    miss = lambda have: sum(abs(have["trunk", "x"][r][1] - want["front"][r][0][1]) for r in range(78, 92)) / 14
    assert miss(after) < miss(before) * .4, f"{miss(before):.4f} {miss(after):.4f}"
    assert all((b.v[i] - was[i]).length < 1e-9 for i in head), "a face is not pulled"
    return b
'''
        s = self.make(code, still=True); self.assertTrue(s["ok"], s)

    def test_a_trunk_step_by_step(self):
        code = '''from soft.person import Person
from soft.parts import TORSO, torso
from soft.shape import *
import collections
P = Person(); STYLE, QUADS, FLOOR = "lowpoly", True, False; PAINT = {"clay": "#808080"}; BONES = {"Root": ("", (0, 0, 0), (0, .1, 0))}
def build():
    for step in range(1, len(TORSO) + 1):
        m, rows = torso(P, step); v, f = m.whole(); e = collections.Counter((a, b) for q in f for a, b in zip(q, q[1:] + q[:1]))
        assert max(e.values()) == 1 and all(p.x > -1e-9 for p in m.v), f"step {step}: two faces on the same side of an edge"
        loops = sorted(len(h) for h in m.holes()); want = [7, 7] + [6] * (step >= 7) if step < 12 else [6, 7, 8]
        assert loops == sorted(want) or step == 11 and loops == [6, 7, 8], f"step {step}: open loops of {loops}"
        assert all(len(q) in (4, 5) for q in f), f"step {step}: a face that is not of four sides"
    assert len(rows["arm"]) == 6 and len(rows["leg"]) == 8
    back = lambda name: m.v[rows[name][-1]].y / P.T      # the S of the spine: out at the shoulder blades, in at the waist, out at the seat
    assert back("armpit") < back("waist") - .015 and back("edge") < back("waist") - .025 and back("edge") < back("armpit"), "the back is straight"
    assert all(0 < m.v[rows[n][6]].x < .0105 * P.T for n in ("edge", "hip", "waist", "armpit", "shoulder")), "the lines beside the middle of the back are close to it"
    assert all(m.v[rows[n][7]].y > m.v[rows[n][6]].y + .001 * P.T for n in ("hip", "waist", "under", "armpit", "shoulder")) and m.v[rows["hip"][7]].y - m.v[rows["hip"][6]].y < m.v[rows["waist"][7]].y - m.v[rows["waist"][6]].y, "the middle line of the back goes in: the furrow of the spine"
    assert len(rows["neck"]) == 8 and 0 < m.v[rows["neck"][6]].x < .02 * P.T and len(rows["throat"]) == 7, "the loop of the back ends before the base of the neck, or goes past it"
    b = Body(); m.into(b, "clay", {"Root": 1}, "trunk"); return b
'''
        s = self.make(code, still=True); self.assertTrue(s["ok"], s); self.assertEqual(s["triangles"]["body"], 222)

    def test_a_leg_step_by_step(self):
        code = '''from soft.person import Person
from soft.parts import LEG, leg
from soft.shape import *
import collections
P = Person(); STYLE, QUADS, FLOOR = "lowpoly", True, False; PAINT = {"clay": "#808080"}; BONES = {"Root": ("", (0, 0, 0), (0, .1, 0))}
def build():
    for step in range(1, len(LEG) + 1):
        m, rows = leg(P, step); v, f = m.whole(); e = collections.Counter((a, b) for q in f for a, b in zip(q, q[1:] + q[:1]))
        assert max(e.values()) == 1, f"step {step}: two faces on the same side of an edge"
        assert sorted(len(h) for h in m.holes()) == [8, 8], f"step {step}: it is open somewhere else than at its two ends"
    y = lambda i: m.v[i].y; k = rows["knee"]; top = [m.v[i].z for i in rows["top"]]
    assert len(rows["over"]) == len(rows["over_back"]) == 3 and all(len(q) == 4 for q in f), "three cuts in front and three behind, and after the tips are joined all the faces have four sides again"
    assert y(k[2]) > max(y(rows["over"][1]), y(rows["under"][1])) and y(k[6]) > max(y(rows["over_back"][1]), y(rows["under_back"][1])), "the kneecap goes out, and the back of the knee goes in"
    assert top[4] < top[2] < top[0] and min(top[5:]) > top[2], "the top goes down to the groin in front only"
    b = Body(); m.into(b, "clay", {"Root": 1}, "legs"); return b
'''
        s = self.make(code, still=True); self.assertTrue(s["ok"], s)

    def test_trunk_and_legs_joined(self):
        code = '''from soft.person import Person
from soft.parts import LOWER, lower
from soft.shape import *
import collections
P = Person(); STYLE, QUADS, FLOOR = "lowpoly", True, False; PAINT = {"clay": "#808080"}; BONES = {"Root": ("", (0, 0, 0), (0, .1, 0))}
def build():
    for step in range(1, len(LOWER) + 1):
        m, rows = lower(P, step); v, f = m.whole(); e = collections.Counter((a, b) for q in f for a, b in zip(q, q[1:] + q[:1]))
        assert max(e.values()) == 1, f"step {step}: two faces on the same side of an edge"
        assert not any(len(q) == 3 for q in f), f"step {step}: a triangle. He joins with bridges and cuts, which give faces of four sides"
    sides = collections.Counter(len(q) for q in f); assert set(sides) == {4, 5} and sides[5] == 2, sides
    assert sorted(len(h) for h in m.holes()) == [6, 7, 8], "only the arm, the neck and the ankle are open"
    y = lambda name, k: m.v[rows[name][k]].y / P.T; x = lambda name, k: m.v[rows[name][k]].x / P.T
    assert y("groin", 5) < y("edge", 5) < y("pelvis", 5) < y("hip", 5) < y("waist", 5), "the back goes out row by row, and the cut is what goes out most"
    assert 0 < y("leg_top", 5) - y("groin", 5) < .02, "the crease: the thigh is in from the seat, and only a little"
    assert x("groin", 6) < .008 and x("leg_top", 6) < .008, "both cheeks meet in the middle"
    assert abs(y("leg_top", 1) - y("edge", 1)) < .006, "in front the thigh goes up flush to the pelvis"
    b = Body(); m.into(b, "clay", {"Root": 1}, "body"); return b
'''
        s = self.make(code, still=True); self.assertTrue(s["ok"], s)

    def test_points_moved_by_hand(self):
        code = '''from soft.person import Person
from soft import parts
from soft.shape import *
import json, os, sys
P = Person(); STYLE, QUADS, FLOOR = "lowpoly", True, False; PAINT = {"clay": "#808080"}; BONES = {"Root": ("", (0, 0, 0), (0, .1, 0))}
def build():
    T = P.T; was, rows = parts.torso(P); file = parts.tweaks("torso"); file.write_text(json.dumps({"moves": {"waist:3": [.01, 0, .02], "waist:0": [.02, .01, 0], "nothing:9": [1, 1, 1]}}))
    try:
        m, rows = parts.torso(P); a, b = was.v[rows["waist"][3]], m.v[rows["waist"][3]]; c, d = was.v[rows["waist"][0]], m.v[rows["waist"][0]]
        assert abs(b.x - a.x - .01 * T) < 1e-9 and abs(b.z - a.z - .02 * T) < 1e-9, "the point was not moved"
        assert d.x == 0 and abs(d.y - c.y - .01 * T) < 1e-9, "a point of the middle stays in the middle"
        early, _ = parts.torso(P, 3); plain, _ = parts.torso(P, 3); assert all((x - y).length < 1e-12 for x, y in zip(early.v, plain.v))
        whole, rows = parts.lower(P); assert abs(whole.v[rows["waist"][3]].x - b.x) < 1e-9, "the trunk inside another part has the move too"
        sys.path.insert(0, os.environ["KIT_STUDIO"]); import edit
        assert edit.data("torso")["moved"] == 3 and edit.save({"part": "torso", "points": {str(rows["waist"][4]): [.05, 0, .6]}})["moves"] == 4
        assert edit.save({"part": "torso", "clear": True})["moves"] == 0
    finally: file.unlink()
    b = Body(); m.into(b, "clay", {"Root": 1}, "trunk"); return b
'''
        os.environ["KIT_STUDIO"] = str(HERE); s = self.make(code, still=True); self.assertTrue(s["ok"], s)

    def test_the_editor_answers_only_its_page(self):
        import urllib.request, urllib.error
        run = subprocess.Popen([sys.executable, str(HERE / "edit.py"), "--port", "0"], stdout=subprocess.PIPE, text=True)      # by itself: here soft is studio/soft.py
        at = run.stdout.readline().split()[1].rstrip(","); port = int(at.rsplit(":", 1)[1]); file = Path(os.environ["SOFT_TWEAKS"]) / ".edit-key"
        def ask(path, body=None, **head):
            try:
                with urllib.request.urlopen(urllib.request.Request(at + path, data=json.dumps(body).encode() if body is not None else None, headers=head), timeout=20) as r: return r.status, r.headers, r.read().decode()
            except urllib.error.HTTPError as e: return e.code, e.headers, e.read().decode()
        try:
            code, head, page = ask("/"); key = file.read_text().strip()
            self.assertTrue(code == 200 and json.dumps(key) in page and not head.get("Access-Control-Allow-Origin"), "the page has the key, and no other page may read it")
            self.assertEqual(ask("/data?part=torso")[0], 403)                                                           # without the key
            self.assertEqual(ask("/data?part=torso&key=" + key, Origin="https://other.example")[0], 403)               # another page, even with it
            self.assertEqual(ask("/data?part=torso&key=" + key, Host="other.example:%d" % port)[0], 403)               # a name that is led to this computer
            self.assertEqual(ask("/save", {"part": "torso", "clear": True}, Origin="null")[0], 403)                    # a page in a sandbox, without the key
            self.assertEqual(ask("/save", {"part": "torso", "clear": True, "key": key}, Origin="https://other.example")[0], 403)
            code, head, _ = ask("/data?part=torso&key=" + key, Origin="null"); self.assertTrue(code == 200 and head.get("Access-Control-Allow-Origin") == "null")      # the page opened as a file
            self.assertEqual(ask("/save", {"part": "torso", "clear": True, "key": key})[0], 200)
            if os.name != "nt": self.assertEqual(oct(file.stat().st_mode & 0o777), "0o600")
        finally: run.kill(); run.wait(); run.stdout.close()

    def test_a_hard_plate_turns_a_share_and_never_bends(self):
        code = CONE.replace('STRIPES', 'BONES["Plate"] = ("Neck", (.1, 0, .6), (.1, 0, .9))\nSTRIPES', 1).replace("    return b", "    skin(b, [level(z, 0, .1, -.1, .1, 8, 3) for z in (.7, .9)], 'blue', W, 'plate')\n    return b")
        code += 'CLIPS = {"nod": {"seconds": .5, "keys": {0: {"Head": (0, 0, 0)}, .5: {"Head": (80, 0, 0)}}}}\nRIGID = {"plate"}\nFOLLOW = {"Plate": ("Head", .25)}\n'
        good = self.make(code.replace("W,", '{"Plate": 1},'), save=self.dir / "a.glb")
        self.assertTrue(good["ok"], good)
        j, b = glb(self.dir / "a.glb"); names = [n.get("name") for n in j["nodes"]]; a = j["animations"][0]
        q = read(j, b, a["samplers"][next(c["sampler"] for c in a["channels"] if c["target"]["path"] == "rotation" and names[c["target"]["node"]] == "Plate")]["output"])
        self.assertAlmostEqual(max(2 * math.degrees(math.acos(min(1, abs(x[3])))) for x in q), 20, delta=.5)
        self.assertIn("'plate' is in RIGID", self.make(code.replace("W,", '{"Head": .5, "Neck": .5},'))["text"])
        self.assertIn("needs the same parent", self.make(code.replace("W,", '{"Plate": 1},').replace('("Head", .25)', '("Body", .25)'))["text"])

    def test_one_bone_from_near(self):
        code = CONE + 'CLIPS = {"nod": {"seconds": .5, "keys": {0: {"Head": (0, 0, 0)}, .5: {"Head": (30, 0, 0)}}}}\n'
        (self.dir / "piece.py").write_text(code, encoding="utf-8")
        said, pic = soft.build(self.dir / "piece.py", clip="nod", near="Head")
        self.assertTrue(said["ok"] and pic, said)
        self.assertNotEqual(pic, soft.build(self.dir / "piece.py", clip="nod")[1])
        with self.assertRaisesRegex(soft.Trouble, "there is no bone Hed"):
            self.make(code, clip="nod", near="Hed")

    def test_lines_on_the_edges_and_plates_that_slide(self):
        box_ = CONE.replace("ends=(False, False)", "ends=(True, True)")
        plain = self.make(box_, still=True, save=self.dir / "a.glb")
        drawn = self.make(box_ + 'EDGES = {"*": .004}\nFACETS = {"cone": .2}\n', still=True, save=self.dir / "b.glb")
        self.assertTrue(plain["ok"] and drawn["ok"])
        self.assertEqual(plain["triangles"], drawn["triangles"])      # it is paint
        self.assertNotEqual((self.dir / "a.glb").read_bytes(), (self.dir / "b.glb").read_bytes())
        code = CONE.replace("    return b", "    skin(b, [level(z, 0, .1, .3, .4, 8, 4) for z in (.1, .9)], 'blue', {'Head': 1}, 'plate')\n    return b") + 'CLIPS = {"nod": {"seconds": .5, "keys": {0: {"Head": (0, 0, 0)}, .5: {"Head": (30, 0, 0)}}}}\n'
        through = lambda c: [f for f in self.make(c)["fix"] if "goes through" in f]
        self.assertTrue(through(code))
        self.assertFalse(through(code + 'UNDER = [{"plate", "cone"}]\n'))

    def test_trousers_are_not_a_fault(self):
        code = '''from soft.shape import *
PAINT = {"red": "#c04030", "blue": "#3050c0"}
FLOOR = False
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0)), "Body": ("Root", (0, 0, .9), (0, 0, 1.1)), "UpperLeg.L": ("Body", (.1, 0, .85), (.1, 0, .45)), "LowerLeg.L": ("UpperLeg.L", (.1, 0, .45), (.1, 0, .1))}
CLIPS = {"step": {"seconds": .5, "keys": {0: {"UpperLeg.L": (0, 0, 0)}, .5: {"UpperLeg.L": (-45, 0, 0)}}}}
def build():
    b = Body()
    skin(b, [level(z, 0, .17, -.12, .12, 12, 2.3) for z in (.75, .85, 1.0, 1.2)], "red", {"Body": 1}, "hips")
    limb(b, BONES, ["UpperLeg.L", "LowerLeg.L"], [(0, .11), (1, .07)], "red", "leg", root="Body")
    return b
'''
        self.assertFalse([f for f in self.make(code)["fix"] if "goes through" in f])

    def test_only_what_is_not_seen_is_left_out(self):
        inner = CONE.replace("    return b", "    skin(b, [level(z, 0, r, -r, r, 12, 2) for z, r in ((.3, .05), (.5, .05))], 'blue', {'Body': 1}, 'inside')\n    return b").replace("ends=(False, False)", "ends=(True, True)")
        still = self.make(inner, still=True)
        self.assertEqual(still["unseen"], 0)      # without clips nobody knows what will be seen later
        s = self.make(inner + 'CLIPS = {"a": {"seconds": .5, "keys": {0: {"Head": (0, 0, 0)}}}}\n', style="lowpoly")
        self.assertEqual(s["unseen"], 44)
        whole = self.make(inner, style="lowpoly", fine=0)
        self.assertEqual((whole["was"], whole["joined"], sum(whole["triangles"].values())), (136, 0, 136))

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
        self.assertEqual(self.make(code, style="lowpoly")["lack"], ["lost"])
        try:
            there = godot()
        except Trouble:      # the rest of this test does not need it
            there = None
        if there:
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
        build = soft.build      # a file that appears while it builds
        def slow(*a, **k):
            done = build(*a, **k)
            (self.dir / "late.glb").write_bytes(b"mine")
            return done
        soft.build = slow
        self.addCleanup(setattr, soft, "build", build)
        with self.assertRaises(Trouble):
            server.call("soft", {"target": "piece.py", "save": "late.glb"})
        self.assertEqual((self.dir / "late.glb").read_bytes(), b"mine")


if __name__ == "__main__":
    unittest.main()
