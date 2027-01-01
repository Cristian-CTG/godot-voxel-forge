# lighten: merge the faces of a voxel mesh

A small Rust command-line program, no dependencies outside the standard library. `cargo build --release` must give `target/release/lighten`.

    lighten IN.bin OUT.bin [--smooth DEGREES]

It reads a triangle list, joins neighbouring coplanar axis-aligned rectangles into larger ones when nothing visible changes, and writes the result in the same format. It prints one line to stdout: `quads IN -> OUT, passed P, MS ms`.

## Format (little-endian, both files)

- `u32` number of triangles `n`
- then `3 * n` vertices, each 14 `f32`: position xyz, normal xyz, colour rgba, uv xy, uv2 xy

## Rules

1. Triangles come in pairs: vertices `6k .. 6k+5` are one quad drawn as two triangles (four distinct corners, two of them repeated). If a pair is not a rectangle lying in a plane perpendicular to x, y or z (all positions equal on one axis within 1e-5, corners forming an axis-aligned rectangle in the other two), or if `n` is odd for the last triangle, **pass it through unchanged**.
2. A rectangle has: axis (0, 1, 2), the side it faces (sign of its geometric normal on that axis, from the winding of the first triangle), the plane coordinate, its 2D extent, one colour (all four corners equal within 1e-4, else pass through), one uv2 (same rule), one vertex normal (all corners equal within 1e-4; see --smooth), and an affine uv map: `uv = o + ju * a + jv * b`, where `(a, b)` are the two in-plane coordinates (pass through if the four corners do not fit an affine map within 1e-3).
3. Two rectangles may merge when they have the same axis, side, plane coordinate (within 1e-5), colour, uv2, vertex normal, the same `ju`, `jv` and `o` (within 1e-3, so the uv map of one continues exactly on the other), and they share a whole edge (same span on the other coordinate, within 1e-5, touching within 1e-5).
4. Merge greedily until nothing changes: inside each group, merge along one coordinate, then along the other, and repeat.
5. `--smooth D`: vertex normals may differ between rectangles that merge, as long as the angle between the normals of the two is at most D degrees. The merged rectangle then keeps, at each of its four corners, the normal of the source rectangle that owned that corner. Without the flag, D is 0.
6. Output each merged rectangle as two triangles with the same winding as its sources, uv from the affine map, uv2 and colour kept. Passed-through triangles are written unchanged, after the merged ones.
7. It must handle 5 million triangles in a few seconds: group with a HashMap keyed on quantised values, sort inside groups; no quadratic loops over a group.

## Tests (`cargo test`)

- a 3 x 2 grid of unit squares on the plane z = 0 with continuous uv becomes one rectangle with the right corners and uvs
- two squares with different colour do not merge
- two squares whose uv map does not continue do not merge
- squares facing opposite sides do not merge
- with `--smooth 20`, two squares whose normals differ by 10 degrees merge and keep each corner's normal; with 5 they do not
- a non-rectangular pair passes through unchanged
- an L shape of three squares gives two rectangles
