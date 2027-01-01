# Making a Godot scene lighter

Measure first. Most guesses about what is slow turn out wrong.

## Order

1. **Copy the project** and change `config/name` in the copy, or both will share `user://`.
2. **Loading:** time `add_child()` of the main scene, then each step of `_ready()`.
3. **Weight:** `heavy_check.gd` on the scene.
4. **GPU:** `RenderingServer.viewport_set_measure_render_time(viewport, true)` and `viewport_get_measured_render_time_gpu(viewport)`, with `--disable-vsync --max-fps 0` and the card warmed up.
5. **What limits:** halve `scaling_3d_scale`. If the time drops a lot, pixels are the limit, and removing triangles will not help.

## What usually pays

- **Awake shadows.** A part that never stops moving and casts a shadow makes every light in range redraw everything around it, each frame, even behind a wall. In the game this kit comes from, seven small parts, most of them gauge needles, cost 17 % of the frame in one room. Turn off `cast_shadow` on them.
- **Meshes made on every start.** Store them: the shelf does it for the forge, and `Bake.cached` for carved objects.
- **Loops that ask too much.** A thin shape inside a big box: pass `only` to `blob`.
- **Pixels.** Lower render scale with FSR. Raise `fsr_sharpness` to about 1.2 (higher is softer), because the default over-sharpens voxel patterns.

- **Crowds of cube characters.** `simplify` left 200 walking tortoises in an eighth of the GPU time. See [simplify.md](simplify.md).

## What rarely pays

- Automatic LOD and splitting big walls gained almost nothing in that same game. Measure before adopting them.
- Joining faces whose light is only similar: little gain, and the light changes.

## Prove it

- Alternate the versions: A, B, A, B. Claim only what repeats.
- Compare photos of both. For the shape, compare area and bounds per mesh.
- Run the project's own checks before and after, and separate the failures that already existed.
