"""A low poly person as ONE skin, made the way the channel LOW POLY PROS models by hand, and dressed with faces of its own body.

    P = Person(tall=1.7, heads=6)      # measures; everything else has a usual value
    BONES, HALF = P.BONES, P.HALF
    def build():
        b = Body(); m = P.mesh("skin")
        m.wear("shirt", m.torso(.25) | m.arms(0, .4), "blue", .010)
        m.wear("trousers", m.hips(.25) | m.legs(0, .9), "dark", .012)
        m.into(b); return b

Why the numbers of points are these: a trunk of 12 leaves a hole of exactly 6 at each shoulder and of 8 at each hip, so an arm of 6 and a leg of 8 join it edge to edge, without loose triangles."""
import itertools, math
from .shape import Body, V, across, frame, pinch, skin

SKINS = itertools.count(1)
mix = lambda a, b, k: {a: 1 - k, b: k}


class Person:
    """Measures of a body. Widths are half widths; all of them are shares of the height, except tall (metres) and heads (how many heads tall it is)"""
    USUAL = dict(tall=1.7, heads=6.6, legs=.53, shoulders=.078, chest=.056, waist=.048, hips=.078, deep=.055, bust=0.0, belly=0.0, neck=.0165, arm=.0150, thigh=.034, calf=.025, hand=.85, foot=.85, head=.67, jaw=.55, fingers=4, spread=8, cuts=None, sheet=None, ahead=0.0)

    def __init__(s, **own):
        odd = set(own) - set(s.USUAL)
        if odd: raise ValueError(f"Person: there is no measure {', '.join(sorted(odd))}. There are: {', '.join(s.USUAL)}")
        for k, v in {**s.USUAL, **own}.items(): setattr(s, k, v)
        if not 2 <= s.heads <= 9 or s.tall <= 0 or s.fingers not in (3, 4): raise ValueError("Person: heads goes from 2 to 9, tall is more than 0 and fingers are 3 or 4")
        s.cuts = s.cuts or {}
        if set(s.cuts) - {"arm", "leg"} or any(not .02 <= t <= .98 for l in s.cuts.values() for t in l): raise ValueError("Person: cuts is {'arm': [.3], 'leg': [.2]}, with shares of the way from .02 to .98")
        if s.sheet is not None and set(s.sheet) != {"trunk", "leg", "arm", "joints"}: raise ValueError("Person: sheet is {'trunk': [(height, half width, back, front)], 'leg': [(height, inner, outer, back, front)], 'arm': [(share from shoulder to wrist, half width, half depth)], 'joints': {shoulder, elbow, wrist, knee, ankle: (x, f, height)}}, all in shares of the height")
        T = s.T = s.tall
        s.h = T / s.heads; s.chin = T - s.h; s.crotch = T * s.legs * min(1, s.chin / (T * .80))      # a big head takes its room from the legs too
        s.trunk = s.chin - T * .028 * min(1.3, s.chin / (T * .84)) - s.crotch; z = s.at_trunk
        sh, hip = V((s.shoulders * T * .90, -.006 * T, z(.90))), V((s.hips * T * .55, 0, s.crotch + .035 * T))
        long = sh.z - s.crotch; a = math.radians(s.spread); way = V((math.sin(a), 0, -math.cos(a)))
        el = sh + way * (long * .54) + V((0, -.004 * T, 0)); wr = el + way * (long * .48) + V((0, .016 * T, 0)); s.palm = .050 * T * s.hand; tip = wr + way * s.palm
        s.top = sh; sh = V((s.shoulders * T * .97, -.006 * T, z(.915)))      # where the arm is drawn from, and where it turns: high and outside, or the shoulder gets a neck when the arm goes up
        knee, ankle = V((max(s.hips * .44, s.thigh * .95) * T, -.010 * T, s.crotch * .57)), V((max(s.hips * .40, s.calf * 1.15) * T, -.024 * T, .045 * T))
        if s.sheet:      # the joints are where the drawing has them
            J = {k: V(p) * T for k, p in s.sheet["joints"].items()}; s.top, el, wr, knee, ankle = (J[k] for k in ("shoulder", "elbow", "wrist", "knee", "ankle")); way = (wr - el).normalized(); way = (way + V((0, 0, -.9))).normalized(); tip = wr + way * s.palm; sh = V((s.top.x, s.top.y, s.top.z)); hip = V((s.at_sheet("leg", s.crotch / T - .02)[1] * T * .52, .008 * T, s.crotch + .035 * T))
        nk = V((0, 0, z(1.0))); s.sh, s.el, s.wr, s.hip, s.knee, s.ankle, s.way = sh, el, wr, hip, knee, ankle, way
        B = {"Root": ("", (0, 0, 0), (0, .1 * T, 0)), "Body": ("Root", (0, 0, s.crotch + .05 * T), (0, 0, z(.38))), "Chest": ("Body", (0, 0, z(.38)), (0, 0, z(.9))), "Neck": ("Chest", nk, (0, 0, s.chin + .02 * T)), "Head": ("Neck", (0, 0, s.chin + .02 * T), (0, 0, T)),
             "Shoulder.L": ("Chest", (.02 * T, 0, sh.z), sh), "UpperArm.L": ("Shoulder.L", sh, el), "LowerArm.L": ("UpperArm.L", el, wr), "Wrist.L": ("LowerArm.L", wr, tip),
             "UpperLeg.L": ("Body", hip, knee), "LowerLeg.L": ("UpperLeg.L", knee, ankle), "Foot.L": ("LowerLeg.L", ankle, (ankle.x + .01 * T, .085 * T * s.foot, .015 * T))}
        s.finger = []; wide = .0125 * T * s.hand
        for i, (n, l) in enumerate(zip(("Index", "Middle", "Ring", "Pinky"), (.92, 1, .94, .76))):
            if i >= s.fingers: break
            f = ((s.fingers - 1) / 2 - i) * wide * (4 / s.fingers) ** .6; root = tip + V((0, f, 0)); l *= .038 * T * s.hand
            s.finger.append((n, root, l)); B[n + "2.L"] = ("Wrist.L", root, root + way * l * .5); B[n + "3.L"] = (n + "2.L", root + way * l * .5, root + way * l)
        s.BONES = {k: (p, tuple(a), tuple(b)) for k, (p, a, b) in B.items()}; s.HALF = {"LowerLeg.L", "LowerArm.L", "UpperArm.L"}
        s.HEAD = (0, 0, s.chin + s.h * .5, s.h * 1.5)

    def at_sheet(s, part, z):
        """What the drawing says at a height (or a share, for the arm): the numbers of its row, between the two nearest"""
        L = sorted(s.sheet[part]); z = max(L[0][0], min(L[-1][0], z)); i = next((i for i in range(len(L) - 2) if z <= L[i + 1][0]), len(L) - 2); k = (z - L[i][0]) / (L[i + 1][0] - L[i][0]); return [x + (y - x) * k for x, y in zip(L[i][1:], L[i + 1][1:])]

    def at_trunk(s, k): return s.crotch + s.trunk * k

    def ring(s, z, hx, back, front, p=2.2, tilt=0.0):
        """Half of a ring of 12, from the middle of the front to the middle of the back. tilt: how much higher the sides are"""
        m, r, out = (front + back) / 2, (front - back) / 2, []
        for k in range(7):
            a = math.pi * k / 6; x, f = math.sin(a), math.cos(a)
            out.append(V((abs(x) ** (2 / p) * hx if 0 < k < 6 else 0.0, m + math.copysign(abs(f) ** (2 / p), f) * r if k != 3 else m, z + tilt * x * x)))
        return out

    def on_head(s, angle, at, out=0.0):
        """A place on the head: degrees from the front towards its left, height from the chin (0) to the top (1), and how far out, in shares of the head. For hair, hats, glasses and horns"""
        h, hw = s.h, s.head * s.h / 2; R = ((-.30, .60, -.20, .20), (.0, .66, -.20, .33), (.28, .66 + s.jaw * .48, -.25, .415), (.44, 1.0, -.345, .425), (.645, 1.0, -.355, .425), (.825, .90, -.315, .375), (.955, .52, -.13, .24), (1.0, .02, .04, .08)); at_ = max(R[0][0], min(1.0, at))
        i = next(i for i in range(len(R) - 1) if at_ <= R[i + 1][0]); k = (at_ - R[i][0]) / (R[i + 1][0] - R[i][0]); w, b_, f = (x + (y - x) * k for x, y in zip(R[i][1:], R[i + 1][1:])); b_, f = b_ + s.ahead * .5, f + s.ahead; a = math.radians(angle); x, y = math.sin(a), math.cos(a); up = max(0, (at_ - .66) / .34)
        return V((x * (w * hw + out * h * (1 - up * .6)), (b_ + f) / 2 * h + y * ((f - b_) / 2 * h + out * h * (1 - up * .6)), s.chin + (at + out * up) * h))

    def mesh(s, skin_="skin"): return Mesh(s, skin_)


