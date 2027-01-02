extends RefCounted
## A character of rigid parts on a standard skeleton: cubes and boxes never stretch, and it takes humanoid animations.
##     var r := Rig.new({"Hips": ["", Vector3(0, .5, 0)], "Spine": ["Hips", Vector3(0, .6, 0)], ...})      # bone: [parent, joint in metres, in the body as built]
##     r.add("LeftLowerArm", mesh, "forearm")      # the part, drawn where it goes with the character standing
##     var body := r.build(material)               # Node3D with Skeleton3D and AnimationPlayer: the movements of `moves`
## Use the names of SkeletonProfileHumanoid (Hips, Spine, Chest, Neck, Head, LeftUpperArm, LeftLowerArm, LeftHand, LeftUpperLeg, LeftLowerLeg, LeftFoot...).
## The left of the character is +x and it faces +z. Joints bend around x: negative brings an arm or a thigh forward, positive folds a knee.
var bones: Dictionary
var parts: Array = []
func _init(b: Dictionary) -> void: bones = b
func add(bone: String, mesh: Mesh, name := "") -> void:
	assert(bones.has(bone), "No such bone: " + bone)
	parts.append([bone, mesh, name if name else bone])

## Eyes, brows and mouth, drawn on the head as one mesh of their own. `shapes`: {"blink": mesh, "smile": mesh...}: the same drawing with its points
## in another place, so build them all with the same function and only other numbers. `closed` and `during`: see face.gd
func face(bone: String, mesh: Mesh, shapes: Dictionary, closed := {}, during := {}) -> void:
	for k: String in shapes: assert(shapes[k].surface_get_array_len(0) == mesh.surface_get_array_len(0), "The expression '%s' has other points than the face" % k)
	_look = [bone, mesh, shapes, closed, during]
var _look := []

## Side view of a limb end that turns without opening: a disc around the joint. Both halves of an elbow or a knee end in one, with the same
## radius and one a little narrower. [[z, y], ...] around (z, y); sides: 8 for boxes, more for smooth shapes
static func disc(z: float, y: float, r: float, sides := 8) -> Array:
	var out := []
	for i in sides: out.append([z + cos(TAU * (i + .5) / sides) * r / cos(PI / sides), y + sin(TAU * (i + .5) / sides) * r / cos(PI / sides)])
	return out

## How it stands: {"LeftUpperArm": Vector3(0, 0, .37)}. Build each limb straight down on its grid and open it here: arms away from the body, fingers half closed.
## Every movement starts from it. Not for the legs, which are calculated
var stand := {}
## What turns only in part with another bone: {"LeftKneePad": ["LeftLowerLeg", .5]}, both children of the same one
var follow := {}
func _stood(b: String) -> Quaternion: return Quaternion.from_euler(stand.get(b, Vector3.ZERO))
## Where a bone is when it stands, and where it was drawn
func _standing(b: String) -> Transform3D:
	var up: String = bones[b][0]
	return (_standing(up) if up else Transform3D()) * Transform3D(Basis(_stood(b)), bones[b][1] - (bones[up][1] if up else Vector3.ZERO))

