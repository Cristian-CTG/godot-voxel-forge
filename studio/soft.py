"""Characters and things with skin, in low poly or as a drawing with a line of ink: a Python file that describes them, and native/soft that builds them.

python3 studio/soft.py piece.py                      four views, and what to fix
python3 studio/soft.py piece.py --look head          the head every 30 degrees and from above. Also: looks, clips
python3 studio/soft.py piece.py --style lowpoly --save piece.glb --library clips.glb"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import forge

KIT = Path(__file__).resolve().parents[1]
STYLES, LOOKS = ("toon", "lowpoly"), ("sheet", "head", "looks", "clips", "joints", "faults")
Trouble = forge.Trouble


def build(piece, save=None, style=None, look=None, clip=None, size=None, library=None, still=False, fine=None, near=None):
    """(what was found, the picture)"""
    piece = Path(piece).resolve()
    if not piece.is_file():
        raise Trouble(f"No such file: {piece}")
    if piece.suffix != ".py":
        raise Trouble("the piece is a Python file with build(). Start from examples/gnome.py")
    library = library or os.environ.get("VOXEL_FORGE_CLIPS")
    if library and not Path(library).expanduser().is_file():
        raise Trouble(f"No such library of clips: {library}")
    size = int(size or (1024 if save else 512))      # to look, a small drawing is enough
    exe = forge.tool("soft")
    with tempfile.TemporaryDirectory(prefix="soft-") as d:
        d = Path(d)
        # the piece is a program: it runs apart, and cannot stop the server
        try:
            r = subprocess.run([sys.executable, str(KIT / "soft/describe.py"), str(piece), str(d / "piece.json")], capture_output=True, text=True, errors="replace", timeout=120, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise Trouble(f"{piece.name} took more than two minutes, and was stopped")
        if not (d / "piece.json").is_file():
            raise Trouble(f"{piece.name} ended before it was read: " + (r.stderr or r.stdout)[-600:])
        with open(d / "piece.json", encoding="utf-8") as f:
            if f.read(12) == '{"ok": false':
                f.seek(0)
                return json.load(f), None
        said = forge.run(exe, d / "piece.json", "--size", size, "--picture", d / "sheet.png", *(["--out", d / "out.glb"] if save else []), *(["--still"] if still else []), *(["--fine", fine] if fine is not None else []),
                         *(x for k, v in (("--style", style), ("--look", look), ("--clip", clip), ("--near", near), ("--library", Path(library).expanduser().resolve() if library else None)) if v for x in (k, v)))
        if save:
            Path(save).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(d / "out.glb", save)
        return said, (d / "sheet.png").read_bytes()


def tell(name, s, save=None):
    """The report, in the words of show"""
    if not s["ok"]:
        return s["text"]
    w, deep, tall = s["size"]
    n = sum(s["triangles"].values())
    lines = [f"{name}: {str(len(s['fix'])) + ' TO FIX' if s['fix'] else 'OK'}", f"{w:.2f} x {tall:.2f} x {deep:.2f} m (wide, tall, deep), {n} triangles" + (f", {s['line']} of them the line of ink" if s["line"] else "") + f", drawing of {s['drawing'][0]} x {s['drawing'][1]}, {s['bones']} bones"]
    lines.append(f"As it was written it has {s['was']}, without line. {s['unseen']} are never seen and {s['joined']} change nothing: they were left out")
    lines += [f"FIX: {f}" for f in s["fix"]]
    lines += [f"Note: {x}" for x in s["notes"]]
    lines.append("The heaviest parts: " + ", ".join(f"{k} {v}" for k, v in s["parts"][:8]))
    if s["clips"]:
        lines.append("Clips: " + ", ".join(f"{k} {v:.1f} s" for k, v in s["clips"].items()))
    if s["lent"]:
        lines.append(f"Made here, because no library was given: {', '.join(s['lent'])}")
    if s["lack"]:
        lines.append(f"Without making: {', '.join(s['lack'])}. They come from a library: give its .glb in library")
    if s["looks"]:
        lines.append("Expressions: " + ", ".join(s["looks"]))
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
    p.add_argument("--near", help="with --clip: this bone from near in each moment, from three sides. Small faults of a shoulder or a hand are not seen in the whole figure")
    p.add_argument("--library", help="a .glb with clips of a humanoid")
    p.add_argument("--still", action="store_true", help="without clips, while the shape is being made")
    p.add_argument("--fine", type=float, help="millimetres that the shape may change to save triangles. 0: as it was written. Usual: 2 for each metre of height")
    p.add_argument("--out", default="sheet.png")
    a = p.parse_args()
    t = time.time()
    try:
        said, pic = build(a.piece, a.save, a.style, a.look, a.clip, a.size, a.library, a.still, a.fine, a.near)
    except (Trouble, subprocess.TimeoutExpired) as e:
        sys.exit(str(e))
    print(tell(Path(a.piece).name, said, a.save) + f"\n({time.time() - t:.2f} s)")
    if pic:
        Path(a.out).write_bytes(pic)
        print(f"Picture: {a.out}")
    sys.exit(0 if said["ok"] and not said["fix"] else 1)


if __name__ == "__main__":
    main()
