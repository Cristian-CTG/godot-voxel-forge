"""A gnome that lights lamps: an example of a character with skin. The same file serves for both styles:
   python3 studio/soft.py examples/gnome.py --look head
   python3 studio/soft.py examples/gnome.py --style lowpoly --save gnome.glb
Places are (x, f, z) in metres: x towards its left, f forward, z up. What ends in .L is repeated on the other side."""
from soft.shape import *

STYLE = "toon"
TRIS = 12000
HEAD = (0, .02, .80, .78)      # where the face is, and how much is seen around it
PAINT = {"ink": "#241a16", "coat": "#3f7f74", "trim": "#e0b04a", "hat": "#c2503c", "band": "#7a3430", "skin": "#efb58f", "nose": "#e59a78", "beard": "#efe6d3", "glove": "#8a5a3a", "boot": "#5d4334", "sole": "#3d2f28",
         "belt": "#6b4630", "metal": "#b9a25e", "lamp": "#ffe9a3", "eye": "#2a1b16", "shine": "#ffffff", "brow": "#d9cdb5", "mouth": "#6b2c28", "dirt": "#6d4a30"}
PLAIN = {"eye", "shine", "brow", "mouth"}      # one flat colour, without paint on top
GLOW = {"lamp": .8}
TAKE_OFF = {"hat"}

BONES = {"Root": ("", (0, 0, 0), (0, .1, 0)), "Body": ("Root", (0, 0, .30), (0, 0, .38)), "Chest": ("Body", (0, 0, .38), (0, 0, .58)), "Neck": ("Chest", (0, 0, .58), (0, .005, .64)), "Head": ("Neck", (0, .005, .64), (0, .005, .92)),
         "Hat1": ("Head", (0, -.02, .96), (0, -.05, 1.10)), "Hat2": ("Hat1", (0, -.05, 1.10), (0, -.12, 1.22)), "Beard": ("Head", (0, .15, .70), (0, .19, .48)),
         "Shoulder.L": ("Chest", (.05, 0, .55), (.13, 0, .55)), "UpperArm.L": ("Shoulder.L", (.13, 0, .55), (.215, -.01, .43)), "LowerArm.L": ("UpperArm.L", (.215, -.01, .43), (.255, .03, .32)), "Wrist.L": ("LowerArm.L", (.255, .03, .32), (.262, .045, .25)),
         "UpperLeg.L": ("Body", (.075, 0, .29), (.085, .012, .18)), "LowerLeg.L": ("UpperLeg.L", (.085, .012, .18), (.09, -.01, .07)), "Foot.L": ("LowerLeg.L", (.09, -.01, .07), (.11, .13, .03)),
         "Lantern": ("Wrist.L", (.264, .05, .245), (.264, .05, .08))}
only, mix = lambda b: {b: 1.0}, lambda a, b, k: {a: 1 - k, b: k}
# a lantern obeys the ground; the tip of the hat and the beard, the head
HALF = {"LowerLeg.L", "LowerArm.L"}      # a bone that turns half, between both: knees and elbows keep their width
HANG = {"Hat1": (2.2, .30, 12, 1), "Hat2": (1.7, .25, 30, .9), "Beard": (2.4, .40, 9, 1), "Lantern": (1.5, .18, 40, 0)}


def hat():
    b = Body(); w = only("Head")
    rings = [(.895, .217, 0, w), (.899, .222, 0, w), (.915, .205, 0, w), (.985, .165, -.015, mix("Head", "Hat1", .3)), (1.06, .118, -.035, only("Hat1")), (1.13, .078, -.065, mix("Hat1", "Hat2", .5)), (1.19, .046, -.105, only("Hat2")), (1.215, .024, -.145, only("Hat2")), (1.205, .008, -.165, only("Hat2"))]
    skin(b, [level(z, 0, r, f - r, f + r, 16, 2) for z, r, f, _ in rings], "hat", [r[3] for r in rings], "hat", jit=.002, ends=("band", True))
    skin(b, [level(z, 0, r, -r, r, 16, 2) for z, r in ((.906, .200), (.906, .219), (.945, .203), (.945, .180))], "band", w, "band", ends=(False, False))
    cushion(b, frame((.07, .185, .930), (.35, 1, .3)), .030, .030, [(-.01, 1), (.010, 1), (.016, .6)], "trim", w, "badge", 8, 2)
    return b


