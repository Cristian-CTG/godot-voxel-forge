#!/usr/bin/env python3
"""The studio: lets an agent see and check 3D things in Godot without restarting it on every change.

As an MCP server (what agents use):   python3 studio.py [--project DIR]
By hand:                              python3 studio.py show TARGET [PIECE] [STATE] [--project DIR] [--view front] [--out sheet.png]

Only needs Python 3.9 and Godot 4.8. On Linux it draws inside a virtual screen if KWin or Xvfb are installed; otherwise a small window opens.
"""
import atexit, base64, json, os, secrets, shutil, signal, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
HOME = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "godot-voxel-forge"
WAIT = 90          # seconds before a request is given up and Godot is restarted
IDLE = 900         # seconds without requests before Godot is closed
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"""


class Trouble(Exception):
    pass


def godot():
    for name in (os.environ.get("GODOT"), "godot", "godot4"):
        if name and shutil.which(name):
            return shutil.which(name)
    raise Trouble("Godot was not found. Put it in the PATH or set the GODOT variable to its executable.")


def project_of(path):
    """The folder with project.godot, starting at path and going up."""
    at = Path(path).expanduser().resolve()
    for p in (at, *at.parents):
        if (p / "project.godot").is_file():
            return p
    raise Trouble(f"No project.godot in {at} or above it. Give the folder of the Godot project.")


def apart():
    """Its own settings and saves: neither the desktop nor the player's data are touched."""
    env = dict(os.environ)
    if sys.platform.startswith("linux"):
        for key, name in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data")):
            (HOME / name).mkdir(parents=True, exist_ok=True)
            env[key] = str(HOME / name)
    return env


