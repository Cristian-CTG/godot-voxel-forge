"""The movements of a person, made here: no library is needed. Each one is said with the measures of the character (its leg, its arm, its shoulder), so a gnome and a giant both walk with their own steps.
In keys x is its left, y back and z up. A turn in x leans the trunk ahead and takes an arm back; in y it takes the left arm out when it is negative."""
import math
from .shape import V

NEED = ("Body", "Chest", "Head", "UpperArm.L", "LowerArm.L", "Wrist.L", "UpperLeg.L", "LowerLeg.L", "Foot.L")
FINGERS = [f"{n}{i}" for n in ("Index", "Middle", "Ring", "Pinky") for i in (2, 3, 4)]
tau = 2 * math.pi
cos, sin = (lambda t, more=0.0: math.cos(tau * (t + more))), (lambda t, more=0.0: math.sin(tau * (t + more)))


def turn(v, deg):
    """Around x, then y, then z: as the bones do"""
    x, y, z = v; a, b, c = (math.radians(d) for d in deg)
    y, z = y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)
    x, z = x * math.cos(b) + z * math.sin(b), z * math.cos(b) - x * math.sin(b)
    return V((x * math.cos(c) - y * math.sin(c), x * math.sin(c) + y * math.cos(c), z))


class Size:
    def __init__(s, bones, front=None, wide=None):
        """front and wide: how far the trunk goes ahead (f) and aside, in metres, so that no hand goes through a big belly"""
        at = lambda b: V((bones[b][1][0], -bones[b][1][1], bones[b][1][2]))
        s.bones, s.hip, s.ankle, s.sh, s.low, s.chest = bones, at("UpperLeg.L"), at("Foot.L"), at("UpperArm.L"), at("Body"), at("Chest")
        s.leg, s.arm = (s.hip - s.ankle).length, (at("LowerArm.L") - s.sh).length + (at("Wrist.L") - at("LowerArm.L")).length
        s.shin = (at("LowerLeg.L") - s.ankle).length; s.pace = math.sqrt(s.leg / .85)      # short legs go faster: as a pendulum
        s.front = (s.sh.y + front) / s.arm if front is not None else .3
        s.wide = wide if wide is not None else s.sh.x

    def hold(s, pose, l, r):
        """The pose with both hands in a place: (out, ahead, up) in arms, from where that shoulder is then. It does not turn with the chest: a blow goes ahead"""
        out = dict(pose)
        for side, k, (o, a, u) in (("L", 1, l), ("R", -1, r)):
            sh = s.low + V(pose["Body.loc"]) + turn(s.chest - s.low + turn(V((k * s.sh.x, s.sh.y, s.sh.z)) - s.chest, pose["Chest"]), pose["Body"])
            x = sh.x + k * o * s.arm
            if abs(x) < s.wide and a > .1: a = max(a, min(s.front + .16, .92))      # ahead of the trunk, and not inside
            elif a <= .1: x = k * max(k * x, s.wide + .17 * s.arm)
            out[f"Hand.{side}.to"] = (x, sh.y - a * s.arm, sh.z + u * s.arm)
        return out

    def fist(s, *sides, deg=45):
        return {f"{f}.{k}": (0, deg * (1 if k == "L" else -1), 0) for k in sides for f in FINGERS if f + ".L" in s.bones}

    def body(s, x=0.0, back=0.0, up=0.0): return (x * s.leg, back * s.leg, up * s.leg)


KNEES = {"Knee.L": (.14, -1, 0), "Knee.R": (-.14, -1, 0)}      # where they look: ahead, and a little out


def gait(s, seconds, ahead, behind, lift, duty, toe, low, bounce, when, lean, sway, twist, swing, elbow, crouch=0.0, arms=None):
    """Steps. ahead and behind: how far each foot goes, in legs. when: the part of the step in which the body is lowest. swing: degrees of the arms. elbow: how bent, and how much more when it goes ahead"""
    L, step = s.leg, lambda on: dict(on=on, duty=duty, fwd=ahead * s.leg, back=behind * s.leg, lift=lift * s.leg, toe=toe)
    arm = arms or (lambda k: {f"UpperArm.{'L' if k > 0 else 'R'}": lambda t: (k * swing * cos(t) - swing * .12, 0, 0), f"LowerArm.{'L' if k > 0 else 'R'}": lambda t: (-elbow[0] - elbow[1] * (.5 - k * .5 * cos(t)), 0, 0)})
    return {"seconds": seconds * s.pace, "loop": True, "gait": {"Foot.L": step(0), "Foot.R": step(.5)},
            "body": {"Body.loc": lambda t: (sway * L * sin(t), 0, (-low - bounce * math.cos(2 * tau * (t - when))) * L), "Body": lambda t: (lean * .45, -sway * 110 * sin(t), -twist * .55 * cos(t)),
                     "Chest": lambda t: (lean * .55, sway * 60 * sin(t), twist * 1.4 * cos(t)), "Head": lambda t: (-lean * .9, 0, -twist * .8 * cos(t)), **{k: (lambda t, v=v: v) for k, v in KNEES.items()}, **arm(1), **arm(-1)}}


