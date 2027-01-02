# Motion: weight, character, impact and face

For characters on `rig.gd`. Joints first (guide `joints`); this is what they do with them.

## 1. Choose the kind

| Kind | Examples | What makes it believable |
|---|---|---|
| Loop | `idle`, `walk`, `run` | Weight at the right instant, and the same start and end |
| Action | `jump`, `punch`, `hurt` | Few poses with very unequal times between them |
| What hangs | Hair, tail, cape, bag | It comes late and settles: calculated, never by hand |
| Effect | Stop, flash, dust, shake | Falls on the exact instant of the contact |

## 2. Walk: where the weight is

| Part of the step | Pose | Body |
|---|---|---|
| 0 % | Contact: heel lands, legs widest | Middle, going down |
| 15 to 35 % | Down: the knee gives | **Lowest** |
| 50 % | Passing: legs cross | Going up |
| 65 to 85 % | Up: the back foot pushes | **Highest** |

Lowest exactly at contact is the usual mistake: the character floats. `show(..., clip: "walk")` warns about it, and gives the speed its feet ask for.

Two steps in about 0.65 s are a fast cartoon walk, 1 s a natural one, 1.3 s a stroll, 1.7 to 2 s someone tired. Small characters go quicker. 
### Run: not a fast walk

| Moment | Legs | Body |
|---|---|---|
| Contact | Lands almost under the body, nearly straight. The other heel is up behind | Leaning forward |
| Down | The knee gives; the other leg passes very folded | Lowest |
| Push | The back leg stretches far behind, on the toe. **The other knee is at its highest** | Going up |
| Flight | Both feet in the air, legs wide open | Highest |

- The thigh goes from about 20 degrees behind to 60 ahead. `show` warns if it does not: that is a walk in a hurry.
- Each foot is on the ground less than a third of the turn, and much further behind the body than ahead.
- Elbows closed at 90 degrees or more. The hand goes from the hip to the chest, never in front of the face, and is ahead when the leg of its side pushes behind.
- A turn of 0.5 s is a sprint, 0.67 s a run, 0.85 s or more a jog.

## 3. Character: the same walk with other numbers

`r.moves = ["idle", "walk", "walk_tired", "run", "jump", "punch", "hurt"]`. The mood goes after the name: `firm`, `happy`, `tired`, `sneak`, `heavy`. `r.moods[""] = r.moods.firm` makes one the normal of that character, and a new one is a row in `r.moods`:

| Number | Little | Much |
|---|---|---|
| `bounce` | Serious, careful | Happy, heavy |
| `lean`, `head` | Proud: back and up | Tired: forward and down |
| `sway` | Firm | Heavy, drunk |
| `lift` | Drags the feet | Cheerful, on tiptoe |
| `pace`, `step` | Tired, afraid | In a hurry |
| `low`, `elbow` | Relaxed | Hiding, ready to fight |

Change three or more at the same time, and check that each one is recognised by its outline alone.

## 4. Actions: poses and time

1. **Prepare**: the opposite way, briefly. For the player 0.03 to 0.10 s, or the button feels slow. For an enemy 0.2 to 0.6 s: it is the warning to dodge.
2. **Strike**: the shortest, 0.04 to 0.08 s. It speeds up until the end and stops dead.
3. **Hold**: about 0.1 s almost still. Here the eye reads the pose.
4. **Come back**: the longest. Let the game cut it with another action.

Hips start, then chest, arm, forearm: 0.01 to 0.04 s apart. The head of who strikes does **not** come late: the eyes stay on the target. In who is hit, it does.

Copy the tables `PUNCH` and `HURT` of `rig.gd` for a new one. Left and right never do the same at once: it looks like a doll.

`jump` goes up by itself `r.hop` metres; put 0 if the game moves the node.

## 5. What hangs

```gdscript
r.loose = {"Hair": [Vector3(0, -.28, -.03), 1.9, .30, .30]}      # from joint to tip in metres, swings per second, damping, most it turns
```