static var apart := false      # the exporter puts it: every state comes with its parts loose, also the joined ones
## joined: one single mesh, for the game. Loose parts keep their names, to be checked one by one
func build(look: Material, joined := false) -> Node3D:
	joined = joined and not apart
	var body := Node3D.new()
	var sk := Skeleton3D.new()
	sk.name = "Skeleton3D"
	body.add_child(sk)
	var at := {}
	for b: String in bones:
		var i := sk.add_bone(b)
		at[b] = i
		var up: String = bones[b][0]
		if up: sk.set_bone_parent(i, at[up])      # parents go first in the list
		assert(not ("Leg" in b or "Foot" in b) or not stand.has(b), "stand is not for the legs: " + b)
		sk.set_bone_rest(i, Transform3D(Basis(_stood(b)), bones[b][1] - (bones[up][1] if up else Vector3.ZERO)))
	sk.reset_bone_poses()
	sk.set_meta("follow", follow)
	var skin := sk.create_skin_from_rest_transforms()
	var all := SurfaceTool.new()
	for p: Array in parts:
		var t := SurfaceTool.new()
		t.begin(Mesh.PRIMITIVE_TRIANGLES)
		for s in (p[1] as Mesh).get_surface_count(): t.append_from(p[1], s, _standing(p[0]) * Transform3D(Basis(), -bones[p[0]][1]) if stand else Transform3D())
		var ar := t.commit_to_arrays()
		var n: int = ar[Mesh.ARRAY_VERTEX].size()
		var who := PackedInt32Array()
		var much := PackedFloat32Array()
		who.resize(n * 4)
		much.resize(n * 4)
		for i in n:
			who[i * 4] = at[p[0]]      # each corner follows a single bone, whole
			much[i * 4] = 1.0
		ar[Mesh.ARRAY_BONES] = who
		ar[Mesh.ARRAY_WEIGHTS] = much
		var m := ArrayMesh.new()
		m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, ar)
		if joined: all.append_from(m, 0, Transform3D())
		else: _wear(sk, m, skin, look, p[2])
	if joined: _wear(sk, all.commit(), skin, look, "body")
	if _look:
		var m := ArrayMesh.new()
		m.blend_shape_mode = Mesh.BLEND_SHAPE_MODE_NORMALIZED
		var others: Array[Array] = []
		for k: String in _look[2]:
			m.add_blend_shape(k)
			var o: Array = _look[2][k].surface_get_arrays(0)
			var only := []
			only.resize(Mesh.ARRAY_MAX)
			only[Mesh.ARRAY_VERTEX] = o[Mesh.ARRAY_VERTEX]
			only[Mesh.ARRAY_NORMAL] = o[Mesh.ARRAY_NORMAL]
			others.append(only)
		var ar: Array = _look[1].surface_get_arrays(0)
		var n: int = ar[Mesh.ARRAY_VERTEX].size()
		var who := PackedInt32Array()
		var much := PackedFloat32Array()
		who.resize(n * 4)
		much.resize(n * 4)
		for i in n:
			who[i * 4] = at[_look[0]]
			much[i * 4] = 1.0
		ar[Mesh.ARRAY_BONES] = who
		ar[Mesh.ARRAY_WEIGHTS] = much
		m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, ar, others)
		_wear(sk, m, skin, look, "features")
		var f: Node = load("res://voxel_forge/face.gd").new()      # only who has a face needs that file
		f.name = "Face"
		f.mesh = sk.get_node("features")
		f.closed = _look[3]
		f.during = _look[4]
		body.add_child(f)
	var play := AnimationPlayer.new()
	play.name = "AnimationPlayer"
	body.add_child(play)
	var lib := AnimationLibrary.new()
	for k: String in clips(): lib.add_animation(k, clip(k))
	play.add_animation_library("", lib)
	return body
static func _wear(sk: Skeleton3D, m: Mesh, skin: Skin, look: Material, name: String) -> void:
	var o := MeshInstance3D.new()
	o.name = name
	o.mesh = m
	o.skin = skin
	o.material_override = look
	sk.add_child(o)
	o.skeleton = NodePath("..")

# --- movements ----------------------------------------------------------------------------------------------------------
const CLIPS := {"idle": 3.2, "walk": 0.0, "run": 0.0, "wave": 1.6, "crouch": 2.4, "jump": 0.0, "punch": .60, "hurt": .60}      # seconds. 0: it is calculated
const ONCE := ["jump", "punch", "hurt"]      # the others repeat
const STEPS := 24
func _steps(name: String) -> int: return 30 if name.get_slice("_", 0) in ONCE else STEPS      # in actions the exact instant of the blow must be there
var moves := ["idle", "walk", "wave", "crouch"]      # which ones this character gets. A mood goes after the name: "walk_tired", "idle_firm"
var speed := .75      # metres per second of walk, for whoever moves the node: at another one the feet slide. pace() gives that of each movement
var hop := .30        # metres that "jump" goes up. 0 if the game moves the node
## What hangs: {"Hair": [Vector3(0, -.3, 0), 2.2, .35, .5]}: from its joint to its tip, in metres; swings per second; damping (1: does not swing back);
## and how far it may turn. It is calculated from the movement of the body, and comes late like a real one
var loose := {}
## The same walk with other numbers is another person. All are times the plain one, except lean and head (turns: + forward, down), low (bent legs) and elbow
const PLAIN := {"pace": 1.0, "step": 1.0, "bounce": 1.0, "sway": 1.0, "lift": 1.0, "arms": 1.0, "twist": 1.0, "lean": 0.0, "head": 0.0, "low": 0.0, "elbow": 0.0}
var moods := {
	"firm": {"pace": 1.15, "step": 1.12, "bounce": .8, "sway": .6, "arms": 1.05, "twist": 1.25, "lean": -.05, "head": -.02, "elbow": .12},
	"happy": {"pace": 1.15, "step": .95, "bounce": 2.0, "lift": 1.6, "arms": 1.5, "sway": 1.3, "lean": -.05, "head": -.07, "elbow": .25},
	"tired": {"pace": .38, "step": .72, "bounce": .8, "lift": .45, "arms": .45, "sway": 1.8, "twist": .6, "lean": .20, "head": .22, "low": .02},
	"sneak": {"pace": .55, "step": .9, "bounce": .35, "lift": 1.5, "arms": .35, "twist": .5, "lean": .30, "head": -.26, "low": .11, "elbow": .9},
	"heavy": {"pace": .65, "step": .95, "bounce": 1.7, "sway": 3.2, "arms": .8, "twist": 1.5, "lean": .07, "head": .02, "low": .03}}
