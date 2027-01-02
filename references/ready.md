# Is it ready for a game

> The levels are made by a plain collapse of edges. Seen on a character of 1,938 triangles: at half it is whole, with a face and hands less clear; at a quarter (482) a gap opened at the back of the waist and the hands became points. Look at every level before it is used, and use the lightest ones only far away.

For any finished `.glb`: what a class of device can take, and lighter levels (LODs). Only Python 3: no Godot, no Blender.

```
python3 studio/ready.py hero.glb --role hero --tier mid                        # the report
python3 studio/ready.py npc.glb --role npc --tier budget --engine roblox       # and what an engine asks
python3 studio/ready.py hero.glb --role hero --tier mid --lods --out lods/     # levels, down to the far range
python3 studio/ready.py hero.glb --role hero --tier mid --lods 2 --out lods/   # two levels
```

Each line starts with `OK`, `FIX` (with what to do) or `NOTE` (to know, nothing to repair). `--max N` puts your own triangle limit. From Python: `ready.check(file, role, tier, engine)` gives `(lines, how many FIX)`, and `ready.lods(file, folder, n)` gives `(lines, files)`.

## The budgets

Triangles of one character, given by the owner of the kit:

| Role | Budget | Mid | Flagship |
|---|---|---|---|
| hero | 5,000-10,000 | 10,000-20,000 | 20,000-30,000 |
| secondary | 1,000-3,000 | 3,000-5,000 | 5,000-10,000 |
| npc | 300-500 | 500-1,000 | 1,000-2,000 |

Only the top of each range is a `FIX`: lighter is fine. A `prop` has no budget: use `--max`.

Also from the owner: on a mid-range Android at 60 fps, a skinned hero has 5,000 triangles at most (a `NOTE`, because it is under the table above); fewer than 100-150 draw calls a frame; each level about half of the one before, the far one 100-300 triangles; one shared atlas, 1024 at most for props and 2048 for a hero. `secondary` and `npc` are held to 1024, as props are.

## What is measured

| | How |
|---|---|
| Triangles, draw calls | Each primitive of each node is one draw call |
| Materials | `FIX` if two differ only in colour: they can share an atlas |
| Bones, weights | Most bones on one point (`FIX` over 4), points without weight, sums that are not 1 |
| Textures | Size of PNG, JPEG and KTX2. WebP is not read |
| Size, ground, origin | In the rest pose. It stands if its lowest point is within 1 cm (or 1 % of its height) of 0. A character under 0.1 m or over 10 m is a `FIX`: wrong unit |
| Clips | Name and length |

Not measured: shader cost, transparency, how the clips look, frames per second on a device.

## The levels

`native/simplify` (boxes from cube pieces) and `native/lighten` (joins flat voxel faces) keep no skin weights, and `export` with `levels` is only for cube pieces. So `ready.py` has its own: it closes edges one at a time, the one that changes the shape least first (quadric error).

- An edge is closed onto one of its ends. That point stays as it was: no place, weight or shape key is invented or mixed.
- Edges where the weights change go late, so joints keep bending. Open edges and colour lines keep their line.
- Large loose parts (an arm) never go away whole; small ones (a button) do. A face with shape keys goes later.
- Skeleton, clips, materials and pictures are the same. Each level has them all: in a game you can share them.

Time, on this kit's machine: 2,000 triangles to three levels 0.2-0.3 s; 10,000 1 s; 30,000 3 s.

**Look at each level** (`python3 studio/studio.py show file.glb --out x.png`). On characters of about 2,000 triangles, half and a quarter kept their shape; near 250 triangles the waist opened and limbs got thin and pointed. For a very far level, making it by hand is better.

## What each engine asks

Read on 2 January 2027. Only what an official page says.

| Engine | Fact | Page |
|---|---|---|
| glTF | +Y up, front +Z, metres | [glTF 2.0 specification, 3.4](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html) |
| Roblox | One mesh: 20,000 triangles at most. Avatar items have budgets of their own | [General specifications](https://create.roblox.com/docs/art/modeling/specifications) |
| Roblox | 4 bones at most on a point, none on the root; bones without turn or scale; root at 0, 0, 0; closed meshes | the same page |
| Roblox | Textures: one page says up to 4096, and another line says 1024 | [Texture specifications](https://create.roblox.com/docs/art/modeling/texture-specifications), [General](https://create.roblox.com/docs/art/modeling/specifications) |
| Roblox | `.gltf` and `.glb` are imported, each primitive as a MeshPart. Scale Unit starts in studs | [3D Importer](https://create.roblox.com/docs/art/modeling/3d-importer) |
| Unity | A Skinned Mesh Renderer caps bones per point: 1, 2, 4 or Auto (up to 32) | [Skinned Mesh Renderer](https://docs.unity3d.com/6000.0/Documentation/Manual/class-SkinnedMeshRenderer.html) |
| Unity | The package Unity glTFast brings glTF into Unity | [Unity glTFast](https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.8/manual/index.html) |
| Unreal | On mobile, 75 bones at most in a section. 4 or 8 bones on a point by default, by platform; 12 at most with unlimited influences | [Skeletal Mesh Rendering Paths](https://dev.epicgames.com/documentation/en-us/unreal-engine/skeletal-mesh-rendering-paths-in-unreal-engine) |
| Unreal | Left hand, Z up; lengths in cm | [Coordinate system](https://dev.epicgames.com/documentation/unreal-engine/coordinate-system-and-spaces-in-unreal-engine), [Units](https://dev.epicgames.com/documentation/en-us/unreal-engine/units-of-measurement-in-unreal-engine) |
| Godot | 4 or 8 bones on a point | [Mesh](https://docs.godotengine.org/en/stable/classes/class_mesh.html) |
| Godot | 1 unit is 1 m, Y up; the front of an asset is +Z | [Introduction to 3D](https://docs.godotengine.org/en/stable/tutorials/3d/introduction_to_3d.html), [Model export considerations](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/model_export_considerations.html) |

**Not confirmed, so not in the code:** a texture or triangle limit of Unity, Unreal or Godot for a mobile character; what Unreal does with axes and units when it imports a `.glb`; how many clips the Roblox importer takes from one `.glb`.

**Not tested:** no import in Unity, Unreal or Roblox Studio was tried. None of the three is on this machine.
