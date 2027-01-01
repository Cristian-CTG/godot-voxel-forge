# From many cubes to a few boxes

The light version of a piece made with `cubes.gd`, as Minecraft models do it: a few boxes give the shape, and a small drawing gives the detail. For crowds, for what is seen from afar and for weak machines.

```
simplify(target: "turtle.gd", piece: "turtle", state: "stand", boxes: 90, keep: ["head", "hand"])
```

The work is done by `native/simplify`, in Rust, if it is built (`cargo build --release` there, once): about ten times faster than the program in Python, which needs `uv` and gives the same result.

It saves a scene (`.scn`) with the same skeleton and animations, in one mesh. It needs no code: `load("res://turtle_simple.scn").instantiate()`. The original does not change.

## The order

1. **Finish the original first.** Simplifying an unfinished piece is doing the work twice.
2. Give the **state with its parts loose**, not joined in one mesh.
3. Call it without `boxes`. It looks for the fewest that keep 95 % of the outline, and says what other numbers would give.
4. **Look at both, next to each other**, at the size at which it will be seen. The number does not see eyes, claws or curves.
5. If a part lost its character, `keep: ["horns"]`, or more boxes. Fewer than two or three for each part breaks horns and hands.
6. `show` the scene with each `clip` and with `view: "joints"`. Large boxes can touch the ground a little when it lies down.
7. Show both to the user: it is a change of look.

## What it does

- Takes the box that explains most of the shape, removes it, and repeats. Empty space inside the box counts against it, the more the farther from the shape.
- Thin things that stick out (claws, horns, ears) count more: they make the outline.
- Both halves of a body, and the limbs of both sides, stay equal.
- Colours, signs and lights of `paint` go to the drawing.
- Turned boxes were tried: no better outline in cube pieces, and twice the time. They are not in it.

## Two examples, measured

| Piece | Triangles | Outline kept | 200 walking, GPU time |
|---|---|---|---|
| Large tortoise, 20 parts | 14378 | | 8.6 ms |
| The same, 180 boxes | 2390 | 99 % | 1.1 ms |
| Small tortoise, 19 parts | 4754 | | 2.8 ms |
| The same, 90 boxes | 1040 | 100 % | 0.6 ms |

In an RTX 4050 Laptop, at 1200 x 900, with one light with shadows. With a single character on the screen there is nothing to gain.

To change from one to the other with distance, `visibility_range_end` in the mesh of the original and `visibility_range_begin` in the simple one.

## Limits

- Only for `cubes.gd`. Pieces of `forge.gd`, `figure.gd` or imported models: not yet.
- Round shapes become square. If the piece lives from its curves, use more boxes or leave it as it is.

## Where the ideas come from

- [Minecraft style guide, Blockbench](https://blockbench.net/wiki/guides/minecraft-style-guide): as few elements as possible while it is still recognized, and detail in the texture.
- [Cuboid extraction](https://eisenwave.github.io/voxel-compression-docs/cuboid_extraction.html): the largest box first, then the next.