class Mesh:
    """The skin of a Person, face by face, with what each face is: (region, side, row, share of the way, column)"""
    def __init__(s, P, colour):
        s.P, s.v, s.w, s.f, s.tag, s.ix, s.colour = P, [], [], [], [], {}, colour
        s.layers, s.skin = [], next(SKINS)
        s._trunk(); s._arm(); s._leg(); s._mirror()
        s.normal = [V() for _ in s.v]
        for q in s.f:
            n = V()
            for i in range(1, len(q) - 1): n = n + (s.v[q[i]] - s.v[q[0]]).cross(s.v[q[i + 1]] - s.v[q[0]])
            for i in q: s.normal[i] = s.normal[i] + n.normalized()
        s.normal = [n.normalized() for n in s.normal]
        s.paint = {i: colour for i in range(len(s.f))}; s.bare = dict(s.paint)

    def put(s, p, w):
        p = V(p); k = tuple(round(x, 6) for x in p)
        if k not in s.ix: s.ix[k] = len(s.v); s.v.append(p); s.w.append(dict(w))
        return s.ix[k]

    def face(s, q, *tag):
        q = [i for n, i in enumerate(q) if i != q[n - 1]]
        if len(q) > 2: s.f.append(q); s.tag.append(tag)

    def _trunk(s):
        P, T, z = s.P, s.P.T, s.P.at_trunk; D = P.deep * T; hip, wa, ch, sh = (getattr(P, k) * T for k in ("hips", "waist", "chest", "shoulders")); nk = P.neck * T; bust, belly = P.bust * T, P.belly * T
        body, waist, chest, neck, head = {"Body": 1}, mix("Body", "Chest", .5), {"Chest": 1}, mix("Chest", "Neck", .5), {"Head": 1}
        # from the crease of the leg up. The seat has a row of its own, and its crease goes under it; the shoulder comes down over the arm, which goes into it from below, at the height of the armpit
        up = lambda ring, l: [V((p.x, p.y, P.crotch + k * T)) for p, k in zip(ring, l)]      # heights over the crotch, from the middle of the front to that of the back
        H = up(P.ring(0, hip, -D * 1.02, D * .74, 2.3), (.008, .020, .036, .036, .018, -.004, .000)); H[6] = V((0, -D * .74, H[6].z)); H[0] = V((0, D * .60, H[0].z))
        G = up(P.ring(0, hip * 1.01, -D * 1.20, D * .84 + belly * .7, 2.35), (.062, .062, .064, .062, .050, .032, .036)); G[6] = G[6] + V((0, D * .20, 0))
        R = [(H, body), (G, body), (P.ring(z(.31), hip * .84 + belly * .5, -D * .98, D * .94 + belly, 2.25), body), (P.ring(z(.46), wa + belly * .6, -D * .64, D * 1.02 + belly, 2.15), waist), (P.ring(z(.63), (wa + ch) / 2 + belly * .2, -D * .62, D * 1.10 + belly * .4, 2.25), chest)]
        A = P.ring(z(.79), ch, -D * .70, D * 1.04, 2.3); A[3] = V((ch * .99, -D * .02, A[3].z + .010 * T)); A[4] = A[4] + V((ch * .04, -D * .12, .004 * T))
        ar = P.arm * T; S = P.ring(z(.87), sh, -D * .72, D * .80, 2.3)
        S[2], S[3], S[4] = V((sh - ar * .45, ar * .9 + D * .22, S[2].z - .012 * T)), V((sh + ar * .40, -.006 * T, S[3].z - .020 * T)), V((sh - ar * .30, -ar * 1.60, S[4].z - .014 * T))
        U = P.ring(z(.935), sh * .86, -D * .62, D * .44, 2.3); U[2], U[3], U[4] = V((sh * .78, ar * .85 + D * .08, U[2].z + .001 * T)), V((sh * .98, -.006 * T, U[3].z - .006 * T)), V((sh * .78, -ar * 1.25, U[4].z + .001 * T)); U[0] = U[0] + V((0, .002 * T, -.008 * T)); U[1] = U[1] + V((-sh * .04, .002 * T, -.004 * T))
        if P.sheet:
            def cut(k, p=2.3, tilt=(0,) * 7):      # a ring as wide and as deep as the drawing at its height; each point takes the numbers of its own height, because rings lean
                m = [P.at_sheet("trunk", z(k) / T + t) for t in tilt]; return [V((P.ring(0, m[q][0] * T, m[q][1] * T, m[q][2] * T, p)[q].x, P.ring(0, m[q][0] * T, m[q][1] * T, m[q][2] * T, p)[q].y, z(k) + t * T)) for q, t in enumerate(tilt)]
            R[0] = (cut(0, 2.3, (.000, .010, .026, .030, .014, -.006, -.002)), body); R[1] = (cut(.13, 2.3, (.012, .010, .006, .002, -.002, -.004, -.004)), body); R[2] = (cut(.30, 2.3, (-.006, -.003, 0, .004, .006, .008, .008)), body); R[3] = (cut(.465, 2.2), waist); R[4] = (cut(.64, 2.3), chest); A = cut(.765, 2.35)
            for r in (0, 1, 2):      # the drawing from the side shows the cheek and not the valley: the points beside the middle are the ones that reach it
                q, lim = R[r][0][5], P.at_sheet("trunk", R[r][0][5].z / T)[1] * T; R[r][0][5] = V((q.x, lim, q.z)); q = R[r][0][4]; R[r][0][4] = V((q.x, q.y + (lim - q.y) * .35, q.z))
            for r, k in ((0, .78), (1, .82)): q = R[r][0][6]; R[r][0][6] = V((0, q.y * k, q.z))      # the valley between both sides of the seat
            ch = A[3].x; st, sm = P.at_sheet("trunk", z(.87) / T), P.top; S = P.ring(z(.87), sh, st[1] * T, st[2] * T, 2.3); st = P.at_sheet("trunk", z(.945) / T); U = P.ring(z(.945), sh * .8, st[1] * T, st[2] * T, 2.3); aw, ad = P.at_sheet("arm", .12); aw *= T; ad *= T
            S[2], S[3], S[4] = V((sm.x - aw * .55, sm.y + ad * .95, S[2].z - .008 * T)), V((sm.x + aw * 1.12, sm.y, S[3].z - .016 * T)), V((sm.x - aw * .45, sm.y - ad * 1.0, S[4].z - .010 * T))
            U[2], U[3], U[4] = V((sm.x - aw * .60, sm.y + ad * .66, U[2].z + .001 * T)), V((sm.x + aw * .58, sm.y, U[3].z - .003 * T)), V((sm.x - aw * .60, sm.y - ad * .78, U[4].z + .001 * T))
        if bust > 0:      # the loop under the chest goes up in front, and arches: what is below hangs from it
            for k, t in (((0, .625), (1, .600), (2, .610), (3, .640)) if P.sheet else ((0, .700), (1, .690), (2, .675), (3, .65))): q = R[4][0][k]; R[4][0][k] = V((q.x, q.y, z(t)))
            A[0] = V((0, A[0].y, z(.715 if P.sheet else .815)))      # at the height of the peaks: there a cloth is pulled straight from one to the other
        N = P.ring(z(1.0), nk * 1.08, -nk * 1.45, nk * 1.15, 2.0, .004 * T)
        if P.sheet: st = P.at_sheet("trunk", z(1.0) / T); N = P.ring(z(1.0), st[0] * T, st[1] * T, st[2] * T, 2.0, .004 * T)
        R += [(A, chest), (S, chest), (U, chest), (N, neck)]
        own = {5: {"Chest": .3, "Shoulder.L": .35, "UpperArm.L": .35}, 6: {"Shoulder.L": .15, "UpperArm.L": .85}, 7: {"Chest": .3, "Shoulder.L": .35, "UpperArm.L": .35}}; rows = []
        for r, (pts, w) in enumerate(R):
            rows.append([s.put(p, own[r] if r in own and k in (2, 3, 4) else {"Body": .7, "UpperLeg.L": .3} if r == 0 and k in (2, 3, 4) else w) for k, p in enumerate(pts)])
        h, top = P.h, P.T; hw = P.head * h / 2; c, j = P.chin, P.jaw
        # the head, measured on his: as an egg seen from the front, flat in the face, and its back goes up from the nape. Each ring: width, back, front, and heights from the front to the back, in shares of the head
        def round_(w, b_, f, lo, hi, p=2.3): return [V((q.x, q.y, c + h * (lo + (hi - lo) * (k / 6) ** 1.5))) for k, q in enumerate(P.ring(0, hw * w, (b_ + P.ahead * .5) * h, (f + P.ahead) * h, p))]
        under = [V((q.x, q.y + P.ahead * h * .9, c + h * (.05 + .09 * k / 6))) for k, q in enumerate(P.ring(0, nk * 1.0, -.03 * h - nk, .03 * h + nk, 2.0))]
        jaw = [V((hw * x * (1 if k < 2 else .72 + j * .5), (f + P.ahead * (1.5 if k < 3 else .5)) * h, c + z_ * h)) for k, (x, f, z_) in enumerate(((0, .345, 0), (.28 + .28 * j, .325, .035), (.74, .215, .125), (.80, .06, .165), (.62, -.05, .19), (.34, -.105, .19), (0, -.125, .18)))]
        for pts, w in ((under, mix("Neck", "Head", .6)), (jaw, head), (round_(.66 + j * .48, -.25, .415, .21, .37), head), (round_(1.0, -.345, .425, .40, .49), head), (round_(1.0, -.355, .425, .63, .66), head), (round_(.90, -.315, .375, .82, .83, 2.2), head), (round_(.52, -.13, .24, .96, .95, 2.0), head)):
            rows.append([s.put(p, w) for p in pts])
        C = s.put((0, -.004 * T, P.crotch), body); wide = min(.011 * T, hip * .16); seam = mix("Body", "UpperLeg.L", .25); front, rear = s.v[rows[0][0]], s.v[rows[0][6]]
        strip = [s.put((wide, front.y - .002 * T, front.z + .002 * T), seam), s.put((wide, -.004 * T, P.crotch + .001 * T), seam), s.put((wide, rear.y - .006 * T, rear.z - .002 * T), seam)]
        where = ["hips"] * 2 + ["torso"] * 6 + ["neck"] * 2 + ["head"] * 5
        for r in range(len(rows) - 1):
            for k in range(6):
                if r == 5 and k in (2, 3): continue      # the hole of the arm
                if bust > 0 and r in (4, 5) and k < 2: continue      # two shapes go there, see below
                if r == 0 and k in (0, 5):      # the strip between the legs ends here in a point
                    m_, q_ = (rows[0][0], rows[1][0]) if k == 0 else (rows[0][6], rows[1][6]); side_ = strip[0 if k == 0 else 2]; a_, b_ = (rows[0][1], rows[1][1]) if k == 0 else (rows[0][5], rows[1][5])
                    s.face([side_, q_, b_, a_] if k == 0 else [a_, b_, q_, side_], "hips", "L", 0, 0, k); s.face([m_, q_, side_] if k == 0 else [side_, q_, m_], "hips", "L", 0, 0, k); continue
                share = (r - 2) / 5 if 2 <= r < 8 else r / 2 if r < 2 else (r - 10) / 5 if r >= 10 else 0
                s.face([rows[r][k], rows[r + 1][k], rows[r + 1][k + 1], rows[r][k + 1]], where[r], "L", r, share, k)
        s.rings = {"trunk": rows}
        if bust > 0:
            # as he does it: the shape is cut out of the chest and a round one is joined to its edge. The edge stays on the chest, so there is a valley in the middle; long and sloping above, short below
            lo, mi, hi = rows[4], rows[5], rows[6]; edge = [lo[0], lo[1], lo[2], mi[2], hi[2], hi[1], hi[0], mi[0]]; e = [s.v[i] for i in edge]
            z0, z1 = s.v[lo[1]].z, s.v[hi[1]].z; high = z1 - z0; y0 = sum(p.y for p in e) / 8; x0, zp = ch * .54, z0 + high * .40; peak = V((x0, y0 + bust, zp)); inner = []
            # round below, and above a long slope that ends in a point towards the collar bone
            for x, z_, f in ((-.80, -.74, .60), (.02, -1.06, .70), (.80, -.72, .58), (1.06, .10, .64), (.70, 1.05, .46), (.02, 1.62, .32), (-.78, 1.0, .46), (-.92, .08, .66)):
                inner.append(s.put((x0 + x * ch * .41, y0 + bust * f, zp + z_ * high * .27), chest))
            m_ = s.put(peak, chest)
            for q in range(8): r = 4 if q in (0, 1, 2, 7) else 5; s.face([edge[q], edge[(q + 1) % 8], inner[(q + 1) % 8], inner[q]], "torso", "L", r, .7 if 3 <= q <= 6 else (r - 2) / 5, 0 if q in (0, 5, 6, 7) else 1)
            for q in (1, 3, 5, 7): r = 4 if q in (1, 7) else 5; s.face([inner[q], m_, inner[(q - 2) % 8], inner[q - 1]][::-1], "torso", "L", r, (r - 2) / 5, 0 if q in (5, 7) else 1)
        t = s.put((0, h * .06, top), head)
        for k in range(6): s.face([rows[-1][k], t, rows[-1][k + 1]], "head", "L", len(rows) - 1, 1.0, k)
        s.face([rows[0][0], strip[0], strip[1], C], "hips", "L", 0, 0, 6); s.face([C, strip[1], strip[2], rows[0][6]], "hips", "L", 0, 0, 7)
        a, sh_, h_ = rows[5], rows[6], rows[0]; s.arm_hole = [sh_[3], sh_[2], a[2], a[3], a[4], sh_[4]]; s.leg_hole = [h_[3], h_[2], h_[1], *strip, h_[5], h_[4]]

    def _tube(s, first, rings, ws, cols, region, shares):
        """Rings joined to a hole that is already in the skin"""
        # a loop more where a sleeve or a pair of shorts ends: the skin has to bend there as the cloth does
        flat = lambda w, n: w if isinstance(w, list) else [w] * n
        for t in sorted(s.P.cuts.get(region, ())):
            i = next((i for i, x in enumerate(shares) if x >= t - 1e-6), None)
            if i is None or abs(shares[i] - t) < .012: continue
            old, n = ([s.v[q] for q in first], [s.w[q] for q in first]) if i == 0 else (rings[i - 1], flat(ws[i - 1], len(first))), len(first); lo = shares[i - 1] if i else 0.0; k = (t - lo) / (shares[i] - lo); new = flat(ws[i], n)
            cut = [V(a).lerp(b_, k) for a, b_ in zip(old[0], rings[i])]; n_ = len(cut); m = sum(cut, V()) / n_; way = (sum((V(p) for p in rings[i]), V()) / n_ - sum((V(p) for p in old[0]), V()) / n_).normalized()
            cut = [p - way * (p - m).dot(way) for p in cut]      # the edge of a cloth is straight, although the loops of the body lean
            rings = rings[:i] + [cut] + rings[i:]
            ws = list(ws[:i]) + [[{o: x.get(o, 0) * (1 - k) + y.get(o, 0) * k for o in {**x, **y}} for x, y in zip(old[1], new)]] + list(ws[i:]); shares = shares[:i] + [t] + shares[i:]
        before = first; s.rings[region] = [list(first)]
        for r, (pts, w) in enumerate(zip(rings, ws)):
            now = [s.put(p, w[q] if isinstance(w, list) else w) for q, p in enumerate(pts)]
            for q in range(len(now)): s.face([before[q], before[(q + 1) % len(now)], now[(q + 1) % len(now)], now[q]], region, "L", r, shares[r], q)
            before = now; s.rings[region].append(list(now))
        return before

    def _arm(s):
        P, T = s.P, s.P.T; r = P.arm * T; sh, el, wr = P.top, P.el, P.wr; up, low = {"UpperArm.L": 1}, {"LowerArm.L": 1}
        # (place, half width outwards, half depth, how far its middle goes out): the muscles lean, they are not a pipe
        L = [(sh.lerp(el, .38), r * 1.02, r * 1.38, .06, up, .16), (el + (sh - el) * .13, r * .84, r * 1.16, 0, mix("UpperArm.L", "LowerArm.L", .1), .46), (el, r * .82, r * 1.14, 0, mix("UpperArm.L", "LowerArm.L", .5), .52),
             (el + (wr - el) * .14, r * .88, r * 1.20, 0, mix("UpperArm.L", "LowerArm.L", .9), .58), (el.lerp(wr, .36), r * .92, r * 1.26, .04, low, .68), (wr, r * .58, r * .84, 0, mix("LowerArm.L", "Wrist.L", .5), 1.0)]
        if P.sheet:
            whole = (el - sh).length + (wr - el).length
            def fit(l): k = (l[0] - sh).length / whole if l[0].z > el.z + 1e-6 else ((el - sh).length + (l[0] - el).length) / whole; o, d = P.at_sheet("arm", k); return (l[0], o * T, d * T, 0, *l[4:])
            L = [fit(l) for l in L]
        rings = []
        for at, o, d, off, _, _ in L:
            t = (wr - el if at.z < el.z - 1e-6 else el - sh).normalized(); out = V((-t.z, 0, t.x)).normalized(); fw = out.cross(t); fw = fw if fw.y > 0 else -fw; m = at + out * r * off
            rings.append([m + out * math.cos(math.pi * q / 3) * o + fw * math.sin(math.pi * q / 3) * d for q in range(6)])
        rings, ws = pinch(rings, [l[4] for l in L], 2, cap=-1)
        # after the join he cuts one loop more under the shoulder, high outside and low inside: with it the arm goes up and the armpit does not tear
        hole = [s.v[i] for i in s.arm_hole]; loop = [a.lerp(b, k) for a, b, k in zip(hole, rings[0], (.25, .25, .37, .49, .37, .25))]
        rings, ws = [loop] + rings, [{"Shoulder.L": .08, "UpperArm.L": .92}] + list(ws)
        W = s._tube(s.arm_hole, rings, ws, None, "arm", [.07] + [l[5] for l in L]); s._hand(W)

    def _hand(s, W):
        P, T = s.P, s.P.T; k = P.hand * T; w = {"Wrist.L": 1}; way = P.way; out = V((-way.z, 0, way.x)).normalized(); n = P.fingers; wide = .0125 * k * (4 / n) ** .6
        wo, wi = [W[1], W[0], W[5]], [W[2], W[3], W[4]]
        def slab(at, thick, spread, arch=0.0):
            e = [(n / 2 - i) * wide * spread for i in range(n + 1)]; return [[s.put(at + V((0, f, 0)) + out * (sg * thick + arch * (1 - (2 * i / n - 1) ** 2)), w) for i, f in enumerate(e)] for sg in (1, -1)]
        mo, mi = slab(P.wr + way * P.palm * .42, .0115 * k, .92, .002 * k); ko, ki = slab(P.wr + way * P.palm, .0095 * k, 1.0, .002 * k)
        fans = {4: ([0, 0, 1], [0, 1, 2], [1, 2, 3], [2, 3, 4]), 3: ([0, 0, 1], [0, 1, 2], [2, 2, 3])}[n]
        for a, b_ in ((wo, mo), (wi, mi)):      # from 3 points at the wrist to one for each finger
            if n == 4: l = [[a[0], b_[0], b_[1]], [a[0], b_[1], b_[2], a[1]], [a[1], b_[2], b_[3], a[2]], [a[2], b_[3], b_[4]]]
            else: l = [[a[0], b_[0], b_[1]], [a[0], b_[1], a[1]], [a[1], b_[1], b_[2]], [a[1], b_[2], a[2]], [a[2], b_[2], b_[3]]]
            for i, q in enumerate(l): s.face(q if a is wo else q[::-1], "hand", "L", 0, 0, i)
        for a, b_, t in ((mo, ko, 1), (mi, ki, -1)):
            for i in range(n): s.face([a[i], b_[i], b_[i + 1], a[i + 1]][::t], "hand", "L", 1, .5, i)
        s.face([mo[0], mi[0], ki[0], ko[0]], "hand", "L", 1, .5, 8); s.face([wo[2], wi[2], mi[n], mo[n]][::-1], "hand", "L", 0, 0, 9); s.face([mo[n], mi[n], ki[n], ko[n]][::-1], "hand", "L", 1, .5, 9)
        def finger(root, rings, ws, col):
            before = root
            for pts, x in zip(rings, ws):
                now = [s.put(p, x) for p in pts]
                for i in range(4): s.face([before[i], before[(i + 1) % 4], now[(i + 1) % 4], now[i]], "hand", "L", 2, 1, col)
                before = now
            s.face(before, "hand", "L", 2, 1, col)
        for i, (name, at, l) in enumerate(P.finger):
            a, b_ = name + "2.L", name + "3.L"; g = wide * .5
            sq = lambda t, k1, k2: [at + way * l * t + out * x * .0085 * k * k2 + V((0, f * g * k1, 0)) for x, f in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
            finger([ko[i], ki[i], ki[i + 1], ko[i + 1]], [sq(.5, .88, .95), sq(1, .62, .60)], [mix(a, b_, .5), {b_: 1}], 10 + i)
        # the thumb comes out of the front side, between the wrist and the palm
        a = P.wr + way * P.palm * .22; fw = V((0, 1, 0))
        def sq(t, f, g): c = a + way * P.palm * t + fw * f * k - out * .006 * k; return [c + out * g * k - way * g * .9 * k + fw * 0, c - out * g * k - way * g * .9 * k, c - out * g * k + way * g * .9 * k, c + out * g * k + way * g * .9 * k]
        finger([wo[0], wi[0], mi[0], mo[0]], [sq(.45, .034, .0075), sq(.98, .043, .0050)], [w, w], 20)

    def _leg(s):
        P, T = s.P, s.P.T; th, ca = P.thigh * T, P.calf * T; hip, kn, an = P.hip, P.knee, P.ankle; up, low = {"UpperLeg.L": 1}, {"LowerLeg.L": 1}; long = P.crotch - kn.z; top = P.crotch - long * .10; shin = kn.z - an.z; kr = (th + ca) * .37
        # (height, middle x, half width, back, front, share)
        ky, ay = kn.y, an.y; my = ky * .4
        L = [(top, max(th * 1.02 + .003 * T, hip.x), th, -th * 1.52, th * 1.12, mix("Body", "UpperLeg.L", .8), .10), (P.crotch - long * .48, (hip.x + kn.x) / 2 * 1.03, th * .88, my - th * 1.16, my + th * 1.24, up, .28), (kn.z + kr * .80, kn.x, kr * 1.0, ky - kr * 1.05, ky + kr * 1.30, mix("UpperLeg.L", "LowerLeg.L", .1), .47), (kn.z, kn.x, kr * .94, ky - kr * 1.02, ky + kr * 1.28, mix("UpperLeg.L", "LowerLeg.L", .5), .53),
             (kn.z - kr * .80, kn.x, kr * .92, ky - kr * 1.18, ky + kr * 1.10, mix("UpperLeg.L", "LowerLeg.L", .9), .59), (kn.z - shin * .32, kn.x * 1.02, ca, (ky + ay) / 2 - ca * 1.50, (ky + ay) / 2 + ca * .86, low, .70), (an.z + .026 * T, an.x, ca * .55, ay - ca * .86, ay + ca * .56, mix("LowerLeg.L", "Foot.L", .12), .97), (an.z + .004 * T, an.x, ca * .58, ay - ca * .88, ay + ca * .66, mix("LowerLeg.L", "Foot.L", .5), .99)]
        if P.sheet:
            def fit(l, up_=0): i, o, b, f = (q * T for q in P.at_sheet("leg", l[0] / T)); return (l[0], (i + o) / 2, (o - i) / 2, b, f, *l[5:])
            deep = kn.z - an.z; L[1] = (P.crotch - long * .55, *L[1][1:]); L[2], L[4], L[5] = (kn.z + .026 * T, *L[2][1:]), (kn.z - .030 * T, *L[4][1:]), (kn.z - deep * .32, *L[5][1:]); L = [fit(l) for l in L]
        # the loops lean, as the muscles do; under the seat the first one goes down, and there is its crease
        lean = lambda i, a: T * (.010 * math.cos(a) - .012 * max(0, -math.sin(a)) if i == 0 else .012 * math.cos(a) if i == 1 else -.010 * math.sin(a) if i == 5 else 0)
        rings = [[V((x + math.cos(a) * h, (b + f) / 2 + math.sin(a) * (f - b) / 2, z + lean(i, a))) for a in (math.pi * q / 4 for q in range(8))] for i, (z, x, h, b, f, _, _) in enumerate(L)]
        rings, ws = pinch(rings, [l[5] for l in L], 3, cap=1); shares = [l[6] for l in L]
        # the strip of the crease: behind, the seat hangs over it; in front nothing is seen
        hole = [s.v[i] for i in s.leg_hole]; fold = []
        for q, (a, b) in enumerate(zip(hole, rings[0])): back = max(0.0, -math.sin(math.pi * q / 4)); p = a.lerp(b, .45); fold.append(V((p.x, p.y + back * .0025 * T, p.z)) if back > .5 else a)
        rings, ws, shares = [fold] + rings, [mix("Body", "UpperLeg.L", .55)] + list(ws), [.05] + shares
        A = s._tube(s.leg_hole, rings, ws, None, "leg", shares); s._foot(A)

    def _foot(s, A):
        """A wedge: the ankle goes on into the heel, and the faces in front of it are pulled forward in one straight slope, with a loop on the instep"""
        P, T = s.P, s.P.T; k = P.foot * T; w = {"Foot.L": 1}; x, y = P.ankle.x, P.ankle.y; I = []
        for q, (c, f, z) in enumerate(((1, .006, .026), (.70, .034, .035), (0, .042, .039), (-.70, .034, .035), (-1, .006, .026), (-.72, -.021, .024), (0, -.029, .024), (.72, -.021, .024))): I.append(s.put((x + c * .0195 * k, y + f * k, z * k), w))
        for q in range(8): s.face([A[q], A[(q + 1) % 8], I[(q + 1) % 8], I[q]], "foot", "L", 0, 0, q)
        heel = [s.put((x + c * .0205 * k, y + f * k, 0), w) for c, f in ((1, .004), (-1, .004), (-.74, -.026), (0, -.034), (.74, -.026))]      # q 0, 4, 5, 6, 7
        row = lambda f, lo, hi, wide, off: [s.put((x + (off + c * wide) * k, y + (f - abs(c) * lo) * k, z * k), w) for c, z in ((1, hi * .62), (.55, hi * .95), (0, hi), (-.55, hi * .95), (-1, hi * .62))]
        flat = lambda f, lo, wide, off: [s.put((x + (off + c * wide) * k, y + (f - abs(c) * lo) * k, 0), w) for c in (1, .55, 0, -.55, -1)]
        M, N = row(.072, .010, .0235, .0255, .002), row(.104, .018, .0125, .0185, -.002); m, n = flat(.072, .010, .0265, .002), flat(.107, .019, .0195, -.002)
        five = [I[0], I[1], I[2], I[3], I[4]]
        for a, b_, r in ((five, M, 1), (M, N, 2), (N, n, 3)):
            for q in range(4): s.face([a[q], a[q + 1], b_[q + 1], b_[q]], "foot", "L", r, .5, q)
        h0, h4, h5, h6, h7 = heel
        for a, b_, c, d in ((I[4], I[5], h5, h4), (I[5], I[6], h6, h5), (I[6], I[7], h7, h6), (I[7], I[0], h0, h7)): s.face([a, b_, c, d], "foot", "L", 1, .5, 6)
        s.face([I[0], M[0], m[0], h0], "foot", "L", 1, .5, 7); s.face([M[0], N[0], n[0], m[0]], "foot", "L", 2, .5, 7); s.face([h4, m[4], M[4], I[4]], "foot", "L", 1, .5, 7); s.face([m[4], n[4], N[4], M[4]], "foot", "L", 2, .5, 7)
        s.face([h0, m[0], m[4], h4], "sole", "L", 0, 0, 0); s.face([h0, h4, h5, h6, h7], "sole", "L", 0, 0, 1); s.face([m[0], n[0], n[1], n[2], n[3], n[4], m[4]], "sole", "L", 0, 0, 2)

    def _mirror(s):
        """The other side, and every face looking out"""
        other = lambda b: b[:-1] + "R" if b.endswith(".L") else b; new = {}
        for i in range(len(s.v)):
            p = s.v[i]; new[i] = i if abs(p.x) < 1e-7 else s.put((-p.x, p.y, p.z), {other(b): k for b, k in s.w[i].items()})
        for i in range(len(s.f)):
            s.f.append([new[q] for q in reversed(s.f[i])]); t = s.tag[i]; s.tag.append((t[0], "R", *t[2:]))
        from .shape import outwards
        s.f = outwards(s.v, s.f)

    # --- which faces: sets, that are joined with |, cut with & and taken away with - ----------------------------------------------------
    def pick(s, region, lo=0.0, hi=1.0, test=None):
        """Faces of a region whose place along it goes from lo to hi. test: of the middle of the face (x, f, z)"""
        return {i for i, t in enumerate(s.tag) if t[0] == region and lo <= t[3] <= hi and (test is None or test(s.middle(i)))}

    def middle(s, i): q = s.f[i]; return sum((s.v[k] for k in q), V()) / len(q)
    def torso(s, lo=0.0, hi=1.0, test=None): return s.pick("torso", lo, hi, test)
    def hips(s, test=None): return s.pick("hips", test=test)
    def arms(s, lo=0.0, hi=1.0, test=None): return s.pick("arm", lo, hi, test)
    def legs(s, lo=0.0, hi=1.0, test=None): return s.pick("leg", lo, hi, test)
    def hands(s): return s.pick("hand")
    def feet(s): return s.pick("foot") | s.pick("sole")
    def neck(s): return s.pick("neck")
    def head(s, lo=0.0, hi=1.0, test=None): return s.pick("head", lo, hi, test)

    def tint(s, faces, colour):
        """Another colour for some faces of the skin, such as a cheek or the sole"""
        for i in faces: s.bare[i] = colour; s.paint[i] = colour

    def wear(s, name, faces, colour, out=.01, edge=None, under=(), taut=0.0, scoop=False):
        """Clothes: those faces of the body, pushed out (metres, or a function of the place), with the rim closed inwards. The skin below is taken away: it cannot come out, and it costs nothing.
        edge: another colour for the rim. under: names of clothes that stay below, for what is open or wide.
        taut: from 0 to 1, how much the cloth goes straight from one side of the trunk to the other, over the valley of the chest and that of the seat, and does not go into them.
        scoop: the upper edge keeps its curve; without it, a taut cloth has it straight"""
        faces = {i for i in faces}
        if not faces: raise ValueError(f"wear {name}: no face of the body is in there")
        far = out if callable(out) else lambda p: out
        for l in s.layers:
            if l["name"] not in under: l["faces"] -= faces
        for i in faces: s.paint.pop(i, None)
        s.layers.append({"name": name, "faces": set(faces), "all": frozenset(faces), "out": far, "colour": colour, "edge": edge, "taut": taut, "scoop": scoop})

    def rim(s, faces):
        """Edges with only one face of the set, as that face has them"""
        seen = {}
        for i in faces:
            q = s.f[i]
            for a, b in zip(q, q[1:] + q[:1]): seen.setdefault((min(a, b), max(a, b)), []).append((a, b))
        return [l[0] for l in seen.values() if len(l) == 1]

    def shell(s, out):
        """The place of each point of the body when it is pushed out"""
        return lambda i: s.v[i] + s.normal[i] * (out(s.v[i]) if callable(out) else out)

    def stretch(s, l):
        """The place of each point of a garment, and where it goes over a valley, straight between its two sides"""
        place = s.shell(l["out"])
        if not l["taut"]: return place
        on = {k for i in l["all"] if s.tag[i][0] in ("torso", "hips") for k in s.f[i]}; P = {k: place(k) for k in on}; near = .012 * s.P.T; to = {}
        for k, p in P.items():
            side = 1 if s.normal[k].y >= 0 else -1; best = p.y * side
            # the edges that cross the height of this point, farther from the middle: the cloth hangs from them
            for i in l["all"]:
                q = s.f[i]
                for a, c in zip(q, q[1:] + q[:1]):
                    if a not in P or c not in P: continue
                    a_, c_ = P[a], P[c]
                    if min(abs(a_.x), abs(c_.x)) < abs(p.x) - 1e-6 or not min(a_.z, c_.z) - near <= p.z <= max(a_.z, c_.z) + near: continue
                    t = max(0.0, min(1.0, (p.z - a_.z) / (c_.z - a_.z))) if abs(c_.z - a_.z) > 1e-6 else .5; best = max(best, a_.lerp(c_, t).y * side)
            to[k] = V((p.x, p.y + (best * side - p.y) * l["taut"], p.z))
        # the upper edge in front too: straight between its high places, as the row of faces that he adds there
        top = [(a, c) for a, c in s.rim(l["all"]) if a in to and c in to and not l["scoop"]]; low = {}
        for i in l["all"]:
            for k in s.f[i]: low.setdefault(k, []).append(s.middle(i).z)
        edge = {k for e in top for k in e if s.normal[k].y > .15 and s.v[k].z > sum(low[k]) / len(low[k]) + 1e-6}; line = sorted((to[k].x, to[k].z, k) for k in edge); hull = []
        for p in line:
            while len(hull) > 1 and (hull[-1][0] - hull[-2][0]) * (p[1] - hull[-2][1]) >= (p[0] - hull[-2][0]) * (hull[-1][1] - hull[-2][1]): hull.pop()
            hull.append(p)
        for x, z, k in line:
            for (x0, z0, _), (x1, z1, _) in zip(hull, hull[1:]):
                if x0 <= x <= x1 and x1 > x0: up = z0 + (z1 - z0) * (x - x0) / (x1 - x0) - z; to[k] = to[k] + V((0, 0, max(0.0, min(up, .03 * s.P.T)) * l["taut"])); break
        return lambda i: to.get(i) or place(i)

    def into(s, b, name="body", apart=()):
        """Everything to a Body: the skin that is seen, and each garment as a part with its name.
        apart: names of clothes that the game can put on and take off. They come back as {name: Body}, for build() to give and TAKE_OFF to name, and the skin below them stays whole. They have its points and its shares, so they bend with it"""
        odd = set(apart) - {l["name"] for l in s.layers}
        if odd: raise ValueError(f"into: no garment is called {', '.join(sorted(odd))}")
        loose = {}; out_ = b
        for l in s.layers:
            if l["name"] in apart:
                for i in l["all"]:
                    if not any(i in o["faces"] for o in s.layers if o["name"] not in apart): s.paint.setdefault(i, s.bare[i])
        def give(faces, cols, place, extra, label, b=b):
            ix, v, w, f = {}, [], [], []
            def at(i, in_=False):
                if (i, in_) not in ix: ix[i, in_] = len(v); v.append(s.v[i] if in_ else place(i)); w.append(s.w[i])
                return ix[i, in_]
            for i in faces: f.append([at(k) for k in s.f[i]])
            for (x, y), c in extra: f.append([at(y), at(x), at(x, True), at(y, True)]); cols = cols + [c]
            if f: b.one[len(b.names)] = s.skin; b.add(v, f, cols, w, name=label, turn=False)
        left = sorted(s.paint); give(left, [s.paint[i] for i in left], lambda i: s.v[i], [], name)
        def hidden(l, e):
            """Two garments that end at the same edge have their rims one on the other, and they flicker: only the outer one has it"""
            far = lambda o: (s.shell(o["out"])(e[0]) - s.v[e[0]]).length
            return any(o is not l and o["name"] not in apart and tuple(sorted(e)) in rims[id(o)] and (far(o), s.layers.index(o)) > (far(l), s.layers.index(l)) for o in s.layers)
        rims = {id(l): {tuple(sorted(e)) for e in s.rim(l["all"])} for l in s.layers}
        for l in s.layers:
            mine = sorted(l["faces"]); c = l["colour"]; cols = [c(s.tag[i], s.middle(i)) if callable(c) else c for i in mine]
            if mine: give(mine, cols, s.stretch(l), [(e, l["edge"] or max(set(cols), key=cols.count)) for e in s.rim(l["all"]) if not hidden(l, e)], l["name"], loose.setdefault(l["name"], Body()) if l["name"] in apart else out_)
        return loose

    def band(s, b, name, where, at, high, colour, out=.01, thick=.012, side="L", jag=0.0, edge=None):
        """A belt, a bracelet, a collar or a fur cuff: a loop of the body itself, so it has its sides (12, 6 or 8) and its shares, and bends with it.
        where: trunk, arm or leg. at: height in metres for the trunk, or share of the way for the others. high: metres along. side: L, R or both. jag: metres that every other point of the lower edge goes down, as fur or torn cloth"""
        R = s.rings[where]
        whole = [r + [s.ix[tuple(round(x, 6) for x in (-s.v[i].x, s.v[i].y, s.v[i].z))] for i in reversed(r[1:-1])] for r in R[:9]] if where == "trunk" else R
        mid = [sum((s.v[i] for i in r), V()) / len(r) for r in whole]
        if where == "trunk": along = [m.z for m in mid]
        else: along = [0.0]; [along.append(along[-1] + (y - x).length) for x, y in zip(mid, mid[1:])]; at = at * along[-1]
        def ring(t, off, drop=0.0):
            t = max(along[0], min(along[-1], t)); i = next((i for i in range(len(along) - 1) if t <= along[i + 1]), len(along) - 2); k = (t - along[i]) / ((along[i + 1] - along[i]) or 1); m = mid[i].lerp(mid[i + 1], k); way = (mid[i + 1] - mid[i]).normalized() * (-1 if where == "trunk" else 1); out_ = []
            for q, (x, y) in enumerate(zip(whole[i], whole[i + 1])):
                p = s.v[x].lerp(s.v[y], k); d = p - m; d = d - way * d.dot(way); out_.append(p + d.normalized() * off + way * (drop if q % 2 else 0))
            return out_, [{o: s.w[x].get(o, 0) * (1 - k) + s.w[y].get(o, 0) * k for o in {**s.w[x], **s.w[y]}} for x, y in zip(whole[i], whole[i + 1])]
        lo, hi = (at + high / 2, at - high / 2) if where == "trunk" else (at - high / 2, at + high / 2)      # from the body to the tip
        rows = [ring(lo, out - .004), ring(lo, out + thick), ring(hi, out + thick * (1.5 if jag else 1), jag), ring(hi, out - .004)]
        pts, ws = [r[0] for r in rows], [r[1] for r in rows]; flip = lambda l: [[V((-p.x, p.y, p.z)) for p in reversed(r)] for r in l]
        twin = lambda w: {(o[:-1] + "R" if o.endswith(".L") else o): k for o, k in w.items()}
        if where == "trunk" or side in ("L", "both"): b.one[len(b.names)] = s.skin; skin(b, pts, [edge or colour, colour, edge or colour], ws, name, ends=(False, False))
        if where != "trunk" and side in ("R", "both"): b.one[len(b.names)] = s.skin; skin(b, flip(pts), [edge or colour, colour, edge or colour], [[twin(x) for x in reversed(w)] for w in ws], name, ends=(False, False))
        return max(p.y for p in pts[1]), max(p.x for p in pts[1])      # how far it goes ahead and aside: a buckle or a pouch lies there

    # --- what goes on the head ---------------------------------------------------------------------------------------------------------
    def nose(s, b, colour, size=1.0):
        P = s.P; h = P.h; z = P.chin + h * .32; f = h * (.412 + P.ahead * 1.15); k = h * size; w = {"Head": 1}
        b.add([(0, f - .01 * k, z + .11 * k), (.040 * k, f - .02 * k, z), (-.040 * k, f - .02 * k, z), (0, f + .070 * k, z + .005 * k), (0, f - .01 * k, z - .035 * k)], [[0, 3, 1], [0, 2, 3], [3, 2, 4], [1, 3, 4], [0, 1, 4, 2]], colour, w, name="nose")

    def ears(s, b, colour, size=1.0, point=0.0):
        """point: metres that the tip goes out and up, for an elf or an orc"""
        P = s.P; h = P.h; x = P.head * h / 2; k = h * size
        for g in (1, -1):
            at = lambda dx, f, z: (g * (x + dx * k), f * k + (.05 + P.ahead * .7) * h, P.chin + h * .38 + z * k); tip = V(at(.075, -.085, .12)) + V((g * point, -point * .55, point * .45))
            b.add([at(-.05, .05, .10), at(-.05, -.07, .11), at(-.05, -.05, -.09), at(-.05, .045, -.07), at(.045, .035, .085), tip, at(.045, -.045, -.06), at(.02, .04, -.05)], [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7], [0, 3, 2, 1]], colour, {"Head": 1}, name="ear")

    def cap(s, colour, faces=None, out=.03, name="hair"):
        """Hair that begins as the head itself: its own faces, pushed out. out: shares of the head"""
        P = s.P; h = P.h; c = P.chin
        if faces is None: faces = s.head(test=lambda p: p.z > c + h * .80 or p.y < h * (.24 if p.z > c + h * .60 else .02 if p.z > c + h * .45 else -.10))
        s.wear(name, faces, colour, lambda p: h * out * (1 + .8 * max(0, (p.z - c) / h - .5)))


