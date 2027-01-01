# voxelize

`voxelize mesh.bin out.json` fills a mesh with cubes. `studio.gd` (`_mesh_out`) writes the first file and `cubes.gd` (`read`) reads the second.

## It reads

Little endian, whole arrays. `u` is a 32-bit whole number, `f` a 32-bit float.

- `VXM1`, `f` cubes tall, `u` colours at most, `u` 1 if both halves are equal.
- `u` materials. Each one: `u` width, `u` height, `u` 1 if what is clear in the texture is not there, `3f` tint as the eye sees it, and the texture in RGBA (nothing if it has no size).
- `u` surfaces. Each one: `u` material, `u` points, `u` corners (0: in order), `u` has UV, `u` colours of the points (0 none, 1 as the eye sees them, 2 linear); then `3f` for each point, `2f` of UV, `4f` of colour, and `u` for each corner.

## It writes

`{"size": [x, y, z], "cube": metres, "colours": {"A": "#rrggbb"}, "paint": {}, "floors": ["row/row/..."]}`. Centred on x and z, standing on y. In the standard output, a summary. If something is wrong: one line in the standard error, and it ends with 1.

## How

- **Inside:** rays along the three axes count how many times each cell is enclosed. Two of the three have to agree, so a hole in the mesh does not spoil a whole row, and bodies that overlap do not empty each other.
- **Thin things** (a cape, a leaf), which have no inside: the cells whose middle is at half a cube or less.
- **Colour:** the one that covers most of the cell, not the average: between white and black there is no grey.
- **Palette:** in OKLab, each new colour starts at the one worst explained, so that a small eye keeps its own.
