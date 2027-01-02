"""Clips. They are handled as frames: a list of {bone: (place, turn, scale)}, one for each 1/30 s. sample() -> change them in Python -> write().

Axes of the keys, in degrees, as seen by the character (it looks along -Y in Blender):
  +X leans an upright bone forward, and swings a hanging one back: -X raises an arm or a leg forward
  +Y tilts an upright bone to its left
  +Z turns to its left"""
import math, re
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

FPS = 30
LEGS = [("UpperLeg.L", "LowerLeg.L", "Foot.L"), ("UpperLeg.R", "LowerLeg.R", "Foot.R"), ("FrontUpperLeg.L", "FrontLowerLeg.L", "FF.L"), ("FrontUpperLeg.R", "FrontLowerLeg.R", "FF.R"), ("BackUpperLeg.L", "BackLowerLeg.L", "FFB.L"), ("BackUpperLeg.R", "BackLowerLeg.R", "FFB.R")]
ARMS = {"Hand.L": ("UpperArm.L", "LowerArm.L", "Wrist.L"), "Hand.R": ("UpperArm.R", "LowerArm.R", "Wrist.R")}


def clips(arm):
    return {a["vf_clip"]: a for a in bpy.data.actions if a.get("vf_owner") == arm.name}


def _get(arm, clip):
    c = clips(arm)
    if clip not in c:
        raise KeyError(f"clip '{clip}' not found. Available: {sorted(c)}")
    return c[clip]


def fcurves(act):
    return [f for l in act.layers for s in l.strips for b in s.channelbags for f in b.fcurves]


def length(arm, clip):
    a, b = _get(arm, clip).frame_range
    return round(a), round(b)


def sample(arm, clip):
    act = _get(arm, clip)
    a, b = length(arm, clip)
    n = b - a + 1
    ch = {}
    for f in fcurves(act):
        m = re.match(r'pose\.bones\["(.+)"\]\.(\w+)$', f.data_path)
        if m:
            ch[(m[1], m[2], f.array_index)] = [f.evaluate(a + i) for i in range(n)]
    bones = [b.name for b in arm.data.bones]
    out = []
    for i in range(n):
        fr = {}
        for bn in bones:
            g = lambda p, k, d: ch[(bn, p, k)][i] if (bn, p, k) in ch else d
            fr[bn] = (Vector([g("location", k, 0.0) for k in range(3)]),
                      Quaternion([g("rotation_quaternion", k, float(k == 0)) for k in range(4)]).normalized(),
                      Vector([g("scale", k, 1.0) for k in range(3)]))
        out.append(fr)
    return out


def write(arm, name, frames):
    """Create (or replace) a clip from sampled frames."""
    old = clips(arm).get(name)
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    act["vf_owner"], act["vf_clip"] = arm.name, name
    slot = act.slots.new("OBJECT", arm.name)
    bag = act.layers.new("Layer").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    n = len(frames)
    xs = np.arange(n, dtype=float)
    for bn in frames[0]:
        L = np.array([f[bn][0][:] for f in frames])
        Q = np.array([f[bn][1][:] for f in frames])
        S = np.array([f[bn][2][:] for f in frames])
        for i in range(1, n):  # keep quaternions on one hemisphere
            if Q[i] @ Q[i - 1] < 0:
                Q[i] = -Q[i]
        for path, arr, dflt in (("location", L, 0), ("rotation_quaternion", Q, None), ("scale", S, 1)):
            if dflt is not None and np.abs(arr - dflt).max() < 1e-6:
                continue
            for k in range(arr.shape[1]):
                fc = bag.fcurves.new(f'pose.bones["{bn}"].{path}', index=k)
                fc.keyframe_points.add(n)
                fc.keyframe_points.foreach_set("co", np.stack([xs, arr[:, k]], 1).ravel())
                fc.keyframe_points.foreach_set("interpolation", [1] * n)
                fc.update()
    return act


def show(arm, clip, frame):
    """Pose the armature at a clip frame."""
    act = _get(arm, clip)
    ad = arm.animation_data_create()
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.matrix_basis = Matrix()
    if ad.action != act:
        ad.action = act
        ad.action_slot = act.slots[0]
    bpy.context.scene.frame_set(int(frame), subframe=float(frame) % 1)


def rest(arm):
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix()
    bpy.context.view_layer.update()


