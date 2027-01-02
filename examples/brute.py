"""A brute of the mountains: the same Person as the ranger with other measures, and gear made of basic shapes.
   python3 studio/soft.py examples/brute.py --look head"""
from soft.person import *
from soft.shape import *

P = Person(tall=2.05, heads=7.0, legs=.46, shoulders=.132, chest=.104, waist=.088, hips=.090, deep=.080, belly=.010, neck=.036, arm=.036, thigh=.056, calf=.041, hand=1.35, foot=1.25, head=.74, jaw=.86, fingers=3, spread=18)
BONES, HALF, HEAD = {**P.BONES, "Hammer": ("Wrist.R", (-P.wr.x - .03, .02, P.wr.z - .09), (-P.wr.x - .03, .30, P.wr.z - .09))}, P.HALF, P.HEAD
STYLE, QUADS = "lowpoly", True
TRIS = 3500
PAINT = {"skin": "#7f9aa6", "dusk": "#6b8594", "hair": "#c65a3a", "hair2": "#a94a33", "leather": "#6a4532", "dark": "#402c25", "fur": "#d8c7a4", "iron": "#7d8288", "iron2": "#9aa0a5", "wood": "#8c643f", "gold": "#cfa250", "tusk": "#efe4cb", "eye": "#f0c95a", "black": "#231a1a"}
PLAIN = {"eye", "black"}
RIGID = {"head of iron", "buckle", "pad"}
CLIPS = {n: {"move": n} for n in ("idle", "walk", "run", "interact", "jump_start", "jump_air", "jump_land", "death")}


def face(open=1.0, brow=0.0):
    b, whole, w = Body(), Body(), {"Head": 1}; P.mesh("skin").into(whole); tree = whole.tree(); h, c = P.h, P.chin; z = c + h * .50
    for s in (1, -1):
        o = max(open, .08); x = h * .17 * s
        lay(b, tree, [(x + s * u * h, z + v * h * o) for u, v in ((-.07, -.03), (.02, -.05), (.08, .005), (.05, .035), (-.07, .01))], [list(range(5))], "eye", w, .004, fine=1)
        lay(b, tree, [(x - .005 * s * h + u * h, z - .008 * h + v * h * o) for u, v in ngon(6, .020, .032)], [list(range(6))], "black", w, .007)
        line = ((-.11, .030 - brow), (.02, .085), (.13, .070 + brow)); lay(b, tree, *ribbon([(x + s * u * h, z + (v + .038) * h) for u, v in line], [(x + s * u * h, z + v * h) for u, v in line]), "hair2", w, .010, fine=1)
    lay(b, tree, *ribbon([(u * h, c + h * (.190 - abs(u) * .18)) for u in (-.15, 0, .15)], [(u * h, c + h * (.165 - abs(u) * .18)) for u in (-.15, 0, .15)]), "black", w, .004, fine=1)
    return b


LOOKS = {"blink": dict(open=0), "angry": dict(open=.7, brow=.03)}


