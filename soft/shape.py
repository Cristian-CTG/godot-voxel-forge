"""Shapes with skin: everything ends in one list of points (with their bones) and faces (with their colour).
Places are (x, f, z), in metres: x towards its left, f forward, z up. Plain Python: native/soft does the heavy work."""
import math, random


class Vector(tuple):
    """Two or three numbers that can be added"""
    __slots__ = ()
    def __new__(cls, v=(0.0, 0.0, 0.0)): return tuple.__new__(cls, v)
    x, y, z = (property(lambda s, i=i: s[i]) for i in range(3))
    def __add__(s, o): return Vector([a + b for a, b in zip(s, o)])
    def __sub__(s, o): return Vector([a - b for a, b in zip(s, o)])
    def __mul__(s, k): return Vector([a * k for a in s])
    def __truediv__(s, k): return Vector([a / k for a in s])
    def __neg__(s): return Vector([-a for a in s])
    __rmul__, __radd__ = __mul__, __add__
    def dot(s, o): return sum(a * b for a, b in zip(s, o))
    def cross(s, o): return Vector((s[1] * o[2] - s[2] * o[1], s[2] * o[0] - s[0] * o[2], s[0] * o[1] - s[1] * o[0]))
    length = property(lambda s: math.sqrt(sum(a * a for a in s)))
    def normalized(s): return s / (s.length or 1.0)
    def lerp(s, o, k): return s + (Vector(o) - s) * k
    def copy(s): return s


V = Vector


class Tree:
    """To find where a line touches some faces"""
    def __init__(self, v, f):
        self.t = []
        for q in f:
            for i in range(1, len(q) - 1):
                t = a, b, c = v[q[0]], v[q[i]], v[q[i + 1]]; self.t.append((*t, *(g(p[k] for p in t) for k in (0, 2) for g in (min, max))))

    def ray_cast(self, o, d):
        """(place, how far) of the first face, or (None, None)"""
        o, d = V(o), V(d); best = None; ahead = not d.x and not d.z
        for a, b, c, x0, x1, z0, z1 in self.t:
            if ahead and not (x0 <= o[0] <= x1 and z0 <= o[2] <= z1): continue
            g, h, s = b - a, c - a, o - a; q = d.cross(h); k = g.dot(q)
            if abs(k) < 1e-14: continue
            w = s.cross(g); u, v, far = s.dot(q) / k, d.dot(w) / k, h.dot(w) / k
            if u >= -1e-7 and v >= -1e-7 and u + v <= 1 + 1e-7 and far > 0 and (best is None or far < best): best = far
        return (None, None) if best is None else (o + d * best, best)


def outwards(v, f):
    """Turns the faces so that neighbours agree, and each closed piece looks out"""
    f, edges, seen = [list(q) for q in f], {}, set()
    for i, q in enumerate(f):
        for a, b in zip(q, q[1:] + q[:1]): edges.setdefault((min(a, b), max(a, b)), []).append(i)
    way = lambda q, a, b: any(x == a and y == b for x, y in zip(q, q[1:] + q[:1]))
    for first in range(len(f)):
        if first in seen: continue
        seen.add(first); todo, mine = [first], [first]
        while todo:
            q = f[todo.pop()]
            for a, b in zip(q, q[1:] + q[:1]):
                for j in edges[min(a, b), max(a, b)]:
                    if j not in seen:
                        seen.add(j); mine.append(j); todo.append(j)
                        if way(f[j], a, b): f[j].reverse()
        mid = sum((v[k] for i in mine for k in f[i]), V()) / sum(len(f[i]) for i in mine)
        if sum((v[f[i][0]] - mid).dot((v[f[i][k]] - mid).cross(v[f[i][k + 1]] - mid)) for i in mine for k in range(1, len(f[i]) - 1)) < 0:
            for i in mine: f[i].reverse()
    return f


