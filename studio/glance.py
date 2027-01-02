"""Any .glb seen and checked without Godot: native/glance stays open and answers the same questions. Godot is still there for what only it has.

Who answers: glance if it is built, or Godot. The argument engine (or VOXEL_FORGE_ENGINE) chooses: glance or godot."""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import forge
import plain

ENGINES = ("glance", "godot")
VIEWS = plain.VIEWS
NAMES = ("front", "left", "back", "3/4")
ONLY_GODOT = ("reference", "set", "smooth", "uv")      # what show can be asked, and only Godot does
BUILD = f"build native/glance (cargo build --release in {forge.KIT / 'native/glance'})"


def is_it(path):
    return str(path).lower().endswith(".glb")


def lacks(a):
    """What is asked of show that only Godot can do, or None"""
    for k in ONLY_GODOT:
        if a.get(k):
            return k
    for k, fine in (("view", ("sheet", *VIEWS)), ("mode", ("shaded", "clay")), ("light", ("studio",))):
        if a.get(k) and a[k] not in fine:
            return f"{k} {a[k]}"
    return "times without clip" if a.get("times") and not a.get("clip") else None


def chosen(want, lack, built, godot):
    """True: glance answers. False: Godot does. want: the engine that was asked, if any. godot() fails if there is none"""
    want = want or os.environ.get("VOXEL_FORGE_ENGINE")
    if want and want not in ENGINES:
        raise forge.Trouble(f"engine can be: {', '.join(ENGINES)}, and it is {want}")
    if want == "godot":
        return False
    if built and not lack:
        return True
    if want:
        raise forge.Trouble(f"glance does not have {lack}: only Godot does (engine: godot)" if built else f"glance is not built: {BUILD}")
    try:
        godot()
    except Exception as e:
        raise forge.Trouble((f"Only Godot has {lack} for a .glb" if built else f"To see a .glb there are two ways: {BUILD}, or have Godot") + f". {e}")
    return False


def bare(home):
    """A project with nothing inside, for Godot to open a .glb that is in none"""
    d = home / "bare"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "project.godot"
    if not f.is_file():
        f.write_text('config_version=5\n\n[application]\n\nconfig/name="Bare"\nconfig/features=PackedStringArray("4.8", "Forward Plus")\n', encoding="utf-8")
    return d


def metres(v):
    """As Godot says it: small things in centimetres"""
    k, unit = (100, "cm") if max(v) < 1 else (1, "m")
    return " x ".join(f"{c * k:.{1 if k > 1 else 2}f}" for c in v) + f" {unit} (wide, tall, deep)"


def place(p):
    return "({:.3f}, {:.3f}, {:.3f})".format(*p)


class Glance(plain.Plain):
    program = mark = "glance"

    def show(self, a):
        """(text, picture, ok) of show. As with Godot, what has something to fix has been seen, and is not a failure"""
        began, out = time.time(), self.dir / "show.png"
        out.unlink(missing_ok=True)
        kind, clip = a.get("view") or "sheet", a.get("clip")
        ask = {"out": str(out), **{k: a[k] for k in ("only", "focus") if a.get(k)}, **({"how": "clay"} if a.get("mode") == "clay" else {})}
        if clip:
            got = self.ask({**ask, "op": "film", "clip": clip, **({"times": a["times"]} if a.get("times") else {}), **({"views": VIEWS[kind]} if kind != "sheet" else {})})
        else:
            views = [[n, *v] for n, v in zip(NAMES, VIEWS["sheet"])] + ([["top", *VIEWS["top"][0]]] if a.get("top") else []) if kind == "sheet" else [[kind.replace("_", " "), *VIEWS[kind][0]]]
            got = self.ask({**ask, "op": "show", "views": views})
        if not got["ok"]:
            return got["text"], None, False
        fix, more, move = got["fix"], list(got["more"]), got.get("motion")
        if move and move["sinks"]:
            more.insert(0, f"it sinks {move['low'] * -100:.1f} cm into the ground, at {move['when']:.2f} s")
        bad = len(fix) + len(more)
        lines = [f"{self.piece.name}: {f'{bad} TO FIX' if bad else 'OK'}", f"{metres(got['size'])}, {got['triangles']} triangles, {len(got['parts'])} meshes, {got['materials']} materials. Seen without any engine", f"From {place(got['from'])} to {place(got['to'])}"]
        lines += [f"FIX {i + 1}: {f['text']}" for i, f in enumerate(fix[:20])] + ([f"And {len(fix) - 20} more like them"] if len(fix) > 20 else []) + [f"FIX: {t}" for t in more]
        if fix and not clip and not a.get("only") and not a.get("focus"):
            lines.append("Below, each one from near, in that order" + (" (the first 8)" if len(fix) > 8 else ""))
        if move:
            lines.append(f"{clip}: {move['long']:.2f} s. Its lowest point goes from {move['low'] * 100:.1f} to {move['high'] * 100:.1f} cm" + (". Its end joins its beginning" if move["repeats"] and move["jump"] is None else ""))
        elif got["clips"]:
            lines.append("Clips: " + ", ".join(f"{c['name']} {c['long']:.1f} s" for c in got["clips"]))
        if got["shapes"]:
            lines.append("Shape keys: " + ", ".join(got["shapes"]))
        lines += ["Note: " + n for n in got["notes"]]
        lines.append("LOOK for what is not measured: proportions, holes, parts that hang in the air or go through another, and the light of your game")
        return "\n".join(lines) + f"\n({time.time() - began:.1f} s)", out.read_bytes(), True


