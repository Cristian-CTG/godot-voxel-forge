#!/usr/bin/env python3
"""A piece of cubes to any engine, without Godot: python3 studio/forge.py piece.json out.glb --to roblox --levels 385 180 95

piece.json is described in native/forge/SPEC.md. Every level of distance is a file of its own. It needs native/forge built
(cargo build --release), and native/simplify for the levels. Nothing else: no engine, no graphics card, no library."""
import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
# texel: pixels for each cube in the drawing. Who always blurs the drawing needs more than one
ENGINES = {"godot": {"texel": 1, "most": 1000000}, "roblox": {"texel": 4, "most": 20000}, "unity": {"texel": 1, "most": 1000000}, "unreal": {"texel": 1, "most": 1000000}, "blender": {"texel": 1, "most": 1000000}, "web": {"texel": 1, "most": 1000000}}
NOTES = {"godot": "Godot imports clips at 30 keys per second and loses fast blows: in the Import tab set Animation > FPS to 60 or more",
         "roblox": "Roblox Studio: File > Import, and Scale Unit in metres. Look there at the expressions of the face: they are shape keys, and it may leave them out",
         "unity": "Unity reads .glb with its glTFast package", "unreal": "Unreal reads .glb with Interchange", "blender": "", "web": ""}


class Trouble(Exception):
    pass


def tool(name):
    exe = KIT / "native" / name / "target/release" / (name + (".exe" if os.name == "nt" else ""))
    if not exe.is_file():
        raise Trouble(f"native/{name} is not built. Once: cargo build --release in {exe.parent.parent.parent}")
    return str(exe)


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", timeout=280)
    if r.returncode:
        raise Trouble(r.stderr.strip()[-800:])
    return json.loads(r.stdout) if r.stdout.strip() else None


def pixels(path):
    """Width and RGBA of the picture of simplify, whose rows have no filter"""
    b, at, raw, wide = Path(path).read_bytes(), 8, b"", 0
    while at < len(b):
        n, kind = struct.unpack(">I4s", b[at:at + 8])
        d = b[at + 8:at + 8 + n]
        if kind == b"IHDR":
            wide = struct.unpack(">I", d[:4])[0]
        elif kind == b"IDAT":
            raw += d
        at += 12 + n
    raw, row = zlib.decompress(raw), wide * 4 + 1
    if any(raw[i] for i in range(0, len(raw), row)):
        raise Trouble("simplify wrote a picture that cannot be read here")
    return wide, len(raw) // row, b"".join(raw[i + 1:i + row] for i in range(0, len(raw), row))


def fewer(piece, boxes, keep, d):
    """The same piece in that many boxes, made by simplify"""
    frames, parts = [], []
    for p in piece["parts"]:
        if "put" not in p:
            raise Trouble(f"part '{p['name']}' is already made of boxes: levels need its cubes")
        put = [p["put"][i:i + 3] for i in range(0, 12, 3)]
        if not all(any(c) for c in put[:3]):
            raise Trouble(f"part '{p['name']}': put has a column of zeros, so its cubes have no size")
        size = sum(v * v for v in put[0]) ** .5
        turn, at = [[v / size for v in c] for c in put[:3]], put[3]
        k = next((i for i, f in enumerate(frames) if all(abs(sum(a * b for a, b in zip(f[x], turn[y])) - 0) < 1e-4 for x in range(3) for y in range(3) if x != y) and all(sum(a * b for a, b in zip(f[x], turn[x])) > 0 for x in range(3))), None)
        if k is None:
            k = len(frames)
            frames.append([[v / sum(w * w for w in c) ** .5 for v in c] for c in turn])
        f = frames[k]      # parts that turned the same way are measured together: simplify sees which faces would flicker
        c = p["cells"]
        parts.append({"name": p["name"], "size": size, "grain": .5, "frame": k, "move": [sum(a * b for a, b in zip(f[x], turn[x])) for x in range(3)] + [sum(a * b for a, b in zip(f[x], at)) for x in range(3)],
                      "cells": [[c[i], c[i + 1], c[i + 2], 0, *c[i + 3:i + 9]] for i in range(0, len(c), 9)]})
    (d / "ask.json").write_text(json.dumps({"parts": parts, "boxes": boxes, **({"keep": keep} if keep else {}), "picture": str(d / "drawing.png"), "save": str(d / "boxes.json")}))
    got = run(tool("simplify"), d / "ask.json")
    wide, high, ink = pixels(d / "drawing.png")
    out = []
    for p, q, o in zip(piece["parts"], json.loads((d / "boxes.json").read_text(encoding="utf-8"))["parts"], parts):
        f = frames[o["frame"]]
        world = lambda v: [sum(f[x][i] * v[x] for x in range(3)) for i in range(3)]
        boxed = []
        for a in q["faces"]:
            x, y, w, h = (round(v * n) for v, n in zip(a["uv"], (wide, high, wide, high)))
            at = [((y + j) * wide + x + i) * 4 for j in range(h) for i in range(w)]
            boxed.append({"at": [v for c in a["at"] for v in world(c)], "n": world(a["n"]), "wide": w, "high": h, "inks": [(ink[i] << 16) + (ink[i + 1] << 8) + ink[i + 2] + (1 << 24 if ink[i + 3] == 255 else 0) for i in at]})
        out.append({"name": p["name"], "bone": p["bone"], "boxed": boxed})
    return {**piece, "parts": out}, got


