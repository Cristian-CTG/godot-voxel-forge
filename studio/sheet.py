#!/usr/bin/env python3
"""A character sheet (one picture with the front, side and back of a person on white) into the measures of a body.

    python3 studio/sheet.py sheet.png --out DIR                        # DIR/outline.json and DIR/sheet.json
    python3 studio/sheet.py sheet.png --out DIR --straight             # legs that stand apart, brought to a vertical line
    python3 studio/sheet.py sheet.png --out DIR --views back,front,side

outline.json is for soft.fit.Fit, sheet.json for soft.person.Person(sheet=...). Build native/sight first: it finds the figures."""
import argparse
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(KIT), str(KIT / "studio")]
import forge
from soft.person import Person

Trouble = forge.Trouble
VIEWS = ("front", "side", "back")
SHARES = (0.0, .12, .245, .42, .51, .6, .68, .8, .92, 1.0)      # of the way from shoulder to wrist


def figures(image, rows=200):
    """What native/sight finds: {"w", "h", "figures": [{"box": [left, right, top, bottom], "rows"}]}, in pixels"""
    ask = {"op": "sheet", "reference": str(Path(image).resolve()), "rows": rows}
    r = subprocess.run([forge.tool("sight")], input=json.dumps(ask), capture_output=True, text=True, encoding="utf-8", timeout=120)
    try:
        said = json.loads(r.stdout)
    except ValueError:
        raise Trouble("sight stopped without answering: " + (r.stderr.strip()[-600:] or f"exit {r.returncode}"))
    if not said["ok"]:
        raise Trouble(f"{image}: {said['text']}")
    found = json.loads(said["text"]) if said["text"].startswith("{") else None
    if not found or "figures" not in found:
        raise Trouble("native/sight is old. Build it again: cargo build --release in native/sight")
    return found


# --- the rows of each view ----------------------------------------------------------------------------------------------------------------

def span(q): return q[-1][1] - q[0][0]


def widest(q): return max(q, key=lambda s: s[1] - s[0])


def mirror(rows): return [[[-b, -a] for a, b in reversed(q)] for q in rows]


def shares(fig):
    """The rows of a figure in shares of its height, with 0 at the middle of the neck"""
    left, _, top, bottom = fig["box"]
    h, n = bottom - top, len(fig["rows"]) - 1
    neck = [q for q in fig["rows"][round(n * .12):round(n * .20)] if q]
    if not neck:
        raise Trouble("a figure has no ink where its neck should be. Is each view a whole person, from head to feet?")
    q = min(neck, key=span)
    axis = (q[0][0] + q[-1][1]) / 2
    return [[[(a - axis) / h, (b - axis) / h] for a, b in q] for q in fig["rows"]]


def centred(rows):
    """Front and back: the axis is the mean middle of the rows between the waist and the thighs, steadier than the neck"""
    n = len(rows) - 1
    c = [(q[0][0] + q[-1][1]) / 2 for q in rows[round(n * .55):round(n * .85) + 1] if q]
    c = sum(c) / len(c) if c else 0.0
    return [[[a - c, b - c] for a, b in q] for q in rows]


def faces_left(rows):
    """From the side: the feet point to where the person looks"""
    n = len(rows) - 1
    ankle = rows[round(n * .88)]
    feet = [q for q in rows[round(n * .96):] if q]
    if not ankle or not feet:
        return False
    a = widest(ankle)
    return statistics.median((q[0][0] + q[-1][1]) / 2 for q in feet) < (a[0] + a[1]) / 2


