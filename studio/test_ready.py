"""python3 -W ignore studio/test_ready.py . The pieces are made here: a skinned tube with two bones and a clip"""
import os, json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import forge
import ready

GLANCE = forge.KIT / "native/glance/target/release" / ("glance.exe" if sys.platform == "win32" else "glance")


def png(wide, high):
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + bytes((200, 120, 80, 255)) * wide for _ in range(high))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")


def tube(path, around=24, rings=41, tall=1.7, wide=.2, lift=0.0, sets=1, loose=0, picture=64, materials=1):
    """A closed tube along y, bone "Low" below and "High" above, mixed in the middle. sets=2: eight bones on each point"""
    j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0, 2]}], "accessors": [], "bufferViews": []}
    body = bytearray()

    def view(data):
        body.extend(bytes(-len(body) % 4))
        j["bufferViews"].append({"buffer": 0, "byteOffset": len(body), "byteLength": len(data)})
        body.extend(data)
        return len(j["bufferViews"]) - 1

    def acc(code, kind, values, **more):
        flat = [x for v in values for x in (v if isinstance(v, (list, tuple)) else [v])]
        j["accessors"].append({"bufferView": view(struct.pack(f"<{len(flat)}{ {5126: 'f', 5123: 'H', 5121: 'B'}[code]}", *flat)), "componentType": code, "type": kind, "count": len(values), **more})
        return len(j["accessors"]) - 1

    at, normal, uv, who, much, tris = [], [], [], [], [], []
    for r in range(rings):
        y = tall * r / (rings - 1)
        high = min(max((y / tall - .4) / .2, 0), 1)
        for i in range(around):
            a = 2 * math.pi * i / around
            at.append((wide * math.cos(a), y + lift, wide * math.sin(a)))
            normal.append((math.cos(a), 0, math.sin(a)))
            uv.append((i / around, r / rings))
            who.append((0, 1, 0, 0))
            much.append((0, 0, 0, 0) if len(much) < loose else (1 - high, high, 0, 0))
    for r in range(rings - 1):
        for i in range(around):
            a, b = r * around + i, r * around + (i + 1) % around
            tris += [(a, a + around, b), (b, a + around, b + around)]
    for r, turn in ((0, 1), (rings - 1, -1)):      # the two ends
        for i in range(1, around - 1):
            t = (r * around, r * around + i, r * around + i + 1)
            tris.append(t if turn > 0 else t[::-1])
    attributes = {"POSITION": acc(5126, "VEC3", at, min=[-wide, lift, -wide], max=[wide, tall + lift, wide]), "NORMAL": acc(5126, "VEC3", normal), "TEXCOORD_0": acc(5126, "VEC2", uv)}
    if sets == 2:
        much = [tuple(x / 2 for x in w[:2]) + (w[0] / 4, w[0] / 4) for w in much]
        attributes.update(JOINTS_1=acc(5121, "VEC4", [(4, 5, 6, 7)] * len(at)), WEIGHTS_1=acc(5126, "VEC4", [(w[1] / 4 or .125,) * 4 for w in much]))
        who = [(0, 1, 2, 3)] * len(at)
    attributes.update(JOINTS_0=acc(5121, "VEC4", who), WEIGHTS_0=acc(5126, "VEC4", much))
    each = len(tris) // materials
    prims = [{"attributes": attributes, "indices": acc(5123, "SCALAR", [i for t in tris[k * each:(k + 1) * each if k < materials - 1 else None] for i in t]), "material": k} for k in range(materials)]
    bones = 8 if sets == 2 else 2
    back = [(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, -(lift + (tall / 2 if b else 0)), 0, 1) for b in range(bones)]
    names = ["Low", "High", *(f"more{i}" for i in range(bones - 2))]
    j["nodes"] = [{"name": "Low", "translation": [0, lift, 0], "children": [1, *range(3, bones + 1)]}, {"name": "High", "translation": [0, tall / 2, 0]}, {"name": "body", "mesh": 0, "skin": 0}, *({"name": n} for n in names[2:])]
    j["skins"] = [{"joints": [0, 1, *range(3, bones + 1)], "inverseBindMatrices": acc(5126, "MAT4", back)}]
    j["animations"] = [{"name": "bend", "channels": [{"sampler": 0, "target": {"node": 1, "path": "rotation"}}],
                        "samplers": [{"input": acc(5126, "SCALAR", [0, .5, 1], min=[0], max=[1]), "output": acc(5126, "VEC4", [(0, 0, 0, 1), (0, 0, .38, .92), (0, 0, 0, 1)])}]}]
    j["meshes"] = [{"name": "body", "primitives": prims}]
    j["images"] = [{"bufferView": view(png(picture, picture)), "mimeType": "image/png"}]
    j["textures"] = [{"source": 0}]
    j["materials"] = [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "baseColorFactor": [1, 1 - k / 10, 1, 1]}} for k in range(materials)]
    body.extend(bytes(-len(body) % 4))
    j["buffers"] = [{"byteLength": len(body)}]
    text = json.dumps(j).encode()
    text += b" " * (-len(text) % 4)
    Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(body), b"BIN\0") + body)
    return len(tris)


