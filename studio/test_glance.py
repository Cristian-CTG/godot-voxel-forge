#!/usr/bin/env python3
"""Checks how any .glb is seen without Godot. Needs native/glance built; with Godot, also that both put each corner in the same place:   python3 studio/test_glance.py"""
import base64, json, math, os, random, shutil, struct, subprocess, sys, tempfile, time, unittest, zlib
from array import array
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(HERE))
import cameras, glance, studio

EXE = KIT / "native/glance/target/release" / ("glance.exe" if os.name == "nt" else "glance")
GODOT = shutil.which(os.environ.get("GODOT") or "godot") or shutil.which("godot4")
CALM = ["sh", "-c", "ulimit -v 4194304; exec \"$@\"", "sh"] if sys.platform.startswith("linux") else []      # what a file of others may take: 4 GB, and no more
JPG = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAMCAgMCAgMDAwMEAwMEBQgFBQQEBQoHBwYIDAoMDAsKCwsNDhIQDQ4RDgsLEBYQERMUFRUVDA8XGBYUGBIUFRT/2wBDAQMEBAUEBQkFBQkUDQsNFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBT/wgARCAAQABADASIAAhEBAxEB/8QAFAABAAAAAAAAAAAAAAAAAAAAAP/EABQBAQAAAAAAAAAAAAAAAAAAAAf/2gAMAwEAAhADEAAAAQRSH//EABQQAQAAAAAAAAAAAAAAAAAAACD/2gAIAQEAAQUCH//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQMBAT8Bf//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQIBAT8Bf//EABQQAQAAAAAAAAAAAAAAAAAAACD/2gAIAQEABj8CH//EABQQAQAAAAAAAAAAAAAAAAAAACD/2gAIAQEAAT8hH//aAAwDAQACAAMAAAAQD//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQMBAT8Qf//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQIBAT8Qf//EABQQAQAAAAAAAAAAAAAAAAAAACD/2gAIAQEAAT8QH//Z"      # 16 x 16 of (30, 160, 220), progressive
CORNERS = """extends SceneTree
## The corners of each triangle of a .glb in a moment of a clip, as Godot has them: file, clip, seconds, where to write
func _init() -> void: _go.call_deferred()
func _go() -> void:
	var a := OS.get_cmdline_user_args()
	var d := GLTFDocument.new()
	var st := GLTFState.new()
	if d.append_from_file(a[0], st) != OK: return quit(1)
	var n: Node = d.generate_scene(st)
	root.add_child(n)
	await process_frame
	for p: AnimationPlayer in n.find_children("*", "AnimationPlayer", true, false):
		p.play(a[1])
		p.speed_scale = 0.0
		p.seek(float(a[2]), true)
	await process_frame
	var out := PackedFloat32Array()
	for o: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false):
		var to := []
		var sk: Skeleton3D = o.get_node_or_null(o.skeleton) if o.skin else null
		if sk: for i in o.skin.get_bind_count():
			var b := o.skin.get_bind_bone(i)
			if b < 0: b = sk.find_bone(o.skin.get_bind_name(i))
			to.append(sk.global_transform * sk.get_bone_global_pose(b) * o.skin.get_bind_pose(i))
		for s in o.mesh.get_surface_count():
			var ar := o.mesh.surface_get_arrays(s)
			var v: PackedVector3Array = ar[Mesh.ARRAY_VERTEX]
			var k: int = ar[Mesh.ARRAY_BONES].size() / v.size() if sk and ar[Mesh.ARRAY_BONES] else 0
			for i: int in ar[Mesh.ARRAY_INDEX]:
				var p := Vector3.ZERO
				if k == 0: p = o.global_transform * v[i]
				for j in k: p += to[ar[Mesh.ARRAY_BONES][i * k + j]] * v[i] * ar[Mesh.ARRAY_WEIGHTS][i * k + j]
				out.append_array([p.x, p.y, p.z])
	FileAccess.open(a[3], FileAccess.WRITE).store_buffer(out.to_byte_array())
	quit()
"""


def png(wide, high, rows, kind=6):
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, kind, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(r) for r in rows))) + chunk(b"IEND", b"")


def box(c=(0, .5, 0), s=(1, 1, 1)):
    """Triangles that look outwards"""
    out = []
    for ax in range(3):
        for side in (-1, 1):
            u, v = (ax + 1) % 3, (ax + 2) % 3
            q = []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = [0, 0, 0]
                p[ax], p[u], p[v] = c[ax] + side * s[ax] / 2, c[u] + a * s[u] / 2, c[v] + b * s[v] / 2
                q.append(tuple(p))
            q = q if side > 0 else q[::-1]
            out += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    return out


def ball(r=.5, c=(0, .5, 0), n=16, rows=(0, 1)):
    """rows: from which part of its height to which, from above: a piece of it is open"""
    at = lambda i, j: tuple(c[k] + r * v for k, v in enumerate((math.sin(math.pi * j / n) * math.cos(math.tau * (i % n) / n), math.cos(math.pi * j / n), -math.sin(math.pi * j / n) * math.sin(math.tau * (i % n) / n)) if 0 < j < n else (0, 1 if j == 0 else -1, 0)))
    out = []
    for j in range(round(rows[0] * n), round(rows[1] * n)):
        for i in range(n):
            a, b, d, e = at(i, j), at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)
            out += [t for t in ((a, b, d), (a, d, e)) if len(set(t)) == 3]
    return out


def flip(l):
    return [(a, c, b) for a, b, c in l]


