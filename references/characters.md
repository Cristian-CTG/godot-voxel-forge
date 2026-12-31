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

## Changing the body

- `_box` works in whole cubes from the joint. The last box wins, so the face is painted flush on the head.
- `_side` mirrors a corner, so both sides match.
- Keep limbs square: large flat faces read as cloth, and only the corners step.
- If you move the legs in `JOINTS`, change the step length in `step()` too.
- The lower part of a limb goes up inside the upper one. Without that, a gap shows when it bends.
- Each part is shifted about a millimetre so two parts never share a plane. Keep that shift when adding one.

## Look at it moving

Photograph at least: front, side, back, both extremes of the step, and the face up close.

## Shadows

A person moves always, so each light that sees them redraws its shadows. Keep few lights with shadows around, or give the shadow only to the strongest ones.

## Limits

It walks and stands. It does not hold objects, climb or crouch, and the hands are single blocks with a thumb.
