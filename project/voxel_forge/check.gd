extends SceneTree
## Checks every piece of a library, in each of its states. No display needed:
##   godot --headless --path . -s voxel_forge/check.gd [-- res://my_pieces.gd]      expect PIECES: OK
## The library is a script with `const LIST := {name: {"states": [...], "tris": most, "floor": true}}` and `static func make(name, state) -> Node3D`.
const Overlap := preload("res://voxel_forge/overlap.gd")
const Forge := preload("res://voxel_forge/forge.gd")
## A piece whose code fails halfway may still come out whole to the eye: errors count
class Ear extends Logger:
	var n := 0
	func _log_error(_f: String, _p: String, _l: int, _c: String, _w: String, _e: bool, type: int, _t: Array[ScriptBacktrace]) -> void: n += int(type == ERROR_TYPE_SCRIPT)
var _ear := Ear.new()
func _init() -> void:
	OS.add_logger(_ear)
	_run.call_deferred()
static func library() -> GDScript:
	for a in OS.get_cmdline_user_args(): if a.ends_with(".gd"): return load(a)
	return load("res://demo/pieces.gd")
static func tris(n: Node3D) -> int:
	var t := 0
	for m: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false): t += m.mesh.get_faces().size() / 3
	return t
func _run() -> void:
	var lib := library()
	var bad := 0
	for k: String in lib.LIST: for s: String in lib.LIST[k].states:
		var t := Time.get_ticks_msec()
		var n: Node3D = lib.make(k, s)
		if n == null:
			bad += 1
			print("  BAD %s %s: make() returned nothing" % [k, s])
			continue
		var ms := Time.get_ticks_msec() - t
		root.add_child(n)
		var low := INF
		for m: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false): low = minf(low, (m.global_transform * m.mesh.get_aabb()).position.y)
		var over: Array = await Overlap.new(n).search()
		var many := tris(n)
		var sunk: bool = lib.LIST[k].get("floor", false) and absf(low) > .012
		var wrong: bool = over or many > lib.LIST[k].tris or sunk
		bad += int(wrong)
		print("  %s %-10s %-8s %6d triangles, %4d ms%s%s" % ["BAD" if wrong else "ok ", k, s, many, ms, ", %d flickering faces" % over.size() if over else "", ", lowest point at %.3f m" % low if sunk else ""])
		for p: Dictionary in over.slice(0, 4): print("        %.0f cm2 at %s, facing %s" % [p.cm2, p.at.snappedf(.001), p.n.snappedf(.1)])
		n.free()
	if _ear.n: print("  %d script errors, above" % _ear.n)
	print("PIECES: ", "OK" if bad + _ear.n == 0 else "%d BAD" % maxi(bad, 1))
	quit(int(bad + _ear.n > 0))