func _mood(name: String) -> Dictionary: return PLAIN.merged(moods.get(name.get_slice("_", 1) if "_" in name else "", {}), true)
## Metres per second of a movement: the node must go at this one
func pace(name: String) -> float:
	return speed * _mood(name).pace * {"walk": 1.0, "run": 2.7}.get(name.get_slice("_", 0), 0.0)
## Half a step, in metres: what these legs reach without stretching
func stride() -> float:
	var a := _leg("Left")
	return (a[3] + a[4]) * .27 if a else .1
func clips() -> Array: return moves
func _long(name: String) -> float:
	var k := name.get_slice("_", 0)
	if k == "walk": return stride() * _mood(name).step * 4.0 / pace(name)
	if k == "run": return (RUN_AHEAD + RUN_BEHIND) * stride() / .27 * _mood(name).step / RUN_FLOOR / pace(name)
	if k == "jump": return JUMP[0] + JUMP[1] + 2.0 * sqrt(2.0 * hop / 9.8) if hop > 0.0 else JUMP[0] + JUMP[1] + .4
	return CLIPS[k]
func clip(name: String) -> Animation:
	var k := name.get_slice("_", 0)
	var a := Animation.new()
	a.length = _long(name)
	var n := _steps(name)
	a.loop_mode = Animation.LOOP_NONE if k in ONCE else Animation.LOOP_LINEAR
	a.set_meta("speed", pace(name))
	var all := []
	for i in n + 1: all.append(pose(name, i / float(n)))
	for q: Dictionary in all:
		for b: String in follow: if q.has(follow[b][0]):
			var e: Variant = q[follow[b][0]]
			q[b] = Quaternion.IDENTITY.slerp(e if e is Quaternion else Quaternion.from_euler(e), follow[b][1])
		for b: String in stand:
			var e: Variant = q.get(b, Vector3.ZERO)
			q[b] = _stood(b) * (e if e is Quaternion else Quaternion.from_euler(e))
	if loose: _swing(all, a.length, pace(name), not k in ONCE)
	var track := {}
	for i in n + 1:
		var q: Dictionary = all[i]
		for b: String in q:
			if not bones.has(b): continue
			if not track.has(b):
				track[b] = a.add_track(Animation.TYPE_ROTATION_3D)
				a.track_set_path(track[b], "Skeleton3D:" + b)
			a.rotation_track_insert_key(track[b], a.length * i / n, q[b] if q[b] is Quaternion else Quaternion.from_euler(q[b]))
		if not track.has("_"):
			track["_"] = a.add_track(Animation.TYPE_POSITION_3D)
			a.track_set_path(track["_"], "Skeleton3D:Hips")
		a.position_track_insert_key(track["_"], a.length * i / n, bones.Hips[1] + q.get("_", Vector3.ZERO))
	# moments for sounds, dust and blows: they travel with the clip, so changing its speed does not leave them behind
	var when := {"walk": {"step_left": 0.0, "step_right": .5}, "run": {"step_left": 0.0, "step_right": .5}, "punch": {"hit": PUNCH_HIT}, "jump": {"off": JUMP[0] / a.length, "land": 1.0 - JUMP[1] / a.length}}
	for m: String in when.get(k, {}): a.add_marker(m, when[k][m] * a.length)
	return a
