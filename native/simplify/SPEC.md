# simplify

`simplify ask.json` turns the cells of a piece into a few boxes and one drawing. Same work and same result as `studio/simplify.py`: when one changes, change the other. `test_simplify_in_rust` compares them.

## It reads

- `parts`: list of `{"name", "size", "grain", "cells"}`. `size`: metres of a cell. `grain` below 1: cells of half a cube. Each cell: `[x, y, z, 0, +x, -x, +y, -y, +z, -z]`, the last six its colour on each side, `0xRRGGBB`, plus `1 << 24` if it gives light.
- A part may have `move`: `[sx, sy, sz, x, y, z]`, its size and place in metres after it was made, if it did not turn. Its faces come already moved. `frame`: a number for those that turned the same way; faces are kept apart only inside one frame.
- `boxes`: how many at most. Without it, the fewest that keep the outline. `keep`: parts that deserve more. `strict`: how much empty space counts against a box (6).
- `picture` and `save`: where to write.

## It writes

- `picture`: PNG in RGBA. Alpha 255 gives light; 128 does not.
- `save`: `{"parts": [{"name", "fine", "faces": [{"at", "n", "u", "d", "edges", "cell", "turn", "uv"}]}]}`, in the order of `parts`.
- Standard output: `{"boxes", "triangles", "vertices", "drawing", "table", "outline", "each"}`.
- A part is refused before the search if its block of cells is over 3,000,000 places, or over 1.5e10 counting its places times the area of its front (6e10 for all the parts), or if one `size` is over 64 times another.
- If something is wrong: one line in the standard error, and it ends with 1.
