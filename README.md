# Godot Voxel Forge

Makes it easy for an AI agent to design 3D things in Godot 4.8 and see what it is doing:

- **The studio** photographs each change in about 0.1 s, with rulers, and says what is wrong and where. For any style: voxel, low poly, smooth or imported models.
- **The kit** builds voxel machines, tools, people and animals with code, with joints that close and move.
- **Reference pictures** become measures, and the studio says how far your piece still is from them.

It is a **skill** and an **MCP server**: give it to Claude Code, Hermes or another agent and ask for "a rusty generator".

*[Léeme en español](README.es.md)*

![Corner of a workshop: a green generator, rusty pipes, a workbench with tools, lamps and two people, all made with code](docs/demo.jpg)

Everything in the picture is built by GDScript, without a modelling program or image files. The whole room has about 28,000 triangles.

| | |
|---|---|
| ![Close view of the two people and the workbench](docs/people.jpg) | ![Close view of the generator and the pipes](docs/machine.jpg) |

## One character, three styles

![The same miner three times: made of cubes, in low poly with flat faces, and as a cartoon with a line of ink](docs/styles.jpg)

The same miner, each time from a set of model sheets. An AI agent wrote her in code, looked at her with the studio and corrected her, with the remarks of a person.

| | Cubes | Low poly | Cartoon |
|---|---|---|---|
| Look | Worn cubes, with stains and rust | Flat faces, one tone each | Line of ink, flat paint and one tone of shade |
| Made with | This kit, in Godot | Python in Blender then, `soft` now | Python in Blender |
| Triangles | 10,364 | 10,954 | 29,938, about half of them the line of ink |
| Animations | 12 | 15 | 15 |

![The three miners from behind, with their backpacks](docs/styles-back.jpg)

Both pictures come from the viewer of this project (`view`). The models are not in this repository. The last two were made with loose scripts, and from them came `soft`, which makes both styles from one file. This gnome is included, in [examples/gnome.py](examples/gnome.py):

![A gnome with a lantern, as a cartoon and in low poly, from the same file](docs/soft.jpg)

How to choose a style: [references/styles.md](references/styles.md). How to make one of these: [references/soft.md](references/soft.md).

## The studio

![Sheet of a generator: front, left, back and 3/4 view, with rulers in metres](docs/studio.jpg)

The agent edits a file, asks to see it, and receives this picture with a report:

```
post a: 2 TO FIX
0.30 x 1.50 x 0.30 m (wide, tall, deep), 24 triangles, 2 meshes, built in 1 ms
FIX 1: two faces flicker, 2250 cm2 at (0.064, 1.194, 0.150), facing (0, 0, 1). Move one 2 mm or bury it
FIX: it should stand on the ground, and its lowest point is at 0.200 m
```

Each `FIX` with a number is circled in the picture. Code errors come with file and line. It also shows wireframes, close-ups, the previous version next to the new one, a reference image and moments of an animation.

### From a picture to a piece

| Ask for | When |
|---|---|
| `blueprint` | The picture has flat views (front, side, top). It measures the cubes and gives the body that fits them all |
| `voxelize` | You have a mesh (`.glb`, `.obj`, a scene) from Blender, Tripo or any other place. It becomes cubes with its colours: a draft of volume |
| `export` | It is finished, and it goes to Roblox, Unity, Unreal, Blender, the web or Godot, as `.glb` with skeleton and clips. A piece written in JSON does not need Godot |
| `view` | The person wants to see it: one page that opens in any browser. Turn it, play it, spread its parts and go to each fault |
| `soft` | It has skin, cloth or a round face: a Python file becomes a character in low poly or as a cartoon, with skeleton, clips and expressions, in less than a second |
| `simplify` | A finished cube piece turned into a few boxes with a small drawing, for crowds and distance. Keeps skeleton and animations |
| `measure` | A 3/4 picture. You point at corners; it finds the camera and gives them in metres |
| `trace`, `camera` | One flat view, or several angles and photos taken close |
| `compare` | The large shapes, in centimetres |
| `critique` | The details. It finds the same framing and the same light, and says where yours differs in shape, colour, light and detail. After each change: closer or further, and a number for each part, so that an eye without pupil does not get lost in the average |

It was adjusted with the judgement of one person on three pieces: a help to look, not a judge. [How it was tested](references/compare.md).

Other styles do not need the kit:

![Two pines, a rock and a cabin in low poly](docs/lowpoly.jpg)

## From the command line

Some tools need a program in Rust, built once with `cargo build --release` in `native/NAME`. From the folder of the kit (GAME: the folder of your Godot project):

