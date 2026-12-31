extends Node3D
## A voxel person made of rigid parts: cubes never stretch. A new person is one more row of data.
##     var p := Figure.new()
##     add_child(p)
##     p.build(Figure.PEOPLE.worker)
##     p.speed = .75                  # metres per second; 0 stands still
## Faces +z, own left at +x, feet at y = 0. Every limb hangs straight down at rest, so its cubes stay aligned.
const Carve := preload("res://voxel_forge/carve.gd")
const Forge := preload("res://voxel_forge/forge.gd")
const Bake := preload("res://voxel_forge/bake.gd")
const MATTE := Forge.RUBBER
const S := .025                      # the same cube as the machines: people and things must look made of the same stuff
# Colours are linear and muted, like the paint of the machines. grime: how dirty the clothes are, 0..1
const PEOPLE := {
	"worker": {"skin": Color(.60, .34, .21), "hair": Color(.13, .060, .032), "top": Color(.27, .32, .36), "legs": Color(.050, .125, .27), "boots": Color(.125, .065, .035), "gloves": Color(.40, .25, .10), "hat": Color(.74, .44, .035), "grime": .5},
	"gardener": {"skin": Color(.56, .31, .20), "hair": Color(.19, .080, .038), "top": Color(.50, .43, .30), "legs": Color(.060, .185, .095), "boots": Color(.125, .065, .035), "bun": true, "slim": true, "grime": .4}}
# where each joint is, in cubes from the ground: [parent, position]. The whole person is about three heads tall
const JOINTS := {"hips": ["", Vector3(0, 15, 0)], "chest": ["hips", Vector3(0, 18, 0)], "head": ["chest", Vector3(0, 32, 0)],
	"arm.L": ["chest", Vector3(10, 29, 0)], "fore.L": ["arm.L", Vector3(10, 22, 0)], "arm.R": ["chest", Vector3(-10, 29, 0)], "fore.R": ["arm.R", Vector3(-10, 22, 0)],
	"thigh.L": ["hips", Vector3(4, 14, 0)], "shin.L": ["thigh.L", Vector3(4, 9, 0)], "foot.L": ["shin.L", Vector3(4, 4, 0)],
	"thigh.R": ["hips", Vector3(-4, 14, 0)], "shin.R": ["thigh.R", Vector3(-4, 9, 0)], "foot.R": ["shin.R", Vector3(-4, 4, 0)]}
var speed := 0.0
var stance := ""                     # "hips": hands on the hips when standing
var joints := {}
var _phase := 0.0
var _still := false
var _go := 0.0
var _time := 0.0

## extra(out, who): adds clothes or gear. out[joint] is the Carve of that joint; Figure.box(out.chest, [x, y, z], [x, y, z], look) works in cubes.
## More people with the same extra but other colours only need another `who`
func build(who: Dictionary, extra := Callable()) -> void:
	add_to_group(&"heavy_check_ignore")
	var meshes := Bake.cached("figure_%x" % hash([who, extra.get_method() if extra.is_valid() else &""]), ["res://voxel_forge/figure.gd"] + ([extra.get_object().resource_path] if extra.is_valid() and extra.get_object() is GDScript and extra.get_object().resource_path.begins_with("res://") else []), func() -> Dictionary:
		var out := _sculpt(who)
		if extra.is_valid(): extra.call(out, who)
		return out)
	var i := 0
	for k: String in JOINTS:
		var up: String = JOINTS[k][0]
		var n := Node3D.new()
		n.name = k.replace(".", "_")
		n.position = _rest(k, who) - (_rest(up, who) if up else Vector3.ZERO)
		(joints[up] if up else self).add_child(n)
		joints[k] = n
		var o := MeshInstance3D.new()
		o.mesh = meshes[k]
		o.position = Vector3.ONE * (i % 5) * .0013      # two parts on the same grid would share planes and flicker
		n.add_child(o)
		i += 1
static func _rest(k: String, who: Dictionary) -> Vector3:
	var p: Vector3 = JOINTS[k][1]
	if who.get("slim", false) and absf(p.x) > 9: p.x -= signf(p.x)
	return p * S