class Sheet:
    def __init__(s, found, views=VIEWS, straight=False):
        figs = found["figures"]
        if len(figs) != len(views):
            raise Trouble(f"{len(figs)} figures found, and {len(views)} views expected ({', '.join(views)}). Leave white paper between figures and take out text beside them, or say what there is with --views")
        if set(views) - set(VIEWS) or len(set(views)) != len(views) or not {"front", "side"} <= set(views):
            raise Trouble("--views names front, side and back, from left to right; front and side are needed")
        s.warn, s.notes, s.views = [], [], dict(zip(views, figs))
        s.tall = {v: f["box"][3] - f["box"][2] for v, f in s.views.items()}
        low, high = min(s.tall.values()), max(s.tall.values())
        if (high - low) / high > .02:
            s.warn.append(f"the figures differ {100 * (high - low) / high:.1f} % in height: draw them again at the same scale, or the depth and the back will be off")
        for v, f in s.views.items():
            if f["box"][2] == 0 or f["box"][3] >= found["h"] - 1:
                s.warn.append(f"the {v} view touches the border of the picture: it may be cut")
        mean = {v: statistics.mean(span(q) for q in f["rows"] if q) / s.tall[v] for v, f in s.views.items()}
        if mean["side"] > min(mean.values()) * 1.05:
            s.warn.append("the view taken as side is not the narrowest one: check the order, and give it with --views")
        raw = {v: shares(f) for v, f in s.views.items()}
        s.n = len(raw["front"]) - 1
        if faces_left(raw["side"]):
            raw["side"] = mirror(raw["side"])
            s.notes.append("the side view looks to the left: it was turned")
        # x to the left of the person: in front view that is the right of the picture, from behind it is the left
        s.outline = {"front": centred(raw["front"]), "side": raw["side"]}
        if "back" in raw:
            s.outline["back"] = centred(mirror(raw["back"]))
        s.crotch = s.find_crotch()
        s.middle = s.leg_middle()
        if straight:
            s.straighten()
        s.sheet = s.tables()

    # --- places ---------------------------------------------------------------------------------------------------------------------------

    def z(s, r): return 1 - r / s.n

    def row(s, z): return max(0, min(s.n, round((1 - z) * s.n)))

    def between(s, low, high): return range(s.row(high), s.row(low) + 1)

    def fronts(s): return [s.outline[v] for v in ("front", "back") if v in s.outline]

    def find_crotch(s):
        """The highest row, going down from the waist, where the legs are apart and stay apart"""
        f = s.outline["front"]
        apart = lambda r: any(b <= .004 and b > -.08 for _, b in f[r]) and any(-.004 <= a < .08 for a, _ in f[r]) and not any(a < 0 < b for a, b in f[r])
        for r in s.between(.25, .60):
            if all(apart(q) for q in range(r, min(s.n, r + s.n // 20))):
                return s.z(r)
        s.warn.append("no gap between the legs was found: the crotch is taken at 0.47 of the height. A body with a skirt or legs together needs its leg table by hand")
        return .47

    def legs(s, q):
        """The stretches of a front row that are leg, with their side: (1 or -1, inner, outer)"""
        out = []
        for g in (1, -1):
            l = [sorted((g * a, g * b)) for a, b in q]
            l = [x for x in l if x[0] > -.004 and x[0] < .085 and (x[0] + x[1]) / 2 < .125]
            if l:
                out.append((g, min(x[0] for x in l), max(x[1] for x in l)))
        return out

    def leg_middle(s):
        """For each side, the middle of its leg at each height under the crotch"""
        out = {}
        for r in s.between(.02, s.crotch - .01):
            for f in s.fronts():
                for g, a, b in s.legs(f[r]):
                    out.setdefault(g, {}).setdefault(r, []).append((a + b) / 2)
        return {g: {r: sum(v) / len(v) for r, v in m.items()} for g, m in out.items()}

    def straighten(s):
        # the line goes down from the top of the thighs: the hips stay as they are
        top = [v for m in s.middle.values() for r, v in m.items() if s.z(r) >= s.crotch - .06]
        if not top:
            s.warn.append("--straight did nothing: no legs were read")
            return
        to = sum(top) / len(top)
        for name in ("front", "back"):
            if name not in s.outline:
                continue
            rows = s.outline[name]
            for r in range(s.row(s.crotch - .01), s.n + 1):
                for g, m in s.middle.items():
                    near = m[min(m, key=lambda k: abs(k - r))]      # the boots go with the ankle
                    move = (to - near) * min(1.0, (s.crotch - s.z(r)) / .05)      # from nothing at the crotch, without a step
                    rows[r] = [[a + g * move, b + g * move] if g * (a + b) / 2 > 0 and g * (a + b) / 2 < .125 else [a, b] for a, b in rows[r]]
        s.middle = s.leg_middle()

    # --- the tables -----------------------------------------------------------------------------------------------------------------------

    def depth(s, z):
        """(back, front) of the side view at a height"""
        q = s.outline["side"][s.row(z)]
        return widest(q) if q else None

    def half(s, z):
        """Half width of what crosses the axis, in front and back"""
        got = [(b - a) / 2 for f in s.fronts() for a, b in f[s.row(z)] if a < 0 < b]
        return sum(got) / len(got) if got else None

    def arm(s, g):
        """The arm of one side in the front view: {row: (from, to)} outwards, from the armpit to the fingers. None: it is not apart from the body"""
        f = [sorted(sorted((g * a, g * b)) for a, b in q) for q in s.outline["front"]]

        def apart(r):      # the outer stretch, when there is body between it and the other side
            q = f[r]
            return q[-1] if len(q) > 1 and q[-1][0] > .07 and q[-1][1] - q[-1][0] < .09 else None

        seeds = [r for r in s.between(.55, .68) if apart(r)]
        if not seeds:
            return None
        seed = seeds[len(seeds) // 2]
        got = {seed: tuple(apart(seed))}
        for r in range(seed - 1, s.row(.82), -1):      # up to the armpit
            last, q = got[r + 1], apart(r)
            if not q or q[0] > last[1] or q[1] < last[0] or q[1] - q[0] > (last[1] - last[0]) * 1.5:
                break
            got[r] = tuple(q)
        for r in range(seed + 1, s.row(.30)):      # down to the tips; a hand opens into fingers
            last = got[r - 1]
            q = [x for x in f[r] if x[0] <= last[1] + .012 and x[1] >= last[0] - .012 and x[0] > .07 and x[1] - x[0] < .09]
            if not q:
                break
            got[r] = (min(x[0] for x in q), max(x[1] for x in q))
        return got if (max(got) - min(got)) / s.n >= .18 else None

    def read_arms(s):
        """(arm table, shoulder, elbow, wrist) with joints as (x, height), or None"""
        arms = [a for a in (s.arm(1), s.arm(-1)) if a]
        if not arms:
            return None
        reads = []
        for a in arms:
            armpit, tip = s.z(min(a)), s.z(max(a))
            mid = {r: (x + y) / 2 for r, (x, y) in a.items()}
            upper = [r for r in a if s.z(r) > armpit - (armpit - tip) * .7]      # without the hand
            zs, xs = [s.z(r) for r in upper], [mid[r] for r in upper]
            lean = statistics.linear_regression(zs, xs)
            cos = 1 / math.hypot(1, lean.slope)
            wide = lambda z: statistics.median((y - x) * cos / 2 for r, (x, y) in a.items() if abs(s.z(r) - z) <= .012) if any(abs(s.z(r) - z) <= .012 for r in a) else None
            shoulder = armpit + .045
            # the wrist is the narrowest place above the hand
            low = [s.z(r) for r in a if tip + (armpit - tip) * .18 <= s.z(r) <= tip + (armpit - tip) * .40]
            if not low:
                return None
            wrist = min(low, key=lambda z: (wide(z), z))
            at = lambda z: mid[s.row(z)] if s.row(z) in mid else lean.slope * z + lean.intercept
            elbow = shoulder - (shoulder - wrist) * .54
            reads.append((armpit, shoulder, elbow, wrist, lean.slope * shoulder + lean.intercept, at(elbow), at(wrist), wide))
        mean = lambda i: sum(x[i] for x in reads) / len(reads)
        armpit, sz, ez, wz = mean(0), mean(1), mean(2), mean(3)
        table = []
        for k in SHARES:
            z = sz + (wz - sz) * k
            got = [w for x in reads if (w := x[7](min(z, x[0] - .012))) is not None]
            if not got:
                return None
            w = sum(got) / len(got)
            if z > armpit - .012:      # inside the shoulder nothing can be seen: it swells towards the top
                w *= 1 + .25 * min(1.0, (z - armpit + .012) / max(sz - armpit, .01))
            table.append([k, w, w * 1.25])
        return table, (mean(4), sz), (mean(5), ez), (mean(6), wz)

    def tables(s):
        arms = s.read_arms()
        if arms:
            arm, shoulder, elbow, wrist = arms
        else:
            s.warn.append("the arms could not be read (they have to hang apart from the body, as an A): arm table and shoulder, elbow and wrist are the usual ones of Person. Check them by hand")
            P = Person(legs=max(.3, min(.65, s.crotch)))
            arm = [[0.0, .027, .033], [.5, .017, .021], [1.0, .011, .015]]
            shoulder, elbow, wrist = ((v[0] / P.T, v[2] / P.T) for v in (P.top, P.el, P.wr))

        # trunk: from the neck down to just under the crotch
        neck = min((z for z in (s.z(r) for r in s.between(.80, .88)) if s.half(z)), key=s.half, default=None)
        if neck is None or neck <= s.crotch + .15:
            raise Trouble("no neck was found in the front view. Is it a whole person standing, on white paper?")
        armpit = shoulder[1] - .045
        trunk, last = [], None
        zs = [s.z(r) for r in s.between(s.crotch + .04, neck)][::max(1, s.n // 100)]
        low_zs = zs[::-1]      # from low to high
        narrow = None
        for z in low_zs:
            w, d = s.half(z), s.depth(z)
            if w is None or d is None:
                continue
            if z > armpit and last is not None:      # shoulders: the arms are in the same stretch, and above them it only closes
                w = min(w, shoulder[0] * 1.08, last + (.004 if z < shoulder[1] - .01 else 0))
            last = w
            if z >= neck - .012:      # by the neck the hair is also seen: the narrowest depth is the neck
                d = min((s.depth(s.z(r)) for r in s.between(neck - .012, neck + .01) if s.depth(s.z(r))), key=lambda x: x[1] - x[0])
            trunk.append([z, w, d[0], d[1]])

        leg = []
        for z in [s.z(r) for r in s.between(.12, s.crotch + .04)][::max(1, s.n // 100)]:
            r, got, d = s.row(z), [], s.depth(z)
            for f in s.fronts():
                across = [(a, b) for a, b in f[r] if a < 0 < b]
                if across:
                    got.append((.006, (across[0][1] - across[0][0]) / 2))
                else:
                    got += [(max(.006, a), b) for _, a, b in s.legs(f[r])]
            if got and d:
                leg.append([z, sum(a for a, _ in got) / len(got), sum(b for _, b in got) / len(got), d[0], d[1]])
        if len(trunk) < 2 or len(leg) < 2:
            raise Trouble("trunk or legs could not be read. Is it a whole person standing, on white paper?")

        mids = [(s.z(r), v) for m in s.middle.values() for r, v in m.items()]
        near = lambda z: statistics.mean(v for q, v in mids if abs(q - z) <= .015) if any(abs(q - z) <= .015 for q, _ in mids) else statistics.mean([v for _, v in mids] or [.05])
        # the knee is where the leg is thinnest, a little over the middle of it
        knees = [x for x in leg if s.crotch * .55 <= x[0] <= s.crotch * .72]
        knee = min(knees, key=lambda x: x[2] - x[1])[0] if knees else s.crotch * .65
        ankle = .045
        s.notes.append("the ankle is at 0.045 of the height (shoes hide it), and the leg table stops at 0.12: under it the leg keeps that width")
        s.notes.append("how deep the arm is, and how far forward its joints are, are usual values: the side view does not show them")

        middle = lambda z: sum(s.depth(z) or (0, 0)) / 2
        sf = middle(shoulder[1])
        joints = {"shoulder": [shoulder[0], sf, shoulder[1]], "elbow": [elbow[0], sf - .004, elbow[1]], "wrist": [wrist[0], sf + .008, wrist[1]],
                  "knee": [near(knee), middle(knee), knee], "ankle": [near(.12), middle(.12), ankle]}
        cut = lambda l: [[round(float(v), 4) for v in x] for x in l]
        return {"trunk": cut(trunk), "leg": cut(leg), "arm": cut(arm), "joints": dict(zip(joints, cut(joints.values())))}

    def save(s, out):
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "outline.json").write_text(json.dumps({v: [[[round(a, 4), round(b, 4)] for a, b in q] for q in rows] for v, rows in s.outline.items()}, separators=(",", ":")) + "\n", encoding="utf-8")
        (out / "sheet.json").write_text(json.dumps(s.sheet) + "\n", encoding="utf-8")

    def report(s):
        lines = [f"{len(s.views)} figures found. From left to right:"]
        for v, f in sorted(s.views.items(), key=lambda x: x[1]["box"][0]):
            left, right, top, bottom = f["box"]
            lines.append(f"  {v}: x {left} to {right}, y {top} to {bottom}, {bottom - top} px high")
        J = s.sheet["joints"]
        lines.append(f"Crotch at {s.crotch:.3f} of the height. Joints (x, f, height): " + ", ".join(f"{k} {v}" for k, v in J.items()))
        lines.append("Front and back cannot be told apart by their shape: look that the order above is right")
        lines += [f"WARNING: {w}" for w in s.warn]
        lines += [f"Note: {n}" for n in s.notes]
        return "\n".join(lines)


def read(image, views=VIEWS, straight=False, rows=200):
    return Sheet(figures(image, rows), tuple(views), straight)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image", help="PNG, JPG or WebP")
    p.add_argument("--out", required=True, help="folder for outline.json and sheet.json")
    p.add_argument("--views", default="front,side,back", help="what each figure is, from left to right")
    p.add_argument("--straight", action="store_true", help="make the middle line of each leg a straight vertical")
    p.add_argument("--rows", type=int, default=200, help="heights at which the figures are read (40 to 1000)")
    a = p.parse_args()
    try:
        s = read(a.image, [v.strip() for v in a.views.split(",")], a.straight, a.rows)
        s.save(a.out)
    except (Trouble, OSError, subprocess.TimeoutExpired) as e:
        sys.exit(str(e))
    print(s.report())
    print(f"Saved: {Path(a.out) / 'outline.json'} and {Path(a.out) / 'sheet.json'}")


if __name__ == "__main__":
    main()
