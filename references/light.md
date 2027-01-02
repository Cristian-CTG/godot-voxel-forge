# Light pieces: what to model and what to draw

A voxel look does not need a triangle for every cube. The kit already draws the cubes of each face in the shader: a box is 12 triangles whatever its size. What makes a piece heavy is what was **modelled** and could have been **drawn**.

## Measure first

```
show(target: "kit/pieces.gd", piece: "elbow", view: "weight")
```

It lists the shapes of the piece, equal ones together, heaviest first, with the line of code that made each one, and shows the mesh as lines. It also says how many triangles are small shapes lying on a larger surface. Every `show` warns with a `DECIDE` when those are a third of the piece or more.

A real case, a pipe elbow with two flanges: 6714 triangles, of which 2816 (42 %) were 64 bolt heads of 44 triangles each, and 640 more their shanks, buried in the flange where nobody sees them.

## A budget for the game

Say once how modest the machines are that the game must run on, and every `show` compares each piece with it. In the library, `const BUDGET := "budget"`, or for the whole project a file `res://voxel_forge.json` with `{"budget": "budget"}`. Triangles per piece:

| Kind (`"class"`) | budget | mid | flagship |
|---|---|---|---|
| `hero` | 5,000 to 10,000 | 10,000 to 20,000 | 20,000 to 30,000 |
| `secondary` character | 1,000 to 3,000 | 3,000 to 5,000 | 5,000 to 10,000 |
| `npc`, crowds | 300 to 500 | 500 to 1,000 | 1,000 to 2,000 |
| `small` prop (cup, coin) | 50 to 150 | 100 to 300 | 200 to 500 |
| `prop`, medium (chair, barrel) | 200 to 1,000 | 500 to 2,000 | 1,000 to 4,000 |
| `vehicle` | 1,500 to 4,000 | 3,500 to 8,000 | 6,000 to 18,000 |
| `set` piece, building | 1,000 to 5,000 | 2,000 to 8,000 | 5,000 to 10,000 |
| `background`, plants | 100 to 500 | 300 to 1,500 | 500 to 2,500 |

**Assemblies.** A piece made of several (an elbow: two legs, a bend, four flanges) is not one prop. Make each part a piece of the library with its own function, measure each against the budget, and let the whole only join them: `"elbow": {"states": [...], "joins": {"leg": 2, "bend": 1, "flange": 4}}`. `show` then judges the parts, and of the whole says only what it adds up to. Joined in one mesh it is still one draw call. A part that is open where the next one closes it says `"open": true`, and the hole check is then made on the whole.

A piece that does not say its `"class"` is taken by its size: under 40 cm a small prop, under 2.5 m a medium one, larger a set piece. Over the top of its range, `show` says `DECIDE`; a piece with its own `"tris"` keeps that limit instead. For the whole view: 50,000 to 150,000 triangles on modest machines, 100,000 to 300,000 mid, 200,000 to 600,000 flagship, in under 100 to 150 draw calls; far meshes halve at each level, down to 100 to 300; one shared atlas, 1024 px for props and 2048 for the hero.

### Almost every model is loose parts

A lamp is a bell, a glass, a cage and a chain; a pipe is a run, two flanges and their nuts. The studio takes any piece apart by itself (what is joined by its corners is one part, equal parts count once) and judges each part with the budget of its own size, never more than that of the whole: on `budget`, 150 under 40 cm and 1000 above. Its `DECIDE` names the kinds of part that are over, with triangles, size and place, so what is made again is that part and not the piece:

```
DECIDE: 9 loose parts of 6 kinds, 2558 triangles in all. 1 kind of part, 2382 triangles between them, over the budget ...: 2382 triangles (takes 150), 22.5 x 37.5 x 16.2 cm, around (0.000, 0.000, 0.081)
```

So: make each heavy part again on its own, give it a row in the library to measure it alone (`"open": true` if it is hollow where it joins), and join them back with `"joins"`. When every part passes, the line says how many times the whole is the budget of one piece: that is what each copy adds to the scene.

## Silhouette in geometry, cubes in texture

When a piece is far over its budget, do not trim it: make it again from the outline in.

1. **Model only what makes the outline.** The stepped cut of a round part (the same cells the kit uses), the gap between two discs, a box for each nut. Faces in a row that look the same way are one rectangle.
2. **Bake the rest** from the same shader that drew the cubes: colour, normals and roughness in one atlas, one column of the atlas per face of the outline so the drawn cubes end where the steps do. The normal map also carries which way each cube face leans, so a flat rectangle shades like the faces it replaced.
3. **Paint what geometry gave for free**: the shade at the foot of each nut and where a pipe enters its flange.
4. **Pull UVs half a texel in** at the ends of each rectangle, or the neighbour face bleeds in as a thin line at every corner.
5. **A far mesh**: smooth sides and nothing small, with `visibility_range` from some 10 m.

