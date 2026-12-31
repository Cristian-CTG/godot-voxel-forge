extends Node3D
## A voxel person made of rigid parts: cubes never stretch, and round joints hide the seams. A new person is one more row of data.
##     var p := Figure.new()
##     add_child(p)
##     p.build(Figure.PEOPLE.worker)
##     p.speed = 1.3                  # metres per second; 0 stands still
## Faces +z, own left at +x, feet at y = 0. Every limb hangs straight down at rest, so its cubes stay aligned.
const Carve := preload("res://voxel_forge/carve.gd")
const Forge := preload("res://voxel_forge/forge.gd")
const Bake := preload("res://voxel_forge/bake.gd")
const MATTE := Forge.RUBBER
const S := .01                       # voxel of the body
const U := .02                       # cell of the face: whole voxels, so both sides match
const PEOPLE := {
	"worker": {"skin": Color(.62, .37, .25), "hair": Color(.09, .05, .03), "top": Color(.16, .20, .23), "legs": Color(.055, .12, .24), "boots": Color(.10, .065, .045), "gloves": Color(.40, .25, .12), "hat": Color(.78, .47, .05), "bib": Color(.055, .12, .24), "wide": 1.0},
	"gardener": {"skin": Color(.33, .18, .11), "hair": Color(.035, .025, .025), "top": Color(.46, .38, .25), "legs": Color(.075, .20, .11), "boots": Color(.13, .08, .05), "gloves": Color(.36, .13, .08), "bun": true, "bib": Color(.075, .20, .11), "wide": .92}}
# where each joint is, from the ground: [parent, position]
const JOINTS := {"hips": ["", Vector3(0, .86, 0)], "chest": ["hips", Vector3(0, 1.02, 0)], "head": ["chest", Vector3(0, 1.42, 0)],
	"arm.L": ["chest", Vector3(.25, 1.34, 0)], "fore.L": ["arm.L", Vector3(.25, 1.08, 0)], "arm.R": ["chest", Vector3(-.25, 1.34, 0)], "fore.R": ["arm.R", Vector3(-.25, 1.08, 0)],
	"thigh.L": ["hips", Vector3(.11, .84, 0)], "shin.L": ["thigh.L", Vector3(.11, .48, 0)], "foot.L": ["shin.L", Vector3(.11, .12, 0)],
	"thigh.R": ["hips", Vector3(-.11, .84, 0)], "shin.R": ["thigh.R", Vector3(-.11, .48, 0)], "foot.R": ["shin.R", Vector3(-.11, .12, 0)]}
var speed := 0.0
var stance := ""                     # "hips": hands on the hips when standing
var joints := {}
var _phase := 0.0
var _go := 0.0
var _time := 0.0

func build(who: Dictionary) -> void:
	add_to_group(&"heavy_check_ignore")
	var meshes := Bake.cached("figure_%x" % hash(who), ["res://voxel_forge/figure.gd"], func() -> Dictionary: return _sculpt(who))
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
static func _rest(k: String, who: Dictionary) -> Vector3: return JOINTS[k][1] * Vector3(who.wide, 1, 1)