def sheet(b, rows, colour, w, name="hair", thick=.012, inside=None, closed=False):
    """A cloth or a mass of hair: rows of places, all with the same number, and a little thickness towards inside (a place, such as the middle of the head). The edge of the last row can go up and down: those are the tips"""
    n, m = len(rows), len(rows[0]); P = [[V(p) for p in r] for r in rows]; c = V(inside) if inside is not None else sum((p for r in P for p in r), V()) / (n * m)
    v = [p for r in P for p in r] + [p + (c - p).normalized() * thick for r in P for p in r]; k, f, cols = n * m, [], []; at = lambda i, j: i * m + j % m; wide = m if closed else m - 1
    for i in range(n - 1):
        for j in range(wide): q = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)]; f += [q, [x + k for x in reversed(q)]]; cols += [colour(i, j) if callable(colour) else colour] * 2
    rim = [(at(0, j + 1), at(0, j)) for j in range(wide)] + [(at(n - 1, j), at(n - 1, j + 1)) for j in range(wide)] + ([] if closed else [(at(i, 0), at(i + 1, 0)) for i in range(n - 1)] + [(at(i + 1, m - 1), at(i, m - 1)) for i in range(n - 1)])
    for x, y in rim: f.append([y, x, x + k, y + k]); cols.append(colour(0, 0) if callable(colour) else colour)
    a = sum((v[q[0]] - c).dot((v[q[1]] - v[q[0]]).cross(v[q[2]] - v[q[0]])) for q in f[:2 * wide * (n - 1):2]); b.add(v, f if a >= 0 else [q[::-1] for q in f], cols, w, name=name, turn=False)


