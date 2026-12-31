# People

`figure.gd` builds a person from one row of data. The parts are rigid and the joints round: cubes do not stretch, so there is no skin to deform.

## A new person

Add a row to `PEOPLE`, or pass a dictionary to `build()`:

| Key | What |
|---|---|
| `skin`, `hair`, `top`, `legs`, `boots`, `gloves`, `bib` | Colours. All needed |
| `wide` | Body width: 1 normal, .9 slim |
| `hat` | Colour of a helmet. Leave it out for none |
| `bun` | `true` for tied hair |

`stance = "hips"` puts the hands on the hips while standing.

`speed`, in metres per second, moves the legs. The node itself is moved by whoever carries it, at the same speed, or the feet will slide.

## Changing the body

- Keep the joint heights of `JOINTS`: the walk is made for them.
- Place the face in whole cubes counted from the middle, as `_tile` does. Fractions of a cube come out lopsided.
- Big head and hands, and loose flat pieces for eyes and brows, read better from afar than natural proportions with tiny cubes.
- Give both sides of a joint a similar radius. If one is much thinner, a gap shows when it bends.
- Each part is shifted about a millimetre so two parts never share a plane. Keep that shift when adding one.

## Look at it moving

A still photo hides most mistakes. Photograph at least: standing, both extremes of the step, from behind, and the face up close.

## Shadows

A person moves always, so each light that sees them redraws its shadows. Keep few lights with shadows around, or give the shadow only to the strongest ones.

## Limits

It walks and stands. It does not hold objects, climb or crouch, and the mittens have no fingers.
