#!/usr/bin/env python3
"""Checks the studio through the same door an agent uses. Needs Godot:   python3 studio/test_studio.py"""
import base64, json, math, os, re, select, shutil, signal, struct, subprocess, sys, tempfile, time, unittest, urllib.request, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cameras
import studio
try:
    studio.godot()
    NO_GODOT = None
except studio.Trouble as e:
    NO_GODOT = f"needs Godot: {e}"
needs_godot = unittest.skipIf(NO_GODOT, NO_GODOT or "")
BOX = {"parts": [{"name": "a", "do": [["box", [0, 0, 0], [2, 2, 2], "#ffffff"]]}]}
DEP = "extends RefCounted\nstatic func tall() -> float: return 1.0\n"
LIB = """extends RefCounted
const Dep := preload("res://dep.gd")
const LIST := {"post": {"states": ["a"], "tris": 100, "floor": true}, "ball": {"states": ["a"], "tris": 10}}
static func make(k: String, _s: String) -> Node3D:
	var n := Node3D.new()
	var o := MeshInstance3D.new()
	o.name = k
	o.mesh = BoxMesh.new() if k == "post" else SphereMesh.new()
	o.scale = Vector3(.3, Dep.tall(), .3)
	o.position.y = Dep.tall() * .5
	n.add_child(o)
	# more
	return n
"""
TWIN = """var q := o.duplicate()
	q.material_override = StandardMaterial3D.new()
	q.material_override.albedo_color = Color.RED
	q.scale.x = .15
	n.add_child(q)"""
INSIDE_OUT = """var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	var f := BoxMesh.new().get_faces()
	f.reverse()
	for v in f: t.add_vertex(v)
	o.mesh = t.commit()"""

STANDS = """extends SceneTree
const Cubes := preload("res://voxel_forge/cubes.gd")
const Rig := preload("res://voxel_forge/rig.gd")
func area(m: Mesh) -> float:
	var f := m.get_faces()
	var a := 0.0
	for i in range(0, f.size(), 3): a += (f[i + 1] - f[i]).cross(f[i + 2] - f[i]).length() * .5
	return a
func _init() -> void:
	print("ANIMALS load ", load("res://voxel_forge/beast.gd").can_instantiate())      # they extend rig.gd: a repeated name breaks them
	var m := []
	for w: Dictionary in [{}, {Color.RED: [4, 2, true]}]:
		var c := Cubes.new(.1)
		c.wear = w
		c.box(Vector3i(-2, 0, -2), Vector3i(2, 1, 2), Color.RED)
		c.box(Vector3i(0, 2, 0), Vector3i(0, 4, 0), Color.RED)
		m.append(c.mesh())
	var big := func(k: int) -> bool: return Array(m[k].surface_get_arrays(0)[Mesh.ARRAY_TEX_UV2]).all(func(v: Vector2) -> bool: return v.x >= 262144.0)
	var plain := Array(m[0].surface_get_arrays(0)[Mesh.ARRAY_TEX_UV]).all(func(v: Vector2) -> bool: return v.x < 256.0 and v.y < 256.0)
	print("WEAR same shape ", is_equal_approx(area(m[0]), area(m[1])), ", marked ", big.call(1), ", plain untouched ", plain and not big.call(0))
	var r := Rig.new({"Hips": ["", Vector3(0, 1, 0)], "Spine": ["Hips", Vector3(0, 1.1, 0)], "LeftUpperArm": ["Spine", Vector3(.2, 1.5, 0)], "LeftLowerArm": ["LeftUpperArm", Vector3(.2, 1.2, 0)], "LeftPad": ["LeftUpperArm", Vector3(.2, 1.2, 0)]})
	r.stand = {"LeftUpperArm": Vector3(0, 0, PI / 2)}      # drawn straight down, and it stands open
	r.follow = {"LeftPad": ["LeftLowerArm", .5]}
	r.moves = ["crouch"]
	var b := BoxMesh.new()
	b.size = Vector3(.02, .02, .02)
	r.add("LeftLowerArm", _put(b, Vector3(.2, 1.0, 0)), "forearm")
	var n := r.build(null)
	root.add_child(n)
	var sk: Skeleton3D = n.get_node("Skeleton3D")
	var at: Vector3 = sk.get_node("forearm").mesh.get_aabb().get_center()
	var a: Animation = n.get_node("AnimationPlayer").get_animation("crouch")
	var t := a.find_track("Skeleton3D:LeftUpperArm", Animation.TYPE_ROTATION_3D)
	print("STAND mesh %.2f clip %.2f" % [at.distance_to(Vector3(.7, 1.5, 0)), a.rotation_track_interpolate(t, 0.0).angle_to(Quaternion(Vector3.BACK, PI / 2))])
	var half := a.rotation_track_interpolate(a.find_track("Skeleton3D:LeftPad", Animation.TYPE_ROTATION_3D), 1.2).get_angle()
	print("FOLLOW half %.2f" % (half / a.rotation_track_interpolate(a.find_track("Skeleton3D:LeftLowerArm", Animation.TYPE_ROTATION_3D), 1.2).get_angle()))
	n.free()
	quit()
func _put(m: Mesh, p: Vector3) -> Mesh:
	var s := SurfaceTool.new()
	s.append_from(m, 0, Transform3D(Basis(), p))
	return s.commit()
"""
TWICE = """extends SceneTree
const Cubes := preload("res://cubes.gd")
func _init() -> void:
	var bad := 0
	for k in 40:
		seed(k)
		var c := Cubes.new(1.0)
		for y in 12:      # a limb that gets wider and narrower, as legs do
			var a := Vector2i(randi_range(-3, -1), randi_range(1, 4))
			var b := Vector2i(randi_range(-3, -1), randi_range(1, 4))
			for x in range(a.x, a.y): for z in range(b.x, b.y): c.put(Vector3i(x * (1 if k % 2 else -1), y, z), Color.RED)      # the right side, from the outside in
		for h: RefCounted in c.split(func(p: Vector3i) -> bool: return p.y >= 6, Vector3(0, 6, 0), 2.6):
			var should := 0
			for p: Vector3i in h.cells: for d: Vector3i in Cubes.DIRS: should += int(not h.cells.has(p + d))
			var f: PackedVector3Array = h.mesh().get_faces()
			var is_ := 0.0
			for i in range(0, f.size(), 3): is_ += (f[i + 1] - f[i]).cross(f[i + 2] - f[i]).length() * .5
			bad += int(absf(is_ - should) > .01)
	print("TWICE %d of 80" % bad)
	quit()
"""
TANGENTS = """extends SceneTree
const L := preload("res://lighten.gd")
func squares(many: int) -> Mesh:
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in many: for c: Vector2 in [Vector2(0, 0), Vector2(0, 1), Vector2(1, 1), Vector2(0, 0), Vector2(1, 1), Vector2(1, 0)]:
		t.set_normal(Vector3.BACK)
		t.set_uv(Vector2(i + c.x, c.y))
		t.add_vertex(Vector3(i + c.x, c.y, 0))
	t.generate_tangents()
	return t.commit()
func _init() -> void:
	var two: Array = L.mesh(squares(2))
	var g: Variant = two[0].surface_get_arrays(0)[Mesh.ARRAY_TANGENT]
	var one := squares(1)
	print("LIGHT ", two[2], " ", g != null, " ", [snappedf(g[0], .01), snappedf(g[1], .01), snappedf(g[2], .01)], " same ", one.surface_get_arrays(0) == L.mesh(one)[0].surface_get_arrays(0))
	quit()
"""
FACE = """extends SceneTree
const Rig := preload("res://voxel_forge/rig.gd")
func lid(y: float) -> Mesh:
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	for v: Vector3 in [Vector3(-.1, 1, .1), Vector3(0, y, .1), Vector3(.1, 1, .1)]:
		t.set_normal(Vector3.BACK)
		t.set_color(Color.RED)
		t.add_vertex(v)
	return t.commit()
func _init() -> void: run.call_deferred()
func run() -> void:
	seed(3)
	var r := Rig.new({"Hips": ["", Vector3(0, .5, 0)], "Head": ["Hips", Vector3(0, .9, 0)]})
	r.moves = ["idle"]
	r.add("Head", BoxMesh.new())
	r.face("Head", lid(1.1), {"blink": lid(1.01), "laugh": lid(1.02)}, {"laugh": 1.0}, {"idle": "laugh"})
	var b := r.build(StandardMaterial3D.new(), true)
	root.add_child(b)
	await process_frame
	var f := b.get_node("Face")
	f.set_process(false)
	b.get_node("AnimationPlayer").stop()
	var n := 0
	var deep := 0.0
	var long := 0.0
	var now := 0.0
	for i in 60 * 40:
		f._process(1.0 / 60)
		var v: float = f.mesh.get_blend_shape_value(0)
		if v > 0.0 and now == 0.0: n += 1
		now = now + 1.0 / 60 if v > 0.0 else 0.0
		deep = maxf(deep, v)
		long = maxf(long, now)
	f.express("laugh", 1.0)
	var shut := 0.0
	for i in 30: f._process(1.0 / 60)
	var laugh: float = f.mesh.get_blend_shape_value(1)
	f.blink()
	for i in 12:
		f._process(1.0 / 60)
		shut = maxf(shut, f.mesh.get_blend_shape_value(0) + f.mesh.get_blend_shape_value(1))
	for i in 60: f._process(1.0 / 60)
	var after: float = f.mesh.get_blend_shape_value(1)
	b.get_node("AnimationPlayer").play("idle")
	for i in 30: f._process(1.0 / 60)
	print("FACE ", JSON.stringify({"blinks": n, "deepest": deep, "longest": long, "laugh": laugh, "after": after, "clip": f.mesh.get_blend_shape_value(1), "shut": shut}))
	quit()
"""