def face(open=1.0, smile=.35, mouth=.0, brow=0.0):
    """Eyes, brows and mouth, and the skin below. Every expression gives the same points in the same order"""
    b = Body(); w = only("Head")
    R = [(.62, .07, -.07, .09), (.655, .145, -.13, .150), (.71, .183, -.165, .180), (.78, .196, -.18, .188), (.85, .190, -.178, .176), (.905, .160, -.155, .145), (.935, .09, -.09, .08)]
    skin(b, [level(z, 0, hx, k, f, 16, 2.1) for z, hx, k, f in R], "skin", w, "head", soft=True)
    skin_ = b.tree(); chin = Body(); beard(chin)
    for s in (1, -1):
        lay(b, skin_, *disc(.064 * s, .818, .0175, .0035 + .0225 * open), "eye", w, .004); lay(b, skin_, *disc(.064 * s - .005, .818 + .010 * open, .0055, .0005 + .0065 * open, 6), "shine", w, .007)
        line = [(.030, .858 + brow, .007), (.062, .868 + brow * .3, .011), (.096, .856 - brow * .5, .005)]; lay(b, skin_, *ribbon([(s * x, z + h) for x, z, h in line], [(s * x, z - h) for x, z, h in line]), "brow", w, .006, fine=1)
    xs = (-.040, -.020, 0, .020, .040); up = [(x, .700 + smile * .030 * (x / .04) ** 2) for x in xs]; low = [(x, z - .004 - (mouth * .034 + .002) * (1 - (x / .042) ** 2)) for x, z in up]
    lay(b, chin.tree(), *ribbon(up, low), "mouth", w, .007, fine=1)
    return b


LOOKS = {"blink": dict(open=0), "happy": dict(open=.12, smile=1.0, mouth=.8, brow=.006), "angry": dict(open=.75, smile=-.6, brow=-.012), "surprise": dict(open=1.25, smile=0, mouth=1.0, brow=.014)}


def beard(b):
    """One body that begins at the ears and ends in a point"""
    B = [(.795, .192, .030, .100), (.755, .192, .060, .188), (.700, .170, .065, .214), (.640, .138, .070, .222), (.570, .100, .080, .216), (.505, .058, .095, .200), (.460, .016, .125, .170)]
    skin(b, [level(z, 0, hx, k, f, 14, 2.2) for z, hx, k, f in B], "beard", [only("Head")] * 3 + [mix("Head", "Beard", .6)] + [only("Beard")] * 3, "beard", jit=.003)


