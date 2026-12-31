extends RefCounted
## A small robot with a skeleton, to see how joints are made with rigid parts: res://voxel_forge/rig.gd
## The four ways to hide a joint: a disc (elbow, knee), one part inside the other (shoulder, hip), a cuff (wrist, ankle) and a post (neck)
const Rig := preload("res://voxel_forge/rig.gd")
const LIST := {"robot": {"states": ["parts", "game"], "tris": 1500, "floor": true, "size": [0, .90, 0], "parts": ["head", "body", "arm", "forearm", "hand", "thigh", "shin", "foot"],
	"must": ["Does it look at you, with two eyes?", "Can you tell where the elbows and the knees bend?"]}}
const SHELL := Color(.86, .52, .16)
const STEEL := Color(.30, .33, .37)
const DARK := Color(.10, .11, .13)
const LIGHT := Color(.55, .95, 1.0)
## Joints in metres, with the robot standing. Only the left side is written: the right one is its mirror
const SPINE := {"Hips": ["", Vector3(0, .34, 0)], "Spine": ["Hips", Vector3(0, .38, 0)], "Head": ["Spine", Vector3(0, .61, 0)]}
const SIDE := {"UpperArm": ["Spine", Vector3(.150, .545, 0)], "LowerArm": ["UpperArm", Vector3(.185, .415, 0)], "Hand": ["LowerArm", Vector3(.185, .305, 0)],
	"UpperLeg": ["Hips", Vector3(.068, .335, 0)], "LowerLeg": ["UpperLeg", Vector3(.068, .200, 0)], "Foot": ["LowerLeg", Vector3(.068, .075, 0)]}

static func make(_k: String, state: String) -> Node3D:
	var bones := SPINE.duplicate()
	for side: String in ["Left", "Right"]: for b: String in SIDE:
		var up: String = SIDE[b][0]
		bones[side + b] = [up if SPINE.has(up) else side + up, SIDE[b][1] * Vector3(1 if side == "Left" else -1, 1, 1)]
	var r := Rig.new(bones)
	var t := _new()
	_box(t, Vector3(-.115, .635, -.10), Vector3(.115, .87, .10), SHELL)
	_box(t, Vector3(-.095, .675, .08), Vector3(.095, .80, .108), DARK)
	for e: float in [-1, 1]:
		_box(t, Vector3(.045 * e - .02, .715, .09), Vector3(.045 * e + .02, .765, .114), LIGHT)
		_box(t, Vector3(.105 * e, .70, -.035), Vector3(.135 * e, .77, .035), STEEL)
	_box(t, Vector3(-.012, .86, -.012), Vector3(.012, .90, .012), STEEL)
	r.add("Head", t.commit(), "head")
	t = _new()
	_box(t, Vector3(-.115, .36, -.085), Vector3(.115, .60, .085), SHELL)
	_box(t, Vector3(-.055, .43, .07), Vector3(.055, .53, .095), STEEL)
	_box(t, Vector3(-.045, .57, -.045), Vector3(.045, .66, .045), DARK)      # neck: a post that goes into the head
	r.add("Spine", t.commit(), "body")
	t = _new()
	_box(t, Vector3(-.105, .295, -.072), Vector3(.105, .375, .072), STEEL)
	r.add("Hips", t.commit(), "hips")
	for side: String in ["Left", "Right"]:
		var e := 1.0 if side == "Left" else -1.0
		t = _new()      # upper arm: it goes into the body, and ends in the narrow disc
		_box(t, Vector3(.095 * e, .500, -.030), Vector3(.216 * e, .580, .030), STEEL)
		_box(t, Vector3(.158 * e, .415, -.026), Vector3(.212 * e, .52, .026), STEEL)
		_disc(t, Vector3(.185 * e, .415, 0), .022, .040, STEEL)
		r.add(side + "UpperArm", t.commit(), "arm." + side)
		t = _new()      # forearm: starts in the wide disc and ends in a cuff
		_disc(t, Vector3(.185 * e, .415, 0), .036, .044, DARK)
		_box(t, Vector3(.150 * e, .295, -.036), Vector3(.220 * e, .398, .036), SHELL)
		r.add(side + "LowerArm", t.commit(), "forearm." + side)
		t = _new()
		_box(t, Vector3(.163 * e, .225, -.024), Vector3(.207 * e, .325, .024), DARK)
		_box(t, Vector3(.158 * e, .235, .018), Vector3(.180 * e, .280, .046), DARK)
		r.add(side + "Hand", t.commit(), "hand." + side)
		t = _new()
		_box(t, Vector3(.042 * e, .200, -.028), Vector3(.094 * e, .350, .028), STEEL)
		_disc(t, Vector3(.068 * e, .200, 0), .022, .040, STEEL)
		r.add(side + "UpperLeg", t.commit(), "thigh." + side)
		t = _new()
		_disc(t, Vector3(.068 * e, .200, 0), .036, .046, DARK)
		_box(t, Vector3(.045 * e, .060, -.026), Vector3(.091 * e, .195, .026), STEEL)
		r.add(side + "LowerLeg", t.commit(), "shin." + side)
		t = _new()
		_box(t, Vector3(.026 * e, 0, -.065), Vector3(.110 * e, .062, .095), SHELL)
		_box(t, Vector3(.033 * e, .055, -.045), Vector3(.103 * e, .120, .042), SHELL)
		r.add(side + "Foot", t.commit(), "foot." + side)
	r.speed = .45
	var k := StandardMaterial3D.new()
	k.vertex_color_use_as_albedo = true
	k.roughness = .6
	return r.build(k, state == "game")

static func _new() -> SurfaceTool:
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	return t
static func _box(t: SurfaceTool, a: Vector3, b: Vector3, c: Color) -> void:
	var lo := a.min(b)
	var hi := a.max(b)
	_prism(t, [Vector3(lo.x, lo.y, lo.z), Vector3(lo.x, hi.y, lo.z), Vector3(lo.x, hi.y, hi.z), Vector3(lo.x, lo.y, hi.z)], hi.x - lo.x, c)
## A disc that turns around x: half is half of its width
static func _disc(t: SurfaceTool, at: Vector3, half: float, r: float, c: Color) -> void:
	_prism(t, Rig.disc(at.z, at.y, r, 10).map(func(q: Array) -> Vector3: return Vector3(at.x - half, q[1], q[0])), half * 2.0, c)
## An outline seen from the side, with width along x
static func _prism(t: SurfaceTool, line: Array, wide: float, c: Color) -> void:
	var n := line.size()
	var w := Vector3(wide, 0, 0)
	var mid := w * .5
	for q: Vector3 in line: mid += q / n
	var faces := []
	for i in range(1, n - 1): faces.append_array([[line[0], line[i], line[i + 1]], [line[0] + w, line[i] + w, line[i + 1] + w]])
	for i in n:
		var a: Vector3 = line[i]
		var b: Vector3 = line[(i + 1) % n]
		faces.append_array([[a, b, b + w], [a, b + w, a + w]])
	for f: Array in faces:
		var no: Vector3 = (f[2] - f[0]).cross(f[1] - f[0]).normalized()
		var out := no.dot(f[0] - mid) > 0.0
		for i: int in ([0, 1, 2] if out else [0, 2, 1]):
			t.set_normal(no if out else -no)
			t.set_color(c.srgb_to_linear())
			t.add_vertex(f[i])