class Studio:
    def __init__(self, project):
        self.project = project
        self.proc = self.line = None
        self.count = 0
        self.used = time.time()
        self.dir = Path(tempfile.mkdtemp(prefix="studio-"))

    def start(self):
        exe = godot()
        env = apart()
        if not (self.project / ".godot").is_dir():
            subprocess.run([exe, "--headless", "--path", str(self.project), "--import"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        env["STUDIO_KEY"] = key = secrets.token_hex(16)
        door = socket.create_server(("127.0.0.1", 0))
        door.settimeout(1)
        cmd = [exe, "--path", str(self.project), "--resolution", "64x64", "--disable-vsync", "--fixed-fps", "60", "--audio-driver", "Dummy", "-s", str(HERE / "studio.gd"), "--", str(door.getsockname()[1])]
        self.log = open(self.dir / "godot.log", "wb")
        self.proc = subprocess.Popen(self.screen(cmd, env), env=env, stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log, start_new_session=True)
        end = time.time() + 60
        while time.time() < end and self.proc.poll() is None:
            try:
                line, _ = door.accept()
            except socket.timeout:
                continue
            line.settimeout(5)
            self.line, self.rest = line, b""
            try:
                if json.loads(self.read()).get("hello") == key:
                    door.close()
                    return
            except (ValueError, OSError):
                pass
            line.close()      # someone else knocked
        door.close()
        self.stop()
        raise Trouble("Godot did not start:\n" + self.tail())

    def screen(self, cmd, env):
        """Where to draw. Everything ends when Godot ends, and Godot ends when this program does."""
        if not sys.platform.startswith("linux") or os.environ.get("STUDIO_SCREEN") == "window":
            return cmd
        if shutil.which("kwin_wayland") and shutil.which("dbus-run-session"):
            run, bus = self.dir / "run.sh", self.dir / "bus.conf"
            bus.write_text(BUS.replace("/tmp", str(self.dir)))
            words = " ".join("'" + a.replace("'", "'\\''") + "'" for a in [cmd[0], "--display-driver", "wayland", *cmd[1:]])
            run.write_text(f"#!/bin/sh\nexec {words}\n")
            run.chmod(0o700)
            return ["dbus-run-session", f"--config-file={bus}", "--", "kwin_wayland", "--virtual", "--width", "320", "--height", "240", "--no-lockscreen", "--socket", f"studio-{secrets.token_hex(6)}", "--exit-with-session", str(run)]
        if shutil.which("Xvfb") and shutil.which("xvfb-run"):
            return ["xvfb-run", "-a", cmd[0], "--display-driver", "x11", *cmd[1:]]
        if os.environ.get("STUDIO_SCREEN") == "hidden":
            raise Trouble("There is no virtual screen (KWin or Xvfb), and STUDIO_SCREEN=hidden forbids opening a window.")
        return cmd

    def read(self):
        while b"\n" not in self.rest:
            got = self.line.recv(65536)
            if not got:
                raise OSError("Godot closed")
            self.rest += got
        out, self.rest = self.rest.split(b"\n", 1)
        return out

    def ask(self, what, again=True):
        self.used = time.time()
        if self.proc is None or self.proc.poll() is not None:
            self.start()
            what["_new"] = True
        self.count += 1
        what = {**what, "id": self.count, "out": str(self.dir / f"{self.count % 8}.png")}
        try:
            self.line.settimeout(WAIT)
            self.line.sendall(json.dumps(what).encode() + b"\n")
            got = json.loads(self.read())
        except (OSError, ValueError) as e:
            tail = self.tail()
            self.stop()
            if again:
                return self.ask(what, False)
            raise Trouble(f"Godot stopped answering twice ({e}). An endless loop in the piece is the usual cause. Last lines:\n{tail}")
        if not got["ok"] and got.get("swapped") and again:      # code replaced while running can leave remains
            self.stop()
            return self.ask(what, False)
        return got

    def tail(self):
        try:
            return "\n".join((self.dir / "godot.log").read_text(errors="replace").splitlines()[-12:])
        except OSError:
            return ""

    def stop(self):
        if self.line:
            self.line.close()
            self.line = None
        if self.proc and self.proc.poll() is None:
            for sig in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
                try:
                    os.killpg(self.proc.pid, sig) if hasattr(os, "killpg") else self.proc.terminate()
                    self.proc.wait(3)
                    break
                except subprocess.TimeoutExpired:
                    continue
                except ProcessLookupError:
                    break
        self.proc = None

    def end(self):
        self.stop()
        shutil.rmtree(self.dir, ignore_errors=True)


SHOW = """See a 3D thing in Godot and check it. Returns one picture (front, left, back and 3/4 view, with rulers in real units) and what to fix, with coordinates that are also circled in the picture. Edit the file and call again: code is reloaded, and it answers in well under a second.
Any style works: voxel, low poly, smooth or imported. target can be a library (.gd with `const LIST := {name: {"states": [...]}}` and `static func make(name, state) -> Node3D`), a script that extends Node3D, a scene (.tscn) or a model (.glb, .gltf). A library without `piece` shows all its pieces."""
REF = {"reference": {"type": "string", "description": "Path of the picture"},
       "tall": {"type": "number", "description": "Real height of the figure, in metres. The most useful thing you can give"},
       "wide": {"type": "number", "description": "Real width, if the height is not known"},
       "figure": {"type": "integer", "description": "Which one, from the left, if the picture has several"},
       "crop": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "Part of the picture to use: left, top, right, bottom, from 0 to 1"},
       "limit": {"type": "number", "description": "How much the background may change between neighbouring pixels (9). Lower it if part of the figure is lost; raise it if shadow is taken for figure"}}
TOOLS = [
    {"name": "show", "description": SHOW, "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "target": {"type": "string", "description": "res:// path, path inside the project, or absolute path"},
        "piece": {"type": "string", "description": "Piece of a library. Empty: all of them"},
        "state": {"type": "string"},
        "view": {"type": "string", "enum": ["sheet", "front", "back", "left", "right", "top", "iso", "iso_back", "parts", "read", "before", "camera"], "description": "sheet: four views. parts: each part with its colour and a letter, plus a table of sizes and contacts. read: outline, greys and seen from afar. before: previous version next to the new one. camera: through the scene's own camera"},
        "mode": {"type": "string", "enum": ["shaded", "wire", "clay"], "description": "clay hides the colours, to judge the shape"},
        "focus": {"description": "Close-up: name of a part, or [x, y, z, radius] in metres", "anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}]},
        "reference": {"type": "string", "description": "Image to put next to the piece"},
        "times": {"type": "array", "items": {"type": "number"}, "maxItems": 9, "description": "Seconds at which to photograph something that moves, e.g. [0, 0.2, 0.4]"},
        "set": {"type": "object", "description": "Properties of the root node to change first, e.g. {\"speed\": 0.75}"},
        "light": {"type": "string", "enum": ["studio", "own", "night"], "description": "night: dark, with ground, to judge what the piece lights up. own: only the lights of the scene. It is chosen alone if the scene brings its environment"},
        "top": {"type": "boolean", "description": "Add the top view to the sheet"},
        "project": {"type": "string", "description": "Folder of the Godot project, if it was not given when starting"}}}},
    {"name": "trace", "description": "Read a reference picture as numbers before modelling from it: real proportions of the outline at each height, symmetry and main colours with their place, plus the picture with a measured grid on top. Needs a plain background. Do not guess proportions by eye: use this.", "inputSchema": {"type": "object", "required": ["reference"], "properties": {**REF, "project": {"type": "string"}}}},
    {"name": "compare", "description": "Put a piece against its reference and say, in centimetres and by height, where the outline differs. Use the same view as the picture: front, left (its left side), right, back, top; or fit, which finds the camera of a 3/4 or perspective picture.", "inputSchema": {"type": "object", "required": ["target", "reference"], "properties": {
        "target": {"type": "string"}, "piece": {"type": "string"}, "state": {"type": "string"}, "view": {"type": "string", "enum": ["front", "back", "left", "right", "top", "fit"]}, **REF, "project": {"type": "string"}}}},
    {"name": "weigh", "description": "Find what makes a Godot scene slow without being noticed: things that never stop moving and wake shadows, and faces that could be joined. Takes a few seconds.", "inputSchema": {"type": "object", "required": ["scene"], "properties": {
        "scene": {"type": "string", "description": "res:// path of a .tscn"}, "all": {"type": "boolean", "description": "Also list the heaviest and densest meshes"}, "project": {"type": "string"}}}},
    {"name": "guide", "description": "How to make things: start (the steps), method (how to design and how to look), picture (how to work from a reference), pieces (voxel functions, materials, mistakes), characters, styles (low poly, smooth and imported models), optimize.", "inputSchema": {"type": "object", "required": ["topic"], "properties": {"topic": {"type": "string", "enum": ["start", "method", "picture", "pieces", "characters", "styles", "optimize"]}}}}]


