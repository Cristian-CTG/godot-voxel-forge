extends RefCounted
## Example library of people: the two rows of figure.gd, a third one with extra gear, and a moment of the walk to judge the joints.
const Figure := preload("res://voxel_forge/figure.gd")
const Forge := preload("res://voxel_forge/forge.gd")
const WELDER := {"skin": Color(.58, .32, .20), "hair": Color(.075, .040, .025), "top": Color(.14, .17, .21), "legs": Color(.085, .095, .11), "boots": Color(.085, .050, .030), "gloves": Color(.36, .22, .09), "grime": .55}
const LIST := {
	"worker": {"states": ["stand", "walk"], "tris": 2500, "floor": true},
	"gardener": {"states": ["stand", "walk"], "tris": 2500, "floor": true},
	"welder": {"states": ["stand", "walk"], "tris": 3500, "floor": true}}

static func make(k: String, state: String) -> Node3D:
	var p := Figure.new()
	p.name = k
	if k == "welder": p.build(WELDER, welder_gear)
	else: p.build(Figure.PEOPLE[k])
	if state == "walk": p.freeze(.25)
	else:
		if k == "gardener": p.stance = "hips"
		p.step(0.0)
	return p

## Leather apron, long sleeves and a raised mask. Cubes counted from each joint; what goes on a joint moves with it
static func welder_gear(out: Dictionary, who: Dictionary) -> void:
	var leather := {"c": Color(.34, .17, .075), "kind": Forge.RUBBER, "old": .75}
	var strap := {"c": Color(.10, .055, .03), "kind": Forge.RUBBER, "old": .4}
	var brass := {"c": Color(.62, .40, .07), "kind": Forge.CLEAN, "old": 0.0}
	var shell := {"c": Color(.33, .045, .030), "kind": Forge.PAINT, "old": .14, "chips": .05, "edge": .06}
	var rim := {"c": Color(.20, .21, .22), "kind": Forge.PAINT, "old": .2, "chips": .1}
	Figure.box(out.chest, [-6, 0, 5], [6, 9, 7], leather)
	Figure.box(out.chest, [-8, 1, -6], [8, 3, 8], strap)      # belt: the body already fills the middle
	Figure.box(out.chest, [-1, 1, 7], [1, 3, 9], brass)
	Figure.box(out.hips, [-7, -1, 4], [7, 4, 6], leather)
	for n: String in ["L", "R"]:
		var e := 1 if n == "L" else -1
		Figure.box(out.chest, Figure.side(e, 3, 9, 5), Figure.side(e, 4, 13, 6), strap)
		Figure.box(out.chest, Figure.side(e, 3, 8, 7), Figure.side(e, 4, 9, 8), brass)
		Figure.box(out["thigh." + n], [-4, -7, 3], [4, 0, 5], leather)      # split skirt: each half follows its leg
		Figure.box(out["arm." + n], [-3, -8, -3], [3, -5, 3], {"c": who.top, "kind": Forge.RUBBER, "old": .55})
		Figure.box(out["fore." + n], [-3, -4, -3], [3, -1, 3], leather)
		Figure.box(out.head, Figure.side(e, 9, 11, -2), Figure.side(e, 11, 14, 2), rim)      # knobs the mask turns on
	Figure.box(out.head, [-9, 11, -9], [9, 13, -8], strap)
	for q: Array in [[[-7, 15, 6], [7, 17, 11], shell], [[-8, 17, 2], [8, 19, 11], shell], [[-7, 19, -2], [7, 21, 9], shell], [[-5, 21, -3], [5, 22, 6], shell], [[-5, 18, 11], [5, 20, 12], rim], [[-4, 20, 8], [4, 22, 10], rim], [[-3, 21, 8], [3, 22, 11], {"c": Color(.035, .16, .12), "kind": Forge.CLEAN, "old": 0.0}]]: Figure.box(out.head, q[0], q[1], q[2])
