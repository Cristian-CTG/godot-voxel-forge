"""Is a finished .glb ready for a game on a class of device? And its lighter levels (LODs). Only Python: no Godot, no Blender.

python3 studio/ready.py hero.glb --role hero --tier mid
python3 studio/ready.py npc.glb --role npc --tier budget --engine roblox
python3 studio/ready.py hero.glb --role hero --tier mid --lods 3 --out lods/      (--lods alone: down to the far range)

What each line means, and where each number comes from: references/ready.md"""
import argparse
import heapq
import json
import math
import struct
import sys
import time
from pathlib import Path

import forge

# triangles of one character: (from, to). The owner of the kit gave them. A prop has none
BUDGETS = {
    "hero": {"budget": (5000, 10000), "mid": (10000, 20000), "flagship": (20000, 30000)},
    "secondary": {"budget": (1000, 3000), "mid": (3000, 5000), "flagship": (5000, 10000)},
    "npc": {"budget": (300, 500), "mid": (500, 1000), "flagship": (1000, 2000)},
}
ROLES = (*BUDGETS, "prop")
TIERS = ("budget", "mid", "flagship")
ENGINES = ("godot", "unity", "unreal", "roblox")
PHONE_HERO = 5000          # a skinned hero at 60 fps on a mid-range Android
FRAME_DRAWS = (100, 150)   # draw calls of a whole frame
TEXTURE = {"hero": 2048}   # the rest: 1024
FAR = (100, 300)           # triangles of the farthest level
MOBILE_BONES = 4           # bones that weigh on one point
# from the official pages of each engine: see references/ready.md before you change one
ROBLOX_TRIS = 20000        # in one mesh
UNREAL_BONES = 75          # of one section, on mobile
GODOT_BONES = 8            # on one point

CODES = {5120: ("b", 1, 127), 5121: ("B", 1, 255), 5122: ("h", 2, 32767), 5123: ("H", 2, 65535), 5125: ("I", 4, 4294967295), 5126: ("f", 4, 1)}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
MANY = 2_000_000           # corners or triangles: more is not a piece of a game
SQUEEZED = ("KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression")


# ---------------------------------------------------------------- the file

class Glb:
    """A .glb and its numbers. Nothing in it is believed"""

    def __init__(self, path):
        data = Path(path).read_bytes()
        if len(data) < 20 or data[:4] != b"glTF" or data[16:20] != b"JSON":
            raise forge.Trouble(f"{path} is not a .glb: export it as binary glTF (.glb)")
        long = struct.unpack_from("<I", data, 12)[0]
        self.j = json.loads(data[20:20 + long])
        rest = data[20 + long:]
        self.bin = rest[8:8 + struct.unpack_from("<I", rest)[0]] if len(rest) >= 8 and rest[4:8] == b"BIN\0" else b""
        squeezed = [e for e in self.j.get("extensionsUsed", []) if e in SQUEEZED]
        if squeezed:
            raise forge.Trouble(f"{path} is compressed with {squeezed[0]}, which is not read here. Export it again without that compression")
        if any("uri" in b for b in self.j.get("buffers", [])):
            raise forge.Trouble(f"{path} keeps its numbers in another file: export it with everything inside")

    def view(self, i):
        v = self.j["bufferViews"][i]
        at, long = v.get("byteOffset", 0), v["byteLength"]
        if at < 0 or long < 0 or at + long > len(self.bin):
            raise forge.Trouble("a part of the file goes past its end: export it again")
        return self.bin[at:at + long], v.get("byteStride")

    def items(self, view, at, count, size):
        """`count` things of `size` bytes"""
        raw, step = self.view(view)
        step = step or size
        if at < 0 or step < size or (count and at + (count - 1) * step + size > len(raw)):
            raise forge.Trouble("a list of numbers is longer than its place in the file: export it again")
        return [raw[at + i * step:at + i * step + size] for i in range(count)]

    def raw(self, i):
        """The bytes of each element of accessor i, and its description"""
        a = self.j["accessors"][i]
        size, count = CODES[a["componentType"]][1] * WIDE[a["type"]], a["count"]
        if not 0 <= count <= MANY * 3:
            raise forge.Trouble(f"a list of {count} numbers is too much for here: split the piece")
        out = self.items(a["bufferView"], a.get("byteOffset", 0), count, size) if "bufferView" in a else [bytes(size)] * count
        s = a.get("sparse")
        if s:
            n, w = s["count"], s["indices"]
            code, each, _ = CODES[w["componentType"]]
            where = self.items(w["bufferView"], w.get("byteOffset", 0), n, each)
            what = self.items(s["values"]["bufferView"], s["values"].get("byteOffset", 0), n, size)
            for k, v in zip(where, what):
                out[struct.unpack("<" + code, k)[0]] = v
        return out, a

    def values(self, i):
        raw, a = self.raw(i)
        code, _, most = CODES[a["componentType"]]
        form = struct.Struct(f"<{WIDE[a['type']]}{code}")
        if a.get("normalized") and code != "f":
            return [tuple(max(x / most, -1.0) for x in form.unpack(r)) for r in raw]
        return [form.unpack(r) for r in raw]