| Tool | Program in `native/` | Command line |
|---|---|---|
| `show` of a Godot piece | none | `python3 studio/studio.py show kit/pieces.gd lamp on --project GAME` |
| `show` of a piece in JSON | `forge` | `python3 studio/studio.py show examples/robot.json` |
| `show` of a `.glb`, from any folder | `glance`. Without it, or with `--engine godot` (or `VOXEL_FORGE_ENGINE=godot`), Godot | `python3 studio/studio.py show model.glb --clip walk` |
| `show --view lighter` | `lighten` | `python3 studio/studio.py show kit/pieces.gd lamp on --view lighter --project GAME` |
| `view` | `forge` (not for a `.glb`) | `python3 studio/studio.py view examples/robot.json` |
| `export` | `forge` | `python3 studio/studio.py export examples/robot.json --to roblox` |
| `export --levels` | `forge` and `simplify` | `python3 studio/studio.py export examples/robot.json --levels 40 14` |
| `simplify` | `simplify`, or `uv` without it | `python3 studio/studio.py simplify kit/pieces.gd lamp on --boxes 40 --project GAME` |
| `voxelize` | `voxelize` | `python3 studio/studio.py voxelize models/bag.glb --cubes 24 --project GAME` |
| `blueprint` | none (`uv`) | `python3 studio/studio.py blueprint --reference sheet.png --views front=10,10,110,110 left=130,10,230,110 --project GAME` |
| `trace` | `sight`, or Godot without it | `python3 studio/studio.py trace sheet.png` |
| `look` | `sight`, or Godot without it | `python3 studio/studio.py look sheet.png` |
| `measure` | `sight`, or Godot without it | `python3 studio/studio.py measure marks.json` |
| `camera` | `sight`, or Godot without it | `python3 studio/studio.py camera marks.json` |
| `compare` | none | `python3 studio/studio.py compare kit/pieces.gd lamp on --reference sheet.png --view front --project GAME` |
| `critique` | none (`uv`); `forge` for JSON, `glance` for a `.glb` (or `--engine godot`) | `python3 studio/studio.py critique kit/pieces.gd lamp on --reference sheet.png --from -40 20 --project GAME` |
| `soft` | `soft` | `python3 studio/studio.py soft examples/gnome.py --save gnome.glb` |
| `weigh` | none | `python3 studio/studio.py weigh res://room.tscn --project GAME` |
| `guide` | none | `python3 studio/studio.py guide export` |

`export`, `simplify`, `voxelize` and `blueprint` (with `--save`) leave `NAME.made` next to what they write: with it they can write that file again, and without it they do not touch one that exists. `view` writes no marker: it only writes over a page that it made.

## What is inside

`studio/` is the studio: `studio.py`, the MCP server and command, and `studio.gd`, what runs inside Godot.

| File in `project/voxel_forge/` | What it does |
|---|---|
| `forge.gd` | Boxes, round bars, elbows, cables, perforated sheets and free shapes |
| `carve.gd`, `bake.gd` | Carves small objects and turns them into light meshes that share a texture |
| `figure.gd` | People that walk, each one described by a row of data |
| `rig.gd` | Characters of hard parts on a standard humanoid skeleton: idle, walk with several moods, run, jump, wave, crouch, punch, take a blow |
| `face.gd` | Faces that blink by themselves and change expression |
| `feel.gd` | Effects of a blow: stop, flash, dust, shake, squash |
| `beast.gd`, `cubes.gd` | Animals with any number of legs and their gaits, made of cubes |
| `shelf.gd`, `tidy.gd` | Stores finished pieces and joins faces. Only what you change is made again |
| `lighten.gd`, `native/lighten` | Joins flat faces that look almost the same, in Rust, and shows both side by side in the studio (`--view lighter`). In the 15 pieces of the demo, 17 % fewer triangles: from none to 34 % |
| `native/simplify` | The work of `simplify`, in Rust: about ten times faster. Without it, Python does the same |
| `native/voxelize` | The work of `voxelize`, in Rust: a mesh of 22,000 triangles in a tenth of a second. Without it, `voxelize` does not work |
| `native/forge`, `studio/forge.py` | Pieces without any engine: builds them from a JSON, finds their faults, draws them with the processor and writes `.glb`. Needed for `export` and `view` |
| `soft/`, `native/soft` | Characters with skin: shapes, line of ink, paint and movement. Python describes, Rust builds |
| `toon.gd` | The look of a cartoon in Godot, in one call |
| `*.gdshader` | Worn metal, concrete, wood, floor plate, glass and grating, drawn without textures |
| `check.gd` | Finds flickering faces, excess triangles and pieces that float |
| `heavy_check.gd` | Finds what makes **any** Godot scene slow without being noticed |

## Install

