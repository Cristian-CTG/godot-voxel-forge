"""Makes the outline of a dressed person the one of its drawing.

    FIT = Fit(json.loads(...), P)          # {"front": rows, "side": rows, "back": rows}
    def build(): ...; FIT.learn([b, eyes]); return FIT(b)
    def face(**k): ...; return FIT(b)      # the same move, learnt once: eyes stay on the face

Rows go from the top of the head to the ground, all at the same distance. Each one is the list of stretches [from, to] that the figure covers, in shares of its height:
in front and back, x to the left of the person; from the side, towards its front.
It compares stretch with stretch at each height, and moves the points between its two ends in proportion. Body, clothes and hair at one place move together, so nothing comes out.
skip: zones that stay as they are (trunk, shoulder, arm, leg), when a garment there is wider than the body: pulled to one line, the skin under its edge gets dents.
It is the last step: the proportions have to be right before (Person(sheet=...)), because it pulls and does not model."""
import math
from .shape import V

ARM = ("UpperArm", "LowerArm", "Wrist", "Index", "Middle", "Ring", "Pinky", "Thumb")


class Fit:
    def __init__(s, outline, P, hair=("hair",), skip=(), rounds=8, most=.02):
        odd = {"front", "side"} - set(outline)
        if odd: raise ValueError(f"Fit: the outline lacks {', '.join(sorted(odd))}")
        s.hair, s.skip = set(hair), set(skip); s.T, s.chin, s.crotch, s.rounds, s.most, s.steps = P.T, P.chin / P.T, P.crotch / P.T, rounds, most, []
        s.n = len(outline["front"]) - 1; s.armpit = P.at_trunk(.70) / P.T; s.neck = P.at_trunk(1.0) / P.T
        s.faces = [outline["front"]] + ([outline["back"]] if "back" in outline else []); s.side = outline["side"]

    def kind(s, p, w, hair=False):
        share = lambda *names: sum(k for b, k in w.items() if b.startswith(names))
        if share("Neck") > 0: return ""
        if share("Head") > .5: return "head" if hair else ""      # a face is not pulled: eyes and mouth would sink in it. It has its own measures in Person
        if p.z / s.T > s.armpit: return "shoulder"
        if share(*ARM) > .5: return "arm"
        return "leg" if p.z / s.T < s.crotch - .012 else "trunk"

    # --- what the drawing says ------------------------------------------------------------------------------------------------------------
    def aim(s, kind, axis, r):
        z = 1 - r / s.n
        if axis == "y":
            q = s.side[r]
            if not q or kind == "body" and z > s.neck - .02: return None
            if kind == "head": return [q[0][0], q[-1][1]] if z > s.chin - .01 else None
            return max(q, key=lambda x: x[1] - x[0]) if z > .13 else [q[0][0], q[-1][1]]
        if kind == "head": l = [[f[r][0][0], f[r][-1][1]] for f in s.faces if f[r]]; return [sum(x[i] for x in l) / len(l) for i in (0, 1)] if l and z > s.chin - .01 else None
        got = []
        for f in s.faces:
            q = f[r]
            if not q: continue
            if kind == "trunk": got += [[0, (x[1] - x[0]) / 2] for x in q if x[0] < 0 < x[1]]
            elif kind == "shoulder": got += [[0, (q[-1][1] - q[0][0]) / 2]] if z < s.neck - .025 else []
            else:
                for g in (1, -1):
                    l = [sorted((g * x[0], g * x[1])) for x in q]; l = [x for x in l if x[0] > -.002]
                    l = [x for x in l if (x[0] > .07 and (x[0] + x[1]) / 2 > (.16 if z < s.crotch + .06 else .09) if kind == "arm" else x[0] < .085 and (x[0] + x[1]) / 2 < .125)]
                    if l: got.append([min(x[0] for x in l), max(x[1] for x in l)])
        return [sum(x[i] for x in got) / len(got) for i in (0, 1)] if got else None

    # --- what there is --------------------------------------------------------------------------------------------------------------------
    def now(s, bodies):
        out = {}
        for b in bodies:
            kinds = [s.kind(p, w, h) for p, w, h in zip(b.v, b.w, s.locks(b))]
            for q in b.f:
                for i, j in zip(q, q[1:] + q[:1]):
                    ki, kj = kinds[i], kinds[j]
                    if not ki or not kj or (ki == "head") != (kj == "head"): continue
                    a, c = b.v[i], b.v[j]; lo, hi = sorted((a.z, c.z))
                    for r in range(max(0, math.ceil((1 - hi / s.T) * s.n)), min(s.n, math.floor((1 - lo / s.T) * s.n)) + 1):
                        z = (1 - r / s.n) * s.T; t = (z - a.z) / (c.z - a.z) if abs(c.z - a.z) > 1e-9 else 0; p = a.lerp(c, t); h = z / s.T
                        k = ki if ki == "head" else "shoulder" if h > s.armpit else "arm" if "arm" in (ki, kj) else "leg" if h < s.crotch - .012 else "trunk"
                        for axis, x in (("x", p.x if k == "head" else abs(p.x)), ("y", p.y)):
                            if axis == "y" and k == "arm" or axis == "x" and k == "leg" and abs(p.x) < .0125 * s.T and h > s.crotch - .06: continue      # the strip between the legs is no leg
                            e = out.setdefault((k if k == "head" or axis == "x" else "body", axis), {}).setdefault(r, [9, -9]); e[0] = min(e[0], x / s.T); e[1] = max(e[1], x / s.T)
        return out

    def locks(s, b):
        """Which points are of hair, by the name of their part"""
        on = {i for q, k in zip(b.f, b.pid) if b.names[k] in s.hair for i in q}; return [i in on for i in range(len(b.v))]

    def learn(s, bodies):
        s.steps = []; bodies = [_Copy(b) for b in bodies]
        tops = [p.z / s.T for b in bodies for p, h in zip(b.v, s.locks(b)) if h]
        if tops:      # the hair ends where the drawing does
            s.steps.append({"top": max(tops)})
            for b in bodies: b.v = [s.move(s.steps[-1], p, w, h) for p, w, h in zip(b.v, b.w, s.locks(b))]
        for _ in range(s.rounds):
            have, step = s.now(bodies), {}
            for (kind, axis), rows in have.items():
                if kind in s.skip: continue
                both = {r: (e, s.aim(kind, axis, r)) for r, e in rows.items()}; both = {r: x for r, x in both.items() if 2 < r < s.n - 1 and x[1] and x[0][1] - x[0][0] > .004}
                if not both: continue
                cap = lambda x: max(-s.most, min(s.most, x)); d = {}
                for r, (e, a) in both.items(): d[r] = [e[0], e[1], 0 if kind in ("trunk", "shoulder") and axis == "x" else cap(a[0] - e[0]) * .6, cap(a[1] - e[1]) * .6]
                if kind == "head" and axis == "y":      # lower than the brow what is ahead in the drawing is the face, and not hair
                    for r in d: d[r][3] *= max(0.0, min(1.0, ((1 - r / s.n - s.chin) / (1 - s.chin) - .62) / .12))
                ks = sorted(d); table = []; soft = 7 if kind == "head" else 3
                for r in range(s.n + 1):      # smooth along the height: a point has to follow its neighbours, and not one row
                    c = min(ks, key=lambda k: abs(k - r)); near = [(k, math.exp(-((k - r) / soft) ** 2)) for k in ks if abs(k - r) <= soft * 2.5] or [(c, 1.0)]; n = sum(g for _, g in near)
                    table.append([sum(d[k][i] * g for k, g in near) / n for i in range(4)])
                step[kind, axis] = table
            # the outer side of hip and thigh is one line: where one ends the other goes on
            if ("trunk", "x") in step and ("leg", "x") in step:
                a, b_, c = step["trunk", "x"], step["leg", "x"], (1 - s.crotch + .012) * s.n
                for r in range(s.n + 1): k = max(0.0, min(1.0, (r - c + 5) / 10)); m = a[r][3] * (1 - k) + b_[r][3] * k; a[r][3] = b_[r][3] = m; b_[r][2] *= max(0.0, min(1.0, (r - c) / 8))
            s.steps.append(step)
            for b in bodies: b.v = [s.move(step, p, w, h) for p, w, h in zip(b.v, b.w, s.locks(b))]
        return s

    def move(s, step, p, w, hair):
        kind = s.kind(p, w, hair)
        if not kind: return p
        if "top" in step: c = s.chin * s.T; return V((p.x, p.y, c + (p.z - c) * (1 - s.chin) / (step["top"] - s.chin))) if kind == "head" and p.z > c else p
        out = [p.x, p.y]
        for i, axis in enumerate("xy"):
            t = step.get((kind if kind == "head" or axis == "x" else "" if kind == "arm" else "body", axis))
            if not t: continue
            r = max(0.0, min(s.n - 1e-6, (1 - p.z / s.T) * s.n)); k = int(r); lo, hi, dl, dh = (x + (y - x) * (r - k) for x, y in zip(t[k], t[k + 1])); x = out[i] / s.T; g = 1
            if axis == "x" and kind != "head": g = -1 if x < 0 else 1; x = abs(x)
            if x < 1e-7 and axis == "x" and kind != "head": continue      # the middle stays in the middle
            u = max(-.1, min(1.1, (x - lo) / max(hi - lo, 1e-4)))
            if kind == "shoulder" and axis == "x": u = max(0.0, min(1.0, (u - .45) / .55))
            out[i] = g * (x + dl * (1 - u) + dh * u) * s.T
        return V((*out, p.z))

    def __call__(s, b):
        for step in s.steps: b.v = [s.move(step, p, w, h) for p, w, h in zip(b.v, b.w, s.locks(b))]
        return b


class _Copy:
    def __init__(s, b): s.v, s.w, s.f, s.pid, s.names = list(b.v), b.w, b.f, b.pid, b.names