def walk(s): return gait(s, 1.06, .29, .31, .11, .60, 38, .045, .016, 0, 3, .028, 7, 24, (10, 16))
def run(s): return gait(s, .68, .24, .44, .30, .36, 55, .085, .040, .18, 17, .012, 9, 38, (62, 18))
def sprint(s): return gait(s, .54, .30, .58, .42, .30, 62, .105, .045, .15, 28, .008, 11, 54, (68, 20))


def crouched(s, k):
    """Arms ahead, ready"""
    a = "L" if k > 0 else "R"
    return {f"UpperArm.{a}": lambda t: (-22 + k * 9 * cos(t), -8 * k, 0), f"LowerArm.{a}": lambda t: (-58 - 6 * k * cos(t), 0, 0)}


def sneak(s): return gait(s, 1.45, .24, .26, .14, .64, 30, .30, .012, 0, 34, .030, 6, 0, (0, 0), arms=lambda k: crouched(s, k))


def crouch(s):
    def at(d): return {"Body.loc": s.body(0, .05, -.33 - .012 * d), "Body": (15, 0, 0), "Chest": (17 + 1.5 * d, 0, 0), "Head": (-26 - d, 0, 0), "Foot.L.loc": (.03 * s.leg, -.12 * s.leg, 0), "Foot.R.loc": (-.03 * s.leg, .12 * s.leg, 0), **KNEES,
                       "UpperArm.L": (-22 + d, -8, 0), "UpperArm.R": (-22 + d, 8, 0), "LowerArm.L": (-58, 0, 0), "LowerArm.R": (-58, 0, 0)}
    return {"seconds": 2.6, "loop": True, "keys": {0: at(0), 1.3: at(1)}}


def idle(s):
    def at(d, x): return {"Body.loc": s.body(x, 0, -.010 - .006 * d), "Body": (0, -60 * x, 0), "Chest": (1.6 * d, 60 * x, 0), "Head": (-1.2 * d, 0, 4 * d - 2), "UpperArm.L": (-2 + d, -2 * d, 0), "UpperArm.R": (-2 + d, 2 * d, 0), "LowerArm.L": (-9 - 2 * d, 0, 0), "LowerArm.R": (-9 - 2 * d, 0, 0), **KNEES}
    return {"seconds": 3.2, "loop": True, "keys": {0: at(0, .010), 1.6: at(1, -.010)}}


def rest(s): return {"Body.loc": (0, 0, 0), "Body": (0, 0, 0), "Chest": (0, 0, 0), "Head": (0, 0, 0), **KNEES}


DOWN, BY = (.10, .04, -.95), (.26, .34, -.68)      # a hand at the side, and where it goes by to get ahead without touching the trunk


def punch(s):
    feet = {"Foot.L.loc": (.03 * s.leg, -.24 * s.leg, 0), "Foot.R.loc": (-.03 * s.leg, .16 * s.leg, 0), "Foot.R": (0, 0, -24), **KNEES}; still = {"Foot.L.loc": (0, 0, 0), "Foot.R.loc": (0, 0, 0), "Foot.R": (0, 0, 0)}
    def at(back, up, body, chest, head, l, r, **more): return {**s.hold({"Body.loc": s.body(0, back, up), "Body": body, "Chest": chest, "Head": head}, l, r), **feet, **s.fist("L", "R"), **more}
    end = {**s.hold(rest(s), DOWN, DOWN), **still, **s.fist("L", "R", deg=6)}; near, blow = (.10, .52, -.10), (-.26, .99, -.02)
    return {"seconds": .9, "keys": {0: end, .08: at(.03, -.05, (1, 0, -6), (2, 0, -11), (-2, 0, 14), BY, BY), .18: at(.06, -.09, (2, 0, -12), (4, 0, -22), (-4, 0, 28), (.10, .62, -.06), (.20, .46, -.14)), .32: at(-.12, -.10, (6, 0, 12), (8, 0, 24), (-8, 0, -30), near, blow, ease="snap"), .42: at(-.13, -.10, (6, 0, 13), (8, 0, 25), (-8, 0, -30), near, blow),
            .62: at(0, -.08, (2, 0, -4), (4, 0, -6), (-4, 0, 6), (.10, .60, -.06), (.20, .46, -.14)), .76: at(0, -.04, (1, 0, -2), (2, 0, -3), (-2, 0, 3), BY, BY), .9: end}}