def strands(b, rows, tips, colour, w, name="strands", thick=.012, inside=None):
    """Hair as he pulls it: the columns go down together (rows, as in sheet) and then each one is cut from the next and ends in its own point. tips: one place for each column"""
    sheet(b, rows, colour, w, name, thick, inside); last = [V(p) for p in rows[-1]]; c = V(inside) if inside is not None else sum(last, V()) / len(last)
    if len(tips) != len(last) - 1: raise ValueError(f"strands: {len(last) - 1} columns, and {len(tips)} tips")
    for j, t in enumerate(tips):
        x, y, t = last[j], last[j + 1], V(t); m = (x + y + t) / 3; d = (m - c).normalized() * thick; v = [x, y, t, x - d, y - d, t - d * .4]
        b.add(v, [[0, 2, 1], [3, 4, 5], [0, 3, 5, 2], [2, 5, 4, 1], [1, 4, 3, 0]], colour(len(rows) - 1, j) if callable(colour) else colour, w, name=name)


def lock(b, path, wide, thick, colour, bone="Head", name="lock", up=(0, 1, 0), weights=None):
    """A lock of hair: a rhombus that gets thin and ends in a point. path: places; wide: half width where it is widest"""
    P = [V(p) for p in path]; n = len(P) - 1; rows = across(P[:-1], [(wide * k, thick * k) for k in ([.75, 1, .8, .6, .5][:n] if n > 1 else [1])], 4, 2, up, 0.0)
    w = weights or [{bone: 1}] * (n + 1); v = [p for r in rows for p in r] + [P[-1]]; f = [[3, 2, 1, 0]]
    for i in range(n - 1): f += [[i * 4 + q, i * 4 + (q + 1) % 4, i * 4 + 4 + (q + 1) % 4, i * 4 + 4 + q] for q in range(4)]
    f += [[(n - 1) * 4 + q, (n - 1) * 4 + (q + 1) % 4, n * 4] for q in range(4)]
    b.add(v, f, colour, [w[min(i // 4, n)] for i in range(len(v))], name=name)


# --- basic shapes: everything that is not the body begins as one of these, and is then pulled ----------------------------------------------
def tube(b, path, radii, colour, w, name="tube", n=6, up=(0, 1, 0), ends=(True, True)):
    """A cylinder of few sides along a path: 4 a stick, 6 a handle or a horn, 8 a pot, 12 a barrel. A radius near 0 at the end makes a spike"""
    skin(b, across(path, radii, n, 2, up, 0.0 if n == 4 else .5), colour, w, name, ends=ends)


def block(b, at, size, colour, w, name="block", out=(0, 1, 0), up=(0, 0, 1), cut=0.0, taper=1.0, top=None):
    """A cube, pulled: pouches, pockets, buckles, soles, the head of a hammer. size: (wide, high, deep). cut: metres of the chamfer, that gives the edge its light. taper: share of its size at the far side"""
    x, y, z = (k / 2 for k in size); fr = frame(at, out, up); c = min(cut, x * .9, y * .9, z * .9); rows = [(-z, 1.0, 0.0), (z - c, 1 + (taper - 1) * (1 - c / (2 * z)), 0.0)] + ([(z, taper, c)] if c else [])
    v = [fr(sx * (x * k - d), sy * (y * k - d), h) for h, k, d in rows for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; n = len(rows)
    f = [[3, 2, 1, 0]] + [[i * 4 + q, i * 4 + (q + 1) % 4, i * 4 + 4 + (q + 1) % 4, i * 4 + 4 + q] for i in range(n - 1) for q in range(4)] + [[n * 4 - 4, n * 4 - 3, n * 4 - 2, n * 4 - 1]]
    b.add(v, f, [colour] * (len(f) - 1) + [top or colour], w, name=name)


def ball(b, at, size, colour, w, name="ball", fine=1):
    """A cube made round, as heads and helmets begin: 24 faces of four sides, without the poles of a sphere. size: half (wide, deep, high)"""
    from .shape import rounder
    v = [V((x, y, z)) for z in (-1, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; f = [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    for _ in range(max(1, min(3, fine))): v, f = rounder(v, f)
    v = [p.normalized() for p in v]; b.add([(at[0] + p.x * size[0], at[1] + p.y * size[1], at[2] + p.z * size[2]) for p in v], f, colour, w, name=name)
