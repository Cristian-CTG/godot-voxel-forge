"""Self-intersection: measure how deep limbs and props sink into the body, frame by frame."""
import re
import bpy
import numpy as np
from mathutils import Vector
from . import motion as anim
from mathutils.bvhtree import BVHTree

PROPS = re.compile(r"hammer|sword|pistol|backpack|weapon|axe|staff|shield|bow", re.I)


def _region(b):
    s = b[-1] if b[-2:] in (".L", ".R") else ""
    if re.match(r"(Index|Middle|Ring|Pinky|Thumb|Wrist|LowerArm)", b): return "arm" + s
    if b == "Weapon": return "armR"
    if re.match(r"(UpperArm|Shoulder)", b): return "uparm" + s
    if re.match(r"(FrontLowerLeg|FF\.|IKFrontLeg)", b): return "fleg" + s
    if re.match(r"(BackLowerLeg|FFB|IKBackLeg)", b): return "bleg" + s
    if re.match(r"(LowerLeg|Foot)", b): return "leg" + s
    if re.match(r"(FrontUpperLeg)", b): return "fthigh" + s
    if re.match(r"(BackUpperLeg|BackLeg)", b): return "bthigh" + s
    if re.match(r"UpperLeg", b): return "thigh" + s
    if re.match(r"(Head|Neck|Ear)", b): return "head"
    if re.match(r"Tail", b): return "tail"
    return "torso"


def setup(arm):
    """Split meshes by region once per rig."""
    out = []
    for o in [o for o in arm.children if o.type == "MESH"]:
        names = [g.name for g in o.vertex_groups]
        prop = bool(PROPS.search(o.name))
        dom = []
        for v in o.data.vertices:
            g = max(v.groups, key=lambda g: g.weight, default=None)
            b = names[g.group] if g else ""
            r = _region(b)
            m = re.match(r"Upper(Arm|Leg)\.([LR])$", b)
            if m:  # the half next to the elbow or knee counts as moving limb; the half next to the joint always overlaps
                bn = arm.data.bones[b]
                x = (v.co - bn.head_local).dot((bn.tail_local - bn.head_local).normalized()) / bn.length
                if x > .55:
                    r = ("arm" if m[1] == "Arm" else "leg") + m[2]
            dom.append(r)
        if prop:
            dom = ["prop:" + max(set(dom), key=dom.count)] * len(dom)
        o.data.calc_loop_triangles()
        out.append((o, np.array(dom), [tuple(t.vertices) for t in o.data.loop_triangles]))
    return out


def _pairs(regs):
    """(moving region, regions it must not enter)"""
    P = []
    has = lambda n: [r for r in regs if r == n]
    for s, t in ("LR", "RL"):
        P.append(("arm" + s, ["torso", "head", "thighL", "thighR", "legL", "legR", "arm" + t, "uparm" + t, "prop:torso"]))
        P.append(("leg" + s, ["leg" + t, "thigh" + t, "torso"]))
        for a, b in (("fleg", "fthigh"), ("bleg", "bthigh")):
            P.append((a + s, [a + t, b + t, "torso", "head"] + (["blegL", "blegR"] if a == "fleg" else [])))
    for r in regs:
        if r.startswith("prop:arm"):
            P.append((r, ["torso", "head", "thighL", "thighR", "legL", "legR", "arm" + ("L" if r.endswith("R") else "R"), "uparmL", "uparmR", "prop:torso"]))
    return [(a, [x for x in b if x in regs]) for a, b in P if a in regs]


def pose_mesh(parts):
    dg = bpy.context.evaluated_depsgraph_get()
    V, R, T, n = [], [], [], 0
    for o, dom, tris in parts:
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        c = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", c)
        mw = np.array(e.matrix_world)
        V.append(c.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])
        e.to_mesh_clear()
        R.append(dom)
        T += [(a + n, b + n, c_ + n) for a, b, c_ in tris]
        n += len(dom)
    return np.vstack(V), np.concatenate(R), np.array(T)


_dirs = [Vector(d).normalized() for d in ((.31, .87, .38), (-.72, .21, .66), (.5, -.6, .62), (-.2, -.5, -.84), (.9, .1, -.42))]


def inside(tree, p):
    """Majority vote of first-hit facing: works on open and layered shells."""
    k = 0
    for d in _dirs:
        h = tree.ray_cast(p, d, 2.0 if tree is not None else 0)
        k += h[0] is not None and h[1].dot(d) > 0
    return k >= 4


