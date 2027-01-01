# Making a piece from a reference picture

| Your picture | The way |
|---|---|
| Flat views (front, side, top) | [blueprint.md](blueprint.md), and then from step 4 |
| One flat view | `trace`, build, `compare` with that view |
| **3/4, seen from rather far (most pictures of games and assets)** | List of parts, `measure`, build with its numbers, `compare`, and only then `critique` |
| A photo taken close, with strong perspective, or several angles of the same thing | The same, with `camera` instead of `measure` |

Do not jump to `critique`: with parts missing or out of place, its number hardly moves and does not say why. In a test, two agents of different capacity made the same tower from a 3/4 picture. The one that solved the camera first ended with a faithful tower; the one that only used `critique` forgot a beam that was in plain sight.

A model names what it sees in a picture very well, and measures it badly. So do not write proportions from memory of the picture: `trace` reads them, and `compare` says what is left to fix.

## 1. Choose or prepare the picture

- Best: one flat view (front or side), whole, with a plain background of another colour. A front and a side together fix the three measures.
- In a 3/4 picture width and depth are mixed: `trace` gives its colours and heights, roughly, and nothing else. The measures come from `camera`.
- If there are other things in the picture, leave them out: `crop` in `trace` (from 0 to 1), `zone` in `compare` and `critique` (pixels: left, top, right, bottom). Use the same `zone` always: numbers of different zones are not comparable.
- Get one **real** measure: a door is 2.0-2.1 m, a table 0.72-0.76, a seat 0.45, a worktop 0.90. Say that you assumed it.

## 2. Write what you see, before any number

Three lists. They become the brief (`parts`, `must`):

1. **Seen**: parts, from large to small, and which one holds which.
2. **Supposed**: what the picture hides (the back, the depth, the underside). Choose the simplest thing that would work in reality and say so to the user.
   Go over the list again with `look`, zone by zone: what is missing here will be missing in the piece.
3. **What makes it that thing**: 2 or 3 features without which nobody would recognize it. They matter more than any percentage.

## 3. Read the numbers

`trace` with `reference` and `tall`. By hand: `python3 studio.py trace cart.png --tall 1.1 --project GAME --out read.png`.

- **Look at the picture first**: the pink line must follow the figure. If it takes shadow, raise `limit`; if it eats the figure, lower it.
- The outline from the ground up gives the breaks of the shape: each line is a stretch of nearly constant width. A break is usually a joint between parts.
- The cyan grid is in metres: use it to place what is inside the outline (a drawer, a window), which the numbers do not say.
- Colours carry the light of the picture. Take the most lit tone of each material and compare it afterwards in the studio. The values it gives go as they are in `albedo_color`. Only colours stored in the vertices need `srgb_to_linear()` or `vertex_color_is_srgb`.

## A 3/4 picture: `measure`

You point at corners and say along which axis the edge between them runs. You never guess a coordinate: the tool finds from where it is seen and gives every corner in metres.

1. `look` at the picture, enlarged and by zones, to read the pixels. Each corner at the end of a beam, a wall or a roof.
2. Decide the front of the thing. **x** runs across its front, **y** goes up, **z** runs between its back and its front.
3. Call `measure`:

```json
{"reference": "cart.png", "from": [-40, 30], "tall": 1.4,
 "points": {"foot FL": [212, 480], "top FL": [212, 300], "foot FR": [388, 395], "top FR": [388, 216], "top BL": [96, 244], "lamp": [240, 90]},
 "edges": [["foot FL", "top FL", "y"], ["foot FR", "top FR", "y"], ["top FL", "top FR", "x"], ["foot FL", "foot FR", "x"], ["top BL", "top FL", "z"]],
 "ground": ["foot FL"], "mirror": [["top FL", "top FR"]], "middle": {"lamp": "xz"}}
```

- `from`: roughly. If you see its front on the right of the picture, about -45; on the left, about 45. `tall`: real height of the highest corner marked.
- `edges`: only between points that are on a line parallel to an axis. **The eave of a roof is; its slope, a brace or a ladder is not.** At least two along x and two along z, long ones.
- Every point must be joined, one way or another, to one on `ground`. A name without pixel is a hidden corner, and serves to join: if the posts do not touch the ground because there are wheels, `["post", "under", "y"]`, `["wheel bottom", "under", "x"]` and `"ground": ["under", "wheel bottom"]`.
- `mirror`: a pair at the same distance from the middle. It puts x = 0 in the middle.

4. Read the answer. `LOOK AGAIN` names the edge or the corner that is wrong, and where it should be. Correct and call again with only what changes. Look at the picture that comes back: the three lines must follow the thing.
5. Measure **everything large** before building: each part of your list needs its corners. Beams, bridges, roofs, wheels. Copy those numbers to your code, each one with its name.
6. What the picture hides is the same on the other side, unless something says otherwise.