## Hangs the loose bones from the movement already made: a weight on a spring that runs after its place. In a loop it goes round until it repeats
func _swing(all: Array, long: float, ahead: float, again: bool) -> void:
	var n := all.size() - 1
	var rounds := 5 if again else 1
	var dt := long / n / 8.0
	for b: String in loose:
		var tip: Vector3 = loose[b][0]
		var w: float = TAU * loose[b][1]
		var at := all.map(func(q: Dictionary) -> Transform3D: return _place(b, q))
		var p: Vector3 = at[0] * tip
		var v := Vector3.ZERO
		if again: p.z -= 2.0 * loose[b][2] / w * ahead
		for r in rounds: for i in n + 1:
			if i or r == 0:
				if i: for s in 8:
					var goal: Vector3 = (at[i - 1] as Transform3D).interpolate_with(at[i], (s + 1) / 8.0) * tip
					v += ((goal - p) * w * w - (v + Vector3(0, 0, ahead)) * 2.0 * loose[b][2] * w) * dt      # the air brakes it: walking leaves it behind
					p += v * dt
			if r < rounds - 1: continue
			var to: Vector3 = (at[i] as Transform3D).affine_inverse() * p
			var turn := Quaternion(tip.normalized(), to.normalized())
			var much := turn.get_angle()
			turn = Quaternion(turn.get_axis().normalized(), loose[b][3] * tanh(much / loose[b][3])) if much > .002 else Quaternion.IDENTITY      # soft limit
			all[i][b] = turn
	if again: for b: String in loose: all[n][b] = all[0][b]
## Where a joint is in that pose, without its own turn
func _place(b: String, q: Dictionary) -> Transform3D:
	var up: String = bones[b][0]
	if not up: return Transform3D(Basis(), bones[b][1] + q.get("_", Vector3.ZERO))
	var t := _place(up, q)
	var e: Variant = q.get(up, Vector3.ZERO)
	return t * Transform3D(Basis(e) if e is Quaternion else Basis.from_euler(e), bones[b][1] - bones[up][1])
## Turns of each bone at that moment, 0..1, and "_": how much the hips move
func pose(name: String, t: float) -> Dictionary:
	var w := t * TAU
	var q := {}
	var feet := {"Left": Vector3.ZERO, "Right": Vector3.ZERO}      # y: up, z: ahead, x: how much the toe points down
	var tall := 0.0
	var leg := _leg("Left")
	if leg: tall = leg[3] + leg[4]
	var m := _mood(name)
	match name.get_slice("_", 0):
		"idle":
			q["_"] = Vector3(0, -tall * (.012 + .008 * sin(w)), 0)
			q["_"].y -= tall * m.low
			q.Spine = Vector3(.018 * sin(w) + m.lean, 0, .010 * sin(w))
			q.Head = Vector3(-.02 * sin(w - .5) - m.lean * .6 + m.head, .10 * sin(w), 0)
			for s: float in [1, -1]:
				q[_side(s) + "UpperArm"] = Vector3(-.03 + .02 * sin(w - .4), 0, s * (.02 + .02 * sin(w)))
				q[_side(s) + "LowerArm"] = Vector3(-.10 - .03 * sin(w - .7) - m.elbow, 0, 0)
		"walk":
			var reach: float = stride() * m.step
			# lowest just after the heel lands, when the knee gives, and highest after the legs cross: 1/8 later than contact and crossing. That is the weight
			var low: float = .055 + .022 * m.bounce + m.low
			q["_"] = Vector3(tall * .02 * m.sway * sin(w), -tall * (low - .022 * m.bounce * (1.0 - cos((t - .09) * TAU * 2.0))), 0)
			for s: float in [1, -1]:
				var p := fposmod(t + (0.0 if s > 0 else .5), 1.0)
				if p < .5: feet[_side(s)] = Vector3(-.30 * maxf(0.0, 1.0 - p / .07) * minf(1.0, m.lift), 0, reach * (1.0 - p * 4.0))      # lands on the heel, and goes back at an even pace
				else:
					var u := (p - .5) * 2.0
					feet[_side(s)] = Vector3(.55 * sin(PI * minf(1.0, u * 1.6)) * (1.0 - u) - .30 * minf(1.0, m.lift) * smoothstep(.6, 1.0, u), tall * .17 * m.lift * sin(PI * u), reach * -cos(PI * u))
				var swing := -cos(TAU * (p - .035))      # each arm against its leg, a little late; and the forearm later still
				var late := -cos(TAU * (p - .10))
				q[_side(s) + "UpperArm"] = Vector3(-.42 * swing * m.arms - m.lean * .5, 0, s * .04 * (1.0 + m.sway * .3))
				q[_side(s) + "LowerArm"] = Vector3(-.30 - m.elbow - .22 * late * m.arms, 0, 0)
			q.Hips = Vector3(0, -.08 * m.twist * cos(w), -.025 * m.sway * sin(w))
			q.Spine = Vector3(.05 + m.lean + .02 * m.bounce * cos((t - .12) * TAU * 2.0), .16 * m.twist * cos(w - .15), .005 * m.sway * sin(w))
			q.Head = Vector3(-.03 - m.lean * .6 + m.head - .015 * m.bounce * cos((t - .16) * TAU * 2.0), -.08 * m.twist * cos(w - .15), .02 * m.sway * sin(w))
		"run": _run(t, tall, m, q, feet)
		"jump": _jump(t, tall, q, feet)
		"punch": _keys(PUNCH, t * CLIPS.punch, tall, q, feet, true)
		"hurt": _keys(HURT, t * CLIPS.hurt, tall, q, feet)
		"wave":
			q["_"] = Vector3(-tall * .03, -tall * .015, 0)
			q.RightUpperArm = Vector3(-1.45, 0, -.62)
			q.RightLowerArm = Vector3(-1.35, 0, .0)
			q.RightHand = Vector3(0, 0, .38 * sin(w * 2.0))
			q.RightUpperArm.z += .16 * sin(w * 2.0 - .5)
			q.LeftLowerArm = Vector3(-.12, 0, 0)
			q.Spine = Vector3(0, 0, .05 + .015 * sin(w * 2.0))
			q.Head = Vector3(0, -.10, .09)
		"crouch":
			var d := .5 - .5 * cos(w)
			q["_"] = Vector3(0, -tall * .30 * d, -tall * .07 * d)
			q.Spine = Vector3(.30 * d, 0, 0)
			q.Head = Vector3(-.24 * d, 0, 0)
			for s: float in [1, -1]:
				q[_side(s) + "UpperArm"] = Vector3(-.75 * d, 0, s * .05)
				q[_side(s) + "LowerArm"] = Vector3(-.12 - .75 * d, 0, 0)
	for side: String in feet: _step(side, feet[side], q)
	return q
