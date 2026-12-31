#!/usr/bin/env python3
"""Checks the studio through the same door an agent uses. Needs Godot:   python3 studio/test_studio.py"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEP = "extends RefCounted\nstatic func tall() -> float: return 1.0\n"
LIB = """extends RefCounted
const Dep := preload("res://dep.gd")
const LIST := {"post": {"states": ["a"], "tris": 100, "floor": true}, "ball": {"states": ["a"], "tris": 10}}
static func make(k: String, _s: String) -> Node3D:
	var n := Node3D.new()
	var o := MeshInstance3D.new()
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

    def test_good_piece(self):
        text, pic, bad = self.show(piece="post")
        self.assertIn("post a: OK", text)
        self.assertIn("30.0 x 100.0 x 30.0 cm" if "cm" in text else "0.30 x 1.00 x 0.30 m", text)
        self.assertTrue(pic and not bad)

    def test_all_pieces(self):
        text, pic, _ = self.show()
        self.assertIn("BAD ball", text)      # over its limit of triangles
        self.assertIn("ok  post", text)
        self.assertTrue(pic)

    def test_reloads_what_it_depends_on(self):
        self.show(piece="post")
        self.write(dep=DEP.replace("1.0", "1.5"))
        text, _, _ = self.show(piece="post", view="before")
        self.assertIn("0.30 x 1.50 x 0.30 m", text)

    def test_syntax_error_says_where(self):
        self.write(lib=LIB.replace("Node3D.new()", "Node3D.new("))
        text, _, bad = self.show(piece="post")
        self.assertTrue(bad)
        self.assertIn("res://lib.gd:5", text)

    def test_running_error_is_not_ok(self):
        self.write("var z = null\n\tz.go()")
        text, _, bad = self.show(piece="post")
        self.assertTrue(bad)
        self.assertIn("res://lib.gd:12", text)

    def test_finds_flicker(self):
        self.write(TWIN)
        self.assertIn("two faces flicker", self.show(piece="post")[0])

    def test_finds_inside_out(self):
        self.write(INSIDE_OUT)
        self.assertIn("look inwards", self.show(piece="post")[0])

    def test_finds_floating(self):
        self.write("o.position.y += .2")
        self.assertIn("stand on the ground", self.show(piece="post")[0])

    def test_unknown_piece_lists_the_real_ones(self):
        text, _, bad = self.show(piece="nothing")
        self.assertTrue(bad)
        self.assertIn("post (a)", text)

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

    def test_brief(self):
        lib = LIB.replace('"tris": 100,', '"tris": 100, "size": [0.3, 1.2, 0.3], "parts": ["lid"], "must": ["Is it a post?"],')
        self.write(lib=lib)
        text, _, _ = self.show(piece="post")
        self.assertIn("tall 1.000 m, wanted 1.200", text)
        self.assertIn("the part 'lid' is in the brief", text)
        self.assertIn("1. Is it a post?", text)

    def test_views(self):
        for a in ({"mode": "wire"}, {"mode": "clay"}, {"focus": [0, .5, .15, .1]}, {"times": [0, .1]}, {"view": "top"}, {"view": "parts"}, {"view": "read"}):
            with self.subTest(a):
                text, pic, bad = self.show(piece="post", **a)
                self.assertTrue(pic and not bad, text)


if __name__ == "__main__":
    unittest.main()
