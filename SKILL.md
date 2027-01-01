---
name: godot-voxel-forge
description: "Use when creating or optimizing voxel props, machines, tools or characters in Godot 4 with code. Builds worn industrial pieces in GDScript, checks them, photographs them and keeps them light."
license: MIT
---

# Godot Voxel Forge

Make voxel assets with code instead of a modelling program: real measures, worn materials, few triangles.

`<skill>` below is the folder that holds this file.

## When to use

- The user wants a prop, machine, hand tool or simple character in a voxel look, in Godot 4.8 or later with the Forward+ renderer.
- A Godot scene is slow or takes long to load, and the cause is unknown: see [references/optimize.md](references/optimize.md).

Not for smooth organic models, realistic humans or skinned animation.

## Set up a project once

1. Copy `<skill>/project/voxel_forge/` to `res://voxel_forge/`. The path matters: the scripts load each other from there.
2. Copy `<skill>/project/demo/pieces.gd` to a place of the user's project as the start of their own library, and replace the example pieces. Fix the path in its `Bake.cached` call.
3. Add `voxel_forge/cache/` and `shots/` to `.gitignore`.
4. Run `godot --headless --path . --import` once.

To see the example first: `godot --path <skill>/project`.

## Make a piece

1. **Decide the real measures** in metres before writing. Ask only if the user cares about something you cannot infer.
2. **Pick the maker:**

| Shape | Use |
|---|---|
| Machines, pipes, furniture, buildings | `forge.gd`: `box`, `rod`, `bend`, `wire`, `sheet`, `blob` |
| Hand tools and small curved objects | `carve.gd` with 6.25 mm voxels, then `bake.gd` |
| People | `figure.gd`: one more row in `PEOPLE` |

3. **Write one function per piece**, its row in `LIST` (states, triangle budget, `floor`) and its case in `make()`. Read [references/pieces.md](references/pieces.md) first: it has the functions, the materials and the mistakes to avoid.
4. **Check:** `godot --headless --path . -s voxel_forge/check.gd -- res://my_pieces.gd` must print `PIECES: OK`. It finds flickering faces, excess triangles and pieces that sink or float.
5. **Look at it:** `godot --path . --resolution 1200x900 -s voxel_forge/shoot.gd -- res://my_pieces.gd NAME` leaves photos in `shots/`. Open them. Numbers do not tell whether it looks right.
6. For a demanding piece, work from a reference: a photo or a concept image from the user or an image tool. Compare shape first, then colour, then light.
7. Fix the largest visible difference, one at a time, and repeat steps 4 and 5.

People: [references/characters.md](references/characters.md).

## Use pieces in a scene

```gdscript
Forge.open_shelf()          # unchanged pieces are read from disk
var g := Pieces.make("generator", "old")
add_child(g)
Forge.close_shelf()         # stores what was carved this time
```

Then run the weight check on the scene:

`godot --headless --path . --fixed-fps 60 -s voxel_forge/heavy_check.gd -- res://my_scene.tscn all` must print `WEIGHT: OK`.

## Rules

- One cube size for the whole scene, people included: 2.5 cm, half for details, a quarter only for hand tools. Same wear and palette for all.
- Never say a piece is done without its photos and `PIECES: OK`.
- Judge by the printed text, not by the exit code.
- Do not merge or simplify meshes by hand: the shelf and the baker already join what can be joined without changing the shape.
- Measure before and after any optimization, and undo what does not improve.
- Changes to a look the user already approved are the user's decision: show both versions.
- `shoot.gd` needs a display. On Linux, to avoid opening a window: `sh voxel_forge/shoot.sh res://my_pieces.gd NAME` (needs KWin), or `xvfb-run` if there is a Vulkan driver.
- **Never start `kwin_wayland --virtual` by yourself without its own `XDG_CONFIG_HOME`**: on a KDE desktop it can overwrite the resolution, frequency and position of the user's monitors. `shoot.sh` already avoids it.