def _rel(arm):
    r = {}
    for b in arm.data.bones:  # parents come first
        r[b.name] = (b.parent.name if b.parent else None, (b.parent.matrix_local.inverted() @ b.matrix_local) if b.parent else b.matrix_local.copy())
    return r


def fk(arm, fr, rel=None):
    """Armature-space matrix of every bone for one sampled frame."""
    rel, M = rel or _rel(arm), {}
    for b, (p, r) in rel.items():
        l, q, s = fr[b]
        m = r @ Matrix.LocRotScale(l, q, s)
        M[b] = M[p] @ m if p else m
    return M


def _basis(rel, M, b):
    """Local channels that put bone b at M[b] given its parent's M."""
    p, r = rel[b]
    l, q, s = (((M[p] @ r) if p else r).inverted() @ M[b]).decompose()
    return l, q, s


def _aim(M, b, frm, to):
    """Rotate M[b] about its head so direction frm becomes to (minimal twist)."""
    q = frm.normalized().rotation_difference(to.normalized()).to_matrix().to_4x4()
    h = M[b].to_translation()
    M[b] = Matrix.Translation(h) @ q @ Matrix.Translation(-h) @ M[b]


def ik2(M, rel, up, low, tip_local, target, pole=None):
    """Two-bone IK in armature space. tip_local: end point in `low` space. pole: preferred bend direction."""
    H = M[up].to_translation()
    K = M[low].to_translation()
    T0 = M[low] @ tip_local
    l1, l2 = (K - H).length, (T0 - K).length
    d = target - H
    D = min(max(d.length, abs(l1 - l2) * 1.001 + 1e-5), (l1 + l2) * .9995)
    u = d.normalized()
    bend = pole if pole is not None else (K - H) - u * (K - H).dot(u)
    bend = bend - u * bend.dot(u)
    if bend.length < 1e-5:
        bend = Vector((0, -1, 0)) - u * -u.y
    a = (l1 * l1 - l2 * l2 + D * D) / (2 * D)
    nK = H + u * a + bend.normalized() * math.sqrt(max(l1 * l1 - a * a, 0))
    old_low = M[low].copy()
    lrel = M[up].inverted() @ old_low
    _aim(M, up, K - H, nK - H)
    M[low] = M[up] @ lrel
    _aim(M, low, (M[low] @ tip_local) - M[low].to_translation(), H + u * D - M[low].to_translation())


def _pchip(ts, vs, t):
    """Monotone cubic: flows through passing keys, never overshoots extremes."""
    n = len(ts)
    if n == 1 or t <= ts[0]:
        return vs[0]
    if t >= ts[-1]:
        return vs[-1]
    h = np.diff(ts)[:, None]
    d = np.diff(vs, axis=0) / h
    m = np.zeros_like(vs)
    for i in range(1, n - 1):
        ok = d[i - 1] * d[i] > 0
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            m[i] = np.where(ok, (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]), 0)
    i = int(np.searchsorted(ts, t, "right") - 1)
    x = (t - ts[i]) / h[i]
    return (2 * x**3 - 3 * x**2 + 1) * vs[i] + (x**3 - 2 * x**2 + x) * h[i] * m[i] + (-2 * x**3 + 3 * x**2) * vs[i + 1] + (x**3 - x**2) * h[i] * m[i + 1]


def _track(keys, eases, T, loop):
    ts = sorted(keys)
    vs = [np.array(keys[t], float) for t in ts]
    es = [eases.get(t, "smooth") for t in ts]
    if loop and ts[-1] < T - 1e-6:
        ts, vs, es = ts + [ts[0] + T], vs + [vs[0]], es + ["smooth"]
    if loop and ts[0] > 1e-6 and len(ts) > 1:
        ts, vs, es = [ts[-2] - T] + ts, [vs[-2]] + vs, ["smooth"] + es
    ts, vs = np.array(ts, float), np.array(vs)

    def f(t):
        i = int(np.clip(np.searchsorted(ts, t, "right") - 1, 0, len(ts) - 1))
        e = es[min(i + 1, len(ts) - 1)]
        if e != "smooth" and i + 1 < len(ts) and t >= ts[i]:
            x = (t - ts[i]) / (ts[i + 1] - ts[i])
            x = {"linear": x, "snap": x**3, "out": 1 - (1 - x)**3, "hold": 0.0}[e]
            return vs[i] + (vs[i + 1] - vs[i]) * x
        return _pchip(ts, vs, t)
    return f