def frame(parts, scale=1.0):
    """{(moving, hit): (depth m, direction out, point)} for the current pose."""
    V, R, T = pose_mesh(parts)
    regs = set(R)
    tr = R[T]
    trees, out = {}, {}
    for a, hits in _pairs(regs):
        idx = np.where(R == a)[0]
        idx = idx[::max(len(idx) // 350, 1)]  # low-poly limbs need every vertex
        for h in hits:
            if h not in trees:
                f = T[(tr == h).any(1)]
                u, inv = np.unique(f, return_inverse=True)
                trees[h] = [None, V[u].min(0), V[u].max(0), u, inv.reshape(-1, 3)]
            t, lo, hi, u, inv = trees[h]
            P = V[idx]
            P = P[((P > lo) & (P < hi)).all(1)]
            if not len(P):
                continue
            if t is None:
                t = trees[h][0] = BVHTree.FromPolygons(V[u].tolist(), inv.tolist())
            for p in P:
                p = Vector(p)
                loc, nor, _, d = t.find_nearest(p)
                if loc is None or (p - loc).dot(nor) >= 0 or d < .004 * scale:
                    continue
                if inside(t, p) and d > out.get((a, h), (0,))[0]:
                    out[(a, h)] = (d, loc - p, p)
    return out


def scan(arm, clip, every=2, parts=None):
    """Worst depth per pair over a clip: {(moving, hit): (depth m, frame)}"""
    parts = parts or setup(arm)
    a, b = anim.length(arm, clip)
    w = {}
    for f in range(a, b + 1, every):
        anim.show(arm, clip, f)
        for k, v in frame(parts).items():
            if v[0] > w.get(k, (0,))[0]:
                w[k] = (v[0], f)
    anim.rest(arm)
    return w


def report(arm, only=None, tol=None):
    tol = tol or tolerance(arm)
    parts, out = setup(arm), {}
    for c in sorted(anim.clips(arm)):
        if only and c not in only:
            continue
        w = {k: v for k, v in scan(arm, c, parts=parts).items() if v[0] > tol}
        out[c] = w
        if w:
            print(f"CLIP {arm.name:10} {c:20}", "  ".join(f"{a}>{h} {d * 100:.1f}cm@f{f}" for (a, h), (d, f) in sorted(w.items(), key=lambda x: -x[1][0])[:5]))
    return out


def tolerance(arm):
    """2 cm on a 1.8 m person, proportional for bigger rigs: below that it reads as contact."""
    z = [v.co.z for o in arm.children if o.type == "MESH" for v in o.data.vertices]
    return .02 * max((max(z) - min(z)) / 1.8, .5)


def _limbs(arm):
    n, L = arm.data.bones.keys(), {}
    for s in "LR":
        if f"UpperArm.{s}" in n:
            L["arm" + s] = (f"UpperArm.{s}", f"LowerArm.{s}", f"Wrist.{s}", "arm")
    for u, l, f in anim.legs_of(arm):
        k = {"Up": "leg", "Fr": "fleg", "Ba": "bleg"}[u[:2]]
        L[k + u[-1]] = (u, l, f, "leg")
    return L


def _smooth(X, w, loop):
    """Gaussian in time over (frames, ...)."""
    n, r = len(X), int(3 * w)
    k = np.exp(-.5 * (np.arange(-r, r + 1) / w) ** 2)
    k /= k.sum()
    i = np.arange(-r, n + r)
    i = i % (n - 1) if loop else np.clip(i, 0, n - 1)
    P = X[i]
    return np.stack([np.tensordot(k, P[j:j + 2 * r + 1], 1) for j in range(n)])


def fix(arm, only=None, tol=None, rounds=14, width=1.6, verbose=True, limbs=None):
    """Push limbs and held props out of the body in every clip that needs it. Edits clips in place.
    Each offending frame yields a push for the wrist/ankle and the elbow/knee; pushes are smoothed in time and
    re-solved with IK, so joints stay attached and motion stays continuous. Returns {clip: (before, after)} in metres."""
    parts, rel, tol = setup(arm), anim._rel(arm), tol or tolerance(arm)
    want = limbs  # e.g. limbs="leg": leave the arms alone (two-handed clips solved by anim.wield)
    limbs, res = {k: v for k, v in _limbs(arm).items() if not want or want in k}, {}
    mine = lambda w: {k: v for k, v in w.items() if k[0].replace("prop:", "") in limbs}
    ank = {k: anim.joint(arm, l, f)[0] for k, (u, l, f, t) in limbs.items() if t == "leg"}
    rest_body = arm.data.bones["Body"].matrix_local
    dist = lambda a, b: max((a[x].to_translation() - b[x].to_translation()).length for x in a)
    for c in sorted(anim.clips(arm)):
        if only and c not in only:
            continue
        w = {k: v for k, v in mine(scan(arm, c, 1, parts)).items() if v[0] > tol}
        if not w:
            continue
        src = anim.sample(arm, c)
        n = len(src)
        loop = n > 3 and dist(anim.fk(arm, src[0], rel), anim.fk(arm, src[-1], rel)) < .01
        acc = {k: np.zeros((n, 2, 3)) for k in limbs}
        best = (max(v[0] for v in w.values()), src)
        first, check = best[0], set(range(n))
        lift, body = np.zeros((n, 1)), "Body" if any(k[:4] in ("fleg", "bleg") for k in limbs) else None
        cap = tol * 9  # four-legged only: the trunk may rise this much to make room for tucked legs
        for r in range(rounds):
            up = np.zeros((n, 1))
            hit, worst = {k: np.zeros((n, 2, 3)) for k in limbs}, 0
            for i in sorted(check):
                anim.show(arm, c, i)
                M = None
                for (a, h), (d, out, p) in mine(frame(parts)).items():
                    worst = max(worst, d)
                    k = a.replace("prop:", "")
                    if d < tol * .5 or k not in limbs:
                        continue
                    u, l, f, t = limbs[k]
                    M = M or anim.fk(arm, r and cur[i] or src[i], rel)
                    A = M[l].to_translation()
                    B = M[f].to_translation() if t == "arm" else M[l] @ ank[k]
                    x = 1.0 if a.startswith("prop") else min(max((p - A).dot(B - A) / (B - A).length_squared, 0), 1)
                    if body and h == "torso":
                        up[i] = max(up[i, 0], d * .5)
                    push = np.array(out) * (1 + .25 * tol / d)
                    todo = [(k, push, x)]
                    if k[:4] in ("fleg", "bleg"):  # nearest-surface pushes jam four legs under a belly: open the stride
                        def home(q):
                            l_ = limbs[q][1]
                            v = M[body] @ (rest_body.inverted() @ (arm.data.bones[l_].matrix_local @ ank[q])) - M[l_] @ ank[q]
                            return np.array(v.normalized() if v.length > 1e-4 else v) * d
                        todo = [(k, push * .5 + home(k) * .8, x)]
                        o_ = h.replace("thigh", "leg")
                        if o_ in limbs and o_[:4] != k[:4]:
                            todo.append((o_, home(o_) * .8, 1.0))
                    for k_, v_, x_ in todo:
                        for e, q in ((0, x_), (1, 1 - x_)):
                            v = v_ * max(q, .35)
                            if np.linalg.norm(v) > np.linalg.norm(hit[k_][i, e]):
                                hit[k_][i, e] = v
            hot = [i for i in range(n) if any(hit[k][i].any() or np.abs(acc[k][i]).max() > 0 for k in limbs) or lift[i, 0] > 0]
            check = {(i + j) % n for i in hot for j in range(-5, 6)}  # nothing moves outside these frames
            if worst < best[0]:
                best = (worst, cur if r else src)
            if worst <= tol or r == rounds - 1:
                break
            cur = []
            off = {}
            lift = np.minimum(lift + up, cap)
            rise = _smooth(lift, width * 1.5, loop)
            for k in limbs:
                acc[k] += hit[k]
                off[k] = _smooth(acc[k], width, loop) if acc[k].any() else None
            for i in range(n):
                fr = dict(src[i])
                M = M0 = anim.fk(arm, fr, rel)
                raised = body and rise[i, 0] > 1e-5
                if raised:
                    T = M0[body].copy()
                    T.translation.z += rise[i, 0]
                    fr[body] = anim._basis(rel, M0 | {body: T}, body)
                    M = anim.fk(arm, fr, rel)
                for k, (u, l, f, t) in limbs.items():
                    still = off[k] is None or np.abs(off[k][i]).max() < 1e-5
                    if still and not raised:
                        continue
                    o, e = (Vector(), Vector()) if still else (Vector(off[k][i, 0]), Vector(off[k][i, 1]))
                    pole = M[l].to_translation() + e - M[u].to_translation()
                    if t == "arm":
                        W = M[f].copy()
                        anim.ik2(M, rel, u, l, rel[f][1].to_translation(), W.to_translation() + o, pole)
                        W.translation = (M[l] @ rel[f][1]).to_translation()
                        M[f] = W
                    else:
                        A = M0[l] @ ank[k]
                        anim.ik2(M, rel, u, l, ank[k], A + o, pole)
                        M[f] = M[f].copy()
                        M[f].translation = M0[f].to_translation() + (M[l] @ ank[k] - A)
                    for b in (u, l, f):
                        fr[b] = anim._basis(rel, M, b)
                cur.append(fr)
            if loop:
                cur[-1] = cur[0]
            anim.write(arm, c, cur)
        anim.write(arm, c, best[1])
        res[c] = (first, best[0])
        if verbose:
            print(f"FIX {arm.name:10} {c:20} {first * 100:5.1f} -> {best[0] * 100:4.1f} cm  (tolerance {tol * 100:.1f}, rounds {r})")
    anim.rest(arm)
    return res
