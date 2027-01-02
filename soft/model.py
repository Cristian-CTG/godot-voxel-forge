"""Modelling as it is done by hand: half a mesh and its mirror, rings, extrude, delete and loop cut.
A part written with these steps can be stopped at any of them and looked at, as a tutorial is followed.

    m = Model(); rows = m.tube([ring, ring, ...])        # rings from the middle of the front to the middle of the back, on the side of +x
    new, side = m.extrude([m.cell[a, b], ...], place)      # place(point, number) says where each new point goes
    m.delete([side[a, b]]); m.cut(rows[0], rows[1], .5)    # a hole, and a loop between two rows
    m.merge(a, b)                                          # two points become one
    m.ladder([(a, b), (c, d)], .5)                         # a cut across some faces, which makes new points
    m.dissolve(a, b)                                       # an edge goes away, and its two faces are one
    v, f = m.whole()                                       # both halves, joined in the middle
"""
from .shape import V


class Model:
    def __init__(s):
        s.v, s.f, s.cell = [], [], {}      # cell: {(a, b): face} for the face over the edge a-b of a tube

    def put(s, p): s.v.append(V(p)); return len(s.v) - 1

    def face(s, q): s.f.append(list(q)); return len(s.f) - 1

    def faces(s): return [(i, q) for i, q in enumerate(s.f) if q]

    def tube(s, rings, closed=False):
        """Rows of points, all with the same number. closed: each row is a whole ring, as in a limb. Returns the rows of their numbers"""
        rows = [[s.put(p) for p in r] for r in rings]
        for lo, hi in zip(rows, rows[1:]): s.strip(lo, hi, closed)
        return rows

    def strip(s, lo, hi, closed=False):
        n = len(lo)
        for k in range(n if closed else n - 1): j = (k + 1) % n; s.cell[lo[k], lo[j]] = s.face([lo[k], hi[k], hi[j], lo[j]])

    def merge(s, a, b):
        """The point a becomes b. Faces that are left with two points go away, and those of four can be left with three"""
        for i, q in s.faces():
            if a in q:
                q = [b if p == a else p for p in q]; q = [p for k, p in enumerate(q) if p != q[k - 1]]; s.f[i] = q if len(q) > 2 else None
        s.cell = {(b if x == a else x, b if y == a else y): i for (x, y), i in s.cell.items() if s.f[i]}

    def delete(s, faces):
        for i in faces: s.f[i] = None

    def rim(s, faces):
        """The edges around some faces, each one as its face has it"""
        have = {(a, b) for i in faces for a, b in zip(s.f[i], s.f[i][1:] + s.f[i][:1])}; return [e for e in have if e[::-1] not in have]

    def extrude(s, faces, place):
        """Pulls faces out. Returns {old point: new point} and {(a, b): the new face at that edge}"""
        new = {}
        for i in faces:
            for p in s.f[i]:
                if p not in new: new[p] = s.put(place(s.v[p], p))
        side = {(a, b): s.face([a, b, new[b], new[a]]) for a, b in s.rim(faces)}
        for i in faces: s.f[i] = [new[p] for p in s.f[i]]
        return new, side

    def cut(s, lo, hi, share=.5, place=None, closed=False):
        """A loop between two rows that are joined. Returns the new row"""
        mid = [s.put(place(s.v[a].lerp(s.v[b], share), k) if place else s.v[a].lerp(s.v[b], share)) for k, (a, b) in enumerate(zip(lo, hi))]
        n = len(lo); s.delete([s.cell.pop(e) for e in [(lo[k], lo[(k + 1) % n]) for k in range(n if closed else n - 1)] if e in s.cell]); s.strip(lo, mid, closed); s.strip(mid, hi, closed); return mid

    def column(s, rows, k, share=.5, place=None):
        """A loop along some rows that are joined, between the points k and k + 1 of each. Where it ends, the next face gets one side more. Returns the new points, which go into the rows too"""
        new = [s.put(place(s.v[r[k]].lerp(s.v[r[k + 1]], share), j) if place else s.v[r[k]].lerp(s.v[r[k + 1]], share)) for j, r in enumerate(rows)]
        for j, (lo, hi) in enumerate(zip(rows, rows[1:])):
            s.delete([s.cell.pop((lo[k], lo[k + 1]))]); a, b = new[j], new[j + 1]
            s.cell[lo[k], a] = s.face([lo[k], hi[k], b, a]); s.cell[a, lo[k + 1]] = s.face([a, b, hi[k + 1], lo[k + 1]])
        for r, p in ((rows[-1], new[-1]), (rows[0], new[0])):      # the faces beyond both ends
            for i, q in s.faces():
                for x, y in ((r[k], r[k + 1]), (r[k + 1], r[k])):
                    if x in q and y in q and q[(q.index(x) + 1) % len(q)] == y and p not in q: q.insert(q.index(x) + 1, p)
        for r, p in zip(rows, new): r.insert(k + 1, p)
        return new

    def add(s, other):
        """Another model into this one, as it is. Returns how each of its points is called here"""
        k = len(s.v); s.v += other.v; n = len(s.f); s.f += [None if q is None else [i + k for i in q] for q in other.f]; s.cell.update({(a + k, b + k): i + n for (a, b), i in other.cell.items()}); return lambda i: i + k

    def patch(s, q):
        """A new face between what there is. It looks the way its neighbours do"""
        have = {(a, b) for _, f in s.faces() for a, b in zip(f, f[1:] + f[:1])}; q = list(q)
        return s.face(q[::-1] if any(e in have for e in zip(q, q[1:] + q[:1])) else q)

    def ladder(s, rungs, share=.5, place=None):
        """A cut across faces that are side by side. rungs: the edges that it crosses, in order, each from the same side. Returns the new points, one for each.
        The edges of both ends are not touched in the faces beyond them: join those two points to another one (merge), as it is done by hand, or the cut goes on there"""
        new = [s.put(place(s.v[a].lerp(s.v[b], share), k) if place else s.v[a].lerp(s.v[b], share)) for k, (a, b) in enumerate(rungs)]
        for k, ((a0, b0), (a1, b1)) in enumerate(zip(rungs, rungs[1:])):
            i = next(i for i, q in s.faces() if {a0, b0, a1, b1} <= set(q)); q = s.f[i]; m0, m1 = new[k], new[k + 1]
            if q[(q.index(a0) + 1) % len(q)] == a1: s.f[i] = [a0, a1, m1, m0]; s.face([m0, m1, b1, b0])
            else: s.f[i] = [a1, a0, m0, m1]; s.face([m1, m0, b0, b1])
        return new

    def dissolve(s, a, b):
        """Takes away the edge between two points: the two faces at its sides become one. Two triangles give a face of four sides"""
        at = {}
        for i, q in s.faces():
            for k in range(len(q)):
                if (q[k], q[(k + 1) % len(q)]) in ((a, b), (b, a)): at[q[k]] = (i, k)
        if set(at) != {a, b}: raise ValueError(f"dissolve: the edge {a}-{b} is not between two faces")
        (i, k), (j, l) = at[a], at[b]; p, q = s.f[i], s.f[j]      # p has a -> b, and q has b -> a
        s.f[i] = p[k + 1:] + p[:k] + q[l + 1:] + q[:l]; s.f[j] = None; s.cell = {e: (i if f == j else f) for e, f in s.cell.items()}

    def move(s, points, how):
        for p in points: s.v[p] = V(how(s.v[p]))

    def holes(s):
        """The open loops, in order. Those of the middle (x = 0) are not holes: the mirror closes them"""
        free = {a: b for a, b in s.rim([i for i, _ in s.faces()]) if abs(s.v[a].x) > 1e-7 or abs(s.v[b].x) > 1e-7}; out = []
        while free:
            a = next((a for a in free if a not in free.values()), next(iter(free))); loop = [a]      # an open chain begins where nothing arrives
            while loop[-1] in free: b = free.pop(loop[-1]); loop.append(b) if b != loop[0] else None
            out.append(loop)
        return out

    def whole(s, half=False):
        """Points and faces of both halves"""
        other = [i if abs(p.x) < 1e-7 or half else len(s.v) + i for i, p in enumerate(s.v)]
        return s.v + ([] if half else [V((-p.x, p.y, p.z)) for p in s.v]), [q for _, q in s.faces()] + ([] if half else [[other[i] for i in reversed(q)] for _, q in s.faces()])

    def into(s, b, colour, w, name="part"):
        v, f = s.whole(); used = sorted({i for q in f for i in q}); at = {i: k for k, i in enumerate(used)}
        b.add([v[i] for i in used], [[at[i] for i in q] for q in f], colour, w, name=name, turn=False)