def build():
    b = Body(); m = P.mesh("skin"); z, T, h, c = P.at_trunk, P.T, P.h, P.chin; w = P.head * h / 2; only = lambda k: {k: 1}
    m.tint(m.hands() | m.torso(test=lambda p: p.y < -.05), "dusk")
    m.wear("trousers", m.hips() | m.torso(0, .1) | m.legs(0, .47), "leather", .016)
    m.wear("boot", m.legs(.72, 1) | m.feet(), lambda t, p: "dark" if t[0] == "sole" else "leather", lambda p: 0 if p.z < .001 else .012)
    # bands: loops of the body itself
    f, x = m.band(b, "belt", "trunk", z(.46), .055, "dark", .014, .016)
    m.band(b, "fur", "leg", .70, .085, "fur", .010, .030, "both", jag=.040); m.band(b, "bracer", "arm", .86, .15, "leather", .004, .010, "both", edge="dark"); m.band(b, "fur", "arm", .70, .050, "fur", .006, .020, "both", jag=.026)
    # a strap across the chest, and plates, pouches and horns from cubes, hexagons and cylinders
    plate(b, frame((0, f + .002, z(.46)), (0, 1, 0)), ngon(6, .050, .050, .5), -.008, .012, "iron", only("Body"), "buckle", .005, top="iron2")
    for s in (1, -1): block(b, (s * x * .74, f * .62, z(.37)), (.085, .095, .055), "leather", only("Body"), "pouch", out=(s * .8, .6, 0), cut=.010, taper=.88)
    block(b, (0, f - .012, z(.24)), (.15, .25, .016), "fur", only("Body"), "apron", cut=.004, taper=.96)
    at = P.sh + V((.020 * T, -.002 * T, -.002 * T)); plate(b, frame(at, (.62, .10, .80), (0, 1, 0)), ngon(6, .100, .088), -.022, .030, "iron", only("Shoulder.L"), "pad", .010, peak=(0, 0, .062), top="iron2")
    for d in (-.05, .05): tube(b, [at + V((.030, d, .012)), at + V((.062, d * 1.1, .040)), at + V((.082, d * 1.15, .082))], [.016, .011, .001], "tusk", only("Shoulder.L"), "spike", 5)
    # head: nose, ears, tusks and a crest of locks
    m.nose(b, "dusk", 1.5); m.ears(b, "skin", 1.1, point=.050)
    for s in (1, -1): tube(b, [(s * .115 * h, .375 * h, c + .150 * h), (s * .135 * h, .440 * h, c + .200 * h), (s * .130 * h, .450 * h, c + .300 * h)], [.022 * h, .020 * h, .002 * h], "tusk", only("Head"), "tusk", 5)
    for i, (fy, up, back, k) in enumerate(((.28, 1.08, .05, .8), (.10, 1.20, -.06, 1), (-.10, 1.24, -.28, 1.05), (-.28, 1.12, -.52, 1), (-.40, .92, -.72, .95), (-.44, .68, -.80, .9))):
        lock(b, [(0, fy * h, c + (.90 - max(0, -fy - .1) * .9) * h), (0, (fy + back) / 2 * h, c + (up + (.90 - max(0, -fy - .1) * .9)) / 2 * h + .05 * h), (0, back * h, c + up * h)], .10 * h * k, .16 * h * k, "hair" if i % 2 == 0 else "hair2", name="crest", up=(0, 1, .2) if i < 3 else (0, .3, 1))
    beard = [(-.30, .10, .02), (-.16, .02, -.16), (0, -.02, -.26), (.16, .02, -.16), (.30, .10, .02)]
    for i, (x_, z0, z1) in enumerate(beard): lock(b, [(x_ * h, (.34 - abs(x_) * .55) * h, c + z0 * h + .03 * h), (x_ * .9 * h, (.43 - abs(x_) * .5) * h, c + (z0 + z1) / 2 * h), (x_ * .7 * h, .36 * h, c + z1 * h)], .085 * h, .06 * h, "hair" if i % 2 else "hair2", name="beard")
    # the hammer: a stick of 6 sides and a block
    x_, zz, q = -P.wr.x - .03, P.wr.z - .09, only("Hammer"); tube(b, [(x_, -.14, zz), (x_, .46, zz)], [.017, .017], "wood", q, "handle", 6, up=(0, 0, 1)); tube(b, [(x_, -.15, zz), (x_, -.11, zz)], [.024, .024], "gold", q, "ring", 6, up=(0, 0, 1))
    block(b, (x_, .46, zz), (.13, .13, .27), "iron", q, "head of iron", out=(0, 0, 1), up=(0, 1, 0), cut=.022); tube(b, [(x_, .46, zz - .045), (x_, .46, zz + .045)], [.100, .100], "gold", q, "ring", 8)
    m.into(b); return b
