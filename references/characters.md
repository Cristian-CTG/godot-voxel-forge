# People

`figure.gd` builds a person from one row of data: about three heads tall, 1.35 m, in the same 2.5 cm cube as the machines. The parts are rigid, so there is no skin to deform.

## One style with the scene

People and things must look made of the same stuff:

- **Same cube.** Do not give people finer cubes to add detail: small cubes on round shapes turn into stripes.
- **Same wear.** `grime` dirties cloth as rust does metal. A helmet uses the paint of the machines.
- **Same palette.** Muted linear colours, close to those in `pieces.gd`.
- Judge them inside the scene and its light, never only on a grey background.

## A new person

Add a row to `PEOPLE`, or pass a dictionary to `build()`:

| Key | What |
|---|---|
| `skin`, `hair`, `top`, `legs`, `boots` | Colours. All needed. `legs` is the whole overalls |
| `gloves` | Colour. Leave it out for bare hands |
| `hat` | Colour of a helmet. Leave it out for none |
| `bun` | `true` for hair tied up, with a loose lock |
| `slim` | `true` for a trunk two cubes narrower |
| `grime` | How dirty the clothes are, from 0 to 1 |

`stance = "hips"` puts the hands on the hips while standing.

`speed`, in metres per second, moves the legs; .75 is a normal walk. The node itself is moved by whoever carries it, at the same speed, or the feet will slide.

## Clothes and gear

What a row of data cannot give goes in a function, without touching the kit. `project/demo/people.gd` makes a welder with apron and mask this way:

```gdscript
p.build(WELDER, welder_gear)

static func welder_gear(out: Dictionary, who: Dictionary) -> void:
	var leather := {"c": Color(.34, .17, .075), "kind": Forge.RUBBER, "old": .75}
	Figure.box(out.chest, [-6, 0, 5], [6, 9, 7], leather)      # corner, corner, look
	Figure.box(out.head, Figure.side(1, 9, 11, -2), Figure.side(1, 11, 14, 2), leather)      # 1 left, -1 right
```

Whole cubes, counted from each joint. These are the boxes of the body, to know where the surface is:

| Joint | Takes up, from corner to corner |
|---|---|
| `hips` | (-7, -3, -5) to (7, 4, 5) |
| `chest` | (-7, 0, -5) to (7, 14, 6). The bib front is at z = 5 |
| `head` | Face (-8, 1, -7) to (8, 15, 7). Hair up to y = 17, or 19 with `bun`, and one cube wider |
| `arm.L`, `arm.R` | (-3, -8, -3) to (3, 3, 3) |
| `fore.L`, `fore.R` | (-3, -9, -3) to (3, 2, 4). The hand starts at y = -5 |
| `thigh.L`, `thigh.R` | (-3, -6, -3) to (3, 1, 3) |
| `shin.L`, `shin.R` | (-3, -4, -4) to (3, 2, 4) |
| `foot.L`, `foot.R` | (-3, -4, -4) to (3, 1, 6) |

- With `slim`, the trunk is one cube narrower on each side.
- What crosses two joints is split: an apron skirt needs one half per thigh, or it sticks out like a board when walking.
- Everything on a joint is baked with it and costs no extra node.

## Changing the body


- `box` works in whole cubes from the joint. The last box wins, so the face is painted flush on the head.
- `side` mirrors a corner, so both sides match.
- Keep limbs square: large flat faces read as cloth, and only the corners step.
- If you move the legs in `JOINTS`, change the step length in `step()` too.
- The lower part of a limb goes up inside the upper one. Without that, a gap shows when it bends.
- Each part is shifted about a millimetre so two parts never share a plane. Keep that shift when adding one.

## Look at it moving

`freeze(.25)` and `freeze(.75)` stop at the two widest steps: add them as a state of your library. Or see the walk itself:

`show(target, piece, times: [0.2, 0.4, 0.6, 0.8], set: {"speed": 0.75}, view: "left")`

Look also at the back and, with `focus`, at the face.

## Shadows

A person moves always, so each light that sees them redraws its shadows. Keep few lights with shadows around, or give the shadow only to the strongest ones.

## Limits

It walks and stands. It does not hold objects, climb or crouch, and the hands are single blocks with a thumb.
