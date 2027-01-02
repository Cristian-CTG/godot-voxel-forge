"""The trunk, made with the 12 steps of LOW POLY PROS. STEP=7 python3 studio/soft.py examples/parts/torso.py stops at the seventh.
   python3 studio/soft.py examples/parts/torso.py --out torso.png"""
import os
from soft.person import Person
from soft.parts import TORSO, torso
from soft.shape import *

P = Person(); STYLE, QUADS, FLOOR = "lowpoly", True, False
PAINT = {"clay": "#aeb6bd"}
BONES = {"Root": ("", (0, 0, 0), (0, .1, 0))}


def build():
    b = Body(); m, rows = torso(P, int(os.environ.get("STEP", len(TORSO)))); m.into(b, "clay", {"Root": 1}, "trunk"); return b
