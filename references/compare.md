# Seeing how far a piece is from its picture

Looking at two pictures side by side is not enough. Language models miss small differences between two images, and a person gets used to their own work. These steps make the difference stand out.

## Which tool sees what

Tested on a voxel tortoise: an old version the user rejected, a new one the user preferred, and copies with planted faults. Seven panels of a sheet of details.

| What was tried | Did it prefer the better version? | What it is good for |
|---|---|---|
| Outline (`compare`) | No: it gave one point less to the better one | Large proportions, at the beginning |
| Pixel by pixel (SSIM) | No: 1 panel of 7 | Nothing here |
| Colour and light | Not alone | Wrong tones, material, lights of the scene |
| Small lights and spots of colour, one by one | Not alone | Eyes, runes and buckles that an average hides |
| What each patch shows (DINOv2) | Yes: 7 of 7 | Missing or wrong shapes |
| All together (`critique`, shape counts double) | Yes, but by little where only details change: see below | Deciding if a change helps |

Checked afterwards on two cases that were not used to choose the measures, with the same judge: a matte character (old version 77.8, the better one 82.2) and a head (70.0, then 74.8, better in its 6 views). It is still one judge and three pieces: a hint, not a law.

**Differences under 1 point decide nothing.** Look at the pairs. Planted faults on the matte character: without the orange of eyes and buckles, -1.6; blue coat, -0.6; without blush on the cheeks, -0.2, which is not seen in the number.

**Before trusting a change in the tool, try it on pieces of two styles.** With only a glowing piece it seemed fine, and on a matte one it lost the dark clothes and did not see that the eyes had no colour.

## The order

1. **Same framing first.** If the two pictures are not taken from the same place, every difference lies. `critique` finds it. You only say from which side: you recognise it better, and it measures better.
2. **One panel at a time.** Give each panel of a sheet with `zone`. Enlarged, more is seen than in the whole picture.
3. **Squint.** The pair in four greys shows if the large lights and shadows are in place. Before colour, and before detail.
4. **Edges of the reference over yours.** Where the green line does not fall on an edge of yours, the shape is wrong.
5. **Read the pairs, from 1 to 4.** Name what is different in each: shape, tone, light or detail. Then touch one thing.
6. **Call it again.** `CLOSER` or `FURTHER` is against your last version, in the same framing. Undo what moves away.
7. **Look with your eyes at the end.** A higher number with a worse face is a worse piece. The user decides.

```
critique(target, piece, state, reference, zone: [745, 159, 1318, 762], from: [-40, 22], focus: "head")      # the first time
critique(target, piece, state, reference, zone: [745, 159, 1318, 762])                                      # after each change
```

`from` is the turn and the height in degrees. Turn: 0 front; 90 its left side, and its head points to the left of the picture; -90 its right side; 180 its back.

## Flat views and parts

- If you know that the view is flat, say it: `flat: true` and its exact angle (`[0, 0]` front, `[90, 0]` left side, `[0, 90]` top). Left free, the camera turns a few degrees to hide the faults of the piece: in a front view it once found 21 degrees of height that were not there.
- If the picture shows only a head, give `only: ["head", "horns", "jaw", "neck"]`: the rest of the body is hidden.
- The grid, the frame and the letters are removed to find the camera, and kept to give the number: judging without them agreed less with the person.
- To judge several versions, all must be seen in the framing found with the last one.
- When the number stops moving, look at both pictures in large. It was there, and not in the number, where a flat snout was seen.

## Material and light

First correct the shape, then the glass, the light and the glow: a wrong shape pushes the colours to hide it. Check the result in a picture that you did not use to adjust.

## Limits

- It accepts a wrong side if you give it one. Below a likeness of .60 it warns; above it can also be wrong.
- It finds cameras without tilt and with little perspective. For a photo taken close, use `camera` with marks.
- It compares one pose. If the picture has another one, it will call it a difference of shape.
- The number is only valid between versions of the same piece in the same picture.
- Without a graphics card for it, about 2 minutes the first time and 30 seconds after. `VOXEL_FORGE_GPU=1` uses an NVIDIA card: faster, 1.4 GB to download.

## Sources

- Models and small differences: [Diving in Pairs](https://arxiv.org/abs/2612.33419), [BLINK](https://arxiv.org/abs/2404.12390). Enlarging: [What does a zoom actually add?](https://arxiv.org/abs/2611.26904)
- Align first; squint, edges and difference: [GridMyPic](https://gridmypic.com/learn/how-to/check-your-drawing-against-the-reference), [Drawing Accuracy Checker](https://artisttools.org/drawing-accuracy-checker/)
- Compare each version with the one before, and beware of a single angle: [21 tips on likeness](https://texturing.xyz/blogs/all/darren-pattenden-21-tips-on-capturing-a-human-likeness)
- Measures closer to human judgement: [DreamSim](https://dreamsim-nights.github.io/). Vision model used: [DINOv2](https://github.com/facebookresearch/dinov2), Apache 2.0