# --- compare and voxelize without Godot ------------------------------------------------------------------------------

def figure(sight, ask, into):
    """The figure of a picture, as native/sight finds it: the file that glance reads"""
    ask = {k: v for k, v in ask.items() if v}
    r = subprocess.run(sight, input=json.dumps({**ask, "op": "figure", "out": str(into)}), capture_output=True, text=True, encoding="utf-8", timeout=90)
    try:
        got = json.loads(r.stdout)
    except ValueError:
        raise forge.Trouble("sight stopped without answering: " + (r.stderr.strip()[-600:] or f"exit {r.returncode}"))
    if not got["ok"]:
        raise forge.Trouble(f"{Path(ask['reference']).name}: {got['text']}")
    return str(into)


def bands(rows, many=10):
    """As _bands of studio.gd: neighbouring rows are joined, always the two most alike, until there are few"""
    size, out = max(1, len(rows) // 70), []
    for i in range(0, len(rows), size):
        q = rows[i:i + size]
        out.append([i, i + len(q), sum(p[0] for p in q) / len(q), sum(p[1] for p in q) / len(q)])
    while len(out) > 2:
        cost = lambda a, b: (abs(a[2] - b[2]) + abs(a[3] - b[3])) * (a[1] - a[0]) * (b[1] - b[0]) / (a[1] - a[0] + b[1] - b[0])
        best, at = min((cost(out[i], out[i + 1]), i) for i in range(len(out) - 1))
        if len(out) <= many and best > len(rows) * .0009:
            break
        a, b = out[at], out[at + 1]
        t = (a[1] - a[0]) / (b[1] - a[0])
        out[at:at + 2] = [[a[0], b[1], b[2] + (a[2] - b[2]) * t, b[3] + (a[3] - b[3]) * t]]
    return out


def told_view(got, name, reference, view):
    """The words of compare from a named view, as Godot says them"""
    score, k, (wide, tall), (mine_w, mine_h) = got["score"], got["k"], got["box"], got["mine"]
    lines = [f"{name} against {reference}, {view} view: the outlines match {score * 100:.0f} %. " + ("Very close: go on to joints, colour and details" if score > .94 else "Close: fix the largest differences" if score > .85 else "Far: the large shapes come first")]
    if got["found"]:
        yaw, up, fov, other = got["found"]
        lines.append(f"The camera of the reference looks like: turned {abs(yaw):.0f} degrees to the {'left of the piece' if yaw > 0 else 'right of the piece'}, {up:.0f} degrees from above, lens of {fov:.0f} degrees")
        if other is not None:
            lines.append(f"CAREFUL: from about {abs(other):.0f} degrees to the {'left' if other > 0 else 'right'} it looks almost the same. Check in the picture that it is not the other side")
    else:
        lines.append(f"Reference {wide / k:.3f} wide x {tall / k:.3f} tall m; yours {mine_w / k:.3f} x {mine_h / k:.3f}" + ("" if got["given"] else ". The height of the reference was not given, so yours was taken"))
        a, b, ref_tall = got["ref_rows"], got["rows"], got["ref_tall"]
        rows = [[(b[y][s] * len(b) / k - a[y][s] * len(a) / k) / ref_tall for s in (0, 1)] for y in range(min(len(a), len(b)))]
        bad = []
        for q in bands(rows):
            for side in (0, 1):
                d = q[2 + side] * ref_tall
                if abs(d) > ref_tall * .012 and q[1] - q[0] > len(rows) * .015:
                    bad.append((abs(d) * (q[1] - q[0]), f"  {q[0] / k:.2f}-{q[1] / k:.2f} m high, {('left', 'right')[side]} edge: {abs(d) * 100:.1f} cm {'too far out' if (d < 0) == (side == 0) else 'too far in'}"))
        if bad:
            lines.append("Largest differences of the outline first (left and right as in the picture):")
            lines += [q for _, q in sorted(bad, key=lambda q: -q[0])[:8]]
        else:
            lines.append(f"No edge of the outline is off by more than {ref_tall * 1.2:.1f} cm")
    lines.append("Red: the reference has it and yours does not. Blue: yours has it and the reference does not. The outline says nothing about depth or about what is inside it")
    return lines


def told_cameras(refs, names, zoned):
    """The words of compare through the camera of each reference: only the outline"""
    lines = []
    for got, name in zip(refs, names):
        if got["moved"] > .01:
            lines.append(f"{name}: your piece was moved {got['moved'] * 100:.0f} cm to lay it over the picture (its origin is not that of the marks). That is not a fault of its shape")
        off = got["size_off"] - 1
        if abs(off) > .03:
            lines.append(f"{name}: and seen {abs(off) * 100:.0f} % {'larger' if off > 0 else 'smaller'}, to compare only its shape. Is its total height the one you gave as tall?")
        lines.append(f"{name}: outline {got['score'] * 100:.0f} % (through its camera)" + (". Only that part of the picture" if zoned else ""))
        if got["score"] < .8:
            lines.append("  TOO FAR FOR THE NUMBERS TO MEAN ANYTHING (less than 80 %). Look at YOUR EDGES ON THE REFERENCE. Is it turned? Then the camera is wrong: correct its marks. If not, its large proportions are wrong or a large part is missing")
        if got["shade"]:
            lines.append("  Some of what is missing looks like a shadow on the ground and was not counted")
        lines += [f"  Around pixel {z['at']}: {'missing' if z['kind'] == 'missing' else 'too much'}, {z['share'] * 100:.1f} % of the outline" for z in got["zones"]]
    lines.append("Only the outline was compared. For colour, light and what is inside use critique (it needs no Godot either), or compare with engine: godot where Godot is")
    return lines


def compare(sight, piece, paths, ask, cams=None):
    """(text, picture, ok) of compare, for a .glb or a .json. cams: for each picture, what measure or camera kept. None: from ask["view"]"""
    began = time.time()
    seen = piece
    with tempfile.TemporaryDirectory(prefix="against-") as d:
        d = Path(d)
        if piece.suffix.lower() == ".json":
            seen = d / "piece.glb"
            forge.run(forge.tool("forge"), "export", piece, seen, "--most", 100000000, "--side", 8192)
        s = Glance(seen)
        try:
            what = {"op": "against", "out": str(d / "against.png"), **({"only": ask["only"]} if ask.get("only") else {})}
            wanted = {k: ask.get(k) for k in ("limit", "figure")}
            if cams:
                what["refs"] = [{"figure": figure(sight, {**wanted, "reference": str(p)}, d / f"{i}.figure"), "cam": c, "full": c["pixels"], "pixels_per_metre": c["raw"][1], **({"zone": ask["zone"]} if ask.get("zone") else {})} for i, (p, c) in enumerate(zip(paths, cams))]
            else:
                what.update(figure=figure(sight, {**wanted, "reference": str(paths[0]), "crop": ask.get("crop")}, d / "0.figure"), view=ask.get("view") or "front", tall=ask.get("tall"), wide=ask.get("wide"))
            got = s.ask({k: v for k, v in what.items() if v is not None})
            if not got["ok"]:
                return got["text"], None, False
            pic = (d / "against.png").read_bytes()
        finally:
            s.end()
    lines = told_cameras(got["refs"], [p.name for p in paths], bool(ask.get("zone"))) if cams else told_view(got, piece.name, paths[0].name, what["view"])
    return "\n".join(lines) + f"\nSeen without any engine\n({time.time() - began:.1f} s)", pic, True


def boxes_of(plan, name):
    """The file of cubes.gd (what voxelize writes) as a piece of forge: the same cubes in the same place, in runs along x"""
    wide, _, deep = plan["size"]
    do = []
    for y, floor in enumerate(plan["floors"]):
        for z, row in enumerate(floor.split("/")):
            x = 0
            while x < len(row):
                n = 1
                while x + n < len(row) and row[x + n] == row[x]:
                    n += 1
                if row[x] != ".":
                    a = [x - wide // 2, y, z - deep // 2]
                    do.append(["box", a, [a[0] + n, y + 1, a[2] + 1], plan["colours"][row[x]]])
                x += n
    return {"name": name, "cube": plan["cube"], "parts": [{"name": "cubes", "do": do}]}


def cubes(voxelize, mesh, out, name, ask):
    """mesh (.glb, .gltf) into cubes without Godot. Writes out (.glb) and returns (what voxelize counted, the file of cubes.gd as text)"""
    with tempfile.TemporaryDirectory(prefix="cubes-") as d:
        d = Path(d)
        s = Glance(mesh)
        try:
            got = s.ask({**ask, "op": "mesh", "into": str(d / "mesh.bin")})
        finally:
            s.end()
        if not got["ok"]:
            raise forge.Trouble(got["text"])
        n = forge.run(*voxelize, d / "mesh.bin", d / "cubes.json")
        plan = (d / "cubes.json").read_text(encoding="utf-8")
        (d / "piece.json").write_text(json.dumps(boxes_of(json.loads(plan), name)), encoding="utf-8")
        made = forge.run(forge.tool("forge"), "export", d / "piece.json", d / "out.glb")
        shutil.copyfile(d / "out.glb", out)
    return {**n, "made": made["triangles"]}, plan