# --- actions: poses with their time --------------------------------------------------------------------------------------
## An action is four or five poses and the time between them, not a wave: prepare (short, or the player feels a delay), strike (the fastest, and stops dead),
## hold a moment, and come back slowly. Each row: [second, way of arriving, {bone: turns}]. "_": hips, in lengths of leg. "L", "R": feet [toe, up, ahead], the same.
## Ways: "ease" slows at both ends, "hit" speeds up until the end, "out" starts fast and settles
const PUNCH_HIT := .16 / .60      # the fist arrives a little after the hips: this is the instant of the blow
const PUNCH := [
	[0.0, "ease", {}],
	[.08, "out", {"_": Vector3(0, -.06, -.05), "L": Vector3(0, 0, .12), "R": Vector3(0, 0, -.10), "Hips": Vector3(0, -.30, 0), "Spine": Vector3(-.03, -.45, 0), "Head": Vector3(.05, .65, 0), "RightUpperArm": Vector3(.55, 0, -.30), "RightLowerArm": Vector3(-1.75, 0, 0), "LeftUpperArm": Vector3(-.95, 0, .15), "LeftLowerArm": Vector3(-1.45, 0, 0)}],
	[.14, "hit", {"_": Vector3(0, -.09, .13), "L": Vector3(0, 0, .24), "R": Vector3(.45, .05, -.16), "Hips": Vector3(0, .35, 0), "Spine": Vector3(.14, .55, 0), "Head": Vector3(-.10, -.80, 0), "RightUpperArm": Vector3(-1.52, .25, 0), "RightLowerArm": Vector3(-.06, 0, 0), "LeftUpperArm": Vector3(.25, 0, .25), "LeftLowerArm": Vector3(-1.65, 0, 0)}],
	[.24, "out", {"_": Vector3(0, -.10, .15), "L": Vector3(0, 0, .24), "R": Vector3(.50, .06, -.16), "Hips": Vector3(0, .42, 0), "Spine": Vector3(.18, .65, 0), "Head": Vector3(-.12, -.92, 0), "RightUpperArm": Vector3(-1.45, .30, 0), "RightLowerArm": Vector3(-.16, 0, 0), "LeftUpperArm": Vector3(.35, 0, .28), "LeftLowerArm": Vector3(-1.60, 0, 0)}],
	[.60, "ease", {}]]
const HURT := [
	[0.0, "ease", {}],
	[.06, "out", {"_": Vector3(0, -.05, -.12), "L": Vector3(-.20, .03, .04), "R": Vector3(0, 0, -.20), "Spine": Vector3(-.38, .20, .06), "Head": Vector3(.42, 0, .10), "RightUpperArm": Vector3(-.85, 0, -.45), "LeftUpperArm": Vector3(-.65, 0, .55), "RightLowerArm": Vector3(-.55, 0, 0), "LeftLowerArm": Vector3(-.75, 0, 0)}],
	[.22, "ease", {"_": Vector3(0, -.11, -.10), "L": Vector3(0, 0, 0), "R": Vector3(0, 0, -.20), "Spine": Vector3(.24, .10, .03), "Head": Vector3(.16, 0, .04), "RightUpperArm": Vector3(-.25, 0, -.16), "LeftUpperArm": Vector3(-.20, 0, .20), "RightLowerArm": Vector3(-.65, 0, 0), "LeftLowerArm": Vector3(-.65, 0, 0)}],
	[.60, "ease", {}]]
