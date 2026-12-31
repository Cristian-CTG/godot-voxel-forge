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
