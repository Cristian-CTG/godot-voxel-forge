# simplify

`simplify ask.json` turns the cells of a piece into a few boxes and one drawing. Same work and same result as `studio/simplify.py`: when one changes, change the other. `test_simplify_in_rust` compares them.

## It reads

- `parts`: list of `{"name", "size", "grain", "cells"}`. `size`: metres of a cell. `grain` below 1: cells of half a cube. Each cell: `[x, y, z, 0, +x, -x, +y, -y, +z, -z]`, the last six its colour on each side, `0xRRGGBB`, plus `1 << 24` if it gives light.
- `boxes`: how many at most. Without it, the fewest that keep the outline. `keep`: parts that deserve more. `strict`: how much empty space counts against a box (6).
- `picture` and `save`: where to write.

## It writes

- `picture`: PNG in RGBA. Alpha 255 gives light; 128 does not.
- `save`: `{"parts": [{"name", "fine", "faces": [{"at", "n", "u", "d", "edges", "cell", "turn", "uv"}]}]}`, in the order of `parts`.
- Standard output: `{"boxes", "triangles", "vertices", "drawing", "table", "outline", "each"}`.
- If something is wrong: one line in the standard error, and it ends with 1.
