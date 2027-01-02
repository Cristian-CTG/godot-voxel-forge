"""The paint of a drawing. Nothing is unwrapped by hand: each point of the picture knows its place on the body, and here it is decided what is painted there.
What the piece says (STROKES, PATCHES, STRIPES, DIRT...) is written in metres, as it is seen: from the front or the back (x, z), from a side (f, z), from above (x, f)."""
import math, random
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

rgb = lambda h: np.array([int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]) / 255
step = lambda a, b, x: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
SEEN = {"front": (0, 2, 1, 1), "back": (0, 2, 1, -1), "side": (1, 2, 0, 1), "right": (1, 2, 0, -1), "top": (0, 1, 2, 1)}      # across, up, and the axis that looks at you


def noise(p, size, seed=0):
    """Soft noise in space, from 0 to 1"""
    q = p / size + seed * 17.31; i = np.floor(q).astype(np.int64); f = q - i; f = f * f * (3 - 2 * f); out = 0
    for k in range(8):
        o = np.array([k & 1, k >> 1 & 1, k >> 2]); c = i + o
        h = (c[:, 0] * 73856093 ^ c[:, 1] * 19349663 ^ c[:, 2] * 83492791) & 0xFFFFFF
        h = ((h * 1103515245 + 12345) & 0x7FFFFFFF) / 0x7FFFFFFF
        out = out + h * np.prod(np.where(o, f, 1 - f), axis=1)
    return out


def polyline(u, v, pts):
    """Distance to a stroke, and how far along it"""
    best, along = np.full(len(u), 9.0), np.zeros(len(u)); seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); tot = max(seg.sum(), 1e-9); done = 0
    for a, b, l in zip(pts, pts[1:], seg):
        d = b - a; t = np.clip(((u - a[0]) * d[0] + (v - a[1]) * d[1]) / max(l * l, 1e-12), 0, 1); q = np.hypot(u - a[0] - d[0] * t, v - a[1] - d[1] * t); m = q < best
        best[m] = q[m]; along[m] = ((done + t * l) / tot)[m]; done += l
    return best, along


def inside(u, v, pts):
    """In metres from the edge of a polygon: + is inside"""
    pts = np.array(pts, float); odd = np.zeros(len(u), bool)
    for a, b in zip(pts, np.roll(pts, -1, 0)):
        odd ^= ((a[1] > v) != (b[1] > v)) & (u < (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1] + 1e-12) + a[0])
    d, _ = polyline(u, v, np.r_[pts, pts[:1]])
    return np.where(odd, d, -d)


def smooth_line(pts):
    """Few points, drawn as one curve"""
    if len(pts) < 3 or np.allclose(pts[0], pts[-1]): return pts
    P = np.r_[pts[:1] * 2 - pts[1:2], pts, pts[-1:] * 2 - pts[-2:-1]]; out = []
    for i in range(1, len(P) - 2):
        for t in (0, .25, .5, .75):
            a, b, c, d = P[i - 1:i + 3]; out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out + [pts[-1]])


def along(piece, axis, p):
    """How far each place is along x, f, z, or a bone (from its head, in metres)"""
    if axis in "xfz": return p[:, "xfz".index(axis)]
    _, h, t = piece.BONES[axis]; h, t = np.array(h, float), np.array(t, float)
    return (p - h) @ ((t - h) / np.linalg.norm(t - h))


def halves(p, n, both):
    """With both, the left half is a mirror of the right one: it is painted once"""
    if not both: return p, n
    s = np.where(p[:, 0] < 0, -1.0, 1.0); p, n = p.copy(), n.copy(); p[:, 0] *= s; n[:, 0] *= s
    return p, n


