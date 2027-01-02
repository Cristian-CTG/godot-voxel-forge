# From a character sheet to a body

`studio/sheet.py` reads one picture with the front, side and back of a person and writes the two files that a body needs. Build `native/sight` first (`cargo build --release`).

    python3 studio/sheet.py sheet.png --out DIR [--straight] [--views front,side,back] [--rows 200]

| File | For |
|---|---|
| `DIR/sheet.json` | `Person(sheet=json.load(...))`: trunk, leg, arm and joints |
| `DIR/outline.json` | `Fit(json.load(...), P)`: 201 rows of each view |

## The picture

- White paper (every channel 238 or more) or a clear background. No shadow on the ground, no lines that join the figures. A name under a figure is left out; text or marks beside one are read as part of it.
- From left to right front, side, back. Other orders: `--views`. Front and back cannot be told apart, so look at the order in the report.
- The same scale and ground. Over 2 % of difference in height it warns.
- Standing, arms as an A, apart from the body. Arms against the body cannot be read: the report warns and `sheet.json` takes the usual ones of `Person`.
- The side may look either way.

## What is read and what is not

| Measure | From |
|---|---|
| Trunk: half width; back and front | front and back; side |
| Legs: inner and outer edge; back and front | front and back; side. Down to 0.12 of the height |
| Arm: width; shoulder, elbow, wrist, x and height | front. The shoulder is set from the armpit, the elbow from shoulder and wrist |
| Arm depth, how far forward its joints are | usual values: correct them by hand if it matters |
| Ankle height | 0.045: shoes hide it |
| `tall`, `heads`, `legs`, `bust`, hands, feet, head, hair, clothes, colours | not read: give them to `Person` and to your piece |

The report gives the crotch: use it as `legs`.

The side view shows everything that sticks out at a height: an arm, hair, the chest. Where the arm or a bag covers the trunk, its depth is theirs.

Look at the body over the picture before dressing it, and correct `sheet.json` by hand where needed: a boot hides the ankle (taper the leg), and the neck takes the width of hair or a collar.

## `--straight`

Legs that stand apart look bent on a low poly body. It moves the middle line of each leg to a vertical line from the top of the thigh, in `sheet.json` and `outline.json` alike.

## Left and right

x is to the left of the person: in the front view that is the right side of the picture, and the back view is mirrored.
