#!/usr/bin/env python3
"""studio/sheet.py: a character sheet into outline.json and sheet.json.

    python3 studio/test_sheet.py      (build first: cargo build --release in native/sight and in native/soft)

The drawing of most tests is made here. The last ones compare with a sheet that lives outside the repo, and are skipped without it:
VOXEL_FORGE_SAMPLE=folder with lamina.png, and VOXEL_FORGE_SAMPLE_OUTLINE=outline0.json."""
import json, os, struct, subprocess, sys, tempfile, unittest, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import sheet
from soft.fit import Fit
from soft.person import Person

ROOM = Path(tempfile.mkdtemp(prefix="sheet-test-"))
SAMPLE = Path(os.environ.get("VOXEL_FORGE_SAMPLE") or Path.home() / "Proyectos/juegos/lowpoly-personajes/exploradora-lamina")
OUTLINE = Path(os.environ.get("VOXEL_FORGE_SAMPLE_OUTLINE") or Path.home() / ".hermes/cache/scratch/vf/minero/pp/outline0.json")
TALL, TOP = 600, 40      # pixels of each drawn figure, and where its head starts


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(path, w, h, ink):
    raw = b"".join(b"\0" + b"".join(b"\x30\x50\x60" if ink(x, y) else b"\xfd\xfd\xfd" for x in range(w)) for y in range(h))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def between(z, *points):
    """A line through (height, value) points, from high to low"""
    for (a, x), (b, y) in zip(points, points[1:]):
        if b <= z <= a:
            return x + (y - x) * (a - z) / (a - b)
    return None


def front(x, z, arms=True, wide=.0):
    """A person from the front, x and z in shares of the height. Legs apart, arms as an A; wide: a mark on its left shoulder"""
    head = .86 <= z <= 1 and abs(x) <= .06
    neck = .83 <= z < .86 and abs(x) <= .025
    trunk = .50 <= z < .83 and abs(x) <= between(z, (.83, .08), (.75, .08), (.64, .055), (.55, .095), (.50, .095))
    leg = z < .50 and abs(abs(x) - between(z, (.50, .05), (0, .09))) <= between(z, (.50, .042), (.30, .025), (.22, .032), (0, .018))
    arm = arms and .42 <= z <= .80 and abs(abs(x) - (.075 + (.80 - z) * .35)) <= between(z, (.80, .025), (.54, .012), (.46, .022), (.42, .012))
    mark = wide and .80 <= z <= .82 and .08 <= x <= .08 + wide
    return head or neck or trunk or leg or arm or mark


def side(x, z):
    """From the side, looking to the right of the picture"""
    if z >= .86: return -.06 <= x <= .06
    if z >= .83: return -.025 <= x <= .022
    if z >= .50: return -.05 <= x <= .06
    if z >= .04: return -.035 <= x - between(z, (.50, 0), (0, -.02)) <= .035
    return -.05 <= x <= .09


def drawing(name, views=("front", "side", "back"), scale=(1, 1, 1), turned=False, label=False, **how):
    w, h = 400 * len(views), TOP + TALL + 60

    def ink(px, py):
        i = px // 400
        tall = TALL * scale[i]
        x, z = (px - 400 * i - 200) / tall, (TOP + TALL - py) / tall
        if label and TOP + TALL + 30 <= py < TOP + TALL + 40 and 150 <= px % 400 < 250: return True      # a name under the figure
        if not 0 <= z <= 1: return False
        v = views[i]
        if v == "side": return side(-x if turned else x, z)
        return front(-x if v == "back" else x, z, **how)

    return png(ROOM / name, w, h, ink)