## Hips go first, and what hangs from them comes behind: seconds that each one is late. Not the head of who strikes: the eyes never leave the target
const LATE := {"Spine": .010, "Head": .035, "UpperArm": .010, "LowerArm": .020, "Hand": .04}
static func _at(rows: Array, s: float, what: String) -> Vector3:
	var i := 0
	while i < rows.size() - 2 and s >= rows[i + 1][0]: i += 1
	var u := clampf((s - rows[i][0]) / (rows[i + 1][0] - rows[i][0]), 0.0, 1.0)
	var k: float = {"ease": smoothstep(0.0, 1.0, u), "hit": u * u, "out": 1.0 - pow(1.0 - u, 3.0)}[rows[i + 1][1]]
	return (rows[i][2].get(what, Vector3.ZERO) as Vector3).lerp(rows[i + 1][2].get(what, Vector3.ZERO), k)
func _keys(rows: Array, s: float, tall: float, q: Dictionary, feet: Dictionary, looks := false) -> void:
	q["_"] = _at(rows, s, "_") * tall
	feet.Left = _at(rows, s, "L") * Vector3(1, tall, tall)
	feet.Right = _at(rows, s, "R") * Vector3(1, tall, tall)
	var all := {}
	for r: Array in rows: all.merge(r[2])
	for b: String in all: if bones.has(b): q[b] = _at(rows, s - (0.0 if looks and b == "Head" else LATE.get(b.trim_prefix("Left").trim_prefix("Right"), 0.0)) * (1.0 - smoothstep(.8, 1.0, s / (rows[-1][0] as float))), b)
