#!/usr/bin/env python3
"""The studio: lets an agent see and check 3D things in Godot without restarting it on every change.

As an MCP server (what agents use):   python3 studio.py [--project DIR]
By hand:                              python3 studio.py show TARGET [PIECE] [STATE] [--project DIR] [--view front] [--out sheet.png]

Needs Python 3.9. Godot 4.8 is needed to see scenes and GDScript; references/studio.md says what works without it. On Linux it draws inside a virtual screen if KWin or Xvfb are installed; otherwise a small window opens.
"""
import atexit, base64, hashlib, json, math, os, re, secrets, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cameras
import glance
import measure
KIT = HERE.parent
def cache():
    """Where what can be made again is kept. A service may have no home: then, the folder for temporary files"""
    try:
        return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    except RuntimeError:
        return Path(tempfile.gettempdir())


HOME = cache() / "godot-voxel-forge"
WAIT = 90          # seconds before a request is given up and Godot is restarted
IDLE = 900         # seconds without requests before Godot is closed
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"""


class Trouble(Exception):
    pass


def godot():
    given = os.environ.get("GODOT")
    if given and not shutil.which(given):
        raise Trouble(f"GODOT is {given}, and there is no program there. Correct it, or unset it to use the godot of the PATH")
    for name in (given, "godot", "godot4"):
        if name and shutil.which(name):
            return shutil.which(name)
    raise Trouble("Godot was not found. Put it in the PATH or set the GODOT variable to its executable.")


def has_godot():
    try:
        return bool(godot())
    except Trouble:
        return False


# what each tool can do without Godot, said when Godot is asked for and is not there
WAY_OUT = {
    "show": "Only Godot opens this file. Without it, show takes a .glb (native/glance) or a piece written in .json (native/forge): export your mesh as .glb, or write the piece in JSON (guide export)",
    "critique": "Only Godot opens this file. Without it, critique takes a .glb or a piece written in .json",
    "compare": "Only Godot opens this file. Without it, compare takes a .glb or a piece written in .json",
    "voxelize": "Only Godot opens this file. Without it, voxelize takes a .glb or a .gltf: export the mesh to one of them",
    "simplify": "A .gd piece is a program that only Godot runs. Without it, simplify takes a piece written in .json (guide export)",
    "export": "A .gd piece is a program that only Godot runs. Without it: write the piece in JSON (guide export)",
    "view": "A .gd piece is a program that only Godot runs. Without it: write the piece in JSON (guide export), or give a .glb",
    "weigh": "weigh checks a scene running in Godot, and nothing else can do that. Without Godot, show of a .glb tells its triangles, its materials and what flickers",
}


def need_godot(tool):
    """Stops before Godot is asked for, and says what to do without it"""
    try:
        godot()
    except Trouble as e:
        raise Trouble(f"{e}. {WAY_OUT[tool]}".replace("..", "."))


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


def screened(cmd, room, size=(320, 240)):
    """Where to draw. Everything ends when Godot ends, and Godot ends when this program does."""
    if not sys.platform.startswith("linux") or os.environ.get("STUDIO_SCREEN") == "window":
        return cmd
    if shutil.which("kwin_wayland") and shutil.which("dbus-run-session"):
        run, bus = room / "run.sh", room / "bus.conf"
        short = room if len(str(room)) < 80 else os.environ.get("XDG_RUNTIME_DIR") or "/tmp"      # the name of a socket has 108 letters at most
        bus.write_text(BUS.replace("/tmp", str(short)))
        words = " ".join("'" + a.replace("'", "'\\''") + "'" for a in [cmd[0], "--display-driver", "wayland", *cmd[1:]])
        run.write_text(f"#!/bin/sh\nexec {words}\n")
        run.chmod(0o700)
        return ["dbus-run-session", f"--config-file={bus}", "--", "kwin_wayland", "--virtual", "--width", str(size[0]), "--height", str(size[1]), "--no-lockscreen", "--socket", f"studio-{secrets.token_hex(6)}", "--exit-with-session", str(run)]
    if shutil.which("Xvfb") and shutil.which("xvfb-run"):
        return ["xvfb-run", "-a", cmd[0], "--display-driver", "x11", *cmd[1:]]
    if os.environ.get("STUDIO_SCREEN") == "hidden":
        raise Trouble("There is no virtual screen (KWin or Xvfb), and STUDIO_SCREEN=hidden forbids opening a window.")
    return cmd


class Studio:
    def __init__(self, project):
        self.project = project
        self.proc = self.line = None
        self.count = 0
        self.used = time.time()
        self.dir = Path(tempfile.mkdtemp(prefix="studio-"))

    def start(self):
        for wait in (3, 10, 20, None):      # another program can hold the whole graphics card for a moment
            try:
                return self.start_once()
            except Trouble as e:
                if "Couldn't create Vulkan device" not in str(e) + self.tail(200):
                    raise
                if wait is None:
                    raise Trouble("The graphics card did not let Godot in, four times. It is not your piece: another program is using it (a game, a model of AI). Look at nvidia-smi, wait, and ask again. Do not close what is not yours")
                time.sleep(wait)

    def start_once(self):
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
        return screened(cmd, self.dir)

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

    def tail(self, many=12):
        try:
            return "\n".join((self.dir / "godot.log").read_text(errors="replace").splitlines()[-many:])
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
Any style works: voxel, low poly, smooth or imported. target can be a library (.gd with `const LIST := {name: {"states": [...]}}` and `static func make(name, state) -> Node3D`), a script that extends Node3D, a scene (.tscn) or a model (.glb, .gltf). A library without `piece` shows all its pieces. Opening a scene runs its scripts."""
ZONE = {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "Only this part, larger: left, top, right, bottom, in pixels of the picture"}
REF = {"reference": {"type": "string", "description": "Path of the picture"},
       "tall": {"type": "number", "description": "Real height of the figure, in metres. The most useful thing you can give"},
       "wide": {"type": "number", "description": "Real width, if the height is not known"},
       "figure": {"type": "integer", "description": "Which one, from the left, if the picture has several"},
       "crop": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "Part of the picture to use: left, top, right, bottom, from 0 to 1"},
       "limit": {"type": "number", "description": "How much the background may change between neighbouring pixels (9). Lower it if part of the figure is lost; raise it if shadow is taken for figure"}}