def build():
    b = Body()
    def hem(k):      # the skirt of the coat goes with the thigh of its side, more the lower it is
        def own(p): s = k * min(1, abs(p[0]) / .07); return {"Body": 1 - s, "UpperLeg.L" if p[0] > 0 else "UpperLeg.R": s}
        return own
    R = [(.235, .10, -.09, .09, hem(.8)), (.252, .165, -.14, .150, hem(.8)), (.282, .168, -.143, .155, hem(.5)), (.31, .170, -.145, .160, "Body"), (.38, .165, -.138, .158, mix("Body", "Chest", .5)), (.44, .158, -.128, .148, "Chest"), (.51, .145, -.112, .128, "Chest"), (.565, .115, -.09, .10, "Chest"), (.60, .07, -.06, .065, "Chest")]
    skin(b, [level(z, 0, hx, k, f, 16, 2.3) for z, hx, k, f, _ in R], "coat", [only(r[4]) if isinstance(r[4], str) else r[4] for r in R], "coat", jit=.002)
    skin(b, [level(z, 0, .168 + e, -.140 - e, .160 + e, 16, 2.3) for z, e in ((.345, 0), (.345, .012), (.388, .010), (.388, -.004))], "belt", only("Body"), "belt", ends=(False, False))
    plate(b, frame((0, .170, .367), (0, 1, 0)), box(.066, .056, .008), -.006, .012, "metal", only("Body"), "buckle", .003)
    skin(b, across([(0, .182, .777), (0, .212, .772), (0, .236, .765), (0, .248, .760)], [(.026, .022), (.037, .031), (.030, .026), (.010, .009)], 10, 2), "nose", only("Head"), "nose")
    beard(b)
    skin(b, [level(z, 0, hx, k, f, 16, 2.1) for z, hx, k, f in ((.915, .165, -.165, .010), (.85, .202, -.192, -.010), (.76, .204, -.190, -.020), (.69, .182, -.172, -.030), (.655, .12, -.14, -.05))], "beard", only("Head"), "hair", jit=.002)
    for s in (1, -1):
        skin(b, across([(.004 * s, .205, .742), (.045 * s, .212, .744), (.090 * s, .196, .728), (.128 * s, .165, .738)], [(.011, .014), (.020, .022), (.016, .018), (.003, .004)], 8, 2), "beard", only("Head"), "moustache")
    at = b.mark()
    skin(b, across([(.185, .030, .790), (.212, .022, .795), (.232, .012, .798)], [(.030, .036), (.032, .040), (.012, .020)], 8, 2, up=(0, 0, 1)), "skin", only("Head"), "ear")
    skin(b, across([(.095, 0, .552), (.135, 0, .548), (.160, -.003, .517), (.180, -.006, .485), (.215, -.010, .430), (.236, .010, .375), (.250, .025, .335)], [.050, .056, .053, .050, .047, .046, .052], 10, 2.1), "coat", [mix("Chest", "Shoulder.L", .5), mix("Shoulder.L", "UpperArm.L", .5), mix("Shoulder.L", "UpperArm.L", .9), only("UpperArm.L"), mix("UpperArm.L", "LowerArm.L", .5), only("LowerArm.L"), only("LowerArm.L")], "sleeve")
    skin(b, across([(.246, .021, .350), (.247, .022, .346), (.256, .031, .318), (.257, .032, .314)], [.045, .060, .060, .040], 10, 2.1), "trim", only("LowerArm.L"), "cuff")
    skin(b, across([(.255, .030, .322), (.258, .036, .298), (.262, .043, .266), (.264, .048, .240), (.264, .050, .226)], [(.030, .030), (.036, .040), (.040, .046), (.034, .040), (.014, .018)], 10, 2.2), "glove", only("Wrist.L"), "hand")
    skin(b, across([(.250, .062, .300), (.240, .088, .284), (.236, .098, .262)], [.014, .016, .008], 7, 2), "glove", only("Wrist.L"), "thumb")
    # trousers and boot are one skin: two tubes, one inside of the other, cross when the knee bends. Three loops at the knee, three at the ankle
    knee, ankle = (lambda k: mix("UpperLeg.L", "LowerLeg.L", k)), (lambda k: mix("LowerLeg.L", "Foot.L", k))
    L = [(.290, .078, .070, -.075, .080, mix("Body", "UpperLeg.L", .5)), (.218, .083, .065, -.064, .075, knee(.1)), (.180, .085, .060, -.058, .068, knee(.5)), (.172, .088, .060, -.066, .058, knee(.6)), (.168, .088, .068, -.080, .064, knee(.65)), (.138, .089, .066, -.080, .055, knee(.95)),
         (.100, .090, .063, -.081, .065, ankle(.1)), (.070, .091, .061, -.082, .071, ankle(.5)), (.030, .092, .060, -.082, .078, ankle(1))]
    skin(b, [level(z, x, h, k, f, 12, 2.2) for z, x, h, k, f, _ in L], ["belt"] * 3 + ["boot"] * 5, [q[5] for q in L], "leg")
    skin(b, [[(.094 + a + (f - .03) * .10, f, mid + c) for a, c in section(10, hx, hz, 2.4)] for f, hx, mid, hz in ((.045, .058, .052, .040), (.075, .064, .050, .038), (.125, .060, .052, .038), (.155, .042, .058, .034), (.170, .016, .066, .020))], "boot", only("Foot.L"), "toe")
    skin(b, [[(.092 + x + (max(f, 0)) * .10, f, z) for x, f in ((-.058 * k, -.082 * k), (.058 * k, -.082 * k), (.064 * k, .03), (.066 * k, .11), (.040 * k, .160 * k), (-.030 * k, .160 * k), (-.060 * k, .11), (-.058 * k, .03))] for z, k in ((0, 1.0), (.004, 1.06), (.024, 1.06), (.026, 1.0))], "sole", only("Foot.L"), "sole")
    b.mirror(*at)
    # the lantern, only on its left
    w, x, f = only("Lantern"), .264, .050; c = lambda z, r: [(x + a, f + d, z) for a, d in section(8, r, r, 2)]
    skin(b, across([(x - .030, f, .165), (x - .026, f, .205), (x, f, .226), (x + .026, f, .205), (x + .030, f, .165)], [.0045] * 5, 5, up=(0, 1, 0)), "metal", w, "handle")
    skin(b, [c(.182, .010), c(.176, .022), c(.160, .040), c(.154, .040)], "metal", w, "roof"); skin(b, [c(.158, .030), c(.130, .034), c(.100, .030)], "lamp", w, "glass"); skin(b, [c(.104, .038), c(.088, .040), c(.084, .034)], "metal", w, "base")
    return {"body": b, "hat": hat()}