# --- run: not a fast walk ------------------------------------------------------------------------------------------------
const RUN_FLOOR := .28      # part of the turn that each foot is on the ground: less than half, so there is a moment in the air
const RUN_AHEAD := .22      # in lengths of leg: it lands almost under the body, and pushes far behind
const RUN_BEHIND := .48
## The leg in the air: [moment 0..1, thigh forward, knee, tilt of the foot], in degrees. Heel to the back, knee up in front, and then it opens to land
const RUN_AIR := [[.26, -8.0, 88.0, 92.0], [.46, 32.0, 112.0, 74.0], [.66, 64.0, 84.0, 20.0], [.85, 46.0, 34.0, -10.0]]
func _run(t: float, tall: float, m: Dictionary, q: Dictionary, feet: Dictionary) -> void:
	var leg := _leg("Left")
	var up: float = .038 * m.bounce      # thrown in the air like a ball; on the ground the knee gives, and both curves join without a jerk
	var down := up * 4.0 * RUN_FLOOR / (PI * (.5 - RUN_FLOOR))
	var body := func(at: float) -> float:
		var f := fposmod(at, .5)
		return -.040 - m.low - down * sin(PI * f / RUN_FLOOR) if f < RUN_FLOOR else -.040 - m.low + up * 4.0 * (f - RUN_FLOOR) * (.5 - f) / pow(.5 - RUN_FLOOR, 2.0)
	q["_"] = Vector3(tall * .010 * m.sway * sin(t * TAU), tall * body.call(t), 0)
	var squeeze := -sin((fposmod(t, .5) - RUN_FLOOR * .5) * TAU * 2.0 + PI * .5)      # -1 on the ground, 1 in the air
	for s: float in [1, -1]:
		var side := _side(s)
		var p := fposmod(t + (0.0 if s > 0 else .5), 1.0)
		var tall0: float = (_leg(side)[0] as Vector3).y - (_leg(side)[2] as Vector3).y if leg else tall
		var ahead: float = RUN_AHEAD * m.step * tall
		var behind: float = RUN_BEHIND * m.step * tall
		if p < RUN_FLOOR:
			var f := p / RUN_FLOOR
			feet[side] = Vector3(.85 * smoothstep(.40, 1.0, f), 0, lerpf(ahead, -behind, f))      # the heel leaves the ground long before the toe: that is the push
		elif leg:
			# in the air it is easier from the hip: [angle, distance] of the ankle, and a curve through them that leaves and lands at the speed of the ground
			var polar := func(z: float, y: float) -> Vector2: return Vector2(atan2(z, -y), Vector2(z, y).length())
			var ground := func(f: float) -> Vector2: return polar.call(lerpf(ahead, -behind, f), (_tiptoe(side, .85) if f > .5 else 0.0) - tall0 - tall * body.call(f * RUN_FLOOR))
			var keys := [[0.0, ground.call(1.0), .85]]
			for k: Array in RUN_AIR:
				var a := deg_to_rad(k[1])
				var b := deg_to_rad(k[1] - k[2] * lerpf(.75, 1.0, minf(1.0, m.lift)))
				keys.append([k[0], polar.call(sin(a) * leg[3] + sin(b) * leg[4], -cos(a) * leg[3] - cos(b) * leg[4]), deg_to_rad(k[3])])
			keys.append([1.0, ground.call(0.0), 0.0])
			var rate := (1.0 - RUN_FLOOR) / RUN_FLOOR
			var out: Vector2 = (ground.call(1.0) - ground.call(.97)) / .03 * rate
			var into: Vector2 = (ground.call(.03) - ground.call(0.0)) / .03 * rate
			var u := (p - RUN_FLOOR) / (1.0 - RUN_FLOOR)
			var i := 0
			while i < keys.size() - 2 and u >= keys[i + 1][0]: i += 1
			var wide: float = keys[i + 1][0] - keys[i][0]
			var x: float = (u - keys[i][0]) / wide
			var way := func(k: int, n: int) -> Variant: return (keys[k + 1][n] - keys[k - 1][n]) / (keys[k + 1][0] - keys[k - 1][0])
			var v0: Vector2 = out if i == 0 else way.call(i, 1)
			var v1: Vector2 = into if i == keys.size() - 2 else way.call(i + 1, 1)
			var at: Vector2 = keys[i][1] * (1 + 2 * x) * (1 - x) * (1 - x) + v0 * wide * x * (1 - x) * (1 - x) + keys[i + 1][1] * x * x * (3 - 2 * x) + v1 * wide * x * x * (x - 1)
			var tilt := lerpf(keys[i][2], keys[i + 1][2], smoothstep(0.0, 1.0, x))
			feet[side] = Vector3(tilt, tall0 + tall * body.call(t) - cos(at.x) * at.y, sin(at.x) * at.y)
		# the arms drive: closed elbows, the hand from the hip to the chest, ahead when its own leg pushes behind
		var swing := cos(TAU * (p - .27))
		q[side + "UpperArm"] = Vector3(.28 - .64 * swing * m.arms - m.lean * .5, 0, s * .12)
		q[side + "LowerArm"] = Vector3(-1.70 - .28 * cos(TAU * (p - .31)) * m.arms, -s * (.16 + .10 * swing), 0)
	var turn := cos((t - .27) * TAU)      # + with the left leg behind
	q.Hips = Vector3(.14 + m.lean * .3, .17 * m.twist * turn, 0)
	q.Spine = Vector3(.15 + m.lean - .055 * m.bounce * squeeze, -.34 * m.twist * turn, 0)
	q.Head = Vector3(-.21 - m.lean * .8 + m.head + .03 * m.bounce * squeeze, .17 * m.twist * turn, 0)      # looks where it goes
const JUMP := [.10, .30]      # seconds of crouching before, and of settling after
func _jump(t: float, tall: float, q: Dictionary, feet: Dictionary) -> void:
	var s := t * _long("jump")
	var air := _long("jump") - JUMP[0] - JUMP[1]
	var bend := 0.0      # how much the legs give
	var arms := 0.0      # + back, - up
	var up := 0.0
	var f := 0.0
	if s < JUMP[0]:
		bend = .20 * (1.0 - pow(1.0 - s / JUMP[0], 2.0))
		arms = .55 * bend / .20
	elif s < JUMP[0] + air:
		f = (s - JUMP[0]) / air
		up = hop * 4.0 * f * (1.0 - f)
		bend = .20 * (1.0 - smoothstep(0.0, .12, f)) + .02
		arms = lerpf(.55, -1.9, smoothstep(0.0, .30, f)) + 1.1 * smoothstep(.45, 1.0, f)
	else:
		var u := (s - JUMP[0] - air) / JUMP[1]
		bend = .24 * sin(PI * pow(u, .45)) + .02 * (1.0 - u)      # the knees give at once, and come back slowly
		arms = -.8 * (1.0 - smoothstep(0.0, .45, u)) + .22 * sin(PI * u)
	q["_"] = Vector3(0, up - tall * bend, -tall * bend * .25)
	var tuck := sin(PI * f) if f > 0.0 and f < 1.0 else 0.0
	feet.Left = Vector3(.50 * tuck, up + tall * .16 * tuck, tall * .10 * tuck)
	feet.Right = Vector3(.60 * tuck, up + tall * .05 * tuck, -tall * .12 * tuck)      # one more than the other: two equal legs look like a doll
	q.Spine = Vector3(1.3 * bend - .06 * tuck, 0, 0)
	q.Head = Vector3(-.9 * bend - .05 * tuck, 0, 0)
	for e: float in [1, -1]:
		q[_side(e) + "UpperArm"] = Vector3(arms * (1.0 if e > 0 else .88), 0, e * (.10 + .25 * tuck))
		q[_side(e) + "LowerArm"] = Vector3(-.25 - .5 * bend / .2 * .6 - .2 * tuck, 0, 0)
