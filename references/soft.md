# Characters with skin: low poly or cartoon

For what cubes and hard parts cannot do: cloth that bends, a round face, a line of ink. You write a Python file with the shapes, the skeleton and the paint; `soft` builds it and gives a `.glb` with skeleton, clips and expressions, in less than a second and without any other program. The same file serves for both styles.

![The same file in both styles](../docs/soft.jpg)

```
soft(target: "gnome.py")                                  four sides, and what to fix
soft(target: "gnome.py", look: "head", still: true)       the head every 30 degrees and from above
soft(target: "gnome.py", look: "clips", clip: "walk")
soft(target: "gnome.py", style: "lowpoly", save: "gnome.glb")
```

Without the server: `python3 studio/soft.py gnome.py --look head`. Once: `cargo build --release` in `native/soft`. The file of the piece is a program: run only those you trust.

Start from [examples/gnome.py](../examples/gnome.py): it has everything below.

## The steps

1. Read the sheet: cut each view with a grid in metres and write down the widths at each height. `trace` gives proportions and colours. Measure the colours: by eye they come out too bright.
2. Body without arms, then one arm and one leg, then the other side with `mirror`. `still: true` while there are no clips.
3. Head, and `look: "head"` **before showing it to anyone**. Right from four sides can be broken between them. If it looks sunken from above, it lacks cheekbones.
4. Paint, then expressions (`look: "looks"`), then clips (`look: "clips"`), `look: "joints"` (each one when it bends most), and `look: "faults"` if it says that something goes through.
5. `save`, and then `show`, `critique` and `view` on the `.glb`.

## Shapes: `from soft.shape import *`

Places are `(x, f, z)` in metres: x towards its left, f forward, z up.

| | |
|---|---|
| `skin(b, rings, colour, bones, "name")` | Joins rings with the same number of points. Almost everything is this |
| `level(z, x, half_width, back, front, n, p)` | A horizontal ring. p 2 is an oval, 4 almost a box |
| `across(path, radii, n)` | Rings across a path: arms, horns, handles |
| `limb(b, BONES, ["UpperArm.L", "LowerArm.L"], [(0, .05), (1, .04)], colour, "arm", root="Chest")` | An arm, leg or tail as one skin, with its loops and shares already at each joint. Start limbs with this |
| `pinch(rings, shares, i, cap=1)` | For a knee or an elbow made with `skin`: the rings before and after the joint `i` meet it at both sides. `limb()` does it alone |
| `plate(b, frame(at, looks_towards), shape, low, high, ...)`, `cushion`, `strap` | Buckles, pockets, belts that lie on something |
| `lay(b, tree, *disc(...), ...)`, `ribbon(top, low)` | Eyes, brows and mouth, laid on the face as they are seen from the front |
| `at = b.mark()` ... `b.mirror(*at)` | What was made since then, on the other side |
| `curve(rows)` | The same rings, with smooth steps between them |

`bones` is `{"Chest": 1}` for the whole part, or a list with one for each ring: `{"Chest": .5, "Neck": .5}` where it bends. At most 4 for each ring. One of the list can be a function of the place: `hem()` in the example makes the skirt of a coat follow each thigh.

## A low poly person in a few lines

`from soft.person import *`. The method is that of the channel LOW POLY PROS: three cylinders joined edge to edge, clothes taken from the body, and the rest from basic shapes. See [ranger.py](../examples/ranger.py) and [brute.py](../examples/brute.py): the same code, other measures, about 2000 triangles each.

```python
P = Person(tall=1.65, heads=5.8, hips=.088, bust=.014)      # shares of the height; an unknown measure says which there are
BONES, HALF, HEAD = P.BONES, P.HALF, P.HEAD
STYLE, QUADS = "lowpoly", True
def build():
    b = Body(); m = P.mesh("skin")
    m.wear("shirt", m.torso() | m.arms(0, .46), "cream", .007); m.wear("trousers", m.hips() | m.legs(0, .6), "brown", .010)
    m.band(b, "belt", "trunk", P.at_trunk(.5), .05, "dark"); m.nose(b, "skin"); m.ears(b, "skin"); m.into(b); return b
```

