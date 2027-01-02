"""From a piece of many cubes to a few boxes with a small drawing: the box that explains most of the shape, again and again.

Runs apart from the studio because it needs libraries: uv run --with numpy,pillow,scipy simplify.py ASK.json
The shape is given by the boxes, and what was painted or glowed goes to a texture. Both halves of a body, and the limbs of both sides, stay equal.
"""
import heapq
import json
import math
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

DIRS = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)])
COUNTS = (15, 25, 40, 60, 90, 130, 180, 250, 350)
ROOM = 512      # cells that fit on each side of the middle
PLACES, WORK, PIECE = 3_000_000, 1.5e10, 6e10      # as in native/simplify: larger blocks take all the memory, and hours


def best_box(V, mirror):
    """The box with the greatest sum for what it costs, exact: [gain, cost, x0, x1, y0, y1, z0, z1]. With mirror, x = 0 is the middle: a box that does not touch it is two"""
    X, Y, Z = V.shape
    S = np.zeros((X + 1, Y + 1, Z))
    S[1:, 1:] = V.cumsum(0).cumsum(1)
    best = (0, 1, 0, 0, 0, 0, 0, 0)
    for x0 in range(X):
        A = S[x0 + 1:] - S[x0]
        for dy in range(1, Y + 1):
            C = np.zeros((A.shape[0], Y + 1 - dy, Z + 1))
            (A[:, dy:] - A[:, :-dy]).cumsum(2, out=C[:, :, 1:])
            G = C - np.minimum.accumulate(C, 2)
            k = int(G.argmax())
            cost = 2 if mirror and x0 else 1
            if G.flat[k] / cost > best[0] / best[1] + 1e-9:
                i, j, z1 = (int(v) for v in np.unravel_index(k, G.shape))
                best = (float(G.flat[k]), cost, x0, x0 + 1 + i, j, j + dy, int(C[i, j, :z1 + 1].argmin()), z1)
    return best


class Part:
    """Cells of a part. Its points are measured in cells, from edge to edge: cell p goes from p + off to p + off + 1"""

    def __init__(self, d):
        self.name, self.size = d["name"], d["size"]
        self.cells = np.array([c[:3] for c in d["cells"]])
        self.ink = np.array([c[3:] for c in d["cells"]])
        self.half = d["grain"] < 1
        self.off = np.zeros(3) if self.half else np.array([-.5, 0, -.5])
        self.key = set(map(tuple, self.cells))
        self.twin = None
        move = d.get("move") or [1, 1, 1, 0, 0, 0]      # size and place after it was made, when it did not turn
        self.frame = d.get("frame") or 0      # parts that turned the same way have the same one
        self.scale, self.to = np.array(move[:3], float), np.array(move[3:], float)

    def centres(self):
        return self.cells + self.off + .5

    def flipped(self):
        c = self.cells.copy()
        c[:, 0] = -c[:, 0] - (1 if self.half else 0)
        return set(map(tuple, c))


def fits(parts):
    if not 0 < min(p.size for p in parts) * 64 >= max(p.size for p in parts):
        sys.exit("simplify: size is the metres of a cell: more than 0, and none more than 64 times another")
    every = 0
    for p in parts:
        lo, hi = p.cells.min(0), p.cells.max(0) + 1
        if p.mirror:
            m = max(int(hi[0]), int(-lo[0]) if p.half else int(1 - lo[0]))
            lo[0], hi[0] = -m if p.half else 1 - m, m
        x, y, z = (int(v) for v in hi - lo)
        work = ((int(hi[0]) if p.mirror else x) * y) ** 2 * z      # with both halves equal, one is searched
        every += work
        if x * y * z > PLACES or work > WORK or every > PIECE:
            sys.exit(f"simplify: part '{p.name}': too large for the search, {x} x {y} x {z} cells: split it, or bring its cells closer")


def holds(box, pts, room=1e-6):
    return ((pts > np.array(box[::2]) - room) & (pts < np.array(box[1::2]) + room)).all(-1)


def nearest(tree, pts):
    """Which point of the tree is nearest. Of several as near, the first: it does not depend on how the tree was built, and native/simplify chooses the same"""
    many = min(8, tree.n)
    d, i = tree.query(pts, k=list(range(1, many + 1)))
    return np.where(d <= d[..., :1] + 1e-6, i, tree.n).min(-1)


def other_side(b):
    return [-b[1], -b[0], *b[2:]]