A real case, a flanged pipe: 2768 triangles as cubes; 160 as a smooth cylinder with everything drawn, which read as a plain round pipe; 918 with stepped outline, grooved flanges and boxed nuts, hard to tell from the first. A wall of 420 of them: 2.4 ms of GPU as cubes, 1.5 ms this way; with shadows being redrawn, 3.9 and 2.3.

What it costs: the rust is fixed in the texture, so every copy is the same unless several are baked; and the bake is for one direction of the piece when the shader draws drips that fall.

## Lighter without making it again: join the faces

Before making a piece again, try the step that costs nothing: `show TARGET PIECE --view lighter --smooth 50 --uv .08` photographs the piece as it is and with its flat neighbours joined, side by side, and says how many triangles are left and how much the picture changes.

- With nothing else it joins only faces that draw exactly the same, as `tidy.gd` does: nothing can change.
- `--smooth DEGREES` also joins faces that lean apart up to that much, as the cubes of a round bar do; the light then turns from corner to corner of the joined face. 25 to 50 is the useful range.
- `--uv CELLS` lets the drawing of two neighbours be that far from continuing. The rods of the forge need `.08`.

In a game: `Lighten.node(piece, 50.0, .08)` from `lighten.gd`, then save the meshes with `ResourceSaver` and load those. It is an offline step: the work is done by a small Rust program, `native/lighten` (`cargo build --release` once), some 15 to 35 ms for a piece of 2500 to 6700 triangles, files and start included. Do not call it from the running game.

What it gave on a kit of cubes: cable trays 45 % less, a wall lamp 41 %, railings 36 to 38 %, a hanging lamp 32 %, an elbow 20 %, a pipe 13 %, with pictures that changed less than 0.5 %. In the 15 pieces of this kit's demo: pipes 34 %, fan 28 %, hanging lamp 19 %, generator 13 %, and nothing in half of them. It gains nothing in hand tools of `carve.gd` or in characters and animals of `cubes.gd`: their faces are already joined. It does not reach a tight budget by itself (the elbow stays at 5388; made again by parts, 2226): it is the first thing to try, and what is still over goes to the section above.

## The order: cheapest trick that keeps the look

| What it is | Do | Costs |
|---|---|---|
| Cannot be seen: buried, behind, inside something closed | Do not make it. If it opens, make it only in the open state | 0 |
| Small and lying on a surface: bolt heads, rivets, ribs, plates, slots, labels | `f.relief()`: a drawing with height on the face | 2 triangles each |
| Holes in a sheet: grilles, vents, gratings | `f.sheet()`: the holes are drawn and cut by the shader | 2 to 4 |
| Round and small (under 3 voxels across) | A `box` instead of a `rod`: at that size the round cannot be told | 12 instead of 20 to 44 |
| Round and large | `rod`: its faces already carry the normal of the true cylinder | stays |
| Makes the outline: handles, levers, pipes, whatever sticks out more than 2 voxels | Model it | stays |
| A whole piece seen only from afar, or in crowds | `simplify` (cube characters), or a second state with less detail and `visibility_range` | |

Rule of thumb: **if it does not change the outline from where the game is played, draw it.** The outline is judged with `view: "read"`, which shows the piece small and far.

The same elbow, measured three ways: bolts modelled as round rods, 6714 triangles; nuts as boxes and no shanks, 4026; nuts drawn, 3386. The boxes are hard to tell from the round ones even up close; the drawn ones lose their bulge and almost vanish on faces that look up into the light. **Try the box first, and draw only what is truly flat.**

## relief: a drawing with height

```gdscript
# a bolt head on the +x face of a flange: lower left corner, where its width goes, where its height goes
f.relief(p + Vector3(.06, -.025, .025), Vector3.FORWARD, Vector3.UP, Forge.dot(2), Forge.IRON, .45, Forge.BARE)
# a nameplate with a raised rim, 6 x 4 voxels
f.relief(a, Vector3.RIGHT, Vector3.UP, ["222222", "211112", "211112", "222222"], Forge.YELLOW, .2)
```

- Each character is a voxel, the first row on top: `.` nothing (the face below is seen), `1` to `9` how many levels it rises.
- The steps between levels lean the light as a real edge would; rust, chips and dust are the same as on modelled metal.
- `u.cross(v)` must point away from the face. It lies 2 mm over it.
- Equal drawings share one material: use few different ones. Each different one is one more draw call for the piece.
- `Forge.dot(n)` gives the rows of a round dot `n` voxels wide.

What it cannot do: it has no side. Seen almost edge-on, or against the sky, it is flat. That is why it is for what lies on a surface, and not for what sticks out.

## Prove it

1. `show` both versions with `view: "before"`, and with `view: "read"`: the outline must be the same.
2. Compare triangles in the first line of the report.
3. It is a change of look: show both to the user before replacing an approved piece.
4. Triangles are not always what limits: `weigh` on the scene with `cost: true` says if it is pixels or shapes, and [optimize.md](optimize.md). Many lights with shadows multiply every triangle by the lights that see it, so a light piece pays more there.
