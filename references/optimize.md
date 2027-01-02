# Making a Godot scene lighter

Measure first. Most guesses about what is slow turn out wrong.

## Order

1. **Copy the project** and change `config/name` in the copy, or both will share `user://`.
2. **Loading:** time `add_child()` of the main scene, then each step of `_ready()`.
3. **Weight:** `weigh` on the scene (`heavy_check.gd`).
4. **Graphics card:** `weigh` with `cost: true`, alone on the card, from the worst place of the game (`eye`). It takes each thing away and measures again: half the resolution, no shading, no lights, no shadows, the widest lights with shadow, each effect of the environment. By hand it is `voxel_forge/cost_check.gd`.
5. **What limits:** it says so. If half the resolution takes most of the time, pixels are the limit, and removing triangles will not help. If the scene with nothing shaded costs almost the same, shapes are the limit: see [light.md](light.md).

```
weigh(scene: "res://map.tscn", cost: true, eye: [35, -8.7, -30.6, 46, -8.7, -33])
  from (35.0, -8.7, -30.6): 8.7 ms of graphics card at 1600x900, 829780 triangles in 205 draws
  half the resolution                       8.6 ->  3.0 ms  (-64 %)
  no shadows                                9.2 ->  6.9 ms  (-25 %)
  the 6 widest lights with shadow, off      9.0 ->  6.1 ms  (-33 %)
  Pixels are the limit: fewer triangles will change little here
```

## What usually pays

- **Awake shadows.** A part that never stops moving and casts a shadow makes every light in range redraw everything around it, each frame, even behind a wall. In the game this kit comes from, seven small parts, most of them gauge needles, cost 17 % of the frame in one room. Turn off `cast_shadow` on them.
- **Meshes made on every start.** Store them: the shelf does it for the forge, and `Bake.cached` for carved objects.
- **Loops that ask too much.** A thin shape inside a big box: pass `only` to `blob`.
- **Wide lights with shadow.** Every pixel pays for every light that reaches it. In a mine of that game, six lamps of 19 m were a third of the frame, and the rock, with a million triangles, nothing that could be measured. Shorter reach in the lower levels of quality (12 m: 15 % less), fewer lights over the same place.
- **Pixels.** Lower render scale with FSR. Raise `fsr_sharpness` to about 1.2 (higher is softer), because the default over-sharpens voxel patterns.

- **Crowds of cube characters.** `simplify` left 200 walking tortoises in an eighth of the GPU time. See [simplify.md](simplify.md).

## What rarely pays

- **Fewer triangles, when pixels are the limit.** In that game, lighter pieces drew 4 to 16 % fewer triangles and the time of the card did not move, on a card of the middle range. It can still pay on a weak one: measure there.
- Fading the shadows of far lights: nothing.
- Automatic LOD and splitting big walls gained almost nothing in that same game. Measure before adopting them.
- Joining faces whose light is only similar: little gain, and the light changes.

## Prove it

- Alternate the versions: A, B, A, B. Claim only what repeats.
- Compare photos of both. For the shape, compare area and bounds per mesh.
- Run the project's own checks before and after, and separate the failures that already existed.
