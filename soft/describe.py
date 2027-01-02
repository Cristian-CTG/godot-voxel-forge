"""Reads a piece (a Python file) and writes it as plain data for native/soft:   python3 describe.py piece.py out.json
It checks what can be said with the name of its part. The last thing it writes is {"ok": false, "text": ...} if the piece is wrong."""
import importlib.util, json, math, random, sys, traceback
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from soft import moves
from soft.shape import Body, V

HAVE = {"PAINT": {}, "BONES": {}, "LOOKS": {}, "CLIPS": {}, "HANG": {}, "HALF": set(), "FOLLOW": {}, "RIGID": set(), "GLOW": {}, "PLAIN": set(), "STROKES": [], "PATCHES": [], "STRIPES": [], "DIRT": {}, "BLUSH": [], "FRECKLES": [], "GRAIN": {}, "SHEEN": {}, "SAME": [], "UNDER": [], "LIT": set(), "ROOM": {}, "EDGES": {}, "FACETS": {}, "TAKE_OFF": set(), "FLOOR": True, "QUADS": False, "TRIS": 0, "HEAD": None, "LINE_OF_CONTACT": .0023, "STYLE": "toon"}
VIEWS = ("front", "back", "side", "right", "top")
FPS = 30


class Trouble(Exception):
    pass