Long and heavy: 1 to 2 swings per second. Short: 3 to 4. Damping .2 to .4 swings back; 1 does not. It is written inside the animation, so it costs nothing in the game, but it does not feel sudden turns of the player. For that, Godot has `SpringBoneSimulator3D`.

## 6. Instants and effects

The clips carry markers: `step_left`, `step_right`, `off`, `land`, `hit`. Use `animation.get_marker_time("hit")`; do not write the seconds in the game.

```gdscript
const Feel := preload("res://voxel_forge/feel.gd")
Feel.stop([me, enemy], .07)      # light .05, strong .10, never over .15
Feel.flash(enemy)
Feel.dust(world, enemy.position + Vector3(0, 1, 0), 10)
Feel.shake(camera, .03)          # with a switch in the options
Feel.squash(body, .09)           # when landing
```

Use the stop and one or two more, not all. Push the one who is hit from the game, or arms go through bodies. For the trail of a weapon, Godot 4.8 brings `Trail3D` (not tried here).

## 7. The face

`Rig.face()` takes eyes, brows and mouth as one mesh, plus the same mesh in other positions. `face.gd` blinks and changes expression.

```gdscript
var looks := {"blink": features({"lid": 1.0}), "smile": features({"corner": .6}), "angry": features({"inner": -.5})}
r.face("Head", features({}), looks, {"happy": 1.0}, {"punch": "angry", "wave": "smile"})
body.get_node("Face").express("smile", 2.0)
```

- Draw all of them with one function and other numbers. The points must match one by one, so never let a piece disappear: leave it thin.
- An expression moves points and never changes a colour. Teeth, tongue and the dark of the mouth are pieces of their own: keep them inside the head, and bring them out in the expressions that open the mouth.
- With a scarf or a high collar, check that the mouth is seen with the head at rest, and with each expression.
- No eyelid is needed: the top of the eye comes down with its lash, and the skin behind shows.
- Curve of a shut eye: downwards it blinks, upwards it laughs, straight it hurts. With one curve for all, every blink looks like a laugh.
- Brows say more than the mouth. Both inner ends down: anger. Up, with the outer ends down: sadness. All high: surprise.
- Blink: .06 s to shut, .03 still, .11 to open, every 2 to 5 seconds and never at an even pace.
- `closed` says how shut each expression leaves the eyes, so that a blink does not shut them twice.
- Keep the face that was approved as the base, and compare it with the old one pixel by pixel. It costs one more mesh.

## 8. Check it

1. `show(..., clip: NAME)` with each one, from the left and from the front. It measures sinking, speed and weight.
2. Film it at play speed. Six pictures do not show a head that looks away during the blow, or an effect that falls two frames early.
3. Look at it from the camera of the game: poses are seen small. Exaggerate them.

## Limits

- No turning, no climbing, no getting up. Two people do not touch each other for real.
- The check of weight is only for walks on two feet with the standard names of bones.

## Sources

- Run: [Animworks](https://anim.works/run-cycle/), [Rusty Animator](https://rustyanimator.com/run-cycle/)
- Poses and times of the walk: [Rusty Animator](https://rustyanimator.com/walk-cycle-animation/), [Animation Explainers](https://animationexplainers.com/walk-cycle-animation/)
- What changes in a game: [Animworks](https://anim.works/the-12-principles-of-animation-reframed-for-games), [keyframe-coach](https://github.com/Guilherme-M-Mateus/keyframe-coach)
- Prepare, strike and come back in numbers: [GameDesignerX](https://gamedesignerx.com/blog/startup-active-recovery-an-animation-spec-your-team-can-build-against)
- Stop, flash and shake: [Pixeli](https://pixeli.pebbly.space/knowledge/rules/81-impacts-and-game-feel)
- The spring: [Second-order dynamics](https://mattdymott.github.io/2d-procedural-animation-course/reference/second-order-cheatsheet.html)