class Body:
    def __init__(self):
        self.v, self.w, self.f, self.c, self.soft = [], [], [], [], []
        self.pid, self.names = [], []      # which part each face belongs to, and how each part is called
        self.one = {}      # parts that are pieces of the same skin, cut edge to edge: {part: number of the skin}. They are measured as one

    def add(self, v, f, c, w, soft=False, name="", turn=True):
        """v: points; f: faces; c: a colour or one for each face; w: {bone: share}, or one for each point"""
        cols, v, k, keep = [c] * len(f) if isinstance(c, str) else c, [V(p) for p in v], len(self.v), []
        for q, col in zip(f, cols):
            q = [i for n, i in enumerate(q) if i != q[n - 1]]
            if len(q) > 2 and len(set(q)) == len(q): keep.append((q, col))
        faces = [q for q, _ in keep]
        self.f += [[k + i for i in q] for q in (outwards(v, faces) if turn else faces)]; self.c += [c for _, c in keep]
        self.soft += [soft] * len(keep); self.pid += [len(self.names)] * len(keep); self.names.append(name)
        self.v += v; self.w += [dict(w)] * len(v) if isinstance(w, dict) else [dict(x) for x in w]

    def mirror(self, a=0, fa=0):
        """What was added since mark(), on the other side: b.mirror(*mark)"""
        other = lambda b: b[:-1] + "R" if b.endswith(".L") else b
        k, n, m, new = len(self.v), len(self.v), len(self.f), {}
        for i in range(a, n):
            p = self.v[i]
            self.v.append(V((-p.x, p.y, p.z))); self.w.append({other(b): s for b, s in self.w[i].items()})
        for i in range(fa, m):
            self.f.append([q - a + k for q in reversed(self.f[i])]); self.c.append(self.c[i]); self.soft.append(self.soft[i])
            q = self.pid[i]
            if q not in new:
                new[q] = len(self.names); self.names.append(self.names[q])
            self.pid.append(new[q])

    def mark(self):
        return len(self.v), len(self.f)

    def tree(self, a=0, b=None):
        return Tree(self.v, self.f[a:b])


def rounder(v, f):
    """Catmull-Clark once: a shape said with few points becomes a smooth one"""
    fp = [sum((v[i] for i in q), V()) / len(q) for q in f]
    edges, of, at = {}, [[] for _ in v], [[] for _ in v]
    for k, q in enumerate(f):
        for a, b in zip(q, q[1:] + q[:1]):
            edges.setdefault((min(a, b), max(a, b)), []).append(k)
        for i in q: of[i].append(k)
    out, ix = [], {}
    for e in edges:
        at[e[0]].append(e); at[e[1]].append(e)
    for i, p in enumerate(v):
        n = len(at[i]); rim = [e for e in at[i] if len(edges[e]) == 1]
        if rim:
            out.append((p * 6 + sum((v[a + b - i] for a, b in rim), V())) / (6 + len(rim)))
        elif n:
            F_ = sum((fp[k] for k in of[i]), V()) / len(of[i]); R_ = sum(((v[a] + v[b]) / 2 for a, b in at[i]), V()) / n
            out.append((F_ + R_ * 2 + p * (n - 3)) / n)
        else:
            out.append(p.copy())
    for e, ks in edges.items():
        ix[e] = len(out); m = v[e[0]] + v[e[1]]
        out.append((m + fp[ks[0]] + fp[ks[1]]) / 4 if len(ks) == 2 else m / 2)
    base = len(out); out += fp; new = []
    for k, q in enumerate(f):
        n = len(q)
        for j in range(n):
            a, b, c = q[j - 1], q[j], q[(j + 1) % n]
            new.append([b, ix[(min(b, c), max(b, c))], base + k, ix[(min(a, b), max(a, b))]])
    return out, new


def noise(*k):
    return random.Random(repr(tuple(round(x, 3) if isinstance(x, float) else x for x in k))).uniform(-1, 1)


def section(n, rx, rf, p=2.0, phase=.5):
    """Points of a rounded section: p 2 is an ellipse, more is a box"""
    out = []
    for k in range(n):
        a = 2 * math.pi * (k + phase) / n
        c, s = math.cos(a), math.sin(a)
        out.append((math.copysign(abs(c) ** (2 / p), c) * rx, math.copysign(abs(s) ** (2 / p), s) * rf))
    return out


