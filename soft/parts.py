"""The parts of a low poly person, each one made with the steps of LOW POLY PROS and stopped at the one that is asked for.
For now, the trunk: torso(P, step). Numbers are shares of the height of the person."""
from .model import Model
from .shape import V

TORSO = ["a cylinder of 12 sides without lids, a band at the waist", "pulled up: a ring under the armpits, the widest, and one at the base of the neck. From the front, a bottle",
         "from the side: each ring is moved and leant. The spine is an S: the upper back round, the small of the back well in at the waist", "the neck: a short pull, leant forward", "half is deleted: the mirror makes it",
         "the shoulder: the two faces of the side of the upper row, pulled out as a block", "made round, and its two faces below deleted: a hole of 6 points that looks down, for the arm",
         "the waist goes down and leans, and a loop under the chest, arched",
         "the hips: two rows pulled down and opened as a short skirt. Its edge is a V from the front: low in the middle, high at the sides", "from the side: the seat goes back from the small of the back, which ends the S of the spine, and the rings are arched",
         "a loop along the whole back, close to the middle, from the edge to the base of the neck: a narrow strip between both sides of the seat", "the bridge: the edge of the middle of the front is joined to that strip, with two cuts. At each side, a hole of 8 points for the leg"]


def torso(P, step=len(TORSO)):
    """Returns the Model and {name: row of points}"""
    T, z = P.T, P.at_trunk; m = Model(); ring = lambda h, w, b, f, p=2.2: P.ring(h, w * T, b * T, f * T, p)
    # the profile is that of his sheet, height by height. Back, from the neck down: -.030, -.044 at the shoulder blades, -.024 at the waist, -.041, -.067 at the seat
    hw, wz, az, sz, nz = P.waist * .90, z(.426), z(.787), z(.944), z(1.0)      # measured on his: the upper row is tall, and the slope to the neck very low
    if step == 1: return m, dict(zip(("waist", "top"), m.tube([ring(wz, hw, -hw * .85, hw * .85, 2.0), ring(wz + .05 * T, hw, -hw * .85, hw * .85, 2.0)])))
    side = step >= 3; A = P.chest * 1.14      # half width under the armpits
    rings = [ring(wz, hw, -.024 if side else -hw * .85, .049 if side else hw * .85), ring(az, A, -.0445 if side else -hw * .85, .049 if side else hw * .85, 2.3),
             ring(sz, A * .81, -.040 if side else -hw * .8, .024 if side else hw * .8, 2.3), ring(nz, P.neck * 1.3, -.028 if side else -P.neck * 1.3, .012 if side else P.neck * 1.3, 2.0)]
    if step >= 4: rings.append(ring(P.chin + .012 * T, P.neck, -.014, .019, 2.0))
    rows = m.tube(rings); R = dict(zip(("waist", "armpit", "shoulder", "neck", "throat"), rows))
    if step >= 6:
        a, s = R["armpit"], R["shoulder"]; out = P.shoulders * 1.064 * T; mid = sum((m.v[p] for p in a[2:5] + s[2:5]), V()) / 6; soft = step >= 7
        def place(p, i):
            k = (a + s).index(i) % 7; top = i in s; y = mid.y - .006 * T + (p.y - mid.y) * (.80 if soft else .95)
            if not soft: return V((out * .97, y, p.z))
            return V((out * (1.0 if k == 3 else .93), y, sz - .010 * T if top else az + (.012 if k == 3 else .010) * T))      # a short wing: the line from the neck goes on to its tip, and it is a quarter as tall as the row
        new, around = m.extrude([m.cell[a[2], a[3]], m.cell[a[3], a[4]]], place); R["cap"] = [new[i] for i in a[2:5]] + [new[i] for i in s[2:5]]
        if soft: m.delete([around[a[3], a[2]], around[a[4], a[3]]]); R["arm"] = a[2:5] + [new[i] for i in reversed(a[2:5])]
    if step >= 8:
        for k, p in enumerate(R["waist"]): q = m.v[p]; m.v[p] = V((q.x, q.y, z(.40) + (.5 - k / 6) * -.020 * T))      # lower in front
        R["under"] = m.cut(R["waist"], R["armpit"], .58, lambda p, k: V((p.x, p.y + (.004 * T if k < 2 else 0), p.z + (.008 * T if k < 2 else 0))))
    if step >= 9:
        side = step >= 10; c = P.crotch / T      # a cone: straight from the waist to the edge, which is as wide as the shoulders
        edge = ring(0, P.hips * 1.03, -.067 if side else -.052, .053 if side else .052, 2.35); hip = ring(0, P.hips * .80, -.041 if side else -.046, .052 if side else .046, 2.3)
        lift = lambda row, up: [V((p.x, p.y, (c + u) * T)) for p, u in zip(row, up)]
        edge = lift(edge, (.026, .029, .040, .050, .043, .031, .027)); hip = lift(hip, (.080, .081, .084, .087, .090, .091, .091) if side else (.086,) * 7)
        if side: edge[6] = V((0, edge[6].y * .80, edge[6].z)); hip[6] = V((0, hip[6].y * .90, hip[6].z))      # the valley between both sides of the seat
        R["edge"], R["hip"] = [m.put(q) for q in edge], [m.put(q) for q in hip]; m.strip(R["edge"], R["hip"]); m.strip(R["hip"], R["waist"])
    if step >= 11:
        rows = [R[k] for k in ("edge", "hip", "waist", "under", "armpit", "shoulder", "neck")]; near = [m.v[r[5]].x for r in rows]      # narrow between both sides of the seat, wider at the shoulder blades, and it closes at the neck
        m.column(rows, 5, .70, lambda q, j: V((min((.011, .013, .017, .021, .024, .021, .012)[j] * T, near[j] * .6), q.y, q.z)))
    if step >= 12:
        e = R["edge"]; c = P.crotch; cuts = [(.022, .018), (.013, -.024)]; mids = [m.put((0, y * T, c)) for _, y in cuts]; sides = [m.put((x * T, y * T, c + .001 * T)) for x, y in cuts]
        m.face([e[1], sides[0], mids[0], e[0]]); m.face([sides[0], sides[1], mids[1], mids[0]]); m.face([sides[1], e[6], e[7], mids[1]]); R["leg"] = e[1:7] + sides[::-1]
    return m, R