## One Carve per joint, in whole cubes from that joint. The last box wins, so the face is painted flush on the head
static func _sculpt(who: Dictionary) -> Dictionary:
	var out := {}
	for k: String in JOINTS: out[k] = Carve.new(S)
	var grime: float = who.get("grime", .3)
	var cloth := func(c: Color, dirt := 1.0) -> Dictionary: return {"c": c, "kind": MATTE, "old": clampf(grime * dirt, 0.0, 1.0)}
	var top: Dictionary = cloth.call(who.top)
	var legs: Dictionary = cloth.call(who.legs)
	var dark: Dictionary = cloth.call((who.legs as Color).darkened(.28))      # pockets, hems, patches
	var boots: Dictionary = cloth.call(who.boots, 1.3)
	var sole: Dictionary = cloth.call(Color(.035, .028, .024))
	var skin: Dictionary = cloth.call(who.skin, .25)
	var shade: Dictionary = cloth.call((who.skin as Color).darkened(.22), .2)
	var blush: Dictionary = cloth.call((who.skin as Color).lerp(Color(.72, .16, .12), .38), 0.0)
	var hair: Dictionary = cloth.call(who.hair, .3)
	var ink: Dictionary = cloth.call(Color(.030, .016, .012), 0.0)
	var white: Dictionary = cloth.call(Color(.78, .76, .72), 0.0)
	var brass := {"c": Color(.62, .40, .07), "kind": Forge.CLEAN, "old": 0.0}
	var w := 6 if who.get("slim", false) else 7      # half the width of the trunk
	# trunk
	box(out.hips, [-w, -3, -4], [w, 4, 4], legs)
	box(out.hips, [-w, 2, -5], [w, 4, 5], legs)
	box(out.chest, [-w, 0, -4], [w, 13, 4], top)
	box(out.chest, [-3, 12, -3], [3, 14, 3], skin)      # neck and open collar
	box(out.chest, [-2, 11, 3], [2, 13, 4], skin)
	box(out.chest, [-1, 10, 3], [1, 11, 4], skin)
	box(out.chest, [-w, 0, -5], [w, 4, 5], legs)      # bib overalls: waist, front, back and straps
	box(out.chest, [-5, 4, 3], [5, 9, 5], legs)
	box(out.chest, [-5, 4, -5], [5, 11, -3], legs)
	for e: int in [-1, 1]:
		box(out.chest, side(e, 3, 9, 3), side(e, 5, 13, 5), legs)
		box(out.chest, side(e, 3, 12, -5), side(e, 5, 14, 5), legs)
		box(out.chest, side(e, 3, 10, -5), side(e, 5, 13, -3), legs)
		box(out.chest, side(e, 3, 8, 4), side(e, 5, 9, 6), brass)
	box(out.chest, [-3, 3, 5], [3, 7, 6], dark)      # chest pocket with its flap
	box(out.chest, [-3, 6, 5], [3, 7, 6], legs)
	# head
	var c: Object = out.head
	box(c, [-2, -1, -2], [2, 2, 2], shade)
	box(c, [-6, 1, -5], [6, 2, 6], skin)
	box(c, [-7, 2, -6], [7, 3, 7], skin)
	box(c, [-8, 3, -7], [8, 15, 7], skin)
	for e: int in [-1, 1]:
		box(c, side(e, 8, 4, -2), side(e, 9, 8, 1), skin)
		box(c, side(e, 8, 5, -1), side(e, 9, 7, 0), shade)
		box(c, side(e, 4, 6, 6), side(e, 5, 9, 7), white)      # eye: white, pupil and a brown lower edge
		box(c, side(e, 2, 6, 6), side(e, 4, 9, 7), ink)
		box(c, side(e, 2, 6, 6), side(e, 4, 7, 7), cloth.call(Color(.17, .070, .028), 0.0))
		box(c, side(e, 2, 10, 6), side(e, 5, 11, 7), hair)
		box(c, side(e, 5, 4, 6), side(e, 7, 5, 7), blush)
	box(c, [-1, 5, 7], [1, 6, 8], shade)
	box(c, [-2, 3, 6], [2, 4, 7], cloth.call((who.skin as Color).lerp(Color(.22, .05, .04), .62), 0.0))
	var bun: bool = who.get("bun", false)
	var crown := 19 if bun else 17
	# hair: a cap one cube thicker than the skull. The hairline rises to one side at the front
	c.add(Vector3(-10, 1, -9) * S, Vector3(10, 21, 10) * S, func(p: Vector3) -> float:
		var q := p / S
		var up := clampf((q.y - (crown - 7)) / 7.0, 0.0, 1.0)
		var cap := Carve.slab(q, Vector3(0, 0, 0), Vector3(9.0 - pow(up, 2.6) * 5.5, crown, 8.0 - pow(up, 2.6) * 5.0))
		var line := 2.0
		if q.z > 7.0 or q.z > 5.0 and absf(q.x) < 8.0: line = remap(q.x, -9, 4, 9.5, 13.5) if q.x < 4 else remap(q.x, 4, 9, 13.5, 9.0)
		elif q.z > 1.0: line = 8.0
		elif q.z > -2.0: line = 8.0 if absf(q.x) > 8.0 or not bun else 6.0
		return maxf(cap, line - q.y), hair)
	if bun:
		c.add(Vector3(-5, 13, -15) * S, Vector3(5, 23, -5) * S, func(p: Vector3) -> float: return Carve.slab(p / S, Vector3(0, 18, -10), Vector3(4, 4, 4), 2.5), hair)
		box(c, [-3, 15, -8], [3, 21, -7], cloth.call(Color(.42, .07, .04), .3))      # hair tie
		box(c, [-9, 1, 3], [-8, 9, 5], hair)      # loose lock
	if who.has("hat"):
		var hat := {"c": who.hat, "kind": Forge.PAINT, "old": .10, "chips": .04, "edge": .03}
		c.add(Vector3(-11, 11, -11) * S, Vector3(11, 23, 13) * S, func(p: Vector3) -> float:
			var q := p / S
			var y := clampf((q.y - 11.0) / 9.0, 0.0, 1.0)
			var r := 10.0 * pow(1.0 - pow(y, 2.6), .42)
			var dome := maxf(pow(pow(absf(q.x), 3.0) + pow(absf(q.z), 3.0), 1.0 / 3.0) - r, 11.0 - q.y)
			var ridge := maxf(absf(q.x) - 2.0, maxf(pow(pow(absf(q.z), 3.0) + 1.0, 1.0 / 3.0) - 10.6 * pow(1.0 - pow(clampf((q.y - 11.0) / 10.0, 0.0, 1.0), 2.6), .42), maxf(11.0 - q.y, q.y - 21.0)))
			return minf(dome, ridge), hat)
		box(c, [-10, 11, -10], [10, 12, 12], hat)
		box(c, [-11, 11, -8], [11, 12, 8], hat)
		box(c, [-2, 13, 9], [2, 15, 11], {"c": (who.hat as Color).darkened(.35), "kind": Forge.PAINT, "old": .1, "chips": 0.0})      # badge
	# limbs: square, so every side is a flat face. The lower part goes up inside the upper one, and a bent joint shows no gap
	for n: String in ["L", "R"]:
		var e := 1 if n == "L" else -1
		box(out["arm." + n], [-3, -5, -3], [3, 2, 3], top)
		box(out["arm." + n], side(e, -3, 2, -2), side(e, 2, 3, 2), top)
		box(out["arm." + n], [-2, -8, -2], [2, -5, 2], skin)
		box(out["arm." + n], [-3, -6, -3], [3, -5, 3], cloth.call((who.top as Color).darkened(.2)))      # rolled sleeve
		box(out["fore." + n], [-2, -5, -2], [2, 2, 2], skin)
		var hand: Dictionary = cloth.call(who.gloves, 1.2) if who.has("gloves") else skin
		if who.has("gloves"): box(out["fore." + n], [-3, -5, -3], [3, -3, 3], hand)
		box(out["fore." + n], [-2, -9, -2], [2, -5, 3], hand)      # palm, folded fingers and thumb
		box(out["fore." + n], side(e, -3, -9, -2), side(e, -2, -7, 2), hand)
		box(out["fore." + n], side(e, -3, -7, 2), side(e, -1, -5, 4), hand)
		box(out["thigh." + n], [-3, -6, -3], [3, 1, 3], legs)
		box(out["thigh." + n], side(e, 3, -4, -2), side(e, 4, 0, 2), dark)
		box(out["shin." + n], [-3, -4, -3], [3, 2, 3], legs)
		box(out["shin." + n], [-2, -2, 3], [2, 2, 4], dark)
		box(out["shin." + n], [-3, -4, -4], [3, -3, 4], dark)
		box(out["foot." + n], [-3, -3, -4], [3, 1, 3], boots)
		box(out["foot." + n], [-3, -3, 3], [3, -1, 6], boots)
		box(out["foot." + n], [-2, -1, 2], [2, 0, 4], sole)      # laces
		box(out["foot." + n], [-3, -4, -4], [3, -3, 6], sole)
	return out
