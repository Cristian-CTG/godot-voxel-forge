# To any engine, and without Godot

```
export(target: "miner.gd", piece: "miner", to: "roblox", levels: [385, 180, 95], keep: ["head", "hair"])
```

Or, without Godot installed: `python3 studio/forge.py piece.json out.glb --to roblox --levels 385 180 95`.

It needs `native/forge` built once (`cargo build --release` there), and `native/simplify` for `levels`.

## What goes and what does not

| Goes | Does not go |
|---|---|
| Shape, skeleton, clips, expressions (as shape keys) | The blinking by itself (`face.gd`): each engine has to move `blink` |
| Colour, stains, rust and shade of the corners, in one drawing | Glass that follows the eye, and the line of light on the edges: they are shaders of Godot |
| What gives light, as a second drawing | The change of level by distance: each file is a level, and each engine has its own way |

Only pieces made with `cubes.gd` or written in JSON. Those of `forge.gd` (metal, concrete) do not go yet.

## By engine

| | Tested | Know |
|---|---|---|
| Godot 4.8 | Yes: same poses as the original, 1 mm | It imports at 30 keys per second and loses fast blows: Import > Animation > FPS, 60 or more |
| Blender 5.3 | Yes | Bones, clips and shape keys arrive |
| Roblox | **Not yet** | Its guide asks for 20,000 triangles for each mesh, 4 bones for each corner and bones without turn. It is done so. Scale Unit: metres |
| Unity, Unreal | **Not yet** | The file passes the official validator of glTF |

Say which one you could not open. A valid file is not a tested one.

## A piece without Godot

Write it in JSON: [native/forge/SPEC.md](../native/forge/SPEC.md), and start from [examples/robot.json](../examples/robot.json). See it with `forge draw piece.json out.png`, also in a moment of a clip (`--clip walk --time 0.3`).

What still needs Godot: `show` with its checks (flicker, holes, joints), `compare`, `critique` and `voxelize`. To use them with a piece in JSON, export it and give them the `.glb`.
