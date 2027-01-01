extends "res://voxel_forge/rig.gd"
## Animals of rigid parts, with any number of legs. Same skeleton and parts as rig.gd; what changes is how it shifts.
##     var r := Beast.new(bones)          # the first bone is the body
##     r.leg(["LeftUpperArm", "LeftLowerArm", "LeftHand"], .25)                      # flat foot: hip, knee, ankle
##     r.leg(["LeftUpperLeg", "LeftLowerLeg", "LeftHock", "LeftFoot"], 0.0)          # on its toes or hoof: hip, knee, hock, toe
##     r.chain(["Neck", "Neck2", "Head"], Vector3(2, 5, 0), .1)                      # neck, tail, trunk or the whole body of a snake
## Which way each joint bends is read from how it was built: leave the knee a little ahead and the elbow a little behind, never in a straight line.
const GAITS := {      # moment at which each foot lands: hind left, front left, hind right, front right
	"walk": [0.0, .25, .5, .75], "trot": [0.0, .5, .5, 0.0], "pace": [0.0, 0.0, .5, .5], "bound": [0.0, .5, .08, .58]}
var legs := []
var chains := []
var duty := .72          # share of the time that a foot is on the ground: .75 or more slow and heavy, .5 trot, less to run
var step := 0.0          # metres that the body advances over a foot. 0: from the length of the legs
var tip := .9            # how much the foot leans when it lifts, in radians: .9 for a foot with ankle, .2 or less for a block
var lift := .16          # how high the foot goes, against the length of the leg
var bob := .018          # up and down of the body
var roll := 1.5          # degrees that the body leans to each side
var bend := 0.0          # degrees that the trunk ("Spine") curves with each step: lizards 12, tortoises 0
var sink := .3           # rest: how much it goes down, against the length of the leg
var pull := {}           # bone: metres that it goes in when hiding. If there is any, it has the clip "hide"
func leg(names: Array, phase: float, way := Vector3.ZERO) -> void: legs.append({"names": names, "phase": phase, "way": way})
## swing: degrees that each bone turns to its sides. lag: delay from one to the next, in cycles. beats: times per cycle
func chain(names: Array, swing: Vector3, lag := .1, beats := 1) -> void: chains.append({"names": names, "swing": swing, "lag": lag, "beats": beats})

func clips() -> Array: return ["idle", "walk"] + (["rest"] if legs else []) + (["hide"] if pull else [])
func tall() -> float:
	var out := 0.0
	for l: Dictionary in legs: out = maxf(out, bones[l.names[0]][1].y - bones[l.names[-1]][1].y)
	return out
func stride() -> float: return step if step > 0.0 else tall() * .5
func build(look: Material, joined := false) -> Node3D:
	var body := super(look, joined)
	var l := []      # what the studio bends to look for holes: [bone, degrees, name]
	for q: Dictionary in legs:
		var a := _rest(q)
		var axis: Vector3 = (a.pole as Vector3).cross(Vector3.DOWN).normalized()      # turning around it takes the knee ahead
		l.append([q.names[0], axis * -30.0, q.names[0]])
		l.append([q.names[1], axis * 45.0, q.names[1]])
		if q.names.size() == 4: l.append([q.names[2], axis * -40.0, q.names[2]])
	for q: Dictionary in chains: for b: String in q.names: l.append([b, Vector3(0, 22, 0), b])
	body.get_node("Skeleton3D").set_meta("bends", l)
	return body
func clip(name: String) -> Animation:
	var a := Animation.new()
	a.length = stride() / (duty * speed) if name == "walk" else {"idle": 4.0, "rest": 5.0, "hide": 5.0}[name]
	a.loop_mode = Animation.LOOP_LINEAR
	var turns := {}
	var shifts := {}
	for i in STEPS + 1:
		var q := beast_pose(name, i / float(STEPS))
		for b: String in bones:
			if not turns.has(b):
				turns[b] = a.add_track(Animation.TYPE_ROTATION_3D)
				a.track_set_path(turns[b], "Skeleton3D:" + b)
				if b == bones.keys()[0] or pull.has(b):
					shifts[b] = a.add_track(Animation.TYPE_POSITION_3D)
					a.track_set_path(shifts[b], "Skeleton3D:" + b)
			a.rotation_track_insert_key(turns[b], a.length * i / STEPS, (q.turn as Dictionary).get(b, Quaternion.IDENTITY))
			if shifts.has(b): a.position_track_insert_key(shifts[b], a.length * i / STEPS, _from(b) + (q.move as Dictionary).get(b, Vector3.ZERO))
	return a
func _from(b: String) -> Vector3: return bones[b][1] - (bones[bones[b][0]][1] if bones[b][0] else Vector3.ZERO)