def legs_of(arm):
    return [l for l in LEGS if all(b in arm.data.bones for b in l)]


def joint(arm, lower, foot):
    """The ankle, as the leg and as the foot see it"""
    B = arm.data.bones
    return B[lower].matrix_local.inverted() @ B[foot].head_local, Vector()


def rig(name, bones):
    """Skeleton from {bone: (parent, head, tail)}, in (x, f, z). Those that end in .L are repeated in .R. Parents first"""
    full, y = {}, lambda v: (v[0], -v[1], v[2])
    for b, (p, h, t) in bones.items():
        if p and p not in full:
            raise ValueError(f"bone {b}: its parent {p} has to be written before it")
        if (Vector(h) - Vector(t)).length < 1e-4:
            raise ValueError(f"bone {b} has no length")
        full[b] = (p, y(h), y(t))
        if b.endswith(".L"):
            m = lambda v: (-v[0], -v[1], v[2])
            full[b[:-1] + "R"] = (p[:-1] + "R" if p and p.endswith(".L") else p, m(h), m(t))
    arm = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for b, (p, h, t) in full.items():
        e = arm.data.edit_bones.new(b)
        e.head, e.tail = h, t
        e.align_roll((0, 0, 1) if abs((Vector(t) - Vector(h)).normalized().z) < .8 else (0, -1, 0))
        if p:
            e.parent = arm.data.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def still(arm):
    return {b.name: (Vector(), Quaternion(), Vector((1, 1, 1))) for b in arm.data.bones}


# ---------------------------------------------------------------- writing clips
def animate(arm, name, keys, seconds, base=None, loop=False, lag=None):
    """A clip from few poses, over the piece as it was modelled or over another clip.

    keys: {second: {what: value, ..., "ease": "smooth|linear|snap|out|hold"}}. ease: how that key is reached. Each thing only needs keys where it changes
      "Chest": (x, y, z)         turn in degrees, added to the base. Its children follow
      "Body.loc": (x, y, z)      moves the hips in metres, and the feet stay where they are
      "Foot.L": ..., "Foot.L.loc": ...    turn and step of a foot (animals: FF.L, FFB.L)
      "Knee.L": (x, y, z)        where the knee looks
      "Hand.L.to": (x, y, z)     the wrist goes to this place
      "Hand.L.of": "Chest"       that place travels with this bone
    base: None, "walk" (it goes on moving) or ("idle", 0) (one frame). lag: {"Tail2": .06} seconds of delay of a bone"""
    rel = _rel(arm)
    clip, frz = base if isinstance(base, tuple) else (base, None)
    src = sample(arm, clip) if clip else [still(arm)]
    legs, feet = [(*l, joint(arm, l[1], l[2])[0]) for l in legs_of(arm)], {l[2] for l in legs_of(arm)}
    tracks, const, eases = {}, {}, {t: k["ease"] for t, k in keys.items() if "ease" in k}
    for t, k in keys.items():
        for what, v in k.items():
            if what == "ease":
                continue
            if what.endswith(".of"):
                const[what[:-3]] = v
                continue
            b = re.sub(r"\.(loc|to)$", "", what)
            if not b.startswith("Knee.") and b not in rel and not (b in ARMS and what.endswith(".to") and all(x in rel for x in ARMS[b])):
                raise KeyError(f"clip {name}: there is no bone {b}. There are: {', '.join(x for x in rel if not re.search('[0-9][.]', x))}")
            tracks.setdefault(what, {})[t] = v
    tr = {k: _track(v, eases, seconds, loop) for k, v in tracks.items()}
    turned = lambda v: Euler([math.radians(a) for a in v], "XYZ").to_quaternion()
    out = []
    for i in range(max(round(seconds * FPS), 1) + 1):
        t = i / FPS
        bf = src[frz] if frz is not None else src[i % max(len(src) - 1, 1)]
        M0, fr, step = fk(arm, bf, rel), dict(bf), {f: [Vector(), Quaternion()] for f in feet}
        for k, f in tr.items():
            if k.endswith(".to") or k.startswith("Knee."):
                continue
            b = k[:-4] if k.endswith(".loc") else k
            tt = t - (lag or {}).get(b, 0)
            v = f(tt % seconds if loop and tt < 0 else tt)
            if b in feet:      # a foot answers to the ground, and not to its leg
                step[b][0 if k.endswith(".loc") else 1] = Vector(v) if k.endswith(".loc") else turned(v)
                continue
            l, q, s = fr[b]
            if k.endswith(".loc"):
                p, r = rel[b]
                l = l + ((M0[p] @ r) if p else r).to_3x3().inverted() @ Vector(v)
            else:
                R = M0[b].to_quaternion()
                q = q @ (R.inverted() @ turned(v) @ R)
            fr[b] = (l, q, s)
        M = fk(arm, fr, rel)
        for u, lo, ft, p in legs:
            goal = Matrix.Translation(M0[ft].to_translation() + step[ft][0]) @ (step[ft][1].to_matrix() @ M0[ft].to_3x3()).to_4x4()
            knee = Vector(tr["Knee." + u[-1]](t)) if "Knee." + u[-1] in tr else None
            ik2(M, rel, u, lo, p, goal.to_translation(), knee)
            goal.translation = M[lo] @ p      # a leg has an end: the foot never lets go of it
            M[ft] = goal
            for b in (u, lo, ft):
                fr[b] = _basis(rel, M, b)
        for h, (u, lo, w) in ARMS.items():
            if h + ".to" not in tr:
                continue
            goal = Vector(tr[h + ".to"](t))
            if h in const:
                goal = M[const[h]] @ M0[const[h]].inverted() @ goal
            ik2(M, rel, u, lo, rel[w][1].to_translation(), goal, pole=Vector((.55 * (1 if h.endswith("L") else -1), .35, -.8)))
            fr[u], fr[lo] = _basis(rel, M, u), _basis(rel, M, lo)
        out.append(fr)
    if loop:
        out[-1] = out[0]
    write(arm, name, out)
    return name