def points(path):
    """{(place, bones and weights)} of every point"""
    g = ready.Glb(path)
    out = []
    for m in g.j["meshes"]:
        for p in m["primitives"]:
            at, w = g.values(p["attributes"]["POSITION"]), ready.influences(g, p["attributes"])
            out += [(at[i], tuple(sorted(w[i].items()))) for i in range(len(at))]
    return set(out)


class Ready(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="ready-test-"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.glb = self.dir / "a.glb"

    def report(self, role="hero", tier="mid", engine=None, **a):
        tube(self.glb, **a)
        lines, fix = ready.check(self.glb, role, tier, engine)
        self.assertTrue(all(line.split()[0] in ("OK", "FIX", "NOTE") for line in lines[1:]), lines)
        return "\n".join(lines), fix

    def test_a_good_piece(self):
        text, fix = self.report()
        self.assertEqual(fix, 0, text)
        for s in ("1,964", "1 material", "NOTE bones: 2", "2 bones at most", "64 x 64", "0.400 x 1.700 x 0.400 m", "bend 1.00 s"):
            self.assertIn(s, text)

    def test_what_is_wrong_is_said(self):
        for a, s in (({"lift": .5}, "lowest point is at 50.0 cm"), ({"loose": 5}, "5 points without weight"), ({"sets": 2}, "up to 8 bones"),
                     ({"picture": 2048, "role": "npc", "tier": "flagship"}, "2048 x 2048, over 1024"), ({"materials": 2}, "one atlas"), ({"role": "npc", "tier": "budget"}, "over the 500"),
                     ({"tall": 170.0}, "check the scale")):
            with self.subTest(s):
                text, fix = self.report(**a)
                self.assertIn(s, text)
                self.assertTrue(fix)

    def test_engines(self):
        self.assertIn("weighted to the root bone", self.report(engine="roblox")[0])
        self.assertIn("glTFast", self.report(engine="unity")[0])
        self.assertIn("of 75", self.report(engine="unreal")[0])
        self.assertIn("1 unit is 1 m", self.report(engine="godot")[0])

    def test_lods_keep_the_skin_and_the_clips(self):
        tris = tube(self.glb)
        before = ready.measure(self.glb)
        lines, files = ready.lods(self.glb, self.dir / "lods")
        self.assertEqual(len(files), 3, lines)
        old, n = points(self.glb), tris
        for file in files:
            got = ready.measure(file)
            self.assertLessEqual(got["triangles"], n // 2)
            self.assertGreaterEqual(got["triangles"], n // 2 - 4)
            n = got["triangles"]
            self.assertEqual(got["clips"], before["clips"])
            self.assertEqual((got["skinned"], got["bones"], got["unweighted"], got["open"]), (True, 2, 0, 0))
            j, k = ready.Glb(file).j, ready.Glb(self.glb).j
            for part in ("nodes", "materials"):
                self.assertEqual(j[part], k[part])
            self.assertEqual(j["skins"][0]["joints"], k["skins"][0]["joints"])
            self.assertLessEqual(points(file), old)      # no point moved, none changed its weights
            for a, b in zip(got["lo"] + got["hi"], before["lo"] + before["hi"]):
                self.assertAlmostEqual(a, b, delta=.05)
            self.assertLess(file.stat().st_size, self.glb.stat().st_size)
        self.assertTrue(100 <= n <= 300, n)
        if GLANCE.is_file():
            r = subprocess.run([sys.executable, str(forge.KIT / "studio/studio.py"), "show", str(files[0]), "--out", str(self.dir / "a.png")], capture_output=True, text=True, env={**os.environ, "GODOT": "/no/existe"})      # the whole environment: Windows needs it to find the home and its libraries
            self.assertIn("Clips: bend", r.stdout, r.stderr)

    def test_command_line(self):
        tube(self.glb)
        run = lambda *a: subprocess.run([sys.executable, str(forge.KIT / "studio/ready.py"), *map(str, a)], capture_output=True, text=True)
        r = run(self.glb, "--role", "secondary", "--tier", "mid", "--lods", "1", "--out", self.dir / "l")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK lod1", r.stdout)
        self.assertIn("--out", run(self.glb, "--role", "npc", "--tier", "mid", "--lods", "1").stderr)
        bad = self.dir / "bad.glb"
        for data in (b"hello", self.glb.read_bytes()[:300], self.glb.read_bytes().replace(b'"POSITION"', b'"PLACE"   ')):
            bad.write_bytes(data)
            r = run(bad, "--role", "npc", "--tier", "mid")
            self.assertEqual(r.returncode, 1)
            self.assertTrue(r.stderr.startswith("ready: ") and "Traceback" not in r.stderr, r.stderr)


if __name__ == "__main__":
    unittest.main()