def spread(bodies, size, piece):
    """What each pixel is: its place, where it looks, its part, its colour and its face"""
    P, N = np.zeros((size, size, 3)), np.zeros((size, size, 3)); W, C, G = (np.full((size, size), -1) for _ in range(3))
    cols = list(piece.PAINT); parts, swings, own, tv, tf, tp = [], [], [], [], [], []
    for z, (b, uv, removable) in enumerate(bodies):
        ns, base, k, bone = b.normals(), len(parts), len(tv), {}
        for q, pid in zip(b.f, b.pid): bone.setdefault(pid, max(b.w[q[0]], key=b.w[q[0]].get) if b.w[q[0]] else "")
        parts += b.names; own += [z + 1 if removable else 0] * len(b.names)
        swings += [next((h for h in piece.HANG if bone.get(i, "").startswith(h.split(".")[0].rstrip("0123456789"))), "") for i in range(len(b.names))]
        for i, q in enumerate(b.f):
            if b.pid[i] < 0 or b.c[i] in piece.PLAIN: continue
            tf.append([k + j for j in q]); tp.append(base + b.pid[i])
            for j in range(1, len(q) - 1):
                t = (0, j, j + 1); a = np.array([uv[i][x] for x in t]) * size - .5; p = np.array([b.v[q[x]] for x in t]); n = np.array([ns[q[x]] for x in t])
                lo = np.maximum(np.floor(a.min(0)).astype(int), 0); hi = np.minimum(np.ceil(a.max(0)).astype(int) + 1, size)
                X, Y = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1])); d = (a[1, 1] - a[2, 1]) * (a[0, 0] - a[2, 0]) + (a[2, 0] - a[1, 0]) * (a[0, 1] - a[2, 1])
                if abs(d) < 1e-9 or not X.size: continue
                s = ((a[1, 1] - a[2, 1]) * (X - a[2, 0]) + (a[2, 0] - a[1, 0]) * (Y - a[2, 1])) / d; r = ((a[2, 1] - a[0, 1]) * (X - a[2, 0]) + (a[0, 0] - a[2, 0]) * (Y - a[2, 1])) / d
                B = np.stack([s, r, 1 - s - r], -1); m = (B > -.001).all(-1); y, x = Y[m], X[m]
                P[y, x] = B[m] @ p; N[y, x] = B[m] @ n; W[y, x] = base + b.pid[i]; C[y, x] = cols.index(b.c[i]); G[y, x] = len(tf) - 1
        tv += b.v
    return P, N, W, C, G, parts, swings, np.array(own), tv, tf, np.array(tp)


