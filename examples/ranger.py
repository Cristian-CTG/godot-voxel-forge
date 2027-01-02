"""A young ranger: a low poly person of one skin, dressed with faces of its own body.
   python3 studio/soft.py examples/ranger.py --look head
   python3 studio/soft.py examples/ranger.py --save ranger.glb"""
from soft.person import *
from soft.shape import *

P = Person(tall=1.65, heads=5.8, shoulders=.100, chest=.076, waist=.056, hips=.088, bust=.014, jaw=.52)
BONES, HALF, HEAD = P.BONES, P.HALF, P.HEAD
STYLE, QUADS = "lowpoly", True
TRIS = 3000
PAINT = {"skin": "#e0a98a", "blush": "#d4937a", "hair": "#6b3f2e", "hair2": "#7d4c36", "shirt": "#d9cfb8", "vest": "#4f7360", "trim": "#c98f45", "trousers": "#54493f", "boot": "#7a5138", "sole": "#382b24", "belt": "#3f2d24", "metal": "#c8a862",
         "white": "#f6f1ea", "iris": "#4f8a7a", "dark": "#2b1d1a", "mouth": "#a85d52"}
PLAIN = {"white", "iris", "dark", "mouth"}
CLIPS = {n: {"move": n} for n in ("idle", "walk", "run", "sneak", "punch", "interact", "jump_start", "jump_air", "jump_land", "death", "wave")}


def eyes(b, tree, open=1.0, brow=0.0, smile=.3, mouth=0.0):
    h, c, w = P.h, P.chin, {"Head": 1}; z = c + h * .46
    for s in (1, -1):
        x = h * .175 * s; o = max(open * .86, .06)
        shape = [(-.085, -.045), (-.03, -.085), (.05, -.075), (.095, -.01), (.085, .055), (.03, .090), (-.05, .080), (-.090, .02)]
        lay(b, tree, [(x + s * u * h, z + v * h * o) for u, v in shape], [list(range(8))], "white", w, .003, fine=1)
        lay(b, tree, [(x + u * h, z + v * h * o) for u, v in ngon(8, .060, .084)], [list(range(8))], "iris", w, .005, fine=1)
        lay(b, tree, [(x + u * h, z + v * h * o) for u, v in ngon(6, .030, .048)], [list(range(6))], "dark", w, .007)
        lay(b, tree, [(x + .018 * h + u * h, z + .038 * h * o + v * h * o) for u, v in ngon(4, .016, .020)], [list(range(4))], "white", w, .009)
        top = [(-.095, .030), (-.05, .088), (.03, .100), (.090, .062), (.120, .020)]
        lay(b, tree, *ribbon([(x + s * u * h, z + (v * o + .022) * h) for u, v in top], [(x + s * u * h, z + (v * o - .004) * h) for u, v in top]), "dark", w, .008, fine=1)
        arch = [(-.085, .165), (.0, .195), (.085, .170)]
        lay(b, tree, *ribbon([(x + s * u * h, z + (v + .014 + brow * (1 - u * 6)) * h) for u, v in arch], [(x + s * u * h, z + (v - .010 + brow * (1 - u * 6)) * h) for u, v in arch]), "hair", w, .006, fine=1)
    xs = (-.055, 0, .055); line = [(u * h, c + h * (.185 + smile * .030 * (abs(u) / .055) ** 2)) for u in xs]
    lay(b, tree, *ribbon(line, [(u, v - h * (.012 + mouth * .05 * (1 - (abs(u) / (.06 * h)) ** 2))) for u, v in line]), "mouth", w, .004, fine=1)


def face(**k):
    b, whole = Body(), Body(); P.mesh("skin").into(whole); eyes(b, whole.tree(), **k); return b


LOOKS = {"blink": dict(open=0), "happy": dict(open=.85, smile=1.2, mouth=.8, brow=.02), "angry": dict(open=.8, smile=-.8, brow=-.05), "surprise": dict(open=1.15, smile=0, mouth=1.2, brow=.04)}


def hair(b, m):
    """A cap that is the head itself, a fringe and two sides in one sheet, and a tail"""
    h, w = P.h, {"Head": 1}; m.cap("hair", out=.05); mid = (0, -.05 * h, P.chin + .5 * h); on = P.on_head
    turn = (-104, -84, -62, -42, -22, -4, 16, 38, 60, 82, 104); tips = (-.02, .20, .46, .60, .48, .64, .50, .62, .44, .22, .00)      # down and up: each pair is a lock
    sheet(b, [[on(a * .5, .99, .05) for a in turn], [on(a * .9, .87, .125) for a in turn], [on(a, .70 if abs(a) < 70 else .58, .095) for a in turn], [on(a + 7, t, .065) for a, t in zip(turn, tips)]], "hair", w, "fringe", .02 * h, mid)
    at = lambda x, f, z: (x * h, f * h, P.chin + z * h)
    lock(b, [at(0, -.44, .80), at(0, -.72, .80), at(.02, -.86, .46), at(.01, -.78, .05), at(0, -.62, -.28)], .15 * h, .11 * h, "hair2", name="tail"); tube(b, [at(0, -.50, .80), at(0, -.62, .80)], [.085 * h] * 2, "trim", w, "band")


def build():
    b = Body(); m = P.mesh("skin"); z = P.at_trunk
    m.tint(m.hands() - m.pick("hand", 0, .5), "blush")
    m.wear("shirt", m.torso() | m.arms(0, .46), "shirt", .007)
    m.wear("trousers", m.hips() | m.torso(0, .1) | m.legs(0, .60), "trousers", .010)
    m.wear("boot", m.legs(.72, 1) | m.feet(), lambda t, p: "sole" if t[0] == "sole" else "boot", lambda p: 0 if p.z < .001 else .009, edge="trim")
    m.wear("vest", m.torso(.1), "vest", .016, edge="trim")
    m.wear("glove", m.arms(.70, 1), "boot", .007, edge="trim")
    hair(b, m); m.nose(b, "blush"); m.ears(b, "skin"); m.into(b)
    belt = {"Body": .6, "Chest": .4}; f, x = m.band(b, "belt", "trunk", z(.50), .030 * P.T, "belt", .010)
    block(b, (0, f + .004, z(.50)), (.050, .044, .016), "metal", belt, "buckle", cut=.004)
    block(b, (x * .80, f * .55, z(.43)), (.062, .070, .040), "boot", {"Body": 1}, "pouch", out=(.75, .66, 0), cut=.008, taper=.9)
    return b
