"""The trunk and the legs joined, with the seat, in the 7 steps of LOW POLY PROS. STEP=3 python3 studio/soft.py examples/parts/lower.py stops at the third.
   python3 studio/soft.py examples/parts/lower.py --out lower.png"""
import os
from soft.person import Person
from soft.parts import LOWER, lower
from soft.shape import *

P = Person(); STYLE, QUADS, FLOOR = "lowpoly", True, False
PAINT = {"clay": "#aeb6bd"}
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0))}


def build():
    b = Body(); m, rows = lower(P, int(os.environ.get("STEP", len(LOWER)))); m.into(b, "clay", {"Root": 1}, "body"); return b