class Server:
    def __init__(self, project=None):
        self.default = project
        self.studios = {}
        self.lock = threading.Lock()
        threading.Thread(target=self.rest, daemon=True).start()
        atexit.register(self.end)

    def end(self):
        for s in self.studios.values():
            s.end()

    def rest(self):
        while True:
            time.sleep(30)
            with self.lock:
                for s in self.studios.values():
                    if s.proc and time.time() - s.used > IDLE:
                        s.stop()

    def project(self, args):
        given = args.pop("project", None) or self.default
        target = args.get("target", "")
        if not given and os.path.isabs(target):
            return project_of(target)
        return project_of(given or os.getcwd())

    def call(self, name, args):
        """(text, picture or None, ok)"""
        args = dict(args)
        if name == "guide":
            topic = args.get("topic", "start")
            files = {"start": KIT / "SKILL.md", **{p.stem: p for p in (KIT / "references").glob("*.md")}}
            if topic not in files:
                raise Trouble("Topics: " + ", ".join(files))
            return files[topic].read_text(encoding="utf-8"), None, True
        project = self.project(args)
        if name == "weigh":
            env = apart()
            cmd = [godot(), "--headless", "--path", str(project), "--fixed-fps", "60", "-s", str(KIT / "project/voxel_forge/heavy_check.gd"), "--", args["scene"]] + (["all"] if args.get("all") else [])
            r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
            keep = [l for l in (r.stdout + r.stderr).splitlines() if l.strip() and not l.startswith(("Godot Engine", "WARNING", "   at: ("))]
            return "\n".join(keep[:80]), None, "WEIGHT: OK" in r.stdout
        if name not in ("show", "trace", "compare"):
            raise Trouble(f"Unknown tool: {name}")
        args["op"] = name
        for k in ("target", "reference"):      # a path inside the project, however it was written
            p = args.get(k)
            if p and not p.startswith("res://"):
                full = Path(p).expanduser()
                full = full if full.is_absolute() else project / p
                args[k] = "res://" + full.resolve().relative_to(project).as_posix() if full.resolve().is_relative_to(project) else str(full.resolve())
        with self.lock:
            if project not in self.studios:
                self.studios[project] = Studio(project)
            s = self.studios[project]
            t = time.time()
            got = s.ask({k: v for k, v in args.items() if v is not None})
            text = got["text"] + f"\n({time.time() - t:.1f} s)"
            pic = Path(got["image"]).read_bytes() if got.get("image") and Path(got["image"]).is_file() else None
        return text, pic, got["ok"]


