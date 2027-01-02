# The studio

A Godot that stays open and answers requests. It needs Python 3.9 and Godot 4.8. Only `blueprint`, `critique` and `simplify` need [uv](https://docs.astral.sh/uv) too.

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
| `weigh` | What makes a scene slow without being noticed |
| `guide` | These guides, for agents that cannot read the folder |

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
