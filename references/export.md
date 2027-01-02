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

Write it in JSON: [native/forge/SPEC.md](../native/forge/SPEC.md), and start from [examples/robot.json](../examples/robot.json). Then the same tools, with that file as `target`:

| | |
|---|---|
| `show` | Four sides, and each fault from near, with what covers it taken away. Also `view: "joints"`, `clip` and `only` |
| `critique` | The number against a picture, the same as with Godot. Numbers of one engine do not compare with those of the other |
| `view` | A page for the person |
| `export` | To the engine of the game |

It measures: faces that flicker, cubes that nothing holds, joints that open when they bend or turn around an empty place, and clips that sink into the ground. It does not measure: feet that slide, walks without weight, the budget of triangles, nor parts almost centred or almost equal. For those, export it and `show` the `.glb` with Godot.

What still needs Godot: `voxelize`, `compare`, `measure`, and reading the pieces written in GDScript.

## The viewer

```
python3 studio/view.py piece.json --picture sheet.jpg     # opens it; each time the file is saved, it changes there
view(target: "piece.json", reference: "sheet.jpg")        # one .html with everything inside
```

Drag turns, the wheel gets near, the right button moves. Touch a part to know its name and its size. Touch a fault, and it goes there and takes away what covers it. If the file has an error, it says so and keeps the version before.

It also opens any `.glb` with one material, made in Blender or elsewhere, with its skin, clips and expressions. There it measures no faults. A material with `extras: {"toon": [r, g, b]}` is shown as a drawing, in two tones: those numbers are what is left of the colour in the shade. A mesh with `extras: {"lit": true}` stays always lit, as a drawn face does.