| | |
|---|---|
| `QUADS = True` | Each face of four sides is one plane for the eye. Without it they are cut in two at random, which is the look of another style, and a body looks like crumpled paper |
| Usual measures | Taken from a finished body of that channel, pixel by pixel: 6.6 heads, legs .53 of the height, and half widths of shoulders .083, waist .048, hips .078 (widest just over the crotch), neck .016, thigh .034, calf .025, arm .015. Limbs are about 1.35 times deeper than wide, and the legs go a little back from hip to ankle. By eye everything comes out too thick |
| trunk 12, arm 6, leg 8 | Not by chance: the hole of the shoulder has 6 points and that of the hip 8, so all is one skin. The shoulder comes down over the arm, which goes in **from below**, at the height of the armpit |
| `m.wear(name, faces, colour, out)` | Clothes: faces of the body, pushed out. The skin below is taken away, so it cannot come out. Choose with `torso hips arms legs hands feet neck head`, joined with `\|`. `arms(0, .46)` is a short sleeve |
| `m.band(b, name, "trunk", "arm" or "leg", ...)` | Belt, bracelet, collar; with `jag`, fur or torn cloth. It is a loop of the body, and bends with it |
| `tube` (4 to 12 sides), `block`, `ball`, `plate(..., ngon(6, ...))` | What is not body: handles 6, pots 8, pouches and hammers a cube with its chamfer, buckles and pads a hexagon |
| `m.cap(colour)`, `sheet(b, rows, ...)`, `lock(b, path, ...)` | Hair: the head itself pushed out, a fringe in one sheet whose last row goes up and down, and single locks. `P.on_head(angle, height, out)` gives places on the head |

Clothes that the game puts on and takes off: `return {"body": b, **m.into(b, apart={"top", "shorts"})}` and the same names in `TAKE_OFF`. The skin below stays whole. So that it does not come out when it bends, the cloth has the points and the shares of the skin, and the skin needs a loop where the cloth ends: `Person(cuts={"arm": [.25], "leg": [.24]})`, with the same numbers in `m.arms(0, .25)` and `m.legs(0, .24)`. If it still shows, push the cloth out a little more.

`bust` cuts a panel out of the chest and joins a round shape of 12 faces to its edge, so there is a valley between the two. `wear(..., taut=.8)` makes the cloth go straight over that valley and over that of the seat: cloth is stretched, it is not a copy of the body. The loops of `cuts` are straight, for hems. `strands(b, rows, tips, ...)` is hair that goes down together and then ends in one point for each column.

### Parts, step by step

> An experiment, not a reference: these parts follow the order of the steps of the channel, but they have points where his mesh has none, and the person who asked for them stopped the work there. Use `Model` and the way of looking at each step; do not take the shapes as his.

A part is learnt alone before it is joined to another. `soft.model.Model` has the operations of a modeller: `tube` (rings), `extrude`, `delete`, `cut` (a loop between two rows), `column` (a loop along several), and `whole` for the mirror; `holes()` gives the open loops, which is where the next part goes. `soft.parts.torso(P, step)` is the trunk in the 12 steps of the channel, and stops at the one that is asked: `STEP=7 python3 studio/soft.py examples/parts/torso.py`. `soft.parts.leg(P, step)` is the leg in 8 (`examples/parts/leg.py`), and `soft.parts.lower(P, step)` joins both and makes the seat in 7 (`examples/parts/lower.py`).

New points come from cuts, not from the hand: `cut` and `column` for whole loops, `ladder` for a cut across some faces, `strip(a, b, closed=True)` for a bridge between two loops, and `merge` and `dissolve` to tidy up. A body made this way has faces of four sides: a test fails if one of three appears. The join is a bridge of 8 faces between the hole of the trunk and the top of the leg, and a cut in its middle, which goes all around the leg: behind, that loop is the lowest of the cheek and what goes out most, and from it to the leg there is the crease; in front it is the line of the groin.

What those steps teach: the trunk is a bottle, with a tall upper row and a very low slope to the neck; the shoulder is **two faces of the side pulled out**, a short wing whose two faces below are deleted, and that is why the hole of the arm has 6 points and the arm is a cylinder of 6; the hips are a cone of two rows whose edge goes up to the sides; the leg is a cylinder of 8 whose inner line stays upright, so all the change of width is outside; its top goes down to the groin in front only, and behind it stays level under the seat; a loop at the middle of the thigh leans, lower inside; the knee is three cuts whose outer two are joined to the middle one at both sides, and then the two lines beside each tip are dissolved, so all its faces have four sides and in front and behind there is the same lens: in front it goes out, the kneecap, and behind it goes in; a loop runs along the whole back of the trunk close beside the middle (6 to 10 thousandths of the height), and the middle line goes in softly between both, the furrow of the spine, from the seat to a little under the neck; that loop goes from the edge of the hips to the base of the neck; and the bridge between the legs joins the middle edge of the front to that narrow strip with two cuts, which leaves 8 points for each leg.

