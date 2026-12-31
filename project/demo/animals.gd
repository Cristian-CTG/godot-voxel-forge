extends RefCounted
## Six bodies on the same skeleton maker, to see how anatomy changes the joints and the gait: res://voxel_forge/beast.gd
## They are mannequins: plain bars from joint to joint. Dress them with your own parts.
const Beast := preload("res://voxel_forge/beast.gd")
const LIST := {"dog": {"states": ["parts", "game"]}, "horse": {"states": ["parts", "game"]}, "bird": {"states": ["parts", "game"]},
	"lizard": {"states": ["parts", "game"]}, "beetle": {"states": ["parts", "game"]}, "snake": {"states": ["parts", "game"]}}
const LEG := Color(.80, .55, .30)
const FOOT := Color(.20, .19, .22)
const BODY := Color(.62, .40, .24)
const HEAD := Color(.86, .68, .45)

static func make(kind: String, state: String) -> Node3D:
	var b := {}
	var legs := []      # [names, phase, thickness]
	var chains := []
	var thick := {}      # bone: [half thickness at its start and at its end, where it ends]
	match kind:
		"dog":      # on its toes: hock and wrist high. Knee ahead, hock behind; elbow behind, wrist ahead
			b = {"Hips": ["", Vector3(0, .50, -.22)], "Spine": ["Hips", Vector3(0, .51, -.02)], "Neck": ["Spine", Vector3(0, .54, .24)], "Head": ["Neck", Vector3(0, .69, .36)], "Tail": ["Hips", Vector3(0, .53, -.32)], "Tail2": ["Tail", Vector3(0, .60, -.46)]}
			thick = {"Hips": [.095, .085, Vector3(0, .51, -.02)], "Spine": [.085, .105, Vector3(0, .50, .22)], "Neck": [.07, .055, Vector3(0, .69, .36)], "Head": [.075, .04, Vector3(0, .66, .56)], "Tail": [.03, .024, Vector3(0, .60, -.46)], "Tail2": [.024, .012, Vector3(0, .70, -.55)]}
			_four(b, legs, [Vector3(.085, .46, -.24), Vector3(.09, .29, -.15), Vector3(.09, .15, -.30), Vector3(.09, .035, -.255)], [Vector3(.085, .42, .20), Vector3(.09, .27, .12), Vector3(.09, .11, .165), Vector3(.09, .035, .18)], [.05, .034, .024, .03], [.0, .5, .5, .0])
			chains = [[["Tail", "Tail2"], Vector3(4, 16, 0), .12, 2], [["Neck", "Head"], Vector3(2, 0, 0), .1, 1]]
		"horse":      # on one nail: the same bones, much longer from the hock down
			b = {"Hips": ["", Vector3(0, 1.22, -.55)], "Spine": ["Hips", Vector3(0, 1.20, -.05)], "Neck": ["Spine", Vector3(0, 1.28, .55)], "Head": ["Neck", Vector3(0, 1.75, .92)], "Tail": ["Hips", Vector3(0, 1.28, -.78)], "Tail2": ["Tail", Vector3(0, .95, -.92)]}
			thick = {"Hips": [.23, .22, Vector3(0, 1.20, -.05)], "Spine": [.22, .24, Vector3(0, 1.18, .50)], "Neck": [.17, .10, Vector3(0, 1.75, .92)], "Head": [.12, .07, Vector3(0, 1.48, 1.28)], "Tail": [.05, .06, Vector3(0, .95, -.92)], "Tail2": [.06, .02, Vector3(0, .60, -.96)]}
			_four(b, legs, [Vector3(.15, 1.10, -.58), Vector3(.16, .84, -.42), Vector3(.16, .52, -.72), Vector3(.16, .08, -.66)], [Vector3(.15, 1.02, .46), Vector3(.16, .80, .32), Vector3(.16, .44, .42), Vector3(.16, .08, .43)], [.11, .06, .042, .055], [.0, .25, .5, .75])
			chains = [[["Neck", "Head"], Vector3(3, 0, 0), .06, 1], [["Tail", "Tail2"], Vector3(0, 0, 7), .1, 1]]
		"bird":      # what looks like a knee is the ankle. The real knee is up, by the body
			b = {"Hips": ["", Vector3(0, .34, -.02)], "Neck": ["Hips", Vector3(0, .42, .12)], "Head": ["Neck", Vector3(0, .56, .16)], "Tail": ["Hips", Vector3(0, .36, -.16)],
				"LeftUpperArm": ["Hips", Vector3(.10, .40, .07)], "LeftLowerArm": ["LeftUpperArm", Vector3(.115, .33, -.06)], "RightUpperArm": ["Hips", Vector3(-.10, .40, .07)], "RightLowerArm": ["RightUpperArm", Vector3(-.115, .33, -.06)]}
			thick = {"Hips": [.10, .085, Vector3(0, .38, .09)], "Neck": [.05, .038, Vector3(0, .56, .16)], "Head": [.045, .012, Vector3(0, .55, .27)], "Tail": [.045, .03, Vector3(0, .34, -.30)],
				"LeftUpperArm": [.03, .026, Vector3(.115, .33, -.06)], "LeftLowerArm": [.026, .014, Vector3(.10, .35, -.20)], "RightUpperArm": [.03, .026, Vector3(-.115, .33, -.06)], "RightLowerArm": [.026, .014, Vector3(-.10, .35, -.20)]}
			for s: float in [1, -1]: _leg(b, legs, s, "Leg", "Hips", [Vector3(.055, .30, -.02), Vector3(.06, .235, .05), Vector3(.06, .14, -.045), Vector3(.06, .016, .0)], [.036, .020, .012, .014], 0.0 if s > 0 else .5)
			chains = [[["Neck", "Head"], Vector3(7, 0, 0), .5, 1]]      # the head goes back while the body advances
		"lizard":      # elbows and knees out to the sides, belly low, and the trunk curves to lengthen the step
			b = {"Hips": ["", Vector3(0, .13, -.18)], "Spine": ["Hips", Vector3(0, .13, -.02)], "Neck": ["Spine", Vector3(0, .135, .18)], "Head": ["Neck", Vector3(0, .14, .27)]}
			thick = {"Hips": [.055, .068, Vector3(0, .13, -.02)], "Spine": [.068, .055, Vector3(0, .13, .17)], "Neck": [.045, .042, Vector3(0, .14, .27)], "Head": [.055, .028, Vector3(0, .13, .42)]}
			_line(b, thick, "Tail", "Hips", 5, Vector3(0, .13, -.26), Vector3(0, .05, -.86), .046, .010)
			_four(b, legs, [Vector3(.05, .125, -.18), Vector3(.15, .135, -.15), Vector3(.165, .03, -.17)], [Vector3(.05, .125, .13), Vector3(.14, .135, .10), Vector3(.155, .03, .13)], [.028, .022, .020], [.0, .5, .5, .0])
			chains = [[["Tail1", "Tail2", "Tail3", "Tail4", "Tail5"], Vector3(0, 13, 0), .09, 1], [["Neck", "Head"], Vector3(0, 6, 0), .0, 1]]
		"beetle":      # six: three on the ground at any moment
			b = {"Hips": ["", Vector3(0, .16, 0)], "Head": ["Hips", Vector3(0, .15, .20)], "Back": ["Hips", Vector3(0, .165, -.06)]}
			thick = {"Hips": [.12, .10, Vector3(0, .17, .12)], "Back": [.10, .07, Vector3(0, .16, -.22)], "Head": [.07, .045, Vector3(0, .13, .30)]}
			for i in 3: for s: float in [1, -1]:
				var z: float = [.12, .0, -.12][i]
				var out: float = [.10, .0, -.12][i]
				_leg(b, legs, s, "Leg%d" % (i + 1), "Hips", [Vector3(.08, .13, z), Vector3(.22, .24, z + out * .5), Vector3(.33, .02, z + out)], [.024, .017, .012], 0.0 if (i % 2 == 0) == (s > 0) else .5)
		"snake":      # no legs: a wave that goes from the head to the tail
			b = {"Hips": ["", Vector3(0, .05, .0)]}
			thick = {"Hips": [.055, .055, Vector3(0, .05, .06)]}
			_line(b, thick, "Front", "Hips", 4, Vector3(0, .05, .06), Vector3(0, .05, .50), .055, .036)
			_line(b, thick, "Back", "Hips", 8, Vector3(0, .05, .0), Vector3(0, .05, -.96), .055, .010)
			thick["Front4"] = [.036, .05, Vector3(0, .05, .56)]
			chains = [[["Back1", "Back2", "Back3", "Back4", "Back5", "Back6", "Back7", "Back8"], Vector3(0, 24, 0), .125, 1], [["Front1", "Front2", "Front3", "Front4"], Vector3(0, -24, 0), -.125, 1]]
	var r := Beast.new(b)
	for l: Array in legs: r.leg(l[0], l[1])
	for c: Array in chains: r.chain(c[0], c[1], c[2], c[3])
	var set_up: Dictionary = {"dog": {"duty": .55, "speed": 1.1, "step": .34}, "horse": {"duty": .64, "speed": 1.5, "step": .70, "roll": .8}, "bird": {"duty": .60, "speed": .45, "step": .15, "roll": 3.0},
		"lizard": {"duty": .60, "speed": .55, "step": .15, "bend": 13.0, "bob": .0}, "beetle": {"duty": .56, "speed": .45, "step": .12, "bob": .01, "roll": .6}, "snake": {"step": .5, "speed": .30, "duty": 1.0, "roll": 0.0}}[kind]
	for q: String in set_up: r.set(q, set_up[q])
	for bone: String in thick: r.add(bone, _bar(b[bone][1], thick[bone][2], thick[bone][0], thick[bone][1], HEAD if bone in ["Head", "Front4"] else BODY), bone)
	for l: Array in legs:
		var n: Array = l[0]
		for i in n.size():
			var from: Vector3 = b[n[i]][1]
			var foot: bool = i == n.size() - 1
			var to: Vector3 = Vector3(from.x, from.y * .5, from.z + l[2][i] * 2.2) if foot else b[n[i + 1]][1]
			r.add(n[i], _bar(from, to, l[2][i], l[2][i] * .8 if foot else l[2][i + 1], FOOT if foot else LEG.darkened(.12 * i)), n[i])
	var k := StandardMaterial3D.new()
	k.vertex_color_use_as_albedo = true
	k.roughness = .7
	return r.build(k, state == "game")

