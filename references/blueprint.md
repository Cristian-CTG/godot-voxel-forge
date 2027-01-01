# From flat views to cubes

If the picture has flat views (front, side, top), do not read corners by eye: `blueprint` measures them.

```
blueprint(reference, views: {"front": [x0, y0, x1, y1], "left": [...], "top": [...]}, split: 2, save: "head.json")
```

It finds the size of the cube, matches the views to each other and keeps the body that fits all of them. It gives each view in letters, one per cube.

## The order

1. **Mark each view** with some background around, without letters. `left`: its head points to the left of the picture. `top`: head down; `top_head_up`, `top_head_left`, `top_head_right`: where its head points.
2. **Read the warnings first.** `NOT A CLEAN GRID`: the cubes are not equal, usual in pictures made by an AI. Count how many cubes wide the thing is and give `cube` = pixels / cubes. `disagree`: the views contradict each other, or one has the wrong name.
3. **Take numbers from it:** the width at each depth from above, the height at each depth from the side, where each sign starts.
4. **Group in plates.** Do not copy each half cube: the small jumps are noise of the drawing. Steps of a cube or more, as the eye sees them.
5. **Put by hand what no outline shows:** eye sockets, brows, mouth, nostrils. Use half cubes, `bevel` for the crown and `swell` for lips and collars.
6. **Check** with `critique`, with `flat: true` and the exact angle for the flat views. Then the 3/4 views, that were not used to build it: they are the real exam.

To use the body as it comes: `cubes.read("res://head.json")`. It is a good first draft, not a finished piece.

## How sure it is

36 random beasts, drawn with glow, noise and a grid behind:

| Cubes of the drawing | Right size | Body, against the best possible from three outlines |
|---|---|---|
| Equal | 12 of 12 | median 98 %, worst 94 % |
| 6 % uneven | 12 of 12 | median 97 %, worst 95 % |
| 15 % uneven | 10 of 12 | median 94 %, worst 66 % |

Three outlines already leave out about 2 % of the real body: the hollows. In a real sheet made by an AI the size was not found by itself, and it said so.
