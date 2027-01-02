---
name: godot-voxel-forge
description: "Use when creating, checking or optimizing 3D props, machines, tools, characters or scenes in Godot 4 with code, in voxel, low poly or any style. Photographs each change in under a second with rulers and marked errors."
license: MIT
---

# Godot Voxel Forge

Two things that work together or apart:

- **The studio** (`studio/`): shows any 3D thing in Godot from four sides, with rulers, and says what is wrong and where. Any style.
- **The kit** (`project/voxel_forge/`): voxel machines, tools and people made with GDScript.

`<skill>` below is the folder that holds this file.

## Start the studio

If you have the tools `show`, `weigh` and `guide`, it is already connected. If not:

- **Without setting anything up:** `python3 <skill>/studio/studio.py show TARGET [PIECE] [STATE] --project GAME --out sheet.png`, and open the picture. Each call starts Godot, so it takes a few seconds.
- **As an MCP server** (recommended: it stays open and answers in about 0.1 s): offer the user to add `python3 <skill>/studio/studio.py --project GAME`. See [references/studio.md](references/studio.md).

Do not open your own Godot windows to take photos. On a Linux desktop, a virtual screen without its own settings folder can overwrite the user's monitor configuration; the studio already avoids that.

## By hand, and what has to be built

Some tools need a program in Rust, built once with `cargo build --release` in `native/NAME`. From the folder of the kit (GAME: the folder of your Godot project):

| Tool | Program in `native/` | Command line |
|---|---|---|
| `show` of a Godot piece | none | `python3 studio/studio.py show kit/pieces.gd lamp on --project GAME` |
| `show` of a piece in JSON | `forge` | `python3 studio/studio.py show examples/robot.json` |
| `show --view lighter` | `lighten` | `python3 studio/studio.py show kit/pieces.gd lamp on --view lighter --project GAME` |
| `view` | `forge` (not for a `.glb`) | `python3 studio/studio.py view examples/robot.json` |
| `export` | `forge` | `python3 studio/studio.py export examples/robot.json --to roblox` |
| `export --levels` | `forge` and `simplify` | `python3 studio/studio.py export examples/robot.json --levels 40 14` |
| `simplify` | `simplify`, or `uv` without it | `python3 studio/studio.py simplify kit/pieces.gd lamp on --boxes 40 --project GAME` |
| `voxelize` | `voxelize` | `python3 studio/studio.py voxelize models/bag.glb --cubes 24 --project GAME` |
| `blueprint` | none (`uv`) | `python3 studio/studio.py blueprint --reference sheet.png --views front=10,10,110,110 left=130,10,230,110 --project GAME` |
| `trace` | none | `python3 studio/studio.py trace sheet.png --project GAME` |
| `look` | none | `python3 studio/studio.py look sheet.png --project GAME` |
| `measure` | none | `python3 studio/studio.py measure marks.json --project GAME` |
| `camera` | none | `python3 studio/studio.py camera marks.json --project GAME` |
| `compare` | none | `python3 studio/studio.py compare kit/pieces.gd lamp on --reference sheet.png --view front --project GAME` |
| `critique` | none (`uv`); `forge` for JSON | `python3 studio/studio.py critique kit/pieces.gd lamp on --reference sheet.png --from -40 20 --project GAME` |
| `soft` | none (Blender) | `python3 studio/studio.py soft examples/gnome.py --save gnome.glb` |
| `weigh` | none | `python3 studio/studio.py weigh res://room.tscn --project GAME` |
| `guide` | none | `python3 studio/studio.py guide export` |

`export`, `simplify`, `voxelize` and `blueprint` (with `--save`) leave `NAME.made` next to what they write: with it they can write that file again, and without it they do not touch one that exists. `view` writes no marker: it only writes over a page that it made.

## The loop

For anything larger than one simple object, read [references/method.md](references/method.md) first: the brief, the order of the steps and how to look.

