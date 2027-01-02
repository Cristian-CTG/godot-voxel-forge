#!/usr/bin/env python3
"""Gets the kit ready: says what is missing, builds the programs in native/, tries them, and says how to connect an agent.

    python3 install.py                    # all of it (on Windows: python install.py)
    python3 install.py --check            # only the report, builds nothing. Ends with 1 if something needed is missing
    python3 install.py --only soft        # only that program. Can be given several times
    python3 install.py --jobs 2           # how many programs are built at once

It needs only Python, and writes nothing outside this folder and what cargo keeps. It never changes the settings of an agent: it prints what to run."""
import argparse
import json
import os
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

KIT = Path(__file__).resolve().parent
PYTHON = (3, 9)      # studio.py uses Path.is_relative_to, new in 3.9
RUST = (1, 89)       # the highest rust-version that the libraries of glance and sight declare

# what to type to get each thing, by system
GET = {
    "windows": {"python": "winget install Python.Python.3.13", "cargo": "winget install Rustlang.Rustup   (and, for its linker: winget install Microsoft.VisualStudio.2022.BuildTools, with C++)",
                "node": "winget install OpenJS.NodeJS.LTS", "godot": "winget install GodotEngine.GodotEngine", "uv": "winget install astral-sh.uv"},
    "macos": {"python": "brew install python@3.13", "cargo": "brew install rust", "linker": "xcode-select --install", "node": "brew install node", "godot": "brew install --cask godot", "uv": "brew install uv"},
    "arch": {"python": "sudo pacman -S python", "cargo": "sudo pacman -S rust", "linker": "sudo pacman -S base-devel", "node": "sudo pacman -S nodejs", "godot": "sudo pacman -S godot", "uv": "sudo pacman -S uv"},
    "debian": {"python": "sudo apt install python3", "linker": "sudo apt install build-essential", "node": "sudo apt install nodejs"},
    "fedora": {"python": "sudo dnf install python3", "linker": "sudo dnf install gcc", "node": "sudo dnf install nodejs"},
    "linux": {},
}
# where the package of the system may be too old, or there is none
ANY = {
    "python": "get it from https://www.python.org/downloads/",
    "cargo": "curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh",
    "linker": "install gcc or clang with the packages of your system",
    "node": "get it from https://nodejs.org/",
    "godot": "get Godot 4.8 from https://godotengine.org/download",
    "uv": "see https://docs.astral.sh/uv",
}


def system(platform=sys.platform, release="/etc/os-release"):
    if platform.startswith("win"):
        return "windows"
    if platform == "darwin":
        return "macos"
    try:
        said = dict(line.split("=", 1) for line in Path(release).read_text(encoding="utf-8").splitlines() if "=" in line)
    except OSError:
        return "linux"
    like = (said.get("ID", "") + " " + said.get("ID_LIKE", "")).replace('"', "").split()
    return next((k for k, names in (("arch", ("arch",)), ("debian", ("debian", "ubuntu")), ("fedora", ("fedora", "rhel"))) if any(n in like for n in names)), "linux")


def how(what, where):
    return GET[where].get(what) or ANY[what]


def exe(name, windows=os.name == "nt"):
    """Where the kit looks for a program once it is built"""
    return KIT / "native" / name / "target" / "release" / (name + (".exe" if windows else ""))


def crates():
    return sorted(p.parent.name for p in (KIT / "native").glob("*/Cargo.toml"))


def find_cargo():
    """(cargo, whether it is in the PATH). rustup puts it in ~/.cargo/bin, which a new terminal may not have yet"""
    found = shutil.which("cargo")
    if found:
        return found, True
    return shutil.which("cargo", path=str(Path.home() / ".cargo" / "bin")), False


