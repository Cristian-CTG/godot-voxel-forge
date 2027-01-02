"""Characters and things with skin, in low poly or as a drawing with a line of ink: a Python file that describes them, and Blender that builds them.

python3 studio/soft.py piece.py                      four views, and what to fix
python3 studio/soft.py piece.py --look head          the head every 30 degrees and from above. Also: looks, clips
python3 studio/soft.py piece.py --style lowpoly --save piece.glb --library clips.glb"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
STYLES, LOOKS = ("toon", "lowpoly"), ("sheet", "head", "looks", "clips")


class Trouble(Exception):
    pass


def cache():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "godot-voxel-forge"


def clean():
    """Blender brings its own Python: what belongs to another one would confuse it"""
    return {**{k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME")}, "PYTHONDONTWRITEBYTECODE": "1"}


def blender():
    exe = os.environ.get("BLENDER") or shutil.which("blender")
    if not exe or not (shutil.which(exe) or Path(exe).is_file()):
        raise Trouble("this needs Blender 5 (https://www.blender.org/download). If it is installed elsewhere, give its path in BLENDER")
    return exe


def libs(exe):
    """Blender brings numpy, and the one of some Linux systems does not: then uv puts it apart, once"""
    real = Path(shutil.which(exe) or exe).resolve()
    note = cache() / "blender" / (hashlib.sha1(f"{real}{real.stat().st_mtime_ns}".encode()).hexdigest()[:16] + ".json")
    if note.is_file():
        k = json.loads(note.read_text())
        if not k["libs"] or Path(k["libs"], "numpy").is_dir():
            return k["libs"]
    r = subprocess.run([exe, "-b", "--factory-startup", "--python-expr", "import sys, bpy\ntry:\n import numpy\n n = 1\nexcept ImportError: n = 0\nprint('VF', *sys.version_info[:2], n, *bpy.app.version[:2])"], capture_output=True, text=True, timeout=120, env=clean(), stdin=subprocess.DEVNULL)
    got = next((l.split()[1:] for l in r.stdout.splitlines() if l.startswith("VF ")), None)
    if not got:
        raise Trouble("Blender did not start: " + (r.stderr or r.stdout)[-400:])
    if int(got[3]) < 5:
        raise Trouble(f"this needs Blender 5, and this one is {got[3]}.{got[4]}")
    where = ""
    if got[2] == "0":
        if not shutil.which("uv"):
            raise Trouble("this Blender has no numpy. Install uv (https://docs.astral.sh/uv), which puts it apart, or use the Blender of blender.org")
        where = str(cache() / "blender" / f"py{got[0]}.{got[1]}")
        i = subprocess.run(["uv", "pip", "install", "--quiet", "--python-version", f"{got[0]}.{got[1]}", "--only-binary", ":all:", "--target", where, "numpy"], capture_output=True, text=True, timeout=300, env=clean())
        if i.returncode:
            raise Trouble("numpy could not be brought for Blender: " + i.stderr[-400:])
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps({"libs": where}))
    return where


def build(piece, save=None, style=None, look=None, clip=None, size=None, library=None, clear=False, still=False):
    """(what Blender found, the picture)"""
    piece = Path(piece).resolve()
    if not piece.is_file():
        raise Trouble(f"No such file: {piece}")
    if piece.suffix != ".py":
        raise Trouble("the piece is a Python file with build(). Start from examples/gnome.py")
    library = library or os.environ.get("VOXEL_FORGE_CLIPS")
    if library and not Path(library).expanduser().is_file():
        raise Trouble(f"No such library of clips: {library}")
    size = int(size or (1024 if save else 512))      # to look, a small drawing is enough
    if size not in (512, 1024, 2048, 4096):
        raise Trouble("size of the drawing can be 512, 1024, 2048 or 4096")
    exe = blender()
    with tempfile.TemporaryDirectory(prefix="soft-") as d:
        d = Path(d)
        ask = {"piece": str(piece), "style": style, "out": str(d / "out.glb") if save else None, "size": size, "look": "clips" if clip else look, "clip": clip, "picture": str(d / "sheet.png"), "library": str(Path(library).expanduser().resolve()) if library else None, "clear": clear, "still": still, "libs": libs(exe), "said": str(d / "said.json")}
        (d / "ask.json").write_text(json.dumps(ask), encoding="utf-8")
        try:
            r = subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(KIT / "blender/build.py"), "--", str(d / "ask.json")], capture_output=True, text=True, errors="replace", timeout=900, env=clean(), stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise Trouble("Blender took more than 15 minutes, and was stopped")
        if not (d / "said.json").is_file():
            raise Trouble("Blender stopped: " + (r.stderr + r.stdout)[-900:])
        said = json.loads((d / "said.json").read_text(encoding="utf-8"))
        if said["ok"] and save:
            Path(save).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(d / "out.glb", save)
        pic = (d / "sheet.png").read_bytes() if (d / "sheet.png").is_file() else None
    return said, pic


def tell(name, s, save=None):
    """The report, in the words of show"""
    if not s["ok"]:
        return s["text"]
    w, deep, tall = s["size"]
    n = sum(s["triangles"].values())
    lines = [f"{name}: {str(len(s['fix'])) + ' TO FIX' if s['fix'] else 'OK'}", f"{w:.2f} x {tall:.2f} x {deep:.2f} m (wide, tall, deep), {n} triangles" + (f", {s['line']} of them the line of ink" if s["line"] else "") + f", drawing of {s['drawing'][0]} x {s['drawing'][1]}, {s['bones']} bones"]
    lines += [f"FIX: {f}" for f in s["fix"]]
    lines += [f"Note: {x}" for x in s["notes"]]
    lines.append("The heaviest parts: " + ", ".join(f"{k} {v}" for k, v in s["parts"][:8]))
    if s["clips"]:
        lines.append("Clips: " + ", ".join(f"{k} {v:.1f} s" for k, v in s["clips"].items()))
    if s["lack"]:
        lines.append(f"Without making: {', '.join(s['lack'])}. They come from a library: give its .glb in library")
    if s["looks"]:
        lines.append("Expressions: " + ", ".join(s["looks"]))
    if s["no_picture"]:
        lines.append("There is no photo, because Blender could not draw here: " + s["no_picture"].strip()[-200:])
    if save:
        lines.append(f"Saved: {save}. Look at it with show, critique and view, as any .glb")
    lines.append("LOOK for what is not measured: a head that is right from four sides can be broken between them (look: head), and a clip can have bad posture (look: clips)")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("piece")
    p.add_argument("--style", choices=STYLES)
    p.add_argument("--look", choices=LOOKS, default="sheet")
    p.add_argument("--clip", help="eight moments of this clip")
    p.add_argument("--save", help="the .glb")
    p.add_argument("--size", type=int, help="pixels of the drawing: 512 to look, 1024 to save. Also 2048 and 4096")
    p.add_argument("--library", help="a .glb with clips of a humanoid")
    p.add_argument("--clear", action="store_true", help="take arms and legs out of the body in every clip. Slow")
    p.add_argument("--still", action="store_true", help="without clips: faster, while the shape is being made")
    p.add_argument("--out", default="sheet.png")
    a = p.parse_args()
    t = time.time()
    try:
        said, pic = build(a.piece, a.save, a.style, a.look, a.clip, a.size, a.library, a.clear, a.still)
    except Trouble as e:
        sys.exit(str(e))
    print(tell(Path(a.piece).name, said, a.save) + f"\n({time.time() - t:.1f} s)")
    if pic:
        Path(a.out).write_bytes(pic)
        print(f"Picture: {a.out}")
    sys.exit(0 if said["ok"] and not said["fix"] else 1)


if __name__ == "__main__":
    main()
