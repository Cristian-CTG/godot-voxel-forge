"""The leg, from the thigh to the ankle, made with the 8 steps of LOW POLY PROS. STEP=6 python3 studio/soft.py examples/parts/leg.py stops at the sixth.
   python3 studio/soft.py examples/parts/leg.py --out leg.png"""
import os
from soft.person import Person
from soft.parts import LEG, leg
from soft.shape import *

P = Person(); STYLE, QUADS, FLOOR = "lowpoly", True, False
PAINT = {"clay": "#aeb6bd"}
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0))}


def build():
    b = Body(); m, rows = leg(P, int(os.environ.get("STEP", len(LEG)))); m.into(b, "clay", {"Root": 1}, "legs"); return b