class Drawn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = drawing("person.png", label=True)
        cls.s = sheet.read(cls.image)

    def test_figures(self):
        self.assertEqual(list(self.s.views), ["front", "side", "back"])
        for f in self.s.views.values():      # the name under each one is left out
            self.assertAlmostEqual(f["box"][3] - f["box"][2], TALL, delta=2)
        self.assertEqual({len(r) for r in self.s.outline.values()}, {201})
        self.assertEqual(self.s.warn, [])

    def test_measures(self):
        t, J = self.s.sheet, self.s.sheet["joints"]
        self.assertAlmostEqual(self.s.crotch, .50, delta=.01)
        at = lambda name, z: min(t[name], key=lambda r: abs(r[0] - z))
        self.assertAlmostEqual(at("trunk", .64)[1], .055, delta=.006)
        self.assertAlmostEqual(at("trunk", .64)[3], .06, delta=.004)
        z, inner, outer = at("leg", .30)[:3]
        self.assertAlmostEqual((inner + outer) / 2, between(z, (.50, .05), (0, .09)), delta=.006)
        self.assertAlmostEqual((outer - inner) / 2, between(z, (.50, .042), (.30, .025), (.22, .032), (0, .018)), delta=.006)
        self.assertAlmostEqual(J["wrist"][0], .075 + (.80 - J["wrist"][2]) * .35, delta=.01)
        self.assertAlmostEqual(J["wrist"][2], .54, delta=.03)
        self.assertGreater(J["wrist"][0], J["elbow"][0])
        self.assertGreater(J["elbow"][0], J["shoulder"][0])

    def test_left_of_the_person(self):
        """A mark on its left shoulder is at +x in front and in back"""
        o = sheet.read(drawing("mark.png", wide=.07)).outline
        for v in ("front", "back"):
            q = o[v][round(200 * (1 - .81))]
            self.assertGreater(q[-1][1], -q[0][0] + .03, v)

    def test_side_that_looks_left(self):
        s = sheet.read(drawing("turned.png", turned=True))
        self.assertTrue(any("turned" in n for n in s.notes))
        for a, b in zip(s.outline["side"][20:190], self.s.outline["side"][20:190]):
            for p, q in zip(a, b):
                self.assertAlmostEqual(p[0], q[0], delta=.006)

    def test_views_and_warnings(self):
        s = sheet.read(drawing("order.png", views=("back", "front", "side"), scale=(1, .95, 1)), ("back", "front", "side"))
        self.assertTrue(any("height" in w for w in s.warn))
        self.assertIn("front", s.outline)
        with self.assertRaisesRegex(sheet.Trouble, "2 figures found.*--views"):
            sheet.read(drawing("two.png", views=("front", "side")))

    def test_arms_that_cannot_be_read(self):
        s = sheet.read(drawing("noarms.png", arms=False))
        self.assertTrue(any("arms could not be read" in w for w in s.warn))
        self.assertEqual(set(s.sheet["joints"]), {"shoulder", "elbow", "wrist", "knee", "ankle"})
        Person(sheet=s.sheet)

    def test_straight(self):
        s = sheet.read(self.image, straight=True)
        mids = [(a + b) / 2 for _, a, b, _, _ in s.sheet["leg"] if s.crotch - .02 > _]
        self.assertLess(max(mids) - min(mids), .006)
        bent = [(a + b) / 2 for z, a, b, _, _ in self.s.sheet["leg"] if z < self.s.crotch - .02]
        self.assertGreater(max(bent) - min(bent), .015)
        for z in (.30, .15, .02):      # the outline too
            right = s.outline["front"][round(200 * (1 - z))][-1]
            self.assertAlmostEqual((right[0] + right[1]) / 2, mids[0], delta=.008)

    def test_command_and_body(self):
        """From the command line to a body that builds"""
        out = ROOM / "out"
        r = subprocess.run([sys.executable, str(HERE / "sheet.py"), str(self.image), "--out", str(out), "--rows", "100"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("3 figures found", r.stdout)
        outline, measures = (json.loads((out / n).read_text()) for n in ("outline.json", "sheet.json"))
        self.assertEqual(len(outline["front"]), 101)
        P = Person(sheet=measures)
        Fit(outline, P)
        (out / "piece.py").write_text(PIECE)
        r = subprocess.run([sys.executable, str(HERE / "soft.py"), str(out / "piece.py"), "--still", "--out", str(out / "p.png")], capture_output=True, text=True)
        self.assertTrue((out / "p.png").is_file(), r.stdout + r.stderr)
        r = subprocess.run([sys.executable, str(HERE / "sheet.py"), str(ROOM / "none.png"), "--out", str(out)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)


PIECE = """from soft.person import *
from soft.shape import *
from soft.fit import Fit
import json, pathlib
HERE = pathlib.Path(__file__).parent
P = Person(tall=1.7, heads=7.2, legs=.51, sheet=json.loads((HERE / "sheet.json").read_text()))
FIT = Fit(json.loads((HERE / "outline.json").read_text()), P)
BONES, HALF, HEAD = P.BONES, P.HALF, P.HEAD
STYLE = "lowpoly"
PAINT = {"skin": "#e3ab86"}


def build():
    b = Body(); m = P.mesh("skin"); m.into(b)
    return FIT.learn([b])(b)
"""


@unittest.skipUnless((SAMPLE / "lamina.png").is_file() and OUTLINE.is_file(), "the sample sheet is not here")
class Sample(unittest.TestCase):
    def test_same_outline_as_before(self):
        """outline0.json was made by a throwaway script that had x of front and back the other way round (to the right of the person): mirror to compare"""
        s, old = sheet.read(SAMPLE / "lamina.png"), json.loads(OUTLINE.read_text())
        self.assertEqual(s.warn, [])
        for view, rows in s.outline.items():
            if view != "side":
                rows = sheet.mirror(rows)
            good = sum(abs(p[i] - q[i]) <= .006 for a, b in zip(rows, old[view]) if len(a) == len(b) for p, q in zip(a, b) for i in (0, 1))
            every = 2 * sum(len(b) for b in old[view])
            print(f"\n  {view}: {good} of {every} stretch ends within 0.006 ({100 * good / every:.1f} %)", end="")
            self.assertGreaterEqual(good / every, .95, view)


if __name__ == "__main__":
    unittest.main()
