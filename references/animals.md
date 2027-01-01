# Animals: the same bones, other proportions

Almost every animal with legs has your joints. What changes is how long each bone is and what touches the ground. Name the joints first, and the direction of each bend comes by itself.

## 1. Which leg is it?

| It walks on | Animals | Joints from the body down | Names for `leg()` |
|---|---|---|---|
| The whole foot | Bear, tortoise, person | Hip, knee, ankle | 3 |
| Its toes | Dog, cat, bird | Hip, knee, hock, toe | 4 |
| Its nails | Horse, cow, deer | Hip, knee, hock (much higher), hoof | 4 |
| Legs out to the sides | Lizard, crocodile | Hip, knee, ankle, with the knee outwards | 3 |
| Six or eight legs | Insect, spider | Hip, knee, tip, with the knee up | 3 |
| No legs | Snake, fish | A chain of bones | `chain()` |

## 2. Which way does it bend?

- Hind leg: knee forward, hock back.
- Front leg: elbow back, wrist forward.
- **The knee that seems to bend backwards is the ankle.** The real knee of a dog, a horse or a bird is up, next to the belly.
- Build every leg already a little bent in its direction. `beast.gd` reads the direction from there, and refuses a straight leg.

## 3. What each body asks for

| Body | What to take care of |
|---|---|
| Tortoise | The shell is one rigid part with the trunk: no bending of the back. Shoulders and hips are inside it. Open a socket for each leg and for the neck. Neck and tail are chains |
| Dog, cat | Trunk in two parts or more. The tail is a chain with delay |
| Horse, deer | Stiff back. Long neck and head that nod |
| Bird | Thigh almost hidden in the body. The head goes back and forth |
| Lizard | The trunk curves to each side with the step: `bend`. The tail follows |
| Insect | Rigid body. All the movement is in the legs |
| Snake, fish | A wave that travels from head to tail, each bone a little later than the one before |

## 4. The order of the feet

`leg(names, phase)`: the moment of the cycle, 0 to 1, at which that foot lands.

| Gait | Hind left | Front left | Hind right | Front right | `duty` |
|---|---|---|---|---|---|
| Walk | 0 | .25 | .5 | .75 | .6 to .8 |
| Trot | 0 | .5 | .5 | 0 | about .5 |
| Pace | 0 | 0 | .5 | .5 | about .5 |
| Six legs | Front and back of one side with the middle one of the other: 0. The rest: .5 | | | | .5 to .6 |

`duty` is the share of the time that a foot is on the ground. The faster, the smaller.

## 5. Build it

```gdscript
const Beast := preload("res://voxel_forge/beast.gd")
var r := Beast.new(bones)                                            # as in rig.gd. The first bone is the body
r.leg(["LeftHindUpper", "LeftHindLower", "LeftHindHock", "LeftHindFoot"], 0.0)
r.chain(["Tail", "Tail2"], Vector3(0, 9, 0), .12)                    # degrees to each side, and delay
r.speed = .2                                                         # metres per second
return r.build(material, state == "game")
```

It brings `idle`, `walk` and `rest`, and `hide` if you fill `pull`. For voxels, `cubes.gd` makes each part: `bar` for limbs, horns and tails, `split` to cut a limb at a joint and leave it closed, `socket` to open room in a shell, and `paint` to draw on one side. `cubes.gdshader` marks the edges and lights the runes.

Six mannequins to start from: `demo/animals.gd` (dog, horse, bird, lizard, beetle, snake).

## 6. From a sheet with several views

1. Find the size of a cube in pixels, and check that front, side and top give the same width, height and length.
2. Cut each view apart and turn the one from above so that the head points down. Then `compare` each with its `view`.
3. Read the joints in the side view: where the leg changes direction.
4. Faces need smaller cubes than bodies: finish the large shape, call `fine()` once, and add eyes, brow, nose and lip with `span` and `carve`, in halves of a cube. Build only one side and mirror it.
5. If there is a sheet of details, photograph the model with the framing of each panel and put them side by side. Outlines alone do not see a wrong face.
6. Views often disagree by a cube or two. Do not chase the last points: choose which view rules.

## 7. Check it

- `show(..., view: "joints")` bends every joint of the animal and says which ones open.
- `show(..., clip: "walk")` from the side, and from above for lizards, insects and snakes.
- `show(..., clip: "walk")` says that it sinks: the foot is long or a block. Lower `tip`, which is how much it leans when it lifts.
- `show(..., clip: "hide")` and `"rest"`: elbows go into the ground if `sink` is too large.

## Limits

- No gallop or jump, no wings that fly and no shoulder blade that slides under the skin.
- The numbers of `duty`, speed and swing are chosen by eye on top of the rules above, not measured on animals.
- The snake moves in a wave but does not grip the ground: some sliding is normal.

## Sources

- Feet, toes and hooves: [Digitigrade, Wikipedia](https://en.wikipedia.org/wiki/Digitigrade) and [School of Motion](https://schoolofmotion.com/blog/how-to-rig-quadrupeds-animation)
- Order of the feet: [Furaha, quadrupeds](https://planetfuraha.nl/walking/quadrupeds.htm)
- Six legs, and feet that do not slide: [Swarm Front](https://swarmfront.io/devlog/bugs-that-walk)
- Shoulders and hips inside the ribs of a turtle: [Easy Anatomy Lab](https://easyanatomylab.com/turtle-skeleton)
- Travelling wave: [robocn](https://robocn.dev/docs/spine-kinematics)