def search(p, others, strict, most):
    """Boxes of a part, from the most useful to the least: [(gain in cells, cost, box)]"""
    lo, hi = p.cells.min(0), p.cells.max(0) + 1
    if p.mirror:
        m = max(hi[0], -lo[0] if p.half else 1 - lo[0])
        lo[0], hi[0] = -m if p.half else 1 - m, m
    M = np.zeros(hi - lo, bool)
    M[tuple((p.cells - lo).T)] = True
    if p.mirror:
        M |= M[::-1]
    M = nd.binary_fill_holes(M)
    skin = nd.distance_transform_edt(np.pad(M, 1))[1:-1, 1:-1, 1:-1] <= 1.5
    empty = np.argwhere(~M)
    out = -nd.distance_transform_edt(~M) * strict
    if len(empty):      # what another part fills is not seen: a box can go in there
        full = others((empty + lo + p.off + .5) * p.size)
        out[tuple(empty[full].T)] = -.02
    # what sticks out and is thin makes the character of the outline: claws, horns, ears
    pad = np.pad(M, 3)
    thin = M & ~nd.binary_opening(pad, np.ones((3, 3, 3)))[3:-3, 3:-3, 3:-3]
    V = np.where(M, np.where(skin, 1.0, .25) + thin * 1.5, out)
    start = -lo[0] if p.mirror else 0
    V = V[start:].copy()
    if p.mirror and not p.half:
        V[0] *= .5
    base = lo + [start, 0, 0] + p.off      # where cell 0 of V begins
    if p.mirror:
        base[0] = 0.0 if p.half else -.5
    seq = []
    while len(seq) < most:
        gain, cost, x0, x1, y0, y1, z0, z1 = best_box(V, p.mirror)
        if gain < 2.0:
            break
        b = [float(v) for v in (x0 + base[0], x1 + base[0], y0 + base[1], y1 + base[1], z0 + base[2], z1 + base[2])]
        if p.mirror and cost == 1:
            b[0] = -b[1]
        V[x0:x1, y0:y1, z0:z1] = 0
        seq.append((gain / cost * (2 if p.mirror else 1), cost, b))
    return seq


def outline(size, clouds):
    """Filled squares seen from the front, the side and above"""
    out = [np.zeros((2 * ROOM, 2 * ROOM), bool) for _ in range(3)]
    for c in clouds:
        q = np.clip(np.floor(c / size + 1e-4).astype(int) + ROOM, 0, 2 * ROOM - 1)
        for ax, (a, b) in enumerate(((1, 2), (0, 2), (0, 1))):
            out[ax][q[:, a], q[:, b]] = True
    return out


