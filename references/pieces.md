# Making pieces

Metres, +y up. `project/demo/pieces.gd` has a full example of each case.

## The forge

| Function | Makes |
|---|---|
| `box(a, b, colour, rust, kind)` | Box between two corners |
| `cube(centre, size, ...)` | Same, from its centre |
| `rod(a, b, radius, colour, rust, kind, caps, rust_at_b)` | Round bar or pipe |
| `bend(corner, dir1, dir2, turn, radius, ...)` | Elbow |
| `wire(points, turn, radius, ...)` | Bar or cable through points, elbows included |
| `sheet(corner, u, v, colour, rust)` | Perforated sheet |
| `blob(lo, hi, inside, normal, ...)` | Any shape, voxel by voxel |
| `frame(point, along, wall)` | Works against a wall: x across, y outwards, z along |

Set before drawing: `f.part = "lid"` names what follows, so the reports can talk about it; `f.cut = Plane(Vector3.UP, .004)` trims whatever goes below that height; `f.s` is the voxel side, `f.mat` the shader (`metal`, `concrete`, `wood`, `tread`, `glass`, `holes`) and `f.at` a transform for what follows.

**Kinds:** `PAINT` painted metal that chips; `BARE` polished metal; `RUBBER` matte, for rubber, cloth, wood and concrete; `CLEAN` painted, without dirt.

**Rust** goes from 0 to 1: about .15 is cared for, .35 used, .60 abandoned. Start it where water stays: joints, feet, exhausts.

**Wood** follows the long side of each face, so make each plank its own box. With kind 1 it draws the holes of a tool board.

## Voxel size

Use one size for the whole scene, people included. Mixing sizes is what most breaks the style.

| What | Side |
|---|---|
| Everything: walls, machines, furniture, people | 2.5 cm |
| Details: bolts, cables, buttons, cages | 1.25 cm |
| Hand tools | 6.25 mm |

Another base size works too, if everything keeps it and details use half.

A bar never gets thinner than two voxels: for a thin wire, lower `f.s` first.

## The workshop

`carve.gd` asks for the distance from a point to the skin of each part: negative is inside. It has `limb`, `slab`, `rod`, `tube` and `prof` ready. The last part added wins.

The `look` of a part: `c` colour, `old` rust, `kind`, `grain` for wood along y, `chips` and `edge` for how much paint is lost and how light the edges are, and `use(p)`, from 0 to 1, for where hands polished it.

`cut` removes a shape, and also wants a **distance**, not true or false.

Give each `add` a tight box (`lo`, `hi`): every cube inside is asked. A box that cuts the shape leaves it cut.

Always pass carved objects through `Bake.cached(name, files, function)`. It carves again when the script that calls it changes; in `files` go the others it depends on. The example hammer has 254 triangles instead of thousands.

## Mistakes to avoid

- **Flickering:** two faces on the same plane. Leave 4 mm between them or bury one well inside the other: each box grows between 0.7 and 2.8 mm on its own, so 2 mm is not enough. `show` gives the position, circles it and names both shapes with their line of code.
- **Parts that float:** something round against something flat needs to go a little into it.
- **Everything equally dirty:** looks like camouflage. On `PAINT`, above .25 large bare patches appear; for something old but cared for, stay near .12 and lower `chips`. Dirt goes where there is a cause.
- **A piece without function:** think how it opens, what holds it and where its cable goes. Those details sell it more than triangles.
- **Bulbs that shade themselves:** turn off `cast_shadow` on the glass.
- **Lights very close to a cage** draw huge shadows. Turn off `cast_shadow` on the cage or move the light outwards.
- **Dark lines on round shapes:** each small step shades the next one. Set `shadow_normal_bias = 4` on the light.
- **Changing a shared material:** duplicate it first, or every piece changes.