def hurt(s):
    def arm(a, e): return {"UpperArm.L": (a, -a * .5, 0), "UpperArm.R": (a, a * .5, 0), "LowerArm.L": (-e, 0, 0), "LowerArm.R": (-e, 0, 0)}
    return {"seconds": .55, "keys": {0: {**rest(s), **arm(0, 8), "Foot.R.loc": (0, 0, 0)}, .09: {"Body.loc": s.body(0, .10, -.05), "Body": (-5, 0, 6), "Chest": (-15, 0, 12), "Head": (16, 0, -8), **arm(-26, 40), "Foot.R.loc": (0, .10 * s.leg, .03 * s.leg), "ease": "out"},
            .24: {"Body.loc": s.body(0, .07, -.09), "Body": (5, 0, 2), "Chest": (12, 0, 3), "Head": (-6, 0, -2), **arm(-14, 36), "Foot.R.loc": (0, .16 * s.leg, 0)}, .55: {**rest(s), **arm(0, 8), "Foot.R.loc": (0, 0, 0)}}}


def interact(s):
    def at(k, r, **more): return {**s.hold({"Body.loc": s.body(0, -.05 * k, -.02 * k), "Body": (3 * k, 0, 4 * k), "Chest": (5 * k, 0, 9 * k), "Head": (4 * k, 0, -10 * k)}, DOWN, r), **KNEES, **s.fist("R", deg=12 * k), **more}
    return {"seconds": 1.5, "keys": {0: at(0, DOWN), .2: at(.35, BY), .45: at(1, (-.12, .80, -.10)), .62: at(1.15, (-.12, .93, -.10), ease="out"), .85: at(1.15, (-.12, .93, -.11)), 1.0: at(1, (-.10, .78, -.10)), 1.25: at(.35, BY), 1.5: at(0, DOWN)}}


def repair(s):
    """On one knee, and a hand that strikes"""
    low = s.hip.z - s.shin * 1.02 - s.ankle.z * .6
    low = -(s.hip.z - max(s.shin * 1.10, s.hip.z - low * .98)) / s.leg
    def at(d, **more): return {**s.hold({"Body.loc": s.body(-.02, .02, low), "Body": (8, 0, 0), "Chest": (20 + 5 * d, 0, 7 * d), "Head": (8, 0, -5 * d)}, (-.16, .62, -.52), (-.02, .60 + .06 * d, -.10 - .42 * d)), **KNEES,
                               "Foot.L.loc": (.05 * s.leg, -.34 * s.leg, 0), "Foot.R.loc": (-.02 * s.leg, .44 * s.leg, .10 * s.leg), "Foot.R": (62, 0, 0), "Knee.R": (-.15, -1, -.3), **s.fist("L", "R"), **more}
    return {"seconds": 1.1, "loop": True, "keys": {0: at(0), .30: at(-.12), .46: at(1, ease="snap"), .56: at(.88)}}


def swing(s):
    """A blow with a tool held in both hands, from over the shoulder"""
    def at(c, z, l, r, back, up, **more): return {**s.hold({"Body.loc": s.body(0, back, up), "Body": (c * .35, 0, z * .5), "Chest": (c, 0, z), "Head": (-c * .7, 0, -z)}, l, r), **KNEES, "Foot.L.loc": (.05 * s.leg, -.20 * s.leg, 0), "Foot.R.loc": (-.05 * s.leg, .14 * s.leg, 0), **s.fist("L", "R"), **more}
    ready = at(6, -6, (-.34, .66, -.44), (-.14, .56, -.34), 0, -.06)
    return {"seconds": 1.2, "loop": True, "keys": {0: ready, .46: at(-10, -22, (-.60, .52, .30), (-.06, .30, .46), .07, -.04), .66: at(28, 12, (-.30, .78, -.50), (-.20, .68, -.46), -.10, -.16, ease="snap"), .78: at(27, 11, (-.30, .76, -.48), (-.20, .66, -.44), -.09, -.15)}}


def bent(s, deep, lean, a, e, out=4):
    return {"Body.loc": s.body(0, .10 * deep / .3, -deep), "Body": (lean * .4, 0, 0), "Chest": (lean * .6, 0, 0), "Head": (-lean * .75, 0, 0), **KNEES, "UpperArm.L": (a, -out, 0), "UpperArm.R": (a, out, 0), "LowerArm.L": (-e, 0, 0), "LowerArm.R": (-e, 0, 0)}


