extends RefCounted
## A character of rigid parts on a standard skeleton: cubes and boxes never stretch, and it takes humanoid animations.
##     var r := Rig.new({"Hips": ["", Vector3(0, .5, 0)], "Spine": ["Hips", Vector3(0, .6, 0)], ...})      # bone: [parent, joint in metres, in the body as built]
##     r.add("LeftLowerArm", mesh, "forearm")      # the part, drawn where it goes with the character standing
##     var body := r.build(material)               # Node3D with Skeleton3D and AnimationPlayer: idle, walk, wave, crouch
## Use the names of SkeletonProfileHumanoid (Hips, Spine, Chest, Neck, Head, LeftUpperArm, LeftLowerArm, LeftHand, LeftUpperLeg, LeftLowerLeg, LeftFoot...).
## The left of the character is +x and it faces +z. Joints bend around x: negative brings an arm or a thigh forward, positive folds a knee.
var bones: Dictionary
var parts: Array = []
func _init(b: Dictionary) -> void: bones = b
func add(bone: String, mesh: Mesh, name := "") -> void:
	assert(bones.has(bone), "No such bone: " + bone)
	parts.append([bone, mesh, name if name else bone])

## Side view of a limb end that turns without opening: a disc around the joint. Both halves of an elbow or a knee end in one, with the same
## radius and one a little narrower. [[z, y], ...] around (z, y); sides: 8 for boxes, more for smooth shapes
static func disc(z: float, y: float, r: float, sides := 8) -> Array:
	var out := []
	for i in sides: out.append([z + cos(TAU * (i + .5) / sides) * r / cos(PI / sides), y + sin(TAU * (i + .5) / sides) * r / cos(PI / sides)])
	return out

## joined: one single mesh, for the game. Loose parts keep their names, to be checked one by one
func build(look: Material, joined := false) -> Node3D:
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
		sk.set_bone_rest(i, Transform3D(Basis(), bones[b][1] - (bones[up][1] if up else Vector3.ZERO)))
	sk.reset_bone_poses()
	var skin := sk.create_skin_from_rest_transforms()
	var all := SurfaceTool.new()
	for p: Array in parts:
		var t := SurfaceTool.new()
		t.begin(Mesh.PRIMITIVE_TRIANGLES)
		for s in (p[1] as Mesh).get_surface_count(): t.append_from(p[1], s, Transform3D())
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
const CLIPS := {"idle": 3.2, "walk": 0.0, "wave": 1.6, "crouch": 2.4}      # seconds. walk: from the length of the step
const STEPS := 24
var speed := .75      # metres per second of walk, for whoever moves the node: at another one the feet slide
## Half a step, in metres: what these legs reach without stretching
func stride() -> float:
	var a := _leg("Left")
	return (a[3] + a[4]) * .27 if a else .1
func clips() -> Array: return CLIPS.keys()
func clip(name: String) -> Animation:
	var a := Animation.new()
	a.length = CLIPS[name] if CLIPS[name] > 0.0 else stride() * 4.0 / speed
	a.loop_mode = Animation.LOOP_LINEAR
	var track := {}
	for i in STEPS + 1:
		var q := pose(name, i / float(STEPS))
		for b: String in q:
			if not bones.has(b): continue
			if not track.has(b):
				track[b] = a.add_track(Animation.TYPE_ROTATION_3D)
				a.track_set_path(track[b], "Skeleton3D:" + b)
			a.rotation_track_insert_key(track[b], a.length * i / STEPS, Quaternion.from_euler(q[b]))
		if not track.has("_"):
			track["_"] = a.add_track(Animation.TYPE_POSITION_3D)
			a.track_set_path(track["_"], "Skeleton3D:Hips")
		a.position_track_insert_key(track["_"], a.length * i / STEPS, bones.Hips[1] + q.get("_", Vector3.ZERO))
	return a