ENGINE = {"type": "string", "enum": ["glance", "godot"], "description": "Only for a .glb: who takes the photos. Without it, glance (native/glance, without Godot) if it is built and has what is asked, and Godot if not"}
PARTS = ("lower", "torso", "leg")      # those of studio/edit.py
TOOLS = [
    {"name": "show", "description": SHOW, "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "target": {"type": "string", "description": "res:// path, path inside the project, or absolute path"},
        "piece": {"type": "string", "description": "Piece of a library. Empty: all of them"},
        "state": {"type": "string"},
        "view": {"type": "string", "enum": ["sheet", "front", "back", "left", "right", "top", "iso", "iso_back", "parts", "weight", "lighter", "read", "joints", "before", "camera"], "description": "sheet: four views. lighter: the piece as it is and with its flat faces joined by the native program, side by side, with the triangles of each. parts: each part with its colour and a letter, plus a table of sizes and contacts. weight: where the triangles are, shape by shape, with the mesh drawn as lines, and what could be drawn instead of modelled. read: outline, greys and seen from afar. joints: a character with Skeleton3D, each joint bent, and which ones open. before: previous version next to the new one. camera: through the scene's own camera"},
        "mode": {"type": "string", "enum": ["shaded", "wire", "clay"], "description": "clay hides the colours, to judge the shape"},
        "focus": {"description": "Close-up: name of a part, or [x, y, z, radius] in metres", "anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}]},
        "reference": {"type": "string", "description": "Image to put next to the piece"},
        "times": {"type": "array", "items": {"type": "number"}, "maxItems": 9, "description": "Seconds at which to photograph something that moves, e.g. [0, 0.2, 0.4]"},
        "only": {"type": "array", "items": {"type": "string"}, "description": "Only these parts, by the start of their name: for a picture that shows a head and not the whole body"}, 
        "clip": {"type": "string", "description": "Name of an animation of the character: six moments of it, and whether the feet sink"},
        "set": {"type": "object", "description": "Properties of the root node to change first, e.g. {\"speed\": 0.75}"},
        "light": {"type": "string", "enum": ["studio", "own", "night"], "description": "night: dark, with ground, to judge what the piece lights up. own: only the lights of the scene. It is chosen alone if the scene brings its environment"},
        "top": {"type": "boolean", "description": "Add the top view to the sheet"},
        "smooth": {"type": "number", "description": "Only for view lighter: degrees that the faces of two neighbours may lean apart and still be joined. 0 changes nothing visible; round shapes need up to 50, and the light then turns from corner to corner"},
        "uv": {"type": "number", "description": "Only for view lighter: how far, in cubes, the drawing of two neighbours may be from continuing exactly. Rods need .08"},
        "engine": ENGINE, "project": {"type": "string", "description": "Folder of the Godot project, if it was not given when starting. A .glb or a .json need none"}}}},
    {"name": "trace", "description": "Read a reference picture as numbers before modelling from it: real proportions of the outline at each height, symmetry and main colours with their place, plus the picture with a measured grid on top. Needs a plain background. Do not guess proportions by eye: use this.", "inputSchema": {"type": "object", "required": ["reference"], "properties": {**REF, "project": {"type": "string"}}}},
    {"name": "look", "description": "See one or up to four reference pictures large, with a grid in their own pixels. Use it with zone to look closely at one area at a time and to read the pixel of a corner before giving it to camera. Look at small zones: details are missed in the whole picture.", "inputSchema": {"type": "object", "required": ["pictures"], "properties": {
        "pictures": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 4}, "zone": ZONE, "project": {"type": "string"}}}},
    {"name": "measure", "description": "The measures of a thing from ONE 3/4 picture, before building it. You only point at corners and say along which axis the edge between two of them runs: you never guess a coordinate. It finds from where it is seen, gives every corner in metres, says which edge or corner is wrong, and leaves the camera ready for compare and critique. Read the pixels first with look.", "inputSchema": {"type": "object", "required": ["reference"], "properties": {
        "reference": {"type": "string"}, "points": {"type": "object", "description": "{\"foot\": [405, 901], \"post top\": [405, 400]}: corners in pixels of the picture. null removes one"},
        "edges": {"type": "array", "items": {"type": "array"}, "description": "[[\"foot\", \"post top\", \"y\"], ...]: from one corner to another, along x (across the front of the thing), y (up) or z (between its back and its front). Only straight edges parallel to an axis: not slopes. At least two along x and two along z, far from each other. null as axis removes one. They can be imaginary: from the foot of a post to the foot of the next one. A name that is not in points is a corner that is not seen: use it to link, for example [foot, under, y] and [wheel bottom, under, x], with under in ground"},
        "ground": {"type": "array", "items": {"type": "string"}, "description": "Corners that touch the ground"}, "middle": {"type": "object", "description": "{\"flag tip\": \"xz\", \"ridge front\": \"x\"}: corners with no edge to the others, that are in the middle of the thing in that axis"},
        "mirror": {"type": "array", "items": {"type": "array"}, "description": "[[\"post L top\", \"post R top\"]]: pairs at the same distance from the middle. They put x = 0 in the true middle"},
        "from": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2, "description": "The first time: from where it is seen, roughly. [turn, height] in degrees. Turn: 0 its front; 90 its left side; -90 its right side. If you see its front on the left of the picture and its left side on the right, about 45; if its front is on the right, about -45. Height: 0 level, 90 from above; a usual game picture, 30"},
        "tall": {"type": "number", "description": "The first time: real height in metres of the highest corner marked"}, "zone": ZONE, "fresh": {"type": "boolean", "description": "Forget the earlier marks of this picture"}, "project": {"type": "string"}}}},
    {"name": "camera", "description": "Find from where each reference picture was taken, and where in space the points marked on it are. Needed for 3/4 or perspective pictures and for several angles of the same thing. Give for each picture: points {name: [x, y]} in its pixels, with the SAME name for the same corner in every picture; and axes, straight edges known to run along x (to the left of the thing), y (up) or z (to its front), each as [x1, y1, x2, y2] from its smaller to its larger coordinate, 2 or 3 per axis. For a flat drawing give view instead of axes. known fixes the scale: at least two points with real metres. It answers with each camera, each point as x, y, z with its margin, and the marks that do not fit. Marks are kept: call again with only what is new or corrected (null removes a point). Afterwards compare uses these cameras.", "inputSchema": {"type": "object", "required": ["pictures"], "properties": {
        "pictures": {"type": "array", "minItems": 1, "maxItems": 6, "items": {"type": "object", "required": ["reference"], "properties": {
            "reference": {"type": "string"}, "points": {"type": "object", "description": "{\"hat corner\": [231, 143]}"},
            "axes": {"type": "object", "description": "{\"x\": [[x1, y1, x2, y2]], \"y\": [...], \"z\": [...]}"},
            "view": {"type": "string", "enum": ["front", "left", "right", "back", "top", "free"], "description": "Only for flat drawings seen straight"}}}},
        "known": {"type": "object", "description": "{name: [x, y, z]} in metres, in the coordinates of YOUR piece (where that corner is in your model, or will be), null for what is not known. A point in the middle of a symmetric thing has x = 0: [0, null, null]"},
        "mirror": {"type": "array", "items": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}, "description": "Pairs that are the same on both sides: [[\"ear L\", \"ear R\"]]. With a single picture this is what gives the depth"},
        "fresh": {"type": "boolean", "description": "Forget the earlier marks of these pictures"}, "project": {"type": "string"}}}},
    {"name": "compare", "description": "Put a piece against its reference and say where they differ. A .glb or a piece .json needs no Godot: only its outline is compared (use critique for the rest). If camera was used on the picture, the piece is seen through that same camera: it gives how much of the outline and of the inside match, the zones that differ in pixels, the colour that each part should have without the light of the picture, and the edges of the piece drawn over the reference. references: several angles at once. zone: one area, larger. Without a camera: only the outline, from the same view as the picture: front, left (its left side), right, back, top; or fit, which guesses the camera.", "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "references": {"type": "array", "items": {"type": "string"}, "maxItems": 3, "description": "Several pictures with their camera found"}, "zone": ZONE,
        "target": {"type": "string"}, "piece": {"type": "string"}, "state": {"type": "string"}, "view": {"type": "string", "enum": ["front", "back", "left", "right", "top", "fit"]}, **REF, "engine": ENGINE, "project": {"type": "string"}}}},
    {"name": "blueprint", "description": "Turns flat views of one thing (front, side, top: a sheet, a blueprint) into cubes by itself: finds the size of the cube, matches the views to each other and gives the body that fits them all, each view written in letters, and a file that cubes.gd reads (read). Do this BEFORE reading corners by eye and typing numbers. It says when the views contradict each other and when the picture has no clean grid. It cannot see hollows that no outline shows.", "inputSchema": {"type": "object", "required": ["reference", "views"], "properties": {
        "reference": {"type": "string"}, "views": {"type": "object", "description": "Each flat view and its rectangle in pixels [x0, y0, x1, y1], with some background around and no letters. Names: front, back, left (its head points to the left of the picture), right, top (head down), top_head_up, top_head_left, top_head_right. Example: {\"front\": [74, 76, 888, 700], \"left\": [952, 76, 1766, 700]}"},
        "cube": {"type": "number", "description": "Size of the cube in pixels, if you know it: width of the thing / cubes that you count"}, "split": {"type": "integer", "description": "2: reads half cubes, for faces"}, "mirror": {"type": "boolean", "description": "Its two halves are equal. Default true"},
        "unit": {"type": "number", "description": "Metres of each cube in the file. Default .03"}, "save": {"type": "string", "description": "File to write, .json"}, "project": {"type": "string"}}}},
    {"name": "simplify", "description": "Turns a piece made of many cubes (cubes.gd, or written in .json) into a few boxes with a small drawing, as in Minecraft models: for seeing it from afar, for crowds or for weak machines. It looks for the boxes that explain most of its shape, keeps both halves equal, bakes colours and lights, and saves a scene with the same skeleton and animations. The original does not change. From a .json it needs no Godot (native/simplify and native/forge) and saves a .json and a .glb. Takes 5 to 40 seconds.", "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "target": {"type": "string"}, "piece": {"type": "string"}, "state": {"type": "string", "description": "The state with its parts loose, not joined"}, "boxes": {"type": "integer", "description": "How many at most. Without it, the fewest that keep 95 % of the outline"},
        "keep": {"type": "array", "items": {"type": "string"}, "description": "Parts that deserve more boxes, by the start of their name: head, horns, hand"}, "save": {"type": "string", "description": "Scene to write, .scn. From a .json piece: the .json to write, its .glb goes next to it"}, "project": {"type": "string"}}}},
    {"name": "critique", "description": "The strictest look at a piece against a picture, or against one panel of a sheet of details (zone). It finds the exact framing by itself, photographs the piece in it and says where they differ and in what: shape, colour, light, small lights (eyes, runes) and fine detail, zone by zone, enlarged in pairs. Call it again after each change: it keeps the framing and says whether you got closer. For the light of the scene to count, give as target a scene or a piece with its own WorldEnvironment. The first time takes 15 to 90 seconds and downloads a vision model of 88 MB; needs uv.", "inputSchema": {"type": "object", "required": ["target", "reference"], "properties": {
        "target": {"type": "string"}, "piece": {"type": "string"}, "state": {"type": "string"}, "reference": {"type": "string"}, "zone": ZONE, "only": {"type": "array", "items": {"type": "string"}, "description": "Only these parts, by the start of their name: for a picture that shows a head and not the whole body"}, 
        "from": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2, "description": "The first time: from where the picture is seen, roughly, in degrees. [turn, height]. Turn: 0 you see its front; 90, its left side (its head points to the left of the picture); -90, its right side (it points to the right); 180, its back. Height: 0 level, 90 from above. A wrong side cannot be repaired: look at where the head points"},
        "light": {"type": "string", "enum": ["picture", "again", "studio"], "description": "picture (default): finds the light of the picture once, remembers it and puts it on yours. again: finds it again, after repainting a lot. studio: neutral light. A piece with its own WorldEnvironment always keeps its own"},
        "flat": {"type": "boolean", "description": "The first time: the picture is an exact flat view (front, side, top) and from is its exact angle. Only size and place are looked for"},
        "focus": {"description": "The first time, if the picture shows only one part: its name (as in show), or [x, y, z, size] in metres", "type": ["string", "array"]}, "engine": ENGINE, "project": {"type": "string"}}}},
    {"name": "voxelize", "description": "Turns any mesh (.glb, .gltf, .obj, a scene or a piece) into cubes: a model made by Blender, Tripo or TRELLIS becomes a draft of volume for a voxel piece, with its colours. Gives a scene and a file that cubes.gd reads (read). A .glb or .gltf needs no Godot: without it, or with save ending in .glb, it writes a .glb of the cubes instead of the scene. Use it when the shape is round or hard to describe in boxes: hair, a backpack, an animal. Then group its steps and split it in parts. Needs native/voxelize built (Rust).", "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "target": {"type": "string", "description": "The mesh: .glb, .gltf, .obj, .tscn, .scn, or a library .gd"}, "piece": {"type": "string"}, "state": {"type": "string"}, "only": {"type": "array", "items": {"type": "string"}, "description": "Only these parts, by the start of their name"},
        "cubes": {"type": "number", "description": "How many cubes tall (64). Measure it in your picture or use the size of the cubes of your scene", "minimum": 2, "maximum": 190}, "colours": {"type": "integer", "description": "How many colours at most (12). Few: large clean faces", "minimum": 1, "maximum": 62},
        "mirror": {"type": "boolean", "description": "Both halves equal, copied from its left (+x)"}, "turn": {"type": "number", "description": "Degrees around y, if it does not face +z"}, "save": {"type": "string", "description": "res:// path of the scene, .scn. Without Godot (a .glb or .gltf), a .glb"}, "engine": {"type": "string", "enum": ["glance", "godot"], "description": "Only for a .glb or .gltf: who reads the mesh. Without it, Godot if it is there and the folder is a project, and glance if not"}, "project": {"type": "string"}}}},
    {"name": "export", "description": "Takes a piece made of cubes to any engine, as .glb: Godot, Roblox, Unity, Unreal, Blender or the web, with its skeleton, clips, expressions and wear in one drawing. Joins faces of different colours, so it has fewer triangles with the same shape. A piece written in JSON (guide export) needs no Godot at all. With levels, one lighter file for each distance.", "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "target": {"type": "string", "description": "A library .gd made with cubes.gd, or a piece .json"}, "piece": {"type": "string"}, "state": {"type": "string"},
        "to": {"type": "string", "enum": ["godot", "roblox", "unity", "unreal", "blender", "web"], "description": "godot if it is not said. roblox: meshes of 20000 triangles at most and a larger drawing, because it blurs it"},
        "levels": {"type": "array", "items": {"type": "integer"}, "description": "Boxes of each level of distance, from near to far: [385, 180, 95]"}, "keep": {"type": "array", "items": {"type": "string"}, "description": "Parts that deserve more boxes in those levels"},
        "loose": {"type": "boolean", "description": "One mesh for each part, instead of one for all"}, "scale": {"type": "number", "description": "Units of the game in a metre (1)"}, "texel": {"type": "integer", "description": "Pixels for each cube in the drawing", "minimum": 1, "maximum": 16},
        "save": {"type": "string", "description": "Where, ending in .glb"}, "project": {"type": "string"}}}},
    {"name": "view", "description": "Writes one page with the piece inside, for the person to see it in any browser: turn it, play its clips and expressions, spread its parts, see it as clay or mesh, next to its reference, and go to each fault. It needs no engine to open. For pieces made of cubes.", "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "target": {"type": "string", "description": "A piece .json, a library .gd made with cubes.gd, or any .glb with one material (its faults are not measured)"}, "piece": {"type": "string"}, "state": {"type": "string", "description": "The one that has its parts loose"}, "reference": {"type": "string", "description": "Its picture, to have both side by side"},
        "save": {"type": "string", "description": "Where, ending in .html"}, "project": {"type": "string"}}}},
    {"name": "soft", "description": "Builds a character or a thing with skin from a Python file, in low poly or as a cartoon with a line of ink, with skeleton, clips and expressions, and writes a .glb. For what cubes and hard parts cannot do. It takes less than a second, and needs no Godot. guide(soft) says how to write the file, and also: parts learnt step by step (step), points moved by hand (the edit tool) and a body from a drawing (soft.fit, Person(sheet=...)): read it first. Returns photos and what to fix.", "inputSchema": {"type": "object", "required": ["target"], "properties": {
        "target": {"type": "string", "description": "The .py of the piece. Start from examples/gnome.py of the kit"}, "style": {"type": "string", "enum": ["toon", "lowpoly"], "description": "The same file serves for both. Without it, the STYLE of the piece"},
        "look": {"type": "string", "enum": ["sheet", "head", "looks", "clips", "joints", "faults"], "description": "sheet: four sides. head: every 30 degrees and from above, with and without hat: do it before showing anyone a face. looks: expressions. clips: eight moments of each. joints: each joint of arms and legs when it bends most, from two sides. faults: a close photo of each place where a part goes through another in a clip, the worst first"}, "clip": {"type": "string", "description": "Only this clip"}, "near": {"type": "string", "description": "With clip: a bone, such as UpperArm.L, seen from near in each moment and from three sides"},
        "save": {"type": "string", "description": "Where, ending in .glb. Without it, it only looks, with a smaller drawing"}, "size": {"type": "integer", "description": "Pixels of the drawing: 512, 1024, 2048 or 4096"}, "fine": {"type": "number", "minimum": 0, "description": "Millimetres that the shape may change to save triangles; joints and expressions are not touched. Without it, 2 for each metre of height, which is not seen. Raise it for what is seen small or from far, and look. 0: as it was written"}, "library": {"type": "string", "description": "A .glb with clips of a humanoid, for the clips of the piece that say from"},
        "still": {"type": "boolean", "description": "Without clips, while the shape is being made"}, "step": {"type": "integer", "minimum": 1, "description": "Stop a part at this step, to learn or check it: for a piece that reads STEP, as examples/parts/torso.py (12 steps), leg.py (8) and lower.py (7). The answer says what the step does"}, "project": {"type": "string"}}}},
    {"name": "edit", "description": "For a PERSON to move by hand the points of a part of soft.parts (lower, torso, leg), in a page of the browser. It writes the page and gives the command that serves it: run that command in a terminal of its own (it does not end until it is stopped) or give it to the person. What is saved goes to soft/tweaks/PART.json, and soft uses it from then on. It needs no engine.", "inputSchema": {"type": "object", "properties": {
        "part": {"type": "string", "enum": list(PARTS), "description": "lower if it is not said: trunk and legs"}, "port": {"type": "integer", "description": "8765 if it is not said"}, "save": {"type": "string", "description": "The page to write, ending in .html"}, "project": {"type": "string", "description": "Folder where the page goes"}}}},
    {"name": "weigh", "description": "Find what makes a Godot scene slow without being noticed (needs Godot): things that never stop moving and wake shadows, and faces that could be joined. Takes a few seconds. With cost it also measures where the time of the graphics card goes: fewer triangles do not always mean a faster game.", "inputSchema": {"type": "object", "required": ["scene"], "properties": {
        "scene": {"type": "string", "description": "res:// path of a .tscn"}, "all": {"type": "boolean", "description": "Also list the heaviest and densest meshes"}, "cost": {"type": "boolean", "description": "Also measure the graphics card, taking each thing away: resolution, shading, lights, shadows, the widest lights and each effect. It says if pixels or shapes are the limit. About a minute, with the card to itself"}, "eye": {"type": "array", "items": {"type": "number"}, "description": "With cost: where to look from and at what, in metres: [x, y, z, x, y, z]. Without it, the camera of the scene. Measure the worst place of the game"}, "size": {"type": "array", "items": {"type": "integer"}, "description": "With cost: pixels of the screen, [1920, 1080] by default"}, "project": {"type": "string"}}}},
    {"name": "sheet", "description": "Reads a character sheet (one picture with the front, side and back of a person on white) and writes sheet.json for Person(sheet=...) and outline.json for soft.fit.Fit, so the body follows the drawing. Says which view each figure is and what could not be read. guide(sheet) first. Needs native/sight built (Rust).", "inputSchema": {"type": "object", "required": ["target", "save"], "properties": {"target": {"type": "string", "description": "The picture: PNG, JPG or WebP"}, "save": {"type": "string", "description": "Folder inside the project for sheet.json and outline.json"}, "views": {"type": "array", "items": {"type": "string", "enum": ["front", "side", "back"]}, "description": "What each figure is, from left to right. Default: front, side, back"}, "straight": {"type": "boolean", "description": "Legs that stand apart brought to a vertical line, in both files"}, "rows": {"type": "integer", "description": "Heights at which the figures are read, 40 to 1000. Default 200"}, "project": {"type": "string", "description": "Folder that save and relative paths start from"}}}},
    {"name": "ready", "description": "Is a finished .glb ready for a game on a class of device: triangles against the budget, draw calls, bones and weights, textures, size, ground and clips, each OK or FIX. With lods, lighter levels that keep the skeleton and play the same clips. Without Godot. guide(ready) first.", "inputSchema": {"type": "object", "required": ["target", "role", "tier"], "properties": {
        "target": {"type": "string", "description": "A .glb"}, "role": {"type": "string", "enum": ["hero", "secondary", "npc", "prop"]}, "tier": {"type": "string", "enum": ["budget", "mid", "flagship"], "description": "Class of the device"},
        "engine": {"type": "string", "enum": ["godot", "unity", "unreal", "roblox"], "description": "Also what this engine asks"}, "max": {"type": "integer", "minimum": 1, "description": "Triangles at most, in place of the table"},
        "lods": {"type": "integer", "minimum": 0, "description": "Lighter levels, each half of the one before: how many, or 0 down to the far range"}, "save": {"type": "string", "description": "Folder for the levels"}, "project": {"type": "string"}}}},
    {"name": "guide", "description": "How to make things: start (the steps), method (how to design and how to look), picture (how to work from a reference), blueprint (flat views to cubes), compare (how to see what still differs from it), pieces (voxel functions, materials, mistakes), characters, joints (skeletons that bend without opening, by style), motion (walks with character, actions, effects of a blow), animals (legs, gaits and anatomy of each kind), styles (low poly, smooth and imported models), soft (characters with skin: low poly or cartoon; parts step by step, moving points by hand, a body from a drawing), studio (what each tool does and what works without Godot), simplify (cubes to a few boxes, for crowds and distance), sheet (a character sheet into the measures of a body), ready (is a .glb ready for a device, and its LODs), voxelize (any mesh to cubes), export (to other engines, and pieces without Godot), light (what to model and what to draw: fewer triangles with the same look), optimize.", "inputSchema": {"type": "object", "required": ["topic"], "properties": {"topic": {"type": "string", "enum": ["start", "method", "picture", "blueprint", "compare", "pieces", "characters", "joints", "motion", "animals", "styles", "soft", "sheet", "ready", "studio", "simplify", "voxelize", "export", "light", "optimize"]}}}}]