def feet(s, up, back=0.0, toe=0, apart=0.0): return {f"Foot.{k}{w}": v for k, x, y in (("L", 1, apart), ("R", -1, -apart)) for w, v in ((".loc", (.02 * x * s.leg * (up > 0), (back + y) * s.leg, up * s.leg)), ("", (toe, 0, 0)))}


def air(s, d=0.0): return {**bent(s, -.16, 6, -34 - 4 * d, 46, 20 + 3 * d), **feet(s, .30 + .01 * d, .08, 34, .10)}


def jump_start(s): return {"seconds": .62, "keys": {0: {**bent(s, 0, 0, 0, 8), **feet(s, 0)}, .26: {**bent(s, .27, 34, 42, 24), **feet(s, 0)}, .44: {**bent(s, -.05, -3, -50, 40, 16), **feet(s, .055, 0, 42), "ease": "snap"}, .62: {**air(s), "ease": "out"}}}
def jump_air(s): return {"seconds": 1.2, "loop": True, "keys": {0: air(s), .6: air(s, 1)}}
def jump_land(s): return {"seconds": .70, "keys": {0: air(s), .12: {**bent(s, .02, 8, -26, 40, 18), **feet(s, 0, 0, 0, .04), "ease": "snap"}, .24: {**bent(s, .28, 36, 14, 34, 12), **feet(s, 0, 0, 0, .04), "ease": "out"}, .70: {**bent(s, 0, 0, 0, 8), **feet(s, 0)}}}


def death(s):
    """Knees give way, and it falls on its back"""
    def arm(l, r, e): return {"UpperArm.L": l, "UpperArm.R": r, "LowerArm.L": (-e, 0, 0), "LowerArm.R": (-e, 0, 0)}
    low = -(s.hip.z - .17 * s.leg) / s.leg
    flat = {"Body.loc": s.body(0, .34, low), "Body": (-82, 0, 4), "Chest": (-5, 0, 0), "Head": (4, 0, 14), **arm((-8, -48, 0), (-4, 40, 0), 22), "Foot.L.loc": (.10 * s.leg, -.42 * s.leg, 0), "Foot.R.loc": (-.12 * s.leg, -.30 * s.leg, 0), "Foot.L": (-38, 0, 0), "Foot.R": (-20, 0, 0), "Knee.L": (.35, -.3, 1), "Knee.R": (-.35, -.3, 1)}
    return {"seconds": 1.7, "keys": {0: {**rest(s), **arm((0, 0, 0), (0, 0, 0), 8), **feet(s, 0)}, .22: {"Body.loc": s.body(0, .05, -.06), "Body": (-6, 0, 3), "Chest": (-14, 0, 6), "Head": (14, 0, 0), **arm((-24, -16, 0), (-20, 16, 0), 44), **feet(s, 0)},
            .55: {"Body.loc": s.body(.02, .20, -.42), "Body": (-20, 0, 4), "Chest": (10, 0, 4), "Head": (18, 0, 4), **arm((-22, -30, 0), (-18, 26, 0), 40), "Foot.L.loc": (.06 * s.leg, -.14 * s.leg, 0), "Foot.R.loc": (-.06 * s.leg, -.04 * s.leg, 0), "Foot.L": (0, 0, 0), "Foot.R": (0, 0, 0)},
            .92: {**flat, "ease": "snap"}, 1.04: {**flat, "Body": (-77, 0, 4), "Head": (-6, 0, 12), **arm((-14, -46, 0), (-10, 38, 0), 30)}, 1.22: flat, 1.7: flat}}


def wave(s):
    # the collar bone goes up with the arm: if only the arm turns, the shoulder is strangled
    def at(o, h): return {**s.hold({"Body.loc": s.body(.01, 0, -.008), "Body": (0, 0, 0), "Chest": (0, -3, 3), "Head": (-3, h, -5)}, DOWN, (.34 + o, .24, .70)), **KNEES, **({"Shoulder.R": (0, 25, 0)} if "Shoulder.L" in s.bones else {})}
    return {"seconds": 1.3, "loop": True, "keys": {0: at(0, 4), .325: at(.20, 5), .65: at(0, 6), .975: at(.20, 5)}}


ALL = {f.__name__: f for f in (idle, walk, run, sprint, crouch, sneak, punch, hurt, interact, repair, swing, jump_start, jump_air, jump_land, death, wave)}


def lack(bones): return [b for b in NEED if b not in bones]


def move(name, bones, *trunk): return ALL[name](Size(bones, *trunk))