## Turns of each bone at that moment, 0..1, and "_": how much the hips move
func pose(name: String, t: float) -> Dictionary:
	var w := t * TAU
	var q := {}
	var feet := {"Left": Vector3.ZERO, "Right": Vector3.ZERO}      # y: up, z: ahead, x: how much the toe points down
	var tall := 0.0
	var leg := _leg("Left")
	if leg: tall = leg[3] + leg[4]
	match name:
		"idle":
			q["_"] = Vector3(0, -tall * (.012 + .008 * sin(w)), 0)
			q.Spine = Vector3(.018 * sin(w), 0, .010 * sin(w))
			q.Head = Vector3(-.02 * sin(w - .5), .10 * sin(w), 0)
			for s: float in [1, -1]:
				q[_side(s) + "UpperArm"] = Vector3(-.03 + .02 * sin(w - .4), 0, s * (.02 + .02 * sin(w)))
				q[_side(s) + "LowerArm"] = Vector3(-.10 - .03 * sin(w - .7), 0, 0)
		"walk":
			var reach := stride()
			q["_"] = Vector3(tall * .02 * sin(w), -tall * (.055 - .022 * cos(w * 2.0 + PI)), 0)
			for s: float in [1, -1]:
				var p := fposmod(t + (0.0 if s > 0 else .5), 1.0)
				if p < .5: feet[_side(s)] = Vector3(0, 0, reach * (1.0 - p * 4.0))      # on the ground: goes back at an even pace
				else:
					var u := (p - .5) * 2.0
					feet[_side(s)] = Vector3(.55 * sin(PI * minf(1.0, u * 1.6)) * (1.0 - u), tall * .17 * sin(PI * u), reach * -cos(PI * u))
				var swing := -cos(TAU * p)      # each arm against its leg
				q[_side(s) + "UpperArm"] = Vector3(-.42 * swing, 0, s * .04)
				q[_side(s) + "LowerArm"] = Vector3(-.30 - .22 * swing, 0, 0)
			q.Hips = Vector3(0, -.08 * cos(w), 0)
			q.Spine = Vector3(.05, .16 * cos(w), -.02 * sin(w))
			q.Head = Vector3(-.03, -.08 * cos(w), .02 * sin(w))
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
static func _side(s: float) -> String: return "Left" if s > 0 else "Right"
## [hip, knee, ankle, length of thigh, length of shin], seen from the side
func _leg(side: String) -> Array:
	if not bones.has(side + "UpperLeg") or not bones.has(side + "LowerLeg") or not bones.has(side + "Foot"): return []
	var h: Vector3 = bones[side + "UpperLeg"][1]
	var k: Vector3 = bones[side + "LowerLeg"][1]
	var a: Vector3 = bones[side + "Foot"][1]
	return [h, k, a, Vector2(k.y - h.y, k.z - h.z).length(), Vector2(a.y - k.y, a.z - k.z).length()]
## Bends hip and knee so that the ankle goes to its place: the foot stays on the ground whatever the hips do
func _step(side: String, to: Vector3, q: Dictionary) -> void:
	var l := _leg(side)
	if l.is_empty(): return
	var move: Vector3 = q.get("_", Vector3.ZERO)
	var h := Vector2(l[0].z + move.z, l[0].y + move.y)
	var a := Vector2(_middle(l).z + to.z, l[2].y + to.y)
	var d := clampf(h.distance_to(a), absf(l[3] - l[4]) + .001, (l[3] + l[4]) * .9995)
	var way: float = atan2(a.x - h.x, h.y - a.y)      # forward from straight down
	var open: float = acos(clampf((l[3] * l[3] + d * d - l[4] * l[4]) / (2.0 * l[3] * d), -1.0, 1.0))
	var thigh: float = way + open
	var knee: Vector2 = h + Vector2(sin(thigh), -cos(thigh)) * l[3]
	var shin: float = atan2(a.x - knee.x, knee.y - a.y)
	var thigh0: float = atan2(l[1].z - l[0].z, l[0].y - l[1].y)
	var shin0: float = atan2(l[2].z - l[1].z, l[1].y - l[2].y)
	var one := -(thigh - thigh0)
	var two := -(shin - shin0)
	q[side + "UpperLeg"] = Vector3(one, 0, 0)
	q[side + "LowerLeg"] = Vector3(two - one, 0, 0)
	q[side + "Foot"] = Vector3(-two + to.x, 0, 0)
## Where the ankle of a walking leg passes: a character may be built with one foot ahead, and walks with both in line
func _middle(l: Array) -> Vector3: return Vector3(l[2].x, l[2].y, l[0].z) if absf(l[2].z - l[0].z) < (l[3] + l[4]) * .2 else l[2]