def tell_parts(now, past):
    """Part by part: the worst, what the last change did to each one, and where to stop insisting. Returns (lines, what to remember)."""
    if not now:
        return [], {}
    keep, better, worse, touched, stuck = {}, [], [], [], []
    for k, p in now.items():
        was = past.get(k)
        sure = max(1.0, 2.5 * p["noise"])      # a smaller change can be chance
        keep[k] = {"is": p["is"], "best": p["is"], "tries": 0, "noise": p["noise"]}
        if not was:
            continue
        d = p["is"] - was["is"]
        keep[k].update(best=max(p["is"], was["best"]), tries=was["tries"])
        if p["is"] > was["best"] + sure:
            keep[k]["tries"] = 0
        elif d <= sure and (p.get("changed") or 0) > .03:      # it was worked on, and it is not better than it already was
            keep[k]["tries"] += 1
        if d > sure:
            better.append(f"{k} {d:+.1f}")
        elif d < -sure:
            worse.append(f"{k} {d:+.1f}")
        elif (p.get("changed") or 0) > .03:
            touched.append(k)
        if keep[k]["tries"] >= 2 and d <= sure and (p.get("changed") or 0) > .03:
            stuck.append(k)
    first = sorted(now, key=lambda k: now[k]["is"])
    lines = ["Part by part, the worst first: " + "; ".join(f"{k} {now[k]['is']:.0f}" + (f" ({', '.join(now[k]['say'])})" if now[k]["say"] and i < 6 else "") for i, k in enumerate(first[:12]))]
    if past:
        if better:
            lines.append("  Better: " + ", ".join(better))
        if worse:
            lines.append("  WORSE: " + ", ".join(worse) + ". If you did not mean to touch them, undo that")
        if touched:
            lines.append("  Changed, and neither better nor worse: " + ", ".join(touched[:10]))
        gone = [k for k in past if k not in now]
        if gone:
            lines.append("  NO LONGER SEEN: " + ", ".join(gone) + ". It was taken out, renamed, or something covers it")
        if not (better or worse or touched or gone):
            lines.append("  No part changed enough to be seen from here")
        if stuck:
            lines.append("  STUCK: " + ", ".join(stuck) + ". Two changes did not help. Do not insist the same way: look at its pair in large, write what shape the picture shows, and build that part again")
    return lines, keep


def tell_light(l, yaw):
    if not l:
        return "Light of the picture: not found (few flat faces in view). Yours is seen with the light of the studio"
    sun, far = l["sun"], l["ambient"]
    power = lambda c: .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    up = math.degrees(math.asin(max(-1, min(1, l["to"][1]))))
    side = (math.degrees(math.atan2(l["to"][0], l["to"][2])) - yaw + 180) % 360 - 180
    both = [a + b for a, b in zip(sun, far)]
    tint = max(both) / max(min(both), .001)
    soft = lambda c: "#" + "".join("%02x" % round(255 * (v / max(max(c), .001)) ** (1 / 2.2)) for v in c)
    text = f"Light of the picture, put on yours to compare: sun {power(sun):.2f} {soft(sun)}, from {abs(side):.0f} degrees to the {'right' if side > 0 else 'left'} of the camera and {up:.0f} up; from everywhere {power(far):.2f} {soft(far)}. So what differs is paint or shape, and not light. In Godot: DirectionalLight3D rotation_degrees ({-up:.0f}, {math.degrees(math.atan2(l['to'][0], l['to'][2])):.0f}, 0), light_energy {max(sun):.2f}; ambient_light_energy {max(far):.2f}; those colours"
    if l.get("doubt", 0) > 30:
        text += f". Direction not sure: others up to {l['doubt']:.0f} degrees away explain it as well"
    if tint > 2.5:
        text += f". CAREFUL: it is very coloured (x{tint:.1f}). A piece painted all of it in a wrong tone looks the same as this: if the background or the whites of the picture are neutral, the fault is in your paint. light: \"studio\" shows it without this"
    return text


def plain_env():
    return {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME")}


def native(name):
    """The same work done by the program in Rust, much faster, if it was built (cargo build --release in native/NAME). None: without it"""
    exe = KIT / "native" / name / "target/release" / (name + (".exe" if os.name == "nt" else ""))
    return [str(exe)] if exe.is_file() and not os.environ.get("VOXEL_FORGE_PYTHON") else None


SIGHT = ("trace", "look", "camera", "measure")      # they only read a picture: native/sight does it without Godot


def sighted(name):
    """The program that answers a tool without Godot. None: Godot does it. Neither of the two: it says both ways out"""
    exe = native("sight") if name in SIGHT else None
    if name in SIGHT and not exe:
        try:
            godot()
        except Trouble as e:
            raise Trouble(f"{e} Or, for {name}, do without Godot: build the reader of pictures once, with cargo build --release in {KIT / 'native/sight'}")
    return exe


def sight(exe, ask, project):
    """trace and look by native/sight: the same question that studio.gd gets, with whole paths"""
    t = time.time()
    p = ask.get("reference")
    if p:
        full = Path(p.replace("res://", "", 1)).expanduser()
        ask["reference"] = str(full if full.is_absolute() else project / full if p.startswith("res://") or (project / full).exists() else Path.cwd() / full)
    with tempfile.TemporaryDirectory(prefix="sight-") as room:
        ask["out"] = str(Path(room) / "sight.png")
        try:
            r = subprocess.run(exe, input=json.dumps({k: v for k, v in ask.items() if v is not None}), capture_output=True, text=True, encoding="utf-8", timeout=WAIT)
            got = json.loads(r.stdout)
        except subprocess.TimeoutExpired:
            raise Trouble(f"sight took more than {WAIT} seconds with this picture")
        except ValueError:
            raise Trouble("sight stopped without answering: " + (r.stderr.strip()[-900:] or f"exit {r.returncode}"))
        pic = Path(got["image"]).read_bytes() if got.get("image") else None
    return got["text"], pic, got["ok"], time.time() - t


def eye_command(what="eye.py", model=True):
    """The second look needs libraries. uv brings them apart, without installing anything in the system."""
    if not shutil.which("uv"):
        raise Trouble("this needs uv (https://docs.astral.sh/uv). Without it, use compare")
    run = "onnxruntime-gpu[cuda,cudnn]" if os.environ.get("VOXEL_FORGE_GPU") else "onnxruntime"      # the card is faster, and 1.4 GB to download
    return ["uv", "run", "--quiet", "--no-project", "--python", "3.12", "--with", "numpy", "--with", "pillow", "--with", "scipy", *(["--with", run] if model else []), "python", "-u", str(HERE / what)]


def not_theirs(path, mine, tool):
    """Stops before a file of the user is written over"""
    if path.exists() and not mine:
        raise Trouble(f"{path.name} already exists and was not made by {tool}. Give another name in save")


def put(path, data, mine):
    """A file that is not ours has to be new, also if it appeared while the work was being done"""
    with open(path, "wb" if mine else "xb") as f:
        f.write(data)


def find(path, project):
    p = Path(str(path).replace("res://", "", 1) if str(path).startswith("res://") else path).expanduser()
    for q in ([p] if p.is_absolute() else [project / p, Path.cwd() / p]):
        if q.is_file():
            return q.resolve()
    raise Trouble(f"No such picture: {path}")


def cameras_of(paths, zone):
    """The camera that measure or camera kept for each picture, or None if no picture has one"""
    kept = [remember(p) for p in paths]
    if not any("cam" in k for k in kept):
        if len(paths) > 1 or zone:
            raise Trouble("zone and several references need the camera of each picture: use measure (one 3/4 picture) or camera on them first. Without it there is only the outline of one whole picture, from a view (crop leaves things out)")
        return None
    if not all("cam" in k for k in kept):
        raise Trouble("Without camera yet: " + ", ".join(p.name for p, k in zip(paths, kept) if "cam" not in k) + ". Use measure or camera on it, or leave it out")
    wrong = [f"{p.name}: {k['bad']}" for p, k in zip(paths, kept) if k.get("bad")]
    if wrong:
        raise Trouble("The camera found for this picture is wrong, and through it every number would lie: " + "; ".join(wrong) + ". Correct its marks with measure or camera (its answer says LOOK AGAIN where), or give view for a flat picture")
    return [k["cam"] for k in kept]


def part_steps():
    """What each step of the parts of soft.parts does. Asked apart: here `soft` is studio/soft.py"""
    code = "import json; from soft import parts as p; print(json.dumps({'torso': p.TORSO, 'leg': p.LEG, 'lower': p.LOWER}))"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=KIT, stdin=subprocess.DEVNULL)
    return json.loads(r.stdout) if r.returncode == 0 else {}


def told_step(text, step):
    """The words of that step, for each part that the piece takes from soft.parts"""
    names = {w for line in re.findall(r"^from soft\.parts import (.+)$", text, re.M) for w in re.findall(r"\w+", line)}
    return "".join(f"\nStep {min(step, len(l))} of {len(l)} of {name}: {l[min(step, len(l)) - 1]}" for name, l in part_steps().items() if name in names)