class Studio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        (cls.dir / "project.godot").write_text('config_version=5\n\n[application]\n\nconfig/name="Test"\nconfig/features=PackedStringArray("4.8", "Forward Plus")\n')
        cls.p = subprocess.Popen([sys.executable, str(HERE / "studio.py"), "--project", str(cls.dir)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        cls.n = 0
        cls.ask("initialize", {"protocolVersion": "2025-06-18"})

    @classmethod
    def tearDownClass(cls):
        cls.p.stdin.close()
        cls.p.wait(20)
        cls.p.stdout.close()
        cls.tmp.cleanup()

    @classmethod
    def ask(cls, method, params):
        cls.n += 1
        cls.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": cls.n, "method": method, "params": params}) + "\n")
        cls.p.stdin.flush()
        return json.loads(cls.p.stdout.readline())["result"]

    def setUp(self):
        self.write()

    def write(self, more="", lib=LIB, dep=DEP):
        (self.dir / "dep.gd").write_text(dep)
        (self.dir / "lib.gd").write_text(lib.replace("# more", more or "pass"))

    def show(self, **a):
        r = self.ask("tools/call", {"name": "show", "arguments": {"target": "lib.gd", **a}})
        return r["content"][0]["text"], len(r["content"]) > 1, r["isError"]

    @needs_godot
    def test_good_piece(self):
        text, pic, bad = self.show(piece="post")
        self.assertIn("post a: OK", text)
        self.assertIn("30.0 x 100.0 x 30.0 cm" if "cm" in text else "0.30 x 1.00 x 0.30 m", text)
        self.assertTrue(pic and not bad)

    @needs_godot
    def test_library_with_rows(self):
        """A game that already had its list as rows is read too: its states are the first list of words."""
        rows = LIB.replace('const LIST := {"post": {"states": ["a"], "tris": 100, "floor": true}, "ball": {"states": ["a"], "tris": 10}}', 'const LIST := {"post": ["Post", "Posts", ["new", "old"], "To the floor"], "ball": ["Ball", .2]}')
        self.assertNotEqual(rows, LIB)
        self.write(lib=rows)
        text, pic, bad = self.show(piece="post", state="old")
        self.assertIn("post old: OK", text)
        self.assertTrue(pic and not bad)
        text, _, bad = self.show(piece="post", state="none")
        self.assertIn("post (new, old)", text)
        self.assertTrue(bad)

    @needs_godot
    def test_listens_at_a_socket(self):
        """studio.py --listen and ask.py: what a program that cannot keep the studio open uses. `stop` closes it."""
        where = str(self.dir / "s.sock")
        p = subprocess.Popen([sys.executable, str(HERE / "studio.py"), "--project", str(self.dir), "--listen", where], stderr=subprocess.DEVNULL)
        try:
            (self.dir / "ask.json").write_text(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "show", "arguments": {"target": "lib.gd", "piece": "post"}}}))
            ask = [sys.executable, str(HERE / "ask.py"), where, str(self.dir / "ask.json"), str(self.dir / "got.json"), "90"]
            self.assertEqual(subprocess.run([*ask[:2], str(self.dir / "nobody.sock"), *ask[3:]]).returncode, 3)
            for _ in range(100):
                if subprocess.run(ask).returncode != 3:
                    break
                __import__("time").sleep(.1)
            got = json.loads((self.dir / "got.json").read_text())["result"]
            self.assertEqual(os.stat(where).st_mode & 0o777, 0o600)
            # a second one does not take its place, and a file of the user is never deleted
            mine = self.dir / "mine.txt"
            mine.write_text("of the user")
            for at, why in ((where, "already listens"), (str(mine), "not a socket")):
                r = subprocess.run([sys.executable, str(HERE / "studio.py"), "--project", str(self.dir), "--listen", at], capture_output=True, text=True, timeout=20)
                self.assertEqual(r.returncode, 1)
                self.assertIn(why, r.stderr)
            self.assertEqual(mine.read_text(), "of the user")
            self.assertIn("post a: OK", got["content"][0]["text"])
            self.assertEqual(got["content"][1]["type"], "image")
            import ask as client
            client.stop(where)
            self.assertEqual(p.wait(20), 0)
            self.assertFalse(Path(where).exists())
        finally:
            p.kill()
            p.wait()

    @needs_godot
    def test_weight_says_what_could_be_drawn(self):
        """Small shapes lying on a large one are most of the triangles: it says so, and the weight view lists them."""
        knobs = "for i in 40:\n\t\tvar b := MeshInstance3D.new()\n\t\tb.mesh = SphereMesh.new()\n\t\tb.mesh.radial_segments = 8\n\t\tb.mesh.rings = 4\n\t\tb.scale = Vector3.ONE * .03\n\t\tb.position = Vector3(.15, .05 + i * .022, 0)\n\t\tn.add_child(b)"
        self.write(knobs, lib=LIB.replace('"tris": 100, ', ""))
        text, pic, bad = self.show(piece="post", view="weight")
        self.assertIn("DECIDE:", text)
        self.assertIn("40 small shapes", text)
        self.assertRegex(text, r"Weight: \d+ triangles in 41 shapes of 2 kinds")
        self.assertIn("40 x 80 triangles", text)
        self.assertTrue(pic and not bad)
        self.write(lib=LIB.replace('"tris": 100, ', ""))
        self.assertNotIn("DECIDE", self.show(piece="post")[0])

    @needs_godot
    def test_all_pieces(self):
        text, pic, _ = self.show()
        self.assertIn("BAD ball", text)      # over its limit of triangles
        self.assertIn("ok  post", text)
        self.assertTrue(pic)

    @needs_godot
    def test_reloads_what_it_depends_on(self):
        self.show(piece="post")
        self.write(dep=DEP.replace("1.0", "1.5"))
        text, _, _ = self.show(piece="post", view="before")
        self.assertIn("0.30 x 1.50 x 0.30 m", text)

    @needs_godot
    def test_syntax_error_says_where(self):
        self.write(lib=LIB.replace("Node3D.new()", "Node3D.new("))
        text, _, bad = self.show(piece="post")
        self.assertTrue(bad)
        self.assertIn("res://lib.gd:5", text)

    @needs_godot
    def test_running_error_is_not_ok(self):
        self.write("var z = null\n\tz.go()")
        text, _, bad = self.show(piece="post")
        self.assertTrue(bad)
        self.assertIn("res://lib.gd:13", text)

    @needs_godot
    def test_finds_flicker(self):
        self.write(TWIN)
        self.assertIn("two faces flicker", self.show(piece="post")[0])

    @needs_godot
    def test_finds_inside_out(self):
        self.write(INSIDE_OUT)
        self.assertIn("look inwards", self.show(piece="post")[0])

    @needs_godot
    def test_finds_floating(self):
        self.write("o.position.y += .2")
        self.assertIn("stand on the ground", self.show(piece="post")[0])

    @needs_godot
    def test_unknown_piece_lists_the_real_ones(self):
        text, _, bad = self.show(piece="nothing")
        self.assertTrue(bad)
        self.assertIn("post (a)", text)

    @needs_godot
    def test_measures_what_the_eye_misses(self):
        two = """o.name = "leg 1"
	var q := o.duplicate()
	q.name = "leg 2"
	n.add_child(q)
	q.position.x = {x}
	q.scale.y = {y}
	q.position.y = {y} * .5"""
        self.write(two.format(x=.3, y=.95))
        self.assertIn("almost equal", self.show(piece="post")[0])
        self.write(two.format(x=.35, y=1.0))
        self.assertIn("not joined to the rest: 5.0 cm", self.show(piece="post")[0])
        self.write(two.format(x=.3, y=1.0))
        self.assertNotIn("DECIDE", self.show(piece="post")[0])

    @needs_godot
    def test_budget_of_the_game(self):
        free = LIB.replace('"tris": 100, ', "")
        self.write(lib=free)
        self.assertNotIn("udget", self.show(piece="post")[0])
        self.write(lib=free + '\nconst BUDGET := "mid"\n')
        self.assertIn("Budget: within the 500 to 2000 of a medium prop on the 'mid' budget", self.show(piece="post")[0])
        self.write(lib=free.replace('"floor": true', '"floor": true, "class": "small"') + '\nconst BUDGET := "budget"\n')
        text = self.show(piece="post")[0]
        self.assertNotIn("DECIDE", text)
        self.write(lib=free.replace('"floor": true', '"floor": true, "joins": {"ball": 2}') + '\nconst BUDGET := "budget"\n')
        self.assertIn("an assembly of ball x 2", self.show(piece="post")[0])
        (self.dir / "voxel_forge.json").write_text('{"budget": "budget"}')
        self.write("var q := MeshInstance3D.new()\n\tq.mesh = SphereMesh.new()\n\tq.scale = Vector3.ONE * .1\n\tq.position.y = .5\n\tn.add_child(q)", lib=free.replace('"floor": true', '"floor": true, "class": "small"'))
        text = self.show(piece="post")[0]
        (self.dir / "voxel_forge.json").unlink()
        self.assertIn("1 kind of part, 4224 triangles between them, over the budget of a part of that size on 'budget' (150): 4224 triangles (takes 150)", text)

    @needs_godot
    def test_lighter(self):
        """Four flat squares that look the same become one: the Rust program is built only if cargo is there."""
        exe = HERE.parent / "native" / "lighten" / "target" / "release" / "lighten"
        if not exe.exists(): self.skipTest("native/lighten is not built: cargo build --release")
        self.write("var st := SurfaceTool.new()\n\tst.begin(Mesh.PRIMITIVE_TRIANGLES)\n\tfor i in 4:\n\t\tvar a := Vector3(i % 2, 2 + i / 2, 0) * .1\n\t\tfor c: Vector2 in [Vector2(0, 0), Vector2(0, 1), Vector2(1, 1), Vector2(0, 0), Vector2(1, 1), Vector2(1, 0)]:\n\t\t\tst.set_normal(Vector3.BACK)\n\t\t\tst.set_color(Color.WHITE)\n\t\t\tst.set_uv(Vector2(a.x, a.y) * 10 + c)\n\t\t\tst.set_uv2(Vector2.ZERO)\n\t\t\tst.add_vertex(a + Vector3(c.x, c.y, 0) * .1)\n\to.mesh = st.commit()\n\to.scale = Vector3.ONE\n\to.position = Vector3.ZERO")
        text, pic, bad = self.show(piece="post", view="lighter")
        self.assertIn("Lighter: 8 triangles -> 2 (75 % less)", text)
        self.assertTrue(pic and not bad)
        # the tangents of a normal map are made again, and what gains nothing comes back as it was
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "project.godot").write_text("config_version=5\n")
            shutil.copy(HERE.parent / "project/voxel_forge/lighten.gd", tmp)
            (Path(tmp) / "t.gd").write_text(TANGENTS)
            r = subprocess.run([shutil.which(os.environ.get("GODOT", "godot")) or "godot4", "--headless", "--path", tmp, "-s", "t.gd"], capture_output=True, text=True, timeout=60, env={**os.environ, "VOXEL_FORGE_LIGHTEN": str(exe)})
            self.assertNotIn("ERROR", r.stdout + r.stderr)
            self.assertIn("LIGHT 2 true [1.0, 0.0, 0.0] same true", r.stdout)

    @needs_godot
    def test_brief(self):
        lib = LIB.replace('"tris": 100,', '"tris": 100, "size": [0.3, 1.2, 0.3], "parts": ["lid"], "must": ["Is it a post?"],')
        self.write(lib=lib)
        text, _, _ = self.show(piece="post")
        self.assertIn("tall 1.000 m, wanted 1.200", text)
        self.assertIn("the part 'lid' is in the brief", text)
        self.assertIn("1. Is it a post?", text)

    def picture(self):
        """A dark post of 60 x 200 on a light background that changes slowly, with a frame of 100 around."""
        rows = b""
        for y in range(400):
            rows += b"\0" + b"".join(bytes((40, 60, 90) if 130 <= x < 190 and 100 <= y < 300 else (225 - y // 20,) * 3) for x in range(320))
        chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        path = self.dir / "ref.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 320, 400, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
        return str(path)

    def call_tool(self, name, **args):
        r = self.ask("tools/call", {"name": name, "arguments": args})
        return r["content"][0]["text"], r["isError"]

    @needs_godot
    def test_many_equal_names_do_not_hide_the_rest(self):
        """Thirty boards with one name gave hundreds of warnings, and an agent stopped reading them."""
        (self.dir / "rack.gd").write_text("""extends RefCounted
const LIST := {"rack": {"states": ["new"], "parts": ["frame", "group"]}}
static func make(_k: String, _s: String) -> Node3D:
	var n := Node3D.new()
	var g := Node3D.new()
	g.name = "group"
	n.add_child(g)
	for i in 24:
		var o := MeshInstance3D.new()
		var b := BoxMesh.new()
		b.size = Vector3(1.0 + i * .008, .1, .1)
		o.mesh = b
		o.name = "frame %d" % i
		o.position = Vector3(0, .05 + i * .1, 0)
		g.add_child(o)
	return n
""")
        text, _ = self.call_tool("show", target="rack.gd", piece="rack")
        many = re.search(r"(\d+) TO DECIDE", text)
        self.assertTrue(many, text)
        self.assertLess(int(many[1]), 12, text)
        self.assertRegex(text, r"And \d+ more like this between the parts called 'frame'")
        self.assertIn("'group' exists, but it only groups others", text)

    @needs_godot
    def test_reads_a_picture(self):
        text, bad = self.call_tool("trace", reference=self.picture(), tall=2.0)
        self.assertFalse(bad, text)
        self.assertRegex(text, r"Figure: 0\.(59|60|61)\d wide x 2\.000 tall m")
        self.assertIn("Color(0.16, 0.24, 0.35)", text)

    @needs_godot
    def test_compares_with_a_picture(self):
        ref = self.picture()
        text, bad = self.call_tool("compare", target="lib.gd", piece="post", reference=ref, tall=1.0)
        self.assertRegex(text, r"outlines match (9[5-9]|100) %", text)
        text, bad = self.call_tool("compare", target="lib.gd", piece="post", reference=ref, tall=2.0)
        self.assertIn("Reference 0.6", text)
        self.assertIn("Far", text)

    @needs_godot
    def test_camera_from_marks(self):
        """A box marked in two pictures taken from known places: cameras, hidden corners and margins."""
        box = {f"{a}{b}{c}": [(-.15, .15)[a], b * 1.0, (-.15, .15)[c]] for a in (0, 1) for b in (0, 1) for c in (0, 1)}
        ref, pics = self.picture(), []
        for i, (yaw, up) in enumerate(((-30, 20), (50, 25))):
            m = cameras.looking(yaw, up)
            cam = (m, 200.0, -.5 * m[0][1], -.5 * m[1][1], .25)
            path = self.dir / f"view{i}.png"
            path.write_bytes(Path(ref).read_bytes() + bytes([i]))
            px = {n: [q + s / 2 for q, s in zip(cameras.look_pixel(cam, p), (320, 400))] for n, p in box.items()}
            axes = {ax: [[*px[a], *px[b]] for a, b in pairs] for ax, pairs in (("x", (("001", "101"), ("011", "111"))), ("y", (("001", "011"), ("101", "111"))), ("z", (("100", "101"), ("110", "111"))))}
            pics.append({"reference": f"view{i}.png", "points": px, "axes": axes})
        known = {n: box[n] for n in ("000", "110", "101")}
        text, bad = self.call_tool("camera", pictures=pics, known=known, fresh=True)
        self.assertFalse(bad, text)
        self.assertIn("view0.png: camera 30 degrees to the right of the thing, 20 from above", text)
        self.assertIn("view1.png: camera 50 degrees to the left of the thing, 25 from above", text)
        self.assertRegex(text, r"011: -0\.1[45]\d, \+(1\.00|0\.99)\d, \+0\.1[45]\d")
        self.assertNotIn("NOT RELIABLE", text)
        # a wrong mark is named, and the earlier ones are remembered
        text, _ = self.call_tool("camera", pictures=[{"reference": "view0.png", "points": {"011": [40, 300]}}])
        self.assertRegex(text, r"LOOK AGAIN: '011' in .*view0.png")
        self.assertIn("view0.png: camera 30 degrees to the right of the thing, 20 from above", text)
        # one picture alone does not know the depth of a loose point
        text, _ = self.call_tool("camera", pictures=[{"reference": "view0.png", "points": {**pics[0]["points"], "loose": [170, 120]}}], known=known, fresh=True)
        self.assertRegex(text, r"loose: .*\?")
        self.assertIn("NOT RELIABLE", text)      # without edges it says so
        text, bad = self.call_tool("compare", target="lib.gd", piece="post", references=["view0.png"])
        self.assertIn("inside", text)
        text, bad = self.call_tool("look", pictures=["view0.png", "view1.png"], zone=[100, 50, 220, 200])
        self.assertFalse(bad, text)

    @needs_godot
    def test_flat_camera_of_a_scene(self):
        """view: camera ignored that a camera had no perspective: it changed its size, and the photo stayed the same."""
        show = """extends RefCounted
const LIST := {"s": {"states": ["a"]}}
static func make(_k: String, _s: String) -> Node3D:
	var n := Node3D.new()
	var o := MeshInstance3D.new()
	o.mesh = BoxMesh.new()
	n.add_child(o)
	var c := Camera3D.new()
	c.projection = Camera3D.PROJECTION_ORTHOGONAL
	c.size = %s
	c.position.z = 5
	c.current = true
	n.add_child(c)
	return n
"""
        seen = []
        for size in ("2.0", "8.0"):
            (self.dir / "flat.gd").write_text(show % size)
            r = self.ask("tools/call", {"name": "show", "arguments": {"target": "flat.gd", "view": "camera"}})
            seen.append(next(c["data"] for c in r["content"] if c["type"] == "image"))
        self.assertNotEqual(*seen)

    @needs_godot
    def test_uneven_detail(self):
        """A part with cubes of another size looks brought from another game. Half of them for details, stretched bars and joined meshes are fine."""
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        for f in ("cubes.gd", "cubes.gdshader"):
            (self.dir / "voxel_forge" / f).write_text((HERE.parent / "project/voxel_forge" / f).read_text())
        (self.dir / "grain.gd").write_text("""extends RefCounted
const Cubes := preload("res://voxel_forge/cubes.gd")
const LIST := {"good": {"states": ["a"]}, "half": {"states": ["a"]}, "fine": {"states": ["a"]}, "odd": {"states": ["a"]}, "joined": {"states": ["a"]}, "meant": {"states": ["a"], "mixed": true}, "blurred": {"states": ["a"]}}
static func make(k: String, _s: String) -> Node3D:
	var n := Node3D.new()
	if k == "blurred":
		var im := Image.create(256, 256, false, Image.FORMAT_RGB8)
		im.fill(Color.RED)
		for i in 2:
			var b := BoxMesh.new()
			b.size = Vector3.ONE * (1.0 if i == 0 else .2)
			var c := StandardMaterial3D.new()
			c.albedo_texture = ImageTexture.create_from_image(im)
			_part(n, b, "box" if i == 0 else "small", c, Vector3(0, b.size.y * .5, i * .8))
		return n
	var look := ShaderMaterial.new()
	look.shader = preload("res://voxel_forge/cubes.gdshader")
	var a := Cubes.new(.03)
	a.box(Vector3i(-6, 0, -6), Vector3i(6, 12, 6), Color.RED)
	var s: float = {"good": .03, "half": .015, "fine": .008, "odd": .02, "joined": .008, "meant": .008}[k]
	var b := Cubes.new(s)
	var h := int(.06 / s)
	b.box(Vector3i(-h, 0, -h), Vector3i(h, h * 2, h), Color.BLUE)
	var up := Vector3(0, .392, 0)
	if k == "joined":
		var t := SurfaceTool.new()
		t.append_from(a.mesh(), 0, Transform3D())
		t.append_from(b.mesh(), 0, Transform3D(Basis(Vector3.UP, .4), up))
		_part(n, t.commit(), "all", look)
		return n
	_part(n, a.mesh(), "trunk", look)
	_part(n, b.mesh(), "hat", look, up)
	return n
static func _part(n: Node3D, m: Mesh, name: String, k: Material, at := Vector3.ZERO) -> void:
	var o := MeshInstance3D.new()
	o.mesh = m
	o.name = name
	o.position = at
	o.material_override = k
	n.add_child(o)
""")
        said = {k: self.call_tool("show", target="grain.gd", piece=k)[0] for k in ("good", "half", "fine", "odd", "joined", "meant", "blurred")}
        for k in ("good", "half", "meant"):
            self.assertNotIn("uneven", said[k])
        self.assertIn("'hat'", said["fine"])
        self.assertIn("has cubes of 0.8 cm, and most of the piece 3.0 cm: 3.8 times finer", said["fine"])
        self.assertIn("has cubes of 2.0 cm", said["odd"])
        self.assertIn("has cubes of 0.8 cm", said["joined"])
        self.assertIn("'small'", said["blurred"])
        self.assertIn("5.0 times finer", said["blurred"])

    @needs_godot
    def test_uneven_library(self):
        """One piece of the set with cubes of another size."""
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        for f in ("cubes.gd", "cubes.gdshader"):
            (self.dir / "voxel_forge" / f).write_text((HERE.parent / "project/voxel_forge" / f).read_text())
        (self.dir / "family.gd").write_text("""extends RefCounted
const Cubes := preload("res://voxel_forge/cubes.gd")
const LIST := {"table": {"states": ["a"]}, "chair": {"states": ["a"]}, "cup": {"states": ["a"]}, "lamp": {"states": ["a"]}}
static func make(k: String, _s: String) -> Node3D:
	var c := Cubes.new({"table": .03, "chair": .03, "cup": .015, "lamp": .011}[k])
	c.box(Vector3i(-5, 0, -5), Vector3i(5, 9, 5), Color.RED)
	var o := MeshInstance3D.new()
	o.mesh = c.mesh()
	o.material_override = ShaderMaterial.new()
	o.material_override.shader = preload("res://voxel_forge/cubes.gdshader")
	return o
""")
        text, _ = self.call_tool("show", target="family.gd")
        self.assertIn("cubes of 3.0 cm (2 of 4), and these not: lamp 1.1 cm.", text)

    @needs_godot
    def test_motion(self):
        """Every movement keeps the feet on the ground, goes at the speed it says and has its weight in place; an old floating walk is caught."""
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        (self.dir / "voxel_forge/rig.gd").write_text((HERE.parent / "project/voxel_forge/rig.gd").read_text())
        (self.dir / "mover.gd").write_text("""extends RefCounted
const Rig := preload("res://voxel_forge/rig.gd")
const LIST := {"good": {"states": ["a"]}, "floats": {"states": ["a"]}, "firm": {"states": ["a"]}}
class Old extends Rig:
	func pose(name: String, t: float) -> Dictionary:
		var q := super(name, t)
		if name == "run": return super("walk", t)
		q["_"].y = -.05 - .02 * cos(t * TAU * 2.0)
		return q
static func make(k: String, _s: String) -> Node3D:
	var b := {"Hips": ["", Vector3(0, .8, 0)], "Spine": ["Hips", Vector3(0, .9, 0)], "Head": ["Spine", Vector3(0, 1.3, 0)], "Tail": ["Hips", Vector3(0, .8, -.1)]}
	for s: String in ["Left", "Right"]:
		var x := .1 if s == "Left" else -.1
		b.merge({s + "UpperArm": ["Spine", Vector3(x * 2, 1.2, 0)], s + "LowerArm": [s + "UpperArm", Vector3(x * 2, .95, 0)], s + "UpperLeg": ["Hips", Vector3(x, .78, 0)], s + "LowerLeg": [s + "UpperLeg", Vector3(x, .44, .01)], s + "Foot": [s + "LowerLeg", Vector3(x, .09, 0)]})
	var r: Rig = Old.new(b) if k == "floats" else Rig.new(b)
	if k == "firm": r.moods[""] = r.moods.firm
	r.moves = ["walk", "walk_tired", "walk_heavy", "run", "jump", "punch", "hurt"]
	r.loose = {"Tail": [Vector3(0, -.3, -.1), 2.0, .3, .4]}
	for s: String in ["Left", "Right"]:
		var x := .1 if s == "Left" else -.1
		_part(r, s + "Foot", Vector3(.1, .1, .28), Vector3(x, .05, .05))
		_part(r, s + "UpperLeg", Vector3(.1, .34, .1), Vector3(x, .61, 0))
		_part(r, s + "LowerLeg", Vector3(.09, .34, .09), Vector3(x, .27, 0))
	_part(r, "Spine", Vector3(.3, .5, .2), Vector3(0, 1.05, 0))
	_part(r, "Tail", Vector3(.04, .3, .04), Vector3(0, .65, -.15))
	return r.build(StandardMaterial3D.new())
static func _part(r: Rig, b: String, s: Vector3, at: Vector3) -> void:
	var m := BoxMesh.new()
	m.size = s
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	t.append_from(m, 0, Transform3D(Basis(), at))
	r.add(b, t.commit())
""")
        for clip, speed in (("walk", "0.7[3-7]"), ("walk_tired", "0.2[7-9]"), ("walk_heavy", "0.4[7-9]|0.5[01]"), ("run", "2.0|1.9"), ("jump", ""), ("punch", ""), ("hurt", "")):
            text, _ = self.call_tool("show", target="mover.gd", piece="good", clip=clip)
            self.assertNotIn("sinks", text, clip)
            self.assertNotIn("slides", text, clip)
            self.assertNotIn("no weight", text, clip)
            self.assertNotIn("a fast walk", text, clip)
            if speed:
                self.assertRegex(text, r"feet go at (%s)" % speed)
        self.assertIn("no weight", self.call_tool("show", target="mover.gd", piece="floats", clip="walk")[0])
        self.assertIn("a fast walk, not a run", self.call_tool("show", target="mover.gd", piece="floats", clip="run")[0])
        self.assertRegex(self.call_tool("show", target="mover.gd", piece="firm", clip="walk")[0], r"feet go at 0.8[4-8]")      # its own normal walk

    @needs_godot
    def test_face(self):
        """Blinks by itself, goes to an expression and back, follows the clip, and a shut eye does not shut twice."""
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "voxel_forge").mkdir()
            (d / "project.godot").write_text("config_version=5\n")
            for f in ("rig.gd", "face.gd"):
                shutil.copy(HERE.parent / "project/voxel_forge" / f, d / "voxel_forge" / f)
            (d / "t.gd").write_text(FACE)
            r = subprocess.run([shutil.which(os.environ.get("GODOT", "godot")) or "godot4", "--headless", "--path", tmp, "-s", "t.gd"], capture_output=True, text=True, timeout=60)
            self.assertNotIn("ERROR", r.stdout + r.stderr)
            got = json.loads(re.search(r"FACE (.*)", r.stdout)[1])
            self.assertTrue(6 <= got["blinks"] <= 30, got)
            self.assertGreater(got["deepest"], .9)
            self.assertLess(got["longest"], .3)
            self.assertEqual((got["laugh"], got["after"], got["clip"]), (1, 0, 1), got)
            self.assertLessEqual(got["shut"], 1.001)

    @needs_godot
    def test_zone_does_not_move_the_piece(self):
        """Comparing only the head of a piece that was in its place moved it 22 cm, because what was left outside of the zone also counted."""
        import studio
        kit = HERE.parent / "project"
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        (self.dir / "voxel_forge/rig.gd").write_text((kit / "voxel_forge/rig.gd").read_text())
        (self.dir / "same.gd").write_text((kit / "demo/robot.gd").read_text())
        m = cameras.looking(35, 24)
        cam = (m, 420.0, 0.0, -.47, .1)
        s = studio.Studio(self.dir)
        try:
            got = s.ask({"op": "shots", "target": "res://same.gd", "piece": "robot", "state": "parts", "cams": [cameras.save(cam, (480, 560))], "size": [480, 560], "into": str(self.dir / "same")})
            self.assertTrue(got["ok"], got)
        finally:
            s.stop()
        at = lambda p: [q + n / 2 for q, n in zip(cameras.look_pixel(cam, p), (480, 560))]
        box = {f"{a}{b}{c}": [(-.3, .3)[a], b * .9, (-.3, .3)[c]] for a in (0, 1) for b in (0, 1) for c in (0, 1)}
        axes = {ax: [[*at(box[a]), *at(box[b])] for a, b in pairs] for ax, pairs in (("x", (("001", "101"), ("011", "111"))), ("y", (("001", "011"), ("101", "111"))), ("z", (("100", "101"), ("110", "111"))))}
        text, bad = self.call_tool("camera", pictures=[{"reference": "same0.png", "points": {n: at(p) for n, p in box.items()}, "axes": axes}], known={n: box[n] for n in ("001", "111", "100")}, fresh=True)
        self.assertFalse(bad, text)
        for zone in (None, [120, 20, 360, 250]):
            text, bad = self.call_tool("compare", target="same.gd", piece="robot", state="parts", reference="same0.png", **({"zone": zone} if zone else {}))
            self.assertNotIn("was moved", text)
            self.assertGreaterEqual(int(re.search(r"outline (\d+) %", text)[1]), 90, text)

    @needs_godot
    def test_bad_camera_is_refused(self):
        """An agent invented the place of every corner and marked the slope of a roof as level: it compared for 8 rounds through a camera that was wrong."""
        m = cameras.looking(35, 24)
        cam = (m, 85.0, -1.3 * m[0][1], -1.3 * m[1][1], .05)
        at = lambda p: [q + s / 2 for q, s in zip(cameras.look_pixel(cam, p), (320, 400))]
        real = {"foot": [-1, 0, 1], "foot R": [1, 0, 1], "back": [1, 0, -1], "eave": [-1, 2, 1], "eave R": [1, 2, 1], "eave back": [1, 2, -1], "ridge": [0, 3, 1]}
        edge = lambda a, b: [*at(real[a]), *at(real[b])]
        (self.dir / "seen.png").write_bytes(Path(self.picture()).read_bytes() + b"slope")
        good = {"x": [edge("foot", "foot R"), edge("eave", "eave R")], "y": [edge("foot", "eave"), edge("back", "eave back")], "z": [edge("back", "foot R"), edge("eave back", "eave R")]}
        points = {k: at(v) for k, v in real.items()}
        text, _ = self.call_tool("camera", pictures=[{"reference": "seen.png", "points": points, "axes": good}], known={"foot": real["foot"], "eave": real["eave"]}, fresh=True)
        self.assertNotIn("CAMERA IS WRONG", text)
        self.assertNotIn("LOOK AGAIN", text)
        # guessed places, and a slope marked as level
        guess = {**real, "ridge": [0, 2, 1], "eave back": [1, 2, -2.2], "foot R": [1.6, 0, 1]}
        text, _ = self.call_tool("camera", pictures=[{"reference": "seen.png", "points": points, "axes": {**good, "x": [edge("eave", "ridge")]}}], known=guess, fresh=True)
        self.assertIn("THE CAMERA IS WRONG", text)
        self.assertIn("complete place of 7 points", text)
        self.assertRegex(text, "marked as x, is turned")
        text, bad = self.call_tool("compare", target="lib.gd", piece="post", reference="seen.png")
        self.assertTrue(bad, text)
        self.assertIn("every number would lie", text)

    @needs_godot
    def test_measure(self):
        """A box with a roof over wheels, seen from a known place: corners in metres, a wrong axis is named, and a piece built with them matches."""
        m = cameras.looking(-42, 32)
        cam = (m, 90.0, -1.3 * m[0][1], -1.3 * m[1][1], 0.0)
        real = {"foot": (-.6, .3, .5), "top": (-.6, 2, .5), "foot R": (.6, .3, .5), "top R": (.6, 2, .5), "top B": (-.6, 2, -.5), "wheel": (-.9, 0, .5), "tip": (0, 2.6, 0), "foot B": (-.6, .3, -.5)}
        px = {n: [round(q + s / 2) for q, s in zip(cameras.look_pixel(cam, p), (320, 400))] for n, p in real.items()}
        (self.dir / "box34.png").write_bytes(Path(self.picture()).read_bytes() + b"34")
        ask = {"reference": "box34.png", "points": px, "edges": [["foot", "top", "y"], ["foot R", "top R", "y"], ["top", "top R", "x"], ["foot", "foot R", "x"], ["top B", "top", "z"], ["foot B", "foot", "z"], ["foot", "under", "y"], ["wheel", "under", "x"]],
               "ground": ["under", "wheel"], "middle": {"tip": "xz"}, "mirror": [["top", "top R"]], "from": [-30, 22], "tall": 2.6, "fresh": True}
        text, bad = self.call_tool("measure", **ask)
        self.assertFalse(bad, text)
        self.assertNotIn("LOOK AGAIN", text)
        turn, up = map(int, re.search(r"seen from (\d+) degrees to its right and (\d+) from above", text).groups())
        self.assertLess(abs(turn - 42) + abs(up - 32), 4, text)
        for n in ("top", "top R", "foot", "top B"):
            got = [float(v) for v in re.search(rf"^  {n}: (\S+), (\S+), (\S+)$", text, re.M).groups()]
            self.assertLess(max(abs(a - b) for a, b in zip(got, real[n])), .06, f"{n} {text}")
        # a slope marked as an axis is named and does not bend the rest
        text, _ = self.call_tool("measure", reference="box34.png", edges=[["top", "tip", "x"]])
        self.assertIn("LOOK AGAIN: the edge top - tip does not run along x", text)
        self.assertRegex(text, rf"seen from {turn} degrees")
        # from here this slope looks exactly like z: only what was said of the middle can tell
        text, _ = self.call_tool("measure", reference="box34.png", edges=[["top", "tip", None], ["top R", "tip", "z"]])
        self.assertIn("'tip' is said to be in the middle in x and z", text)
        text, _ = self.call_tool("measure", reference="box34.png", edges=[["top R", "tip", None]])
        self.assertNotIn("LOOK AGAIN", text)
        text, bad = self.call_tool("measure", reference="box34.png", points={"far": [20, 20]})
        self.assertIn("Without a place: far", text)
        text, bad = self.call_tool("measure", reference="box34.png", edges=[["a", "b", "x"]], points={"a": [1, 1], "b": [50, 1]}, ground=["a"], fresh=True, tall=1, **{"from": [0, 20]})
        self.assertTrue(bad)
        self.assertIn("another along z", text)

    def test_one_wrong_corner_is_not_a_strong_lens(self):
        """The only vertical ended at the corner of a wheel, 4 degrees off: the camera came out with a lens of 70 degrees, almost inside the thing."""
        m = cameras.looking(-45, 35)
        cam = (m, 220.0, -1.5 * m[0][1], -1.5 * m[1][1], 0.0)
        at = lambda p: [q + s / 2 for q, s in zip(cameras.look_pixel(cam, p), (780, 1020))]
        edge = lambda a, b: [*at(a), *at(b)]
        foot, top = at((-.6, 0, .6)), at((-.6, 3, .6))
        foot[0] += .066 * (foot[1] - top[1])
        axes = {"x": [edge((-.6, 3, .6), (.6, 3, .6)), edge((-.8, 3.2, .8), (.8, 3.2, .8))], "y": [[*foot, *top]], "z": [edge((-.6, 3, -.6), (-.6, 3, .6)), edge((-.8, 3.2, -.8), (-.8, 3.2, .8))]}
        s = cameras.Set([{"size": [780, 1020], "points": {"foot": foot, "top": top}, "axes": axes}], {"foot": [-.6, 0, .6], "top": [-.6, 3, .6]}).run()
        turn, up = cameras.angles(s.cams[0])
        self.assertLess(abs(turn + 45), 8)
        self.assertLess(abs(up - 35), 5)
        self.assertLess(cameras.save(s.cams[0], (780, 1020))["fov"], 10)

    @needs_godot
    @unittest.skipUnless(shutil.which("uv"), "needs uv")
    def test_simplify(self):
        """A beast of boxes comes back in as many boxes as it was made with, equal on both sides, with its light, its skeleton and its animations."""
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        for f in ("cubes.gd", "cubes.gdshader", "rig.gd"):
            (self.dir / "voxel_forge" / f).write_text((HERE.parent / "project/voxel_forge" / f).read_text())
        (self.dir / "beast.gd").write_text("""extends RefCounted
const Cubes := preload("res://voxel_forge/cubes.gd")
const Rig := preload("res://voxel_forge/rig.gd")
const LIST := {"beast": {"states": ["loose", "game"]}}
static func make(_k: String, state: String) -> Node3D:
	var r := Rig.new({"Hips": ["", Vector3(0, .5, 0)], "Head": ["Hips", Vector3(0, .8, .3)], "LeftHand": ["Hips", Vector3(.4, .5, 0)], "RightHand": ["Hips", Vector3(-.4, .5, 0)]})
	var c := Cubes.new(.05)
	c.box(Vector3i(-5, 4, -8), Vector3i(5, 13, 8), Color.RED)
	c.box(Vector3i(-2, 14, -4), Vector3i(2, 17, 4), Color.RED)
	r.add("Hips", c.mesh(), "trunk")
	c = Cubes.new(.05)
	c.box(Vector3i(-3, 12, 9), Vector3i(3, 18, 14), Color.BLUE)
	c.paint(Vector3i(0, 0, 1), Vector2i(-2, 16), ["*...*"], Color(1, 1, 1, 2))
	r.add("Head", c.mesh(), "head")
	for s: int in [1, -1]:
		c = Cubes.new(.05)
		c.box(Vector3i(6 * s, 0, -2), Vector3i(9 * s, 9, 2), Color.GREEN)
		r.add("LeftHand" if s > 0 else "RightHand", c.mesh(), "arm.%d" % s)
	var k := ShaderMaterial.new()
	k.shader = preload("res://voxel_forge/cubes.gdshader")
	return r.build(k, state == "game")
""")
        text, bad = self.call_tool("simplify", target="beast.gd", piece="beast", state="loose", save="far.scn")
        self.assertFalse(bad, text)
        self.assertIn("5 boxes:", text)
        self.assertIn("Outline kept: 100 %", text)
        self.assertIn("far.scn: OK", text)
        self.assertIn("1 meshes", text)
        text, bad = self.call_tool("show", target="far.scn", clip="walk")
        self.assertFalse(bad, text)
        self.assertIn("walk:", text)
        # joined in one mesh it cannot be read, and it says what to do; and it never writes over a scene of the user
        text, bad = self.call_tool("simplify", target="beast.gd", piece="beast", state="game")
        self.assertTrue(bad)
        self.assertIn("parts loose", text)
        (self.dir / "mine.scn").write_text("of the user")
        text, bad = self.call_tool("simplify", target="beast.gd", piece="beast", state="loose", save="mine.scn")
        self.assertTrue(bad)
        self.assertEqual((self.dir / "mine.scn").read_text(), "of the user")

    @unittest.skipUnless(shutil.which("uv"), "needs uv")
    def test_simplify_in_rust(self):
        """The program in Rust gives the same as the one in Python: the same boxes, faces and drawing."""
        import random, studio
        exe = studio.native("simplify")
        if not exe: self.skipTest("native/simplify is not built: cargo build --release")
        for k in range(6):
            r, parts = random.Random(k), []
            for i in range(4):
                half = (i + k) % 3 == 0      # cubes of half the size, two equal halves, and limbs of both sides
                cells = {(x + 2 * i, y + 5 * i, z) for _ in range(3) for a in [[r.randint(-4, 3) for _ in range(3)]] for n in [[r.choice((1, 2, 5)) for _ in range(3)]]
                         for x in range(a[0], a[0] + n[0]) for y in range(a[1], a[1] + n[1]) for z in range(a[2], a[2] + n[2])}
                other = {(-x - half, y, z) for x, y, z in cells}
                for n, l in enumerate([cells | other] if i % 2 else [cells, other]):
                    parts.append({"name": f"part_{i}_{n}", "size": .025 if half else .05, "grain": .5 if half else 1, **({"move": [1.05, 1, 1, .01, -.005, .02], "frame": k % 2} if i == 3 else {}), "cells": [[*c, 0, *(r.choice((255, 65280, 33488896)) for _ in range(6))] for c in sorted(l)]})
            got = []
            for name, cmd in (("python", studio.eye_command("simplify.py", False)), ("rust", exe)):
                ask = self.dir / f"{name}.json"
                ask.write_text(json.dumps({"parts": parts, "keep": ["part.1"], **({"boxes": 20} if k % 2 else {}), "picture": str(self.dir / f"{name}.png"), "save": str(self.dir / f"{name}_boxes.json")}))
                out = subprocess.run([*cmd, str(ask)], capture_output=True, text=True, check=True, env=studio.plain_env()).stdout
                got.append((json.loads(out), json.loads((self.dir / f"{name}_boxes.json").read_text()), self.pixels(self.dir / f"{name}.png")))
            self.assertEqual(got[0], got[1], f"piece {k}")
        bad = subprocess.run([*exe, str(self.dir / "project.godot")], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("simplify: the JSON is wrong", bad.stderr)

    @staticmethod
    def pixels(path):
        """Width, height and the RGBA of a PNG, whatever the compression and the filters of each row"""
        b, at, raw, size = Path(path).read_bytes(), 8, b"", None
        while at < len(b):
            n, kind = struct.unpack(">I4s", b[at:at + 8])
            d = b[at + 8:at + 8 + n]
            if kind == b"IHDR": size = struct.unpack(">II", d[:8])
            if kind == b"IDAT": raw += d
            at += n + 12
        raw, w, out, up = zlib.decompress(raw), size[0] * 4, bytearray(), bytearray(size[0] * 4)
        for y in range(size[1]):
            how, row = raw[y * (w + 1)], bytearray(raw[y * (w + 1) + 1:(y + 1) * (w + 1)])
            for x in range(w):
                a, c = (row[x - 4], up[x - 4]) if x > 3 else (0, 0)
                p = a + up[x] - c
                row[x] = (row[x] + (0, a, up[x], (a + up[x]) // 2, min((a, up[x], c), key=lambda q: abs(p - q)))[how]) & 255
            out += row
            up = row
        return size, bytes(out)

    @needs_godot
    def test_a_cut_is_not_an_edge(self):
        """A leg split at its joints shone with a line at each cut that the thing does not have."""
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        (self.dir / "voxel_forge/cubes.gd").write_text((HERE.parent / "project/voxel_forge/cubes.gd").read_text())
        (self.dir / "cut.gd").write_text("""extends RefCounted
const Cubes := preload("res://voxel_forge/cubes.gd")
const LIST := {"leg": {"states": ["a"]}}
static func make(_k: String, _s: String) -> Node3D:
	var c := Cubes.new(.05)
	c.box(Vector3i(-2, 0, -2), Vector3i(2, 9, 2), Color.RED)
	var n := Node3D.new()
	var bad := 0
	for h: RefCounted in c.split(func(p: Vector3i) -> bool: return p.y >= 5, Vector3(0, 5, 0), 2.0):
		var o := MeshInstance3D.new()
		o.mesh = h.mesh()
		n.add_child(o)
		var q := (o.mesh as ArrayMesh).surface_get_arrays(0)
		for i in q[0].size(): if absf(q[1][i].y) < .5 and absf(q[0][i].dot(q[1][i])) > .12 and roundi(q[3][i].a * 31.0) & (4 if h.cells.has(Vector3i(-2, 9, -2)) else 8): bad += 1
	n.name = "lines %d" % bad
	return n if bad == 0 else null
""")
        text, bad = self.call_tool("show", target="cut.gd", piece="leg")
        self.assertFalse(bad, text)

    @needs_godot
    def test_cost_says_where_the_time_goes(self):
        """weigh with cost draws the scene and takes each thing away: lights and shadows are listed only if there are any, and without a camera it asks for an eye."""
        (self.dir / "room.tscn").write_text("""[gd_scene format=3]
[sub_resource type="BoxMesh" id="b"]
size = Vector3(4, 0.2, 4)
[node name="Room" type="Node3D"]
[node name="Floor" type="MeshInstance3D" parent="."]
mesh = SubResource("b")
[node name="Lamp" type="OmniLight3D" parent="."]
transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 2, 0)
shadow_enabled = true
omni_range = 9.0
""")
        text, bad = self.call_tool("weigh", scene="res://room.tscn", cost=True)
        self.assertIn("no 3D camera", text)
        self.assertTrue(bad)
        text, bad = self.call_tool("weigh", scene="res://room.tscn", eye=[3, 2, 3, 0, 0, 0], size=[640, 360])
        self.assertFalse(bad, text)
        self.assertIn("WEIGHT: OK", text)
        self.assertRegex(text, r"from \(3.0, 2.0, 3.0\): [\d.]+ ms of graphics card at 640x360")
        self.assertIn("1 lights on, 1 with shadow, 1 of those reach the eye", text)
        for what in ("half the resolution", "no shadows", "the widest light with shadow, off (9 m)", "noise:"):
            self.assertIn(what, text)
        self.assertRegex(text, r"COST: [\d.]+ ms")
        self.assertIn("six numbers", self.call_tool("weigh", scene="res://room.tscn", eye=[1, 2, 3])[0])

    @needs_godot
    def test_no_face_is_drawn_twice(self):
        """A row that joined towards one side and not towards the other drew part of a cut limb twice, and it flickered."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "project.godot").write_text("config_version=5\n")
            shutil.copy(HERE.parent / "project/voxel_forge/cubes.gd", tmp)
            (Path(tmp) / "t.gd").write_text(TWICE)
            r = subprocess.run([shutil.which(os.environ.get("GODOT", "godot")) or "godot4", "--headless", "--path", tmp, "-s", "t.gd"], capture_output=True, text=True, timeout=90)
            self.assertNotIn("ERROR", r.stdout + r.stderr)
            self.assertIn("TWICE 0 of 80", r.stdout)

    @needs_godot
    def test_wear_stand_and_follow(self):
        """Wear costs nothing to who does not use it; a character stands as told, and its movements start there."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "project.godot").write_text("config_version=5\n")
            shutil.copytree(HERE.parent / "project/voxel_forge", Path(tmp) / "voxel_forge")
            (Path(tmp) / "t.gd").write_text(STANDS)
            r = subprocess.run([shutil.which(os.environ.get("GODOT", "godot")) or "godot4", "--headless", "--path", tmp, "-s", "t.gd"], capture_output=True, text=True, timeout=90)
            self.assertNotIn("ERROR", r.stdout + r.stderr)
            for what in ("ANIMALS load true", "WEAR same shape true, marked true, plain untouched true", "STAND mesh 0.00 clip 0.05", "FOLLOW half 0.50"):
                self.assertIn(what, r.stdout)

    def test_wrong_words_are_explained(self):
        text, _, bad = self.show(piece="post", view="fit")
        self.assertTrue(bad)
        self.assertIn("view of show can be", text)

    @needs_godot
    def test_joints(self):
        """The robot of the demo closes at every joint; without its discs, or with a joint out of place, it is told."""
        kit = HERE.parent / "project"
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        (self.dir / "voxel_forge/rig.gd").write_text((kit / "voxel_forge/rig.gd").read_text())
        good = (kit / "demo/robot.gd").read_text()
        (self.dir / "robot.gd").write_text(good)
        text, _, bad = self.show(target="robot.gd", piece="robot", state="parts", view="joints")
        self.assertFalse(bad, text)
        self.assertNotIn("FIX", text)
        self.assertIn("Closed when bending: elbow, knee", text)
        text, _, bad = self.show(target="robot.gd", piece="robot", state="game", clip="walk")
        self.assertFalse(bad, text)
        self.assertIn("1 meshes", text)
        self.assertIn("robot game: OK", text)      # joined, its parts have no names, and that is fine
        self.assertNotIn("sinks", text)
        text, _, bad = self.show(target="robot.gd", piece="robot", state="parts", clip="fly")
        self.assertTrue(bad)
        self.assertIn("walk", text)
        (self.dir / "robot.gd").write_text(good.replace('"LowerArm": ["UpperArm", Vector3(.185, .415, 0)]', '"LowerArm": ["UpperArm", Vector3(.185, .415, -.12)]'))
        text, _, _ = self.show(target="robot.gd", piece="robot", state="parts", view="joints")
        self.assertRegex(text, r"FIX: the elbow")

    @needs_godot
    def test_animals(self):
        """Six anatomies walk without sinking and close at every joint, and a limb of cubes cut at its joint stays closed."""
        kit = HERE.parent / "project"
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        for f in ("rig.gd", "beast.gd", "cubes.gd", "cubes.gdshader"):
            (self.dir / "voxel_forge" / f).write_text((kit / "voxel_forge" / f).read_text())
        (self.dir / "animals.gd").write_text((kit / "demo/animals.gd").read_text())
        for kind in ("dog", "horse", "bird", "lizard", "beetle", "snake"):
            text, _, bad = self.show(target="animals.gd", piece=kind, state="parts", clip="walk")
            self.assertFalse(bad, text)
            self.assertNotIn("FIX", text.replace("TO FIX", ""))
            text, _, bad = self.show(target="animals.gd", piece=kind, state="parts", view="joints")
            self.assertFalse(bad, text)
            self.assertIn("Closed when bending", text)
            self.assertNotIn("FIX:", text)
        (self.dir / "limb.gd").write_text("""extends RefCounted
const Rig := preload("res://voxel_forge/rig.gd")
const Cubes := preload("res://voxel_forge/cubes.gd")
const LIST := {"limb": {"states": ["cut", "loose", "fine"]}}
static func make(_k: String, state: String) -> Node3D:
	var r := Rig.new({"Hips": ["", Vector3(0, .6, 0)], "LeftLowerArm": ["Hips", Vector3(0, .3, 0)]})
	var c := Cubes.new(.03)
	c.box(Vector3i(-3, 0, -3), Vector3i(3, 20, 3), Color(.5, .4, .7))
	c.paint(Vector3i(0, 0, 1), Vector2i(-1, 16), ["***", "*.*"], Color(1, .5, 1, 2))
	var two: Array = c.split(func(p: Vector3i) -> bool: return p.y >= 10, Vector3(0, 9.5, 0), 3.4 if state != "loose" else 0.0)
	for i in 2: r.add(["Hips", "LeftLowerArm"][i], (two[i].fine() if state == "fine" else two[i]).mesh(), ["upper", "lower"][i])
	return r.build(StandardMaterial3D.new())
""")
        text, _, bad = self.show(target="limb.gd", piece="limb", state="cut", view="joints")
        self.assertFalse(bad, text)
        self.assertIn("Closed when bending: elbow", text)
        text, _, bad = self.show(target="limb.gd", piece="limb", state="fine")      # half cubes take exactly the same place
        self.assertFalse(bad, text)
        self.assertIn("From (-0.105, 0.000, -0.105) to (0.105, 0.630, 0.105)", text)
        text, _, bad = self.show(target="limb.gd", piece="limb", state="loose", view="joints")
        self.assertRegex(text, r"FIX: the elbow")

    @needs_godot
    def test_hinge(self):
        """An axle instead of a ball inside a knee: it closes as well, with much less than half of the triangles."""
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        for k in ("rig", "cubes"): (self.dir / f"voxel_forge/{k}.gd").write_text((HERE.parent / f"project/voxel_forge/{k}.gd").read_text())
        (self.dir / "knee.gd").write_text("""extends RefCounted
const Rig := preload("res://voxel_forge/rig.gd")
const Cubes := preload("res://voxel_forge/cubes.gd")
const LIST := {"knee": {"states": ["ball", "axle", "none"]}}
static func make(_k: String, state: String) -> Node3D:
\tvar r := Rig.new({"Hips": ["", Vector3(0, .6, 0)], "LeftLowerLeg": ["Hips", Vector3(0, .3, 0)]})
\tvar c := Cubes.new(.015)
\tc.box(Vector3i(-12, 0, -12), Vector3i(12, 40, 12), Color(.5, .4, .7))
\tvar two: Array = c.split(func(p: Vector3i) -> bool: return p.y >= 20, Vector3(0, 20, 0), 0.0 if state == "none" else 9.5, 0 if state == "axle" else -1)
\tfor i in 2: r.add(["Hips", "LeftLowerLeg"][i], two[i].mesh(), ["upper", "lower"][i])
\treturn r.build(StandardMaterial3D.new())
""")
        cost = {}
        for state in ("ball", "axle", "none"):
            text, _, bad = self.show(target="knee.gd", piece="knee", state=state, view="joints")
            self.assertEqual("Closed when bending: knee" in text, state != "none", text)
            cost[state] = int(re.search(r"(\d+) triangles", text)[1])
        self.assertLess(cost["axle"] * 4, cost["ball"], cost)

    @unittest.skipUnless(shutil.which("uv"), "needs uv")
    def test_blueprint(self):
        """Three views drawn from a known body: it must give back that body, cube by cube."""
        import studio
        draw = self.dir / "draw.py"
        draw.write_text("""import sys, numpy as np
from PIL import Image
b = np.zeros((12, 14, 20), bool)
b[2:10, 3:9, 2:15] = 1; b[4:8, 7:12, 13:20] = 1; b[3:9, 0:3, 3:6] = 1; b[3:5, 12:14, 14:16] = 1; b[7:9, 12:14, 14:16] = 1
def put(g, d, at, im, c=17):
    for j, i in zip(*np.where(g)):
        q = im[at[1] + j * c:at[1] + j * c + c, at[0] + i * c:at[0] + i * c + c]
        q[:] = (200, 170, 235); q[2:-2, 2:-2] = (110 + d[j, i] * 4, 70, 150)
im = np.zeros((420, 1000, 3), np.uint8) + np.array([30, 20, 40], np.uint8)
deep = lambda q, ax: q.argmax(ax)
f = b[:, :, ::-1]; put(f.any(2).T[::-1], deep(f, 2).T[::-1], (43, 60), im)
l = b[::-1]; put(l.any(0)[::-1, ::-1], deep(l, 0)[::-1, ::-1], (310, 60), im)
t = b[:, ::-1]; put(t.any(1).T, deep(t, 1).T, (737, 40), im)
Image.fromarray(im).save(sys.argv[1])""")
        subprocess.run(["uv", "run", "--quiet", "--no-project", "--python", "3.12", "--with", "numpy", "--with", "pillow", "python", str(draw), str(self.dir / "sheet.png")], check=True, env=studio.plain_env())
        views = {"front": [10, 20, 280, 400], "left": [285, 20, 690, 400], "top": [700, 10, 990, 410]}
        text, bad = self.call_tool("blueprint", reference="sheet.png", views=views, save="body.json")
        self.assertFalse(bad, text)
        self.assertAlmostEqual(float(re.search(r"Cube: ([\d.]+)", text)[1]), 17, delta=.2)
        self.assertIn("Body: 8 x 14 x 18 cubes", text)
        self.assertNotIn("NOT A CLEAN GRID", text)
        d = json.loads((self.dir / "body.json").read_text())
        self.assertEqual(sum(c != "." for f in d["floors"] for c in f if c != "/"), 822)
        # the same view from above, lying on each side, gives the same body
        for way, turn in (("left", "ROTATE_270"), ("right", "ROTATE_90")):
            code = f"import sys; from PIL import Image; im = Image.open(sys.argv[1]); t = im.crop((700, 10, 990, 410)).transpose(Image.Transpose.{turn}); o = Image.new('RGB', (1000, 740), im.getpixel((0, 0))); o.paste(im.crop((0, 0, 695, 420)), (0, 0)); o.paste(t, (20, 430)); o.save(sys.argv[2])"
            subprocess.run(["uv", "run", "--quiet", "--no-project", "--python", "3.12", "--with", "pillow", "python", "-c", code, str(self.dir / "sheet.png"), str(self.dir / "lying.png")], check=True, env=studio.plain_env())
            text, bad = self.call_tool("blueprint", reference="lying.png", views={"front": views["front"], "left": views["left"], f"top_head_{way}": [20, 430, 420, 720]}, save="lying.json")
            self.assertFalse(bad, text)
            self.assertEqual(json.loads((self.dir / "lying.json").read_text())["floors"], d["floors"], way)
        # a view turned the other way does not fit with the rest, and it says so
        text, _ = self.call_tool("blueprint", reference="sheet.png", views={**views, "right": views["left"]})
        self.assertIn("do not fit with the other views. Much", text)

    def test_part_by_part(self):
        """What the last change did to each part, and when to stop insisting."""
        import studio
        now = lambda n, changed=.5: {"eye": {"is": n, "say": [], "noise": .2, "changed": changed}, "boot": {"is": 60, "say": [], "noise": .2, "changed": 0}}
        said, past = studio.tell_parts(now(50), {})
        self.assertEqual(len(said), 1)
        for n, word, stuck in ((42, "WORSE: eye -8.0", False), (50, "Better: eye +8.0", False), (50.3, "neither better nor worse: eye", True), (58, "Better: eye +7.7", False), (58, "neither", False)):
            said, past = studio.tell_parts(now(n), past)
            self.assertIn(word, "\n".join(said))
            self.assertEqual("STUCK: eye" in "\n".join(said), stuck, n)
            self.assertNotIn("boot", "\n".join(said[1:]))
        self.assertIn("No part changed", "\n".join(studio.tell_parts(now(58, 0), past)[0]))
        self.assertIn("NO LONGER SEEN: boot", "\n".join(studio.tell_parts({"eye": now(58, 0)["eye"]}, past)[0]))

    def test_waits_for_the_graphics_card(self):
        import studio
        s, tries, real = studio.Studio(self.dir), [], studio.time.sleep
        def busy():
            tries.append(1)
            if len(tries) < 3: raise studio.Trouble("Godot did not start:\nERROR: Couldn't create Vulkan device (VkResult error -3).")
        s.start_once, studio.time.sleep = busy, lambda n: None
        try:
            s.start()
            self.assertEqual(len(tries), 3)
            tries.clear()
            s.start_once = lambda: (_ for _ in ()).throw(studio.Trouble("Godot did not start:\nCouldn't create Vulkan device"))
            with self.assertRaisesRegex(studio.Trouble, "It is not your piece"): s.start()
            s.start_once = lambda: tries.append(1) or (_ for _ in ()).throw(studio.Trouble("Godot did not start:\nanother thing"))
            with self.assertRaisesRegex(studio.Trouble, "another thing"): s.start()
            self.assertEqual(len(tries), 1)      # only that reason is worth waiting for
        finally:
            studio.time.sleep = real

    def glb(self, path):
        b = Path(path).read_bytes()
        n = struct.unpack("<I", b[12:16])[0]
        self.assertEqual((b[:4], struct.unpack("<I", b[8:12])[0]), (b"glTF", len(b)))
        return json.loads(b[20:20 + n]), b[28 + n:]

    def test_export_without_godot(self):
        """A piece written in JSON, to .glb: closed, looking outwards, with its bones and its clip."""
        import studio
        if not studio.native("forge") or not studio.native("simplify"): self.skipTest("native/forge or native/simplify is not built: cargo build --release")
        out = self.dir / "apart"
        out.mkdir()
        cmd = [sys.executable, str(HERE / "forge.py"), str(HERE.parent / "examples/robot.json"), str(out / "robot.glb"), "--levels", "14", "--to", "roblox"]
        r = subprocess.run(cmd, capture_output=True, text=True, env={"PATH": "", **{k: os.environ[k] for k in ("SystemRoot",) if k in os.environ}})      # with nothing else at hand, Godot included (Windows needs SystemRoot to start)
        self.assertEqual(r.returncode, 0, r.stderr)
        for name in ("robot.glb", "robot_1.glb"):
            j, d = self.glb(out / name)
            self.assertEqual([a["name"] for a in j["animations"]], ["walk"])
            self.assertEqual([j["nodes"][i]["name"] for i in j["skins"][0]["joints"]], ["Root", "Hips", "Head", "LeftUpperArm", "RightUpperArm", "LeftUpperLeg", "RightUpperLeg"])
            p = j["meshes"][0]["primitives"][0]
            def read(i, kind, many):
                a = j["accessors"][i]
                v = struct.unpack_from(f"<{a['count'] * many}{kind}", d, j["bufferViews"][a["bufferView"]]["byteOffset"])
                return [v[k:k + many] for k in range(0, len(v), many)]
            at, n, ix = read(p["attributes"]["POSITION"], "f", 3), read(p["attributes"]["NORMAL"], "f", 3), [i[0] for i in read(p["indices"], "H", 1)]
            whole = 0
            for a, b, c in zip(ix[::3], ix[1::3], ix[2::3]):
                u, v = [[at[q][k] - at[a][k] for k in range(3)] for q in (b, c)]
                out_ = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
                self.assertGreater(sum(x * y for x, y in zip(out_, n[a])), 0)
                whole += sum(x * y for x, y in zip(at[a], out_)) / 6
            self.assertGreater(whole, .08, name)      # cubic metres: a closed body seen from outside
            self.assertLess(whole, .2, name)
        bad = self.dir / "bad.json"
        for text, word in (('{"parts": [{"name": "a", "bone": "x", "do": [["box", [0,0,0], [1,1,1], "#ffffff"]]}]}', "there is no bone 'x'"), ('{"parts": [{"name": "a", "do": [["ball"]]}]}', "is not a step"), ('{"parts": []}', "no cubes")):
            bad.write_text(text)
            r = subprocess.run([*cmd[:2], str(bad), str(out / "bad.glb")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn(word, r.stderr)
            self.assertFalse((out / "bad.glb").exists())

    def test_check_without_godot(self):
        """Each fault, made on purpose: it is found, in its place, and without it there is none."""
        import studio
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        bones = [{"name": "Hips", "joint": [0, 6, 0]}, {"name": "LeftLowerLeg", "parent": "Hips", "joint": [0, 3, 0]}]
        clip = lambda y: [{"name": "sit", "tracks": [{"bone": "Hips", "times": [0, 1], "places": [0, .6, 0, 0, y, 0]}]}]
        leg = {"name": "leg", "bone": "LeftLowerLeg", "do": [["box", [-1, 0, -1], [1, 4, 1], "#8899aa"]]}
        body = lambda *more: {"name": "body", "bone": "Hips", "do": [["box", [-2, 2, -2], [2, 10, 2], "#aa5533"], *more]}
        cases = {"none": ([body(), leg], .6), "flicker": ([body(), leg, {"name": "badge", "bone": "Hips", "do": [["box", [-1, 6, 0], [1, 8, 2], "#22cc44"]]}], .6),
                 "loose": ([body(["box", [6, 6, 0], [7, 7, 1], "#ffffff"]), leg], .6), "joint": ([body(["carve", [-2, 2, -2], [2, 5, 2]]), {**leg, "do": [["box", [-1, 0, -1], [1, 1, 1], "#8899aa"], ["box", [1, 0, -1], [3, 6, 1], "#8899aa"]]}], .6), "clip": ([body(), leg], .5)}
        for kind, (parts, y) in cases.items():
            p = self.dir / f"{kind}.json"
            p.write_text(json.dumps({"cube": .1, "bones": bones, "parts": parts, "clips": clip(y)}))
            r = subprocess.run([*studio.native("forge"), "check", str(p)], capture_output=True, text=True, env={"PATH": ""})
            self.assertEqual(r.returncode, 0, r.stderr)
            fix = json.loads(r.stdout)["fix"]
            self.assertEqual({f["kind"] for f in fix}, set() if kind == "none" else {kind}, (kind, fix))
            if kind == "flicker":
                self.assertEqual(len(fix), 1)
                self.assertIn(" 400 cm2", fix[0]["text"])
                self.assertEqual([round(v) for v in fix[0]["n"]], [0, 0, 1])
                self.assertEqual(sorted(fix[0]["who"]), ["badge", "body"])
        text, bad = self.call_tool("show", target="flicker.json")
        self.assertTrue(bad)
        self.assertIn("FIX 1: two faces flicker", text)
        text, bad = self.call_tool("show", target="none.json", clip="sit")
        self.assertFalse(bad, text)
        self.assertIn("is not for a piece in JSON", self.call_tool("show", target="none.json", focus="leg")[0])
        (self.dir / "none.json").write_text("{")      # it changed: it is read again
        text, bad = self.call_tool("show", target="none.json")
        self.assertTrue(bad)
        self.assertIn("the JSON is wrong", text)

    def test_photos_without_godot(self):
        """A camera of critique: the cube falls where it should, with its number, its paint and its shadow."""
        import plain, studio
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        p = self.dir / "two.json"
        p.write_text(json.dumps({"cube": .1, "parts": [{"name": "floor", "do": [["box", [-10, -1, -10], [10, 0, 10], "#808080"]]}, {"name": "box", "do": [["box", [-2, 4, -2], [2, 6, 2], "#ff0000"]]}]}))
        s = plain.Plain(p)
        try:
            def shot(how, view=(0, 89.9), **more):
                cam = cameras.save((cameras.looking(*view), 100.0, 0.0, 0.0, 0.0), (200, 200))
                got = s.ask({"op": "shots", "cams": [cam], "size": [200, 200], "into": str(self.dir / "p"), "how": how, **more})
                self.assertTrue(got["ok"], got)
                _, raw = self.pixels(self.dir / "p0.png")
                return lambda x, y: tuple(raw[(y * 200 + x) * 4:(y * 200 + x) * 4 + 4])
            paint = shot("albedo")
            self.assertEqual((paint(100, 100), paint(119, 100), paint(122, 100)), ((255, 0, 0, 255), (255, 0, 0, 255), (128, 128, 128, 255)))
            self.assertEqual(shot("id")(100, 100), (24, 8, 8, 255))
            self.assertEqual(shot("albedo", (0, 0))(100, 2)[3], 0)      # nothing there
            sun = shot(None, light={"to": [1, 1, 0], "sun": [1, 1, 1], "ambient": [0, 0, 0]})
            self.assertLess(sun(60, 100)[0], 20)      # the shadow falls away from the sun
            self.assertGreater(sun(160, 100)[0], 80)
        finally:
            s.stop()

    def test_view(self):
        """One page with everything inside, which a name cannot break."""
        import studio
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        p = self.dir / "sly.json"
        p.write_text(json.dumps({"parts": [{"name": "</script><b>", "do": [["box", [0, 0, 0], [1, 1, 1], "#ffffff"]]}]}))
        text, bad = self.call_tool("view", target="sly.json")
        self.assertFalse(bad, text)
        page = (self.dir / "sly.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("</script>"), 1)
        self.assertNotRegex(page, r'(src|href)="?http|fetch\("http|@import')
        p.write_text(json.dumps({"parts": [{"name": "a", "do": [["box", [0, 0, 0], [1, 1, 1], "#ffffff"]]}]}))
        subprocess.run([*studio.native("forge"), "export", str(p), str(self.dir / "other.glb")], check=True, capture_output=True)
        text, bad = self.call_tool("view", target="other.glb")      # made elsewhere: seen, and it does not say that it has no faults
        self.assertFalse(bad, text)
        self.assertNotIn("No fault", text)
        (self.dir / "own.html").write_text("of the user")
        self.assertTrue(self.call_tool("view", target="sly.json", save="own.html")[1])
        self.assertEqual((self.dir / "own.html").read_text(), "of the user")

    @needs_godot
    def test_export_of_a_library(self):
        """The same shape as in Godot, with fewer triangles, and nothing of the user is written over."""
        import studio
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        for f in ("cubes.gd", "rig.gd"): (self.dir / "voxel_forge" / f).write_text((HERE.parent / "project/voxel_forge" / f).read_text())
        (self.dir / "pup.gd").write_text('extends RefCounted\nconst Cubes := preload("res://voxel_forge/cubes.gd")\nconst Rig := preload("res://voxel_forge/rig.gd")\nconst LIST := {"pup": {"states": ["game"]}}\nstatic func make(_k: String, _s: String) -> Node3D:\n\tvar r := Rig.new({"Hips": ["", Vector3(0, .2, 0)], "Head": ["Hips", Vector3(0, .5, 0)]})\n\tr.stand.Head = Vector3(0, 0, .5)\n\tr.moves = ["idle"]\n\tvar c := Cubes.new(.1)\n\tc.box(Vector3i(-2, 0, -1), Vector3i(2, 4, 1), Color(.8, .3, .2))\n\tc.box(Vector3i(0, 1, 1), Vector3i(0, 3, 1), Color(.2, .3, .8))\n\tr.add("Hips", c.mesh(), "body")\n\tc = Cubes.new(.1)\n\tc.box(Vector3i(-1, 5, -1), Vector3i(1, 7, 1), Color(.9, .8, .3))\n\tr.add("Head", c.mesh(), "head")\n\treturn r.build(StandardMaterial3D.new(), true)\n')
        text, bad = self.call_tool("export", target="pup.gd", save="pup.glb")
        self.assertFalse(bad, text)
        j, _ = self.glb(self.dir / "pup.glb")
        self.assertIn("pup.glb: 24 triangles", text)      # two boxes, whatever their colours
        a = j["accessors"][j["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
        self.assertAlmostEqual(a["min"][0], -.15 * math.cos(.5) - .3 * math.sin(.5), 4)      # the head is turned: it is its corner
        self.assertAlmostEqual(a["max"][1], .5 + .3 * math.cos(.5) + .15 * math.sin(.5), 4)
        self.assertFalse(any("rotation" in n for n in j["nodes"]))      # and its bone is not turned at rest
        (self.dir / "hers.glb").write_text("of the user")
        self.assertTrue(self.call_tool("export", target="pup.gd", save="hers.glb")[1])
        self.assertEqual((self.dir / "hers.glb").read_text(), "of the user")

    @needs_godot
    def test_voxelize(self):
        """A closed body is filled, its colours are kept, and what was made by the user is not written over."""
        import studio
        if not studio.native("voxelize"): self.skipTest("native/voxelize is not built: cargo build --release")
        (self.dir / "two.gd").write_text('extends Node3D\nfunc _init() -> void:\n' + "".join(f"\tvar m{i} := MeshInstance3D.new()\n\tvar b{i} := BoxMesh.new()\n\tb{i}.size = Vector3({x}, 2, 1)\n\tvar k{i} := StandardMaterial3D.new()\n\tk{i}.albedo_color = Color({c})\n\tb{i}.material = k{i}\n\tm{i}.mesh = b{i}\n\tm{i}.position.y = {y}\n\tadd_child(m{i})\n" for i, (x, c, y) in enumerate(((2, ".8, .1, .1", 1), (1, ".1, .1, .8", 3)))))
        text, bad = self.call_tool("voxelize", target="two.gd", cubes=16, save="two_cubes.scn")
        self.assertFalse(bad, text)
        d = json.loads((self.dir / "two_cubes.json").read_text())
        self.assertEqual(d["size"], [8, 16, 4])
        count = {c: sum(f.count(k) for f in d["floors"]) for k, c in d["colours"].items()}
        self.assertEqual(sum(count.values()), 8 * 8 * 4 + 4 * 8 * 4)      # full inside too
        self.assertEqual(len(count), 2)
        self.assertIn("2.00 x 4.00 x 1.00 m", text)
        (self.dir / "own.scn").write_text("of the user")
        self.assertTrue(self.call_tool("voxelize", target="two.gd", save="own.scn")[1])
        self.assertEqual((self.dir / "own.scn").read_text(), "of the user")

    @needs_godot
    @unittest.skipUnless(os.environ.get("EYE"), "slow, and downloads 88 MB: EYE=1 to run it")
    def test_critique(self):
        """A picture taken from a known place: it finds the framing, and knows that a robot without eyes is further from it."""
        import studio
        kit = HERE.parent / "project"
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        (self.dir / "voxel_forge/rig.gd").write_text((kit / "voxel_forge/rig.gd").read_text())
        good = (kit / "demo/robot.gd").read_text()
        (self.dir / "seen.gd").write_text(good)
        s = studio.Studio(self.dir)
        try:
            cam = cameras.save((cameras.looking(-35, 18), 520.0, 0.0, -.47, 0.0), (480, 560))
            got = s.ask({"op": "shots", "target": "res://seen.gd", "piece": "robot", "state": "parts", "cams": [cam], "size": [480, 560], "into": str(self.dir / "ref"),
                "light": {"to": [-.683, .707, .183], "sun": [1.0, .8, .6], "ambient": [.35, .4, .5]}})      # 40 degrees to the left of that camera, 45 up
            self.assertTrue(got["ok"], got)
        finally:
            s.stop()
        with open(self.dir / "ref0.png", "ab") as f:      # a picture never seen: it remembers the framing of each one
            f.write(os.urandom(8))
        ask = {"target": "seen.gd", "piece": "robot", "state": "parts", "reference": "ref0.png"}
        text, bad = self.call_tool("critique", **ask)
        self.assertTrue(bad)
        self.assertIn("say from where", text)
        text, bad = self.call_tool("critique", **ask, **{"from": [-22, 28]})
        self.assertFalse(bad, text)
        turn, up = map(int, re.search(r"Framing found: (\d+) degrees to its right, (-?\d+) from above", text).groups())
        self.assertLess(abs(turn - 35), 5, text)
        self.assertLess(abs(up - 18), 5, text)
        side, high = map(int, re.search(r"from (\d+) degrees to the left of the camera and (\d+) up", text).groups())
        self.assertLess(abs(side - 40), 12, text)
        self.assertLess(abs(high - 45), 12, text)
        self.assertNotIn("CAREFUL", text)
        self.assertNotIn("Small light", text)
        self.assertGreaterEqual(int(re.search(r"outline (\d+) %", text)[1]), 90, text)      # dark parts on a dark background count too
        (self.dir / "seen.gd").write_text(good.replace("const LIGHT := Color(.55, .95, 1.0)", "const LIGHT := Color(.10, .11, .13)"))
        text, bad = self.call_tool("critique", **ask)
        self.assertIn("FURTHER", text)
        self.assertIn("Small light", text)
        self.assertRegex(text, r"WORSE: .*head")

    @needs_godot
    def test_holes_and_hovering(self):
        self.write("""var f := BoxMesh.new().get_faces()
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in range(0, f.size(), 3): if f[i].y + f[i + 1].y + f[i + 2].y < 1.4: for z in 3: t.add_vertex(f[i + z] * .3 + Vector3(0, .15, .6))
	t.generate_normals()
	var q := MeshInstance3D.new()
	q.mesh = t.commit()
	n.add_child(q)""")
        self.assertIn("the inside of", self.show(piece="post")[0])
        self.write("""var q := MeshInstance3D.new()
	q.name = "lid"
	q.mesh = BoxMesh.new()
	(q.mesh as BoxMesh).size = Vector3(.5, .1, .5)
	q.position.y = 1.10
	n.add_child(q)
	var p := MeshInstance3D.new()
	p.name = "pin"
	p.mesh = BoxMesh.new()
	(p.mesh as BoxMesh).size = Vector3(.03, .1, .03)
	p.position = Vector3(.1, 1.02, 0)
	n.add_child(p)""")
        self.assertIn("'lid' hovers 5.0 cm above", self.show(piece="post")[0])

    @needs_godot
    def test_views(self):
        for a in ({"mode": "wire"}, {"mode": "clay"}, {"focus": [0, .5, .15, .1]}, {"times": [0, .1]}, {"view": "top"}, {"view": "parts"}, {"view": "read"}, {"light": "night"}, {"focus": "post"}):
            with self.subTest(a):
                text, pic, bad = self.show(piece="post", **a)
                self.assertTrue(pic and not bad, text)

    def test_marker_only_after_success(self):
        """A failed export leaves no marker: a file of the user put there later stays."""
        import studio
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        (self.dir / "broken.json").write_text("{")
        (self.dir / "fine.json").write_text(json.dumps(BOX))
        self.assertTrue(self.call_tool("export", target="broken.json", save="late.glb")[1])
        self.assertFalse((self.dir / "late.glb.made").exists())
        (self.dir / "late.glb").write_text("of the user")
        self.assertTrue(self.call_tool("export", target="fine.json", save="late.glb")[1])
        self.assertEqual((self.dir / "late.glb").read_text(), "of the user")
        # what export made it writes again, and a level that it did not make is of the user
        self.assertFalse(self.call_tool("export", target="fine.json", save="twice.glb")[1])
        self.assertFalse(self.call_tool("export", target="fine.json", save="twice.glb")[1])
        (self.dir / "twice_1.glb").write_text("of the user")
        text, bad = self.call_tool("export", target="fine.json", save="twice.glb", levels=[3])
        self.assertTrue(bad)
        self.assertIn("twice_1.glb already exists", text)
        self.assertEqual((self.dir / "twice_1.glb").read_text(), "of the user")

    def test_voxelize_that_fails_leaves_no_marker(self):
        import studio
        class Godot:
            def ask(self, what):
                if what["op"] == "mesh":
                    Path(what["into"]).write_bytes(b"")
                    return {"ok": True}
                return {"ok": False, "text": "no scene"}
        real = studio.subprocess.run, studio.native
        studio.native = lambda name: ["voxelize"]
        studio.subprocess.run = lambda cmd, **_: (Path(cmd[-1]).write_text("{}"), subprocess.CompletedProcess(cmd, 0, "{}", ""))[1]
        try:
            server = studio.Server(str(self.dir))
            server.studios[self.dir.resolve()] = Godot()
            self.assertFalse(server.voxelize({"target": "lib.gd", "save": "lost.scn"}, self.dir.resolve())[2])
        finally:
            studio.subprocess.run, studio.native = real
            server.studios.clear()
        self.assertEqual([p.name for p in self.dir.glob("lost.*")], [])

    @unittest.skipUnless(shutil.which("uv"), "needs uv")
    def test_blueprint_writes_only_its_own_files(self):
        """save stays inside the project, ends in .json, and is never a file of the user."""
        def px(x, y):
            for left in (20, 140):
                if left <= x < left + 80 and 20 <= y < 100: return (200, 40, 40) if y < 60 else (40, 40, 200)
            return (255, 255, 255)
        raw = b"".join(b"\0" + b"".join(bytes(px(x, y)) for x in range(240)) for y in range(120))
        chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        (self.dir / "flat.png").write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 240, 120, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
        ask = {"reference": "flat.png", "views": {"front": [10, 10, 110, 110], "left": [130, 10, 230, 110]}, "cube": 10}
        (self.dir / "mine.json").write_text("of the user")
        (self.dir / "notes.txt").write_text("of the user")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write("outside")
        try:
            for save, why in ((f.name, "inside the project"), ("../out.json", "inside the project"), ("notes.txt", ".json"), ("mine.json", "already exists")):
                text, bad = self.call_tool("blueprint", **ask, save=save)
                self.assertTrue(bad, (save, text))
                self.assertIn(why, text)
            self.assertEqual(Path(f.name).read_text(), "outside")
        finally:
            os.unlink(f.name)
        self.assertEqual(((self.dir / "mine.json").read_text(), (self.dir / "notes.txt").read_text()), ("of the user", "of the user"))
        for _ in range(2):      # what it made it writes again
            text, bad = self.call_tool("blueprint", **ask, save="flat/body.json")
            self.assertFalse(bad, text)
        self.assertIn("floors", json.loads((self.dir / "flat/body.json").read_text()))

    def test_a_piece_in_json_works_after_resting(self):
        import studio
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        (self.dir / "rest.json").write_text(json.dumps(BOX))
        server = studio.Server(str(self.dir))
        try:
            self.assertTrue(server.call("show", {"target": "rest.json"})[2])
            for s in server.studios.values():
                s.stop()      # what rest() does after 15 minutes
            self.assertTrue(server.call("show", {"target": "rest.json"})[2])
        finally:
            server.end()

    def test_view_says_every_error(self):
        """Whatever breaks while the page is open, /version says it."""
        (self.dir / "live.json").write_text(json.dumps(BOX))
        code = f"import sys; sys.path.insert(0, {str(HERE)!r}); import view\ndef data(*a): raise ValueError('odd thing')\nview.data = data\nview.serve({str(self.dir / 'live.json')!r}, show=False)"
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            url = p.stdout.readline().split(" at ")[1].split()[0]
            for _ in range(2):
                self.assertIn("odd thing", json.load(urllib.request.urlopen(url + "version", timeout=10))["error"])
        finally:
            p.kill()
            p.wait()
            p.stdout.close()

    def test_messages_asked_wrong(self):
        """The server survives anything, and says what is missing."""
        self.p.stdin.write("5\n[1]\n")
        self.p.stdin.flush()
        for _ in range(2):
            self.assertEqual(json.loads(self.p.stdout.readline())["error"]["code"], -32600)
        self.assertEqual(self.ask("ping", 5), {})
        self.assertEqual(self.call_tool("show"), ("show needs target", True))
        self.assertEqual(self.call_tool("critique"), ("critique needs target, reference", True))
        self.assertIn("each of pictures of camera needs reference", self.call_tool("camera", pictures=[{}])[0])

    def test_another_light_or_piece_is_not_worse(self):
        """Numbers are only compared between the same piece and state in the same light."""
        import studio
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        for name in ("one.json", "two.json"):
            (self.dir / name).write_text(json.dumps(BOX))
        (self.dir / "light.png").write_bytes(os.urandom(64))
        fake = self.dir / "fake_eye.py"
        fake.write_text("import json, os, sys\nsay = json.loads(input())\nn = float(os.environ['FAKE_SCORE'])\nprint(json.dumps({'done': {'score': {'shape': n}, 'total': n, 'camera': [0, 0], 'like': 1, 'outline': None, 'light': None, 'zones': [], 'lamps': [], 'spots': []}}))")
        real = studio.eye_command, studio.HOME
        studio.eye_command, studio.HOME = lambda *_: [sys.executable, str(fake)], self.dir / "home"
        server = studio.Server(str(self.dir))
        def look(n, **a):
            os.environ["FAKE_SCORE"] = str(n)
            return server.call("critique", {"target": "one.json", "reference": "light.png", **a})[0]
        try:
            look(80, **{"from": [0, 0]})
            self.assertIn("Since last time: +0.0", look(80))
            text = look(61.3, light="studio")
            self.assertNotIn("FURTHER", text)
            self.assertIn("does not compare", text)
            self.assertIn("Since last time: -11.3", look(50, light="studio"))
            with self.assertRaisesRegex(studio.Trouble, "say from where"):      # another piece starts its own history
                look(20, target="two.json")
            self.assertNotIn("Since last time", look(20, state="open"))      # the framing is kept, the number is not compared
        finally:
            studio.eye_command, studio.HOME = real
            os.environ.pop("FAKE_SCORE", None)
            server.end()

    @needs_godot
    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("kwin_wayland") and shutil.which("dbus-run-session"), "needs KWin")
    def test_a_long_temporary_folder(self):
        """A socket has a short name: the one of D-Bus does not go in a deep folder."""
        import studio
        room = self.dir / ("deep" * 30)
        room.mkdir()
        studio.screened(["godot"], room)
        where = re.search(r"unix:tmpdir=([^<]+)<", (room / "bus.conf").read_text())[1]
        self.assertLess(len(where), 80)
        p = subprocess.run([sys.executable, str(HERE / "studio.py"), "show", "lib.gd", "post", "--project", str(self.dir), "--out", str(room / "sheet.png")], env={**os.environ, "TMPDIR": str(room), "STUDIO_SCREEN": "hidden"}, capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_godot_that_is_not_there(self):
        import studio
        was = os.environ.get("GODOT")
        os.environ["GODOT"] = str(self.dir / "no-godot")
        try:
            with self.assertRaisesRegex(studio.Trouble, "GODOT is .*no-godot"):
                studio.godot()
        finally:
            os.environ.pop("GODOT")
            if was:
                os.environ["GODOT"] = was

    @needs_godot
    def test_lighter_without_its_program(self):
        """It fails and says where the program should be, and does not answer OK."""
        kit = self.dir / "kit"
        shutil.copytree(HERE, kit / "studio", ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
        shutil.copytree(HERE.parent / "project/voxel_forge", kit / "project/voxel_forge", ignore=shutil.ignore_patterns("cache"), dirs_exist_ok=True)
        p = subprocess.run([sys.executable, str(kit / "studio/studio.py"), "show", "lib.gd", "post", "--view", "lighter", "--project", str(self.dir), "--out", str(kit / "sheet.png")], env={k: v for k, v in os.environ.items() if k != "VOXEL_FORGE_LIGHTEN"}, capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(str(kit.resolve() / "native/lighten/target/release/lighten"), p.stdout)
        shutil.rmtree(kit)

    @needs_godot
    def test_export_says_what_it_needs(self):
        """A piece that is not of cubes.gd: the words are those of export and view, not of simplify."""
        (self.dir / "voxel_forge").mkdir(exist_ok=True)
        for f in ("cubes.gd", "rig.gd"): (self.dir / "voxel_forge" / f).write_text((HERE.parent / "project/voxel_forge" / f).read_text())
        for tool in ("export", "view"):
            text, bad = self.call_tool(tool, target="lib.gd", piece="post")
            self.assertTrue(bad)
            self.assertIn("export and view need", text)
            self.assertIn("cubes.gd", text)
            self.assertNotIn("simplify", text)

    def test_weigh_a_scene_that_is_not_there(self):
        text, bad = self.call_tool("weigh", scene="res://nowhere.tscn")
        self.assertTrue(bad)
        self.assertIn(str(self.dir.resolve() / "nowhere.tscn"), text)
        self.assertNotIn("heavy_check", text)

    def test_put_with_zeros(self):
        import studio
        if not studio.native("forge") or not studio.native("simplify"): self.skipTest("native/forge or native/simplify is not built: cargo build --release")
        (self.dir / "zero.json").write_text(json.dumps({"parts": [{"name": "nothing", "put": [0] * 12, "cells": [0, 0, 0] + [255] * 6}]}))
        text, bad = self.call_tool("export", target="zero.json", levels=[3], save="zero.glb")
        self.assertTrue(bad)
        self.assertIn("part 'nothing': put has a column of zeros", text)

    def browser(self, page, script, before="", size=(900, 900)):
        """The page in a headless browser, driven by DevTools through two pipes: what script leaves in the variable told"""
        exe = next((shutil.which(w) for w in ("/opt/brave-bin/brave", "brave", "chromium", "google-chrome") if shutil.which(w)), None)
        if not exe or os.name != "posix":
            self.skipTest("needs Brave or Chromium")
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "page.html").write_text(page, encoding="utf-8")
            (hears, say), (hear, says) = os.pipe(), os.pipe()
            ends = [fcntl.fcntl(f, fcntl.F_DUPFD, 10) for f in (hears, says)]
            flags = ["--headless=new", "--no-first-run", "--password-store=basic", "--disable-extensions", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--remote-debugging-pipe", f"--user-data-dir={d}/user"]
            pid = os.posix_spawn(exe, [exe, *flags], os.environ, file_actions=[(os.POSIX_SPAWN_DUP2, ends[0], 3), (os.POSIX_SPAWN_DUP2, ends[1], 4), (os.POSIX_SPAWN_OPEN, 1, os.devnull, os.O_WRONLY, 0), (os.POSIX_SPAWN_OPEN, 2, os.devnull, os.O_WRONLY, 0)])
            for f in (hears, says, *ends):
                os.close(f)
            got, count = b"", 0
            def heard():
                nonlocal got
                while b"\0" not in got:
                    self.assertTrue(select.select([hear], [], [], 60)[0], "the browser does not answer")
                    more = os.read(hear, 1 << 16)
                    self.assertTrue(more, "the browser closed")
                    got += more
                one, got = got.split(b"\0", 1)
                return json.loads(one)
            def tell(method, to=None, **params):
                nonlocal count
                count += 1
                os.write(say, json.dumps({"id": count, "method": method, "params": params, **({"sessionId": to} if to else {})}).encode() + b"\0")
                while (m := heard()).get("id") != count:
                    pass
                self.assertNotIn("error", m)
                return m["result"]
            try:
                target = tell("Target.createTarget", url="about:blank")["targetId"]
                s = tell("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
                tell("Emulation.setDeviceMetricsOverride", s, width=size[0], height=size[1], deviceScaleFactor=1, mobile=False)
                tell("Page.enable", s)
                tell("Page.addScriptToEvaluateOnNewDocument", s, source=before)
                tell("Page.navigate", s, url=(Path(d) / "page.html").as_uri())
                while heard().get("method") != "Page.loadEventFired":
                    pass
                done = tell("Runtime.evaluate", s, awaitPromise=True, returnByValue=True, expression=f"(async () => {{ const wait = (ms = 300) => new Promise((r) => setTimeout(r, ms)); let told; await wait(1500); {script} return told; }})()")
                self.assertNotIn("exceptionDetails", done)
                return done["result"].get("value")
            finally:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                os.close(say)
                os.close(hear)
                time.sleep(.3)      # its children leave the folder

    def test_viewer_frees_what_it_replaces(self):
        """Each live reload deletes its programs and shaders and closes its pictures."""
        import studio, view
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        (self.dir / "leak.json").write_text(json.dumps(BOX))
        what = view.data(self.dir / "leak.json")
        count = """window.alive = {}; const P = WebGL2RenderingContext.prototype;
for (const k of ["Program", "Shader", "Buffer", "Texture", "VertexArray"]) { alive[k] = 0; const make = P["create" + k], end = P["delete" + k]; P["create" + k] = function (...a) { alive[k]++; return make.apply(this, a); }; P["delete" + k] = function (o) { if (o) alive[k]--; return end.call(this, o); }; }
alive.picture = 0; const bitmap = window.createImageBitmap; window.createImageBitmap = async (...a) => { alive.picture++; return bitmap(...a); }; const close = ImageBitmap.prototype.close; ImageBitmap.prototype.close = function () { alive.picture--; return close.call(this); };
window.version = 1; window.fetch = async (u) => ({ json: async () => u === "version" ? { version: String(window.version), error: null } : """ + json.dumps(what) + " });"
        got = self.browser(view.page(None, True), "await wait(); const one = { ...alive }; for (let i = 0; i < 4; i++) { version++; await wait(900); } told = [one, alive];", count)
        self.assertEqual(got[0], got[1])
        self.assertEqual((got[1]["picture"], got[1]["Shader"]), (0, 0), got)

    def test_viewer_reads_glb_of_others(self):
        """Stride, no indices, nodes that move and turn their children, several primitives in a mesh, and a message for what cannot be read."""
        import view
        tri = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        blob = b"".join(struct.pack("<6f", *p, 0, 0, 1) for p in tri)      # place and normal in turns
        j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
             "nodes": [{"name": "up", "translation": [0, 5, 0], "scale": [2, 2, 2], "children": [1]}, {"name": "sheet", "mesh": 0, "translation": [1, 0, 0], "rotation": [0, 0, math.sin(math.pi / 4), math.cos(math.pi / 4)]}],
             "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}}, {"attributes": {"POSITION": 0}}]}],
             "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}, {"bufferView": 0, "byteOffset": 12, "componentType": 5126, "count": 3, "type": "VEC3"}],
             "bufferViews": [{"buffer": 0, "byteLength": len(blob), "byteStride": 24}], "buffers": [{"byteLength": len(blob)}]}
        def glb(j, blob):
            text = json.dumps(j).encode()
            text += b" " * (-len(text) % 4)
            return b"glTF" + struct.pack("<III4s", 2, 28 + len(text) + len(blob), len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\0") + blob
        ask = "const p = viewer.piece; told = p ? { tris: p.tris, lo: p.lo, hi: p.hi, parts: p.meshes.map((m) => m.name), said: document.getElementById('said').textContent, error: document.querySelector('canvas').getContext('webgl2').getError() } : { said: document.getElementById('said').textContent };"
        (self.dir / "other.glb").write_bytes(glb(j, blob))
        got = self.browser(view.page(view.data(self.dir / "other.glb")), ask)
        self.assertEqual((got["tris"], got["error"]), (2, 0), got)
        for a, b in zip(got["lo"] + got["hi"], [0, 5, 0, 2, 7, 0]):      # turned a quarter, moved, and twice as large
            self.assertAlmostEqual(a, b, 4, got)
        for name, data in (("cut.glb", glb(j, blob)[:60]), ("text.glb", b"not a model at all, but long enough to have a header")):
            (self.dir / name).write_bytes(data)
            got = self.browser(view.page(view.data(self.dir / name)), ask)
            self.assertRegex(got["said"], "cannot be read|No se puede leer")

    def test_viewer_on_a_phone(self):
        """With the picture open there is still room for the piece."""
        import studio, view
        if not studio.native("forge"): self.skipTest("native/forge is not built: cargo build --release")
        (self.dir / "phone.json").write_text(json.dumps(BOX))
        raw = zlib.compress(b"".join(b"\0" + b"\xff\0\0" * 90 for _ in range(160)))
        chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        (self.dir / "tall.png").write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 90, 160, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b""))
        page = view.page(view.data(self.dir / "phone.json", self.dir / "tall.png"))
        for size in ((360, 640), (640, 360)):
            got = self.browser(page, "document.getElementById('ref').click(); await wait(); told = document.querySelector('main').clientHeight;", size=size)
            self.assertGreaterEqual(got, 200, size)


class WithoutGodot(unittest.TestCase):
    """The tools that need no Godot, through the server of an agent, with GODOT pointing nowhere and no godot at hand."""
    # two bodies, one on the other: 2 x 2 x 1 m red, and 1 x 2 x 1 m blue
    TWO = {"cube": .25, "parts": [{"name": "low", "do": [["box", [-4, 0, -2], [4, 8, 2], "#cc1a1a"]]}, {"name": "high", "do": [["box", [-2, 8, -2], [2, 16, 2], "#1a1acc"]]}]}

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name).resolve()
        cls.bin = cls.dir / "bin"      # the programs that are left: no godot among them
        cls.bin.mkdir()
        for name in ("uv", "sh"):
            there = shutil.which(name)
            if there:      # with its own name: on Windows it is uv.exe, and a link may not be allowed there
                try:
                    (cls.bin / Path(there).name).symlink_to(there)
                except OSError:
                    shutil.copy2(there, cls.bin / Path(there).name)
        cls.env = {**os.environ, "GODOT": "/no/existe", "PATH": str(cls.bin), "XDG_CACHE_HOME": str(cls.dir / "cache")}
        cls.env.pop("VOXEL_FORGE_ENGINE", None)
        cls.game = cls.dir / "free"      # no project.godot: nothing here is of Godot
        cls.game.mkdir()
        cls.p = subprocess.Popen([sys.executable, str(HERE / "studio.py"), "--project", str(cls.game)], env=cls.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.p.stdin.close()
        cls.p.wait(20)
        cls.p.stdout.close()
        cls.tmp.cleanup()

    def tool(self, name, **a):
        """(text, picture or None, ok)"""
        type(self).n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": "tools/call", "params": {"name": name, "arguments": a}}) + "\n")
        self.p.stdin.flush()
        r = json.loads(self.p.stdout.readline())["result"]
        return r["content"][0]["text"], base64.b64decode(r["content"][1]["data"]) if len(r["content"]) > 1 else None, not r["isError"]

    def built(self, *names):
        for n in names:
            if not studio.native(n): self.skipTest(f"native/{n} is not built: cargo build --release")

    def glb(self, name, piece):
        """A .glb made from cubes, without any engine"""
        (self.game / f"{name}.json").write_text(json.dumps(piece))
        subprocess.run([studio.native("forge")[0], "export", str(self.game / f"{name}.json"), str(self.game / f"{name}.glb")], check=True, capture_output=True)
        return f"{name}.glb"

    def photo(self, glb, out, yaw=0):
        """A flat picture of 600 x 700 pixels, 250 for each metre, with y = 2 m in the middle"""
        import glance
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        g = glance.Glance(self.game / glb)
        try:
            got = g.ask({"op": "shots", "size": [600, 700], "into": str(self.game / out), "cams": [{"right": [c, 0, -s], "up": [0, 1, 0], "back": [s, 0, c], "at": [9 * s, 2, 9 * c], "flat": True, "size": 2.8 * 2}]})
        finally:
            g.end()
        self.assertTrue(got["ok"], got)
        (self.game / f"{out}0.png").replace(self.game / f"{out}.png")
        return f"{out}.png"

    def match(self, text):
        return int(re.search(r"outlines match (\d+) %|outline (\d+) %", text).expand(r"\1\2") or 0)

    def test_compare_by_view(self):
        """A .glb and a .json against their own picture match; with another shape they say where not."""
        self.built("forge", "glance", "sight")
        self.glb("two", self.TWO)
        ref = self.photo("two.glb", "front")
        for target in ("two.glb", "two.json"):
            text, pic, ok = self.tool("compare", target=target, reference=ref, view="front")
            self.assertTrue(ok, text)
            self.assertGreaterEqual(self.match(text), 97, text)
            self.assertIn("yours 2.000 x 4.000", text)      # taken from its own height
            self.assertTrue(pic.startswith(b"\x89PNG"))
        low = {"cube": .25, "parts": [{"name": "low", "do": [["box", [-4, 0, -2], [4, 16, 2], "#cc1a1a"]]}]}      # as tall, and wide all the way up
        self.glb("wide", low)
        text, _, ok = self.tool("compare", target="wide.glb", reference=ref, view="front", tall=4)
        self.assertTrue(ok, text)
        self.assertAlmostEqual(self.match(text), 75, delta=2)
        self.assertRegex(text, r"right edge: (49|50)\.\d cm too far out")
        text, _, ok = self.tool("compare", target="two.glb", reference=ref, view="fit")
        self.assertTrue(ok, text)
        self.assertGreaterEqual(self.match(text), 93, text)
        self.assertIn("The camera of the reference looks like", text)

    def test_compare_through_the_camera(self):
        self.built("forge", "glance", "sight")
        ref = self.photo(self.glb("two", self.TWO), "cam")
        at = lambda x, y: [300 + x * 125, 350 - (y - 2) * 125]      # 700 pixels for 5.6 m
        text, _, ok = self.tool("camera", fresh=True, pictures=[{"reference": ref, "view": "front", "points": {"foot": at(-1, 0), "top": at(-.5, 4), "step": at(1, 2)}}], known={"foot": [-1, 0, .5], "top": [-.5, 4, .5], "step": [1, 2, .5]})
        self.assertTrue(ok, text)
        text, pic, ok = self.tool("compare", target="two.glb", reference=ref)
        self.assertTrue(ok, text)
        self.assertGreaterEqual(self.match(text), 97, text)
        self.assertIn("through its camera", text)
        self.assertIn("critique", text)      # where the colours are
        self.assertTrue(pic.startswith(b"\x89PNG"))
        text, _, ok = self.tool("compare", target="two.glb", reference=ref, zone=[0, 0, 600, 300])
        self.assertTrue(ok, text)
        self.assertIn("Only that part", text)

    def test_voxelize_a_glb(self):
        """The same cubes that went in come out, with their colours, as a file of cubes.gd and as a .glb."""
        self.built("forge", "glance", "voxelize")
        self.glb("two", self.TWO)
        text, pic, ok = self.tool("voxelize", target="two.glb", cubes=16)
        self.assertTrue(ok, text)
        self.assertTrue(pic.startswith(b"\x89PNG"))
        d = json.loads((self.game / "two_cubes.json").read_text())
        self.assertEqual(d["size"], [8, 16, 4])
        count = {c: sum(f.count(k) for f in d["floors"]) for k, c in d["colours"].items()}
        self.assertEqual(sorted(count), ["#1a1acc", "#cc1a1a"])
        # full inside too. At the seam two faces lie on each other, and some cubes take the colour of the other body, as with Godot
        self.assertEqual(sum(count.values()), 8 * 8 * 4 + 4 * 8 * 4)
        self.assertAlmostEqual(count["#cc1a1a"], 8 * 8 * 4, delta=32)
        self.assertTrue((self.game / "two_cubes.glb").read_bytes().startswith(b"glTF"))
        self.assertIn("2.00 x 4.00 x 1.00 m", text)
        raw = (self.game / "two.glb").read_bytes()      # the same model as a .gltf, with its numbers inside
        long = struct.unpack_from("<I", raw, 12)[0]
        j = json.loads(raw[20:20 + long])
        j["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(raw[28 + long:]).decode()
        (self.game / "same.gltf").write_text(json.dumps(j))
        text, _, ok = self.tool("voxelize", target="same.gltf", cubes=16)
        self.assertTrue(ok, text)
        self.assertEqual(json.loads((self.game / "same_cubes.json").read_text()), d)
        text, _, ok = self.tool("voxelize", target="two.glb", cubes=16)      # what it made it can write again
        self.assertTrue(ok, text)
        (self.game / "mine.glb").write_text("of the user")
        text, _, ok = self.tool("voxelize", target="two.glb", save="mine.glb")
        self.assertFalse(ok)
        self.assertEqual((self.game / "mine.glb").read_text(), "of the user")
        text, _, ok = self.tool("voxelize", target="two.glb", save="x.scn")
        self.assertFalse(ok)
        self.assertIn("save has to end in .glb", text)

    def test_simplify_a_piece_in_json(self):
        self.built("forge", "simplify")
        (self.game / "robot.json").write_text((HERE.parent / "examples/robot.json").read_text())
        text, pic, ok = self.tool("simplify", target="robot.json", boxes=12)
        self.assertTrue(ok, text)
        self.assertRegex(text, r"1[012] boxes: 242 triangles before")
        self.assertTrue(pic.startswith(b"\x89PNG"))
        self.assertIn("boxed", (self.game / "robot_simple.json").read_text())
        self.assertTrue((self.game / "robot_simple.glb").read_bytes().startswith(b"glTF"))
        (self.game / "own.json").write_text("{}")
        text, _, ok = self.tool("simplify", target="robot.json", save="own.json")
        self.assertFalse(ok)
        self.assertEqual((self.game / "own.json").read_text(), "{}")
        self.assertFalse(self.tool("simplify", target="robot.json", save="robot.json")[2])

    def test_view_of_a_glb_without_a_project(self):
        self.built("forge")
        self.glb("two", self.TWO)
        text, _, ok = self.tool("view", target="two.glb")
        self.assertTrue(ok, text)
        self.assertTrue((self.game / "two.html").is_file())

    @unittest.skipUnless(shutil.which("uv"), "needs uv")
    def test_blueprint_without_a_project(self):
        white, grey = b"\xff\xff\xff", b"\x40\x40\x40"
        rows = b"".join(b"\0" + b"".join(grey if 20 <= x < 60 and 20 <= y < 100 else white for x in range(80)) for y in range(120))
        chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        (self.game / "flat.png").write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 80, 120, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
        text, _, ok = self.tool("blueprint", reference="flat.png", views={"front": [10, 10, 70, 110], "left": [10, 10, 70, 110]}, cube=10)
        self.assertNotIn("project.godot", text)
        self.assertTrue(ok, text)

    def test_what_needs_godot_says_the_way_out(self):
        game = self.dir / "game"
        game.mkdir(exist_ok=True)
        (game / "project.godot").write_text("config_version=5\n")
        (game / "a.gd").write_text("extends Node3D\n")
        (game / "a.tscn").write_text('[gd_scene format=3]\n[node name="a" type="Node3D"]\n')
        (game / "r.png").write_bytes(b"")
        g = str(game)
        for tool, a, word in (("show", {"target": "a.gd"}, "show takes a .glb"), ("show", {"target": "a.tscn"}, "show takes a .glb"),
                              ("compare", {"target": "a.gd", "reference": "r.png", "view": "front"}, "compare takes a .glb"),
                              ("voxelize", {"target": "a.tscn"}, "voxelize takes a .glb"), ("simplify", {"target": "a.gd"}, "written in .json"),
                              ("export", {"target": "a.gd"}, "write the piece in JSON"), ("view", {"target": "a.gd"}, "write the piece in JSON"),
                              ("weigh", {"scene": "a.tscn"}, "show of a .glb")):
            text, _, ok = self.tool(tool, project=g, **a)
            self.assertFalse(ok, f"{tool}: {text}")
            self.assertIn("/no/existe", text, tool)
            self.assertIn(word, text, tool)

    def test_guide_and_the_step_of_a_part(self):
        text, _, ok = self.tool("guide", topic="soft")
        self.assertTrue(ok)
        for word in ("Parts, step by step", "Moving points by hand", "From a drawing", "## The steps of each part", "12. the bridge"):
            self.assertIn(word, text)
        self.assertIn("without Godot", self.tool("guide", topic="studio")[0])
        self.built("soft")
        torso = str(HERE.parent / "examples/parts/torso.py")
        seen = {}
        for step in (1, 12):
            text, pic, ok = self.tool("soft", target=torso, step=step, still=True)
            self.assertTrue(ok, text)
            self.assertIn(f"Step {step} of 12 of torso:", text)
            seen[step] = int(re.search(r"(\d+) triangles", text)[1])
        self.assertLess(seen[1] * 3, seen[12])
        self.assertIn(f"{seen[12]} triangles", self.tool("soft", target=torso, still=True)[0])      # the step does not stay for the next one
        text, _, ok = self.tool("soft", target=str(HERE.parent / "examples/gnome.py"), step=3)
        self.assertFalse(ok)
        self.assertIn("does not read a step", text)

    def test_edit_writes_the_page_and_does_not_wait(self):
        began = time.time()
        text, _, ok = self.tool("edit", part="torso", port=8791)
        self.assertTrue(ok, text)
        self.assertLess(time.time() - began, 30)
        page = (self.game / "edit_torso.html").read_text()
        self.assertIn('const SERVER="http://127.0.0.1:8791"', page)
        self.assertIn(f"python3 {HERE / 'edit.py'} --port 8791 --part torso", text)
        self.assertIn("torso.json", text)
        self.assertTrue(self.tool("edit", part="torso", port=8791)[2])      # its own page it writes again
        (self.game / "my.html").write_text("of the user")
        self.assertFalse(self.tool("edit", save="my.html")[2])
        self.assertEqual((self.game / "my.html").read_text(), "of the user")
        self.assertFalse(self.tool("edit", part="tail")[2])

if __name__ == "__main__":
    unittest.main()
