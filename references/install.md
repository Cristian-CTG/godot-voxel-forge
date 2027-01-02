# Install

From the folder of the kit, or from any other:

```sh
python3 install.py            # on Windows: python install.py
```

It says what is missing with the command to get it on your system, builds every program in `native/` and tries `soft`, `glance` and `sight`. Then it prints how to connect the studio to Claude Code, Hermes and Codex. It does not change the settings of any agent.

| Option | What it does |
|---|---|
| `--check` | Only the report, builds nothing. Ends with 1 if something needed is missing |
| `--only NAME` | Builds only `native/NAME`. Can be given several times |
| `--jobs N` | How many programs are built at once |

Needed: Python 3.9 or newer, cargo (Rust 1.89 or newer) and, on Linux and macOS, a C linker (`cc`). Optional: Godot 4.8, [uv](https://docs.astral.sh/uv) and node.

It ends with 1 if a program did not build or did not work, and names it; the others are built all the same.

Tried on Linux only. The commands for macOS and Windows have not been run on those systems.