def size_of(path):
    """Width and height, from the header."""
    d = path.read_bytes()
    if d[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(d[16:20], "big"), int.from_bytes(d[20:24], "big")
    if d[:2] == b"\xff\xd8":
        i = 2
        while i < len(d) - 9:
            if d[i] != 0xFF:
                i += 1
            elif 0xC0 <= d[i + 1] <= 0xCF and d[i + 1] not in (0xC4, 0xC8, 0xCC):
                return int.from_bytes(d[i + 7:i + 9], "big"), int.from_bytes(d[i + 5:i + 7], "big")
            else:
                i += 2 if d[i + 1] in (0xFF, 0x01) or 0xD0 <= d[i + 1] <= 0xD9 else 2 + int.from_bytes(d[i + 2:i + 4], "big")
    raise Trouble(f"{path.name}: convert it to PNG or JPG")


def drawer(path):
    return HOME / "cameras" / (hashlib.sha1(path.read_bytes()).hexdigest()[:20] + ".json")


def remember(path):
    """What was marked on this picture, wherever the file is now."""
    try:
        return json.loads(drawer(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def marks_of(path):
    k = remember(path)
    return {"marks": k.get("points", {}), "found": k.get("found", {}), "lines": k.get("lines", [])}


def measures(args, project):
    """The measure tool: joins the new marks with the earlier ones, solves and explains."""
    path = find(args["reference"], project)
    size = size_of(path)
    old = {} if args.get("fresh") else remember(path).get("asked", {})
    points = {k: v for k, v in {**old.get("points", {}), **(args.get("points") or {})}.items() if v}
    edges = {tuple(sorted(e[:2])): e for e in old.get("edges", [])}
    for e in args.get("edges") or []:
        if len(e) == 3 and e[2] is None:
            edges.pop(tuple(sorted(e[:2])), None)
            continue
        if len(e) != 3:
            raise Trouble('each edge is [from, to, axis], for example ["foot", "post top", "y"]')
        edges[tuple(sorted(e[:2]))] = list(e)
    ground = args.get("ground") or old.get("ground") or []
    ground = [ground] if isinstance(ground, str) else ground
    middle = {**old.get("middle", {}), **(args.get("middle") or {})}
    middle = {k: v for k, v in middle.items() if v and k in points}
    near, tall = args.get("from") or old.get("from"), args.get("tall") or old.get("tall")
    if not near or not tall:
        raise Trouble("The first time give from: [turn, height] in degrees, roughly (for example [-40, 30]), and tall: the real height in metres of the highest point marked")
    mirror = args.get("mirror") or old.get("mirror") or []
    asked = {"points": points, "mirror": mirror, "edges": list(edges.values()), "ground": ground, "middle": middle, "from": near, "tall": tall}
    try:
        r = measure.solve(size, points, asked["edges"], ground, near, tall, middle, mirror)
    except measure.Wrong as e:
        raise Trouble(str(e))
    cam = cameras.save(r["cam"], size)
    far = sorted(r["far"].values())
    big = max(size)
    half = far[len(far) // 2]
    lost_out = [n for n, d in sorted(r["far"].items(), key=lambda t: -t[1]) if d > max(8.0, big * .018)]
    lines = [f"{path.name}: seen from {abs(r['turn']):.0f} degrees to its {'left' if r['turn'] >= 0 else 'right'} and {r['up']:.0f} from above, {r['cam'][1]:.0f} pixels per metre. Half of the marks fit within {half:.1f} pixels"]
    for q in r["wrong"]:
        lines.append(f"  LOOK AGAIN: the edge {q['edge'][0]} - {q['edge'][1]} does not run along {q['edge'][2]}: {q['turn']:.0f} degrees off." + (f" It runs like {q['like']}." if q["like"] else f" It runs like none of the three: a slope, or a wrong corner (if '{q['edge'][0]}' is right, '{q['edge'][1]}' should be near [{q['there'][0]:.0f}, {q['there'][1]:.0f}]).") + " It was left out")
    lines += [f"  LOOK AGAIN: {q}" for q in r["clash"]]
    for n in lost_out[:5]:
        lines.append(f"  LOOK AGAIN: '{n}' is {r['far'][n]:.0f} pixels from where its edges put it: a wrong pixel, or another corner")
    bad = ""
    if half > max(6.0, big * .012) or len(r["wrong"]) * 2 > len(edges):
        bad = f"half of the marks are more than {half:.0f} pixels away" if half > max(6.0, big * .012) else "most of its edges do not run along the axis that was said"
        lines.insert(0, f"THESE MEASURES ARE WRONG ({bad}), and compare will not use them. Look at the picture: is from the right side? x runs across the front of the thing, z from its back to its front. If it is a photo taken close, with strong perspective, use camera")
    lines.append("Each corner, in metres. x: to the left of the thing (seen from its front, your right). y: up, 0 is the ground. z: to its front. 0 in x and z is the middle of what you marked:")
    lines += [f"  {n}: {p[0]:+.2f}, {p[1]:+.2f}, {p[2]:+.2f}" for n, p in r["points"].items()]
    lines.append("Lengths:")
    lines += [f"  {a} - {b}: {abs(r['points'][b]['xyz'.index(ax)] - r['points'][a]['xyz'.index(ax)]):.2f} along {ax}" for a, b, ax in r["good"] if a in r["points"] and b in r["points"]]
    if r["lost"]:
        lines.append(f"Without a place: {', '.join(r['lost'])}. Join each one by an edge to a point that has it, or say middle if it is in the middle of the thing")
    lines.append("To measure something else, call again with only the new points and edges. Everything is remembered")
    lines.append("LOOK at the picture: pink, where each mark falls once solved; red x, green y, blue z from the origin. They must follow the thing")
    at = lambda q: [round(a + b / 2, 1) for a, b in zip(cameras.look_pixel(r["cam"], q), size)]
    found = {n: at(p) for n, p in r["points"].items()}
    zero, long = at([0, 0, 0]), tall * .3
    cross = [[*zero, *at(q), c] for q, c in (([long, 0, 0], "#ff5050"), ([0, long, 0], "#60ff60"), ([0, 0, long], "#5090ff"))]
    keep = {"points": {n: q for n, q in points.items()}, "axes": {}, "view": None, "known": {n: p for n, p in r["points"].items()}, "mirror": [], "with": [], "cam": cam, "found": found, "lines": cross, "bad": bad, "asked": asked}
    d = drawer(path)
    d.parent.mkdir(parents=True, exist_ok=True)
    d.write_text(json.dumps(keep), encoding="utf-8")
    return {"refs": [{"path": str(path), "marks": points, "found": found, "lines": cross, "zone": args.get("zone")}], "say": "\n".join(lines) + "\n"}


def solve(args, project):
    """The camera tool: joins the new marks with the earlier ones, solves and explains."""
    pics, known, pairs, linked = [], {}, [], []
    given = {find(p["reference"], project): p for p in args["pictures"]}
    if not args.get("fresh"):      # the pictures solved together with these come along
        for p in list(given):
            linked += [Path(q) for q in remember(p).get("with", []) if Path(q).is_file()]
    for path in [*given, *(q for q in dict.fromkeys(linked) if q not in given)]:
        new = given.get(path, {})
        old = {} if args.get("fresh") else remember(path)
        points = {k: v for k, v in {**old.get("points", {}), **new.get("points", {})}.items() if v}
        axes = {**old.get("axes", {}), **new.get("axes", {})}
        for k, v in axes.items():
            if k not in "xyz" or any(len(q) != 4 for q in v):
                raise Trouble('axes is {"x": [[x1, y1, x2, y2], ...], "y": [...], "z": [...]}')
        known.update(old.get("known", {}))
        pairs += [q for q in old.get("mirror", []) if q not in pairs]
        pics.append({"path": path, "size": size_of(path), "points": points, "axes": axes, "view": new.get("view", old.get("view"))})
    known = {k: v for k, v in {**known, **(args.get("known") or {})}.items() if v}
    pairs += [list(q) for q in args.get("mirror") or [] if list(q) not in pairs]
    pairs = [q for q in pairs if any(n in p["points"] for p in pics for n in q)]
    names = {n for p in pics for n in p["points"]}
    whole = [k for k, v in known.items() if k in names and None not in v]
    if len(whole) < 2 and not sum(sum(q is not None for q in v) for k, v in known.items() if k in names) >= 4:
        raise Trouble("known needs at least two marked points with real metres, for example the middle of the feet [0, 0, 0] and the top of the head [0, 1.4, 0]")
    for p in pics:
        if len(p["points"]) * 2 + sum(len(v) for v in p["axes"].values()) + 3 * (p["view"] in cameras.FLAT) < 7:
            raise Trouble(f"{p['path'].name}: too few marks. Give 6 points, or 2 points and 2 edges of each axis, or view if it is flat")
    s = cameras.Set(pics, known, pairs).run()
    lines, refs = [], []
    for i, p in enumerate(pics):
        yaw, up = cameras.angles(s.cams[i])
        cam = cameras.save(s.cams[i], p["size"])
        lines.append(f"{p['path'].name}: camera {abs(yaw):.0f} degrees to the {'left' if yaw > 0 else 'right'} of the thing, {up:.0f} from above, " + ("without perspective" if cam["flat"] else f"lens of {cam['fov']:.0f} degrees") + f" (within {min(99, s.turned[i]):.1f} degrees)")
        if s.turned[i] > 6:
            lines.append("  NOT FIXED: give more edges of each axis, or more points")
        if i in s.other:
            lines.append(f"  CAREFUL: from {abs(s.other[i][0]):.0f} degrees to the {'left' if s.other[i][0] > 0 else 'right'} and {s.other[i][1]:.0f} from above it would fit almost as well. An edge of each axis, or one more point, decides it")
        w, h = p["size"]
        at = lambda q: [round(a + b / 2, 1) for a, b in zip(cameras.look_pixel(s.cams[i], q), (w, h))]
        found = {n: at(s.points[n][0]) for n in p["points"] if n in s.points}
        zero, long = at([0, 0, 0]), s.big * .35
        cross = [[*zero, *at(q), c] for q, c in (([long, 0, 0], "#ff5050"), ([0, long, 0], "#60ff60"), ([0, 0, long], "#5090ff"))]
        keep = {"points": p["points"], "axes": p["axes"], "view": p["view"], "known": known, "mirror": pairs, "with": [str(q["path"]) for q in pics if q is not p], "cam": cam, "found": found, "lines": cross, "bad": s.bad(i)}
        d = drawer(p["path"])
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_text(json.dumps(keep), encoding="utf-8")
        refs.append({"path": str(p["path"]), "marks": p["points"], "found": found, "lines": cross})
    if s.plain:
        lines.append("The marks do not prove any perspective, so it is taken as seen from far away. If it is a photo taken close, mark longer edges, near and far")
    for p in pics:
        alone = [ax for ax, v in p["axes"].items() if len(v) == 1]
        if alone and p["view"] not in cameras.FLAT:
            lines.append(f"  {p['path'].name}: only one edge for {', '.join(alone)}. If one of its ends is at the wrong corner, nothing shows it: mark another one, far from it")
    lines.append(f"Half of the marks fit within {s.typical:.1f} pixels" + (". THIS PROVES LITTLE: there are just enough marks to solve it, and a wrong one would not show. Add edges, or pairs in mirror" if s.spare < 3 else ""))
    if s.weak():
        lines.append("  NOT RELIABLE: no edges are marked, and another camera may fit these points just as well, even with small margins. Mark in 'axes' two edges of the thing for each of x, y and z, and repeat")
    if s.wrong:
        i, n, there = s.wrong
        also = [q["path"].name for j, q in enumerate(pics) if j != i and n in q["points"]]
        lines.append(f"  LOOK AGAIN: '{n}' in {' or '.join([pics[i]['path'].name, *(also if len(also) == 1 else [])])} was left out: without it the rest agrees" + (f", and it should be near [{there[0]:.0f}, {there[1]:.0f}]" if there and len(also) != 1 else "") + ". A wrong mark, or not the same corner in both")
    worst = [e for e in s.errors if e[0] > max(5.0, 3 * s.typical)][:6]
    for e, i, n in worst:
        lines.append(f"  LOOK AGAIN: '{n}' in {pics[i]['path'].name} is {e:.0f} pixels from where the rest puts it: a wrong mark, another corner, or pictures that do not agree")
    for turn, i, ax, q in [e for e in s.edges() if e[0] > 8][:5]:
        lines.append(f"  LOOK AGAIN: the edge {q} in {pics[i]['path'].name}, marked as {ax}, " + ("runs the other way: give first its end with the smaller coordinate" if turn > 150 else f"is turned {turn:.0f} degrees from where {ax} runs. Is it really parallel to that axis? The slope of a roof, a brace or a ramp is not"))
    full = [k for k in whole if k in names]
    if any(s.bad(i) for i in range(len(pics))):
        lines.insert(0, "THE CAMERA IS WRONG, and compare will not use it: " + "; ".join(f"{p['path'].name}: {s.bad(i)}" for i, p in enumerate(pics) if s.bad(i)))
        if len(full) > 3:
            lines.insert(1, f"  You gave the complete place of {len(full)} points ({', '.join(full[:8])}). Each one is taken as the truth: if they are guesses, they bend the camera. Leave only the two or three that you are sure of (put null in the others) and read here where the rest are")
        lines.insert(2 if len(full) > 3 else 1, "  Correct what LOOK AGAIN says, and call again. fresh: true forgets the earlier marks")
    loose = []
    lines.append("Points in metres, x to the left of the thing (seen from its front, the right of the picture), y up, z to its front:")
    for n, (q, m) in s.points.items():
        if n not in names:
            continue
        far = [a for a, v in zip("xyz", m) if v > max(.02, s.big * .08)]
        if far:
            loose.append(n)
        lines.append(f"  {n}: " + ", ".join(f"{v:+.3f}" if a not in far else "?" for a, v in zip("xyz", q)) + ("  (given)" if max(m) == 0 else f"  (within {max(v for a, v in zip('xyz', m) if a not in far) * 100:.1f} cm)" if len(far) < 3 else ""))
    if loose:
        lines.append(f"With ? this is not enough to know: {', '.join(loose[:8])}. Mark them in another picture, give their twin in mirror, x = 0 if they are in the middle, or one coordinate you know")
    lines.append("In the picture: yellow, your marks; pink, where they fall once solved; red, green and blue lines, x, y and z from the origin. If the lines do not follow the thing, a mark is wrong")
    return {"refs": refs[:4], "say": "\n".join(lines) + "\n"}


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

    def project(self, args, anywhere=False, loose=False):
        """anywhere: a picture needs no project. loose: a .glb may be in no project"""
        given = args.pop("project", None) or self.default
        if anywhere:      # pictures need no project of Godot; in one, res:// and its paths still mean the same
            try:
                return project_of(given or os.getcwd())
            except Trouble:
                return Path(given or os.getcwd()).expanduser().resolve()
        target = args.get("target", "")
        if target.endswith((".json", ".py")):      # it needs no project of Godot
            return Path(given or os.getcwd()).expanduser().resolve()
        try:
            return project_of(given or (target if os.path.isabs(target) else os.getcwd()))
        except Trouble:
            if not loose or not glance.is_it(target):
                raise
        for k in ("target", "reference"):
            at = Path(given or os.getcwd(), Path(args.get(k) or "").expanduser()).resolve()
            if at.is_file() or k == "target" and not target.startswith("res://"):
                args[k] = str(at)
        return glance.bare(HOME)

    def engine(self, project, full, want=None, lack=None):
        """Who takes the photos: Godot, forge for what is written in JSON, or glance for a .glb. want: who was asked for. lack: what glance cannot do"""
        import plain
        try:
            kind = plain.Plain if full.suffix == ".json" else glance.Glance if glance.is_it(full) and glance.chosen(want, lack, native("glance"), godot) else None
        except glance.forge.Trouble as e:
            raise Trouble(str(e))
        if kind and not full.is_file():
            raise Trouble(f"No such file: {full}")
        key = full if kind else project
        if key not in self.studios:
            self.studios[key] = kind(full) if kind else Studio(project)
        return self.studios[key]

    def simplify(self, a, project):
        t = time.time()
        full = Path(a["target"].replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else project / full).resolve()
        if not full.is_relative_to(project):
            raise Trouble("The piece has to be inside the project")
        save = a.get("save") or f"{full.stem}_{a.get('piece') or ''}_simple.scn".replace("__", "_")
        out = (project / save.replace("res://", "", 1)).resolve()
        if out.suffix not in (".scn", ".tscn") or not out.is_relative_to(project):
            raise Trouble("save has to be a scene of the project that ends in .scn")
        made = Path(str(out) + ".made")
        not_theirs(out, made.exists(), "simplify")
        ask = {"target": "res://" + full.relative_to(project).as_posix(), **{k: a[k] for k in ("piece", "state") if a.get(k)}}
        with self.lock:
            if project not in self.studios:
                self.studios[project] = Studio(project)
            s = self.studios[project]
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                got = s.ask({**ask, "op": "cells", "into": str(d / "cells.json")})
                if not got["ok"]:
                    return got["text"], None, False
                (d / "ask.json").write_text(json.dumps({"parts": json.loads((d / "cells.json").read_text(encoding="utf-8")), **{k: a[k] for k in ("boxes", "keep", "strict") if a.get(k)}, "picture": str(d / "drawing.png"), "save": str(d / "boxes.json")}))
                r = subprocess.run((native("simplify") or eye_command("simplify.py", False)) + [str(d / "ask.json")], capture_output=True, text=True, timeout=280, env=plain_env())
                if r.returncode:
                    raise Trouble("simplify stopped: " + r.stderr[-600:])
                n = json.loads(r.stdout)
                out.parent.mkdir(parents=True, exist_ok=True)
                not_theirs(out, made.exists(), "simplify")      # again: it may have appeared
                done = s.ask({**ask, "op": "boxes", "boxes": str(d / "boxes.json"), "picture": str(d / "drawing.png"), "save": "res://" + out.relative_to(project).as_posix()})
                if not done["ok"]:
                    return done["text"], None, False
                made.write_text("Made by simplify: it can be written again\n")
                seen = s.ask({"op": "show", "target": "res://" + out.relative_to(project).as_posix()})
        lines = [f"{n['boxes']} boxes: {got['tris']} triangles before, {n['triangles']} now ({got['tris'] / max(1, n['triangles']):.0f} times less). {n['vertices']} vertices, one drawing of {n['drawing'][0]} x {n['drawing'][1]}",
                 f"Outline kept: {n['outline'] * 100:.0f} % (front, side and top)"]
        if len(n["table"]) > 1:
            lines.append("With other numbers of boxes: " + ", ".join(f"{c}: {v * 100:.0f} %" for c, v in n["table"]))
        lines.append("Boxes of each part: " + ", ".join(f"{k} {v}" for k, v in n["each"].items()))
        lines.append(f"Saved: res://{out.relative_to(project).as_posix()}, with its skeleton and animations. It is the far or light version: the original stays as it was")
        lines.append("LOOK at both, next to each other. The number does not see eyes, claws or curves. If a part lost its character: keep: [its name], or more boxes. Then show it with each clip, and view: joints")
        lines.append("--- what show says of the simple one")
        pic = Path(seen["image"]).read_bytes() if seen.get("image") and Path(seen["image"]).is_file() else None
        return "\n".join(lines) + "\n" + seen["text"] + f"\n({time.time() - t:.1f} s)", pic, True

    def neutral(self, a, root, full, d):
        """(the piece in the file of forge, what went wrong). Godot only reads what is written for it"""
        if full.suffix in (".json", ".glb"):
            return full, None
        need_godot("view" if d.name.startswith("view-") else "export")
        source = d / "piece.json"
        target = "res://" + full.relative_to(root).as_posix() if full.is_relative_to(root) else str(full)
        with self.lock:
            got = self.engine(root, full).ask({"op": "neutral", "target": target, "into": str(source), **{k: a[k] for k in ("piece", "state") if a.get(k)}})
        return source, None if got["ok"] else got["text"]

    def view(self, a):
        """One page with the piece inside, for the person: it opens in any browser"""
        import forge
        import view
        root = self.project(a, glance.is_it(a["target"]))      # a .glb needs no project
        full = Path(a["target"].replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else root / full).resolve()
        if not full.is_file():
            raise Trouble(f"No such file: {full}")
        name = a.get("piece") or full.stem
        out = (root / Path((a.get("save") or f"{name}.html").replace("res://", "", 1)).expanduser()).resolve()
        if out.suffix != ".html" or not out.is_relative_to(root):
            raise Trouble(f"save has to end in .html and be inside {root}")
        ours = lambda: out.exists() and "Voxel Forge</title>" in out.read_text(encoding="utf-8", errors="replace")[:400]
        not_theirs(out, ours(), "view")
        with tempfile.TemporaryDirectory(prefix="view-") as d:
            source, lack = self.neutral(a, root, full, Path(d))
            if lack:
                return lack, None, False
            try:
                what = view.data(source, find(a["reference"], root) if a.get("reference") else None, name)
            except forge.Trouble as e:
                raise Trouble(str(e))
        out.parent.mkdir(parents=True, exist_ok=True)
        page, mine = view.page(what), ours()
        not_theirs(out, mine, "view")
        put(out, page.encode(), mine)
        fix = what["report"]["fix"]
        return "\n".join([f"Saved: {out} ({out.stat().st_size / 1e6:.1f} MB). One file with everything inside: give it to the person, it opens in any browser",
                          "There: turn it, play its clips, spread its parts, and touch a fault to go to it",
                          *([f"{len(fix)} TO FIX:"] + [f"  {f['text']}" for f in fix] if fix else ["Its faults were not measured: it is not made of cubes"] if what["report"].get("unmeasured") else ["No fault of those that are measured"]),
                          *([f"While it is being made: python3 {HERE / 'view.py'} {full} opens it and shows each change as soon as the file is saved"] if full.suffix == ".json" else [])]), None, True

    def soft(self, a):
        """A character with skin: native/soft builds it, and the .glb goes wherever the person wants"""
        import soft
        t = time.time()
        root = self.project(a)
        full = Path(a["target"].replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else root / full).resolve()
        out = None
        if a.get("save"):
            out = (root / Path(a["save"].replace("res://", "", 1)).expanduser()).resolve()
            if out.suffix != ".glb" or not out.is_relative_to(root):
                raise Trouble(f"save has to end in .glb and be inside {root}")
            made = Path(str(out) + ".made")
            if out.exists() and not made.exists():
                raise Trouble(f"{out.name} already exists and was not made by soft. Give another name in save")
        lib = a.get("library")
        if lib:
            lib = Path(lib.replace("res://", "", 1)).expanduser()
            lib = lib if lib.is_absolute() else root / lib
        step, about = a.get("step"), ""
        if step is not None:
            if int(step) < 1:
                raise Trouble("step starts at 1")
            text = full.read_text(encoding="utf-8", errors="replace") if full.is_file() else ""
            if full.is_file() and "STEP" not in text:
                raise Trouble(f"{full.name} does not read a step, so step would change nothing. A piece that does has int(os.environ.get(\"STEP\", N)) in build(): see {KIT / 'examples/parts/torso.py'}")
            about = told_step(text, int(step))
        try:
            with tempfile.TemporaryDirectory() as d:
                new = Path(d) / "new.glb"
                with self.lock:      # the step goes to the program of the piece as a variable of the system
                    was = os.environ.get("STEP")
                    if step is not None:
                        os.environ["STEP"] = str(int(step))
                    try:
                        said, pic = soft.build(full, new if out else None, a.get("style"), a.get("look"), a.get("clip"), a.get("size"), lib, bool(a.get("still")), a.get("fine"), a.get("near"))
                    finally:
                        if step is not None:
                            os.environ.pop("STEP") if was is None else os.environ.update(STEP=was)
                if out and said["ok"]:
                    not_theirs(out, made.exists(), "soft")      # another one can have appeared meanwhile
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(new, out)
        except soft.Trouble as e:
            raise Trouble(str(e))
        if out and said["ok"]:
            made.write_text("Made by soft: it can be written again\n")
        return soft.tell(full.name, said, out) + about + f"\n({time.time() - t:.1f} s)", pic, said["ok"]

    def edit(self, a):
        """The page to move points by hand: written here, served by a program that the caller starts, so this one never waits"""
        root = self.project(a, True)
        part, port = a.get("part") or "lower", int(a.get("port") or 8765)
        if not 1 <= port <= 65535:
            raise Trouble("port goes from 1 to 65535")
        out = (root / Path((a.get("save") or f"edit_{part}.html").replace("res://", "", 1)).expanduser()).resolve()
        if out.suffix != ".html" or not out.is_relative_to(root):
            raise Trouble(f"save has to end in .html and be inside {root}")
        ours = lambda: out.exists() and "<title>Ajustar geometría</title>" in out.read_text(encoding="utf-8", errors="replace")[:400]
        not_theirs(out, ours(), "edit")
        code = "import json, sys; sys.path.insert(0, sys.argv[1]); import edit; part, port = sys.argv[2], int(sys.argv[3]); page = edit.page('http://127.0.0.1:%d' % port, part); print(json.dumps({'page': page, 'moved': edit.data(part)['moved'], 'file': str(edit.parts.tweaks(part))}))"
        r = subprocess.run([sys.executable, "-c", code, str(HERE), part, str(port)], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=KIT, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise Trouble("The page could not be made: " + r.stderr.strip()[-600:])
        got = json.loads(r.stdout)
        out.parent.mkdir(parents=True, exist_ok=True)
        mine = ours()
        not_theirs(out, mine, "edit")
        put(out, got["page"].encode(), mine)
        return "\n".join([f"Written: {out}",
                          "A person moves the points there. It saves only while its server runs. Start it in a terminal of its own, it does not end until it is stopped:",
                          f"  python3 {HERE / 'edit.py'} --port {port} --part {part}",
                          f"Then open http://127.0.0.1:{port} (or the file written above)",
                          f"Saved moves go to {got['file']}: {got['moved']} now. After the person saves, read that file, look at the part with soft, and when the moves are right write them into soft/parts.py and delete the file"]), None, True

    def compare_free(self, a):
        """compare of a .glb or a .json by native/sight and native/glance. None: Godot does it"""
        target = a["target"]
        want = a.get("engine") or os.environ.get("VOXEL_FORGE_ENGINE")
        plain = target.endswith(".json")
        if not plain and (not glance.is_it(target) or want == "godot"):
            return None
        if want and want not in glance.ENGINES:
            raise Trouble(f"engine can be: {', '.join(glance.ENGINES)}, and it is {want}")
        root = self.project(dict(a), True)
        full = Path(target.replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else root / full).resolve()
        if not full.is_file():
            raise Trouble(f"No such file: {full}")
        paths = [find(p, root) for p in a.get("references") or [a.get("reference")] if p]
        if not paths:
            raise Trouble("Give reference or references")
        cams = None if a.get("view") else cameras_of(paths, a.get("zone"))
        # through a camera, Godot also compares colours: it does it if it can
        if not plain and cams and not want and has_godot() and (root / "project.godot").is_file():
            return None
        sight = native("sight")
        lack = [n for n, there in (("sight", sight), ("glance", native("glance"))) if not there] + (["forge"] if plain and not native("forge") else [])
        if lack:
            if not plain and not want and has_godot():
                return None
            raise Trouble("To compare without Godot, build these once with cargo build --release: " + ", ".join(str(KIT / "native" / n) for n in lack))
        try:
            return glance.compare(sight, full, paths, a, cams)
        except glance.forge.Trouble as e:
            raise Trouble(str(e))

    def voxelize_free(self, a):
        """voxelize of a .glb or .gltf without Godot: native/glance reads it and native/forge writes the cubes as a .glb. None: Godot does it"""
        target, want = a["target"], a.get("engine")
        if not target.lower().endswith((".glb", ".gltf")) or want == "godot":
            return None
        root = self.project(dict(a), True)
        save = (a.get("save") or "").replace("res://", "", 1)
        if not (want == "glance" or save.endswith(".glb") or not has_godot() or not (root / "project.godot").is_file()):
            return None
        t = time.time()
        lack = [str(KIT / "native" / n) for n in ("voxelize", "glance", "forge") if not native(n)]
        if lack:
            raise Trouble("To voxelize without Godot, build these once with cargo build --release: " + ", ".join(lack))
        full = Path(target.replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else root / full).resolve()
        if not full.is_file():
            raise Trouble(f"No such file: {full}")
        out = (root / Path(save or f"{full.stem}_cubes.glb").expanduser()).resolve()
        if out.suffix != ".glb" or not out.is_relative_to(root):
            raise Trouble(f"Without Godot, or outside a project of Godot, there is no scene to write: save has to end in .glb and be inside {root}")
        made, plan = Path(str(out) + ".made"), out.with_suffix(".json")
        ours = made.exists()
        for p in (out, plan):
            not_theirs(p, ours, "voxelize")
        ask = {"cubes": float(a.get("cubes") or 64), "colours": int(a.get("colours") or 12), "mirror": bool(a.get("mirror")), "turn": float(a.get("turn") or 0), **({"only": a["only"]} if a.get("only") else {})}
        with self.lock, tempfile.TemporaryDirectory() as d:
            try:
                n, text = glance.cubes(native("voxelize"), full, Path(d) / "out.glb", out.stem, ask)
                out.parent.mkdir(parents=True, exist_ok=True)
                for p in (out, plan):
                    not_theirs(p, ours, "voxelize")
                put(plan, text.encode(), ours)
                put(out, (Path(d) / "out.glb").read_bytes(), ours)
                made.write_text("Made by voxelize: it can be written again\n")
                s = glance.Glance(out)
                try:
                    seen, pic, _ = s.show({})
                finally:
                    s.end()
            except glance.forge.Trouble as e:
                raise Trouble(str(e))
        lines = [f"{n['triangles']} triangles of any shape -> {n['cubes']} cubes ({n['size'][0]} wide, {n['size'][1]} tall, {n['size'][2]} deep) of {n['cube'] * 100:.2f} cm, {n['colours']} colours, {n['made']} triangles. Made without Godot"]
        if n["thin"] > n["cubes"] * .2:
            lines.append(f"CAREFUL: {n['thin']} cubes are only surface: the mesh is open there, or thinner than a cube. Look for holes, or ask for more cubes")
        lines += [f"Saved: {out}, the cubes as a .glb for any engine; and {plan.name}, for a script of cubes.gd: var c := Cubes.new({n['cube']:.5f}); c.read(\"res://path/to/{plan.name}\", Vector3i(0, 0, {-(n['size'][2] // 2)})); c.move = Vector3(.5, 0, .5)",
                  "It is a DRAFT of volume: good proportions, and steps without intention. To see the original next to it: show of your mesh",
                  "--- what show says of the cubes"]
        return "\n".join(lines) + "\n" + seen + f"\n({time.time() - t:.1f} s)", pic, True

    def simplify_free(self, a):
        """simplify of a piece written in JSON: native/forge and native/simplify, without Godot"""
        import forge
        t = time.time()
        root = self.project(dict(a), True)
        full = Path(a["target"].replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else root / full).resolve()
        if not full.is_file():
            raise Trouble(f"No such file: {full}")
        out = (root / Path((a.get("save") or f"{full.stem}_simple.json").replace("res://", "", 1)).expanduser()).resolve()
        if out.suffix != ".json" or not out.is_relative_to(root) or out == full:
            raise Trouble(f"From a .json piece, save has to end in .json, be inside {root} and not be the piece itself")
        glb, made = out.with_suffix(".glb"), Path(str(out) + ".made")
        ours = made.exists()
        for p in (out, glb):
            not_theirs(p, ours, "simplify")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            try:
                forge.run(forge.tool("forge"), "expand", full, d / "whole.json")
                piece = json.loads((d / "whole.json").read_text(encoding="utf-8"))
                before = forge.run(forge.tool("forge"), "export", full, d / "before.glb")
                less, n = forge.fewer(piece, a.get("boxes"), list(a.get("keep") or ()), d)
                (d / "less.json").write_text(json.dumps(less), encoding="utf-8")
                after = forge.run(forge.tool("forge"), "export", d / "less.json", d / "less.glb")
            except forge.Trouble as e:
                raise Trouble(str(e))
            out.parent.mkdir(parents=True, exist_ok=True)
            for p in (out, glb):
                not_theirs(p, ours, "simplify")
            put(out, (d / "less.json").read_bytes(), ours)
            put(glb, (d / "less.glb").read_bytes(), ours)
            made.write_text("Made by simplify: it can be written again\n")
        seen, pic, _ = self.engine(root, out).show({})
        lines = [f"{n['boxes']} boxes: {before['triangles']} triangles before, {after['triangles']} now ({before['triangles'] / max(1, after['triangles']):.0f} times less). {n['vertices']} vertices, one drawing of {n['drawing'][0]} x {n['drawing'][1]}",
                 f"Outline kept: {n['outline'] * 100:.0f} % (front, side and top)"]
        if len(n["table"]) > 1:
            lines.append("With other numbers of boxes: " + ", ".join(f"{c}: {v * 100:.0f} %" for c, v in n["table"]))
        lines.append("Boxes of each part: " + ", ".join(f"{k} {v}" for k, v in n["each"].items()))
        lines.append(f"Saved: {out} (the piece) and {glb}, with its skeleton and clips. It is the far or light version: the original stays as it was")
        lines.append("LOOK at both, next to each other. The number does not see eyes, claws or curves. If a part lost its character: keep: [its name], or more boxes")
        lines.append("--- what show says of the simple one")
        return "\n".join(lines) + "\n" + seen + f"\n({time.time() - t:.1f} s)", pic, True

    def sheet(self, a):
        """A character sheet into the measures of a body: sheet.json and outline.json"""
        import sheet
        t = time.time()
        root = self.project(a, True)
        path = lambda p: (root / Path(p.replace("res://", "", 1)).expanduser()).resolve()
        out = path(a["save"])
        if not out.is_relative_to(root):
            raise Trouble(f"save is a folder inside {root}")
        made = out / "sheet.made"
        if not made.exists() and any((out / n).exists() for n in ("sheet.json", "outline.json")):
            raise Trouble(f"{out} has a sheet.json or outline.json not made by sheet. Give another folder in save")
        try:
            s = sheet.read(path(a["target"]), a.get("views") or sheet.VIEWS, bool(a.get("straight")), int(a.get("rows") or 200))
            s.save(out)
        except (sheet.Trouble, OSError) as e:
            raise Trouble(str(e))
        made.write_text("Made by sheet: it can be written again\n")
        return s.report() + f"\nSaved: {out / 'sheet.json'} and {out / 'outline.json'}\n({time.time() - t:.1f} s)", None, True

    def ready(self, a):
        """Is a .glb ready for a game on a class of device, and its lighter levels"""
        import ready
        given = Path(a["target"].replace("res://", "", 1)).expanduser()
        root = Path(a.get("project") or self.default or os.getcwd()).expanduser().resolve()
        full = (given if given.is_absolute() else root / given).resolve()
        if not full.is_file():
            raise Trouble(f"No such file: {full}")
        try:
            lines = ready.check(full, a["role"], a["tier"], a.get("engine"), a.get("max"))[0]
            if a.get("lods") is not None:
                out = (root / Path(a.get("save") or f"{full.stem}_lods").expanduser()).resolve()
                if not out.is_relative_to(root):
                    raise Trouble(f"save has to be a folder inside {root}")
                lines += ready.lods(full, out, int(a["lods"]))[0]
        except (ready.forge.Trouble, OSError) as e:
            raise Trouble(str(e))
        except (KeyError, IndexError, TypeError, ValueError, struct.error, RecursionError) as e:
            raise Trouble(f"{full} is broken ({type(e).__name__}: {e}). Export it again")
        return "\n".join(lines), None, True

    def export(self, a):
        """A piece to any engine. Written in JSON it does not need Godot at all; written in GDScript, Godot only reads it once"""
        import forge
        t = time.time()
        given = Path(a["target"].replace("res://", "", 1)).expanduser()
        plain = given.suffix == ".json"
        root = Path(a.pop("project", None) or self.default or os.getcwd()).expanduser().resolve() if plain else self.project(a)
        full = (given if given.is_absolute() else root / given).resolve()
        if not full.is_file():
            raise Trouble(f"No such file: {full}")
        out = (root / Path((a.get("save") or f"{full.stem}{'_' + a['piece'] if a.get('piece') else ''}.glb").replace("res://", "", 1)).expanduser()).resolve()
        if out.suffix != ".glb" or not out.is_relative_to(root):
            raise Trouble(f"save has to end in .glb and be inside {root}")
        levels = [int(n) for n in a.get("levels") or []]
        made = Path(str(out) + ".made")
        # the marker lists what export wrote. One of an older version has no list: all of them are its own
        wrote = made.read_text(encoding="utf-8").splitlines()[1:] if made.is_file() else []
        mine = lambda p: made.exists() and (not wrote or p.name in wrote)
        want = [out, *(out.with_name(f"{out.stem}_{i}.glb") for i in range(1, len(levels) + 1))]
        for p in want:
            not_theirs(p, mine(p), "export")
        with tempfile.TemporaryDirectory() as d:
            pic = Path(d) / "photo.png"
            source, lack = self.neutral(a, root, full, Path(d))
            if lack:
                return lack, None, False
            (Path(d) / "made").mkdir()      # written apart: if it fails, nothing is left behind
            try:
                lines, files = forge.export(source, Path(d) / "made" / out.name, a.get("to") or "godot", levels, a.get("keep") or (), bool(a.get("loose")), float(a.get("scale") or 1), a.get("texel"), pic)
            except forge.Trouble as e:
                raise Trouble(str(e))
            photo = pic.read_bytes()
            out.parent.mkdir(parents=True, exist_ok=True)
            for p in want:
                not_theirs(p, mine(p), "export")
            for f in files:
                put(out.parent / f.name, f.read_bytes(), mine(out.parent / f.name))
            old = made.exists() and not wrote
            names = [] if old else sorted({*wrote, *(f.name for f in files)})
            made.write_text("\n".join(["Made by export: it can be written again", *names]) + "\n", encoding="utf-8")
            files = [out.parent / f.name for f in files]
        lines += ["Saved: " + ", ".join(str(p) for p in files), "The picture was drawn from the same file, without any engine. Open it in yours before you call it done"]
        return "\n".join(lines) + f"\n({time.time() - t:.1f} s)", photo, True

    def voxelize(self, a, project):
        t = time.time()
        exe = native("voxelize")
        if not exe:
            raise Trouble("voxelize is a program in Rust, and it is not built. Once: cargo build --release in " + str(KIT / "native/voxelize"))
        full = Path(a["target"].replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else project / full).resolve()
        target = "res://" + full.relative_to(project).as_posix() if full.is_relative_to(project) else str(full)
        save = (a.get("save") or f"{full.stem}_{a.get('piece') or ''}_cubes.scn".replace("__", "_")).replace("res://", "", 1)
        out = (project / save).resolve()
        if out.suffix != ".scn" or not out.is_relative_to(project):
            raise Trouble("save has to be a scene of the project that ends in .scn")
        made = Path(str(out) + ".made")
        plan = out.with_suffix(".json")
        ours = made.exists()
        for p in (out, plan):
            not_theirs(p, ours, "voxelize")
        cubes, colours = float(a.get("cubes") or 64), int(a.get("colours") or 12)
        ask = {"target": target, **{k: a[k] for k in ("piece", "state", "only") if a.get(k)}}
        with self.lock, tempfile.TemporaryDirectory() as d:
            if project not in self.studios:
                self.studios[project] = Studio(project)
            s, d = self.studios[project], Path(d)
            got = s.ask({**ask, "op": "mesh", "into": str(d / "mesh.bin"), "cubes": cubes, "colours": colours, "mirror": bool(a.get("mirror")), "turn": float(a.get("turn") or 0)})
            if not got["ok"]:
                return got["text"], None, False
            began = time.time()
            r = subprocess.run(exe + [str(d / "mesh.bin"), str(d / "cubes.json")], capture_output=True, text=True, encoding="utf-8", timeout=280)
            if r.returncode:
                raise Trouble(r.stderr.strip()[-600:])
            n, count = json.loads(r.stdout), time.time() - began
            out.parent.mkdir(parents=True, exist_ok=True)
            for p in (out, plan):
                not_theirs(p, ours, "voxelize")
            put(plan, (d / "cubes.json").read_bytes(), ours)
            name = "res://" + out.relative_to(project).as_posix()
            done = {}
            try:
                done = s.ask({"op": "cubed", "cubes": "res://" + plan.relative_to(project).as_posix(), "save": name})
            finally:
                if not done.get("ok") and not ours:
                    plan.unlink(missing_ok=True)
            if not done["ok"]:
                return done["text"], None, False
            made.write_text("Made by voxelize: it can be written again\n")
            was = s.ask({**ask, "op": "show", "view": "iso", "light": "studio"})
            before = d / "before.png"
            if was.get("image") and Path(was["image"]).is_file():
                shutil.copyfile(was["image"], before)
            seen = s.ask({"op": "show", "target": name, **({"reference": str(before)} if before.is_file() else {})})
            pic = Path(seen["image"]).read_bytes() if seen.get("image") and Path(seen["image"]).is_file() else None
        lines = [f"{n['triangles']} triangles of any shape -> {n['cubes']} cubes ({n['size'][0]} wide, {n['size'][1]} tall, {n['size'][2]} deep) of {n['cube'] * 100:.2f} cm, {n['colours']} colours, {done['tris']} triangles. Counted in {count:.2f} s"]
        if n["thin"] > n["cubes"] * .2:
            lines.append(f"CAREFUL: {n['thin']} cubes are only surface: the mesh is open there, or thinner than a cube. Look for holes, or ask for more cubes")
        lines += [f"Saved: {name}, a scene that needs no code; and {plan.name}, for your script: var c := Cubes.new({n['cube']:.5f}); c.read(\"res://{plan.relative_to(project).as_posix()}\", Vector3i(0, 0, {-(n['size'][2] // 2)})); c.move = Vector3(.5, 0, .5)",
                  "It is a DRAFT of volume: good proportions, and steps without intention. Take from it where each thing ends, group its steps in plates, and split it in parts for the joints (part, split)",
                  "--- what show says of the cubes. Last picture: the original"]
        return "\n".join(lines) + "\n" + seen["text"] + f"\n({time.time() - t:.1f} s)", pic, True

    def blueprint(self, a, project):
        ask = {k: v for k, v in a.items() if k != "project"}
        ask["reference"] = str(find(a["reference"], project))
        ask["letters"] = True
        out = None
        if a.get("save"):
            out = (project / Path(a["save"].replace("res://", "", 1)).expanduser()).resolve()
            if out.suffix != ".json" or not out.is_relative_to(project):
                raise Trouble(f"save has to end in .json and be inside the project {project}")
            made = Path(str(out) + ".made")
            not_theirs(out, made.exists(), "blueprint")
        with tempfile.TemporaryDirectory() as d:
            note, plan = Path(d) / "ask.json", Path(d) / "plan.json"
            if out:
                ask["save"] = str(plan)
            note.write_text(json.dumps(ask))
            r = subprocess.run(eye_command("blueprint.py", False) + [str(note)], capture_output=True, text=True, timeout=200, env=plain_env())
            if r.returncode:
                raise Trouble("blueprint stopped: " + r.stderr[-600:])
            got = json.loads(r.stdout)
            if "text" not in got:
                return got["bad"], None, False
            if out:
                out.parent.mkdir(parents=True, exist_ok=True)
                not_theirs(out, made.exists(), "blueprint")
                put(out, plan.read_bytes(), made.exists())
                made.write_text("Made by blueprint: it can be written again\n")
        return got["text"] + (f"\nWritten: {out}" if out else ""), None, True

    def critique(self, a, project):
        pic = find(a["reference"], project)
        zone = [int(v) for v in a["zone"]] if a.get("zone") else None
        full = Path(a["target"].replace("res://", "", 1)).expanduser()
        full = (full if full.is_absolute() else project / full).resolve()
        key = hashlib.sha1(pic.read_bytes() + repr((zone, str(full), a.get("piece"), *a.get("only", []))).encode()).hexdigest()[:20]
        note = HOME / "framing" / (key + ".json")
        past = json.loads(note.read_text()) if note.is_file() else {}
        seen = remember(pic)
        ready = None      # measure already knows from where it is seen
        if seen.get("asked") and not seen.get("bad") and not a.get("flat") and not a.get("focus"):
            m, pxm, tx, ty, _ = seen["cam"]["raw"]
            turn, up = cameras.angles((m, pxm, tx, ty, 0))
            if not a.get("from") or abs((a["from"][0] - turn + 180) % 360 - 180) < 35:
                ready = [turn, up]
        if a.get("from") and past.get("from") == a["from"]:      # the same again: what was found is kept, or the numbers would not be comparable
            a = {k: v for k, v in a.items() if k != "from"}
        elif ready and (not past or a.get("from")):
            a = {**a, "from": a.get("from") or ready}
        else:
            ready = None
        if not past and not a.get("from"):
            raise Trouble("The first time say from where the picture is seen: from: [turn, height], for example [-40, 20]. If you changed zone, target, piece or only, it is a new comparison, and its number cannot be compared with the earlier ones")
        ask = {"op": "shots", "target": a["target"], "piece": a.get("piece"), "state": a.get("state"), "only": a.get("only")}
        ask["target"] = "res://" + full.relative_to(project).as_posix() if full.is_relative_to(project) else str(full)
        ask = {k: v for k, v in ask.items() if v is not None}
        with self.lock:
            s = self.engine(project, full, a.get("engine"))
            t = time.time()
            got = s.ask({**ask, "cams": [], "size": [8, 8], "into": ""})
            if not got["ok"]:
                return got["text"], None, False
            into, out = str(s.dir / "shot"), s.dir / "critique.png"
            say = {"reference": str(pic), "zone": zone, "middle": past.get("middle", got["middle"]), "tall": got["tall"], "out": str(out)}
            if a.get("from"):
                say.update(yaw=a["from"][0], up=a["from"][1], flat=bool(a.get("flat")))
                at = a.get("focus")
                if isinstance(at, str):
                    hit = [v for k, v in got["parts"].items() if k.startswith(at)]
                    if not hit:
                        raise Trouble(f"No part called '{at}'. There are: " + ", ".join(got["parts"]))
                    at = hit[0]
                if at:
                    say.update(at=at[:3], tall=at[3])
                say["middle"] = got["middle"]
                if ready:
                    at = cameras.look_pixel((m, pxm, tx, ty, 0), got["middle"])
                    left = zone or [0, 0]
                    say["start"] = [*ready, pxm, at[0] + seen["cam"]["pixels"][0] / 2 - left[0], at[1] + seen["cam"]["pixels"][1] / 2 - left[1]]
            else:
                say["known"] = past["camera"]
            say["relight"] = not got.get("own") and a.get("light") != "studio"
            if a.get("light") != "again" and not a.get("from"):
                say["light"] = past.get("light")
            tool = hashlib.sha1((HERE / "eye.py").read_bytes()).hexdigest()[:10] + ("" if isinstance(s, Studio) else " " + s.mark)      # a number of another version of the tool does not compare, nor of another engine
            # the same picture in another light, or another state, is not a change of the piece
            alike = not a.get("from") and past.get("tool") == tool and past.get("state") == a.get("state") and bool(past.get("relight")) == bool(say["relight"]) and a.get("light") != "again"
            same = alike and past.get("parts")
            last = note.with_suffix(".last.png")
            note.parent.mkdir(parents=True, exist_ok=True)
            if not same:
                last.unlink(missing_ok=True)
            say.update(names=got.get("names"), last=str(last), memory=str(note.with_suffix(".npz")), noise={k: p["noise"] for k, p in past["parts"].items()} if same else {})
            eye = subprocess.Popen(eye_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=plain_env())
            noise = []
            threading.Thread(target=lambda: noise.extend(eye.stderr), daemon=True).start()
            try:
                eye.stdin.write(json.dumps(say) + "\n")
                eye.stdin.flush()
                end = None
                for line in eye.stdout:
                    d = json.loads(line)
                    if "done" in d:
                        end = d["done"]
                        break
                    shot = s.ask({**ask, "cams": d["shoot"], "size": d["size"], "into": into, **{k: d[k] for k in ("how", "light", "suns") if d.get(k)}})
                    if not shot["ok"]:
                        return shot["text"], None, False
                    eye.stdin.write(json.dumps({"pictures": [f"{into}{i}.png" for i in range(len(d["shoot"]))]}) + "\n")
                    eye.stdin.flush()
            finally:
                eye.stdin.close()
                if eye.poll() is None:
                    eye.terminate()
                eye.wait()
            if end is None:
                raise Trouble("The second look stopped: " + "".join(noise)[-600:])
        was, now = (past.get("score") if alike else None), end["score"]
        total = end["total"]
        lines = [f"{pic.name}{' ' + str(zone) if zone else ''}: {total:.1f} of 100. " + ", ".join(f"{k} {v:.0f}" for k, v in now.items())]
        if was:
            d = {k: now[k] - was[k] for k in now if abs(now[k] - was[k]) >= .3}
            more = total - past["total"]
            lines.append(f"Since last time: {more:+.1f}" + (" (" + ", ".join(f"{k} {v:+.1f}" for k, v in d.items()) + ")" if d else "") + (". CLOSER" if more > .6 else ". FURTHER: consider undoing it" if more < -.6 else ". Too little to say: look at the pairs"))
        elif past.get("score") and not a.get("from"):
            lines.append("The light, the state or the tool changed: this number does not compare with the earlier one")
        q = end["camera"]
        told, parts = tell_parts(end.get("parts"), past["parts"] if same else {})
        lines += told or ["No number for each part: this state is one single mesh. Give the state that has its parts loose"]
        lines.append(f"Framing found: {abs(q[0]):.0f} degrees to its {'left' if q[0] >= 0 else 'right'}, {q[1]:.0f} from above, likeness {end['like']:.2f}" + (f", outline {end['outline'] * 100:.0f} %" if end["outline"] is not None else "") + (". TOO DIFFERENT TO JUDGE DETAILS: either it is another side (call again with another from), or large parts are missing or out of place. Write the list of parts of the picture, one by one, and say which yours lacks; put them in place with camera and compare (guide: picture) and come back" if end["like"] < .6 else ""))
        if say["relight"]:
            lines.append(tell_light(end["light"], q[0]))
        lines += [f"  {i + 1}. around pixel {z['at']}: " + "; ".join(z["say"]) for i, z in enumerate(end["zones"])]
        lines += [f"  Small light at pixel {z['at']} of the reference: yours has {z['has'] * 100:.0f} % of it" for z in end["lamps"][:6]]
        lines += [f"  Small spot of colour at pixel {z['at']} of the reference: yours has {max(0, z['has']) * 100:.0f} % of it" for z in end["spots"][:6]]
        lines.append("The number only serves to compare two versions of your piece in this same picture: 100 is never reached. LOOK at the pairs and name each thing that is different before touching anything")
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(json.dumps({"camera": q, "middle": say["middle"], "score": now, "total": total, "tool": tool, "from": a.get("from") or past.get("from"), "light": end.get("light") or past.get("light"), "relight": bool(say["relight"]), "state": a.get("state"), "parts": parts}))
        return "\n".join(lines) + f"\n({time.time() - t:.0f} s)", out.read_bytes() if out.is_file() else None, True

    def cost(self, a, project, env):
        """What the graphics card spends its time on: it needs a real screen size, and the card to itself."""
        size = a.get("size") or [1920, 1080]
        eye = a.get("eye") or []
        if eye and len(eye) != 6:
            raise Trouble("eye is six numbers, in metres: where the eye is and what it looks at: x y z  x y z")
        cmd = [godot(), "--path", str(project), "--resolution", "%dx%d" % tuple(size), "--disable-vsync", "--audio-driver", "Dummy", "-s", str(KIT / "project/voxel_forge/cost_check.gd"), "--", a["scene"]] + (["eye"] + [str(float(x)) for x in eye] if eye else [])
        with tempfile.TemporaryDirectory(prefix="studio-cost-") as room:
            for wait in (3, 10, 20, None):      # another program can hold the whole graphics card for a moment
                r = subprocess.run(screened(cmd, Path(room), size), env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
                if "Couldn't create Vulkan device" not in r.stdout + r.stderr or wait is None:
                    break
                time.sleep(wait)
        said = r.stdout + r.stderr
        if "COST:" not in said:
            raise Trouble("The cost could not be measured:\n" + "\n".join(said.splitlines()[-12:]))
        keep = [l for l in r.stdout.splitlines() if l.startswith(("  ", "COST:"))]
        return "\n".join(keep), "COST: " in r.stdout and "not found" not in r.stdout and "needs" not in r.stdout and "no 3D camera" not in r.stdout

    def call(self, name, args):
        """(text, picture or None, ok)"""
        args = dict(args)
        if name == "guide":
            topic = args.get("topic", "start")
            files = {"start": KIT / "SKILL.md", **{p.stem: p for p in (KIT / "references").glob("*.md")}}
            if topic not in files:
                raise Trouble("Topics: " + ", ".join(files))
            text = files[topic].read_text(encoding="utf-8")
            if topic == "soft":      # read from the code, so that the list of steps is never old
                text += "\n## The steps of each part (step)\n" + "".join(f"\n{name}, examples/parts/{name}.py:\n" + "".join(f"{i}. {w}\n" for i, w in enumerate(l, 1)) for name, l in part_steps().items())
            return text, None, True
        schema = next((t for t in TOOLS if t["name"] == name), {"inputSchema": {"properties": {}}})["inputSchema"]
        lack = [k for k in schema.get("required", []) if args.get(k) is None]
        if lack:
            raise Trouble(f"{name} needs {', '.join(lack)}")
        for key, rule in schema["properties"].items():
            need = rule.get("items", {}).get("required", [])
            if need and any(not isinstance(q, dict) or any(q.get(k) is None for k in need) for q in args.get(key) or []):
                raise Trouble(f"each of {key} of {name} needs {', '.join(need)}")
            if args.get(key) is not None and "enum" in rule and args[key] not in rule["enum"]:
                raise Trouble(f"{key} of {name} can be: " + ", ".join(rule["enum"]))
        if name in ("export", "view", "soft", "edit", "sheet", "ready"):
            return getattr(self, name)(args)
        if name in ("compare", "voxelize"):
            got = getattr(self, name + "_free")(args)
            if got is not None:
                return got
            args.pop("engine", None)
        if name == "simplify" and args["target"].endswith(".json"):
            return self.simplify_free(args)
        if name in ("compare", "voxelize", "simplify") or name in ("show", "critique") and not args["target"].lower().endswith((".glb", ".json")):
            need_godot(name)      # before a project is asked for: the way out does not need one
        seer = sighted(name)
        project = self.project(args, bool(seer) or name == "blueprint", name in ("show", "critique"))
        if name == "weigh":
            if not args["scene"].startswith("uid://"):
                at = Path(args["scene"].replace("res://", "", 1)).expanduser()
                at = (at if at.is_absolute() else project / at).resolve()
                if not at.is_file():
                    raise Trouble(f"No such scene: {at}. Give its res:// path, or its path inside {project}")
            need_godot("weigh")
            env = apart()
            cmd = [godot(), "--headless", "--path", str(project), "--fixed-fps", "60", "-s", str(KIT / "project/voxel_forge/heavy_check.gd"), "--", args["scene"]] + (["all"] if args.get("all") else [])
            r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
            keep = [l for l in (r.stdout + r.stderr).splitlines() if l.strip() and not l.startswith(("Godot Engine", "WARNING", "   at: ("))]
            if args.get("cost") or args.get("eye"):
                cost, ok = self.cost(args, project, env)
                return "\n".join(keep[:80] + [cost]), None, ok and "WEIGHT: OK" in r.stdout
            return "\n".join(keep[:80]), None, "WEIGHT: OK" in r.stdout
        if name not in ("show", "trace", "compare", "look", "camera", "measure", "critique", "blueprint", "simplify", "voxelize"):
            raise Trouble(f"Unknown tool: {name}")
        if name == "blueprint":
            return self.blueprint(args, project)
        if name == "simplify":
            return self.simplify(args, project)
        if name == "voxelize":
            return self.voxelize(args, project)
        if name == "critique":
            return self.critique(args, project)
        want = args.pop("engine", None)
        if name == "show" and (args["target"].endswith(".json") or glance.is_it(args["target"])):
            import forge
            full = Path(args["target"]).expanduser()
            full = (full if full.is_absolute() else project / full).resolve()
            if not full.is_file():
                raise Trouble(f"No such file: {full}")
            try:
                with self.lock:
                    s = self.engine(project, full, want, glance.lacks(args))
                    if not isinstance(s, Studio):
                        return s.show(args)
            except forge.Trouble as e:
                raise Trouble(str(e))
        if name == "look":
            args = {"refs": [{"path": str(find(p, project)), "zone": args.get("zone"), **marks_of(find(p, project))} for p in args["pictures"]]}
        elif name == "camera":
            args = solve(args, project)
        elif name == "measure":
            args = measures(args, project)
        elif name == "compare":
            paths = [find(p, project) for p in args.pop("references", None) or [args.get("reference")] if p]
            if not paths:
                raise Trouble("Give reference or references")
            args["reference"] = str(paths[0])
            zone = args.pop("zone", None)
            if not args.get("view"):
                cams = cameras_of(paths, zone)
                if cams:
                    args["refs"] = [{"path": str(p), "cam": c, "zone": zone} for p, c in zip(paths, cams)]
                    name = "match"
        say = args.pop("say", "")
        if name in ("camera", "measure"):
            name = "look"
        args["op"] = name
        if seer:
            text, pic, ok, took = sight(seer, args, project)
            return say + text + f"\n({took:.1f} s)", pic, ok
        for k in ("target", "reference"):      # a path inside the project, however it was written
            p = args.get(k)
            if p and not p.startswith("res://"):
                full = Path(p).expanduser()
                full = full if full.is_absolute() else project / p if (project / p).exists() or k == "target" else Path.cwd() / p
                args[k] = "res://" + full.resolve().relative_to(project).as_posix() if full.resolve().is_relative_to(project) else str(full.resolve())
        with self.lock:
            if project not in self.studios:
                self.studios[project] = Studio(project)
            s = self.studios[project]
            t = time.time()
            got = s.ask({k: v for k, v in args.items() if v is not None})
            text = say + got["text"] + f"\n({time.time() - t:.1f} s)"
            pic = Path(got["image"]).read_bytes() if got.get("image") and Path(got["image"]).is_file() else None
        return text, pic, got["ok"]


def answer(server, m):
    """The answer to one message of the protocol, or None if it asks for none."""
    if not isinstance(m, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "A message has to be an object"}}
    if "id" not in m or "method" not in m:
        return None
    what, a = m["method"], m.get("params")
    a = a if isinstance(a, dict) else {}
    if what == "initialize":
        result = {"protocolVersion": a.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "godot-studio", "version": "2.3.1"}, "instructions": "Call guide(start) before making anything. Then edit files and call show after every change."}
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
        return {"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": f"Unknown method: {what}"}}
    return {"jsonrpc": "2.0", "id": m["id"], "result": result}


def serve(server):
    out = sys.stdout
    sys.stdout = sys.stderr      # nothing but the protocol may be written there
    for raw in sys.stdin:
        try:
            d = answer(server, json.loads(raw))
        except ValueError:
            continue
        if d:
            out.write(json.dumps(d) + "\n")
            out.flush()


def listen(server, where):
    """The same protocol at a socket of this computer, one message per connection, for a program that cannot keep
    this one open (studio/ask.py). `stop` closes it at once, even in the middle of a look; alone, it closes after IDLE."""
    sys.stdout = sys.stderr
    if os.path.lexists(where):
        if not Path(where).is_socket():
            sys.exit(f"{where} exists and is not a socket: it was left as it is")
        with socket.socket(socket.AF_UNIX) as c:
            try:
                c.connect(where)
                sys.exit("Another studio already listens there")
            except OSError:      # left by one that was cut short
                Path(where).unlink(missing_ok=True)
    door = socket.socket(socket.AF_UNIX)
    was = os.umask(0o177)      # only for this user, from the first moment
    try:
        door.bind(where)
    finally:
        os.umask(was)
    door.listen(4)
    door.settimeout(5)
    atexit.register(lambda: Path(where).unlink(missing_ok=True))
    one, last, busy = threading.Lock(), [time.time()], [0]

    def attend(c):
        try:
            with c, c.makefile("rw", encoding="utf-8") as f:
                m = json.loads(f.readline())
                if isinstance(m, dict) and m.get("method") == "stop":
                    return os.kill(os.getpid(), signal.SIGTERM)
                busy[0] += 1
                try:
                    with one:
                        d = answer(server, m)
                finally:
                    busy[0] -= 1
                    last[0] = time.time()
                f.write(json.dumps(d) + "\n")
        except (ValueError, OSError):
            pass

    while busy[0] or time.time() - last[0] < IDLE:
        try:
            threading.Thread(target=attend, args=(door.accept()[0],), daemon=True).start()
        except socket.timeout:
            pass


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", nargs="*", help="show TARGET [PIECE] [STATE]; trace PICTURE; compare TARGET [PIECE] [STATE] --reference PICTURE; look PICTURE...; camera MARKS.json; blueprint --reference PICTURE --views front=X0,Y0,X1,Y1 ...; voxelize MESH --cubes N; export TARGET [PIECE] [STATE] --to ENGINE; view TARGET [PIECE] [STATE] [--reference PICTURE]; soft PIECE.py [--style toon|lowpoly] [--look head] [--step N] [--save PIECE.glb]; edit [lower|torso|leg] [--port N]; simplify TARGET [PIECE] [STATE] [--boxes N]; critique TARGET [PIECE] [STATE] --reference PICTURE --from TURN HEIGHT; weigh SCENE. Nothing: MCP server")
    p.add_argument("--project")
    p.add_argument("--listen", metavar="SOCKET", help="serve at this socket of the computer instead of the standard input")
    p.add_argument("--view")
    p.add_argument("--mode", default="shaded")
    p.add_argument("--reference", action="append", help="for compare it can be given several times")
    p.add_argument("--zone", nargs=4, type=float, help="part of the picture, in its pixels: left top right bottom")
    p.add_argument("--focus", nargs="+", help="name of a part, or X Y Z RADIUS")
    p.add_argument("--from", nargs=2, type=float, dest="seen", metavar=("TURN", "HEIGHT"), help="critique, the first time: from where the picture is seen, in degrees")
    p.add_argument("--light", choices=("studio", "own", "night", "picture", "again"))
    p.add_argument("--views", nargs="+", metavar="NAME=X0,Y0,X1,Y1", help="blueprint: front, back, left, right, top, top_head_up, top_head_left, top_head_right")
    p.add_argument("--cube", type=float, help="blueprint: pixels of a cube")
    p.add_argument("--split", type=int)
    p.add_argument("--unit", type=float)
    p.add_argument("--save")
    p.add_argument("--boxes", type=int, help="simplify: how many at most")
    p.add_argument("--keep", nargs="+", help="simplify: parts that deserve more boxes")
    p.add_argument("--cubes", type=float, help="voxelize: how many cubes tall")
    p.add_argument("--colours", type=int, help="voxelize: how many at most")
    p.add_argument("--mirror", action="store_true", help="voxelize: both halves equal")
    p.add_argument("--turn", type=float, help="voxelize: degrees around y, so that it faces +z")
    p.add_argument("--to", help="export: godot, roblox, unity, unreal, blender or web")
    p.add_argument("--levels", nargs="+", type=int, help="export: boxes of each level of distance")
    p.add_argument("--straight", action="store_true", help="sheet: legs brought to a vertical line")
    p.add_argument("--rows", type=int, help="sheet: heights at which it is read (200)")
    p.add_argument("--role", help="ready: hero, secondary, npc or prop")
    p.add_argument("--tier", help="ready: budget, mid or flagship")
    p.add_argument("--max", type=int, help="ready: triangles at most")
    p.add_argument("--lods", type=int, help="ready: lighter levels, 0 down to the far range")
    p.add_argument("--uneven", action="store_true", help="blueprint: its two halves are not equal")
    p.add_argument("--flat", action="store_true", help="critique: the picture is an exact flat view")
    p.add_argument("--only", nargs="+", help="only these parts, by the start of their name")
    p.add_argument("--clip", help="moments of this animation")
    p.add_argument("--style", help="soft: toon or lowpoly")
    p.add_argument("--look", help="soft: sheet, head, looks or clips")
    p.add_argument("--library", help="soft: a .glb with clips of a humanoid")
    p.add_argument("--still", action="store_true", help="soft: without clips")
    p.add_argument("--engine", choices=("glance", "godot"), help="show, compare, critique and voxelize of a .glb: who reads it. Also VOXEL_FORGE_ENGINE")
    p.add_argument("--step", type=int, help="soft: stop a part at this step")
    p.add_argument("--port", type=int, help="edit: port of its server (8765)")
    p.add_argument("--set", help='properties of the root node, as JSON: {"speed": 0.75}')
    p.add_argument("--top", action="store_true", help="add the top view")
    p.add_argument("--smooth", type=float, help="for --view lighter: degrees that neighbouring faces may lean apart")
    p.add_argument("--uv", type=float, help="for --view lighter: how far the drawing of two neighbours may be from continuing, in cubes")
    p.add_argument("--tall", type=float, help="real height of the reference, in metres")
    p.add_argument("--wide", type=float, help="real width of the reference")
    p.add_argument("--figure", type=int, help="which figure of the reference, from the left")
    p.add_argument("--crop", nargs=4, type=float, help="trace, and compare without camera: part of the reference: left top right bottom, 0 to 1. With camera and in critique use --zone, in pixels")
    p.add_argument("--limit", type=float, help="how much the background may change between neighbouring pixels (9)")
    p.add_argument("--times", nargs="+", type=float)
    p.add_argument("--all", action="store_true", help="weigh: also list the heaviest and densest meshes")
    p.add_argument("--cost", action="store_true", help="weigh: also measure where the time of the graphics card goes")
    p.add_argument("--eye", nargs=6, type=float, metavar=("X", "Y", "Z", "TO_X", "TO_Y", "TO_Z"), help="weigh --cost: where to look from and at what, in metres")
    p.add_argument("--size", nargs="+", type=int, metavar="PIXELS", help="weigh --cost: of the screen (1920 1080). soft: of the drawing, one number")
    p.add_argument("--out", default="sheet.png")
    a = p.parse_args()
    if a.what == ["tools"]:      # what the server offers, for those that wrap it (entries.mjs reads studio/tools.json)
        return print(json.dumps(TOOLS, indent=1))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    server = Server(a.project)
    if a.listen:
        return listen(server, a.listen)
    if not a.what:
        return serve(server)
    names = dict(zip(("target", "piece", "state") if a.what[0] == "show" else ("scene",), a.what[1:]))
    if a.what[0] == "show":
        focus = a.focus if a.focus is None or len(a.focus) == 1 else [float(x) for x in a.focus]
        names.update({k: v for k, v in (("view", a.view or "sheet"), ("mode", a.mode), ("reference", a.reference[0] if a.reference else None), ("focus", focus[0] if focus and len(focus) == 1 else focus), ("times", a.times), ("smooth", a.smooth), ("uv", a.uv), ("light", a.light), ("clip", a.clip), ("only", a.only), ("engine", a.engine), ("set", json.loads(a.set) if a.set else None), ("top", a.top)) if v})
    elif a.what[0] == "weigh":
        names.update({k: v for k, v in (("all", a.all), ("cost", a.cost), ("eye", a.eye), ("size", a.size)) if v})
    elif a.what[0] == "look":
        names = {"pictures": a.what[1:], "zone": a.zone}
    elif a.what[0] in ("camera", "measure"):
        names = json.loads(Path(a.what[1]).read_text(encoding="utf-8"))
    elif a.what[0] == "guide":
        names = {"topic": a.what[1] if len(a.what) > 1 else "start"}
    elif a.what[0] == "blueprint":
        names = {"reference": a.reference[0] if a.reference else None, "views": {v.split("=")[0]: [int(x) for x in v.split("=")[1].split(",")] for v in a.views or []}}
        names.update({k: v for k, v in (("cube", a.cube), ("split", a.split), ("unit", a.unit), ("save", a.save), ("mirror", False if a.uneven else None)) if v is not None})
    elif a.what[0] == "simplify":
        names = dict(zip(("target", "piece", "state"), a.what[1:]))
        names.update({k: v for k, v in (("boxes", a.boxes), ("keep", a.keep), ("save", a.save)) if v})
    elif a.what[0] == "view":
        names = dict(zip(("target", "piece", "state"), a.what[1:]))
        names.update({k: v for k, v in (("reference", a.reference[0] if a.reference else None), ("save", a.save)) if v})
    elif a.what[0] == "soft":
        names = {"target": a.what[1]} if len(a.what) > 1 else {}
        names.update({k: v for k, v in ((k, getattr(a, k)) for k in ("style", "look", "clip", "save", "library", "still", "step")) if v is not None and v is not False})
        names.update({"size": a.size[0]} if a.size else {})
    elif a.what[0] == "edit":
        names = {k: v for k, v in (("part", a.what[1] if len(a.what) > 1 else None), ("port", a.port), ("save", a.save)) if v is not None}
    elif a.what[0] == "sheet":
        names = {"target": a.what[1]} if len(a.what) > 1 else {}
        names.update({k: v for k, v in (("save", a.save), ("views", a.views), ("straight", a.straight), ("rows", a.rows)) if v})
    elif a.what[0] == "ready":
        names = {"target": a.what[1]} if len(a.what) > 1 else {}
        names.update({k: v for k, v in (("role", a.role), ("tier", a.tier), ("engine", a.to), ("max", a.max), ("lods", a.lods), ("save", a.save)) if v is not None})
    elif a.what[0] == "export":
        names = dict(zip(("target", "piece", "state"), a.what[1:]))
        names.update({k: v for k, v in (("to", a.to), ("levels", a.levels), ("keep", a.keep), ("save", a.save)) if v})
    elif a.what[0] == "voxelize":
        names = dict(zip(("target", "piece", "state"), a.what[1:]))
        names.update({k: v for k, v in (("cubes", a.cubes), ("colours", a.colours), ("mirror", a.mirror), ("turn", a.turn), ("only", a.only), ("save", a.save), ("engine", a.engine)) if v})
    elif a.what[0] == "critique":
        focus = a.focus if a.focus is None or len(a.focus) == 1 else [float(x) for x in a.focus]
        names = dict(zip(("target", "piece", "state"), a.what[1:]))
        names.update({k: v for k, v in (("reference", a.reference[0] if a.reference else None), ("zone", a.zone), ("from", a.seen), ("light", a.light), ("flat", a.flat), ("only", a.only), ("engine", a.engine), ("focus", focus[0] if focus and len(focus) == 1 else focus)) if v})
    elif a.what[0] in ("trace", "compare"):
        names = dict(zip(("reference",) if a.what[0] == "trace" else ("target", "piece", "state"), a.what[1:]))
        names.update({k: v for k, v in (("reference", a.reference[0] if a.reference and a.what[0] == "compare" else None), ("references", a.reference if a.reference and len(a.reference) > 1 else None), ("zone", a.zone), ("view", a.view if a.what[0] == "compare" else None), ("tall", a.tall), ("wide", a.wide), ("figure", a.figure), ("crop", a.crop), ("limit", a.limit), ("engine", a.engine)) if v})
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