static func _leg(b: Dictionary, legs: Array, s: float, name: String, up: String, at: Array, thick: Array, phase: float) -> void:
	var n := []
	var side := "Left" if s > 0 else "Right"
	for i in at.size():
		n.append(side + name + ["Upper", "Lower", "Hock", "Foot"][i if at.size() == 4 or i < 2 else 3])
		b[n[i]] = [n[i - 1] if i else up, at[i] * Vector3(s, 1, 1)]
	legs.append([n, phase, thick])
## phases: hind left, front left, hind right, front right
static func _four(b: Dictionary, legs: Array, hind: Array, front: Array, thick: Array, phases: Array) -> void:
	for s: float in [1, -1]:
		_leg(b, legs, s, "Hind", "Hips", hind, thick, phases[0 if s > 0 else 2])
		_leg(b, legs, s, "Fore", "Spine", front, thick, phases[1 if s > 0 else 3])
static func _line(b: Dictionary, thick: Dictionary, name: String, up: String, n: int, from: Vector3, to: Vector3, r0: float, r1: float) -> void:
	for i in n:
		b["%s%d" % [name, i + 1]] = ["%s%d" % [name, i] if i else up, from.lerp(to, i / float(n))]
		thick["%s%d" % [name, i + 1]] = [lerpf(r0, r1, i / float(n)), lerpf(r0, r1, (i + 1.0) / n), from.lerp(to, (i + 1.0) / n)]