def corners(g, p):
    """The triangles of a primitive, as indices. None: it is not made of triangles"""
    mode, n = p.get("mode", 4), g.j["accessors"][p["attributes"]["POSITION"]]["count"]
    if mode not in (4, 5, 6):
        return None
    l = [v[0] for v in g.values(p["indices"])] if "indices" in p else list(range(n))
    if l and not 0 <= min(l) <= max(l) < n:
        raise forge.Trouble("a triangle uses a point that does not exist: export the file again")
    if mode == 4:
        return [tuple(l[i:i + 3]) for i in range(0, len(l) - 2, 3)]
    if mode == 5:
        return [(l[i], l[i + 1 + i % 2], l[i + 2 - i % 2]) for i in range(len(l) - 2)]
    return [(l[i + 1], l[i + 2], l[0]) for i in range(len(l) - 2)]


# ---------------------------------------------------------------- places

def times(a, b):
    """Two matrices of 4 x 4, by columns"""
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def local(n):
    if "matrix" in n:
        return n["matrix"]
    (x, y, z, w), s, t = n.get("rotation", (0, 0, 0, 1)), n.get("scale", (1, 1, 1)), n.get("translation", (0, 0, 0))
    m = [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0,
         2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0,
         2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0, *t, 1]
    return [v * s[i // 4] if i < 12 else v for i, v in enumerate(m)]


def tree(j):
    """Where each node of the scene is: {node: matrix}, and who hangs from whom"""
    nodes, world, parent = j.get("nodes", []), {}, {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i
    scenes = j.get("scenes", [])
    todo = [(i, None) for i in (scenes[j.get("scene", 0)].get("nodes", []) if scenes else range(len(nodes))) if scenes or i not in parent]
    while todo:
        i, above = todo.pop()
        if i in world:
            continue
        m = local(nodes[i])
        world[i] = times(above, m) if above else list(m)
        todo += [(c, world[i]) for c in nodes[i].get("children", [])]
    return world, parent


def moved(m, p):
    return tuple(m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r] for r in range(3))


def influences(g, attributes):
    """For each point, {bone of the skin: weight}, only what weighs"""
    out = None
    for k in range(8):
        if f"JOINTS_{k}" not in attributes:
            break
        who, much = g.values(attributes[f"JOINTS_{k}"]), g.values(attributes[f"WEIGHTS_{k}"])
        out = out or [{} for _ in who]
        for d, js, ws in zip(out, who, much):
            for b, w in zip(js, ws):
                if w > 1e-5:
                    d[b] = d.get(b, 0) + w
    return out


def picture_size(b):
    """(width, height) of a PNG, JPEG or KTX2, or None"""
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", b[16:24])
    if b[:12] == b"\xabKTX 20\xbb\r\n\x1a\n":
        return struct.unpack("<II", b[20:28])
    if b[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(b):
            if b[i] != 0xFF:
                return None
            mark = b[i + 1]
            if 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return w, h
            i += 1 if mark == 0xFF else 2 if 0xD0 <= mark <= 0xD9 or mark == 1 else 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return None


# ---------------------------------------------------------------- the report

def measure(path):
    """Everything the report needs, as numbers"""
    g = Glb(path)
    j = g.j
    world, parent = tree(j)
    meshes, skins = j.get("meshes", []), j.get("skins", [])
    s = {"triangles": 0, "draws": 0, "largest": 0, "materials": set(), "other": 0, "influences": 0, "unweighted": 0, "uneven": 0,
         "wrong": 0, "used": set(), "section": 0, "roots": 0, "open": 0, "skinned": False, "bones": 0, "shaped": 0, "plain": {}}
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    joints = {n for k in skins for n in k["joints"]}
    s["bones"] = len(joints)
    backs = [g.values(k["inverseBindMatrices"]) if "inverseBindMatrices" in k else None for k in skins]
    kept = {}      # a mesh used by many nodes is read once
    for at, above in world.items():
        node = j["nodes"][at]
        if "mesh" not in node:
            continue
        skin = node.get("skin")
        bones = None
        if skin is not None:
            s["skinned"] = True
            l = skins[skin]["joints"]
            one = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
            bones = [times(world.get(n, one), backs[skin][i] if backs[skin] else one) for i, n in enumerate(l)]
            roots = {i for i, n in enumerate(l) if parent.get(n) not in joints}
        for k, p in enumerate(meshes[node["mesh"]]["primitives"]):
            key = node["mesh"], k
            if key not in kept:
                kept[key] = g.values(p["attributes"]["POSITION"]), corners(g, p), influences(g, p["attributes"])
            at_, tris, weigh = kept[key]
            s["draws"] += 1
            s["materials"].add(p.get("material"))
            if tris is None:
                s["other"] += 1
                continue
            s["triangles"] += len(tris)
            s["largest"] = max(s["largest"], len(tris))
            if p.get("targets"):
                s["shaped"] += 1
            else:
                s["plain"][p.get("material"), skin, node["mesh"]] = s["plain"].get((p.get("material"), skin, node["mesh"]), 0) + 1
            edges = {}
            for t in tris:
                q = [at_[i] for i in t]
                for a, b in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
                    if a != b:
                        e = (a, b) if a < b else (b, a)
                        edges[e] = edges.get(e, 0) + 1
            s["open"] += sum(1 for n in edges.values() if n == 1)
            here = set()
            if bones is not None and weigh is None:
                s["unweighted"] += len(at_)
            for i, v in enumerate(at_):
                if bones is not None and weigh is not None:
                    d = weigh[i]
                    total = sum(d.values())
                    s["influences"] = max(s["influences"], len(d))
                    if total < 1e-3:
                        s["unweighted"] += 1
                    elif abs(total - 1) > .02:
                        s["uneven"] += 1
                    if any(b >= len(bones) for b in d):
                        s["wrong"] += 1
                        d = {b: w for b, w in d.items() if b < len(bones)}
                        total = sum(d.values())
                    here.update(d)
                    s["roots"] += any(b in roots for b in d)
                    if total >= 1e-3:
                        each = [(moved(bones[b], v), w) for b, w in d.items()]
                        v = tuple(sum(q[c] * w for q, w in each) / total for c in range(3))
                else:
                    v = moved(above, v)
                for c in range(3):
                    lo[c], hi[c] = min(lo[c], v[c]), max(hi[c], v[c])
            s["section"] = max(s["section"], len(here))
    if not s["draws"]:
        raise forge.Trouble(f"{path} has no mesh in its scene: export the piece with its shape")
    s["lo"], s["hi"] = (lo, hi) if lo[0] <= hi[0] else ([0] * 3, [0] * 3)
    s["turned"] = [j["nodes"][n].get("name", str(n)) for n in sorted(joints)
                   if "matrix" in j["nodes"][n] or any(abs(a - b) > 1e-3 for k, usual in (("rotation", (0, 0, 0, 1)), ("scale", (1, 1, 1))) for a, b in zip(j["nodes"][n].get(k, usual), usual))]
    tops = [n for n in joints if parent.get(n) not in joints]
    s["root_off"] = any(n in world and math.hypot(*world[n][12:15]) > 1e-3 for n in tops)
    s["pictures"] = []
    for i, im in enumerate(j.get("images", [])):
        s["pictures"].append((im.get("name") or f"picture {i}", picture_size(g.view(im["bufferView"])[0]) if "bufferView" in im else None, "bufferView" in im or str(im.get("uri", "")).startswith("data:")))
    s["clips"] = []
    for i, a in enumerate(j.get("animations", [])):
        ends = [j["accessors"][m["input"]] for m in a["samplers"]]
        long = max((e["max"][0] if "max" in e else max(v[0] for v in g.values(m["input"])) for e, m in zip(ends, a["samplers"]) if e["count"]), default=0.0)
        s["clips"].append((a.get("name") or f"clip {i}", long))
    return s


def shareable(j):
    """Materials that differ only in their colour pictures and colour can be one, with one atlas"""
    def rest(m):
        pbr = {k: v for k, v in m.get("pbrMetallicRoughness", {}).items() if k not in ("baseColorTexture", "baseColorFactor")}
        return json.dumps([pbr, m.get("alphaMode", "OPAQUE"), m.get("doubleSided", False), m.get("normalTexture"), m.get("emissiveTexture"), m.get("emissiveFactor"), m.get("extensions")], sort_keys=True)
    groups = {}
    for m in j.get("materials", []):
        groups[rest(m)] = groups.get(rest(m), 0) + 1
    return sum(n for n in groups.values() if n > 1)


def check(path, role, tier, engine=None, most=None):
    """(lines, how many FIX)"""
    if role not in ROLES or tier not in TIERS or (engine and engine not in ENGINES):
        raise forge.Trouble(f"role can be: {', '.join(ROLES)}. tier: {', '.join(TIERS)}. engine: {', '.join(ENGINES)}")
    s = measure(path)
    lines = []

    def say(ok, text, word=None):
        lines.append(f"{word or ('OK' if ok else 'FIX')} {text}")

    tris = s["triangles"]
    low, high = BUDGETS.get(role, {}).get(tier, (None, None))
    if most:
        low, high = 0, most
    if high is None:
        say(True, f"triangles: {tris:,}. There is no budget for a prop: give --max N to check one", "NOTE")
    elif tris > high:
        say(False, f"triangles: {tris:,}, over the {high:,} of {role}/{tier} by {tris - high:,}. Use --lods, or make it with fewer")
    else:
        say(True, f"triangles: {tris:,}, at most {high:,} for {role}/{tier}" + (f" (under its range, which starts at {low:,}: there is room)" if tris < low else ""))
    if role == "hero" and s["skinned"] and tris > PHONE_HERO and tier != "flagship":
        say(True, f"triangles: for 60 fps on a mid-range Android a skinned hero has {PHONE_HERO:,} at most: this one has {tris:,}", "NOTE")

    n = len(s["materials"])
    say(True, f"draw calls: {s['draws']} (primitives), {n} material{'s' * (n != 1)}. A frame has room for {FRAME_DRAWS[0]}-{FRAME_DRAWS[1]}: {FRAME_DRAWS[0] // s['draws']} copies of this fill it")
    together = shareable(Glb(path).j) if n > 1 else 0
    if together:
        say(False, f"materials: {together} of the {n} differ only in colour: put their pictures in one atlas and use one material")
    elif n > 1:
        say(True, f"materials: {n}, and they differ in more than colour: each is a draw call", "NOTE")
    twice = sum(c - 1 for c in s["plain"].values() if c > 1)
    if twice:
        say(False, f"primitives: {twice} can be joined with another of the same mesh and material: join them")
    if s["other"]:
        say(False, f"primitives: {s['other']} are lines or points, not triangles: take them out")

    if s["skinned"]:
        say(True, f"bones: {s['bones']}", "NOTE")
        if s["influences"] > MOBILE_BONES:
            say(False, f"weights: up to {s['influences']} bones on one point. For mobile, {MOBILE_BONES} at most: limit them and normalise in your 3D program")
        else:
            say(True, f"weights: {s['influences']} bones at most on one point")
        if s["unweighted"]:
            say(False, f"weights: {s['unweighted']} points without weight: they stay still when the rest moves. Weigh them to a bone")
        else:
            say(True, "weights: no point without weight")
        if s["uneven"]:
            say(False, f"weights: on {s['uneven']} points they do not add to 1: normalise them")
        if s["wrong"]:
            say(False, f"weights: {s['wrong']} points name a bone that does not exist: export the skin again")
    else:
        say(True, "bones: none, it has no skin", "NOTE")

    limit = TEXTURE.get(role, 1024)
    if not s["pictures"]:
        say(True, "textures: none")
    for name, size, inside in s["pictures"]:
        if not size:
            say(True, f"texture {name}: its size could not be read ({'only PNG, JPEG and KTX2 are read' if inside else 'it is in another file'}): look at it", "NOTE")
        elif max(size) > limit:
            say(False, f"texture {name}: {size[0]} x {size[1]}, over {limit} for {role}: make it smaller")
        else:
            say(True, f"texture {name}: {size[0]} x {size[1]}, at most {limit}")

    wide, tall, deep = (b - a for a, b in zip(s["lo"], s["hi"]))
    size = f"size: {wide:.3f} x {tall:.3f} x {deep:.3f} m (wide, tall, deep)"
    if role != "prop" and not .1 <= tall <= 10:
        say(False, f"{size}. A character this tall is rare: glTF is in metres, check the scale when you export")
    else:
        say(True, size)
    foot = s["lo"][1]
    if abs(foot) > max(.01, tall * .01):
        say(False, f"ground: its lowest point is at {foot * 100:.1f} cm. Move it so that it stands at 0")
    else:
        say(True, f"ground: its lowest point is at {foot * 100:.1f} cm")
    off = [(s["lo"][i] + s["hi"][i]) / 2 for i in (0, 2)]
    if any(abs(c) > max(.05, w * .25) for c, w in zip(off, (wide, deep))):
        say(False, f"origin: its middle is at x {off[0]:.2f}, z {off[1]:.2f} m. Move it so that it stands on the origin")
    else:
        say(True, f"origin: it stands on it (middle at x {off[0]:.2f}, z {off[1]:.2f} m)")

    if s["clips"]:
        say(True, f"clips ({len(s['clips'])}): " + ", ".join(f"{n} {t:.2f} s" for n, t in s["clips"]), "NOTE")
        names = [n for n, _ in s["clips"]]
        if len(set(names)) < len(names):
            say(False, "clips: two have the same name: rename one")
    else:
        say(True, "clips: none", "NOTE")

    if engine:
        engine_notes(engine, s, say)
    fix = sum(line.startswith("FIX ") for line in lines)
    return [f"{Path(path).name} as {role}/{tier}{f' for {engine}' if engine else ''}: {f'{fix} TO FIX' if fix else 'OK'}", *lines], fix


def engine_notes(engine, s, say):
    if engine == "roblox":
        if s["largest"] > ROBLOX_TRIS:
            say(False, f"roblox: one mesh has {s['largest']:,} triangles, and each can have {ROBLOX_TRIS:,}: split it")
        else:
            say(True, f"roblox: the largest mesh has {s['largest']:,} triangles of {ROBLOX_TRIS:,}")
        if s["skinned"]:
            if s["roots"]:
                say(False, f"roblox: {s['roots']} points are weighted to the root bone: weigh them to another")
            if s["turned"]:
                say(False, f"roblox: {len(s['turned'])} bones have a turn or a scale ({', '.join(s['turned'][:3])}): apply them, and make the clips again")
            if s["root_off"]:
                say(False, "roblox: the root bone is not at 0, 0, 0: move it there")
        if s["open"]:
            say(False, f"roblox: {s['open']} open edges, and it asks for closed meshes: close them (it may still import)")
        if any(size and max(size) > 1024 for _, size, _ in s["pictures"]):
            say(True, "roblox: one of its pages gives 1024 as the most for a texture and another 4096: keep 1024 to be safe", "NOTE")
        say(True, "roblox: in the 3D importer set Scale Unit to metres (it starts in studs). Avatar items have smaller budgets of their own", "NOTE")
    elif engine == "unreal":
        if s["section"] > UNREAL_BONES:
            say(False, f"unreal: one mesh uses {s['section']} bones, and on mobile a section has {UNREAL_BONES} at most: it will be cut into more draw calls")
        elif s["skinned"]:
            say(True, f"unreal: {s['section']} bones in the largest mesh, of {UNREAL_BONES} for a section on mobile")
        say(True, "unreal: it works in cm with Z up, and glTF is in m with Y up: look at the size and the front after you import it", "NOTE")
    elif engine == "unity":
        say(True, "unity: .glb is read by the package Unity glTFast (com.unity.cloud.gltfast): install it. A Skinned Mesh Renderer uses 4 bones at most unless its Quality is Auto", "NOTE")
    else:
        if s["influences"] > GODOT_BONES:
            say(False, f"godot: {s['influences']} bones on one point, and it keeps {GODOT_BONES} at most: limit them")
        say(True, "godot: 1 unit is 1 m, as in glTF. The front of a piece is +Z", "NOTE")


# ---------------------------------------------------------------- lighter levels

def sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def quadric(n, p, w):
    """How far from a plane, squared, times w"""
    long = math.sqrt(dot(n, n))
    if long < 1e-15:
        return None
    a, b, c = (v / long for v in n)
    d = -(a * p[0] + b * p[1] + c * p[2])
    return [w * v for v in (a * a, a * b, a * c, a * d, b * b, b * c, b * d, c * c, c * d, d * d)]


def add(q, r):
    for i in range(10):
        q[i] += r[i]


def error(q, p):
    x, y, z = p
    return q[0] * x * x + q[4] * y * y + q[7] * z * z + 2 * (q[1] * x * y + q[2] * x * z + q[5] * y * z + q[3] * x + q[6] * y + q[8] * z) + q[9]


class Mesh:
    """The points and triangles of every primitive, to take edges away one at a time.

    An edge is closed onto one of its ends, which stays as it was: its place, bones, weights and shape keys are never mixed.
    Corners at one place with the same weights are one `point`; a corner keeps its own colour, uv and normal"""

    def __init__(self, g):
        self.g = g
        self.prims = []      # (primitive, attributes that go with the place, those that go with the corner)
        self.at, self.weigh, self.q, self.prim, self.origin = [], [], [], [], []      # of each point
        self.tris, self.own, self.flat, self.of = [], [], [], []      # of each triangle: points, corners, flat normal?, primitive
        self.attr = []       # of each primitive: what tells two corners of a place apart
        seen = set()
        for m in g.j.get("meshes", []):
            for p in m["primitives"]:
                tris = corners(g, p)
                if tris is None or id(p) in seen:
                    continue
                seen.add(id(p))
                self.take(p, tris)
        self.faces = [set() for _ in self.at]      # triangles of each point
        for t, l in enumerate(self.tris):
            for v in l:
                self.faces[v].add(t)
        self.alive = len(self.tris)
        self.loose()
        self.stamp = [0] * len(self.at)
        self.start()

    def take(self, p, tris):
        g, n = self.g, len(self.prims)
        place, corner = {}, {}
        targets = p.get("targets", [])
        for name, i in p["attributes"].items():
            (place if name == "POSITION" or name.startswith(("JOINTS", "WEIGHTS")) else corner)[name] = g.raw(i)[0]
        for k, t in enumerate(targets):
            for name, i in t.items():
                (place if name == "POSITION" else corner)[k, name] = g.raw(i)[0]
        self.prims.append((p, place, corner))
        at = g.values(p["attributes"]["POSITION"])
        weigh = influences(g, p["attributes"])
        normal = g.values(p["attributes"]["NORMAL"]) if "NORMAL" in p["attributes"] else None
        self.attr.append([b"".join(corner[k][i] for k in corner if k != "NORMAL" and not isinstance(k, tuple)) for i in range(len(at))])
        ids, point = {}, []
        for i in range(len(at)):
            key = b"".join(l[i] for l in place.values())
            if key not in ids:
                ids[key] = len(self.at)
                self.at.append(at[i])
                self.weigh.append(weigh[i] if weigh else {})
                self.prim.append(n)
                self.origin.append(i)
            point.append(ids[key])
        for t in tris:
            q = [point[i] for i in t]
            if len(set(q)) < 3:
                continue
            face = cross(sub(self.at[q[1]], self.at[q[0]]), sub(self.at[q[2]], self.at[q[0]]))
            long = math.sqrt(dot(face, face))
            flat = bool(normal) and long > 0 and all(dot(face, normal[i]) > .9999 * long for i in t)
            self.tris.append(q)
            self.own.append(list(t))
            self.flat.append(flat)
            self.of.append(n)

    def loose(self):
        """The parts that do not touch each other (an arm, a button), and how few triangles each can end with.
        A large one never goes away, nor the face: small ones do, as from far they are not seen"""
        head = list(range(len(self.at)))

        def find(v):
            while head[v] != v:
                head[v] = head[head[v]]
                v = head[v]
            return v

        for a, b, c in self.tris:
            head[find(b)] = find(a)
            head[find(c)] = find(a)
        self.part = [find(v) for v in range(len(self.at))]
        self.left, ends = {}, {}
        for l in self.tris:
            k = self.part[l[0]]
            self.left[k] = self.left.get(k, 0) + 1
            ends.setdefault(k, []).extend(self.at[v] for v in l)
        whole = [p for l in ends.values() for p in l]

        def across(l):
            return math.dist([min(c) for c in zip(*l)], [max(c) for c in zip(*l)]) if l else 0

        large = across(whole) * .1
        self.floor = {}
        for k, l in ends.items():
            shaped = self.prims[self.prim[k]][0].get("targets")
            n = self.left[k]
            self.floor[k] = min(n, max(16, n // 12) if across(l) > large else 6 if shaped else 0)

    def start(self):
        # a face with shape keys is what is looked at: it loses triangles later than the rest
        care = [4 if p.get("targets") else 1 for p, _, _ in self.prims]
        self.q = [[0.0] * 10 for _ in self.at]
        edges = {}
        for t, l in enumerate(self.tris):
            a, b, c = (self.at[v] for v in l)
            face = cross(sub(b, a), sub(c, a))
            q = quadric(face, a, care[self.of[t]] * math.sqrt(dot(face, face)) / 2)
            if q:
                for v in l:
                    add(self.q[v], q)
            for i in range(3):
                u, v = l[i], l[(i + 1) % 3]
                ends = self.own[t][i], self.own[t][(i + 1) % 3]
                key = (u, v) if u < v else (v, u)
                attr = self.attr[self.of[t]]
                edges.setdefault(key, []).append((t, face, tuple(attr[x] for x in (ends if u < v else ends[::-1]))))
        # open edges, and where the colour changes, must keep their line
        for (u, v), l in edges.items():
            if len(l) == 1 or len({e[2] for e in l}) > 1:
                d = sub(self.at[v], self.at[u])
                for _, face, _ in l:
                    q = quadric(cross(d, face), self.at[u], care[self.of[t]] * 8 * dot(d, d))
                    if q:
                        add(self.q[u], q)
                        add(self.q[v], q)

    def around(self, u):
        return {v for t in self.faces[u] for v in self.tris[t]} - {u}

    def cost(self, u, v):
        """To close u onto v"""
        q = [a + b for a, b in zip(self.q[u], self.q[v])]
        d = sub(self.at[v], self.at[u])
        long = dot(d, d)
        a, b = self.weigh[u], self.weigh[v]
        bend = sum(abs(a.get(k, 0) - b.get(k, 0)) for k in a.keys() | b.keys())
        # where the weights change, the mesh bends: those edges go last
        return max(error(q, self.at[v]), 0.0) + long * long * (.01 + bend)

    def push(self, heap, u, v):
        heapq.heappush(heap, (self.cost(u, v), u, v, self.stamp[u], self.stamp[v]))

    def turns(self, u, v, least):
        """Would a triangle turn over?"""
        for t in self.faces[u]:
            l = self.tris[t]
            if v in l:
                continue
            a, b, c = (self.at[x] for x in l)
            d, e, f = (self.at[v if x == u else x] for x in l)
            old, new = cross(sub(b, a), sub(c, a)), cross(sub(e, d), sub(f, d))
            if dot(old, new) <= least * math.sqrt(dot(old, old) * dot(new, new)):
                return True
        return False

    def drop(self, t):
        for x in self.tris[t]:
            self.faces[x].discard(t)
        self.left[self.part[self.tris[t][0]]] -= 1
        self.tris[t] = None
        self.alive -= 1

    def collapse(self, u, v):
        partner = {}      # corner at u -> corner at v on the same side of a colour line
        for t in list(self.faces[u]):
            l = self.tris[t]
            if v in l:
                partner[self.attr[self.of[t]][self.own[t][l.index(u)]]] = self.own[t][l.index(v)]
                self.drop(t)
        for t in list(self.faces[u]):
            l, own = self.tris[t], self.own[t]
            i = l.index(u)
            l[i] = v
            own[i] = partner.get(self.attr[self.of[t]][own[i]], own[i])
            self.faces[v].add(t)
        self.faces[u].clear()
        add(self.q[v], self.q[u])
        if not self.floor[self.part[v]]:
            self.hide(v)

    def hide(self, v):
        # two triangles on the same three points hide each other: a thin part that closed up
        same = {}
        for t in list(self.faces[v]):
            key = frozenset(self.tris[t])
            if key in same:
                self.drop(t)
                self.drop(same.pop(key))
            else:
                same[key] = t

    def reduce(self, goals):
        """Closes edges until each goal of triangles, in falling order. Gives the mesh at each one"""
        goals = list(goals)
        for least in (.2, -.5):      # first with care; if that is not enough, freely
            heap = []
            for u in range(len(self.at)):
                for v in self.around(u):
                    self.push(heap, u, v)
            while goals and heap:
                if self.alive <= goals[0]:
                    yield goals.pop(0)
                    continue
                _, u, v, su, sv = heapq.heappop(heap)
                if su != self.stamp[u] or sv != self.stamp[v] or not self.faces[u] or not self.faces[v] or self.turns(u, v, least):
                    continue
                k = self.part[u]
                if self.floor[k] and self.left[k] - sum(v in self.tris[t] for t in self.faces[u]) < self.floor[k]:
                    continue
                self.collapse(u, v)
                self.stamp[u] += 1
                self.stamp[v] += 1
                for w in self.around(v):
                    self.push(heap, v, w)
                    self.push(heap, w, v)
        for goal in goals:      # it could not go lower: what there is
            yield goal

    def write(self, path):
        """The same file with these triangles. Nodes, skins, clips, materials and pictures are not touched"""
        g = self.g
        j = json.loads(json.dumps(g.j))
        fresh = {}      # new accessor -> its bytes
        kept = [[] for _ in self.prims]
        for t, l in enumerate(self.tris):
            if l is not None:
                kept[self.of[t]].append(t)
        order = [p for m in g.j["meshes"] for p in m["primitives"]]
        copies = [p for m in j["meshes"] for p in m["primitives"]]

        def new(like, raws, target, extra=None):
            a = {k: v for k, v in like.items() if k in ("componentType", "type", "normalized", "name")}
            a.update(count=len(raws), **(extra or {}))
            j["accessors"].append(a)
            step = len(raws[0]) if raws else 4
            wide = (step + 3) // 4 * 4 if target == 34962 else step
            fresh[len(j["accessors"]) - 1] = (b"".join(r + bytes(wide - step) for r in raws), wide if wide != step else None, target)
            return len(j["accessors"]) - 1

        def bounds(raws, like):
            form = struct.Struct(f"<{WIDE[like['type']]}{CODES[like['componentType']][0]}")
            l = [form.unpack(r) for r in raws]
            return {"min": [min(c) for c in zip(*l)], "max": [max(c) for c in zip(*l)]} if l else {}

        for n, (p, place, corner) in enumerate(self.prims):
            out = copies[next(i for i, q in enumerate(order) if q is p)]
            ids, made, index, normals = {}, [], [], []
            source = {}      # point -> a vertex of the file that is at that place
            for t in kept[n]:
                l = self.tris[t]
                flat = None
                if self.flat[t] and "NORMAL" in corner and g.j["accessors"][p["attributes"]["NORMAL"]]["componentType"] == 5126:
                    a, b, c = (self.at[v] for v in l)
                    face = cross(sub(b, a), sub(c, a))
                    long = math.sqrt(dot(face, face))
                    flat = struct.pack("<3f", *(v / long for v in face)) if long > 0 else None
                for v, i in zip(l, self.own[t]):
                    if v not in source:
                        source[v] = self.origin[v]
                    key = source[v], i, flat
                    if key not in ids:
                        ids[key] = len(made)
                        made.append(key)
                    index.append(ids[key])

            def column(name):
                if name in place:
                    return [place[name][a] for a, _, _ in made]
                if name == "NORMAL":
                    return [flat or corner[name][i] for _, i, flat in made]
                return [corner[name][i] for _, i, _ in made]

            if not index:      # the primitive had no triangle that is one (all its points together): it goes as it was
                continue
            for name, i in p["attributes"].items():
                l = column(name)
                out["attributes"][name] = new(g.j["accessors"][i], l, 34962, bounds(l, g.j["accessors"][i]) if name == "POSITION" else None)
            for k, t in enumerate(p.get("targets", [])):
                for name, i in t.items():
                    l = column((k, name))
                    out["targets"][k][name] = new(g.j["accessors"][i], l, 34962, bounds(l, g.j["accessors"][i]) if name == "POSITION" else None)
            small = len(made) < 65535
            out["indices"] = new({"componentType": 5123 if small else 5125, "type": "SCALAR"}, [struct.pack("<H" if small else "<I", i) for i in index], 34963)
            out["mode"] = 4
        pack(g, j, fresh, path)


def pack(g, j, fresh, path):
    """Writes only what is still used"""
    old_views, old = j.get("bufferViews", []), j.get("accessors", [])
    used = []
    slots = []      # (dict, key) of every place that names an accessor
    for m in j.get("meshes", []):
        for p in m["primitives"]:
            slots += [(p["attributes"], k) for k in p["attributes"]]
            slots += [(t, k) for t in p.get("targets", []) for k in t]
            if "indices" in p:
                slots.append((p, "indices"))
    slots += [(s, "inverseBindMatrices") for s in j.get("skins", []) if "inverseBindMatrices" in s]
    slots += [(s, k) for a in j.get("animations", []) for s in a["samplers"] for k in ("input", "output")]
    number = {}
    for d, k in slots:
        if d[k] not in number:
            number[d[k]] = len(used)
            used.append(d[k])
        d[k] = number[d[k]]
    body, views, seen = bytearray(), [], {}

    def place(data, extra):
        body.extend(bytes(-len(body) % 4))
        views.append({"buffer": 0, "byteOffset": len(body), "byteLength": len(data), **extra})
        body.extend(data)
        return len(views) - 1

    def carry(i):
        if i not in seen:
            seen[i] = place(g.view(i)[0], {k: v for k, v in old_views[i].items() if k in ("byteStride", "target", "name")})
        return seen[i]

    accessors = []
    for i in used:
        a = old[i]
        if i in fresh:
            data, step, target = fresh[i]
            a["bufferView"] = place(data, {"target": target, **({"byteStride": step} if step else {})})
        else:
            if "bufferView" in a:
                a["bufferView"] = carry(a["bufferView"])
            if "sparse" in a:
                for k in ("indices", "values"):
                    a["sparse"][k]["bufferView"] = carry(a["sparse"][k]["bufferView"])
        accessors.append(a)
    for im in j.get("images", []):
        if "bufferView" in im:
            im["bufferView"] = carry(im["bufferView"])
    body.extend(bytes(-len(body) % 4))
    j.update(accessors=accessors, bufferViews=views, buffers=[{"byteLength": len(body)}])
    text = json.dumps(j, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(body), b"BIN\0") + bytes(body))


def lods(path, out, many=0):
    """Writes name_lod1.glb, name_lod2.glb... each about half of the one before. many=0: down to the far range.
    Gives (lines, files)"""
    began = time.time()
    g = Glb(path)
    mesh = Mesh(g)
    first = measure(path)["triangles"]
    base = len(mesh.tris)
    if base <= FAR[1] and not many:
        return [f"NOTE lods: {base} triangles are already in the far range ({FAR[0]}-{FAR[1]}): none made"], []
    goals = []
    n = base
    while len(goals) < (many or 12):
        n //= 2
        if n < FAR[0]:
            if base // 2 ** len(goals) > FAR[1]:
                goals.append(FAR[1])
            break
        goals.append(n)
        if not many and n <= FAR[1]:
            break
    if not goals:
        return [f"NOTE lods: half of {base} triangles is under {FAR[0]}: none made"], []
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    lines, files, before = [], [], base
    for i, goal in enumerate(mesh.reduce(goals), 1):
        if mesh.alive >= before * .9:
            lines.append(f"NOTE lods: it cannot go much under {before:,} triangles: {len(files)} levels made")
            break
        file = out / f"{Path(path).stem}_lod{i}.glb"
        mesh.write(file)
        got = measure(file)["triangles"]
        files.append(file)
        word = "OK" if mesh.alive <= goal * 1.15 else "FIX"
        lines.append(f"{word} lod{i}: {got:,} triangles ({got * 100 // max(first, 1)} % of the piece), {file}" + ("" if word == "OK" else f". It was asked for {goal:,}: make this level by hand"))
        before = mesh.alive
    if many and len(goals) < many:
        lines.append(f"NOTE lods: {many} asked, and under {FAR[0]} triangles there is no shape: {len(goals)} at most")
    lines.append(f"NOTE lods: same skeleton, weights and clips. Look at each one before you use it: near {FAR[1]} triangles thin parts can open gaps ({time.time() - began:.1f} s)")
    return lines, files


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file")
    p.add_argument("--role", required=True, choices=ROLES)
    p.add_argument("--tier", required=True, choices=TIERS)
    p.add_argument("--engine", choices=ENGINES)
    p.add_argument("--max", type=int, help="triangles at most, in place of the table")
    p.add_argument("--lods", type=int, nargs="?", const=0, help="lighter levels: how many, or none to go down to the far range")
    p.add_argument("--out", help="folder for the levels")
    a = p.parse_args()
    if a.lods is not None and not a.out:
        sys.exit("ready: --lods needs --out DIR, the folder for the levels")
    if a.out and a.lods is None:
        sys.exit("ready: --out is for the levels: add --lods")
    if (a.lods or 0) < 0 or (a.max is not None and a.max < 1):
        sys.exit("ready: --lods and --max are more than 0")
    try:
        print("\n".join(check(a.file, a.role, a.tier, a.engine, a.max)[0]))
        if a.lods is not None:
            print("\n".join(lods(a.file, a.out, a.lods)[0]))
    except (forge.Trouble, OSError) as e:
        sys.exit(f"ready: {e}")
    except (KeyError, IndexError, TypeError, ValueError, struct.error, RecursionError) as e:
        sys.exit(f"ready: {a.file} is broken ({type(e).__name__}: {e}). Export it again")


if __name__ == "__main__":
    main()