## Turn and shift of each bone at that moment of the cycle, 0..1
func beast_pose(name: String, t: float) -> Dictionary:
	var w := t * TAU
	var h := tall()
	var base: String = bones.keys()[0]
	var q := {"turn": {}, "move": {}}
	var down := .5 - .5 * cos(w)
	down = smoothstep(.15, .75, down)      # it stays a while at each end
	match name:
		"idle": q.move[base] = Vector3(0, h * .012 * (sin(w) - 1.0), 0)
		"walk":
			q.move[base] = Vector3(0, -h * (.04 + bob * cos(w * 2.0)), 0)
			q.turn[base] = Quaternion.from_euler(Vector3(0, 0, deg_to_rad(roll) * sin(w)))
			if bend and bones.has("Spine"):
				q.turn[base] = Quaternion.from_euler(Vector3(0, deg_to_rad(-bend * .5) * cos(w), deg_to_rad(roll) * sin(w)))
				q.turn["Spine"] = Quaternion.from_euler(Vector3(0, deg_to_rad(bend) * cos(w), 0))
		"rest", "hide": q.move[base] = Vector3(0, -h * sink * down, 0)
	if name == "hide": for b: String in pull: q.move[b] = pull[b] * down
	for c: Dictionary in chains:
		var much: float = {"walk": 1.0, "idle": .45}.get(name, .35 * (1.0 - down))
		for i in c.names.size():
			var a: float = w * c.beats - TAU * c.lag * i
			q.turn[c.names[i]] = Quaternion.from_euler(Vector3(sin(a * 2.0), sin(a), sin(a)) * c.swing * much * PI / 180.0)
	for l: Dictionary in legs:
		var to := Vector3.ZERO
		var toe := 0.0
		if name == "walk":
			var p := fposmod(t - l.phase, 1.0)
			var s := stride()
			if p < duty: to.z = s * (.5 - p / duty)      # on the ground: it goes back at the pace of the body, so it does not slide
			else:
				var u := (p - duty) / (1.0 - duty)
				var e := u * u * (3.0 - 2.0 * u)
				to = Vector3(0, h * lift * sin(PI * u), s * (e - .5))
				toe = sin(PI * u) * (1.0 - u) * tip
		_reach(l, to, toe, q)
	return q
## Where each bone is with those turns
func _where(q: Dictionary) -> Dictionary:
	var out := {}
	for b: String in bones:
		var own := Transform3D(Basis(q.turn.get(b, Quaternion.IDENTITY)), _from(b) + q.move.get(b, Vector3.ZERO))
		out[b] = (out[bones[b][0]] if bones[b][0] else Transform3D()) * own
	return out
func _rest(l: Dictionary) -> Dictionary:
	var h: Vector3 = bones[l.names[0]][1]
	var k: Vector3 = bones[l.names[1]][1]
	var a: Vector3 = bones[l.names[2]][1]
	var line := (a - h).normalized()
	var pole := (k - h) - line * (k - h).dot(line)
	if l.way != Vector3.ZERO: pole = l.way - line * (l.way as Vector3).dot(line)
	assert(pole.length() > .0001, "%s is in a straight line: move it to where it bends, or give way" % l.names[1])
	return {"h": h, "k": k, "a": a, "pole": pole.normalized()}
static func _frame(along: Vector3, n: Vector3) -> Basis: return Basis(along, n.cross(along), n)
## Turns the leg so that its foot goes to its place, moved by to: hip and knee are solved, and the foot keeps its slope
func _reach(l: Dictionary, to: Vector3, toe: float, q: Dictionary) -> void:
	var r := _rest(l)
	var at := _where(q)
	var up: String = bones[l.names[0]][0]
	var hip: Transform3D = at[up]
	var h: Vector3 = hip * _from(l.names[0])
	var slope := Basis(Vector3.RIGHT, toe)
	var end: Vector3 = r.a + to
	if l.names.size() == 4:      # the hock goes where the toe leaves it
		var tip: Vector3 = bones[l.names[3]][1]
		end = tip + to + slope * (r.a - tip)
	var one: float = r.h.distance_to(r.k)
	var two: float = r.k.distance_to(r.a)
	var d := clampf(h.distance_to(end), absf(one - two) + .0005, (one + two) * .9995)
	var line := (end - h).normalized()
	var pole: Vector3 = r.pole - line * (r.pole as Vector3).dot(line)
	pole = pole.normalized()
	var c := clampf((one * one + d * d - two * two) / (2.0 * one * d), -1.0, 1.0)
	var k := h + (line * c + pole * sqrt(1.0 - c * c)) * one
	var a := h + line * d
	var n0: Vector3 = ((r.a - r.h) as Vector3).cross(r.pole).normalized()
	var n := line.cross(pole).normalized()
	var g1 := _frame((k - h).normalized(), n) * _frame((r.k - r.h).normalized(), n0).inverse()
	var g2 := _frame((a - k).normalized(), n) * _frame((r.a - r.k).normalized(), n0).inverse()
	q.turn[l.names[0]] = (hip.basis.inverse() * g1).get_rotation_quaternion()
	q.turn[l.names[1]] = (g1.inverse() * g2).get_rotation_quaternion()
	q.turn[l.names[2]] = (g2.inverse() * slope).get_rotation_quaternion()
	if l.names.size() == 4: q.turn[l.names[3]] = Quaternion.IDENTITY if toe < .01 else (slope.inverse() * Basis(Vector3.RIGHT, toe * .4)).get_rotation_quaternion()
