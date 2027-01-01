# Other styles

The studio does not care how a mesh was made. `project/demo/lowpoly.gd` is a complete example without the voxel kit.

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
- **A cause for every detail.** How it opens, what holds it, where its cable goes.
- Work from a reference: `reference` puts the image next to your piece.