def read(path):
    """What the piece does not say has its usual value"""
    sys.path.insert(0, str(Path(path).parent))
    spec = importlib.util.spec_from_file_location("piece", path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    for k, v in HAVE.items():
        if not hasattr(m, k): setattr(m, k, type(v)(v) if isinstance(v, (dict, set, list)) else v)
    if not callable(getattr(m, "build", None)): raise Trouble("the piece needs a function build() that gives {name: Body}")
    m.PAINT = {"ink": "#1f1713", "dirt": "#6d4a30", **m.PAINT}; m.PLAIN = set(m.PLAIN) | {"ink"}
    if not hasattr(m, "LINE"): m.LINE = lambda name: .004
    return m


def skeleton(bones, half=(), follow={}):
    """Every bone with its twin, in the axes of the clips: y looks back"""
    full, y = {}, lambda v, s=1: [s * v[0], -v[1], v[2]]
    for b, (p, h, t) in bones.items():
        if p and p not in full: raise Trouble(f"bone {b}: its parent {p} has to be written before it")
        if (V(h) - V(t)).length < 1e-4: raise Trouble(f"bone {b} has no length")
        full[b] = (p, y(h), y(t))
        if b.endswith(".L"): full[b[:-1] + "R"] = (p[:-1] + "R" if p and p.endswith(".L") else p, y(h, -1), y(t, -1))
    of = {}
    for b in sorted(half):
        if b not in bones or not bones[b][0]: raise Trouble(f"HALF names the bone '{b}', and it is not in BONES with a parent")
        for x in [b, b[:-1] + "R"] if b.endswith(".L") else [b]: of["Half" + x] = x; full["Half" + x] = full[x]
    share = {}
    for b, (o, k) in follow.items():
        if b not in bones or o not in bones: raise Trouble(f"FOLLOW: '{b}' and '{o}' have to be in BONES")
        if bones[b][0] != bones[o][0]: raise Trouble(f"FOLLOW: '{b}' needs the same parent as '{o}', {bones[o][0]}")
        if o in follow or not 0 <= k <= 1: raise Trouble(f"FOLLOW: '{b}' follows a bone that does not follow another, and its share goes from 0 to 1")
        for x, y in [(b, o), (b[:-1] + "R", o[:-1] + "R")] if b.endswith(".L") else [(b, o)]: of[x], share[x] = y, k
    at = {b: i for i, b in enumerate(full)}
    return at, [[b, at[p] if p else -1, h, t, at[of[b]] if b in of else -1, share.get(b, .5)] for b, (p, h, t) in full.items()]


def halve(w, half):
    """What two bones share at a joint goes to the one between them, which turns half: skinning makes a joint thin because it takes a short cut between two turns, and now each cut is half as long"""
    for h, b, p in half:
        k = min(w.get(b, 0), w.get(p, 0))
        if k > 0: w = {**w, b: w[b] - k, p: w[p] - k, h: 2 * k}
    return w


def data(name, b, at, colours, half=(), rigid=()):
    for i, c in zip(b.pid, b.c):
        if c not in colours: raise Trouble(f"{name}, part '{b.names[i]}': the colour '{c}' is not in PAINT")
    cut, weights = 0, []
    for w in b.w:
        for k in w:
            if at and k not in at: raise Trouble(f"{name}: a part follows the bone '{k}', and it is not in BONES")
        w = halve(w, half); w = sorted(((at[k], float(s)) for k, s in w.items() if s > 0), key=lambda x: -x[1]) if at else []
        if at and not w: raise Trouble(f"{name}: a point follows no bone")
        cut += len(w) > 4; t = sum(s for _, s in w[:4]); weights.append([x for k, s in w[:4] for x in (k, s / t)])
    for q, i in zip(b.f, b.pid):      # a hard plate that bends looks like rubber
        if b.names[i] in rigid and any(len(weights[k]) != 2 or weights[k][0] != weights[q[0]][0] for k in q):
            raise Trouble(f"{name}: '{b.names[i]}' is in RIGID, and its points follow more than one bone. Give the whole part to one: if none fits, make one with FOLLOW")
    return cut, {"name": name, "v": [x for p in b.v for x in p], "w": weights, "f": b.f, "c": [colours[c] for c in b.c], "soft": [int(x) for x in b.soft], "pid": b.pid, "names": b.names, "one": [b.one.get(i, -1) for i in range(len(b.names))]}


def gait(name, q, tails):
    """A walk said with the steps of each foot, as keys"""
    feet, n, keys, ss = q["gait"], max(round(q["seconds"] * FPS), 2), {}, lambda x: x * x * (3 - 2 * x)
    for f in feet:
        if f not in tails: raise Trouble(f"clip {name}: there is no bone {f}")
    for i in range(n):
        ph, k = i / n, {}
        for f, c in feet.items():
            u, (ty, tz) = (ph - c["on"]) % 1, tails[f]; most = c.get("toe", 35)
            if u < c["duty"]: v = u / c["duty"]; y, z = -c["fwd"] + (c["fwd"] + c["back"]) * v, 0; a = most * ss(max((v - .6) / .4, 0))
            else: v = (u - c["duty"]) / (1 - c["duty"]); y, z = c["back"] - (c["fwd"] + c["back"]) * ss(v), c["lift"] * math.sin(math.pi * v ** .8); a = most * (1 - ss(min(v / .75, 1))) - 10 * math.sin(math.pi * v) * (v > .5)
            r = math.radians(a); dy, dz = ty - ty * math.cos(r) + tz * math.sin(r), tz - ty * math.sin(r) - tz * math.cos(r)      # rolling over the toes keeps them on the ground
            k[f], k[f + ".loc"] = (a, 0, 0), (c.get("x", 0), y + dy, z + max(dz, 0))
            for b, (ff, deg) in (q.get("shoulder") or {}).items():
                if ff == f: k[b] = (deg * y / max(c["fwd"], c["back"]), 0, 0)
        for what, fn in (q.get("body") or {}).items(): k[what] = fn(ph)
        keys[i / FPS] = k
    return keys, n / FPS


def own(name, q, tails, plant):
    keys, long = gait(name, q, tails) if "gait" in q else (q["keys"], q["seconds"])
    return {"name": name, "keys": [[t, keys[t]] for t in sorted(keys)], "seconds": long, "base": None, "lag": {}, "loop": bool(q.get("loop")), "faced": True, "plant": plant, "ease_arms": True}


def trunk(piece, bodies):
    """How far the trunk goes ahead and aside, between hips and shoulders"""
    if moves.lack(piece.BONES): return ()
    lo, hi = piece.BONES["UpperLeg.L"][1][2], piece.BONES["UpperArm.L"][1][2]
    def own(b):      # a beard too, and not an arm
        while b and b not in ("Body", "Abdomen", "Torso", "Chest", "Head"): b = piece.BONES.get(b, ("",))[0] if not b.startswith(("Shoulder", "UpperArm", "UpperLeg")) else ""
        return b and b not in piece.HANG
    keep = {b: bool(own(b)) for b in piece.BONES}; hang = {b for b in piece.HANG if piece.BONES[b][0] == "Body"}      # what hangs from the belt moves aside
    l = [p for b in bodies.values() for p, w in zip(b.v, b.w) if w and keep.get(max(w, key=w.get)) and max(w, key=w.get) not in hang and lo < p[2] < hi]
    return (max(p[1] for p in l), max(abs(p[0]) for p in l)) if l else ()


def clips(piece, bones, size=()):
    tails = {b: (t[1] - h[1], t[2] - h[2]) for b, _, h, t, *_ in bones}; out = []
    for name, q in piece.CLIPS.items():
        k = {"name": name, **{x: q[x] for x in ("back", "face", "open") if q.get(x) is not None}, "loop": bool(q.get("loop", "gait" in q)), "faced": "face" in q}
        plant = bool(piece.FLOOR and q.get("plant", True))
        if "from" in q:
            k.update({"from": q["from"], "plant": plant})
            # without the library it is made here, if it is one of those that are known
            if name in moves.ALL and not moves.lack(piece.BONES): k["own"] = own(name, moves.move(name, piece.BONES, *size), tails, plant)
        elif "move" in q:
            if q["move"] not in moves.ALL: raise Trouble(f"clip {name}: there is no move '{q['move']}'. There are: {', '.join(moves.ALL)}")
            if moves.lack(piece.BONES): raise Trouble(f"clip {name}: a move needs the bones of a person. Missing: {', '.join(moves.lack(piece.BONES))}")
            mine = own(name, moves.move(q["move"], piece.BONES, *size), tails, plant); k.update({**mine, "loop": bool(q.get("loop", mine["loop"]))})
        elif "gait" in q or "keys" in q:
            keys, long = gait(name, q, tails) if "gait" in q else (q["keys"], q["seconds"])
            if not long > 0: raise Trouble(f"clip {name}: seconds has to be more than 0")
            base = q.get("base"); base = [base, -1] if isinstance(base, str) else list(base) if base else None
            if base and base[0] not in [c["name"] for c in out]: raise Trouble(f"clip {name}: its base '{base[0]}' has to be written before it")
            k.update(keys=[[t, keys[t]] for t in sorted(keys)], seconds=long, base=base, lag=q.get("lag") or {})
        else: raise Trouble(f"clip {name}: it needs move, from, gait or keys")
        out.append(k)
    return out


def smooth(pts):
    """Few points, drawn as one curve"""
    P = [tuple(p) for p in pts]
    if len(P) < 3 or P[0] == P[-1]: return P
    Q, out = [tuple(2 * a - b for a, b in zip(P[0], P[1])), *P, tuple(2 * a - b for a, b in zip(P[-1], P[-2]))], []
    for i in range(1, len(Q) - 2):
        for t in (0, .25, .5, .75): out.append([.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(*Q[i - 1:i + 3])])
    return out + [P[-1]]


def describe(path):
    piece = read(path); at, bones = skeleton(piece.BONES, piece.HALF, piece.FOLLOW); half = [(n, bones[o][0], bones[p][0]) for n, p, _, _, o, _ in bones if o >= 0 and n not in piece.BONES and n[:-1] + "L" not in piece.BONES]; colours = {c: i for i, c in enumerate(piece.PAINT)}
    ink = lambda c, where: colours[c] if c in colours else miss(c, where)
    def miss(c, where): raise Trouble(f"{where} names the colour '{c}', and it is not in PAINT")
    def side(v, where):
        if v not in VIEWS: raise Trouble(f"{where}: '{v}' is not a view. There are: {', '.join(VIEWS)}")
        return VIEWS.index(v)
    def tint(h, where):
        try: return [int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        except (ValueError, AttributeError): raise Trouble(f"{where}: '{h}' is not a colour. It is written #rrggbb")
    made = piece.build(); made = made if isinstance(made, dict) else {"body": made}
    if callable(getattr(piece, "face", None)): made["face"] = piece.face()
    if piece.CLIPS and not bones: raise Trouble("CLIPS need BONES")
    if len(piece.PLAIN) > 32: raise Trouble("PLAIN can have 32 colours at most")
    bodies, cut = [], 0
    for n, b in made.items():
        if not isinstance(b, Body) or not b.f: raise Trouble(f"{n} is empty")
        c, d = data(n, b, at, colours, half, piece.RIGID); cut += c
        # what swings has no line where it touches the rest
        first = {}
        for q, i in zip(b.f, b.pid): first.setdefault(i, max(b.w[q[0]], key=b.w[q[0]].get) if b.w[q[0]] else "")
        hooks = list(piece.HANG); d["swing"] = [next((h + 1 for h, k in enumerate(hooks) if first.get(i, "").startswith(k.split(".")[0].rstrip("0123456789"))), 0) for i in range(len(b.names))]
        d["line"] = [float(piece.LINE(p)) for p in b.names]; d["room"] = [float(piece.ROOM.get(p, 1)) for p in b.names]; d["edge"], d["facet"] = ([float(k.get(p, k.get("*", 0))) for p in b.names] for k in (piece.EDGES, piece.FACETS)); d["off"] = n in piece.TAKE_OFF; bodies.append(d)
    looks = []
    for k, q in piece.LOOKS.items() if "face" in made else ():
        b = piece.face(**q)
        if len(b.v) != len(made["face"].v): raise Trouble(f"expression {k}: it has {len(b.v)} points and the calm face {len(made['face'].v)}. Every expression needs the same points in the same order")
        looks.append([k, [x for p in b.v for x in p]])
    def axis(a):
        if a in ("x", "f", "z"): return [0, 0, 0], [float(a == k) for k in "xfz"], False
        if a not in piece.BONES: raise Trouble(f"STRIPES: '{a}' is not x, f, z nor a bone")
        _, h, t = piece.BONES[a]; return list(h), list((V(t) - V(h)).normalized()), a.endswith(".L")
    rnd = random.Random(7)
    hang = [[at[x], *piece.HANG[b]] for b in piece.HANG if b in at or miss_bone(b) for x in ([b, b[:-1] + "R"] if b.endswith(".L") else [b])]
    return {"ok": True, "style": piece.STYLE, "name": Path(path).stem, "paint": [tint(h, f"PAINT '{k}'") for k, h in piece.PAINT.items()], "ink": colours["ink"], "dirty": colours["dirt"], "plain": sorted(ink(c, "PLAIN") for c in piece.PLAIN), "glow": [[ink(c, "GLOW"), float(k)] for c, k in piece.GLOW.items()],
            "bodies": bodies, "looks": looks, "cut": cut, "bones": bones, "clips": clips(piece, bones, trunk(piece, made)), "hang": hang, "head": piece.HEAD, "floor": bool(piece.FLOOR), "quads": bool(piece.QUADS), "tris": piece.TRIS, "contact": piece.LINE_OF_CONTACT, "same": [sorted(s) for s in piece.SAME], "under": [sorted(s) for s in piece.UNDER], "lit": sorted(piece.LIT),
            "patches": [[n.split(), side(v, "PATCHES"), e, ink(c, "PATCHES"), b] for n, v, e, c, b in piece.PATCHES], "stripes": [[n.split(), *axis(a), lo, hi, [[s, ink(c, "STRIPES")] for s, c in bands]] for n, a, lo, hi, bands in piece.STRIPES],
            "blush": [[n.split(), side(v, "BLUSH"), m, r, tint(c, "BLUSH"), k, b] for n, v, m, r, c, k, b in piece.BLUSH],
            "freckles": [[n.split(), side(v, "FRECKLES"), [[m[0] + rnd.gauss(0, r[0]), m[1] + rnd.gauss(0, r[1]), rnd.uniform(.0006, .0012)] for _ in range(many)], tint(c, "FRECKLES")] for n, v, m, r, many, c in piece.FRECKLES],
            "strokes": [[n.split(), side(v, "STROKES"), smooth(p), w / 2000, b] for n, v, p, w, b in piece.STROKES], "dirt": [[ink(c, "DIRT"), k] for c, k in piece.DIRT.items()], "grain": [[ink(c, "GRAIN"), w] for c, w in piece.GRAIN.items()], "sheen": [[ink(c, "SHEEN"), k] for c, k in piece.SHEEN.items()]}


def miss_bone(b): raise Trouble(f"HANG names the bone '{b}', and it is not in BONES")


def main():
    path, out = sys.argv[1:3]
    try: text = json.dumps(describe(path), allow_nan=False)
    except Trouble as e: text = json.dumps({"ok": False, "text": str(e)})
    except Exception as e:      # an error of the piece, with its line
        at = [f for f in traceback.extract_tb(e.__traceback__) if Path(f.filename).resolve() == Path(path).resolve()]
        text = json.dumps({"ok": False, "text": Path(path).name + (f", line {at[-1].lineno}: {at[-1].line}\n" if at else f", line {e.lineno}: " if isinstance(e, SyntaxError) and e.lineno else ": ") + f"{type(e).__name__}: {e}" + ("" if at or isinstance(e, SyntaxError) else "\n" + traceback.format_exc()[-900:])})
    Path(out).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