## One Carve per joint, in metres from that joint
static func _sculpt(who: Dictionary) -> Dictionary:
	var out := {}
	for k: String in JOINTS: out[k] = Carve.new(S)
	var W: float = who.wide
	var cloth := func(c: Color) -> Dictionary: return {"c": c, "kind": MATTE, "old": 0.0}
	var top: Dictionary = cloth.call(who.top)
	var legs: Dictionary = cloth.call(who.legs)
	var boots: Dictionary = cloth.call(who.boots)
	var gloves: Dictionary = cloth.call(who.gloves)
	var skin: Dictionary = cloth.call(who.skin)
	var hair: Dictionary = cloth.call(who.hair)
	var bib: Dictionary = cloth.call(who.bib)
	var steel := {"c": Color(.42, .42, .40), "kind": Forge.BARE, "old": .1}
	# trunk
	out.hips.add(Vector3(-.3, -.14, -.2), Vector3(.3, .22, .2), func(p: Vector3) -> float: return Carve.tube(p, Vector2.ZERO, [-.10, .0, .20], [.15 * W, .20 * W, .185 * W], [.10, .13, .125], 3.0), legs)
	out.hips.add(Vector3(-.3, .06, -.2), Vector3(.3, .14, .2), func(p: Vector3) -> float: return Carve.tube(p, Vector2.ZERO, [.08, .12], [.21 * W, .21 * W], [.145, .145], 3.0), boots)
	out.hips.add(Vector3(-.05, .06, .1), Vector3(.05, .14, .2), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .10, .15), Vector3(.03, .02, .02)), steel)
	out.chest.add(Vector3(-.3, -.06, -.2), Vector3(.3, .44, .2), func(p: Vector3) -> float: return Carve.tube(p, Vector2.ZERO, [-.04, .10, .28, .36, .42], [.19 * W, .20 * W, .215 * W, .18 * W, .08], [.13, .14, .15, .125, .075], 3.0), top)
	out.chest.add(Vector3(-.2, -.04, .1), Vector3(.2, .28, .2), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .11, .145), Vector3(.12 * W, .14, .02)), bib)
	for e: float in [-1.0, 1.0]:
		out.chest.add(Vector3(-.2, .20, -.2), Vector3(.2, .42, .2), func(p: Vector3) -> float: return maxf(absf(p.x - e * .10 * W) - .02, absf(Carve.tube(p, Vector2.ZERO, [-.04, .10, .28, .36, .42], [.19 * W, .20 * W, .215 * W, .18 * W, .08], [.13, .14, .15, .125, .075], 3.0) - .008) - .012), bib)
		out.chest.add(Vector3(-.2, .18, .1), Vector3(.2, .26, .2), func(p: Vector3) -> float: return Carve.slab(p, Vector3(e * .10 * W, .22, .17), Vector3(.02, .02, .01)), steel)
	out.chest.add(Vector3(-.1, .08, .14), Vector3(.1, .22, .2), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .15, .162), Vector3(.055, .045, .012)), cloth.call((who.bib as Color).darkened(.22)))      # pocket and its flap
	out.chest.add(Vector3(-.1, .16, .14), Vector3(.1, .22, .2), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .19, .168), Vector3(.060, .012, .014)), bib)
	out.chest.add(Vector3(-.14, .34, -.14), Vector3(.14, .44, .14), func(p: Vector3) -> float: return Carve.tube(p, Vector2.ZERO, [.37, .42], [.105, .088], [.100, .084], 2.4), cloth.call((who.top as Color).darkened(.2)))      # collar
	# head: big, with loose flat pieces for the face, placed in whole cubes counted from the middle
	var c: Object = out.head
	c.add(Vector3(-.1, -.04, -.1), Vector3(.1, .08, .1), func(p: Vector3) -> float: return Carve.rod(p, Vector3(0, -.04, 0), Vector3(0, .08, 0), .07), skin)
	c.add(Vector3(-.2, .02, -.2), Vector3(.2, .40, .2), func(p: Vector3) -> float: return Carve.tube(p, Vector2.ZERO, [.04, .08, .16, .32, .38], [.10, .135, .15, .15, .11], [.10, .13, .14, .14, .10], 3.4), skin)
	c.add(Vector3(-.2, .04, -.2), Vector3(.2, .44, .2), func(p: Vector3) -> float: return maxf(Carve.tube(p, Vector2(0, -.004), [.04, .08, .16, .32, .42], [.12, .155, .17, .17, .12], [.12, .15, .16, .16, .11], 3.4), (.30 if p.z > .10 else .18 if p.z > .0 else .06) - p.y), hair)
	for e: float in [-1.0, 1.0]:
		c.add(Vector3(-.2, .10, -.06), Vector3(.2, .24, .06), func(p: Vector3) -> float: return Carve.slab(p, Vector3(e * .16, .17, .0), Vector3(.02, .03, .03)), skin)
		_tile(c, e, 2, 4, 9, 12, .15, cloth.call(Color(.86, .84, .78)))
		_tile(c, e, 2, 3, 9, 11, .15, cloth.call(Color(.10, .07, .06)))
		_tile(c, e, 2, 5, 13, 14, .15, hair)
	c.add(Vector3(-.04, .12, .1), Vector3(.04, .20, .2), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .16, .15), Vector3(.02, .02, .02)), cloth.call((who.skin as Color).darkened(.12)))
	c.add(Vector3(-.06, .09, .1), Vector3(.06, .11, .2), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .10, .13), Vector3(.04, .01, .01)), cloth.call((who.skin as Color).darkened(.5)))
	if who.get("bun", false): c.add(Vector3(-.1, .32, -.24), Vector3(.1, .52, -.02), func(p: Vector3) -> float: return p.distance_to(Vector3(0, .42, -.12)) - .08, hair)
	if who.has("hat"):
		var hat := {"c": who.hat, "kind": Forge.CLEAN, "old": 0.0}
		c.add(Vector3(-.26, .28, -.26), Vector3(.26, .54, .28), func(p: Vector3) -> float: return Carve.tube(p, Vector2.ZERO, [.32, .40, .46, .50], [.20, .19, .15, .07], [.20, .19, .15, .07], 2.3), hat)
		c.add(Vector3(-.26, .30, -.26), Vector3(.26, .36, .30), func(p: Vector3) -> float: return Carve.tube(p, Vector2(0, .02), [.32, .34], [.23, .23], [.24, .24], 2.3), hat)
		c.add(Vector3(-.04, .34, -.22), Vector3(.04, .54, .22), func(p: Vector3) -> float: return maxf(absf(p.x) - .02, Carve.tube(p, Vector2.ZERO, [.34, .40, .46, .52], [.22, .21, .17, .09], [.22, .21, .17, .09], 2.3)), hat)
	# limbs: rounded ends as wide as the limb, so a bent joint shows a ball and never a gap
	for n: String in ["L", "R"]:
		var e := 1.0 if n == "L" else -1.0
		out["arm." + n].add(Vector3(-.12, -.36, -.12), Vector3(.12, .10, .12), func(p: Vector3) -> float: return Carve.limb(p, [Vector3(0, -.01, 0), Vector3(0, -.26, 0)], [.080, .066]), top)
		out["fore." + n].add(Vector3(-.12, -.24, -.12), Vector3(.12, .10, .12), func(p: Vector3) -> float: return Carve.limb(p, [Vector3.ZERO, Vector3(0, -.16, 0)], [.060, .056]), top)
		out["fore." + n].add(Vector3(-.12, -.22, -.12), Vector3(.12, -.16, .12), func(p: Vector3) -> float: return Carve.rod(p, Vector3(0, -.20, 0), Vector3(0, -.16, 0), .078), gloves)
		out["fore." + n].add(Vector3(-.12, -.40, -.12), Vector3(.12, -.18, .12), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, -.28, .0), Vector3(.05, .08, .07), .03), gloves)
		out["fore." + n].add(Vector3(-.12, -.34, .0), Vector3(.12, -.18, .14), func(p: Vector3) -> float: return Carve.limb(p, [Vector3(-e * .02, -.22, .06), Vector3(-e * .03, -.29, .09)], [.028, .024]), gloves)
		out["thigh." + n].add(Vector3(-.14, -.48, -.14), Vector3(.14, .10, .14), func(p: Vector3) -> float: return Carve.limb(p, [Vector3(0, -.02, 0), Vector3(0, -.36, 0)], [.098, .080]), legs)
		out["shin." + n].add(Vector3(-.14, -.36, -.14), Vector3(.14, .10, .14), func(p: Vector3) -> float: return Carve.limb(p, [Vector3.ZERO, Vector3(0, -.28, 0)], [.076, .080]), legs)
		out["thigh." + n].add(Vector3(-.14, -.30, -.1), Vector3(.14, -.08, .1), func(p: Vector3) -> float: return Carve.slab(p, Vector3(e * .088, -.19, .0), Vector3(.016, .075, .050), .006), cloth.call((who.legs as Color).darkened(.18)))      # side pocket
		out["thigh." + n].add(Vector3(-.14, -.16, -.1), Vector3(.14, -.08, .1), func(p: Vector3) -> float: return Carve.slab(p, Vector3(e * .090, -.125, .0), Vector3(.020, .016, .056), .004), legs)
		out["shin." + n].add(Vector3(-.12, -.32, -.12), Vector3(.12, -.22, .12), func(p: Vector3) -> float: return Carve.rod(p, Vector3(0, -.29, 0), Vector3(0, -.255, 0), .094), cloth.call((who.legs as Color).darkened(.2)))      # turned-up hem
		out["shin." + n].add(Vector3(-.10, -.10, .02), Vector3(.10, .10, .12), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .0, .07), Vector3(.05, .06, .02), .01), boots)
		out["foot." + n].add(Vector3(-.12, -.12, -.12), Vector3(.12, .14, .12), func(p: Vector3) -> float: return Carve.rod(p, Vector3(0, -.10, 0), Vector3(0, .10, 0), .092), boots)
		out["foot." + n].add(Vector3(-.12, -.12, -.12), Vector3(.12, .02, .24), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, -.05, .055), Vector3(.09, .07, .145), .04), boots)
		out["foot." + n].add(Vector3(-.14, -.12, -.14), Vector3(.14, -.08, .26), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, -.10, .055), Vector3(.10, .02, .155)), cloth.call(Color(.07, .065, .06)))
	return out
## A flat piece of the face, one cube thick. Columns are counted from the middle, so both sides match
static func _tile(c: Object, e: float, x0: int, x1: int, y0: int, y1: int, z: float, look: Dictionary) -> void:
	var mid := Vector3(e * (x0 + x1) * U * .5, (y0 + y1) * U * .5, z)
	var half := Vector3((x1 - x0) * U * .5, (y1 - y0) * U * .5, U * .5)
	c.add(mid - half * 1.5, mid + half * 1.5, func(p: Vector3) -> float: return Carve.slab(p, mid, half), look)

func _process(dt: float) -> void: step(dt)
## Moves the body, not the place: whoever carries it moves the node at `speed`
func step(dt: float) -> void:
	_time += dt
	_go = lerpf(_go, clampf(absf(speed) / 1.2, 0.0, 1.0), 1.0 - exp(-dt * 8.0))
	_phase = fposmod(_phase + speed * dt / 1.25, 1.0)      # a full cycle covers 1.25 m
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
		for p: Vector3 in [Vector3(0, -.12, -.10), Vector3(0, -.12, .21)]: low = minf(low, (t * p).y)
	return -low
