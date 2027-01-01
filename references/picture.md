# Making a piece from a reference picture

A model names what it sees in a picture very well, and measures it badly. So do not write proportions from memory of the picture: `trace` reads them, and `compare` says what is left to fix.

## 1. Choose or prepare the picture

- Best: one flat view (front or side), whole, with a plain background of another colour. A front and a side together fix the three measures.
- A 3/4 picture is good for recognizing the thing and for the final comparison (`view: "fit"`), not for reading measures: width and depth are mixed in it.
- If the picture is a photo with things behind, cut it out first or use `crop`.
- Get one **real** measure: a door is 2.0-2.1 m, a table 0.72-0.76, a seat 0.45, a worktop 0.90. Say that you assumed it.

## 2. Write what you see, before any number

Three lists. They become the brief (`parts`, `must`):

1. **Seen**: parts, from large to small, and which one holds which.
2. **Supposed**: what the picture hides (the back, the depth, the underside). Choose the simplest thing that would work in reality and say so to the user.
3. **What makes it that thing**: 2 or 3 features without which nobody would recognize it. They matter more than any percentage.

## 3. Read the numbers

`trace` with `reference` and `tall`. By hand: `python3 studio.py trace cart.png --tall 1.1 --out read.png`.

- **Look at the picture first**: the pink line must follow the figure. If it takes shadow, raise `limit`; if it eats the figure, lower it.
- The outline from the ground up gives the breaks of the shape: each line is a stretch of nearly constant width. A break is usually a joint between parts.
- The cyan grid is in metres: use it to place what is inside the outline (a drawer, a window), which the numbers do not say.
- Colours carry the light of the picture. Take the most lit tone of each material and compare it afterwards in the studio.

## Several angles

Do not compare them by eye, one by one. Solve them together with `camera`:

1. `look` at each picture, enlarged and with its grid of pixels, to read the corners.
2. Give the same name to the same corner in every picture where it is seen.
3. **Always mark edges in `axes`**: two for each of x, y and z. In our tests with invented cameras, marking edges gave no wrong camera in 48 cases; without edges, 6 of 48 were wrong.
4. In `known`, one real measure: two or three corners whose place you decide.
5. For a drawing seen flat, say `view`: `front`, `left`, `back`, `right` or `top`.
6. Read the answer. `NOT RELIABLE` means more edges are needed. `LOOK AGAIN` names the mark that disagrees. A large margin means that no picture shows that number: decide it and write it down as supposed.
7. `compare` with `references`: the model is seen through each of those cameras, with what is missing, what is left over and the colour of each part.

Pictures of the same thing made by an AI often do not agree with each other. Then the front one rules, and the others only tell what there is behind.

## 4. Build and compare

1. Large shapes with the numbers of `trace`. `compare` with the same view as the picture.
2. Fix the first difference of the list, the largest. Compare again. Stop at about 95 %: the rest is usually the reading.
3. If there is a 3/4 picture, `view: "fit"`. It finds the camera by itself. If two sides look the same, it warns you.
4. Then joints and details, with [method.md](method.md): **a good outline does not prove a good piece**. Depth, joints and what is inside the outline are not in the percentage.

Red: missing in yours. Blue: too much in yours.

## Limits

- It reads one figure on a quiet background. A crowded photo, glass or white on white will fail; the picture `WHAT WAS UNDERSTOOD` shows it.
- A flat view of a photo taken close has perspective: what is nearer looks larger.
- A picture made by an AI may contradict itself between views. If front and side do not agree, follow the front and tell the user.

When the large shapes are there, go on with [compare.md](compare.md).
If it has flat views, start with [blueprint.md](blueprint.md): it measures them for you.