### Moving points by hand

`python3 studio/edit.py` serves a page at `http://127.0.0.1:8765` (only on this computer) where a person moves the points of a part: drag a point and its mirror follows, select a whole row by its name, widen or narrow it, and put a picture behind to compare. `--html FILE` writes the page too, to open it as a file while the server runs.

The server answers only to its own page: the page carries a key (`soft/tweaks/.edit-key`, not in git), and the name and the origin of each request are checked, so another page open in the browser cannot read or write through it. If the page was written with `--html` before the key existed, write it again.

Saving writes `soft/tweaks/PART.json`, `{"moves": {"waist:3": [x, y, z]}}`: how far each point is from where the code puts it, in shares of the height, with the point called by its row and place, so a move lasts when the part gets more points elsewhere. `soft.parts` adds the moves at the last step of the part, and a part inside another has them too. Delete the file to go back. After a save, read the file, look at the part, and when the moves are right write them into the code of the part and delete the file: a tweak says where, and not why.

### From a drawing

Ask for a sheet as the channel does: front, left side and back, strictly orthographic, the same scale and ground, white background, arms 20 degrees from the body, tight clothes, no text. Then, in this order:

0. `python3 studio/sheet.py PICTURE --out DIR` (tool `sheet`) reads the picture and writes `sheet.json` and `outline.json`: see [sheet.md](sheet.md). Look at what it says it could not read.
1. `Person(sheet={"trunk": [(height, half width, back, front)], "leg": [(height, inner, outer, back, front)], "arm": [(share, half width, half depth)], "joints": {...}})`, in shares of the height. Each ring of the body takes its numbers from there. Draw the mesh over the picture and look at it before dressing it. `ahead` moves the face forward from the neck.
2. Clothes and hair.
3. `Fit(outline, P, hair=(names of its parts))` of `soft.fit`: it compares the outline of the dressed person with that of the drawing at 200 heights, and pulls what is left. It is the last step and moves little: 2 % of the height each time.

The outline fixes the edge and says nothing of the inside. Before the drawing is used: a boot hides the ankle (taper the leg from the calf to the ankle by hand), and legs that stand apart look bent when the body is seen as low poly (bring their middle line to a straight one, in the sheet and in the outline alike). If skin gets dents under the edge of a garment, leave that zone out with `Fit(skip=("leg",))`.

Measure how much both outlines coincide, and look at the surface too: a fit can give a better number and a worse model. The front and the back of a generated sheet are not the same outline (93 % in the one we used), and a symmetrical person cannot do better than that.

When an arm goes over the shoulder, turn `Shoulder.L` some 25 degrees too: if only the arm turns, the shoulder is strangled.

## What the file says

| Name | What |
|---|---|
| `build()` | Gives a `Body`, or `{"body": ..., "hat": ...}`. What can be taken off goes apart, and its name in `TAKE_OFF` |
| `face(**look)`, `LOOKS` | The head with its expressions: the same points in the same order in each one |
| `PAINT`, `GLOW`, `PLAIN` | Colours by name; those that give light; those without paint on top (eyes, mouth) |
| `BONES` | `{name: (parent, head, tail)}`. What ends in `.L` is repeated in `.R`. With the names of the example, library clips also work |
| `HALF` | `{"LowerLeg.L", "LowerArm.L", "UpperArm.L"}`: a bone between each of these and its parent, that turns half. Skinning takes a short cut between two turns, and that is why a bent knee gets thin: with it, it keeps its width past 130 degrees. It is made alone, with its shares and written in every clip, so any engine plays it. If a game turns bones by itself (IK, ragdoll), it has to give `HalfX` half of the turn of `X` |
| `FOLLOW` | `{"Pad.L": ("UpperArm.L", .65)}`: that bone, of the same parent, turns this share of what the other does. For hard plates over a joint |
| `RIGID` | `{"pad", "helmet"}`: parts that may not deform. It stops if one of them follows more than one bone |
| `HEAD` | `(x, f, z, size)`, for the photos and the light of the face |
| `LINE(part)` | Metres of the line of ink of each part. 0 for tiny ones: the line doubles the triangles |
| `STRIPES` | `(parts, axis, from, to, [(share, colour)])`. Both styles. In low poly, put a ring of points at each edge |
| `STROKES`, `PATCHES`, `BLUSH`, `FRECKLES`, `DIRT`, `GRAIN`, `SHEEN` | Only the cartoon. Folds, patches, cheeks, dirt, hair: in metres, as seen from `front`, `back`, `side`, `right` or `top`. Nothing is unwrapped by hand |
| `EDGES`, `FACETS` | Only the cartoon. Hard things: `{"helmet": .003}` draws a line that wide, in metres, where the faces of a part meet at an angle or change of colour; `{"helmet": .12}` makes each face lighter or darker by where it looks. `"*"` is every part without its own. Cloth and skin are better without |
| `SAME` | Parts between which there is no line, such as hand and thumb |
| `UNDER` | Parts that slide one under another on purpose, such as a soft belly under a hard breastplate: `[{"belly", "chest"}]`. They are not measured against each other, so name only what you have looked at |
| `ROOM` | More or less room in the drawing: `{"head": 1.6, "sole": .5}` |
| `QUADS` | `True`: faces of four sides stay whole and with one tone, in low poly |
| `TRIS`, `FLOOR` | Its limit, and if it stands on the ground |