1. Decide the real measures, in metres, and what makes it recognizable. Write them in the brief of the piece. Ask only what you cannot infer.
2. Write **one function per piece** in a library: `const LIST := {"lamp": {"states": ["on", "off"], "tris": 3000, "floor": true}}` and `static func make(name, state) -> Node3D`. `tris` is its limit and `floor` says that it stands on the ground. `const BUDGET := "budget"` (or `mid`, `flagship`) in the library, or `{"budget": "budget"}` in `res://voxel_forge.json`, compares every piece with the triangle budget of the game: [light.md](references/light.md).
3. `show(target, piece)`. Read the text first: it gives file and line of each error, and every `FIX` has coordinates circled in the picture. `DECIDE` lists suspicions with measures: correct each one or know why it is right.
4. **Look at the picture.** OK means that nothing is broken, not that it looks right. Compare shape first, then colour, then light.
5. Change the largest difference, one at a time, and call `show` again. `view: "before"` puts both versions side by side.
6. When it is finished, `show` the library without `piece`: all together reveal which one does not match the style.
7. `weigh` the scene where they will live; with `cost: true` before making pieces lighter, to know if triangles are what limits.

Useful in `show`: `view: "parts"` labels each part and gives its size and what it touches, `view: "read"` shows outline, greys and how it looks from afar, `mode: "clay"` to judge shape without colour, `focus: "part"` or `[x, y, z, radius]` for a close-up, `light: "night"` for what gives light, `reference` to see an image next to it, and `times: [0, 0.2, 0.4]` for something that moves.

## What to make it with

| What | How |
|---|---|
| Anything, from a reference picture | Read [references/picture.md](references/picture.md) first: the way depends on the picture. 3/4: `measure`, build with its numbers, `compare`. Flat: `trace` and `compare` |
| Voxel machines, furniture, buildings | `forge.gd`. [references/pieces.md](references/pieces.md) |
| Voxel hand tools | `carve.gd` and `bake.gd`. Same guide |
| Voxel people | `figure.gd`. [references/characters.md](references/characters.md) |
| Characters that move, any hard style | `rig.gd`. [references/joints.md](references/joints.md) |
| Walks with character, actions, effects of a blow, blinking and expressions | `rig.gd`, `feel.gd`, `face.gd`. [references/motion.md](references/motion.md) |
| Animals and creatures, with any number of legs | `beast.gd`, `cubes.gd`. [references/animals.md](references/animals.md) |
| Characters with skin, cloth or a round face, in low poly or as a cartoon with a line of ink | `soft`, with Blender. [references/soft.md](references/soft.md) |
| Low poly things, smooth or imported models | [references/styles.md](references/styles.md) |
| A sheet with flat views (front, side, top) | `blueprint`, before reading anything by eye. [references/blueprint.md](references/blueprint.md) |
| Something that must look like a picture, once its shape is there | `critique`. [references/compare.md](references/compare.md) |
| A mesh that exists already, or a round shape made elsewhere, as cubes | `voxelize`. [references/voxelize.md](references/voxelize.md) |
| The piece goes to Roblox, Unity, Unreal, Blender or the web; or there is no Godot | `export`. [references/export.md](references/export.md) |
| Show the piece to the person, so that they turn it and play it | `view`. [references/export.md](references/export.md) |
| The light version of a cube piece: crowds, far away | `simplify`. [references/simplify.md](references/simplify.md) |
| A piece with too many triangles, or before using one many times | `show` with `view: "weight"`, then `view: "lighter"` (`smooth: 50, uv: 0.08`: the same piece with its faces joined, side by side), and [references/light.md](references/light.md): what to model and what to draw |
| A slow scene | [references/optimize.md](references/optimize.md) |

For the voxel kit, copy `<skill>/project/voxel_forge/` to `res://voxel_forge/` (the path matters) and add `voxel_forge/cache/` to `.gitignore`. Other styles do not need to copy anything.

Examples: `project/demo/pieces.gd` (machines), `people.gd` (people with extra gear), `robot.gd` (a skeleton with joints), `animals.gd` (six anatomies) and `lowpoly.gd` (another style).

In the game, build voxel pieces between `Forge.open_shelf()` and `Forge.close_shelf()`: unchanged pieces are read from disk.

## Rules

- **Copying a picture depends on the model that reads this.** In our tests a medium model made a faithful piece from a 3/4 picture, and a small one did not in 5 attempts. If after three corrections the outline stays under 85 %, or parts of your list are missing, stop: show the user both pictures, say what is different, and propose flat views or a more capable model. Never present it as faithful.
- Never say a piece is done without having looked at its last picture and without its OK.
- **One style per scene**, people included: same cube size or same level of detail, same wear, same palette.
- Give names to the nodes: the reports use them.
- Do not merge or simplify meshes by hand; the kit does it without changing the shape.
- Measure before and after any optimization, and undo what does not improve.
- Changes to a look the user already approved are the user's decision: show both versions.