def skin(b, rings, cols, w, name="", jit=0.0, ends=(True, True), soft=False, seed=0, closed=False, tri=False):
    """Joins rings with the same number of points. cols: one, or one for each gap, or a function (gap, side, middle).
    w: {bone: share}, or one for each ring; one of them can be a function of the place, for a hem that follows two legs, or a list with one for each point, as pinch() gives:
    then the points that are in the same place become one"""
    n, v, f, c, ws = len(rings[0]), [], [], [], []
    for i, r in enumerate(rings):
        mid = sum((V(p) for p in r), V()) / n
        for k, p in enumerate(r):
            p = V(p)
            if jit:
                p = p + (p - mid).normalized() * jit * noise(name, seed, i, k)
            v.append(p)
            own = w if isinstance(w, dict) else w[i]; ws.append(own[k] if isinstance(own, list) else own(p) if callable(own) else own)
    for i in range(len(rings) if closed else len(rings) - 1):
        j = (i + 1) % len(rings)
        for k in range(n):
            q = [i * n + k, i * n + (k + 1) % n, j * n + (k + 1) % n, j * n + k]
            col = cols if isinstance(cols, str) else cols(i, k, sum((v[x] for x in q), V()) / 4) if callable(cols) else cols[i]
            if not tri:
                f.append(q); c.append(col)
            elif noise(name, seed, "d", i, k) > 0:
                f += [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]; c += [col] * 2
            else:
                f += [[q[0], q[1], q[3]], [q[1], q[2], q[3]]]; c += [col] * 2
    if not closed:
        first, last = (cols, cols) if isinstance(cols, str) else (c[0], c[-1])
        for on, base, col in ((ends[0], 0, first), (ends[1], (len(rings) - 1) * n, last)):
            if on:
                f.append([base + k for k in range(n)][::-1 if base == 0 else 1]); c.append(col if on is True else on)
    # which side is outside is known here: it is the one away from the middle of its rings. A search by the shape fails when it is open, as a hat
    mids, out = [sum((V(p) for p in r), V()) / n for r in rings], 0.0
    for q in f:
        if len({x // n for x in q}) == 2:
            a = (v[q[1]] - v[q[0]]).cross(v[q[2]] - v[q[0]]); out += a.dot(sum((v[x] for x in q), V()) / len(q) - sum((mids[x // n] for x in q), V()) / len(q))
    if not isinstance(w, dict) and any(isinstance(x, list) for x in w):
        seen, new = {}, []
        for p in v: new.append(seen.setdefault(tuple(round(x, 6) for x in p), len(seen)))
        first = [new.index(i) for i in range(len(seen))]; v, ws, f = [v[i] for i in first], [ws[i] for i in first], [[new[i] for i in q] for q in f]
    b.add(v, [q[::-1] for q in f] if out < 0 else f, c, ws, soft, name, turn=False)


def pinch(rings, ws, i, phase=0.0, cap=0):
    """The joint is ring i. The ring before and the one after it go to meet it at both sides, where the axis of the turn is: they open in front and behind, as the lines of a knee.
    It saves the triangles of the sides, which do not stretch. For an even number of points and phase 0, so that there is one at each side.
    cap: the side that is outside when it bends, 1 in front (a knee) or -1 behind (an elbow). There the three rings turn almost as one, and it stays round and not in a point. Gives (rings, ws), for skin()"""
    rings, ws, n = [[V(p) for p in r] for r in rings], list(ws), len(rings[i])
    for j in (i - 1, i + 1):
        way = [math.sin(2 * math.pi * (q + phase) / n) for q in range(n)]; k = [abs(s) for s in way]
        rings[j] = [m.lerp(p, s) if s > 1e-6 else m for m, p, s in zip(rings[i], rings[j], k)]
        near, far = (x if isinstance(x, list) else [x] * n for x in (ws[i], ws[j]))
        blend = lambda a, b, t: {o: a.get(o, 0) * (1 - t) + b.get(o, 0) * t for o in {**a, **b}}
        ws[j] = [near[q] if k[q] < 1e-6 else blend(far[q], near[q], .6 * max(0, way[q] * cap)) for q in range(n)]
    return rings, ws


def level(z, x, hx, back, front, n=12, p=2.3, phase=.5):
    """Level section: middle in x, half width, and from where to where it goes in depth"""
    m, r = (back + front) / 2, (front - back) / 2
    return [(x + a, m + d, z) for a, d in section(n, hx, r, p, phase)]


def across(path, radii, n=6, p=2.0, up=(0, 1, 0), phase=.5):
    """Sections across a path. radii: (sideways, along up)"""
    P, out = [V(q) for q in path], []
    for i, q in enumerate(P):
        t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        u = V(up); u = (u - t * u.dot(t)).normalized()
        s = t.cross(u)
        r = radii[i] if isinstance(radii[i], (tuple, list)) else (radii[i], radii[i])
        out.append([q + s * a + u * d for a, d in section(n, r[0], r[1], p, phase)])
    return out


def limb(b, bones, chain, radii, cols, name="", n=10, p=2.1, root=None, up=(0, 1, 0), soft=False, pinched=True, into=None):
    """An arm, a leg, a tail: one skin over several bones, with its loops where it bends. Three at each joint, shared, and nothing between them that is not needed.
    They meet at both sides of the joint (see pinch; up is where it bends to, or its opposite). pinched=False leaves them straight, for what turns to every side.
    bones: BONES. chain: their names, in order. radii: [(share of the whole length, radius or (sideways, along up))]. root: the bone that holds it, which gets half of the first loop.
    into: a place inside of the body where it begins, so that it has a shoulder or a hip and does not look cut and stuck beside it.
    cols: one colour, or [(up to which share, colour)]"""
    at = [V(bones[c][1]) for c in chain] + [V(bones[chain[-1]][2])]; long = [(y - x).length for x, y in zip(at, at[1:])]; full = sum(long)
    ends = [sum(long[:i]) / full for i in range(len(at))]; two = lambda r: r if isinstance(r, (tuple, list)) else (r, r)
    R = sorted((t, *two(r)) for t, r in radii)
    def wide(t):
        if t <= R[0][0]: return R[0][1:]
        for x, y in zip(R, R[1:]):
            if t <= y[0]: k = (t - x[0]) / ((y[0] - x[0]) or 1); return tuple(u + (v - u) * k for u, v in zip(x[1:], y[1:]))
        return R[-1][1:]
    def place(t):
        i = max(i for i in range(len(long)) if ends[i] <= t + 1e-9 or i == 0); return at[i] + (at[i + 1] - at[i]) * ((t - ends[i]) * full / long[i])
    rows = {}
    for i, t in enumerate(ends[1:-1]):
        d = max(wide(t)) * .75 / full; lo, hi = max(t - d, ends[i] + (t - ends[i]) * .4), min(t + d, t + (ends[i + 2] - t) * .6)
        for s, k in ((lo, .1), (t, .5), (hi, .9)): rows[s] = {chain[i]: 1 - k, chain[i + 1]: k}
    edges = [t for t, _ in cols[:-1]] if not isinstance(cols, str) else []
    for s in [ends[0], ends[-1], *(r[0] for r in R), *edges]:
        if s in edges or all(abs(s - t) * full > max(wide(s)) * .35 for t in rows) or s in (ends[0], ends[-1]):
            i = max(i for i in range(len(long)) if ends[i] <= s + 1e-9 or i == 0); rows.setdefault(s, {chain[i]: 1.0})
    if root: rows[ends[0]] = {root: .5, chain[0]: .5}
    ts = sorted(rows); col = cols if isinstance(cols, str) else [next(c for k, c in cols if (x + y) / 2 <= k or (k, c) == cols[-1]) for x, y in zip(ts, ts[1:])]
    pinched = pinched and n % 2 == 0; path, size, ws = [place(t) for t in ts], [wide(t) for t in ts], [rows[t] for t in ts]; more = 0
    if into is not None:
        held = root or bones[chain[0]][0]; held = bones[held][0] if held.startswith("Shoulder") else held; more = 2
        path = [V(into), V(into).lerp(path[0], .6)] + path; size = [size[0]] * 2 + size; ws = [{held: 1.0}, {held: .6, (root or held) if (root or held) != held else chain[0]: .4}] + ws
        col = col if isinstance(col, str) else [col[0]] * 2 + col
    rings = across(path, size, n, p, up, 0.0 if pinched else .5)
    for i, t in enumerate(ends[1:-1]) if pinched else ():      # as it is at rest, bent a little, says to which side it bends
        a, j, c = at[i:i + 3]; out = (j - a - (c - a) * ((j - a).dot(c - a) / (c - a).dot(c - a))).dot(V(up)); cap = 0 if abs(out) < (c - a).length * .005 else 1 if out > 0 else -1
        rings, ws = pinch(rings, ws, ts.index(t) + more, cap=cap)
    skin(b, rings, col, ws, name, soft=soft)


def frame(at, out, up=(0, 0, 1)):
    """Where a plate lies: looks towards out"""
    o = V(out).normalized(); u = V(up); u = (u - o * u.dot(o)).normalized()
    s = u.cross(o)
    return lambda x, y, z: V(at) + s * x + u * y + o * z


def plate(b, fr, shape, lo, hi, col, w, name="", inset=0.0, top=None, peak=None):
    """A flat shape with thickness. inset: chamfer of the upper edge; peak: (x, y, height), a top with facets"""
    n = len(shape)
    c = V((sum(p[0] for p in shape) / n, sum(p[1] for p in shape) / n))
    v = [fr(x, y, lo) for x, y in shape] + [fr(x, y, hi - inset) for x, y in shape]
    f = [[k for k in range(n)]] + [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)]
    cs = [col] * len(f)
    at = n
    if inset:
        for x, y in shape:
            d = V((x, y)) - c
            d = c + d * max(0.0, 1 - inset * 1.2 / max(d.length, 1e-6))
            v.append(fr(d.x, d.y, hi))
        f += [[n + k, n + (k + 1) % n, 2 * n + (k + 1) % n, 2 * n + k] for k in range(n)]
        cs += [col] * n
        at = 2 * n
    if peak:
        v.append(fr(*peak))
        f += [[at + k, at + (k + 1) % n, len(v) - 1] for k in range(n)]
        cs += [top or col] * n
    else:
        f.append([at + k for k in range(n)]); cs.append(top or col)
    b.add(v, f, cs, w, name=name)


def box(w, h, cut=0.0):
    w, h = w / 2, h / 2
    if not cut:
        return [(-w, -h), (w, -h), (w, h), (-w, h)]
    return [(-w + cut, -h), (w - cut, -h), (w, -h + cut), (w, h - cut), (w - cut, h), (-w + cut, h), (-w, h - cut), (-w, -h + cut)]


def ngon(n, rx, ry=None, phase=0.0):
    return [(math.sin(2 * math.pi * (k + phase) / n) * rx, math.cos(2 * math.pi * (k + phase) / n) * (ry or rx)) for k in range(n)]


def strap(b, path, outs, wide, thick, col, w, name="", sink=.003):
    """A band that lies on something. outs: where its outer side looks at each point"""
    P, rings = [V(p) for p in path], []
    for i, q in enumerate(P):
        t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        o = V(outs[i] if isinstance(outs, list) else outs); o = (o - t * o.dot(t)).normalized()
        s = t.cross(o) * (wide[i] if isinstance(wide, list) else wide) / 2
        rings.append([q - s - o * sink, q + s - o * sink, q + s + o * thick, q - s + o * thick])
    skin(b, rings, col, w, name, tri=False)


def cushion(b, fr, hx, hy, rows, col, w, name="", n=14, p=3.2, at=(0, 0)):
    """A rounded pad. rows: (height, share of its size), from the base to the top"""
    skin(b, [[fr(at[0] + x, at[1] + y, z) for x, y in section(n, hx * k, hy * k, p)] for z, k in rows], col, w, name)


def curve(rows, n=2):
    """Rows of numbers (places, widths...) joined by a smooth curve, with n steps between each two"""
    R = [list(r) for r in rows]; R = [[2 * a - b for a, b in zip(R[0], R[1])]] + R + [[2 * a - b for a, b in zip(R[-1], R[-2])]]; out = []
    for i in range(1, len(R) - 2):
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(*R[i - 1:i + 3])))
    return out + [tuple(R[-2])]


def lay(b, tree, pts, faces, col, w, up=.003, name="features", fine=0):
    """Something flat, drawn as it is seen from the front (x, z), that lies on a face: eyes, brows, mouth. up: metres over the skin. fine: more points, so that it follows a round face
    and does not sink in it. The same points in the same order for each expression"""
    pts, faces = [tuple(p) for p in pts], [t for q in faces for t in ((q[0], q[i], q[i + 1]) for i in range(1, len(q) - 1))]
    for _ in range(fine):
        new, seen = [], {}
        def half(i, j):
            e = (min(i, j), max(i, j))
            if e not in seen:
                seen[e] = len(pts); pts.append(tuple((a + c) / 2 for a, c in zip(pts[i], pts[j])))
            return seen[e]
        for a, c, d in faces:
            x, y, z = half(a, c), half(c, d), half(d, a); new += [(a, x, z), (x, c, y), (z, y, d), (x, y, z)]
        faces = new
    v = []
    for x, z in pts:
        h = tree.ray_cast(V((x, 9, z)), V((0, -1, 0)))[0]
        if h is None:
            raise ValueError(f"{name}: there is no face behind x {x:.3f}, z {z:.3f}")
        v.append(h + V((0, up, 0)))
    b.add(v, [q if (v[q[1]] - v[q[0]]).cross(v[q[2]] - v[q[0]]).y >= 0 else q[::-1] for q in faces], col, w, True, name, turn=False)


def disc(x, z, rx, rz, n=10):
    """Points and face of an oval, for lay"""
    return [(x + math.cos(2 * math.pi * i / n) * rx, z + math.sin(2 * math.pi * i / n) * rz) for i in range(n)], [list(range(n))]


def ribbon(top, low):
    """Points and faces between two lines with the same number of points, for lay"""
    n = len(top); return [*low, *top], [[i, i + 1, n + i + 1, n + i] for i in range(n - 1)]
