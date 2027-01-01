# From any mesh to cubes

`voxelize` turns a `.glb`, `.gltf`, `.obj`, a scene or a piece into cubes with its colours. It is the way in for what Blender, Tripo or any image-to-3D model makes.

```
voxelize(target: "backpack.glb", cubes: 24, colours: 6, mirror: true)
```

It needs `native/voxelize` built once: `cargo build --release` there.

## When

- **Yes:** round shapes that are hard to say in boxes (hair, a backpack, an animal), or a model that exists already.
- **No:** things of flat faces. Writing the boxes is cleaner.
- From flat pictures of real cubes, `blueprint`.

## It is a draft

It gives good proportions, and steps without intention. A shape that was curved becomes stairs; an artist would group them in plates.

1. Choose `cubes` by the size of the cubes of your scene, not by detail. A head needs 16 to 24.
2. Few `colours`. With many, the shading of the texture becomes dirt.
3. `mirror: true` if it should be equal. It copies its left side (+x).
4. Look at it next to the original. Small things (pupils, fingers, buckles) get lost under two cubes: write them by hand.
5. Group steps, straighten edges, and split it in parts for the joints (`part`, `split`).
6. `critique` against the picture, and `simplify` for the far version.

## If it goes wrong

| It says or shows | What it is |
|---|---|
| Many cubes are only surface | The mesh is open, or thinner than a cube. Normal in leaves and capes |
| It looks sideways | `turn: 90` |
| It is a statue in a T | It takes the pose at rest |
| Other colours than the original | The material is a shader: only colours of the points, tint and base texture are read |

Use only meshes whose licence allows it.
