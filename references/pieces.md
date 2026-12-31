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

Set before drawing: `f.s` is the voxel side, `f.mat` the shader (`metal`, `concrete`, `wood`, `tread`, `glass`, `holes`) and `f.at` a transform for what follows.

**Kinds:** `PAINT` painted metal that chips; `BARE` polished metal; `RUBBER` matte, for rubber, cloth, wood and concrete; `CLEAN` painted, without dirt.

**Rust** goes from 0 to 1: about .15 is cared for, .35 used, .60 abandoned. Start it where water stays: joints, feet, exhausts.

**Wood** follows the long side of each face, so make each plank its own box. With kind 1 it draws the holes of a tool board.

## Voxel size

| What | Side |
|---|---|
| Walls and floors | 5 cm |
| Machines | 2.5 cm |
| Bolts, cables, small parts | 1.25 cm |
| Hand tools | 4 to 7 mm |

A bar never gets thinner than two voxels: for a thin wire, lower `f.s` first.

## The workshop

`carve.gd` asks for the distance from a point to the skin of each part: negative is inside. It has `limb`, `slab`, `rod`, `tube` and `prof` ready. The last part added wins.

The `look` of a part: `c` colour, `old` rust, `kind`, `grain` for wood along y, and `use(p)`, from 0 to 1, for where hands polished it.

Give each `add` a tight box (`lo`, `hi`): every cube inside is asked. A box that cuts the shape leaves it cut.

Always pass carved objects through `Bake.cached`. The example hammer has 342 triangles instead of thousands.

## Mistakes to avoid

- **Flickering:** two faces on the same plane. Separate them by 2 mm or bury one well inside the other. `check.gd` gives the position.
- **Parts that float:** something round against something flat needs to go a little into it.
- **Everything equally dirty:** looks like camouflage. Dirt goes where there is a cause.
- **A piece without function:** think how it opens, what holds it and where its cable goes. Those details sell it more than triangles.
- **Bulbs that shade themselves:** turn off `cast_shadow` on the glass.
- **Lights very close to a cage** draw huge shadows. Turn off `cast_shadow` on the cage or move the light outwards.
- **Dark lines on round shapes:** each small step shades the next one. Set `shadow_normal_bias = 4` on the light.
- **Changing a shared material:** duplicate it first, or every piece changes.