## Clips

Start here. These need no library, and are made with the measures of each character: `idle walk run sprint crouch sneak punch hurt interact repair swing jump_start jump_air jump_land death wave`.

```python
CLIPS = {n: {"move": n} for n in ("idle", "walk", "run", "punch", "death")}
```

It needs the bones of a person: `Body Chest Head`, and with `.L`, `UpperArm LowerArm Wrist UpperLeg LowerLeg Foot`. Hands go around the trunk and the beard, and the arms open up to 20 degrees if with that they stop going through the body (`"open"` in the clip sets it by hand). Short arms with a big beard still cross it in `punch` and `swing`. A clip that asks for a library and does not get it is made with the move of its name, if there is one.

For the rest, by hand or from a library:

```python
CLIPS = {"wave": {"seconds": 1.6, "loop": True, "base": ("idle", 0), "keys": {0: {"Hand.R.to": (-.34, -.08, .70)}, .4: {"Hand.R.to": (-.41, -.06, .66)}}},
         "walk": {"seconds": .8, "gait": {"Foot.L": dict(on=0, duty=.55, fwd=.085, back=.085, lift=.045), "Foot.R": dict(on=.5, ...)}},
         "run": {"from": "Jog_Fwd_Loop", "loop": True, "back": 13, "face": 0, "open": 10}}
HANG = {"Lantern": (1.5, .18, 40, 0)}      # swings in a second, damping, most degrees, and if it obeys the body (1) or the ground (0)
```

- In keys, y looks backwards: a hand ahead has y negative. `Body.loc` lowers the hips and the feet stay where they are. What can be moved: a bone (`"Chest"`, degrees), `"Body.loc"`, `"Foot.L.loc"`, `"Hand.L.to"` (a place) with `"Hand.L.of": "Chest"` if that place travels with a bone, and `"Knee.L"` (where it looks). `"ease"` in a key: smooth, linear, snap, out or hold.
- `from` takes a clip from another `.glb`, given in `library`. It works with the [Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html) of Quaternius (CC0), which is not included, and with any `.glb` made here.
- Those libraries carry the head low and the back bent. `back` and `face` put the middle of both where you say, in degrees, and the movement stays. `open` takes the arms away from what hangs at the belt. The feet are planted for the length of these legs.
- What hangs (`HANG`) moves by itself in every clip, and leans on the body in place of going into it: of 61 slants in each frame it takes the way through the whole clip that crosses least and does not jump. Hands that hit a beard from both sides still cross it.
- The feet of a library clip are planted, and if a knee, a pack or a back sinks the whole body goes up. `"plant": False` leaves it as it came.

## What it measures

Height over the ground, triangles against `TRIS`, what sinks, and with which part, a face that looks at the floor in a clip, a clip that does not repeat, colours and bones that do not exist, with their part. It does **not** measure if it looks good or if it resembles the sheet: that is `critique`, and your eyes.

In every clip, every second frame, it also measures:

