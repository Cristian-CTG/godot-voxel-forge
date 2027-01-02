# Joints: characters that bend well

Decide the joints before the shape. A joint added at the end shows a hole or goes through the clothes.

## 1. First: what must it do?

Write the poses it needs (walk, wave, crouch, hold something) and mark what it will never do. Each joint you leave out is work and faults you save.

| Style | Joints | How each limb is made |
|---|---|---|
| Very small or 2 heads tall | Neck, shoulders, hips | One block per limb. No elbows or knees |
| Voxel or toy, 3 to 4 heads | Those, plus elbow, wrist, knee, ankle | Rigid parts: `rig.gd` |
| Boxes and low poly, hard faces | The same | Rigid parts: `rig.gd` |
| Smooth low poly or realistic | The same, plus clavicle and twist in the forearm | One skin with weights shared between bones: made with [`soft`](soft.md) |

Do not mix: a cube that stretches at the elbow stops being a cube.

## 2. Hide the joint: four ways

| Way | Use it in | How |
|---|---|---|
| Disc | Elbow, knee | Both parts end in a disc with the same centre: the joint. One narrower and of smaller radius, so faces never share a plane |
| Inside | Shoulder, hip | The limb goes deep into the body |
| Cuff | Wrist, ankle | The sleeve or the boot is wider and the limb turns inside |
| Post | Neck | A post on the chest goes up into the head |

`Rig.disc(z, y, radius)` gives the outline of the disc.

With `cubes.gd`, `split(mine, joint, radius)` leaves a hidden ball in each half. In small cubes a ball is expensive: it was 85 % of the triangles of a leg, and nobody saw it. For an elbow or a knee, which turn around one axis, give that axis: `split(mine, joint, radius, 0)`. It leaves an axle in large steps, closes as well, and took a whole character from 15,646 to 10,364 triangles. When a plain limb costs more than a detailed head, look inside it first.

## 3. Where the joint goes

- In the middle of the volume, not on its edge. In a rigid part this is what keeps it closed.
- Under what covers it: neck in the collar, hip under the hem, ankle in the boot.
- Left and right: the same numbers with x changed of sign, unless the picture shows another thing.
- With short legs, measure the joints on the legs, never as a share of the height: the head spoils the sum.

## 4. What belongs to each bone

- A part follows one bone, whole. What crosses two joints is split in two.
- Hair, hat and beard go with the head. Collar, hood and tag go with the chest.
- A long coat goes with the chest and must be wide enough for the thigh, or be split.

## 5. How far

People reach about 150 degrees at the elbow and 135 at the knee. Rigid parts do not: stay under 90 to 110. The studio tests elbow and knee at 95. For less, put `"bend": {"LowerArm": 70}` in the facts of the piece.

## 6. Build it

```gdscript
const Rig := preload("res://voxel_forge/rig.gd")
var r := Rig.new({"Hips": ["", Vector3(0, .34, 0)], "Spine": ["Hips", Vector3(0, .38, 0)]})      # bone: [parent, joint in metres]
r.add("Spine", mesh, "body")      # drawn where it goes with the character standing
r.speed = .45                     # metres per second of its walk
return r.build(material, state == "game")      # true: one single mesh, for the game
```

- Bone names are those of `SkeletonProfileHumanoid`: `LeftUpperArm`, `LeftLowerArm`, `LeftHand`, `LeftUpperLeg`, `LeftLowerLeg`, `LeftFoot`...
- It faces +z and its left is +x. Around x, negative brings an arm or a thigh forward and positive folds a knee.
- Arms open at rest, or fingers half closed: draw each limb straight down on its grid, and open it with `r.stand = {"LeftUpperArm": Vector3(0, 0, .4)}`. Every movement starts from there. Cubes drawn on a slope turn into a staircase.
- A knee pad or an elbow patch: give it its own bone, child of the thigh, and `r.follow = {"LeftKneePad": ["LeftLowerLeg", .5]}`. It turns half of what the knee does, and neither sinks nor comes off.
- What the hand holds is a bone or a part of the hand. A bone goes in the list after the one that holds it.
- It comes with `idle`, `walk`, `wave` and `crouch`, and on request `run`, `jump`, `punch`, `hurt` and walks with character: guide `motion`. The legs are solved so the foot stays on the ground.
- Whoever moves the node must use `speed`, or the feet slide.
- Full example: `demo/robot.gd`.

## 7. Check it

1. `show(..., view: "joints")` bends each joint and names the ones that open.
2. `show(..., clip: "walk")` shows six moments and says if it sinks. Repeat with each movement.
3. Look for what is not measured: a hand through the coat, a corner that sticks out, a hat inside the hood.

## Limits

- `view: "joints"` measures holes, not parts that go through each other.
- Animations from other files have not been tested.
- No cloth. Fingers and face are up to each character: bones with the names of the profile, and `Rig.face()` (guide `motion`).

## Sources

- Joint shapes and limits for blocks: [Voxel Characters, LihFolk Vault, CC BY 4.0](https://github.com/adamdoesroblox/adam-does-roblox-vault)
- Poses before joints, and clothes that block them: [FigCrafts](https://figcrafts.com/designing-articulated-action-figures-for-manufacturing/)
- Big heads and short legs: [Marrow](https://marrowrig.com/guides/rig-a-cartoon-or-chibi-character/)
- Why a shared skin gets thin when it twists: [DeepRaster](https://deepraster.com/articles/dual-quaternion-skinning-explained/)
- Reach of human joints: [goniometer.io](https://goniometer.io/range-of-motion)