# --- the paint: metres, as it is seen from each side. Only for the drawing, except the bands ---------------------------------------------
STRIPES = [("coat", "z", .252, .282, [(1, "trim")])]
STROKES = [("coat", "front", [(0, .39), (.002, .50)], 2.5, False), ("coat", "side", [(-.07, .46), (-.02, .42), (.05, .44)], 2.5, True), ("coat", "back", [(0, .55), (.004, .42)], 2.5, False), ("sleeve", "front", [(.185, .455), (.205, .440), (.225, .445)], 2.5, True),
           ("hat", "side", [(-.10, 1.00), (-.02, 1.03), (.06, 1.00)], 3, True), ("hat", "side", [(-.09, 1.10), (-.05, 1.12), (.0, 1.10)], 2.6, True), ("toe", "side", [(.035, .085), (.05, .06), (.045, .03)], 2.4, True)]
PATCHES = [("coat", "back", [(.03, .33), (.10, .34), (.095, .285), (.035, .285)], "hat", False)]
BLUSH = [("head", "front", (.105, .770), (.035, .025), "#e0745a", .5, True), ("nose", "front", (0, .765), (.03, .02), "#d8603f", .45, False)]
FRECKLES = [("head", "front", (0, .785), (.07, .010), 24, "#b06a48")]
GRAIN = {"beard": (1, 1, .16)}
DIRT = {"boot": 10, "coat": 9, "hat": 6, "glove": 5}
SHEEN = {"hat": .10, "metal": .25, "boot": .12, "nose": .25, "belt": .08}
SAME = [{"head", "nose"}, {"beard", "moustache", "hair"}, {"head", "ear"}, {"hand", "thumb"}, {"leg", "toe"}, {"coat", "sleeve"}]
LIT = {"head", "nose", "ear"}
ROOM = {"head": 1.6, "beard": 1.1, "sole": .5}


def LINE(part):
    """Metres of the line of each part; 0 without line"""
    return 0 if part in ("features", "badge", "buckle", "glass") else .003 if part in ("handle", "thumb", "roof", "base", "moustache") else .0055


step = lambda on: dict(on=on, duty=.55, fwd=.085, back=.085, lift=.045, toe=30)
CLIPS = {"idle": {"seconds": 2.4, "loop": True, "keys": {0: {"Body.loc": (0, 0, 0), "Chest": (0, 0, 0), "Head": (0, 0, 0)}, 1.2: {"Body.loc": (0, 0, -.006), "Chest": (2, 0, 0), "Head": (-2, 2, 3)}}},
         "walk": {"seconds": .8, "open": 8, "gait": {"Foot.L": step(0), "Foot.R": step(.5)}, "body": {"Body.loc": lambda t: (.012 * math.sin(2 * math.pi * t), 0, -.012 + .010 * math.cos(4 * math.pi * t)), "Body": lambda t: (4, 4 * math.sin(2 * math.pi * t), 8 * math.cos(2 * math.pi * t)),
                  "Chest": lambda t: (0, 0, -12 * math.cos(2 * math.pi * t)), "Head": lambda t: (-4, 0, 4 * math.cos(2 * math.pi * t)), "UpperArm.L": lambda t: (28 * math.cos(2 * math.pi * t), 0, 0), "UpperArm.R": lambda t: (-28 * math.cos(2 * math.pi * t), 0, 0)}},
         "wave": {"seconds": 1.6, "loop": True, "base": ("idle", 0), "keys": {0: {"Hand.R.to": (-.34, -.08, .70), "Head": (0, 5, 0), "Chest": (0, 3, 0)}, .4: {"Hand.R.to": (-.41, -.06, .66)}, .8: {"Hand.R.to": (-.34, -.08, .70), "Head": (0, 8, 0)}, 1.2: {"Hand.R.to": (-.41, -.06, .66)}}},
         "jump": {"seconds": 1.1, "keys": {0: {"Body.loc": (0, 0, 0), "Chest": (0, 0, 0)}, .28: {"Body.loc": (0, 0, -.075), "Chest": (16, 0, 0), "Foot.L.loc": (0, 0, 0), "Foot.R.loc": (0, 0, 0)}, .5: {"Body.loc": (0, 0, .16), "Chest": (-6, 0, 0), "Foot.L.loc": (0, 0, .15), "Foot.R.loc": (0, 0, .15), "ease": "out"},
                  .74: {"Body.loc": (0, 0, -.06), "Chest": (12, 0, 0), "Foot.L.loc": (0, 0, 0), "Foot.R.loc": (0, 0, 0), "ease": "snap"}, 1.1: {"Body.loc": (0, 0, 0), "Chest": (0, 0, 0)}}}}
