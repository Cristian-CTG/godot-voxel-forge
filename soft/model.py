"""Modelling as it is done by hand: half a mesh and its mirror, rings, extrude, delete and loop cut.
A part written with these steps can be stopped at any of them and looked at, as a tutorial is followed.

    m = Model(); rows = m.tube([ring, ring, ...])        # rings from the middle of the front to the middle of the back, on the side of +x
    new, side = m.extrude([m.cell[a, b], ...], place)      # place(point, number) says where each new point goes
    m.delete([side[a, b]]); m.cut(rows[0], rows[1], .5)    # a hole, and a loop between two rows
    m.merge(a, b)                                          # two points become one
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