By hand: `python3 studio.py measure marks.json --project GAME --out measured.png`

## Perspective, or several angles: `camera`

For photos taken close, and for several pictures of the same thing. Solve them together:

1. `look` at each picture, enlarged and with its grid of pixels, to read the corners.
2. Give the same name to the same corner in every picture where it is seen.
3. **Always mark edges in `axes`**: two for each of x, y and z. In our tests with invented cameras, marking edges gave no wrong camera in 48 cases; without edges, 6 of 48 were wrong.
   The floor is a gift: the borders of the plate, tiles or planks under the thing are the longest edges in the picture, and they are almost always parallel to its front and its side. Mark them first.
   Check the answer with what nobody imposed: feet of both sides at the same depth and at the same distance from the middle. If they come out equal, the camera is right.
4. In `known`, **only two or three** corners whose place you decide, in the coordinates of your model. Do not invent the place of the others: each one is taken as the truth and bends the camera. Mark them without `known`, and the answer tells you where they are: those are the measures to build with. If you mark the foot of a post, give the x, y and z where that post is in your code: with another origin, everything looks out of place and nothing warns you.
   With a single picture, `mirror` gives the depth: pairs of corners that are the same on both sides. For that, x = 0 must be the middle of your model. It works for everything that is seen twice: both corners of a ribbon, both tips of the antlers. If you do not know which tip goes with which, try the combinations: the right one fits within 2 or 3 pixels, and the others do not. Without `mirror`, a corner comes out as `?` unless you know one of its coordinates: a foot has y = 0, `[null, 0, null]`.
5. For a drawing seen flat, say `view`: `front`, `left`, `back`, `right` or `top`.
6. **Look at the picture that it returns**: the pink marks must fall on the corners, and the coloured lines must follow the thing. Read the answer. `THE CAMERA IS WRONG`: nothing else counts until it is right, and `compare` refuses it. An edge in `axes` must be really parallel to the axis: the eave of a roof is, its slope is not. `NOT RELIABLE` means more edges are needed. `LOOK AGAIN` names the mark that disagrees. A large margin means that no picture shows that number: decide it and write it down as supposed.
7. `compare` with `references`: the model is seen through each of those cameras, with what is missing, what is left over and the colour of each part.

By hand, `camera` reads a file: `python3 studio.py camera marks.json --project GAME --out cameras.png`

```json
{"pictures": [{"reference": "cart.png",
   "points": {"wheel front L": [212, 480], "wheel front R": [388, 455], "handle": [90, 210], "box top L": [240, 300], "box top R": [410, 282], "foot": [300, 498]},
   "axes": {"x": [[388, 455, 212, 480], [410, 282, 240, 300]], "y": [[240, 402, 240, 300], [410, 380, 410, 282]], "z": [[90, 260, 212, 300], [130, 420, 250, 470]]}}],
 "known": {"foot": [0, 0, 0.4], "box top L": [0.3, 0.8, 0.4], "handle": [0, null, null]},
 "mirror": [["wheel front L", "wheel front R"], ["box top L", "box top R"]]}
```

Marks are remembered: send only what changes, `null` to remove one, or `"fresh": true` to start again. Each edge goes from its smaller to its larger coordinate: x grows to the left of the thing (if you look at its front, the right of the picture), y up, z to its front.

Pictures of the same thing made by an AI often do not agree with each other. Then the front one rules, and the others only tell what there is behind.

## 4. Build and compare

1. Large shapes with the numbers of `trace`. `compare` with the same view as the picture.
2. Fix the first difference of the list, the largest. Compare again. Stop at about 95 %: the rest is usually the reading.
3. If there is a 3/4 picture, `view: "fit"`. It finds the camera by itself. If two sides look the same, it warns you.
4. Then joints and details, with [method.md](method.md): **a good outline does not prove a good piece**. Depth, joints and what is inside the outline are not in the percentage.

Red: missing in yours. Blue: too much in yours.

## Limits

- In our tests, small models read corners 20 or 30 pixels away from where they are, and then no tool can save the measures. If `measure` keeps saying `LOOK AGAIN` after two corrections, tell the user.
- It reads one figure on a quiet background. A crowded photo, glass or white on white will fail; the picture `WHAT WAS UNDERSTOOD` shows it.
- A flat view of a photo taken close has perspective: what is nearer looks larger.
- A picture made by an AI may contradict itself between views. If front and side do not agree, follow the front and tell the user.

When the large shapes are there, go on with [compare.md](compare.md).
If it has flat views, start with [blueprint.md](blueprint.md): it measures them for you.