def export(source, out, to="godot", levels=(), keep=(), loose=False, scale=1.0, texel=None, picture=None):
    """Returns the lines to tell. out: the .glb of the whole piece; its levels go next to it, _1, _2..."""
    if to not in ENGINES:
        raise Trouble("to can be: " + ", ".join(ENGINES))
    out, rule = Path(out), ENGINES[to]
    if out.suffix != ".glb":
        raise Trouble("the file to write has to end in .glb")
    more = ["--texel", texel or rule["texel"], "--most", rule["most"], "--scale", scale] + (["--loose"] if loose else [])
    lines, files = [], []
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        todo = [(out, source, None)]
        if levels:
            run(tool("forge"), "expand", source, d / "whole.json")
            piece = json.loads((d / "whole.json").read_text(encoding="utf-8"))
            for i, n in enumerate(levels, 1):
                less, got = fewer(piece, n, list(keep), d)
                (d / f"{i}.json").write_text(json.dumps(less))
                todo.append((out.with_name(f"{out.stem}_{i}.glb"), d / f"{i}.json", got))
        for path, piece, got in todo:
            n = run(tool("forge"), "export", piece, path, *more)
            files.append(path)
            lines.append(f"{path.name}: {n['triangles']} triangles in {len(n['meshes'])} mesh{'es' if len(n['meshes']) > 1 else ''}, drawing of {n['drawing'][0]} x {n['drawing'][1]}, {n['bytes'] / 1e6:.1f} MB" + (f". {got['boxes']} boxes, {got['outline'] * 100:.0f} % of the outline" if got else ""))
            if got is None:
                first = n
        if picture:
            run(tool("forge"), "draw", source, picture)
    lines.append(f"{first['bones']} bones. Clips: {', '.join(first['clips']) or 'none'}. Expressions: {', '.join(first['expressions']) or 'none'}")
    if NOTES[to]:
        lines.append(NOTES[to])
    return lines, files


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("piece")
    p.add_argument("out")
    p.add_argument("--to", choices=ENGINES, default="godot")
    p.add_argument("--levels", nargs="+", type=int, default=[], help="boxes of each level of distance, from near to far")
    p.add_argument("--keep", nargs="+", default=[], help="parts that deserve more boxes")
    p.add_argument("--loose", action="store_true", help="one mesh for each part")
    p.add_argument("--scale", type=float, default=1.0, help="units of the game in a metre")
    p.add_argument("--texel", type=int, help="pixels for each cube in the drawing")
    p.add_argument("--picture", help="a photo of the piece, from four sides")
    a = p.parse_args()
    try:
        print("\n".join(export(a.piece, a.out, a.to, a.levels, a.keep, a.loose, a.scale, a.texel, a.picture)[0]))
    except (Trouble, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