Needs Python 3.9 or newer and [Rust](https://rustup.rs) 1.89 or newer. Godot 4.8, uv and node are optional. From the folder of the kit:

```sh
python3 install.py            # on Windows: python install.py
```

It says what is missing and how to get it, builds the programs in `native/`, tries them and prints how to connect your agent. It does not change the settings of any agent. `--check` only reports. More: [references/install.md](references/install.md). Tried on Linux only.

Without Godot these work: `trace`, `look`, `camera`, `measure`, `blueprint`, `soft`, `sheet`, `ready`, `edit`, `view`, and `show`, `critique`, `compare`, `voxelize`, `simplify` and `export` for a `.glb` or a piece written in JSON. The table of what still needs it is in [references/studio.md](references/studio.md).

## Install as a skill

Claude Code:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.claude/skills/godot-voxel-forge
```

Hermes:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.hermes/skills/godot-voxel-forge
```

Then connect the studio, so it stays open. In Claude Code:

```sh
claude mcp add godot-studio -- python3 ~/.claude/skills/godot-voxel-forge/studio/studio.py --project /path/to/game
```

For Hermes and other agents, see [references/studio.md](references/studio.md). Without connecting it, the agent can still use it as a command, a few seconds slower.

Start a new session in your Godot project and ask, for example:

> Make a rusty oil drum with a dented lid, and show me the photos.

For other agents, tell them to read `SKILL.md`.

## Use it in OhMyGame

This folder is also an OhMyGame plugin: the studio as commands, a panel to see each piece while the agent works, and a short Skill for its agents.

```sh
omg plugin add /path/to/godot-voxel-forge --yes
```

In the folder of a Godot project:

```sh
omg voxel-forge show kit/pieces.gd lamp on    # four views with rulers, and what to fix
omg voxel-forge show scenes/room.tscn --view parts
omg voxel-forge weigh scenes/room.tscn        # what makes the scene slow
omg voxel-forge weigh scenes/room.tscn --cost # and where the time of the graphics card goes: pixels or shapes
omg voxel-forge kit                           # copies the voxel kit to res://voxel_forge/
omg voxel-forge --help
```

The first look opens Godot off screen (about 2 s); the next ones take 0.2 s, and the studio closes by itself after 15 minutes without use. Pictures go to `.ohmygame/voxel-forge/` in the project. The **Voxel Forge** panel lists the libraries of the project, with their pieces and states, and shows the last look, also the ones the agent asked for.

To work on the plugin: `omg plugin dev .`, `node --test entries.test.mjs`, and after changing the tools of `studio/studio.py`, `python3 studio/studio.py tools > studio/tools.json`.

## Use it without an agent

Copy `project/voxel_forge/` to `res://voxel_forge/` in your project.

```gdscript
const Forge := preload("res://voxel_forge/forge.gd")

func _ready() -> void:
	var f := Forge.new()
	f.rod(Vector3.ZERO, Vector3(0, 1, 0), .1, Forge.STEEL, .4)   # from, to, radius, colour, rust
	f.put(self)
```

To see the example room:

```sh
godot --path project
```

The first start carves everything and takes a few seconds; the next ones read it from disk. Drag to turn, use the wheel to zoom and press F to see the triangles.

## Requirements

- Godot 4.8 or later, with the Forward+ renderer. Tested on Linux with 4.8; other systems and renderers have not been tested.
- Python 3.9 or later for the studio, without packages. It draws in a virtual screen on Linux with KWin or Xvfb; otherwise a small window opens. Only KWin has been tested.
- Only for `blueprint`, `critique` and `simplify`: [uv](https://docs.astral.sh/uv), which brings their libraries without installing them in your system. The first `critique` downloads a vision model of 88 MB. With an NVIDIA card, `VOXEL_FORGE_GPU=1` makes it faster and downloads 1.4 GB more.
- Only for `soft`: Rust. Once, `cargo build --release` in `native/soft`. It needs neither Godot nor Blender.
- Only for `--view lighter` and `lighten.gd`: Rust (`cargo build --release` in `native/lighten`, once). The same in `native/simplify` makes `simplify` faster and frees it from `uv`. `voxelize` needs it in `native/voxelize`, and `export` and `view` in `native/forge`.

## Which AI model do you need?

**Copying a picture does not come out equally well with every model.** The studio measures and warns, but deciding which parts there are, and reading corners in a picture, is done by the model.

Agents that knew nothing of the project received the guide, a small blurry 3/4 picture and no human help:

| Model | Result |
|---|---|
| Claude Sonnet 5.6 (medium) | 1 of 1: a faithful tower, without errors |
| Claude Haiku 5.5 (small) | 0 of 5 faithful: four towers and a bed. Most can be recognized, with wrong proportions or missing parts |

The guide and the tools were improved between tests, so they are not equal. They are few, and only with Claude: GPT, Gemini and others have not been tested.

- To copy a picture, use at least a medium model that sees images, and look at the result yourself: a good number does not guarantee a good piece.
- With a small model, give flat views (front, side, top) if you have them, or correct it step by step. Agents without help have not been tested with flat views.

## Limits

- The people stand and walk. They do not hold objects, and their hands are single blocks with a thumb.
- If a free shape uses a function from another file and only that file changes, delete `voxel_forge/cache/`.

## Licence

[MIT](LICENSE): use it, change it and sell what you make, keeping the copyright notice in copies of this code.
