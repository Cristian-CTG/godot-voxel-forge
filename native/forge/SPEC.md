# forge

A piece of cubes without any engine. `forge export piece.json out.glb`, `forge draw piece.json out.png`, `forge check piece.json`, `forge expand piece.json out.json`, and `forge serve piece.json`, which stays open and answers lines of JSON (`studio/plain.py` talks to it). Run it alone to see its options. `studio/forge.py` adds the levels of distance and what each engine asks for.

## The piece

One JSON. Metres, +y up, it faces +z and its left is +x. A short example: [examples/robot.json](../../examples/robot.json).

- `name`, and `cube`: metres of a cube.
- `bones`: parents first. `{"name", "parent", "joint": [x, y, z]}`, the joint in cubes, in the body as it is drawn. `"twin": true` makes the one of the other side too: `Left` changes to `Right`.
- `parts`: `{"name", "bone", "grain", "do", "twin"}`. `grain` 0.5: corners can go by halves of a cube. `do`, in order:
  - `["box", from, to, "#rrggbb"]`: fills from corner to corner. `"#rrggbb!"` gives light.
  - `["carve", from, to]`: empties.
  - `["bevel", from, to, 1]`: takes the upper edges, or the lower ones with -1.
  - `["mirror"]`: copies what there is to the other side of x = 0.
- `wear`: `{"#rrggbb": [stains 0..7, difference between cubes 0..3, 1 if it rusts]}`. With any of them, corners get shade.
- `clips`: `{"name", "tracks": [{"bone", "times", "degrees": [x, y, z, ...]}]}`, three numbers for each time. Also `turns` (quaternions, x y z w) and `places` (metres, from its parent).

- `follow`: `{"LeftKneePad": ["LeftLowerLeg", 0.5]}`, who turns in part with another. `bend`: `{"LowerArm": 70}`, degrees that a joint turns at most. Both are for the check of the joints.

A piece has at most 4,000,000 cubes, a corner is at most 1000 cubes from the middle, and `check` needs the cubes of all the parts inside 64,000,000 places: what passes that is said, with the name of the part.

Machines write other forms: `at` and `turn` in a bone (from its parent), and `stood` (how it was turned at rest, if `expand` already took the turn away); `cells` and `put` in a part (each cell with the colour of its six sides, and how cells become metres); `boxed` (faces with their drawing); and `faces` (drawings with `shapes`, one for each expression).

## What it does

- **Faces join whatever their colour**, because the colour goes to a drawing with one square for each cube. The shape is exact. A miner of 25,368 triangles went to 15,646.
- Bones are left without turn at rest, and the clips are counted again from there: Roblox asks for it, and no engine minds.
- A bone that stays still in a clip is written too. Without it, engines leave it as the clip before left it; and since Godot takes away the tracks at rest, it gets a tenth of a degree.
- `draw` uses the processor only: no window, no graphics card.
