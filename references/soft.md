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
4. Paint, then expressions (`look: "looks"`), then clips (`look: "clips"`).
5. `save`, and then `show`, `critique` and `view` on the `.glb`.

## Shapes: `from soft.shape import *`

Places are `(x, f, z)` in metres: x towards its left, f forward, z up.

| | |
|---|---|
| `skin(b, rings, colour, bones, "name")` | Joins rings with the same number of points. Almost everything is this |
| `level(z, x, half_width, back, front, n, p)` | A horizontal ring. p 2 is an oval, 4 almost a box |
| `across(path, radii, n)` | Rings across a path: arms, horns, handles |
| `plate(b, frame(at, looks_towards), shape, low, high, ...)`, `cushion`, `strap` | Buckles, pockets, belts that lie on something |
| `lay(b, tree, *disc(...), ...)`, `ribbon(top, low)` | Eyes, brows and mouth, laid on the face as they are seen from the front |
| `at = b.mark()` ... `b.mirror(*at)` | What was made since then, on the other side |
| `curve(rows)` | The same rings, with smooth steps between them |

`bones` is `{"Chest": 1}` for the whole part, or a list with one for each ring: `{"Chest": .5, "Neck": .5}` where it bends. At most 4 for each ring.

## What the file says

| Name | What |
|---|---|
| `build()` | Gives a `Body`, or `{"body": ..., "hat": ...}`. What can be taken off goes apart, and its name in `TAKE_OFF` |
| `face(**look)`, `LOOKS` | The head with its expressions: the same points in the same order in each one |
| `PAINT`, `GLOW`, `PLAIN` | Colours by name; those that give light; those without paint on top (eyes, mouth) |
| `BONES` | `{name: (parent, head, tail)}`. What ends in `.L` is repeated in `.R`. With the names of the example, library clips also work |
| `HEAD` | `(x, f, z, size)`, for the photos and the light of the face |
| `LINE(part)` | Metres of the line of ink of each part. 0 for tiny ones: the line doubles the triangles |
| `STRIPES` | `(parts, axis, from, to, [(share, colour)])`. Both styles. In low poly, put a ring of points at each edge |
| `STROKES`, `PATCHES`, `BLUSH`, `FRECKLES`, `DIRT`, `GRAIN`, `SHEEN` | Only the cartoon. Folds, patches, cheeks, dirt, hair: in metres, as seen from `front`, `back`, `side`, `right` or `top`. Nothing is unwrapped by hand |
| `SAME` | Parts between which there is no line, such as hand and thumb |
| `ROOM` | More or less room in the drawing: `{"head": 1.6, "sole": .5}` |
| `TRIS`, `FLOOR` | Its limit, and if it stands on the ground |

## Clips

```python
CLIPS = {"wave": {"seconds": 1.6, "loop": True, "base": ("idle", 0), "keys": {0: {"Hand.R.to": (-.34, -.08, .70)}, .4: {"Hand.R.to": (-.41, -.06, .66)}}},
         "walk": {"seconds": .8, "gait": {"Foot.L": dict(on=0, duty=.55, fwd=.085, back=.085, lift=.045), "Foot.R": dict(on=.5, ...)}},
         "run": {"from": "Jog_Fwd_Loop", "loop": True, "back": 13, "face": 0, "open": 10}}
HANG = {"Lantern": (1.5, .18, 40, 0)}      # swings in a second, damping, most degrees, and if it obeys the body (1) or the ground (0)
```

- In keys, y looks backwards: a hand ahead has y negative. `Body.loc` lowers the hips and the feet stay where they are. What can be moved: a bone (`"Chest"`, degrees), `"Body.loc"`, `"Foot.L.loc"`, `"Hand.L.to"` (a place) with `"Hand.L.of": "Chest"` if that place travels with a bone, and `"Knee.L"` (where it looks). `"ease"` in a key: smooth, linear, snap, out or hold.
- `from` takes a clip from another `.glb`, given in `library`. It works with the [Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html) of Quaternius (CC0), which is not included, and with any `.glb` made here.
- Those libraries carry the head low and the back bent. `back` and `face` put the middle of both where you say, in degrees, and the movement stays. `open` takes the arms away from what hangs at the belt. The feet are planted for the length of these legs.
- What hangs moves by itself in every clip.

## What it measures

Height over the ground, triangles against `TRIS`, feet that sink, a face that looks at the floor in a clip, a clip that does not repeat, colours and bones that do not exist, with their part. It does **not** measure if it looks good, if an arm goes through the body or if it resembles the sheet: that is `critique`, and your eyes.

## In the game

- **Godot**: copy `project/voxel_forge/toon.gd` and call `Toon.dress(model)` once. Without it the cartoon is seen with soft shadows. `Toon.dress(model, Color(.3, .3, .45))` for a dark place.
- **Other engines**: the line of ink is in the mesh, and needs hidden back faces. The two tones need a shader there: a step at .19 of the light, and the colours of `extras.toon` of the material for the shade.
