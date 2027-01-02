extends Node
## Gives life to a face made with Rig.face(): it blinks by itself, never at an even pace, and passes from one expression to another.
##     body.get_node("Face").express("smile", 2.0)      # two seconds, and back to its own. 0: until told otherwise
## `during` says which one goes with each movement: {"punch": "angry"}. A blow or a shout can ask for its own at any time
@export var mesh: MeshInstance3D      # exported, so that they stay in a saved scene
@export var during := {}
@export var closed := {}              # how closed each expression already leaves the eyes, 0..1: the blink only adds the rest
var every := Vector2(1.8, 5.5)      # seconds between blinks
var pace := 9.0               # how fast it changes: 9 takes a tenth of a second
var _play: AnimationPlayer
var _asked := ""
var _left := 0.0              # seconds of what was asked; below 0, for ever
var _wait := 1.2
var _blink := -1.0
var _now := {}
const SHUT := [.06, .03, .11]      # closes, holds and opens: closing is the fastest
func _ready() -> void:
	_play = get_parent().get_node_or_null("AnimationPlayer")
	for i in mesh.get_blend_shape_count(): _now[String((mesh.mesh as ArrayMesh).get_blend_shape_name(i))] = 0.0
func express(name: String, seconds := 0.0) -> void:
	assert(name == "" or _now.is_empty() or _now.has(name), "No such expression: " + name)
	_asked = name
	_left = seconds if seconds > 0.0 else -1.0
func blink() -> void: if _blink < 0.0: _blink = 0.0
func _process(dt: float) -> void:
	if _left > 0.0:
		_left -= dt
		if _left <= 0.0: _asked = ""
	var want := _asked
	if not want and _play and _play.is_playing(): want = during.get(_play.current_animation, during.get(String(_play.current_animation).get_slice("_", 0), ""))
	var shut := 0.0
	for k: String in _now:
		if k == "blink": continue
		_now[k] = move_toward(_now[k], float(k == want), dt * pace)
		mesh.set_blend_shape_value(mesh.find_blend_shape_by_name(k), smoothstep(0.0, 1.0, _now[k]))
		shut += closed.get(k, 0.0) * smoothstep(0.0, 1.0, _now[k])
	_wait -= dt
	if _wait <= 0.0:
		blink()
		_wait = .28 if randf() < .15 else randf_range(every.x, every.y)      # now and then, two in a row
	var b := 0.0
	if _blink >= 0.0:
		_blink += dt
		b = minf(1.0, _blink / SHUT[0]) if _blink < SHUT[0] + SHUT[1] else 1.0 - (_blink - SHUT[0] - SHUT[1]) / SHUT[2]
		if b <= 0.0: _blink = -1.0
	if _now.has("blink"): mesh.set_blend_shape_value(mesh.find_blend_shape_by_name("blink"), clampf(b, 0.0, 1.0) * clampf(1.0 - shut, 0.0, 1.0))