static func _side(s: float) -> String: return "Left" if s > 0 else "Right"
## [hip, knee, ankle, length of thigh, length of shin], seen from the side
func _leg(side: String) -> Array:
	if not bones.has(side + "UpperLeg") or not bones.has(side + "LowerLeg") or not bones.has(side + "Foot"): return []
	var h: Vector3 = bones[side + "UpperLeg"][1]
	var k: Vector3 = bones[side + "LowerLeg"][1]
	var a: Vector3 = bones[side + "Foot"][1]
	return [h, k, a, Vector2(k.y - h.y, k.z - h.z).length(), Vector2(a.y - k.y, a.z - k.z).length()]
## Bends hip and knee so that the ankle goes to its place: the foot stays on the ground whatever the hips do, also when they turn or lean
func _step(side: String, to: Vector3, q: Dictionary) -> void:
	var l := _leg(side)
	if l.is_empty(): return
	var turn := Basis.from_euler(q.get("Hips", Vector3.ZERO))
	var hip: Vector3 = bones.Hips[1] + q.get("_", Vector3.ZERO) + turn * (l[0] - bones.Hips[1])
	var goal := Vector3(l[2].x, l[2].y + maxf(to.y, _tiptoe(side, to.x)), _middle(l).z + to.z)
	var out := atan2(goal.x - hip.x, hip.y - goal.y)      # the leg opens to a side
	var out0: float = atan2(l[2].x - l[0].x, l[0].y - l[2].y)
	var h := Vector2(hip.z, 0)
	var a := Vector2(goal.z, -Vector2(goal.x - hip.x, goal.y - hip.y).length())
	var d := clampf(h.distance_to(a), absf(l[3] - l[4]) + .001, (l[3] + l[4]) * .9995)
	var way: float = atan2(a.x - h.x, h.y - a.y)      # forward from straight down
	var open: float = acos(clampf((l[3] * l[3] + d * d - l[4] * l[4]) / (2.0 * l[3] * d), -1.0, 1.0))
	var thigh: float = way + open
	var knee: Vector2 = h + Vector2(sin(thigh), -cos(thigh)) * l[3]
	var shin: float = atan2(a.x - knee.x, knee.y - a.y)
	var one: float = atan2(l[1].z - l[0].z, l[0].y - l[1].y) - thigh
	var two: float = atan2(l[2].z - l[1].z, l[1].y - l[2].y) - shin
	var side_way := Basis(Vector3.BACK, out - out0)
	q[side + "UpperLeg"] = (turn.inverse() * side_way * Basis(Vector3.RIGHT, one)).get_euler()
	q[side + "LowerLeg"] = Vector3(two - one, 0, 0)
	q[side + "Foot"] = ((side_way * Basis(Vector3.RIGHT, two)).inverse() * Basis(Vector3.RIGHT, to.x)).get_euler()
## How much the ankle rises when the foot tilts, so that the toe or the heel does not go into the ground. It looks at the real foot
var _soles := {}
func _tiptoe(side: String, tilt: float) -> float:
	if not _soles.has(side):
		var box := AABB()
		for p: Array in parts: if p[0] == side + "Foot": box = p[1].get_aabb() if box.size == Vector3.ZERO else box.merge(p[1].get_aabb())
		_soles[side] = box
	var b: AABB = _soles[side]
	if b.size == Vector3.ZERO: return 0.0
	var at: Vector3 = b.position - bones[side + "Foot"][1]
	return maxf(0.0, at.y - minf(at.y * cos(tilt) - at.z * sin(tilt), at.y * cos(tilt) - (at.z + b.size.z) * sin(tilt)))
## Where the ankle of a walking leg passes: a character may be built with one foot ahead, and walks with both in line
func _middle(l: Array) -> Vector3: return Vector3(l[2].x, l[2].y, l[0].z) if absf(l[2].z - l[0].z) < (l[3] + l[4]) * .2 else l[2]