def bake(piece, bodies, size):
    """bodies: [(Body, place in the picture of each corner of each face, can it be taken off)]. Returns the picture and what gives light"""
    P, N, W, C, G, parts, swings, own, tv, tf, tp = spread(bodies, size, piece); cols = list(piece.PAINT)
    Y, X = np.nonzero(W >= 0); out, lit = np.zeros((size, size, 3)), np.zeros((size, size, 3))
    if not len(Y): return out, lit
    p, n, w, c, g = P[Y, X], N[Y, X], W[Y, X], C[Y, X], G[Y, X]; n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); part, kind = np.array(parts)[w], np.array(cols)[c]
    tree = BVHTree.FromPolygons(tv, tf); alone = {z: BVHTree.FromPolygons(tv, [f for f, q in zip(tf, tp) if own[q] == z]) for z in set(own[tp].tolist())}
    pairs, ink, k_ = {}, rgb(piece.PAINT["ink"]), piece.LINE_OF_CONTACT
    def touches(a, b):
        if (a, b) not in pairs: pairs[a, b] = a != b and own[a] == own[b] and swings[a] == swings[b] and not any(parts[a] in s and parts[b] in s for s in piece.SAME)
        return pairs[a, b]
    # a line where two parts touch. Only the faces that have another part near are looked at, point by point
    near, reach = np.full(len(p), 9.0), k_ * 2
    if k_:
        close = np.zeros(len(tf), bool)
        for i, f in enumerate(tf):
            m = sum((tv[j] for j in f), Vector()) / len(f); r = max((tv[j] - m).length for j in f)
            close[i] = any(touches(tp[i], tp[q]) for _, _, q, _ in tree.find_nearest_range(m, r + reach))
        todo = np.nonzero(close[g])[0]; _, first, block = np.unique((Y[todo] // 4) * 1000003 + (X[todo] // 4) + w[todo] * 10 ** 11, return_index=True, return_inverse=True)      # first by squares of 4 x 4
        far = np.zeros(len(first)); np.maximum.at(far, block, np.linalg.norm(p[todo] - p[todo[first]][block], axis=1))
        hot = np.array([any(touches(w[i], tp[f]) for _, _, f, _ in tree.find_nearest_range(p[i].tolist(), reach + r)) for i, r in zip(todo[first], far)], bool)
        for i in todo[hot[block]] if len(todo) else ():
            for _, _, f, d in tree.find_nearest_range(p[i].tolist(), reach):
                if d < near[i] and touches(w[i], tp[f]): near[i] = d
    # shade of what is over it: in few points, and then softened inside each piece
    sky = np.full(len(p), np.nan); free = np.isin(part, list(piece.LIT))
    ways = [Vector((math.cos(i * 2.4) * r, math.sin(i * 2.4) * r, z)) for i in range(18) for z in [1 - (i + .5) / 18 * .9] for r in [math.sqrt(1 - z * z)]]
    for i in np.nonzero((X % 4 == 0) & (Y % 4 == 0) & ~free)[0]:
        a = Vector(n[i]); u = a.orthogonal().normalized(); s = a.cross(u); o = Vector(p[i]) + a * .003; hit = tot = 0
        for d in ways:
            k = alone[own[w[i]]].ray_cast(o, u * d.x + s * d.y + a * d.z, .07); tot += d.z
            if k[0]: hit += d.z * (1 - k[3] / .07) ** .5
        sky[i] = hit / tot
    val, has = np.zeros((size, size)), np.zeros((size, size)); ok = ~np.isnan(sky); val[Y[ok], X[ok]] = sky[ok]; has[Y[ok], X[ok]] = 1
    for ax in (0, 1):
        for a in (val, has): a[:] = sum(np.roll(a, k, ax) for k in range(-7, 8))
    sky = np.where(has[Y, X] > 0, val[Y, X] / np.maximum(has[Y, X], 1e-9), 0)

    base = np.array([rgb(piece.PAINT[k]) for k in cols]); col = base[c].copy()
    col *= (1 + (noise(p, .09, 1) - .5) * .09 + (noise(p, .03, 2) - .5) * .05)[:, None]      # the wash of the brush
    lines = np.zeros(len(p)); mask = lambda names: np.nonzero(np.isin(part, names.split()))[0]
    def seen(name, both, m):
        q, k = halves(p[m], n[m], both)
        if name in piece.VIEWS:      # a part that was turned (a boot that opens outwards) is drawn as it was before the turn
            name, back = piece.VIEWS[name]; back = np.array(back.inverted()); q, k = np.c_[q, np.ones(len(q))] @ back.T, k @ back[:3, :3].T
        a, u, z, s = SEEN[name]
        return q[:, a], q[:, u], k[:, z] * s
    for names, vw, edge, ink_, both in piece.PATCHES:
        m = mask(names); u, v, f = seen(vw, both, m); d = np.where(f > .1, inside(u, v, edge), -1)
        k = step(-.0007, .0007, d)[:, None]; col[m] = col[m] * (1 - k) + rgb(piece.PAINT[ink_]) * k; lines[m] = np.maximum(lines[m], 1 - step(.0009, .0019, np.abs(d)))
    for names, axis, lo, hi, bands in piece.STRIPES:
        m = mask(names); q, _ = halves(p[m], n[m], axis.endswith(".L")); t = along(piece, axis, q); x = (t - lo) / (hi - lo); done = 0; tot = sum(s for s, _ in bands)
        for i, (s, ink_) in enumerate(bands):
            on = (x >= done / tot) & (x < (done + s) / tot); col[m[on]] = rgb(piece.PAINT[ink_]) * (1 + (noise(p[m[on]], .05, 4) - .5) * .10)[:, None]; done += s
            if i < len(bands) - 1: lines[m] = np.maximum(lines[m], .6 * (1 - step(.0006, .0014, np.abs(x - done / tot) * (hi - lo))))
        lines[m] = np.maximum(lines[m], 1 - step(.0012, .0026, np.minimum(np.abs(t - lo), np.abs(t - hi))))
    # dirt: soft spots with a torn edge, and strokes of the brush
    rnd = random.Random(7); dirt = rgb(piece.PAINT.get("dirt", "#6d4a30"))
    for name, many in piece.DIRT.items():
        m = np.nonzero(kind == name)[0]
        for k in range(many if len(m) else 0):
            i = m[rnd.randrange(len(m))]; r = rnd.uniform(.012, .034); q = m[np.linalg.norm(p[m] - p[i], axis=1) < r * 1.5]; o = p[q] - p[i]; d = np.linalg.norm(o, axis=1) / r + (noise(p[q], .010, k) - .5)
            if k % 3: s = (1 - step(.35, 1.0, d)) * rnd.uniform(.26, .48)
            else: t = rnd.uniform(.4, 1.1); h = (o[:, 2] * math.cos(t) + (o[:, 0] + o[:, 1]) * math.sin(t)) / .0042 + noise(p[q], .02, k) * .8; s = (1 - step(.5, .9, d)) * (1 - step(.18, .34, np.abs(h % 1 - .5))) * .55
            col[q] = col[q] * (1 - s[:, None]) + dirt * s[:, None]
    for names, vw, mid, (rx, ry), ink_, much, both in piece.BLUSH:      # soft colour: cheeks, nose, the shade of a hat
        m = mask(names); u, v, f = seen(vw, both, m); k = (np.exp(-((u - mid[0]) / rx) ** 2 - ((v - mid[1]) / ry) ** 2) * much * (f > .1))[:, None]; col[m] = col[m] * (1 - k) + rgb(ink_) * k
    for names, vw, mid, (rx, ry), many, ink_ in piece.FRECKLES:
        m = mask(names); u, v, f = seen(vw, False, m)
        for _ in range(many):
            a, b, r = mid[0] + rnd.gauss(0, rx), mid[1] + rnd.gauss(0, ry), rnd.uniform(.0006, .0012); k = ((1 - step(r * .6, r * 1.3, np.hypot(u - a, v - b))) * .55 * (f > .1))[:, None]; col[m] = col[m] * (1 - k) + rgb(ink_) * k
    for name, way in piece.GRAIN.items():      # hair, beard, wood: lines along it. way: how little it changes in x, f and z
        m = np.nonzero(kind == name)[0]; q = p[m] * np.array(way, float)
        if len(m): lines[m] = np.maximum(lines[m], (1 - step(.014, .036, np.abs(noise(q, .0135, 9) - .5) + .07 * (noise(q, .03, 3) - .35))) * .40); col[m] *= (1 + (noise(q, .016, 8) - .5) * .26)[:, None]
    for names, vw, pts, wide, both in piece.STROKES:      # thick in the middle, thin at its ends
        m, pts = mask(names), np.array(pts, float)
        if not len(m): continue
        u, v, f = seen(vw, both, m); d, t = polyline(u, v, smooth_line(pts)); r = wide / 2000 * (1.0 if np.allclose(pts[0], pts[-1]) else np.clip(.35 + 2.4 * np.minimum(t, 1 - t), 0, 1)); lines[m] = np.maximum(lines[m], (1 - step(r - .0004, r + .0005, d)) * (f > .12))
    for name, much in piece.SHEEN.items():      # light of the brush, with a hard edge
        m = np.nonzero(kind == name)[0]; k = n[m] @ np.array([-.40, .45, .80])
        if len(m): col[m] += (1 - col[m]) * (much * step(.86, .90, k + (noise(p[m], .02, 11) - .5) * .12))[:, None]
    shade = step(.30, .345, sky + (noise(p, .02, 12) - .5) * .05); shade[free] = 0; col *= 1 - shade[:, None] * np.array([.34, .32, .25])
    if k_: lines = np.maximum(lines, 1 - step(k_ * .84, k_ * 1.29, near))
    glow = np.zeros_like(col)
    for k, much in piece.GLOW.items(): glow[kind == k] = rgb(piece.PAINT[k]) * much
    out[Y, X] = np.clip(col * (1 - lines[:, None]) + ink * lines[:, None], 0, 1); lit[Y, X] = glow; full = W >= 0
    for _ in range(5):      # the edges of each piece, a little further: no seam shows
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            e = np.roll(full, (dy, dx), (0, 1)) & ~full
            for a in (out, lit): a[e] = np.roll(a, (dy, dx), (0, 1))[e]
            full |= e
    return out, lit