def gait(arm, name, seconds, feet, body=None, base=None, shoulder=None):
    """In-place locomotion loop from a footfall chart.
    feet: {foot: dict(on=phase of contact 0-1, duty=share on the ground, fwd=, back=, lift=, toe=heel-off degrees, x=)}
    body: {target: fn(phase) -> (x, y, z)} for animate() targets. shoulder: {bone: (foot, degrees)} swings with that foot."""
    B, n, keys = arm.data.bones, max(round(seconds * FPS), 2), {}
    ss = lambda x: x * x * (3 - 2 * x)
    for i in range(n):
        ph, k = i / n, {}
        for f, c in feet.items():
            u = (ph - c["on"]) % 1
            toe = B[f].tail_local - B[f].head_local
            if u < c["duty"]:
                v = u / c["duty"]
                y, z = -c["fwd"] + (c["fwd"] + c["back"]) * v, 0
                a = c.get("toe", 35) * ss(max((v - .6) / .4, 0))
            else:
                v = (u - c["duty"]) / (1 - c["duty"])
                y, z = c["back"] - (c["fwd"] + c["back"]) * ss(v), c["lift"] * math.sin(math.pi * v ** .8)
                a = c.get("toe", 35) * (1 - ss(min(v / .75, 1))) - 10 * math.sin(math.pi * v) * (v > .5)
            r = Matrix.Rotation(math.radians(a), 3, "X")
            piv = toe - r @ toe  # rolling over the toes keeps them on the ground
            k[f], k[f + ".loc"] = (a, 0, 0), (c.get("x", 0), y + piv.y, z + max(piv.z, 0))
            for b, (ff, deg) in (shoulder or {}).items():
                if ff == f:
                    k[b] = (deg * y / max(c["fwd"], c["back"]), 0, 0)
        for tg, fn in (body or {}).items():
            k[tg] = fn(ph)
        keys[i / FPS] = k
    return animate(arm, name, keys, n / FPS, base, loop=True)


def retime(frames, factor):
    """factor 2 = twice as fast"""
    n = max(round((len(frames) - 1) / factor), 1)
    out = []
    for i in range(n + 1):
        x = (len(frames) - 1) * i / n
        a, k = int(x), x - int(x)
        out.append(blend(frames[a], frames[min(a + 1, len(frames) - 1)], k))
    return out


def blend(a, b, k):
    return {n: (a[n][0].lerp(b[n][0], k), a[n][1].slerp(b[n][1], k), a[n][2].lerp(b[n][2], k)) for n in a}


def under(arm, bone):
    return {bone} | {b.name for b in arm.data.bones[bone].children_recursive}


