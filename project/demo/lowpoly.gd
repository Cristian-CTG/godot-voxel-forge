extends RefCounted
## Another style with the same studio: low poly, smooth colour per face, no voxels and none of the kit.
## It shows that a library is only LIST and make(): what goes inside is up to you.
const LIST := {
	"pine": {"states": ["green", "snow"], "tris": 400, "floor": true},
	"rock": {"states": ["grey"], "tris": 200},
	"cabin": {"states": ["day"], "tris": 300, "floor": true}}

static func make(k: String, state: String) -> Node3D:
	var n := Node3D.new()
	n.name = k
	match k:
		"pine":
			_ring(n, Color(.20, .10, .05), [[0.0, .16], [.75, .11]], 7)
			for i in 4:
				var y := .55 + i * .62
				var r := .95 - i * .20
				_ring(n, Color(.05, .20, .10).lightened(i * .05), [[y, r], [y + .10, r * .96], [y + .95, .03]], 9, i * .5)
				if state == "snow": _ring(n, Color(.78, .84, .90), [[y + .50, r * .58], [y + .97, .035]], 9, i * .5)
		"rock":
			var m := IcosphereRock.build(.55, 5)
			_add(n, m, Color(.26, .27, .29))
		"cabin":
			_box(n, Vector3(0, .15, 0), Vector3(3.4, .30, 2.8), Color(.22, .22, .23))
			_box(n, Vector3(0, 1.28, 0), Vector3(3.0, 1.98, 2.4), Color(.34, .17, .08))
			_roof(n, Vector3(0, 2.25, 0), Vector3(3.7, 1.25, 3.0), Color(.30, .06, .04))
			_box(n, Vector3(-.65, 1.05, 1.21), Vector3(.75, 1.52, .10), Color(.13, .07, .04))
			_box(n, Vector3(.70, 1.45, 1.21), Vector3(.80, .70, .10), Color(.85, .62, .25), 1.2)
			_box(n, Vector3(.95, 3.0, -.5), Vector3(.42, 1.3, .42), Color(.30, .13, .09))
	return n

## Rings joined from bottom to top, [height, radius] each, with one flat colour per face
static func _ring(n: Node3D, c: Color, rings: Array, sides: int, turn := 0.0) -> void:
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	t.set_smooth_group(-1)      # flat faces
	var at := func(i: int, k: int) -> Vector3:
		var a := turn + k * TAU / sides
		return Vector3(cos(a) * rings[i][1], rings[i][0], sin(a) * rings[i][1])
	for k in sides:
		for i in rings.size() - 1: for p: Array in [[i, k], [i + 1, k + 1], [i + 1, k], [i, k], [i, k + 1], [i + 1, k + 1]]: t.add_vertex(at.call(p[0], p[1]))
		for q: Array in [[0, k + 1, k], [rings.size() - 1, k, k + 1]]:
			t.add_vertex(Vector3(0, rings[q[0]][0], 0))
			t.add_vertex(at.call(q[0], q[1]))
			t.add_vertex(at.call(q[0], q[2]))
	t.generate_normals()
	_add(n, t.commit(), c)
static func _roof(n: Node3D, at: Vector3, size: Vector3, c: Color) -> void:
	var m := PrismMesh.new()
	m.size = Vector3(size.z, size.y, size.x)
	_add(n, m, c, Transform3D(Basis(Vector3.UP, PI / 2), at + Vector3(0, size.y * .5, 0)))
static func _box(n: Node3D, at: Vector3, size: Vector3, c: Color, glow := 0.0) -> void:
	var m := BoxMesh.new()
	m.size = size
	_add(n, m, c, Transform3D(Basis(), at), glow)
static func _add(n: Node3D, m: Mesh, c: Color, at := Transform3D(), glow := 0.0) -> void:
	var k := StandardMaterial3D.new()
	k.albedo_color = c.linear_to_srgb()      # the colours of this file are in linear light; those that trace gives go without this
	k.roughness = .9
	k.emission_enabled = glow > 0.0
	k.emission = k.albedo_color
	k.emission_energy_multiplier = glow
	var o := MeshInstance3D.new()
	o.mesh = m
	o.material_override = k
	o.transform = at
	n.add_child(o)

class IcosphereRock:
	## A sphere with few faces and every corner pushed by its own amount, always the same
	static func build(r: float, luck: int) -> Mesh:
		var s := SphereMesh.new()
		s.radius = r
		s.height = r * 1.5
		s.radial_segments = 8
		s.rings = 4
		var t := SurfaceTool.new()
		t.begin(Mesh.PRIMITIVE_TRIANGLES)
		t.set_smooth_group(-1)
		for v in s.get_faces():
			var h := hash([v.snappedf(.01), luck])
			t.add_vertex(v * Vector3(1.25, 1, 1) * (.86 + (h % 100) * .0032))
		t.generate_normals()
		return t.commit()