## Whole cubes from corner a to corner b
static func box(c: Object, a: Array, b: Array, look: Dictionary) -> void:
	var lo := Vector3(minf(a[0], b[0]), a[1], a[2])
	var hi := Vector3(maxf(a[0], b[0]), b[1], b[2])
	c.add(lo * S, hi * S, func(p: Vector3) -> float: return Carve.slab(p, (lo + hi) * S * .5, (hi - lo) * S * .5), look)
## A corner that mirrors with the side: used in pairs, box puts them in order
static func side(e: int, x: int, y: int, z: int) -> Array: return [x * e, y, z]

func _process(dt: float) -> void: if not _still: step(dt)
## Stops at a moment of the walk, to look at it: phase 0..1, .25 and .75 are the widest steps
func freeze(phase := .25) -> void:
	_go = 1.0
	_phase = phase
	step(0.0)
	_still = true
## Moves the body, not the place: whoever carries it moves the node at `speed`
func step(dt: float) -> void:
	_time += dt
	_go = lerpf(_go, clampf(absf(speed) / .7, 0.0, 1.0), 1.0 - exp(-dt * 8.0))
	_phase = fposmod(_phase + speed * dt / .72, 1.0)      # a full cycle covers 72 cm
	var a := _phase * TAU
	var breath := sin(_time * 1.8) * .012
	for n: String in ["L", "R"]:
		var u := a if n == "L" else a + PI
		var e := 1.0 if n == "L" else -1.0
		var hip := -sin(u) * .46 * _go
		var knee := (.10 + .85 * maxf(0.0, cos(u))) * _go      # bends while the leg swings forward
		joints["thigh." + n].rotation = Vector3(hip - knee * .35, 0, 0)
		joints["shin." + n].rotation = Vector3(knee, 0, 0)
		joints["foot." + n].rotation = Vector3(-hip - knee * .65, 0, 0)
		joints["arm." + n].rotation = Vector3(sin(u) * .42 * _go, 0, e * (.07 + breath))
		joints["fore." + n].rotation = Vector3(-.16 - .28 * _go, 0, 0)
		if stance == "hips":
			joints["arm." + n].rotation = joints["arm." + n].rotation.lerp(Vector3(.28, 0, e * .72), 1.0 - _go)
			joints["fore." + n].rotation = joints["fore." + n].rotation.lerp(Vector3(-.35, 0, -e * 1.55), 1.0 - _go)
	joints.hips.position.y = _drop()
	joints.hips.rotation.y = -sin(a) * .07 * _go
	joints.chest.rotation = Vector3(.05 * _go + breath, sin(a) * .13 * _go, 0)
	joints.head.rotation = Vector3(-.04 * _go, -sin(a) * .06 * _go, 0)
## Hip height that leaves the lowest foot on the ground
func _drop() -> float:
	var low := INF
	for n: String in ["L", "R"]:
		var t := Transform3D()
		for k: String in ["thigh." + n, "shin." + n, "foot." + n]: t *= joints[k].transform
		for p: Vector3 in [Vector3(0, -4, -4) * S, Vector3(0, -4, 6) * S]: low = minf(low, (t * p).y)
	return -low
