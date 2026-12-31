# The method: how a craftsman works, for someone who sees badly

3D artists go from large to small, look at their work in ways that hide the detail, and pass a review before each expensive step. The same works for a model, with one change: **it sees badly and measures well**. Models misjudge whether two shapes touch or are equal, and answering questions about their own renders one was right about two times in three. So here the tool measures, and the model decides.

| What a person does | Why | What you do here |
|---|---|---|
| Writes the brief and gathers references | Without a target, any result looks fine | Fill the brief in `LIST` **before** the geometry |
| Blocks out with plain volumes | Proportions are cheap to change now | Few boxes, `mode: "clay"` |
| Squints, or fills the outline with black | Shows if it can be recognized | `view: "read"` |
| Turns it around and uses a ruler | One view deceives | The normal sheet |
| Notices that something is "a bit off" | Almost equal looks like an error | Read `DECIDE` in the report |
| Names and labels the parts | To talk about them without confusion | Name the nodes, `view: "parts"` |
| Asks for criticism, first facts and then opinion | Avoids defending one's own work | Answer the questions of `must`, with where you see it |
| Puts it next to the approved work | It is easier to compare than to score | `view: "before"`, `reference`, and the whole library |

## The brief

```gdscript
"cart": {"states": ["new"], "floor": true, "tris": 600,
	"size": [1.1, 0.85, 2.0],                      # wide, tall, deep in metres; 3 % allowed, 0 not checked
	"parts": ["bed", "wheel", "axle", "shaft"],    # names that must exist: "wheel" accepts "wheel 1"
	"mirror": true,                                # what is on one side is on the other
	"must": ["Do both wheels hang from the axle?", "Could someone hold it by the shafts and pull?"]}
```

`size`, `parts` and `mirror` are checked by the tool. In `must` goes only what has to be judged by looking: 2 to 5 yes-or-no questions about function and recognition. Never "does it look good?".

## The steps

Do not go on to the next one with something unresolved: each step makes the previous one more expensive to change.

1. **Brief.** Real measures, parts, questions and a reference if there is one.
2. **Large shapes.** 3 to 8 volumes with their names. `mode: "clay"`, then `view: "read"`. Could someone who has not read the brief name it by the outline?
3. **Joints.** `view: "parts"`. Each part touches what holds it, and nothing says `NOTHING`.
4. **Medium shapes.** What explains how it works: handles, hinges, supports.
5. **Small shapes and surface.** Bolts, edges, colour, wear. Leave quiet areas: if everything stands out, nothing does.
6. **Review.** Answer `must`, look at `before`, show the whole library and `weigh` the scene.

## How to look, if you are a model

- **Read the text before the picture.** Do not count, measure or judge contact by eye: it is in the report.
- **Say what you see before what you think.** "The right arm ends higher than the left", not "it looks odd".
- **Ask with one view what one view can answer.** Outline for recognition, grey for contrast, close-up for a joint.
- **One change at a time**, the largest first, and look again.
- **If you doubt, it is a no.** Take a close-up with `focus` instead of supposing.
- **Another pair of eyes.** If you can, give the picture and the brief, without your explanation, to another agent.
- Place parts from others (`bed.end.y`), not with loose numbers: when one moves, the rest follow.

## Where this comes from

- Large to small, and reviews before the expensive steps: [3D modelling workflow](https://asamigames.com/3d-game-modeling), [review gates](https://nastyrodent.com/quality-control-for-outsourced-game-art-building-gates-that-actually-catch-problems).
- The outline test: [Walt Disney Family Museum](https://www.waltdisney.org/sites/default/files/2020-05/T&T_Silhouette-final2.pdf).
- Facts before opinion: [Feldman's method](https://wooarts.com/how-to-critique-art/).
- What models see badly: [Vision language models are blind](https://arxiv.org/abs/2407.06581), [VisOnlyQA](https://arxiv.org/abs/2412.00947).
- Yes-or-no questions, and how often the answers were right (64.6 % and 68.2 %, with GPT-4): [CADCodeVerify](https://arxiv.org/abs/2410.05340).
- Letters over the picture: [Set-of-Mark](https://arxiv.org/abs/2310.11441). Coordinates over the picture: [Scaffold](https://arxiv.org/abs/2402.12058).
- A critic apart from the author: [LL3M](https://arxiv.org/abs/2508.08228).

Those studies used models from 2023 to 2025. Newer ones see better; the habits cost little and still apply.