class Maker:
    """A .glb written number by number, to put in it whatever a file of others can have"""
    def __init__(self):
        self.bin, self.j = b"", {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": []}

    def view(self, data, **more):
        self.bin += b"\0" * (-len(self.bin) % 4)
        self.j["bufferViews"].append({"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data), **more})
        self.bin += data
        return len(self.j["bufferViews"]) - 1

    def add(self, rows, code="f", **more):
        rows = [r if isinstance(r, (tuple, list)) else (r,) for r in rows]
        kind = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}[len(rows[0])]
        self.j["accessors"].append({"bufferView": self.view(struct.pack(f"<{len(rows) * len(rows[0])}{code}", *(v for r in rows for v in r))), "componentType": {"f": 5126, "H": 5123, "I": 5125, "B": 5121, "h": 5122, "b": 5120}[code], "count": len(rows), "type": kind, **more})
        return len(self.j["accessors"]) - 1

    def look(self, colour=(.8, .8, .8, 1), **more):
        self.j["materials"].append({"pbrMetallicRoughness": {"baseColorFactor": colour}, **more})
        return len(self.j["materials"]) - 1

    def prim(self, tris, look=None, **with_):
        p = {"attributes": {"POSITION": self.add([c for t in tris for c in t]), **{k: v for k, v in with_.items() if k.isupper() or k[-1].isdigit()}}, **{k: v for k, v in with_.items() if not (k.isupper() or k[-1].isdigit())}}
        return {**p, "material": look} if look is not None else p

    def node(self, prims, name="thing", top=True, mesh={}, **more):
        if prims:
            self.j["meshes"].append({"primitives": prims if isinstance(prims, list) else [prims], **mesh})
            more["mesh"] = len(self.j["meshes"]) - 1
        self.j["nodes"].append({"name": name, **more})
        i = len(self.j["nodes"]) - 1
        if top:
            self.j["scenes"][0]["nodes"].append(i)
        return i

    def clip(self, name, node, path, times, keys, how="LINEAR"):
        self.j.setdefault("animations", []).append({"name": name, "samplers": [{"input": self.add(times), "output": self.add(keys), "interpolation": how}], "channels": [{"sampler": 0, "target": {"node": node, "path": path}}]})

    def bytes(self):
        j = {k: v for k, v in self.j.items() if v != []}
        text = json.dumps({**j, "buffers": [{"byteLength": len(self.bin)}]} if self.bin and "buffers" not in j else j).encode()
        text += b" " * (-len(text) % 4)
        data = self.bin + b"\0" * (-len(self.bin) % 4)
        return b"glTF" + struct.pack("<III4s", 2, 28 + len(text) + len(data), len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data


def simple(tris, name="thing", **more):
    m = Maker()
    m.node(m.prim(tris, m.look(**more)), name)
    return m


@unittest.skipUnless(EXE.is_file(), "needs native/glance built")
class Glance(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="glance-test-"))
        self.addCleanup(shutil.rmtree, self.dir)

    def check(self, m, fails=False):
        """What it says of a piece, and that it never breaks"""
        p = self.dir / "piece.glb"
        p.write_bytes(m.bytes() if isinstance(m, Maker) else m)
        r = subprocess.run([*CALM, str(EXE), "check", str(p)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1 if fails else 0, r.stderr[-600:])
        self.assertNotIn("panicked", r.stderr)
        return r.stderr if fails else json.loads(r.stdout)

    def faults(self, m):
        d = self.check(m)
        return sorted([f["kind"] for f in d["fix"]] + ["more"] * len(d["more"])), d

    def ask(self, m, **what):
        """An answer, and the first photo as a function of x, y"""
        p = self.dir / f"ask{time.time_ns()}.glb"
        p.write_bytes(m.bytes())
        s = glance.Glance(p)
        try:
            got = s.ask({"op": "shots", "size": [100, 100], "into": str(self.dir / "p"), "cams": [cameras.save((cameras.looking(0, 0), 50.0, 0.0, 0.0, 0.0), (100, 100))], "how": "albedo", **what})
        finally:
            s.end()
        self.assertTrue(got["ok"], got)
        if what.get("op"):
            return got
        d = (self.dir / "p0.png").read_bytes()
        at, raw = 8, b""
        while at < len(d):
            n, kind = struct.unpack(">I4s", d[at:at + 8])
            raw += d[at + 8:at + 8 + n] if kind == b"IDAT" else b""
            at += 12 + n
        raw = zlib.decompress(raw)
        return lambda x, y: tuple(raw[y * 401 + 1 + x * 4:y * 401 + 5 + x * 4])

    def corners(self, m, clip="", t=0):
        self.ask(m, op="corners", into=str(self.dir / "c.bin"), time=t, **({"clip": clip} if clip else {}))
        v = array("f", (self.dir / "c.bin").read_bytes())
        return [tuple(v[i:i + 3]) for i in range(0, len(v), 3)]

    def near(self, a, b, much=1e-4):
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, delta=much, msg=f"{a} {b}")

    # ------------------------------------------------------------ what is wrong, and what is not
    def test_planted_faults_are_found_in_their_place(self):
        d = ball()
        small = simple(box())
        red = small.look((1, 0, 0, 1))
        small.node(small.prim(box((.1, .5, .35), (.4, .4, .3)), red), "badge")
        kinds, got = self.faults(small)
        self.assertEqual(kinds, ["flicker"])
        self.assertIn("1600 cm2", got["fix"][0]["text"])
        self.assertEqual(([round(v) for v in got["fix"][0]["n"]], sorted(got["fix"][0]["who"])), ([0, 0, 1], ["badge", "thing"]))
        self.near(got["fix"][0]["at"], (.1, .5, .5), .21)
        for name, tris in (("box", flip(box())), ("ball", flip(d)), ("cup", flip(ball(rows=(.15, 1)))), ("plate", flip(box((0, .01, 0), (1, .02, 1))))):      # all of it inside out, closed or open
            with self.subTest(name):
                kinds, got = self.faults(simple(tris))
                self.assertEqual(kinds, ["inside"])
                self.assertIn("look inwards", got["fix"][0]["text"])
        for many in (1, 7):
            with self.subTest(many):
                kinds, got = self.faults(simple(d[:200] + flip(d[200:200 + many]) + d[200 + many:]))
                self.assertEqual(kinds, ["inside"])
                self.assertIn(f"{many} triangle{'s' if many > 1 else ''} of 'thing' look", got["fix"][0]["text"])
        kinds, got = self.faults(simple(box() + box()[2:4]))
        self.assertEqual(kinds, ["twice"])
        self.assertIn("2 triangles are repeated", got["fix"][0]["text"])
        kinds, got = self.faults(simple(box() + [((0, 1, 0), (0, 1, 0), (.2, 1, 0)), ((0, 1, 0), (.1, 1, 0), (.2, 1, 0))]))
        self.assertEqual(kinds, [])
        self.assertIn("2 triangles have no area", got["notes"][0])
        self.assertIn("its lowest point is at 12.0 cm from the ground", self.check(simple(box((0, .62, 0))))["notes"])

    def test_good_pieces_are_clean(self):
        stack = simple(box((0, .25, 0), (1, .5, 1)), doubleSided=True)      # one over another: what is between them nobody sees
        other = stack.look((1, .3, 0, 1), doubleSided=True)
        stack.node(stack.prim(box((0, .75, 0), (.8, .5, .8)), other), "upper")
        ink = simple(ball())      # its line: the same shape turned around, a little larger
        ink.node(ink.prim(flip(ball(.504)), ink.look((0, 0, 0, 1))), "line")
        ink.j["nodes"][1]["translation"] = [0, .004, 0]
        ink.j["nodes"][0]["translation"] = [0, .004, 0]
        bottle = simple(ball() + flip(ball(.4)))      # hollow
        sheet = simple([((-1, 0, 1), (1, 0, 1), (1, 0, -1)), ((-1, 0, 1), (1, 0, -1), (-1, 0, -1))])
        sheet.node(sheet.prim(box(s=(1.9, 1, 1.9)), sheet.look((1, 0, 0, 1))), "house")      # the ground under something
        mirrored = simple(box((1, .5, 0)))
        mirrored.j["nodes"][0]["scale"] = [-1, 1, 1]      # its corners go around the other way, and who draws it knows
        twin = simple(box())      # the same look in the same plane does not flicker
        twin.node(twin.prim(box((.1, .5, .35), (.4, .4, .3)), 0), "badge")
        gap = simple(box())
        gap.node(gap.prim(box((.1, .5, .355), (.4, .4, .3)), gap.look((1, 0, 0, 1))), "badge")      # 5 mm
        for name, m in {"box": simple(box()), "ball": simple(ball()), "cup": simple(ball(rows=(.4, 1))), "stack": stack, "ink": ink, "bottle": bottle, "sheet": sheet, "mirrored": mirrored, "twin": twin, "gap": gap}.items():
            with self.subTest(name):
                kinds, d = self.faults(m)
                self.assertEqual((kinds, d["notes"]), ([], []))

    def test_what_looks_inwards_around_something_is_only_a_note(self):
        m = simple(flip(ball(2, (0, 2, 0))), "sky")
        for x in (-.9, .9):
            m.node(m.prim(box((x, 1.5, 0), (.5, 2.4, .5)), 0), "tower")
        kinds, d = self.faults(m)
        self.assertEqual(kinds, [])
        self.assertIn("the faces of 'sky' look inwards", d["notes"][0])

    def test_a_clip_that_jumps_or_sinks(self):
        turn = lambda d: (0, 0, math.sin(math.radians(d) / 2), math.cos(math.radians(d) / 2))
        for name, keys, bad in (("walk", (0, 30, 0), False), ("walk", (0, 30, 25), True), ("Arm_Cycle", (0, 30, 25), True), ("punch", (0, 30, 25), False), ("walk_to_idle", (0, 30, 25), False), ("idle", (0, 360, 720), False)):
            with self.subTest((name, keys)):
                m = simple(box((0, 1, 0)))
                m.clip(name, 0, "rotation", [0, .5, 1], [turn(k) for k in keys])
                d = self.check(m)
                self.assertEqual(len(d["more"]), int(bad), d)
                if bad:
                    self.assertRegex(d["more"][0], f"1 clip should repeat, .*'{name}' 3\\d\\.\\d cm")      # 1.6 m from its axis, 25 degrees, without what it goes ahead
        m = simple(box())
        m.clip("walk", 0, "translation", [0, 1], [(0, 0, 0), (0, 0, 3)])      # it goes ahead: that is no jump
        self.assertEqual(self.check(m)["more"], [])
        m = simple(box())
        m.clip("sit", 0, "translation", [0, .5, 1], [(0, 0, 0), (0, -.2, 0), (0, 0, 0)])
        m.clip("swim", 0, "translation", [0, .5, 1], [(0, 0, 0), (0, -.9, 0), (0, 0, 0)])
        self.assertRegex(" ".join(self.check(m)["notes"]), r"under the ground in 1 clip: 'sit' (20\.0|18\.7) cm")
        s = self.ask(m, op="film", clip="sit", out=str(self.dir / "f.png"))
        self.assertTrue(s["motion"]["sinks"])
        self.assertFalse(self.ask(m, op="film", clip="swim", out=str(self.dir / "f.png"))["motion"]["sinks"])

    # ------------------------------------------------------------ everything that a file can have
    def test_colours_and_which_faces_are_seen(self):
        quad = [((-1, -1, 0), (1, -1, 0), (1, 1, 0)), ((-1, -1, 0), (1, 1, 0), (-1, 1, 0))]
        uv = [(0, 1), (1, 1), (1, 0), (0, 1), (1, 0), (0, 0)]
        half = png(2, 1, [[255, 0, 0, 255, 0, 0, 255, 0]])      # red, and blue that is clear
        def dressed(data, mime="image/png", **more):
            m = Maker()
            m.j["images"], m.j["textures"], m.j["samplers"] = [{"bufferView": m.view(data), "mimeType": mime}], [{"source": 0, "sampler": 0}], [{"magFilter": 9728, "minFilter": 9728}]
            m.j["materials"].append({"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}, **more})
            m.node(m.prim(quad, 0, TEXCOORD_0=m.add(uv)))
            return m
        solid = self.ask(dressed(half))
        self.assertEqual((solid(25, 50), solid(75, 50)), ((255, 0, 0, 255), (0, 0, 255, 255)))
        cut = self.ask(dressed(half, alphaMode="MASK"))
        self.assertEqual((cut(25, 50), cut(75, 50)[3]), ((255, 0, 0, 255), 0))
        for c, v in zip(self.ask(dressed(base64.b64decode(JPG), "image/jpeg"))(40, 60), (30, 160, 220, 255)):
            self.assertLess(abs(c - v), 4)
        grey = self.ask(dressed(png(2, 1, [[200, 40]], 0)))
        self.assertEqual((grey(25, 50)[:3], grey(75, 50)[:3]), ((200,) * 3, (40,) * 3))
        moved = dressed(half)
        moved.j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["extensions"] = {"KHR_texture_transform": {"offset": [.5, 0]}}
        self.assertEqual(self.ask(moved)(25, 50), (0, 0, 255, 255))
        beside = dressed(half)      # its picture in another file, but next to it
        beside.j["images"] = [{"uri": "draw%20ing.png"}]
        (self.dir / "draw ing.png").write_bytes(half)
        self.assertEqual(self.ask(beside)(25, 50), (255, 0, 0, 255))
        beside.j["images"] = [{"uri": "../" + self.dir.name + "/../out.png"}]
        self.assertIn("not in the folder of this one", self.check(beside)["more"][0])
        beside.j["images"] = [{"uri": "data:image/png;base64," + base64.b64encode(half).decode()}]
        self.assertEqual(self.ask(beside)(25, 50), (255, 0, 0, 255))
        m = Maker()
        m.node(m.prim(quad, COLOR_0=m.add([(255, 0, 0, 255)] * 6, "B", normalized=True)))
        self.assertEqual(self.ask(m)(50, 50), (255, 0, 0, 255))
        away = lambda **a: self.ask(simple(flip(quad), colour=(0, 1, 0, 1), **a))(50, 50)
        self.assertEqual((away()[3], away(doubleSided=True)), (0, (0, 255, 0, 255)))
        dark = {"light": {"to": [0, 0, 1], "sun": [0, 0, 0], "ambient": [0, 0, 0]}, "how": None}
        self.assertEqual(self.ask(simple(quad), **dark)(50, 50), (0, 0, 0, 255))
        self.assertEqual(self.ask(simple(quad, emissiveFactor=[1, 0, 0]), **dark)(50, 50), (255, 0, 0, 255))
        self.assertEqual(self.ask(simple(quad, colour=(1, 1, 0, 1), extensions={"KHR_materials_unlit": {}}), **dark)(50, 50), (255, 255, 0, 255))
        ink = simple(quad, colour=(1, 1, 1, 1), extras={"toon": [.5, .5, .6]})      # a drawing without a sun is in its shade, as in Godot
        for c, v in zip(self.ask(ink)(50, 50), (188, 188, 203, 255)):
            self.assertLess(abs(c - v), 2)
        glass = simple(quad, colour=(0, 0, 1, .5), alphaMode="BLEND")      # what is behind is seen through it
        glass.node(glass.prim([tuple((x, y, -1) for x, y, _ in t) for t in quad], glass.look((1, 0, 0, 1), extensions={"KHR_materials_unlit": {}})), "behind")
        glass.j["materials"][0]["extensions"] = {"KHR_materials_unlit": {}}
        r, _, b, a = self.ask(glass, how=None)(50, 50)
        self.assertTrue(150 < r < 220 and 150 < b < 220 and a == 255, (r, b, a))
        cam = {**cameras.save((cameras.looking(0, 0), 50.0, 0.0, 0.0, 0.0), (100, 100)), "flat": False, "fov": 90, "at": [0, .5, 0], "right": [1, 0, 0], "up": [0, 1, 0], "back": [0, 0, 1]}
        floor = simple([((-9, 0, 9), (9, 0, 9), (9, 0, -9)), ((-9, 0, 9), (9, 0, -9), (-9, 0, -9))], colour=(0, 1, 0, 1))      # goes under the camera and behind it
        seen = self.ask(floor, cams=[cam])
        self.assertEqual((seen(50, 95), seen(50, 60), seen(50, 40)[3]), ((0, 255, 0, 255), (0, 255, 0, 255), 0))

    def test_every_way_to_write_numbers(self):
        want = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        m = Maker()      # two columns in turns, whole numbers between -1 and 1, and a node that puts them in place
        v = m.view(b"".join(struct.pack("<4h4h", *(round(c * 32767) for c in p), 0, 0, 0, 32767, 0) for p in want), byteStride=16)
        m.j["accessors"] += [{"bufferView": v, "byteOffset": o, "componentType": 5122, "normalized": True, "count": 3, "type": "VEC3"} for o in (0, 8)]
        m.j["extensionsRequired"] = ["KHR_mesh_quantization"]
        m.node({"attributes": {"POSITION": 0, "NORMAL": 1}}, scale=[2, 2, 2], translation=[1, 0, 0])
        for a, b in zip(self.corners(m), want):
            self.near(a, [b[0] * 2 + 1, b[1] * 2, b[2] * 2])
        m = Maker()
        p = m.add([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (0, 2, 0)])
        m.node([{"attributes": {"POSITION": p}, "mode": 5, "indices": m.add([0, 1, 2, 3], "B")}, {"attributes": {"POSITION": p}, "mode": 6, "indices": m.add([0, 1, 3, 2], "I")}, {"attributes": {"POSITION": p}, "mode": 1}])
        c = self.corners(m)
        self.assertEqual(c, [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 1, 0), (1, 0, 0), (1, 1, 0), (0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 0, 0), (1, 1, 0), (0, 1, 0)])
        self.assertIn("1 group of lines or points", self.check(m)["notes"][0])
        m = Maker()      # without numbers of its own, except one that changes
        m.j["accessors"].append({"componentType": 5126, "count": 3, "type": "VEC3", "sparse": {"count": 2, "indices": {"bufferView": m.view(struct.pack("<2H", 1, 2)), "componentType": 5123}, "values": {"bufferView": m.view(struct.pack("<6f", 1, 0, 0, 0, 1, 0))}}})
        m.node({"attributes": {"POSITION": 0}}, top=False)
        m.j["nodes"].append({"name": "up", "children": [0], "matrix": [0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0, 0, 5, 0, 1]})
        m.j["scenes"][0]["nodes"] = [1]
        for a, b in zip(self.corners(m), [(0, 5, 0), (0, 6, 0), (-1, 5, 0)]):
            self.near(a, b)

    def test_moments_of_a_clip(self):
        one = [((0, 0, 0), (1, 0, 0), (0, 1, 0))]
        for how, keys, t, want in (("LINEAR", [(0, 0, 0), (4, 0, 0)], .5, 1), ("STEP", [(0, 0, 0), (4, 0, 0)], 1.9, 0), ("LINEAR", [(0, 0, 0), (4, 0, 0)], 9, 4),
                                   ("CUBICSPLINE", [(0, 0, 0), (0, 0, 0), (1, 0, 0), (0, 0, 0), (4, 0, 0), (0, 0, 0)], .5, .25 * .75 ** 2 * 2 + 4 * (3 * .25 ** 2 - 2 * .25 ** 3))):
            with self.subTest((how, t)):
                m = simple(one)
                m.clip("go", 0, "translation", [0, 2], keys, how)
                self.near(self.corners(m, "go", t)[0], (want, 0, 0))
        m = simple(one)      # shape keys, at rest and moved
        m.j["meshes"][0]["primitives"][0]["targets"] = [{"POSITION": m.add([(0, 0, 1)] * 3)}, {"POSITION": m.add([(0, 2, 0)] * 3)}]
        m.j["meshes"][0].update(weights=[.5, 0], extras={"targetNames": ["ahead", "up"]})
        m.clip("say", 0, "weights", [0, 1], [0, 0, 0, 1])
        self.near(self.corners(m)[0], (0, 0, .5))
        self.near(self.corners(m, "say", .5)[0], (0, 1, 0))
        self.assertEqual(self.check(m)["shapes"], ["ahead", "up"])
        m = simple(one)      # two bones: each corner goes with its own, and the node of the mesh does not count
        m.j["meshes"][0]["primitives"][0]["attributes"].update(JOINTS_0=m.add([(0, 1, 0, 0)] * 3, "B"), WEIGHTS_0=m.add([(1, 0, 0, 0), (0, 1, 0, 0), (1, 1, 0, 0)]))      # the last one does not add up to 1
        m.j["nodes"][0].update(skin=0, translation=[9, 9, 9])
        a = m.node(None, "a", translation=[0, 1, 0], children=[2])
        b = m.node(None, "b", top=False, translation=[1, 0, 0])
        m.j["skins"] = [{"joints": [a, b], "inverseBindMatrices": m.add([(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, -1, 0, 1), (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -1, -1, 0, 1)])}]
        m.clip("bend", b, "rotation", [0, 1], [(0, 0, 0, 1), (0, 0, math.sqrt(.5), math.sqrt(.5))])
        self.assertEqual(self.corners(m), list(one[0]))
        got = self.corners(m, "bend", 1)
        self.near(got[1], (2, 1, 0))
        self.near(got[2], (.5, .5, 0))      # half with each one
        self.near(got[0], (0, 0, 0))

    def test_what_is_not_read_is_called_by_its_name(self):
        m = simple(box())
        m.j["extensionsRequired"] = ["KHR_draco_mesh_compression"]
        self.assertIn("compressed with Draco (KHR_draco_mesh_compression)", self.check(m, True))
        m = simple(box())      # not said at the top: seen where it is used
        del m.j["accessors"][0]["bufferView"]
        m.j["meshes"][0]["primitives"][0]["extensions"] = {"KHR_draco_mesh_compression": {"bufferView": 0, "attributes": {"POSITION": 0}}}
        self.assertIn("Draco", self.check(m, True))
        m = simple(box())
        m.j["bufferViews"][0]["extensions"] = {"EXT_meshopt_compression": {"buffer": 0}}
        m.j["bufferViews"][0]["buffer"] = 1
        m.j["buffers"] = [{"byteLength": len(m.bin)}, {"byteLength": len(m.bin), "extensions": {"EXT_meshopt_compression": {"fallback": True}}}]
        self.assertIn("meshopt", self.check(m, True))
        m = simple(box())
        m.j["textures"] = [{"extensions": {"KHR_texture_basisu": {"source": 0}}}]
        m.j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
        self.assertIn("its pictures are KTX2 (KHR_texture_basisu), which is not read here", self.check(m)["more"])      # the shape is seen all the same
        p = self.dir / "ktx.glb"
        p.write_bytes(m.bytes())
        s = glance.Glance(p)
        self.addCleanup(s.end)
        self.assertIn("cannot be compared", s.ask({"op": "shots", "cams": [], "size": [8, 8], "into": ""})["text"])      # but a number would speak of another thing
        m = simple(box())
        m.j["extensionsRequired"] = ["ACME_secret"]
        self.assertIn("ACME_secret", self.check(m, True))

    # ------------------------------------------------------------ files that are broken, or that want to do harm
    def test_hostile_files(self):
        def change(f, tris=None):
            m = simple(tris or box())
            m.j["images"], m.j["textures"] = [{"bufferView": m.view(png(1, 1, [[9, 9, 9, 255]]))}], [{"source": 0}]
            m.j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
            m.clip("a", 0, "translation", [0, 1], [(0, 0, 0), (0, 1, 0)])
            f(m.j, m)
            return m
        first = lambda k, **v: lambda j, m: j[k][0].update(v)
        def bomb(j, m):      # 400 KB that want to be 1600 MB
            big = png(60000, 9000, [[0] * 180000] * 3, 2)
            j["images"] = [{"bufferView": m.view(big)}]
        def crowd(j, m):
            j["nodes"] = [{"mesh": 0} for _ in range(300000)]
            j["scenes"] = [{"nodes": list(range(300000))}]
            i = m.add([0, 1, 2] * 4000, "H")
            j["meshes"][0]["primitives"][0]["indices"] = i
        cases = {
            "count": (first("accessors", count=4294967295), "512 MB"), "count, no numbers": (lambda j, m: j["accessors"].__setitem__(0, {"componentType": 5126, "count": 4000000000, "type": "VEC3"}), "512 MB"), "count past the end": (first("accessors", count=99), "shorter"),
            "the same list for ever": (lambda j, m: j["meshes"][0].update(primitives=j["meshes"][0]["primitives"] * 2000000) if False else j["meshes"][0].update(primitives=[{"attributes": {"POSITION": len(j["accessors"])}}] * 200) or j["accessors"].append({"componentType": 5126, "count": 1000000, "type": "VEC3"}), "512 MB"),
            "offset": (first("bufferViews", byteOffset=2 ** 52), "past the end"), "length": (first("bufferViews", byteLength=2 ** 52), "past the end"), "minus": (first("bufferViews", byteOffset=-4), "whole number"), "half": (first("accessors", byteOffset=.5), "whole number"), "stride": (first("bufferViews", byteStride=1), "byteStride"),
            "kind": (first("accessors", type="VEC9"), "VEC9"), "code": (first("accessors", componentType=7), "componentType"), "no buffer": (first("bufferViews", buffer=8), "does not exist"),
            "circle": (lambda j, m: j["nodes"].extend([{"children": [2]}, {"children": [1]}]), "in a circle"), "itself": (first("nodes", children=[0]), "in a circle"), "two parents": (lambda j, m: j["nodes"].extend([{"children": [0]}, {"children": [0]}]), "two places"), "child": (first("nodes", children=[77]), "does not exist"),
            "index": (lambda j, m: j["meshes"][0]["primitives"][0].update(indices=m.add([0, 1, 999], "H")), "corner 999"), "material": (lambda j, m: j["meshes"][0]["primitives"][0].update(material=9), "does not exist"), "mesh": (first("nodes", mesh=5), "does not exist"), "scene": (lambda j, m: j["scenes"][0].update(nodes=[9]), "does not exist"),
            "skin": (first("nodes", skin=0), "does not exist"), "not a number": (lambda j, m: setattr(m, "bin", struct.pack("<f", math.nan) + m.bin[4:]), "not a number"), "huge": (first("nodes", scale=[1e38, 1e38, 1e38]), "infinity"), "endless": (first("nodes", translation=[1e39, 0, 0]), "without end"),
            "crowd": (crowd, "16 million"), "nothing": (lambda j, m: j.update(nodes=[], scenes=[], animations=[]), "nothing to see"), "moments": (lambda j, m: j["animations"][0]["samplers"][0].update(input=m.add([1, 0])), "order"), "keys": (lambda j, m: j["animations"][0]["samplers"][0].update(output=m.add([(0, 0, 0)])), "2 moments and 1 keys"),
            "texts": (first("nodes", name=7, mesh="x"), "number"), "lists": (lambda j, m: j.update(nodes={"a": 1}), "list"), "buffer out": (lambda j, m: j.update(buffers=[{"uri": "/etc/passwd", "byteLength": 9}]), "another file")}
        for name, (f, said) in cases.items():
            with self.subTest(name):
                self.assertIn(said, self.check(change(f), True))
        for name, f, said in (("bomb", bomb, "up to 8192"), ("torn picture", lambda j, m: j["images"].__setitem__(0, {"bufferView": m.view(png(4, 4, [[1] * 16] * 4)[:-30])}), "cannot be read"), ("not a picture", lambda j, m: j["images"].__setitem__(0, {"bufferView": m.view(b"hello, what is this?")}), "neither a PNG nor a JPG")):
            with self.subTest(name):
                self.assertIn(said, self.check(change(f))["more"][0])
        # the same triangle a hundred thousand times, in two colours: comparing all with all would never end
        m = simple(box()[:1] * 60000)
        m.node(m.prim(box()[:1] * 60000, m.look((1, 0, 0, 1))), "other")
        t = time.time()
        self.assertIn("so many faces are in the same place", " ".join(self.check(m)["notes"]))
        self.assertLess(time.time() - t, 20)
        head = struct.pack("<I4s", 0, b"BIN\0")
        for text, said in ((b"[" * 5000, "too deep"), (b'{"nodes":', "JSON is wrong"), (b"\xff\xfe{}", "not text"), (b"{}", "nothing to see")):
            self.assertIn(said, self.check(b"glTF" + struct.pack("<III4s", 2, 28 + len(text), len(text), b"JSON") + text + head, True))
        for data, said in ((b"", "not a .glb"), (b"glTF", "cut"), (b"glTF" + struct.pack("<II", 1, 12), "glTF 1"), (b"hello" * 9, "not a .glb"), (b"glTF" + struct.pack("<III4s", 2, 24, 2 ** 32 - 1, b"JSON") + b"{}  ", "past the end")):
            self.assertIn(said, self.check(data, True))

    def rich(self):
        """A bit of everything in one file: skin, clip, shape key, picture"""
        m = simple(ball(n=8))
        n = m.j["accessors"][0]["count"]
        p = m.j["meshes"][0]["primitives"][0]
        p["attributes"].update(NORMAL=m.add([(0, 1, 0)] * n), TEXCOORD_0=m.add([(i % 7 / 7, i % 5 / 5) for i in range(n)]), COLOR_0=m.add([(250, 200, 99, 255)] * n, "B", normalized=True), JOINTS_0=m.add([(0, 1, 0, 0)] * n, "B"), WEIGHTS_0=m.add([(.5, .5, 0, 0)] * n))
        p["targets"] = [{"POSITION": m.add([(0, .1, 0)] * n)}]
        m.j["nodes"][0]["skin"] = 0
        a = m.node(None, "a", children=[2])
        m.node(None, "b", top=False, translation=[0, .5, 0])
        m.j["skins"] = [{"joints": [a, 2], "inverseBindMatrices": m.add([(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)] * 2)}]
        m.clip("walk", 2, "rotation", [0, .5, 1], [(0, 0, 0, 1), (0, .3, 0, .95), (0, 0, 0, 1)])
        r = random.Random(1)
        m.j["images"], m.j["textures"] = [{"bufferView": m.view(png(16, 16, [[r.randrange(256) for _ in range(64)] for _ in range(16)])), "mimeType": "image/png"}, {"bufferView": m.view(base64.b64decode(JPG)), "mimeType": "image/jpeg"}], [{"source": 0}, {"source": 1}]
        m.j["materials"][0].update(emissiveTexture={"index": 1}, emissiveFactor=[1, 1, 1])
        m.j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
        return m

    def test_broken_files_give_an_error_and_never_a_crash(self):
        whole = self.rich().bytes()
        self.assertEqual(self.check(whole)["more"], [])
        text = 20 + struct.unpack("<I", whole[12:16])[0]
        r = random.Random(7)
        p, out = self.dir / "broken.glb", {0: 0, 1: 0}
        # both with a photo: what is read without an error also has to be drawn
        both = "".join(json.dumps({"out": str(self.dir / "b.png"), **a}) + "\n" for a in ({"op": "show", "views": [["a", 30, 20]]}, {"op": "film", "clip": "walk", "times": [.3]}))
        def one(data, cut=False):
            p.write_bytes(data)
            q = subprocess.run([*CALM, str(EXE), "serve", str(p)], input=both, capture_output=True, text=True, errors="replace", timeout=60)
            self.assertIn(q.returncode, (1,) if cut else (0, 1), q.stderr[-500:])
            self.assertNotIn("thread 'main'", q.stderr)
            self.assertNotIn("src/", q.stderr.replace("registry/src/", ""))      # a stop inside of a reader of pictures is caught; one of ours is a fault
            if q.returncode:
                self.assertRegex(q.stderr, "glance: .{8,}")
            else:
                for line in q.stdout.splitlines():
                    json.loads(line)
            out[q.returncode] += 1
        for i in range(200):
            one(whole[:r.randrange(len(whole))], True)
        for i in range(500):      # half of them in its text, where everything is said
            b = bytearray(whole)
            for _ in range(r.choice((1, 1, 2, 8))):
                b[r.randrange(text) if i % 2 else r.randrange(len(b))] = r.randrange(256)
            one(bytes(b))
        for i in range(300):      # numbers changed by others, with the text still right
            j = json.loads(whole[20:text])
            for _ in range(r.choice((1, 2))):
                at, keys = j, []
                while isinstance(at, (dict, list)) and at:
                    k = r.choice(list(at) if isinstance(at, dict) else range(len(at)))
                    keys.append((at, k))
                    at = at[k]
                at, k = keys[-1]
                at[k] = r.choice((-1, 0, 1, 3, 7, 255, 65536, 2 ** 31, 2 ** 53, 1e300, .5, "x", None, [], {}, True, 5125, 5121, "SCALAR", "MAT4"))
            m = Maker()
            m.j, m.bin = {**j, "buffers": j.get("buffers", [{"byteLength": 1}])}, whole[text + 8:]
            one(m.bytes())
        self.assertGreater(out[0], 50, out)      # some of them still say something
        self.assertGreater(out[1], 400, out)

    # ------------------------------------------------------------ from the studio
    def away(self, **env):
        """Far from any project, and without Godot"""
        home = self.dir / "nowhere"
        home.mkdir(exist_ok=True)
        return home, {**{k: v for k, v in os.environ.items() if k != "VOXEL_FORGE_ENGINE"}, "GODOT": "/no/existe", "XDG_CACHE_HOME": str(self.dir / "cache"), **env}

    def run_(self, *args, **env):
        home, env = self.away(**env)
        return subprocess.run([sys.executable, str(HERE / "studio.py"), *args], cwd=home, env=env, capture_output=True, text=True, timeout=120)

    def test_show_from_anywhere_without_godot(self):
        home, _ = self.away()
        (home / "X.glb").write_bytes(self.rich().bytes())
        for more, said in (((), "X.glb: OK"), (("--view", "back"), "X.glb: OK"), (("--clip", "walk"), "walk: 1.00 s. Its lowest point goes from"), (("--clip", "walk", "--view", "left", "--times", "0", ".4"), "Its end joins its beginning"), (("--only", "thing", "--mode", "clay"), "1 meshes"), (("--focus", "thing"), "OK"), (("--top",), "OK")):
            with self.subTest(more):
                r = self.run_("show", "X.glb", *more)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(said, r.stdout)
                self.assertTrue((home / "sheet.png").read_bytes().startswith(b"\x89PNG"))
                (home / "sheet.png").unlink()
        for more, said in ((("show", "X.glb", "--clip", "fly"), "there is no clip 'fly': walk"), (("show", "X.glb", "--focus", "nose"), "No part called 'nose'"), (("show", "Y.glb"), "No such file"), (("critique", "Y.glb", "--reference", "X.glb", "--from", "0", "0"), "No such file"),
                           (("show", "X.glb", "--view", "parts"), "Only Godot has view parts for a .glb. GODOT is /no/existe"), (("show", "X.glb", "--engine", "glance", "--view", "parts"), "glance does not have view parts"), (("show", "X.glb", "--engine", "godot"), "GODOT is /no/existe")):
            with self.subTest(more):
                r = self.run_(*more)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(said, r.stdout + r.stderr)
                self.assertNotIn("Traceback", r.stderr)
        self.assertIn("GODOT is /no/existe", self.run_("show", "X.glb", VOXEL_FORGE_ENGINE="godot").stderr)
        self.assertIn("engine can be: glance, godot", self.run_("show", "X.glb", VOXEL_FORGE_ENGINE="unity").stderr)
        r = self.run_("compare", "X.glb", "--reference", "sheet.png")      # it needs no project either: only the picture is not there
        self.assertIn("No such picture", r.stderr)

    def test_who_answers(self):
        none = mock.Mock(side_effect=studio.Trouble("Godot was not found"))
        self.assertTrue(glance.chosen(None, None, ["glance"], none))
        self.assertFalse(glance.chosen("godot", None, ["glance"], none))
        self.assertFalse(glance.chosen(None, "view parts", ["glance"], lambda: "godot"))
        self.assertFalse(glance.chosen(None, None, None, lambda: "godot"))      # not built: as always
        with self.assertRaisesRegex(glance.forge.Trouble, "two ways: build native/glance .cargo build --release in .*, or have Godot. Godot was not found"):
            glance.chosen(None, None, None, none)
        with self.assertRaisesRegex(glance.forge.Trouble, "glance is not built"):
            glance.chosen("glance", None, None, none)

    def test_critique_from_anywhere_and_numbers_of_two_engines(self):
        fake = self.dir / "fake_eye.py"      # asks for a photo as the real one does, and gives always the same number
        fake.write_text("import json\nsay = json.loads(input())\nprint(json.dumps({'shoot': [], 'size': [9, 9], 'how': 'id'}), flush=True)\ninput()\nprint(json.dumps({'done': {'score': {'shape': 80}, 'total': 80, 'camera': [0, 0], 'like': 1, 'outline': None, 'light': None, 'zones': [], 'lamps': [], 'spots': []}}))")
        home, _ = self.away()
        (home / "X.glb").write_bytes(simple(box()).bytes())
        (home / "P.jpg").write_bytes(base64.b64decode(JPG))
        was = os.getcwd()
        self.addCleanup(os.chdir, was)
        os.chdir(home)
        with mock.patch.object(studio, "eye_command", lambda *_: [sys.executable, str(fake)]), mock.patch.object(studio, "HOME", self.dir / "home"), mock.patch.dict(os.environ, {"GODOT": "/no/existe"}):
            s = studio.Server()
            self.addCleanup(s.end)
            look = lambda **a: s.call("critique", {"target": "X.glb", "reference": "P.jpg", **a})[0]
            self.assertIn("80.0 of 100", look(**{"from": [0, 0]}))
            self.assertIn("Since last time: +0.0", look())
            note = next((self.dir / "home/framing").glob("*.json"))
            self.assertTrue(json.loads(note.read_text())["tool"].endswith(" glance"))
            note.write_text(note.read_text().replace(' glance"', '"'))      # as if Godot had said it
            text = look()
            self.assertNotIn("Since last time", text)
            self.assertIn("does not compare", text)

    @unittest.skipUnless(GODOT, "needs Godot")
    def test_each_corner_where_godot_puts_it(self):
        files = [(self.rich().bytes(), "walk", .3)]
        if (KIT / "native/soft/target/release/soft").is_file():
            import soft
            soft.build(KIT / "examples/gnome.py", save=self.dir / "gnome.glb")
            files += [((self.dir / "gnome.glb").read_bytes(), c, t) for c, t in (("walk", .37), ("jump", .3))]
        (self.dir / "project.godot").write_text("config_version=5\n")
        (self.dir / "corners.gd").write_text(CORNERS)
        for data, clip, t in files:
            with self.subTest((len(data), clip)):
                p = self.dir / "both.glb"
                p.write_bytes(data)
                subprocess.run([GODOT, "--headless", "--path", str(self.dir), "-s", str(self.dir / "corners.gd"), "--", str(p), clip, str(t), str(self.dir / "g.bin")], env=studio.apart(), capture_output=True, timeout=120)
                theirs = array("f", (self.dir / "g.bin").read_bytes())
                s = glance.Glance(p)
                try:
                    self.assertTrue(s.ask({"op": "corners", "clip": clip, "time": t, "into": str(self.dir / "r.bin")})["ok"])
                finally:
                    s.end()
                ours = array("f", (self.dir / "r.bin").read_bytes())
                self.assertEqual(len(ours), len(theirs))
                worst = 0
                for i in range(0, len(ours), 9):      # Godot goes around its triangles the other way
                    a, b = (sorted(tuple(l[i + k:i + k + 3]) for k in (0, 3, 6)) for l in (ours, theirs))
                    mid = [[sum(c[k] for c in t) / 3 for k in range(3)] for t in (a, b)]
                    worst = max(worst, math.dist(*mid))
                self.assertLess(worst, 2e-4)      # metres


if __name__ == "__main__":
    unittest.main()