def layer(arm, name, lower, upper, split="Abdomen", speed=1.0):
    """Upper body of one clip over the legs of another ('Walk' + 'Wave'). Loops on the lower clip."""
    lo, up = sample(arm, lower), retime(sample(arm, upper), speed)
    ub, rel = under(arm, split), _rel(arm)
    n = len(lo)
    if len(up) > n:  # repeat the legs so the gesture fits
        k = math.ceil((len(up) - 1) / (n - 1))
        lo = [lo[i % (n - 1)] for i in range(k * (n - 1))] + [lo[0]]
        n = len(lo)
    up = up + [up[-1]] * (n - len(up))
    out = [{b: (up if b in ub else lo)[i][b] for b in lo[i]} for i in range(n)]
    write(arm, name, close_loop(out))
    return name


def close_loop(frames, n=6):
    """Ease the last n frames into the first one."""
    n = min(n, len(frames) // 3)
    f = list(frames)
    for i in range(1, n + 1):
        x = i / n
        f[-1 - (n - i)] = blend(f[-1 - (n - i)], f[0], x * x * (3 - 2 * x))
    return f


def sequence(arm, name, parts, fade=5):
    """Chain clips with crossfades: ['Idle', 'Punch_Left', 'Kick_Right']."""
    out = sample(arm, parts[0])
    for p in parts[1:]:
        nx = sample(arm, p)
        f = min(fade, len(out) - 1, len(nx) - 1)
        out = out[:-f] + [blend(out[-f + i], nx[i], (i + 1) / (f + 1)) for i in range(f)] + nx[f:]
    write(arm, name, out)
    return name


def mirror_frame(arm, fr, rel=None):
    rel = rel or _rel(arm)
    X = Matrix.Diagonal((-1, 1, 1, 1))
    sw = lambda b: b[:-1] + {"L": "R", "R": "L"}[b[-1]] if b[-2:] in (".L", ".R") else b
    rest = {b.name: b.matrix_local for b in arm.data.bones}
    M = fk(arm, fr, rel)
    N = {b: X @ (M[sw(b)] @ rest[sw(b)].inverted()) @ X @ rest[b] for b in rel}
    return {b: _basis(rel, N, b) for b in rel}


def mirror(arm, name, clip):
    """Swap left and right."""
    rel = _rel(arm)
    write(arm, name, [mirror_frame(arm, fr, rel) for fr in sample(arm, clip)])
    return name


# ---------------------------------------------------------------- from a library
UAL = {"Body": "pelvis", "Abdomen": "spine_01", "Torso": "spine_02", "Chest": "spine_03", "Neck": "neck_01", "Head": "Head"}
for _s, _t in (("L", "l"), ("R", "r")):
    UAL |= {f"Shoulder.{_s}": f"clavicle_{_t}", f"UpperArm.{_s}": f"upperarm_{_t}", f"LowerArm.{_s}": f"lowerarm_{_t}", f"Wrist.{_s}": f"hand_{_t}",
            f"UpperLeg.{_s}": f"thigh_{_t}", f"LowerLeg.{_s}": f"calf_{_t}", f"Foot.{_s}": f"foot_{_t}"}
    for _f in ("Index", "Middle", "Ring", "Pinky"):
        UAL |= {f"{_f}{i + 1}.{_s}": f"{_f.lower()}_0{i}_{_t}" for i in (1, 2, 3)}
    UAL |= {f"Thumb{i}.{_s}": f"thumb_0{i}_{_t}" for i in (1, 2, 3)}
_ALIGN = re.compile(r"Upper|Lower|Index|Middle|Ring|Pinky|Thumb")


def retarget(src, clip, dst, name=None):
    """Copies a clip from another humanoid: one with the names of the mannequin of Unreal (the Universal Animation Library of Quaternius, CC0) or with those of here"""
    name = name or re.sub("_Loop$", "", clip)
    bones = dst.data.bones
    same = "UpperArm.L" in src.data.bones
    mp = {d: s for d, s in ({b.name: b.name for b in bones} if same else UAL).items() if d in bones and s in src.data.bones}
    lack = [b for b in ("Body", "UpperLeg.L", "LowerLeg.L", "Foot.L", "UpperArm.L", "LowerArm.L") if b not in mp]
    if lack:
        raise KeyError(f"to take clips from a library both skeletons need: {', '.join(lack)}")
    srel, drel = _rel(src), _rel(dst)
    SR = {b.name: b.matrix_local for b in src.data.bones}
    DR = {b.name: b.matrix_local for b in bones}
    P = lambda R, b: R[b].to_translation()

    def dir_(R, b, nxt):
        return (P(R, nxt) - P(R, b)).normalized() if nxt else None
    nxt = {}
    for d in mp:
        k = [c.name for c in bones[d].children if c.name in mp]
        nxt[d] = k[0] if len(k) == 1 else None
    legs = {f: (l, *joint(dst, l, f)) for _, l, f in LEGS[:2]}
    align = {}
    for d, s in mp.items():
        n = nxt[d]
        if _ALIGN.match(d) and n:
            align[d] = dir_(DR, d, n).rotation_difference(dir_(SR, s, mp[n]))
        elif d.startswith("LowerLeg"):
            f = f"Foot.{d[-1]}"
            ank = DR[d] @ legs[f][1]
            align[d] = (ank - P(DR, d)).normalized().rotation_difference(dir_(SR, s, mp[f]))
        else:
            align[d] = Quaternion()
    k = P(DR, "UpperLeg.L").z / P(SR, mp["UpperLeg.L"]).z
    out = []
    for fr in sample(src, clip):
        S, M, res = fk(src, fr, srel), {}, {}
        for b in drel:
            p, r = drel[b]
            base = (M[p] @ r) if p else r.copy()
            if b in mp and b in DR and not b.startswith("PT") and b != "Root":
                s = mp[b]
                q = S[s].to_quaternion() @ SR[s].to_quaternion().inverted() @ align[b] @ DR[b].to_quaternion()
                loc = base.to_translation()
                if b == "Body":
                    loc = P(DR, b) + (S[s].to_translation() - P(SR, s)) * k
                if b in legs:
                    low, pl, pf = legs[b]
                    loc = (M[low] @ pl) - q @ pf
                M[b] = Matrix.LocRotScale(loc, q, None)
            else:
                M[b] = base
            res[b] = _basis(drel, M, b)
        out.append(res)
    write(dst, name, out)
    return name


def turn(arm, name, bone, deg):
    """Adds a turn in the axes of the character to a bone, in the whole clip"""
    fr = sample(arm, name); rel = _rel(arm)
    for f in fr:
        M = fk(arm, f, rel); R = M[bone].to_quaternion(); l, q, s = f[bone]
        f[bone] = (l, q @ (R.inverted() @ Euler([math.radians(a) for a in deg]).to_quaternion() @ R), s)
    write(arm, name, fr)


def lean(arm, name):
    """(back, face): how far the back leans ahead and how far the face looks down: their middle in the clip, in degrees from how it was modelled"""
    rel, B = _rel(arm), arm.data.bones; back, face = [], []
    ang = lambda v: math.degrees(math.atan2(-v.y, v.z)); rest = ang(B["Neck"].head_local - B["Body"].head_local); stood = B["Head"].matrix_local.to_3x3().inverted() @ Vector((0, -1, 0))
    for f in sample(arm, name):
        M = fk(arm, f, rel); back.append(ang(M["Neck"].to_translation() - M["Body"].to_translation()) - rest); face.append(math.degrees(math.asin(-(M["Head"].to_3x3() @ stood).normalized().z)))
    return sum(back) / len(back), sum(face) / len(face)


def hands(ual, src, arm, name):
    """The library starts with the arms spread and this skeleton with them down: retarget leaves the wrists bent. Here the hand follows the one of the library,
    and the fingers stay as they were modelled, half closed"""
    fr, sf = sample(arm, name), sample(ual, src); rel, srel = _rel(arm), _rel(ual); B, S = arm.data.bones, ual.data.bones
    for s, t in (("L", "l"), ("R", "r")):
        if f"Wrist.{s}" not in B or f"hand_{t}" not in S:
            continue
        w, sw = B[f"Wrist.{s}"], S[f"hand_{t}"]
        mine = ((B[f"Middle2.{s}"].head_local if f"Middle2.{s}" in B else w.tail_local) - w.head_local).normalized(); its = (S[f"middle_01_{t}"].head_local - sw.head_local).normalized()
        fit = mine.rotation_difference(its) @ w.matrix_local.to_quaternion(); back = sw.matrix_local.to_quaternion().inverted()
        for f, g in zip(fr, sf):
            M, G = fk(arm, f, rel), fk(ual, g, srel); p, r = rel[w.name]
            q = (M[p] @ r).to_quaternion().inverted() @ (G[sw.name].to_quaternion() @ back @ fit)
            q = q if q.w > 0 else -q
            if q.angle > math.radians(40): q = Quaternion().slerp(q, math.radians(40) / q.angle)      # further, the glove would fold
            f[w.name] = (Vector(), q, Vector((1, 1, 1)))
            for b in B:
                if b.name.endswith(s) and b.name.split(".")[0][:-1] in ("Index", "Middle", "Ring", "Pinky", "Thumb"): f[b.name] = (Vector(), Quaternion(), Vector((1, 1, 1)))
    write(arm, name, fr)


def posture(arm, name, back=None, face=None):
    """The libraries carry the head low, and with a hat it looks as if it stared at the floor. The movement stays: only its middle changes"""
    has = arm.data.bones
    if not all(b in has for b in ("Body", "Neck", "Head")):
        return
    for goal, which, bones in ((back, 0, (("Abdomen", .6), ("Torso", .55))), (face, 1, (("Neck", .45), ("Head", .55)))):
        bones = [(b, k) for b, k in bones if b in has]
        if goal is None or not bones:
            continue
        for _ in range(3):
            d = goal - lean(arm, name)[which]
            for b, k in bones:
                turn(arm, name, b, (d * k / sum(x for _, x in bones), 0, 0))


def hang(arm, name, HANG, loop):
    """What hangs follows by itself. HANG: {bone: (swings in a second, damping, most degrees, how much it obeys the body (1) or the ground (0))}. Parents first"""
    fr, rel, B = sample(arm, name), _rel(arm), arm.data.bones
    names = [b for n in HANG for b in ((n, n[:-1] + "R") if n.endswith(".L") else (n,))]
    n = len(fr); steps = n - 1 if loop else n
    for b in names:
        hz, damp, most, obey = HANG[b[:-1] + "L" if b.endswith(".R") else b]
        long = B[b].length; w = 2 * math.pi * hz; local = B[b].matrix_local
        Ms = [fk(arm, f, rel) for f in fr]
        p, r = rel[b]
        free = [M[p] @ r for M in Ms]      # where it would be if it was stiff
        head = [m.to_translation() for m in free]; aim = []
        for m in free:
            d = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
            aim.append((d * obey + Vector((0, 0, -1)) * (1 - obey)).normalized())
        pos = head[0] + aim[0] * long; vel = Vector()
        out = {}
        for k in range((4 if loop else 1)):
            for i in range(steps):
                j = max(i - 1, 0) if not loop else (i - 1) % steps
                for s in range(6):
                    t = (s + 1) / 6; h = head[j].lerp(head[i], t); goal = h + aim[j].lerp(aim[i], t).normalized() * long
                    vel += ((goal - pos) * w * w - vel * 2 * damp * w) / 180; pos = pos + vel / 180
                    d = (pos - h).normalized(); g = (goal - h).normalized(); a = d.angle(g, 0)
                    if a > math.radians(most):
                        d = g.slerp(d, math.radians(most) / a); vel *= .6
                    pos = h + d * long
                out[i] = (pos - head[i]).normalized()
        if loop: out[steps] = out[0]
        for i in range(n):
            R = free[i].to_quaternion(); d = (free[i].to_3x3() @ Vector((0, 1, 0))).normalized()
            fr[i][b] = (Vector(), R.inverted() @ d.rotation_difference(out[i]) @ R, Vector((1, 1, 1)))
    write(arm, name, fr)


def plant(arm, name, soles):
    """Takes the feet out of the ground, bending the knee. A library was made for other legs: with shorter ones its steps sink. soles: {foot: its points, as they were modelled}"""
    rel, B, fr, worst = _rel(arm), arm.data.bones, sample(arm, name), 0.0
    for u, lo, ft in legs_of(arm):
        if not soles.get(ft):
            continue
        p, back = joint(arm, lo, ft)[0], B[ft].matrix_local.inverted(); pts = [back @ v for v in soles[ft]]; floor = min(v.z for v in soles[ft])
        for f in fr:
            M = fk(arm, f, rel); d = floor - min((M[ft] @ v).z for v in pts)
            if d <= 0:
                continue
            worst = max(worst, d); goal = M[ft].copy(); goal.translation.z += d
            ik2(M, rel, u, lo, p, goal.to_translation()); goal.translation = M[lo] @ p; M[ft] = goal
            for b in (u, lo, ft):
                f[b] = _basis(rel, M, b)
    write(arm, name, fr)
    return worst
