---
name: voxel-forge
description: "Use when creating, checking or optimizing 3D props, machines, tools, characters or scenes in a Godot 4 project with code, in voxel, low poly or any style. `omg voxel-forge show` photographs each change from four sides with rulers and says what to fix and where."
license: MIT
---

# Voxel Forge

Two things that work together or apart:

- **The studio**: `omg voxel-forge show` and the commands below. It shows any 3D thing of the Godot project from four sides, with rulers, and says what is wrong and where. Any style.
- **The kit**: voxel machines, tools, people and animals made with GDScript. `omg voxel-forge kit` copies it to `res://voxel_forge/`. Other styles do not need it.

Run the commands in the folder of the Godot project. The first call opens Godot and takes a few seconds; after that each look takes about 0.1 s. Each answer ends with the path of its picture: **open it and look**. The person sees the same in the Voxel Forge panel.

Do not open your own Godot windows to take photos: the studio draws off screen and never touches the desktop's settings.

## The loop

For anything larger than one simple object, read `omg voxel-forge guide method` first: the brief, the order of the steps and how to look.

1. Decide the real measures, in metres, and what makes it recognizable. Write them in the brief of the piece. Ask only what you cannot infer.
2. Write **one function per piece** in a library: `const LIST := {"lamp": {"states": ["on", "off"], "tris": 3000, "floor": true}}` and `static func make(name, state) -> Node3D`. `tris` is its limit and `floor` says that it stands on the ground.
3. `omg voxel-forge show <library.gd> <piece> [state]`. Read the text first: it gives file and line of each error, and every `FIX` has coordinates circled in the picture. `DECIDE` lists suspicions with measures: correct each one or know why it is right.
4. **Look at the picture.** OK means that nothing is broken, not that it looks right. Compare shape first, then colour, then light.
5. Change the largest difference, one at a time, and `show` again. `--view before` puts both versions side by side.
6. When it is finished, `show` the library without a piece: all together reveal which one does not match the style.
7. `omg voxel-forge weigh <scene.tscn>` on the scene where they will live.

`show` also takes a script that extends Node3D, a scene (.tscn) or a model (.glb, .gltf). Useful: `--view parts` labels each part and gives its size and what it touches, `--view read` shows outline, greys and how it looks from afar, `--mode clay` to judge shape without colour, `--focus <part>` for a close-up, `--light night` for what gives light, `--reference <picture>` to see an image next to it, and `--times 0 --times 0.2 --times 0.4` for something that moves. What takes several values is repeated like that, or goes in a JSON file with `--input ask.json`. `omg voxel-forge show --help` lists everything.

## What to make it with

| What | How |
|---|---|
| Anything, from a reference picture | `guide picture` first: the way depends on the picture. 3/4: `measure`, build with its numbers, `compare`. Flat: `trace` and `compare` |
| Voxel machines, furniture, buildings | `forge.gd`. `guide pieces` |
| Voxel hand tools | `carve.gd` and `bake.gd`. Same guide |
| Voxel people | `figure.gd`. `guide characters` |
| Characters that move, any hard style | `rig.gd`. `guide joints` |
| Walks with character, actions, effects of a blow, blinking and expressions | `rig.gd`, `feel.gd`, `face.gd`. `guide motion` |
| Animals and creatures, with any number of legs | `beast.gd`, `cubes.gd`. `guide animals` |
| Characters with skin, cloth or a round face, in low poly or as a cartoon with a line of ink | `soft`, with Blender. `guide soft` first |
| Low poly things, smooth or imported models | `guide styles` |
| A sheet with flat views (front, side, top) | `blueprint`, before reading anything by eye. `guide blueprint` |
| Something that must look like a picture, once its shape is there | `critique`. `guide compare` |
| A mesh that exists already, or a round shape made elsewhere, as cubes | `voxelize`. `guide voxelize` |
| The piece goes to Roblox, Unity, Unreal, Blender or the web; or there is no Godot | `export`. `guide export` |
| Show the piece to the person, so that they turn it and play it | `view`. `guide export` |
| The light version of a cube piece: crowds, far away | `simplify`. `guide simplify` |
| A piece with too many triangles, or any piece before it is used many times | `show` with `view: "weight"`, then `view: "lighter"` (`smooth: 50, uv: 0.08`: the same piece with its faces joined, side by side), and `guide light`: what to model and what to draw |
| A slow scene, or before making pieces lighter | `weigh --cost` (where the time of the graphics card goes: pixels or shapes), and `guide optimize` |

Each `guide <topic>` is `omg voxel-forge guide <topic>`. `measure` and `camera` take their marks as JSON: `omg voxel-forge measure --input marks.json`.

In the game, build voxel pieces between `Forge.open_shelf()` and `Forge.close_shelf()`: unchanged pieces are read from disk.

## Rules

- **Copying a picture depends on the model that reads this.** If after three corrections the outline stays under 85 %, or parts of your list are missing, stop: show the user both pictures, say what is different, and propose flat views or a more capable model. Never present it as faithful.
- Never say a piece is done without having looked at its last picture and without its OK.
- **One style per scene**, people included: same cube size or same level of detail, same wear, same palette.
- Give names to the nodes: the reports use them.
- Do not merge or simplify meshes by hand; the kit does it without changing the shape.
- Measure before and after any optimization, and undo what does not improve.
- Changes to a look the user already approved are the user's decision: show both versions.