## Bar with a ball at each end, so that no joint opens. Six sides, hard faces
static func _bar(a: Vector3, b: Vector3, ra: float, rb: float, c: Color) -> Mesh:
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	var z := (b - a).normalized()
	var x := z.cross(Vector3.UP if absf(z.y) < .9 else Vector3.BACK).normalized()
	var y := x.cross(z)
	var rings := []      # [along, radius]
	for q: float in [-1.0, -.6]: rings.append([a + z * ra * q, ra * sqrt(1.0 - q * q)])
	rings.append([a, ra])
	rings.append([b, rb])
	for q: float in [.6, 1.0]: rings.append([b + z * rb * q, rb * sqrt(1.0 - q * q)])
	for i in rings.size() - 1: for j in 6:
		var p := []
		for q: Array in [[i, j], [i, j + 1], [i + 1, j + 1], [i + 1, j]]: p.append(rings[q[0]][0] + (x * cos(TAU * (q[1] + .5) / 6.0) + y * sin(TAU * (q[1] + .5) / 6.0)) * rings[q[0]][1])
		for f: Array in [[0, 1, 2], [0, 2, 3]]:
			var no: Vector3 = (p[f[2]] - p[f[0]]).cross(p[f[1]] - p[f[0]])
			if no.length() < 1e-9: continue
			var out := no.dot(p[f[0]] - (a + b) * .5) > 0.0
			for k: int in ([0, 1, 2] if out else [0, 2, 1]):
				t.set_normal((no if out else -no).normalized())
				t.set_color(c.srgb_to_linear())
				t.add_vertex(p[f[k]])
	return t.commit()
