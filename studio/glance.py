"""Any .glb seen and checked without Godot: native/glance stays open and answers the same questions. Godot is still there for what only it has.

Who answers: glance if it is built, or Godot. The argument engine (or VOXEL_FORGE_ENGINE) chooses: glance or godot."""
import os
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
