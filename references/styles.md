# Other styles

The studio does not care how a mesh was made. `project/demo/lowpoly.gd` is a complete example without the voxel kit.

## One character in three styles

![The same miner in cubes, low poly and cartoon](../docs/styles.jpg)

The three came from model sheets with flat views. Choose by what the sheet shows, not by what is easier:

| The sheet shows | Make it with | Mind |
|---|---|---|
| Cubes, stains, rust | `cubes.gd`, `rig.gd`, `worn.gdshader` | The size of the cube. Hidden balls in knees and elbows cost more than the legs: `split` leaves an axle |
| Flat faces, one tone each | A skinned mesh, in Blender or `SurfaceTool` | A tone of 4 to 9 % between faces. More looks like camouflage |
| A line of ink, flat colour | A skinned mesh, smooth, with its line and its paint | The line doubles the triangles |

The last two are outside the kit: export `.glb`, then `show`, `critique` and `view`.

**A cartoon**

- The line: a copy of the mesh, 2 to 5 mm larger and with its faces turned around, in a material that hides back faces (`cull_back`). Leave out the tiny parts. `show` says that its faces are turned around: here it is on purpose.
- Two tones: in `light()`, a step instead of a ramp, and no ambient light. The face always lit, with its shade painted.
- Folds, dirt and the lines where two parts touch go in the texture, not in the mesh.
- Take the colours from the sheet by measuring: by eye they come out too bright.

**Before showing any character with a face**

- Photograph the head every 30 degrees, and from above at 15, 30 and 45, with and without hat. A head can be right from four sides and broken between them. If it looks sunken from above, it lacks cheekbones and cheeks.
- Measure where the face looks in each clip. Those of a library can come with the head low: ours looked down 13 degrees standing and up to 41 in the jump. Correct the middle of the neck and the back, and keep the movement.

## Low poly

- Flat faces: `SurfaceTool` with `set_smooth_group(-1)` before adding corners, and `generate_normals()` after.
- Corners go **clockwise** seen from outside. If a part looks hollow, its order is reversed; `show` says so.
- One colour per material or per face, without textures. Few sides: 5 to 9 for a trunk, 8 to 12 for a column.
- `BoxMesh`, `PrismMesh`, `CylinderMesh` with few `radial_segments` and `SphereMesh` solve most pieces. Vary sizes and angles a little, always from a fixed seed.

### Faces

A low poly nose with one light per plane leaves creases in the shape of a star, and the character looks old. Keep the shape, so that the nose shows in profile, and change only its light: in the triangles of the face that look ahead, give each corner a normal taken from its **place** and not from its plane.

```gdscript
t.set_normal(Vector3(p.x * k, 0, 1).normalized())      # p.x from the middle of the face; k so that p.x * k is about .45 at the cheek
```

Corners in the same place then share their light, and no crease can show. Leave the sides of the head, the hair and the body with flat faces. Check it from the front, in 3/4 and in profile, and with a light from one side, which is the one that shows creases.

### Large pieces with texture: a trim sheet

One texture divided in horizontal strips (brick, wood, metal edge), shared by many pieces. Each face lies on the strip it needs and repeats along it, so a wall of ten metres is as sharp as a small one, and all share one material.

- For buildings, walls, doors and furniture. Not worth it in characters, nor in cubes, which are coloured by corner or by shader.
- Decide the strips and the pixels per metre first. Every piece keeps that number; `show` warns when one does not.
- Hide the repetition with something over it (pipes, plants, decals), or with dirt by vertex colour. That needs vertices: divide a flat wall in 6 to 8 parts.
- Props that are looked at closely can have their own texture.

Seen in [How AAA Studios Texture Huge Worlds, Class Creatives](https://youtu.be/Jn9Zl5SO4EU). There is no example in this kit yet.

## Smooth and mechanical

- Godot's `CSGBox3D`, `CSGCylinder3D` and `CSGPolygon3D` cut and join solids. Good for trying; bake to a mesh before using many.
- For rounded edges, real threads or printable parts, a solid modeller such as Sculta or Blender gives a cleaner result. Export `.glb` and look at it with `show`.

## Imported models

1. `show` the `.glb` and compare its size with the ruler: models often come in centimetres or lying down.
2. `mode: "wire"` tells if it carries more triangles than its size on screen deserves.
3. Fix scale and rotation when importing, not in each scene.

## In any style

- **Silhouette first.** `mode: "clay"` and the front view must be recognizable without colour.
- **Real measures.** Door 2.0 m, table .75, chair seat .45, step .18, adult 1.7. Voxel people of this kit are 1.35.
- **Same family.** Keep edge width, saturation and level of detail across the whole library.
- **One grain.** One size of cube for everything, and half of it for small details. `show` measures it, also in joined, scaled and skinned meshes, and says `uneven detail` when a part or a piece of the set has another one. With textures it compares pixels per metre. If it is on purpose, put `"mixed": true` in the facts of the piece.
- **A cause for every detail.** How it opens, what holds it, where its cable goes.
- Work from a reference: `reference` puts the image next to your piece.

## Worn cubes: cloth, leather, rust and dirt

A sheet with stains and a tone for each cube tempts to paint cube by cube. Do not: each spot of colour breaks the faces, and the triangles multiply. `worn.gdshader` draws them.

```gdscript
var c := Cubes.new(.017).fine()
c.wear = {CLOTH: [4, 1, false], LEATHER: [1, 2, true], SKIN: [0, 0, false]}      # colour: [stains 0..7, tone between cubes 0..3, rust or only dirt]
material.shader = preload("res://voxel_forge/worn.gdshader")
```

- Give `wear` before `mesh()`. Every colour of the piece by its name: what is not in the list stays clean.
- Skin and lamps clean, or they look ill. Cloth 3 or 4, leather 1 or 2, rubber only tone.
- It also darkens the corners where another cube rises (`corner`). Without it, a character of one colour looks flat.
- Parts that lie over others (goggles, straps, scarf) go a quarter of a cube aside: no two faces share a plane, and nothing flickers.
- In your scene, `directional_shadow_max_distance` of 100 m leaves small steps without shadow. For a close view, 6 to 12 m.
