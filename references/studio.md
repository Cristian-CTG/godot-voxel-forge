# The studio

A server of tools for agents. It needs Python 3.9. Godot 4.8 is needed for its scenes and GDScript; [much of it works without](#without-godot). `blueprint` and `critique` need [uv](https://docs.astral.sh/uv) too, and `simplify` needs it if `native/simplify` is not built.

## Connect it

Claude Code:

```sh
claude mcp add godot-studio -- python3 ~/.claude/skills/godot-voxel-forge/studio/studio.py --project /path/to/game
```

Hermes, in `~/.hermes/config.yaml`:

```yaml
mcp_servers:
  godot-studio:
    command: python3
    args: [/path/to/godot-voxel-forge/studio/studio.py, --project, /path/to/game]
```

Other agents: a stdio MCP server with that same command. Without `--project`, it uses the folder it is started in, or the `project` of each request.

## Tools

| Tool | What it gives |
|---|---|
| `show` | A picture and a report: errors with file and line, measures, triangles, flickering faces, faces turned inwards, holes, repeated faces, pieces off the ground, parts that hover or touch nothing, cubes or textures of uneven detail, and what changed since last time |
| `trace` | A reference picture read as numbers: proportions by height, symmetry, colours and a grid in metres. See [picture.md](picture.md) |
| `compare` | A piece against its reference: how much the outline matches and where it differs, in centimetres |
| `measure` | The corners of a thing in metres, from one 3/4 picture and the axis of its edges. See [picture.md](picture.md) |
| `camera` | The place from which one or several pictures were seen, from marked points |
| `blueprint` | Flat views turned into cubes. See [blueprint.md](blueprint.md) |
| `voxelize` | Any mesh turned into cubes. Needs `native/voxelize` built. See [voxelize.md](voxelize.md) |
| `view` | One page to see a piece in any browser. See [export.md](export.md) |
| `export` | A piece to other engines, as `.glb`. Needs `native/forge` built. See [export.md](export.md) |
| `simplify` | A cube piece turned into a few boxes, with its skeleton. See [simplify.md](simplify.md) |
| `critique` | What still differs from a picture, in the same framing and light. See [compare.md](compare.md) |
| `soft` | A character with skin from a Python file, also one step of a part at a time. See [soft.md](soft.md) |
| `edit` | A page where a person moves the points of a part by hand. See [soft.md](soft.md) |
| `weigh` | What makes a scene slow without being noticed |
| `guide` | These guides, for agents that cannot read the folder |

## Without Godot

Checked with `GODOT=/no/existe` and no `godot` in the `PATH` (`studio/test_studio.py WithoutGodot`). "Yes" needs the programs of `native/` named; **no** means Godot has to be there, and the tool says so and names the way out.

| Tool | Picture | piece `.json` | `.glb` | `.gltf` | `.obj` | soft `.py` | library `.gd` | `.tscn` `.scn` `.tres` |
|---|---|---|---|---|---|---|---|---|
| `trace`, `look`, `measure`, `camera` | yes: `sight` | - | - | - | - | - | - | - |
| `blueprint` | yes: `uv` | - | - | - | - | - | - | - |
| `show` | - | yes: `forge` | yes: `glance` | **no** | **no** | through `soft` | **no** | **no** |
| `compare` | - | yes: `forge`, `glance`, `sight` | yes: `glance`, `sight` | **no** | **no** | its `.glb` | **no** | **no** |
| `critique` | - | yes: `forge`, `uv` | yes: `glance`, `uv` | **no** | **no** | its `.glb` | **no** | **no** |
| `voxelize` | - | its `.glb` | yes: `glance`, `voxelize`, `forge` | yes: the same | **no** | its `.glb` | **no** | **no** |
| `simplify` | - | yes: `forge`, `simplify` | - | - | - | - | **no** | - |
| `export` | - | yes: `forge` (and `simplify` for levels) | - | - | - | through `soft` | **no** | - |
| `view` | - | yes: `forge` | yes: nothing | - | - | its `.glb` | **no** | - |
| `soft` | - | - | - | - | - | yes: `soft` | - | - |
| `edit`, `guide` | yes, they need nothing | | | | | | | |
| `weigh` | - | - | - | - | - | - | - | **no** |

A `-` means that the tool does not take that kind of thing, with Godot or without it.

Not the same as with Godot:

- `compare` of a `.glb` or a `.json`: by view, the same numbers. Through a camera, only the outline: Godot also compares the colours inside and says what colour each part should have, so with a `.glb` in a Godot project it still goes to Godot if it is there (`engine: glance` to not use it). `critique` compares colour and light without Godot.
- `voxelize`: the same cubes. Without Godot there is no `.scn`: it writes a `.glb` of the cubes, and the same file of `cubes.gd`.
- `simplify` of a `.json`: the same boxes. It writes a `.json` and a `.glb`, not a scene. The count of triangles "before" is lower, because `forge` joins faces of different colours.

What is left, with the size of the work:

| To do | Work |
|---|---|
| `show`, `compare`, `critique` of a `.gltf` by `glance`, which reads it already: choose it by the name, and test it | small |
| `.obj` by `glance`, or turned into a `.glb` first | medium |
| Colours and parts in `compare` through a camera | large |
| `.gd`, `.tscn`, `.scn`, `.tres`, and `weigh` | not worth it: they are programs and files of Godot |

## By hand, and what has to be built

Some tools need a program in Rust, built once with `cargo build --release` in `native/NAME`. From the folder of the kit (GAME: the folder of your Godot project):

| Tool | Program in `native/` | Command line |
|---|---|---|
| `show` of a Godot piece | none | `python3 studio/studio.py show kit/pieces.gd lamp on --project GAME` |
| `show` of a piece in JSON | `forge` | `python3 studio/studio.py show examples/robot.json` |
| `show` of a `.glb`, from any folder | `glance`. Without it, or with `--engine godot` (or `VOXEL_FORGE_ENGINE=godot`), Godot. What only Godot has (`parts`, `weight`, `joints`, `read`, `reference`...) goes to Godot by itself | `python3 studio/studio.py show model.glb --clip walk` |
| `show --view lighter` | `lighten` | `python3 studio/studio.py show kit/pieces.gd lamp on --view lighter --project GAME` |
| `view` | `forge` (not for a `.glb`) | `python3 studio/studio.py view examples/robot.json` |
| `export` | `forge` | `python3 studio/studio.py export examples/robot.json --to roblox` |
| `export --levels` | `forge` and `simplify` | `python3 studio/studio.py export examples/robot.json --levels 40 14` |
| `simplify` | `simplify`, or `uv` without it | `python3 studio/studio.py simplify kit/pieces.gd lamp on --boxes 40 --project GAME` |
| `simplify` of a piece in JSON | `simplify` and `forge` | `python3 studio/studio.py simplify examples/robot.json --boxes 12` |
| `voxelize` | `voxelize`; also `glance` and `forge` without Godot | `python3 studio/studio.py voxelize models/bag.glb --cubes 24 --project GAME` |
| `blueprint` | none (`uv`) | `python3 studio/studio.py blueprint --reference sheet.png --views front=10,10,110,110 left=130,10,230,110 --project GAME` |
| `trace` | `sight`, or Godot without it | `python3 studio/studio.py trace sheet.png` |
| `look` | `sight`, or Godot without it | `python3 studio/studio.py look sheet.png` |
| `measure` | `sight`, or Godot without it | `python3 studio/studio.py measure marks.json` |
| `camera` | `sight`, or Godot without it | `python3 studio/studio.py camera marks.json` |
| `compare` | none; `sight` and `glance` for a `.glb` or a `.json` (`forge` too) | `python3 studio/studio.py compare kit/pieces.gd lamp on --reference sheet.png --view front --project GAME` |
| `critique` | none (`uv`); `forge` for JSON, `glance` for a `.glb` (or `--engine godot`). Numbers of two engines are not compared | `python3 studio/studio.py critique kit/pieces.gd lamp on --reference sheet.png --from -40 20 --project GAME` |
| `soft` | `soft` | `python3 studio/studio.py soft examples/gnome.py --save gnome.glb` |
| `soft` of one step of a part | `soft` | `python3 studio/studio.py soft examples/parts/torso.py --step 7` |
| `edit` | none. It writes the page and says how to serve it | `python3 studio/studio.py edit torso` |
| `weigh` | none | `python3 studio/studio.py weigh res://room.tscn --project GAME` |
| `guide` | none | `python3 studio/studio.py guide export` |

`export`, `simplify`, `voxelize` and `blueprint` (with `--save`) leave `NAME.made` next to what they write: with it they can write that file again, and without it they do not touch one that exists. `view` and `edit` write no marker: they only write over a page that they made.

## What it accepts

- A library: `LIST` and `make()`. Without `piece`, it shows all of them.
- A script that extends `Node3D`.
- A scene, `.tscn`. If it brings its own environment, its own light is used; `view: "camera"` looks through its camera.
- A model, `.glb` or `.gltf`, also outside the project. A mesh, `.tres` or `.res`.

## How it works

- Saved scripts and shaders are reloaded in place. If a change leaves remains, Godot is restarted without asking.
- If it does not answer in 90 seconds, usually because of an endless loop, it is restarted too. After 15 minutes without use it closes, and opens again with the next request.
- On Linux it draws in a virtual screen of KWin or Xvfb, with its own settings folder. Without them, and on other systems, a small window opens. `STUDIO_SCREEN=window` forces the window; `STUDIO_SCREEN=hidden` gives an error instead of opening one.
- `GODOT` sets the executable, if it is not in the PATH.
- It writes in `~/.cache/godot-voxel-forge` (`XDG_CACHE_HOME` moves it) and in the temporary folder of the system (`TMPDIR`).

It runs the code of the project it is given, like Godot does. Use it with projects you trust.

## Limits

- Tested on Linux with KWin and an NVIDIA card. Xvfb, Windows and macOS have not been tested.
- Two sisters cannot have the same name: Godot renames the second and it appears as `unnamed`. Number them: `plank 1`, `plank 2`.
- `parts` names count on the nodes that have a mesh, not on those that group them.
- `FIX` is a certain error. `DECIDE` is a suspicion with measures: it may be right, as in a lantern that hangs. Contact is judged with 3 mm per metre of piece.
- The front is +Z; `left` is the left side of the piece itself, +X.
- `focus`, rulers and marks are for looking, not for precise measuring: use the numbers of the report.
- Flickering is not searched above 60,000 triangles, nor chunks above 30,000.
- "Separate chunks" is a note, not an error: a gap smaller than 1.4 % of the piece counts as touching.
