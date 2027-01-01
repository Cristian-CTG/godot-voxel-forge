# Godot Voxel Forge

Voxel machines, tools and people made with code, for Godot 4.8. It is also a **skill**: give it to Claude Code, Hermes or another agent and ask for "a rusty generator".

*[Léeme en español](README.es.md)*

![Corner of a workshop: a green generator, rusty pipes, a workbench with tools, lamps and two people, all made with code](docs/demo.jpg)

Everything in the picture is built by GDScript, without a modelling program or image files. The whole room has about 28,000 triangles.

| | |
|---|---|
| ![Close view of the two people and the workbench](docs/people.jpg) | ![Close view of the generator and the pipes](docs/machine.jpg) |

## What is inside

| File in `project/voxel_forge/` | What it does |
|---|---|
| `forge.gd` | Boxes, round bars, elbows, cables, perforated sheets and free shapes |
| `carve.gd`, `bake.gd` | Carves small objects and turns them into light meshes that share a texture |
| `figure.gd` | People that walk, each one described by a row of data |
| `shelf.gd`, `tidy.gd` | Stores finished pieces and joins faces. Only what you change is made again |
| `*.gdshader` | Worn metal, concrete, wood, floor plate, glass and grating, drawn without textures |
| `check.gd` | Finds flickering faces, excess triangles and pieces that float |
| `shoot.gd` | Photographs each piece, so your agent can look at it |
| `heavy_check.gd` | Finds what makes **any** Godot scene slow without being noticed |

## Install as a skill

Claude Code:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.claude/skills/godot-voxel-forge
```

Hermes:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.hermes/skills/godot-voxel-forge
```

Start a new session in your Godot project and ask, for example:

> Make a rusty oil drum with a dented lid, and show me the photos.

For other agents, tell them to read `SKILL.md`.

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
- `shoot.gd` needs a display. On Linux with KWin, `sh voxel_forge/shoot.sh` uses a virtual one without opening a window. The checks do not need it.

## Limits

- The people stand and walk. They do not hold objects, and their hands are single blocks with a thumb.
- If a free shape uses a function from another file and only that file changes, delete `voxel_forge/cache/`.

## Licence

[MIT](LICENSE): use it, change it and sell what you make, keeping the copyright notice in copies of this code.