def version(program):
    try:
        r = subprocess.run([program, "--version"], capture_output=True, text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    words = (r.stdout or "").split()
    if r.returncode or not words:
        return None      # for example a rustup with no toolchain
    return next((w.lstrip("v") for w in words if w.lstrip("v")[:1].isdigit()), words[-1])


def numbers(text):
    return tuple(int("".join(c for c in x if c.isdigit()) or 0) for x in text.split(".")[:2])


def report(where):
    """Prints what there is and what is missing. Gives the names of what is needed and missing"""
    missing = []

    def line(name, fine, said, needed=True):
        print(f"  {'ok     ' if fine else 'MISSING' if needed else 'absent '}  {name:8} {said}")
        if not fine and needed:
            missing.append(name)

    print(f"System: {where}. Folder: {KIT}\n\nNeeded:")
    have = ".".join(map(str, sys.version_info[:3]))
    old = sys.version_info < PYTHON
    line("python", not old, f"{have}, and it needs {PYTHON[0]}.{PYTHON[1]} or newer. Get it: {how('python', where)}" if old else have)
    cargo, in_path = find_cargo()
    got = version(cargo) if cargo else None
    if not got:
        line("cargo", False, f"it builds the programs of native/. Get it: {how('cargo', where)}")
    else:
        notes = ("" if in_path else f". It is in {Path(cargo).parent}, which is not in the PATH") + (f". Older than {RUST[0]}.{RUST[1]}: glance and sight may not build. Update it: rustup update" if numbers(got) < RUST else "")
        line("cargo", True, got + notes)
    if where != "windows":      # on Windows only cargo can say if there is a linker
        cc = shutil.which("cc")
        line("linker", bool(cc), cc or f"cargo needs cc to link. Get it: {how('linker', where)}")

    print("\nOptional:")
    node = shutil.which("node")
    line("node", bool(node), (version(node) or node) if node else f"only for entries.test.mjs and the OhMyGame plugin. Get it: {how('node', where)}", False)
    uv = shutil.which("uv")
    line("uv", bool(uv), uv or f"only for critique, blueprint and simplify without its program. Get it: {how('uv', where)}", False)
    given = os.environ.get("GODOT")      # as studio.py looks for it. It is not started
    godot = shutil.which(given) if given else shutil.which("godot") or shutil.which("godot4")
    line("godot", bool(godot), godot or (f"GODOT is {given}, and there is no program there. " if given else "") + f"Get it: {how('godot', where)}", False)
    if not godot:
        print("""
  Without Godot these work: trace, look, camera and measure (sight); show and critique of a .glb (glance; critique also needs uv);
  soft (soft); show, view and export of a piece in JSON (forge; export --levels also simplify).
  These need Godot: pieces in GDScript and scenes, simplify, voxelize and weigh.""")
    return missing


def build_one(cargo, name):
    began = time.time()
    crate = KIT / "native" / name
    try:      # --target-dir: CARGO_TARGET_DIR would put the program where the kit does not look
        r = subprocess.run([cargo, "build", "--release", "--target-dir", str(crate / "target")], cwd=str(crate), capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=1800)
        fine, said = r.returncode == 0, r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        fine, said = False, str(e)
    if fine and not exe(name).is_file():
        fine, said = False, f"cargo ended well, but there is no {exe(name)}. Look for build.target in your cargo settings, and remove it"
    return name, fine, time.time() - began, said


def build(cargo, names, jobs):
    """Builds them, several at once. One that fails does not stop the others. Gives the names of those that failed"""
    jobs = max(1, min(jobs, len(names)))
    print(f"\nBuilding {len(names)} program{'s' if len(names) > 1 else ''}, {jobs} at once:")
    began, failed = time.time(), []
    with ThreadPoolExecutor(jobs) as pool:
        for done in as_completed([pool.submit(build_one, cargo, n) for n in names]):
            name, fine, seconds, said = done.result()
            print(f"  {'ok    ' if fine else 'FAILED'}  {name:10} {seconds:6.1f} s", flush=True)
            if not fine:
                failed.append((name, said))
    print(f"  {time.time() - began:.1f} s in all")
    for name, said in failed:
        print(f"\nnative/{name} did not build. To see it all: cargo build --release in {KIT / 'native' / name}")
        print("\n".join("    " + line for line in said.strip().splitlines()[-15:]))
    return sorted(name for name, _ in failed)


def triangles(glb):
    """How many triangles a .glb has, read from its text"""
    data = Path(glb).read_bytes()
    said = json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]].decode("utf-8"))
    return sum(said["accessors"][p.get("indices", p["attributes"]["POSITION"])]["count"] // 3 for m in said["meshes"] for p in m["primitives"] if p.get("mode", 4) == 4)


def picture(path):
    """A dark box on white paper, for sight to read"""
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    rows = b"".join(b"\0" + b"".join(b"\x28\x50\x90" if 40 <= x < 80 and 20 <= y < 100 else b"\xf0\xf0\xf0" for x in range(120)) for y in range(120))
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 120, 120, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def run(cmd, where, ask=None):
    """where: the folder it runs in, for what it leaves there (soft.py writes sheet.png)"""
    r = subprocess.run([str(c) for c in cmd], cwd=str(where), input=ask, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                       **({} if ask is not None else {"stdin": subprocess.DEVNULL}))
    return r.returncode, r.stdout, r.stderr


def smoke():
    """Uses what was built, in a folder apart. Gives the names of what did not work"""
    print("\nTrying what was built:")
    failed = []
    with tempfile.TemporaryDirectory(prefix="voxel forge ") as d:
        d = Path(d)
        model = d / "ranger.glb"

        def soft():
            code, out, err = run([sys.executable, KIT / "studio" / "soft.py", KIT / "examples" / "ranger.py", "--save", model], d)
            assert model.is_file(), (err or out)[-600:]
            n = triangles(model)
            assert n > 0, f"{model.name} has no triangles"
            return f"built examples/ranger.py: {n} triangles"

        def glance():
            code, out, err = run([exe("glance"), "check", model], d)
            assert code == 0, err[-600:]
            json.loads(out)
            return f"checked that .glb: {triangles(model)} triangles"

        def sight():
            picture(d / "box.png")
            code, out, err = run([exe("sight")], d, json.dumps({"op": "trace", "reference": str(d / "box.png"), "out": str(d / "sheet.png")}))
            assert code == 0 and json.loads(out)["ok"] and (d / "sheet.png").is_file(), (err or out)[-600:]
            return "read a picture"

        for name, test, needs in (("soft", soft, ("soft",)), ("glance", glance, ("soft", "glance")), ("sight", sight, ("sight",))):
            lack = [n for n in needs if not exe(n).is_file()] + (["soft"] if name == "glance" and "soft" in failed else [])
            if lack:
                print(f"  skipped  {name:8} {lack[0]} is not there")
                continue
            began = time.time()
            try:
                said, fine = test(), True
            except Exception as e:
                said, fine = f"{e}", False
                failed.append(name)
            print(f"  {'ok     ' if fine else 'FAILED '}  {name:8} {said} ({time.time() - began:.1f} s)")
    return failed


def connect(where):
    """How to connect each agent, as README.md and references/studio.md say it, with the folder of this copy"""
    windows = where == "windows"
    python = "python" if windows else "python3"
    studio = str(KIT / "studio" / "studio.py")
    quoted = f'"{studio}"' if windows else shlex.quote(studio)
    print(f"""
Connect the studio to your agent. Nothing was changed: run or copy what you need. /path/to/game is the folder of your Godot project.

Claude Code:
  claude mcp add godot-studio -- {python} {quoted} --project /path/to/game
  As a skill, the README clones the kit into ~/.claude/skills/godot-voxel-forge

Hermes, in ~/.hermes/config.yaml:
  mcp_servers:
    godot-studio:
      command: {python}
      args: [{json.dumps(studio)}, --project, /path/to/game]
  As a skill, the README clones the kit into ~/.hermes/skills/godot-voxel-forge

Codex:
  The README has no command for Codex. For other agents it says: a stdio MCP server with the command
  {python} {quoted} --project /path/to/game
  and tell them to read {KIT / 'SKILL.md'}""")


def main(words=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="only the report, builds nothing")
    p.add_argument("--only", action="append", metavar="NAME", help="only this program of native/")
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1, metavar="N", help="how many programs are built at once")
    a = p.parse_args(words)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")      # a console of Windows may not have all the letters of a path
    names = crates()
    if a.jobs < 1:
        p.error("--jobs has to be 1 or more")
    for n in a.only or []:
        if n not in names:
            p.error(f"there is no program {n}. There are: {', '.join(names)}")
    where = system()
    missing = report(where)
    if a.check:
        built = [n for n in names if exe(n).is_file()]
        print(f"\nBuilt: {', '.join(built) or 'none'}. Not built: {', '.join(n for n in names if n not in built) or 'none'}")
        print(f"\nMissing: {', '.join(missing)}. Get it as said above, and run this again" if missing else "\nNothing needed is missing")
        return 1 if missing else 0
    if missing:
        print(f"\nCannot build: {', '.join(missing)} is missing. Get it as said above, and run this again")
        return 1
    failed = build(find_cargo()[0], [n for n in names if not a.only or n in a.only], a.jobs)
    broken = smoke()
    connect(where)
    if failed or broken:
        print(f"\nNOT ALL IS READY.{' Did not build: ' + ', '.join(failed) + '.' if failed else ''}{' Did not work: ' + ', '.join(broken) + '.' if broken else ''}")
        return 1
    print("\nReady.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