def main():
    ask = json.load(open(sys.argv[1]))
    parts = [Part(d) for d in ask["parts"]]
    want = [n.replace("_", ".") for n in ask.get("keep") or []]
    strict = ask.get("strict", 6.0)
    for i, p in enumerate(parts):
        f = p.flipped()
        p.mirror = len(f & p.key) >= .95 * len(p.key)
        if not p.mirror:
            p.twin = next((j for j in range(i) if parts[j].twin is None and parts[j].size == p.size and len(f & parts[j].key) >= .95 * max(len(p.key), len(parts[j].key))), None)
    fits(parts)
    trees = [cKDTree(p.centres() * p.size) for p in parts]

    def others(me):
        def full(pts):
            hit = np.zeros(len(pts), bool)
            for j, t in enumerate(trees):
                if j != me:
                    hit |= (np.abs(pts - t.data[t.query(pts)[1]]) < parts[j].size * .5 + 1e-5).all(1)
            return hit
        return full
    most = ask.get("boxes") or COUNTS[-1]
    seqs = [None if p.twin is not None else search(p, others(i), strict, min(most, 120)) for i, p in enumerate(parts)]
    twice = {p.twin for p in parts}

    def choose(count):
        take, used, queue = [0] * len(parts), 0, []
        for i, s in enumerate(seqs):
            if s:
                queue.append((-math.inf, i))      # no part disappears
        heapq.heapify(queue)
        while queue:
            _, i = heapq.heappop(queue)
            n = 2 if i in twice else 1
            c = seqs[i][take[i]][1] * n
            if used + c > count and take[i]:
                continue
            used += c
            take[i] += 1
            if take[i] < len(seqs[i]):
                p = parts[i]
                heapq.heappush(queue, (-seqs[i][take[i]][0] * p.size ** 2 * (4 if any(p.name.replace("_", ".").startswith(w) for w in want) else 1), i))
        out = []
        for i, p in enumerate(parts):
            j = i if p.twin is None else p.twin
            l = []
            for _, cost, b in (seqs[j] or [])[:take[j]]:
                l += [b if p.twin is None else other_side(b)] + ([other_side(b)] if parts[j].mirror and cost == 2 else [])
            out.append(l)
        return out

    # how much of the outline stays, seen from three sides
    step = min(p.size for p in parts)
    clouds = []
    for p in parts:
        k = max(1, round(p.size / step))
        o = (np.stack(np.meshgrid(*[np.arange(k)] * 3, indexing="ij"), -1).reshape(-1, 3) + .5) / k
        clouds.append(((p.cells + p.off)[:, None] + o[None]).reshape(-1, 3) * p.size)
    real = outline(step, clouds)

    def likeness(chosen):
        mine = []
        for p, l in zip(parts, chosen):
            for b in l:
                n = [max(1, math.ceil((b[2 * i + 1] - b[2 * i]) * p.size / step - 1e-6)) for i in range(3)]
                g = np.stack(np.meshgrid(*[b[2 * i] + (np.arange(n[i]) + .5) * (b[2 * i + 1] - b[2 * i]) / n[i] for i in range(3)], indexing="ij"), -1).reshape(-1, 3)
                mine.append(g * p.size)
        return float(np.mean([(a & b).sum() / max(1, (a | b).sum()) for a, b in zip(real, outline(step, mine))]))

    table = []
    if ask.get("boxes"):
        chosen = choose(ask["boxes"])
        table.append([sum(map(len, chosen)), likeness(chosen)])
    else:
        for n in COUNTS:
            c = choose(n)
            row = [sum(map(len, c)), likeness(c)]
            if table and row[0] == table[-1][0]:
                break
            table.append(row)
        top = max(r[1] for r in table)
        n = next(i for i, r in enumerate(table) if r[1] >= min(.95, top - .01))
        chosen = choose(COUNTS[n])

    inks, out, every = [], [], {}
    limits = [[(np.min([np.array(b[::2]) for b in l], 0) * p.size, np.max([np.array(b[1::2]) for b in l], 0) * p.size) if l else (np.full(3, -99.), np.full(3, 99.))][0] for p, l in zip(parts, chosen)]
    for me, (p, boxes) in enumerate(zip(parts, chosen)):
        seen = []      # its visible cells and their colours, on each side
        for d, v in enumerate(DIRS):
            on = np.array([tuple(c + v) not in p.key for c in p.cells])
            seen.append((cKDTree(p.centres()[on]), p.ink[on, 1 + d]))
        faces = []
        for k, b in enumerate(boxes):
            lo, hi = np.array(b[::2]), np.array(b[1::2])
            n = np.maximum(1, np.round(hi - lo)).astype(int)
            for d, v in enumerate(DIRS):
                ax = d // 2
                u, w = (2 if ax == 0 else 0), (1 if ax != 1 else 2)
                gu, gw = np.meshgrid(np.arange(n[u]) + .5, np.arange(n[w]) + .5)
                q = np.zeros(gu.shape + (3,))
                q[..., u], q[..., w], q[..., ax] = lo[u] + gu, lo[w] + gw, hi[ax] if v[ax] > 0 else lo[ax]
                hid = np.zeros(gu.shape, bool)      # inside another box
                owned = hid.copy()      # another box already draws that place
                for j, o in enumerate(boxes):
                    if j == k:
                        continue
                    hid |= holds(o, q + v * .02, -.001)
                    if j < k and abs(o[2 * ax + (v[ax] > 0)] - (hi if v[ax] > 0 else lo)[ax]) < 1e-6:
                        owned |= holds(o, q - v * .02)
                need = ~hid & ~owned

                def edge(side, s, r):
                    """Does the shape end there, or does it go on flat?"""
                    e = q[r].copy().reshape(-1, 3)
                    e[:, side] += s * .55
                    on = np.zeros(len(e), bool)
                    up = on.copy()
                    for o in boxes:
                        on |= holds(o, e - v * .02)
                        up |= holds(o, e + v * .02, -.001)
                    for j, (a, z) in enumerate(limits):      # a cut at a joint is not an edge: the limb goes on in another part
                        if j != me and ((e * p.size > a - 1e-4) & (e * p.size < z + 1e-4)).all(1).any():
                            for o in chosen[j]:
                                on |= holds(o, (e - v * .02) * p.size / parts[j].size)
                                up |= holds(o, (e + v * .02) * p.size / parts[j].size, -.001)
                    return bool((~on | up).mean() >= .5)
                while need.any():      # rectangles that cover what is missing without stepping on what another one draws
                    i, j = np.argwhere(need)[0]
                    free = ~owned
                    r = [i, i + 1, j, j + 1]
                    grew = True
                    while grew:
                        grew = False
                        for side, s in ((3, 1), (1, 1), (2, -1), (0, -1)):
                            t = r.copy()
                            t[side] += s
                            if t[0] < 0 or t[2] < 0 or t[1] > need.shape[0] or t[3] > need.shape[1] or not free[t[0]:t[1], t[2]:t[3]].all():
                                continue
                            r, grew = t, True
                    keep = np.argwhere(need[r[0]:r[1], r[2]:r[3]])      # tight around what is seen
                    a, z = keep.min(0), keep.max(0) + 1
                    r = [int(r[0] + a[0]), int(r[0] + z[0]), int(r[2] + a[1]), int(r[2] + z[1])]
                    sl = np.s_[r[0]:r[1], r[2]:r[3]]
                    need[sl] = False
                    owned[sl] = True
                    t, ink = seen[int(np.argmax(DIRS @ v))]
                    col = ink[nearest(t, q[sl])]
                    flags = edge(u, -1, np.s_[r[0]:r[1], r[2]:r[2] + 1]) + 2 * edge(u, 1, np.s_[r[0]:r[1], r[3] - 1:r[3]]) + 4 * edge(w, -1, np.s_[r[0]:r[0] + 1, r[2]:r[3]]) + 8 * edge(w, 1, np.s_[r[1] - 1:r[1], r[2]:r[3]])
                    c = np.zeros((4, 3))
                    c[:, ax] = (hi if v[ax] > 0 else lo)[ax]
                    c[:, u] = lo[u] + np.array([r[2], r[3], r[3], r[2]])
                    c[:, w] = lo[w] + np.array([r[0], r[0], r[1], r[1]])
                    c = c * p.size * p.scale + p.to
                    first = np.floor(q[r[0], r[2]] - v * .5 - p.off + 1e-6)
                    faces.append({"at": c.round(6).tolist(), "n": v.tolist(), "u": [r[3] - r[2], r[1] - r[0]], "d": d, "edges": flags, "cell": [int(x) for x in first], "turn": bool(np.cross(np.eye(3)[u], np.eye(3)[w]) @ v > 0)})
                    inks.append(col)
        # in the plane of a face of another part, both would flicker. The whole plane of this part goes in a little, so that no crack opens; and no face is taken out, because each part moves
        before = every.setdefault(p.frame, [])
        mine = [(f, f["d"] // 2, 1 - f["d"] % 2 * 2, np.array(f["at"])) for f in faces]
        planes = {}
        for _, ax, s, c in mine:
            h = float(c[0, ax])
            near = [lo[ax] for ax2, s2, lo, hi in before if ax2 == ax and s2 == s and abs(lo[ax] - h) < .03 and all(min(hi[i], c[:, i].max()) - max(lo[i], c[:, i].min()) > 1e-4 for i in range(3) if i != ax)]
            k = next((k for k in range(5) if all(abs(v - (h - s * .0045 * k)) > .004 for v in near)), 0)
            planes[ax, s, round(h, 5)] = max(k, planes.get((ax, s, round(h, 5)), 0))
        for f, _, _, c in mine:
            old = c.copy()
            for (ax, s, h), k in planes.items():
                if k:
                    c[np.abs(old[:, ax] - h) < 2e-5, ax] = h - s * .0045 * k
            f["at"] = c.round(6).tolist()
        before += [(ax, s, c.min(0), c.max(0)) for _, ax, s, c in mine]      # the same list: it stays in its frame
        out.append({"name": p.name, "fine": p.half, "faces": faces})
    # one drawing for all: equal ones share their place, and a plain one is a single point
    wide = 64
    while wide * wide < sum(c.size for c in inks) and wide < 1024:
        wide *= 2
    wide = max(wide, max(c.shape[1] for c in inks) + 2)
    place, spot, x, y, row = {}, {}, 0, 0, 0
    for i in sorted(range(len(inks)), key=lambda i: (-inks[i].shape[0], i)):
        c = inks[i]
        if (c == c.flat[0]).all():
            c = c[:1, :1]
        key = (c.shape, c.tobytes())
        if key not in place:
            if x + c.shape[1] + 2 > wide:
                x, y, row = 0, y + row, 0
            place[key] = (x + 1, y + 1, c)
            x += c.shape[1] + 2
            row = max(row, c.shape[0] + 2)
        spot[i] = place[key]
    high = (y + row + 3) // 4 * 4
    im = np.zeros((high, wide), int)
    for x, y, c in place.values():
        im[y - 1:y + c.shape[0] + 1, x - 1:x + c.shape[1] + 1] = np.pad(c, 1, mode="edge")
    Image.fromarray(np.stack([im >> 16 & 255, im >> 8 & 255, im & 255, np.where(im >> 24, 255, 128)], 2).astype(np.uint8), "RGBA").save(ask["picture"])
    i = 0
    for p in out:
        for f in p["faces"]:
            x, y, c = spot[i]
            f["uv"] = [x / wide, y / high, c.shape[1] / wide, c.shape[0] / high]
            i += 1
    n = sum(len(p["faces"]) for p in out)
    json.dump({"parts": out}, open(ask["save"], "w"))
    print(json.dumps({"boxes": sum(map(len, chosen)), "triangles": n * 2, "vertices": n * 4, "drawing": [wide, high], "table": table, "outline": likeness(chosen), "each": {p.name: len(l) for p, l in zip(parts, chosen)}}))


if __name__ == "__main__":
    main()