| It says | What to do |
|---|---|
| A shoulder or a hand that looks odd in one clip | `clip: "repair", near: "UpperArm.L"`: that bone in eight moments and from three sides |
| `goes through: hand 7 cm into beard at 0.27 s` | If it gives `"open"`, put it in the clip: it was tried, and the arms come out. If not, change the pose. If it is a leg and a boot, they are one skin: see below |
| `leg 3 cm out of coat` | What covers it does not follow: share the hem with the thigh |
| `has 1 loop there. It needs 3` | Rings at the joint and at each side, or `limb()` |
| `begins in the air`, `comes out of the body` | The arm is a tube stuck beside the chest: give `limb(..., into=(a place inside))`, and it has a shoulder. Look at it without its pad |
| `no point is shared by both bones` | The ring on the joint, half and half |
| `touch when still and come apart` | One skin, or one goes further into the other |
| `gets a neck when it bends` | Only in one skin (`Person`): just after the joint the limb is under 75 % of its thickness. The points around it follow the other bone too much, or the joint is too deep: in a shoulder it goes high and outside |
| `gets thin when it bends` | Put that bone in `HALF`, and see it with `look: "joints"` |

Trousers that bend at the hips are not a fault, and fingers need two loops and not three. It ignores what was already inside when modelled, what sinks up to 1 cm (for 1.3 m of height), cloth over its own joint and parts marked as soft. A fist through the beard between two measured frames can escape.

## A joint that bends well

Measured on a leg bent 90 degrees. Width: what is left on the outer side. Volume: lost, against that of the knee.

| Joint | Triangles | Width | Volume |
|---|---|---|---|
| One ring | 32 | 71 % | 120 % |
| Three straight rings | 64 | 71 % | 35 % |
| Three rings that meet at the sides (`limb`, `pinch`) | 56 | 71 % | 33 % |
| The same without the middle one, with `HALF` | 44 | 59 to 81 % | 41 to 49 % |
| **Three that meet at the sides, with `HALF`** | **56** | **100 %** | **18 %** |

- The idea of the rings that meet comes from the channel LOW POLY PROS. It saves the triangles of the sides, which do not stretch; what keeps the width is the bone.
- A knee or elbow pad gives half of its share to each bone, and goes 3 to 5 cm into the limb: if it only touches, it comes off when the knee bends.
- A shoulder pad is hard: it cannot share its points between shoulder and arm, or it bends as rubber. Give the whole of it to a bone of its own, in `FOLLOW` with .5 to .65 of the turn of the arm, and name it in `RIGID`. Make it hollow, or its lid is seen when the arm goes up, and the sleeve thinner under it. Look at it with `near` in the clips that raise an arm: what crosses near its own joint is not measured.
- Clothes over skin that is seen: the same rings at the same heights, and the same shares as the skin below. If not, the skin comes out where only one of the two bends.

## What is one skin, and what is apart

| | |
|---|---|
| **One skin** | What bends together: sleeve from shoulder to cuff, trousers and boot, neck and torso. The change of colour is a ring, not another tube. Two tubes, one inside of the other, always cross at the knee |
| **Apart, and well inside of the other** | What does not bend: head, hand, buckle, lantern, sole. One bone for the whole part |
| **Apart, in another mesh** | What is taken off (`TAKE_OFF`), and the face, which has expressions |

Loops: three where it bends more than 50 degrees, two if less, and none between joints unless the outline changes there. Share .1, .5, .9.

## Fewer triangles

Spend them where the outline or a joint needs them. What is left over goes away by itself: faces that nobody can see **in any of its clips**, and points that do not change the shape. The line of ink gets its own lighter copy. Joints and expressions are not touched.

- `fine` is how much the shape may change, in millimetres. The gnome in low poly: 3410 as written, 3085 without noticing it, 2623 with `fine: 10`, which still looks the same at 500 pixels.
- Faces are left out for the clips that the piece has. If the game adds clips from elsewhere, use `fine: 0` or put those clips in the piece. With `still` none are left out.
- What really lowers it is writing less: fewer points in each ring (16 in the torso, 10 in an arm, 6 in a thumb), one skin in place of two, and no ring that lies on the line between its neighbours.

## In the game

- **Godot**: copy `project/voxel_forge/toon.gd` and call `Toon.dress(model)` once. Without it the cartoon is seen with soft shadows. `Toon.dress(model, Color(.3, .3, .45))` for a dark place.
- **Other engines**: the line of ink is in the mesh, and needs hidden back faces. The two tones need a shader there: a step at .19 of the light, and the colours of `extras.toon` of the material for the shade.