def serve(server):
    out = sys.stdout
    sys.stdout = sys.stderr      # nothing but the protocol may be written there

    def send(d):
        out.write(json.dumps(d) + "\n")
        out.flush()

    for raw in sys.stdin:
        try:
            m = json.loads(raw)
        except ValueError:
            continue
        if "id" not in m or "method" not in m:
            continue
        what, a = m["method"], m.get("params") or {}
        if what == "initialize":
            result = {"protocolVersion": a.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "godot-studio", "version": "2.0.0"}, "instructions": "Call guide(start) before making anything. Then edit files and call show after every change."}
        elif what == "tools/list":
            result = {"tools": TOOLS}
        elif what == "ping":
            result = {}
        elif what == "tools/call":
            try:
                text, pic, ok = server.call(a.get("name"), a.get("arguments") or {})
                result = {"content": [{"type": "text", "text": text}], "isError": not ok}
                if pic:
                    result["content"].append({"type": "image", "data": base64.b64encode(pic).decode(), "mimeType": "image/png"})
            except Exception as e:      # the server must survive any request
                result = {"content": [{"type": "text", "text": str(e) if isinstance(e, Trouble) else f"{type(e).__name__}: {e}"}], "isError": True}
        else:
            send({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": f"Unknown method: {what}"}})
            continue
        send({"jsonrpc": "2.0", "id": m["id"], "result": result})


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", nargs="*", help="show TARGET [PIECE] [STATE]; trace PICTURE; compare TARGET [PIECE] [STATE] --reference PICTURE; weigh SCENE. Nothing: MCP server")
    p.add_argument("--project")
    p.add_argument("--view")
    p.add_argument("--mode", default="shaded")
    p.add_argument("--reference")
    p.add_argument("--focus", nargs="+", help="name of a part, or X Y Z RADIUS")
    p.add_argument("--light", choices=("studio", "own", "night"))
    p.add_argument("--set", help='properties of the root node, as JSON: {"speed": 0.75}')
    p.add_argument("--top", action="store_true", help="add the top view")
    p.add_argument("--tall", type=float, help="real height of the reference, in metres")
    p.add_argument("--wide", type=float, help="real width of the reference")
    p.add_argument("--figure", type=int, help="which figure of the reference, from the left")
    p.add_argument("--crop", nargs=4, type=float, help="part of the reference: left top right bottom, 0 to 1")
    p.add_argument("--limit", type=float, help="how much the background may change between neighbouring pixels (9)")
    p.add_argument("--times", nargs="+", type=float)
    p.add_argument("--out", default="sheet.png")
    a = p.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    server = Server(a.project)
    if not a.what:
        return serve(server)
    names = dict(zip(("target", "piece", "state") if a.what[0] == "show" else ("scene",), a.what[1:]))
    if a.what[0] == "show":
        focus = a.focus if a.focus is None or len(a.focus) == 1 else [float(x) for x in a.focus]
        names.update({k: v for k, v in (("view", a.view or "sheet"), ("mode", a.mode), ("reference", a.reference), ("focus", focus[0] if focus and len(focus) == 1 else focus), ("times", a.times), ("light", a.light), ("set", json.loads(a.set) if a.set else None), ("top", a.top)) if v})
    elif a.what[0] in ("trace", "compare"):
        names = dict(zip(("reference",) if a.what[0] == "trace" else ("target", "piece", "state"), a.what[1:]))
        names.update({k: v for k, v in (("reference", a.reference), ("view", a.view if a.what[0] == "compare" else None), ("tall", a.tall), ("wide", a.wide), ("figure", a.figure), ("crop", a.crop), ("limit", a.limit)) if v})
    try:
        text, pic, ok = server.call(a.what[0], names)
    except (Trouble, KeyError) as e:
        sys.exit(str(e))
    print(text)
    if pic:
        Path(a.out).write_bytes(pic)
        print(f"Picture: {a.out}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
