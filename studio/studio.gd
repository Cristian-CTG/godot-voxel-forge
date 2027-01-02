extends SceneTree
## The studio: a Godot that stays open, reloads code without restarting, photographs any 3D thing and says what is wrong with it.
## studio.py starts it and talks to it. Nothing here depends on the voxel kit: it shows any library, scene, script or .glb.
const VIEWS := {"front": Vector3(0, 0, 1), "back": Vector3(0, 0, -1), "right": Vector3(-1, 0, 0), "left": Vector3(1, 0, 0), "top": Vector3(0, 1, 0), "iso": Vector3(.75, .55, 1), "iso_back": Vector3(-.75, .45, -1)}
const PANEL := Vector2i(640, 480)
const HEAD := 34
const LINE := Color(.62, .72, .80, .9)

class Ear extends Logger:
	var lock := Mutex.new()
	var heard: Array[Dictionary] = []
	func _log_error(function: String, file: String, line: int, code: String, why: String, _e: bool, type: int, _t: Array[ScriptBacktrace]) -> void:
		lock.lock()
		heard.append({"in": function, "file": file, "line": line, "what": why if why else code, "warning": type == ERROR_TYPE_WARNING})
		lock.unlock()
	func take() -> Array[Dictionary]:
		lock.lock()
		var l := heard.duplicate()
		heard.clear()
		lock.unlock()
		return l

var _ear := Ear.new()
var _line := StreamPeerTCP.new()
var _text := ""
var _busy := false
var _world := World3D.new()
var _stage := SubViewport.new()      # holds the piece, never drawn
var _lights := Node3D.new()
var _grid := MeshInstance3D.new()
var _env := Environment.new()
var _eyes: Array[SubViewport] = []
var _sheet := SubViewport.new()
var _paper := Control.new()
var _panels: Array = []
var _row: Array = []                  # [name, picture, size] of what goes at the same scale
var _title := ""
var _stamps := {}
var _swapped := false                 # some script was replaced while running: if something fails, a restart may fix it
var _notes: Array = []                # what the voxel kit says about its shapes
var _ground := MeshInstance3D.new()   # receives light in the night view
var _tiny: Array[SubViewport] = []    # small eyes to look from many sides at once
var _mesh: TriangleMesh               # the whole piece, to throw rays at it
var _mesh_faces := PackedVector3Array()
var _mesh_part := PackedInt32Array()  # part of each triangle
var _eye: SubViewport                 # looks through the camera of a reference
var _past := {}                       # what each piece looked like last time

func _init() -> void:
	OS.add_logger(_ear)
	_start.call_deferred()
func _start() -> void:
	RenderingServer.set_debug_generate_wireframes(true)
	root.gui_disable_input = true
	_stage.world_3d = _world
	_stage.render_target_update_mode = SubViewport.UPDATE_DISABLED
	root.add_child(_stage)
	for q: Array in [["background_mode", Environment.BG_COLOR], ["background_color", Color(.19, .205, .225)], ["ambient_light_source", Environment.AMBIENT_SOURCE_COLOR], ["ambient_light_color", Color(.86, .92, 1)], ["ambient_light_energy", .55], ["tonemap_mode", Environment.TONE_MAPPER_AGX], ["tonemap_exposure", 1.0], ["ssao_enabled", true], ["ssao_detail", 0.0]]: _env.set(q[0], q[1])
	for q: Array in [[Vector3(-42, 38, 0), 1.5, Color(1, .95, .87), true], [Vector3(-28, 215, 0), 1.0, Color(.82, .90, 1), false]]:      # the second one keeps the back readable
		var l := DirectionalLight3D.new()
		l.rotation_degrees = q[0]
		l.light_energy = q[1]
		l.light_color = q[2]
		l.shadow_enabled = q[3]
		l.light_specular = .25
		l.shadow_normal_bias = 4.0
		_lights.add_child(l)
	_stage.add_child(_lights)
	_grid.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_stage.add_child(_grid)
	_ground.mesh = PlaneMesh.new()
	_ground.visible = false
	var mud := StandardMaterial3D.new()
	mud.albedo_color = Color(.42, .42, .42)
	_ground.material_override = mud
	_stage.add_child(_ground)
	_sheet.disable_3d = true
	_sheet.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_paper.set_anchors_preset(Control.PRESET_FULL_RECT)
	_paper.draw.connect(_draw_paper)
	_sheet.add_child(_paper)
	root.add_child(_sheet)
	_changed()
	var args := OS.get_cmdline_user_args()
	_line.connect_to_host("127.0.0.1", int(args[0]))
	while _line.get_status() == StreamPeerTCP.STATUS_CONNECTING:
		_line.poll()
		await process_frame
	_say({"hello": OS.get_environment("STUDIO_KEY")})
	process_frame.connect(_listen)

func _say(d: Dictionary) -> void: _line.put_data((JSON.stringify(d) + "\n").to_utf8_buffer())
func _listen() -> void:
	if _busy: return
	_line.poll()
	if _line.get_status() != StreamPeerTCP.STATUS_CONNECTED: return quit()      # whoever opened it is gone
	var n := _line.get_available_bytes()
	if n > 0: _text += (_line.get_data(n)[1] as PackedByteArray).get_string_from_utf8()
	var cut := _text.find("\n")
	if cut < 0:
		OS.delay_msec(12)      # waiting should cost nothing
		return
	var ask: Variant = JSON.parse_string(_text.left(cut))
	_text = _text.substr(cut + 1)
	_busy = true
	_ear.take()
	var out: Dictionary = await call({"trace": &"_trace", "compare": &"_compare", "look": &"_look", "match": &"_match", "shots": &"_shots", "cells": &"_cells", "boxes": &"_boxes", "mesh": &"_mesh_out", "neutral": &"_neutral", "cubed": &"_cubed"}.get(ask.get("op", "show"), &"_show"), ask)
	out.id = ask.id
	out.swapped = _swapped
	_say(out)
	_busy = false

# --- fresh code ---------------------------------------------------------------------------------------------------------
## Replaces, in place, the scripts and shaders that changed on disk
func _changed() -> void:
	var first := _stamps.is_empty()
	var todo := ["res://"]
	while todo:
		var at: String = todo.pop_back()
		if FileAccess.file_exists(at.path_join(".gdignore")): continue
		for d in DirAccess.get_directories_at(at): if not d.begins_with("."): todo.append(at.path_join(d))
		for f in DirAccess.get_files_at(at):
			if not f.get_extension() in ["gd", "gdshader", "gdshaderinc"]: continue
			var p := at.path_join(f)
			var stamp := FileAccess.get_md5(p)
			var was: String = _stamps.get(p, "")
			_stamps[p] = stamp
			if first or was == stamp or not ResourceLoader.has_cached(p): continue
			var r := ResourceLoader.load(p)
			_swapped = true
			if r is GDScript:
				r.source_code = FileAccess.get_file_as_string(p)
				if r.reload(false) == ERR_ALREADY_IN_USE: r.reload(true)
			elif r is Shader or r is ShaderInclude: r.code = FileAccess.get_file_as_string(p)
func _path(p: String) -> String:
	if p.begins_with("res://") or p.is_absolute_path(): return p
	return "res://" + p
## How many triangles each kind of thing takes, by how modest the machines are that the game must run on: budget, mid, flagship.
## The game says which with `const BUDGET := "budget"` in the library, or {"budget": "budget"} in res://voxel_forge.json
const TIERS := ["budget", "mid", "flagship"]
const BUDGETS := {
	"hero": ["hero character", [[5000, 10000], [10000, 20000], [20000, 30000]]],
	"secondary": ["secondary character", [[1000, 3000], [3000, 5000], [5000, 10000]]],
	"npc": ["crowd character", [[300, 500], [500, 1000], [1000, 2000]]],
	"small": ["small prop", [[50, 150], [100, 300], [200, 500]]],
	"prop": ["medium prop", [[200, 1000], [500, 2000], [1000, 4000]]],
	"vehicle": ["vehicle", [[1500, 4000], [3500, 8000], [6000, 18000]]],
	"set": ["set piece", [[1000, 5000], [2000, 8000], [5000, 10000]]],
	"background": ["background piece", [[100, 500], [300, 1500], [500, 2500]]],
}
func _tier() -> String:
	var d: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://voxel_forge.json")) if FileAccess.file_exists("res://voxel_forge.json") else null
	return str(d.get("budget", "")) if d is Dictionary else ""
## What a library says of a piece. A game that already had its list as rows (`"lamp": ["Wall lamp", "Lamps", ["on", "off"]]`)
## is read too: its states are the first list of words in the row.
func _facts(row: Variant) -> Dictionary:
	if row is Dictionary: return row
	if row is Array:
		for v: Variant in row:
			if v is Array and not v.is_empty() and v.all(func(q: Variant) -> bool: return q is String): return {"states": v}
	return {}


## [node, list of pieces, error]
func _open(ask: Dictionary) -> Array:
	var p := _path(ask.target)
	if not FileAccess.file_exists(p): return [null, [], "File not found: %s" % p]
	match p.get_extension():
		"gd":
			var s := GDScript.new()      # a new copy each time: its static variables start clean
			s.source_code = FileAccess.get_file_as_string(p)
			if s.reload() != OK: return [null, [], "The script does not compile"]
			var known: Dictionary = {}
			var listed: Variant = s.get_script_constant_map().get("LIST", {})
			if listed is Dictionary and s.get_script_method_list().any(func(m: Dictionary) -> bool: return m.name == "make"):
				var tier: Variant = s.get_script_constant_map().get("BUDGET", null)
				for k: Variant in listed:
					known[str(k)] = _facts(listed[k]).duplicate()
					if tier is String: known[str(k)]["tier"] = tier
			if known:
				var l := []
				for k: String in known: for q: String in known[k].get("states", [""]): l.append([k, q, known[k]])
				if ask.get("piece", ""):
					l = l.filter(func(q: Array) -> bool: return q[0] == ask.piece and (not ask.get("state", "") or q[1] == ask.state))
					if l.is_empty(): return [null, [], "No piece '%s' with state '%s'. There are: %s" % [ask.piece, ask.get("state", ""), ", ".join(known.keys().map(func(k: String) -> String: return "%s (%s)" % [k, ", ".join(known[k].get("states", ["-"]))]))]]
				return [s, l, ""]
			if ClassDB.is_parent_class(s.get_instance_base_type(), "Node3D"): return [s.new(), [], ""]
			return [null, [], "%s has neither a LIST constant with static make(name, state) nor extends Node3D" % p]
		"tscn", "scn":
			var s: PackedScene = ResourceLoader.load(p, "", ResourceLoader.CACHE_MODE_REPLACE)
			var n: Node = s.instantiate() if s else null
			return [n, [], ""] if n is Node3D else [null, [], "The root of the scene is not a Node3D"]
		"glb", "gltf":
			var d := GLTFDocument.new()
			var st := GLTFState.new()
			if d.append_from_file(ProjectSettings.globalize_path(p), st) != OK: return [null, [], "The model could not be read"]
			var made := d.generate_scene(st)
			# a drawing is seen as a drawing. The kit is next to this file, and not always in the game
			if made: load((get_script() as Script).resource_path.get_base_dir().path_join("../project/voxel_forge/toon.gd").simplify_path()).dress(made)
			return [made, [], ""]
		"tres", "res", "obj", "mesh":
			var m := ResourceLoader.load(p, "", ResourceLoader.CACHE_MODE_REPLACE)
			if m is Mesh:
				var o := MeshInstance3D.new()
				o.mesh = m
				return [o, [], ""]
	return [null, [], "Cannot show .%s. Use a library or Node3D script (.gd), a scene (.tscn), a model (.glb, .gltf) or a mesh (.tres, .res)" % p.get_extension()]

# --- one request --------------------------------------------------------------------------------------------------------
func _show(ask: Dictionary) -> Dictionary:
	_changed()
	var got := _open(ask)
	if got[2]: return _fail(got[2], ask)
	if got[1].size() > 1 and not ask.get("piece", ""): return await _all(ask, got[0], got[1])
	var t := Time.get_ticks_usec()
	var n: Node3D
	var facts := {}
	var say := (ask.target as String).get_file()
	var kit: GDScript = load("res://voxel_forge/forge.gd") if ResourceLoader.has_cached("res://voxel_forge/forge.gd") else null
	if kit: kit.notes = []
	if got[1]:
		var q: Array = got[1][0]
		facts = q[2]
		say = "%s %s" % [q[0], q[1]]
		n = got[0].make(q[0], q[1])
	else: n = got[0]
	var ms := (Time.get_ticks_usec() - t) / 1000.0
	_notes = kit.notes if kit else []
	if kit: kit.notes = null
	if n == null: return _fail("make() returned nothing", ask)
	for k: String in ask.get("set", {}): n.set_indexed(k, ask.set[k])
	_stage.add_child(n)
	await process_frame
	var lack := _only(n, ask)
	if lack:
		n.free()
		return _fail(lack, ask)
	for i in ceili(float(ask.get("after", 0.0)) * 60): await process_frame
	var see := _measure(n)
	if see.parts.is_empty():
		n.free()
		return _fail("There is nothing to see: no mesh was found", ask)
	var mats := _materials(see)
	var lines := []
	var marks := []
	await _judge(n, see, facts, lines, marks)
	var id := "%s|%s" % [ask.target, say]
	var was: Dictionary = _past.get(id, {})
	var view: String = ask.get("view", "sheet")
	var own: bool = ask.get("light", "") == "own" or ask.get("light", "") != "studio" and not n.find_children("*", "WorldEnvironment", true, false).is_empty()
	_lights.visible = not own
	_floor(see.box)
	if ask.get("view", "") == "camera": _grid.visible = false
	_title = "%s   %s" % [say, _size(see.box.size)]
	var night: bool = ask.get("light", "") == "night"
	if night:
		_lights.visible = false
		_env.ambient_light_energy = .05
		_env.background_color = Color(.012, .014, .02)
		_ground.visible = true
		(_ground.mesh as PlaneMesh).size = Vector2.ONE * see.box.size.length() * 5.0
		_ground.position = Vector3(see.box.get_center().x, see.box.position.y - .002, see.box.get_center().z)
		_grid.visible = false
	if ask.get("focus") is String:
		var hit: Array = see.named.filter(func(q: Array) -> bool: return (q[0] as String).begins_with(ask.focus))
		if hit.is_empty():
			n.free()
			return _fail("No part called '%s'. There are: %s" % [ask.focus, ", ".join(see.named.slice(0, 40).map(func(q: Array) -> String: return q[0]))], ask)
		var hb: AABB = hit[0][1]
		var hc := hb.get_center()
		ask.focus = [hc.x, hc.y, hc.z, maxf(.02, hb.size.length() * .6)]
	var one := {"mode": ask.get("mode", "shaded"), "own": own, "marks": marks, "focus": ask.get("focus", []), "box": see.box}
	var list := []
	if ask.get("clip", ""):
		var got_it := await _photo_clip(n, ask, one, lines)
		if got_it.is_empty():
			n.free()
			return _fail(lines[-1], ask)
		list = got_it
	elif ask.get("times", []):
		var done := 0.0
		for s: float in ask.times:
			for i in roundi(maxf(0.0, s - done) * 60): await process_frame
			done = maxf(done, s)
			var shot := await _photo([[view if VIEWS.has(view) else "iso", one]])
			list.append({"name": "%.2f s" % s, "image": shot[0].image})
	elif view == "before":
		if was.is_empty(): lines.append("No earlier version of this piece in this session: showing it alone.")
		for v: String in ["front", "iso"]:
			if was: list.append({"name": "BEFORE, " + v, "image": was[v]})
			list.append_array(await _photo([[v, one]]))
			list[-1].name = "NOW, " + v
	elif view == "parts": list = await _photo_parts(n, see, one, lines)
	elif view == "weight":
		_weights(see, lines)
		var lined := one.duplicate()
		lined.mode = "wire"
		list = await _photo([["front", lined], ["iso", lined], ["front", one], ["iso", one]])
	elif view == "lighter":      # the piece as it is and with its faces joined, side by side
		var as_is := await _photo([["front", one], ["iso", one]])
		var L: GDScript = load(get_script().resource_path.get_base_dir().path_join("../project/voxel_forge/lighten.gd"))
		L.bin = ProjectSettings.globalize_path(get_script().resource_path.get_base_dir().path_join("../native/lighten/target/release/lighten")).simplify_path()
		if L.program() == "":
			n.free()
			return _fail("view lighter needs native/lighten built, and there is no program at %s. Once: cargo build --release in %s" % [L.bin, L.bin.get_base_dir().get_base_dir().get_base_dir()], ask)
		var less: Array = L.node(n, float(ask.get("smooth", 0.0)), float(ask.get("uv", 0.0)))
		await process_frame
		var lighter := await _photo([["front", one], ["iso", one]])
		for i in 2:
			as_is[i].name = "AS IT IS, " + as_is[i].name
			lighter[i].name = "LIGHTER, " + lighter[i].name
			list.append_array([as_is[i], lighter[i]])
		if less[1] == 0: lines.append("ERROR-LIGHT " + "; ".join(less[2]))
		else:
			lines.append("Lighter: %d triangles -> %d (%d %% less), joining flat neighbours that look the same%s. The iso picture changes %.1f %%" % [less[0], less[1], roundi(100.0 - less[1] * 100.0 / maxi(1, less[0])), " and whose faces lean up to %s degrees apart" % str(ask.smooth) if float(ask.get("smooth", 0.0)) > 0.0 else "", _differs(as_is[1].image, lighter[1].image)])
			lines.append("  It is an offline step: bake the lighter mesh (ResourceSaver) and load that in the game. Round shapes need \"smooth\" (up to 50) and \"uv\" (.08): try, and look at the two pictures")
	elif view == "read": list = await _photo_read(see, one)
	elif view == "joints":
		list = await _photo_joints(n, facts, one, lines)
		if list.is_empty():
			n.free()
			return _fail(lines[-1], ask)
	elif view == "sheet": list = await _photo([["front", one], ["right" if ask.get("side", "") == "right" else "left", one], ["back", one], ["iso", one]] + ([["top", one]] if ask.get("top", false) else []))
	elif view == "camera":
		var cams := n.find_children("*", "Camera3D", true, false)
		if cams.is_empty():
			n.free()
			return _fail("The scene has no Camera3D: use another view", ask)
		one.camera = cams[0]
		for c: Camera3D in cams: if c.current: one.camera = c
		list = await _photo([["camera", one]])
	else: list = await _photo([[view, one]])
	if ask.get("reference", ""):
		var ref := Image.load_from_file(ProjectSettings.globalize_path(_path(ask.reference)))
		if ref: list.append({"name": "REFERENCE", "image": ref})
		else: lines.append("The reference could not be read: %s" % ask.reference)
	if night:
		_env.ambient_light_energy = .55
		_env.background_color = Color(.19, .205, .225)
		_ground.visible = false
	# keep what the next request will compare with
	var now := {"size": see.box.size, "tris": see.tris}
	if view in ["sheet", "before"]:
		for q: Dictionary in list: for v: String in ["front", "iso"]: if q.name in [v, "NOW, " + v]: now[v] = q.image
	else: for v: String in ["front", "iso"]: if was.has(v): now[v] = was[v]
	if now.has("front"): _past[id] = now
	if was:
		var d := []
		if not (was.size as Vector3).is_equal_approx(now.size): d.append("size %s -> %s" % [_size(was.size), _size(now.size)])
		if was.tris != now.tris: d.append("triangles %d -> %d" % [was.tris, now.tris])
		if now.has("iso") and was.has("iso") and view in ["sheet", "before"]: d.append("%.1f %% of the picture" % _differs(was.iso, now.iso))
		lines.append("Since last time: " + ("; ".join(d) if d else "nothing measurable changed"))
	if view != "parts": _relations(see, lines)
	var i := 0
	for q: String in facts.get("must", []):
		i += 1
		if i == 1: lines.append("LOOK and answer yes or no, saying where you see it. A no, or a doubt, is something to fix:")
		lines.append("  %d. %s" % [i, q])
	n.queue_free()
	await process_frame
	var err := _errors(ask)
	if not await _print(list, ask): err.append("The picture could not be saved")
	var bad: int = err.size() + marks.size() + int(see.get("bad", 0))
	return {"ok": err.is_empty(), "image": ask.out, "text": "\n".join(["%s: %s%s" % [say, "OK" if bad == 0 else "%d TO FIX" % bad, ", %d TO DECIDE" % see.doubts if see.get("doubts", 0) else ""]] + err.map(func(s: String) -> String: return "ERROR " + s) + ["%s, %d triangles, %d meshes, %d materials, built in %.0f ms" % [_size(see.box.size), see.tris, see.parts.size(), mats, ms], "From %s to %s" % [_v(see.box.position), _v(see.box.end)]] + lines)}
static func _materials(see: Dictionary) -> int:
	var l := {}
	for p: Array in see.parts: if p[0] is MeshInstance3D: for i in p[0].mesh.get_surface_count(): l[p[0].get_active_material(i)] = true
	return l.size()
## Every piece of a library, small, in one picture. Below, all of them at the same scale
func _all(ask: Dictionary, lib: GDScript, l: Array) -> Dictionary:
	var list := []
	var lines := []
	var bad := 0
	var row := []
	var doubts := 0
	var cubes := {}      # piece: size of most of its cubes
	_lights.visible = true
	for q: Array in l:
		_ear.lock.lock()
		var before := _ear.heard.size()
		_ear.lock.unlock()
		var n: Node3D = lib.make(q[0], q[1])
		if n == null: continue
		_stage.add_child(n)
		await process_frame
		var see := _measure(n)
		if see.parts:
			var notes := []
			var marks := []
			await _judge(n, see, q[2], notes, marks)
			_relations(see, [])
			doubts += int(see.get("doubts", 0) > 0)
			if see.get("grain", {}).has("cubes"): cubes[q[0]] = see.grain.cubes[0][0]
			var wrong: bool = marks or see.get("bad", 0) or _ear.heard.slice(before).any(func(e: Dictionary) -> bool: return not e.warning)
			bad += int(wrong)
			_floor(see.box)
			if list.size() < 24:
				var shot := await _photo([["iso", {"mode": ask.get("mode", "shaded"), "own": false, "marks": marks, "focus": [], "box": see.box}]])
				list.append({"name": "%s %s" % [q[0], q[1]], "image": shot[0].image, "wrong": wrong})
			if row.size() < 16 and not row.any(func(o: Array) -> bool: return o[0] == q[0]):
				_grid.visible = false
				var flat: Dictionary = (await _photo([["front", {"mode": "shaded", "own": false, "marks": [], "focus": [], "box": see.box}]]))[0]
				var pic: Vector2 = Vector2(see.box.size.x, see.box.size.y) * flat.scale
				var at := (Vector2(PANEL) - pic) * .5
				var cut: Image = flat.image.get_region(Rect2i(Vector2i(at.floor()), Vector2i(pic.ceil()).maxi(2)))
				row.append([q[0], ImageTexture.create_from_image(cut), see.box.size])
			lines.append("%s %-12s %-8s %s, %d triangles%s%s" % ["BAD" if wrong else "ok ", q[0], q[1], _size(see.box.size), see.tris, ", %d TO DECIDE" % see.doubts if see.get("doubts", 0) else "", "".join(notes.filter(func(s: String) -> bool: return s.begins_with("FIX")).map(func(s: String) -> String: return "\n      " + s))])
		n.queue_free()
		await process_frame
	_title = (ask.target as String).get_file()
	var err := _errors(ask)
	_row = row
	var usual := 0.0
	var most := 0
	for k: String in cubes:
		var n: int = cubes.values().filter(func(x: float) -> bool: return maxf(x, cubes[k]) < minf(x, cubes[k]) * 1.13).size()
		if n > most:
			most = n
			usual = cubes[k]
	var strange := cubes.keys().filter(func(k: String) -> bool: return maxf(usual, cubes[k]) >= minf(usual, cubes[k]) * 1.13 and absf(usual / cubes[k] - 2.0) > .25)
	if strange and most > 1: lines.append("Note: uneven detail: most pieces have cubes of %s (%d of %d), and these not: %s. One size for the whole set, and half of it for small pieces, looks like one style" % [_cm(usual), most, cubes.size(), ", ".join(strange.map(func(k: String) -> String: return "%s %s" % [k, _cm(cubes[k])]))])
	await _print(list, ask)
	_row = []
	return {"ok": err.is_empty(), "image": ask.out, "text": "\n".join(["%d pieces: %s%s" % [l.size(), "OK" if bad == 0 and err.is_empty() else "%d TO FIX" % maxi(bad, 1), ", %d with something TO DECIDE: show them one by one" % doubts if doubts else ""]] + err.map(func(s: String) -> String: return "ERROR " + s) + lines + (["Only the first 24 are in the picture."] if l.size() > 24 else []))}
func _fail(why: String, ask: Dictionary) -> Dictionary:
	return {"ok": false, "text": "\n".join([why] + _errors(ask).map(func(s: String) -> String: return "ERROR " + s))}
func _errors(ask: Dictionary) -> Array:
	var l := []
	for e in _ear.take():
		if e.warning or "RID" in e.what: continue
		var file: String = _path(ask.target) if (e.file as String).begins_with("gdscript://") else e.file
		if not file.get_extension() in ["gd", "gdshader", "gdshaderinc", "tscn"] and l.size() > 0: continue      # the engine repeating what a script already said
		var s := "%s:%d in %s: %s" % [file, e.line, e["in"], e.what]
		if not s in l: l.append(s)
	return l.slice(0, 8)

# --- measuring ----------------------------------------------------------------------------------------------------------
## Triangles of a mesh that follows a skeleton, where its bones are now
static func _worn(o: MeshInstance3D) -> PackedVector3Array:
	var sk: Skeleton3D = o.get_node(o.skeleton)
	var to := []
	for i in o.skin.get_bind_count():
		var b := o.skin.get_bind_bone(i)
		if b < 0: b = sk.find_bone(o.skin.get_bind_name(i))
		to.append(sk.global_transform * sk.get_bone_global_pose(b) * o.skin.get_bind_pose(i))
	var out := PackedVector3Array()
	for s in o.mesh.get_surface_count():
		var ar := o.mesh.surface_get_arrays(s)
		var v: PackedVector3Array = ar[Mesh.ARRAY_VERTEX]
		var who: Variant = ar[Mesh.ARRAY_BONES]
		var much: Variant = ar[Mesh.ARRAY_WEIGHTS]
		var now := PackedVector3Array()
		now.resize(v.size())
		var k: int = who.size() / v.size() if who else 0
		for i in v.size():
			if k == 0:
				now[i] = o.global_transform * v[i]
				continue
			var p := Vector3.ZERO
			for j in k: if much[i * k + j] > 0.0: p += (to[who[i * k + j]] * v[i]) * much[i * k + j]
			now[i] = p
		if ar[Mesh.ARRAY_INDEX]: for i: int in ar[Mesh.ARRAY_INDEX]: out.append(now[i])
		else: out.append_array(now)
	return out
func _measure(n: Node3D) -> Dictionary:
	var out := {"parts": [], "tris": 0, "box": AABB(), "root": n}
	for o: Node in [n] + n.find_children("*", "GeometryInstance3D", true, false):
		var m: Mesh
		var at := Transform3D()
		if o is MeshInstance3D and o.is_visible_in_tree(): m = o.mesh
		elif o is CSGShape3D and o.is_root_shape() and o.is_visible_in_tree(): m = o.bake_static_mesh()
		if m == null or m.get_surface_count() == 0: continue
		at = o.global_transform
		var faces: PackedVector3Array = _worn(o) if o is MeshInstance3D and o.skin and o.get_node_or_null(o.skeleton) is Skeleton3D else at * m.get_faces()
		if faces.is_empty(): continue
		var b := AABB(faces[0], Vector3.ZERO)
		for v in faces: b = b.expand(v)
		out.box = b if out.parts.is_empty() else out.box.merge(b)
		out.tris += faces.size() / 3
		out.parts.append([o, faces])
	return out
func _judge(n: Node3D, see: Dictionary, facts: Dictionary, lines: Array, marks: Array) -> void:
	see.bad = 0
	see.doubts = 0
	if see.tris < 60000:
		var o: Object = load(get_script().resource_path.get_base_dir().path_join("../project/voxel_forge/overlap.gd")).new(n)
		var over: Array = await o.search()
		for p: Dictionary in over.slice(0, 9):
			marks.append([p.at, p.n])
			lines.append("FIX %d: two faces flicker, %.0f cm2 at %s, facing %s. Leave 4 mm between them or bury one%s" % [marks.size(), p.cm2, _v(p.at), _v(p.n), _whose(p)])
	if facts.has("tris") and see.tris > facts.tris:
		see.bad += 1
		lines.append("FIX: %d triangles, and its limit is %d" % [see.tris, facts.tris])
	if facts.get("floor", false) and absf(see.box.position.y) > .012:
		see.bad += 1
		lines.append("FIX: it should stand on the ground, and its lowest point is at %.3f m" % see.box.position.y)
	for part: Array in see.parts:      # turned inside out: only the inner side is drawn
		var o: Node3D = part[0]
		var f: PackedVector3Array = part[1]
		var box := AABB(f[0], Vector3.ZERO)
		var fill := 0.0
		for v in f: box = box.expand(v)
		var c := box.get_center()
		for i in range(0, f.size(), 3): fill -= (f[i] - c).dot((f[i + 1] - c).cross(f[i + 2] - c)) / 6.0
		var k: Material = o.get_active_material(0) if o is MeshInstance3D else null
		if fill < box.get_volume() * -.05 and not (k is BaseMaterial3D and k.cull_mode != BaseMaterial3D.CULL_BACK) and not (k and k.get_meta("extras", {}) is Dictionary and k.get_meta("extras", {}).has("toon")):
			see.bad += 1
			lines.append("FIX: the faces around %s look inwards (%s). Reverse the order of their corners, or its Basis is mirrored (negative determinant): swap one of its axes" % [_v(c), o.name])
	if facts.has("size"):
		var want := Vector3(facts.size[0], facts.size[1], facts.size[2]) if facts.size is Array else facts.size as Vector3
		var off := []
		for ax in 3: if want[ax] > 0.0 and absf(see.box.size[ax] - want[ax]) > want[ax] * .03: off.append("%s %.3f m, wanted %.3f" % [["wide", "tall", "deep"][ax], see.box.size[ax], want[ax]])
		if off:
			see.bad += 1
			lines.append("FIX: size: " + "; ".join(off))
	see.named = _named(see)
	for w: String in ([] if _joined(see) else facts.get("parts", [])): if not see.named.any(func(q: Array) -> bool: return (q[0] as String).begins_with(w)):
		see.bad += 1
		lines.append("FIX: the part '%s' is in the brief and not in the piece. Names of the nodes with a mesh count, by their start%s" % [w, "; '%s' exists, but it only groups others" % w if (see.root as Node).find_children(w + "*", "Node3D", true, false).any(func(o: Node) -> bool: return not o is GeometryInstance3D) else ""])
	if facts.get("mirror", false):
		var ax := 2 if str(facts.mirror) == "z" else 0      # true: left and right are equal. "z": front and back
		var c := (see.box as AABB).get_center()[ax]
		for q: Array in see.named:
			var b: AABB = q[1]
			var there := b
			there.position[ax] = 2.0 * c - b.end[ax]
			if absf(b.get_center()[ax] - c) > b.size[ax] * .02 + .002 and not see.named.any(func(o: Array) -> bool: return _far(o[1], there) < .004):
				see.bad += 1
				lines.append("FIX: '%s' has no equal on the other side, and the brief says it is symmetric" % q[0])
	see.opens = facts.get("open", false)      # a part of an assembly: open where the next part closes it
	await _geometry(see, lines, marks)
	if not facts.get("mixed", false): _grain(see, lines)
	if see.parts.size() > 60: lines.append("Note: %d meshes are drawn one by one. Before using this piece many times, join what does not move: guide(optimize)" % see.parts.size())
	_weight(see, lines)
	_budget(see, facts, lines)
	var loose := _chunks(see)
	if loose.size() > 1:
		lines.append("Note: %d separate chunks. The small ones are around %s. Fine if intended, wrong if something should be holding them" % [loose.size(), ", ".join(loose.slice(1, 5).map(func(q: Array) -> String: return _v(q[1])))])
# --- weight: what is modelled and could be drawn -----------------------------------------------------------------------------
## Small shapes that lie on a larger surface (bolts, ribs, plates, switches) cost triangles and hardly change the outline:
## seen from where the game is played, they read the same drawn on that surface, with colour and normals.
## see.drawn = [triangles that could be drawn, shapes, how near the surface, [[triangles, box], ...] heaviest first]
## The budget of the game. Almost every model is loose parts put together: each part is judged on its own, equal ones once, and the whole only adds them up
func _budget(see: Dictionary, facts: Dictionary, lines: Array) -> void:
	var tier := TIERS.find(str(facts.get("tier", _tier())))
	if tier < 0 or facts.has("tris"): return
	var kind := str(facts.get("class", ""))
	var guessed := not BUDGETS.has(kind)
	if guessed:
		var long: float = see.box.get_longest_axis_size()
		kind = "small" if long < .4 else ("prop" if long < 2.5 else "set")
	var r: Array = BUDGETS[kind][1][tier]
	var what := "a %s on the '%s' budget" % [BUDGETS[kind][0], TIERS[tier]]
	var rows := _kinds(see)
	var many := (see.shapes as Array).size()
	if facts.get("joins") is Dictionary:
		var parts := []
		for k: Variant in facts.joins: parts.append("%s x %d" % [k, facts.joins[k]])
		lines.append("Budget: an assembly of %s, %d triangles in all. Each part is judged on its own: show them one by one" % [", ".join(parts), see.tris])
	elif many < 2:      # one piece: the whole is the part
		if see.tris > r[1]:
			see.doubts += 1
			lines.append("DECIDE: %d triangles, and %s takes %d to %d%s. Model the outline and draw the rest: guide(light)" % [see.tris, what, r[0], r[1], " (taken as that by its size: say another with \"class\")" if guessed else ""])
		else: lines.append("Budget: within the %d to %d of %s" % [r[0], r[1], what])
	else:
		var top := func(q: Array) -> int:      # a part has the budget of its own size, never more than the whole's
			var l: float = (q[3] as Vector3)[(q[3] as Vector3).max_axis_index()]
			return mini(r[1], BUDGETS["small" if l < .4 else ("prop" if l < 2.5 else "set")][1][tier][1])
		var over := rows.filter(func(q: Array) -> bool: return q[2] > top.call(q))
		var tops := "%d under 40 cm, %d the larger ones" % [BUDGETS.small[1][tier][1], r[1]] if r[1] > BUDGETS.small[1][tier][1] else str(r[1])
		var head := "%d loose parts of %d kinds, %d triangles in all" % [many, rows.size(), see.tris]
		if over.is_empty():
			lines.append("Budget: %s; each part is within its own (%s, as %s)%s" % [head, tops, what, "" if see.tris <= r[1] else ". The whole is %.1f times the %d of one piece: every copy in a room counts toward the triangles of the scene" % [see.tris / float(r[1]), r[1]]])
		else:
			see.doubts += 1
			var said := []
			var sum := 0
			for q: Array in over: sum += q[1]
			for q: Array in over.slice(0, 5):
				var b: AABB = q[4]
				said.append("%s%d triangles (takes %d), %s, around %s%s" % ["%d x " % q[0] if q[0] > 1 else "", q[2], top.call(q), _size(q[3]), _v(b.get_center()), _shape_of(b)])
			lines.append("DECIDE: %s. %d kind%s of part, %d triangles between them, over the budget of a part of that size on '%s' (%s%s): %s%s. Make each of those again on its own, outline modelled and the rest drawn, measure it alone and join it back: guide(light)" % [head, over.size(), "" if over.size() == 1 else "s", sum, TIERS[tier], tops, "; the whole taken as %s by its size: say another with \"class\"" % BUDGETS[kind][0] if guessed else "", "; ".join(said), "" if over.size() <= 5 else "; and %d more" % (over.size() - 5)])
## The loose parts of a piece, equal ones together, heaviest kind first: [how many, triangles of all, triangles of one, size, where the first is]
func _kinds(see: Dictionary) -> Array:
	var kinds := {}
	for q: Array in see.shapes:
		var b: AABB = q[1]
		var l := [b.size.x, b.size.y, b.size.z]
		l.sort()
		var key: Variant = null      # equal: as many triangles, and sides that the eye does not tell apart
		for k: Array in kinds: if k[0] == q[0] and absf(k[1][0] - l[0]) < maxf(.003, l[2] * .12) and absf(k[1][1] - l[1]) < maxf(.003, l[2] * .12) and absf(k[1][2] - l[2]) < maxf(.003, l[2] * .12):
			key = k
			break
		if key == null:
			key = [q[0], l]
			kinds[key] = [0, 0, q[0], b.size, b]
		kinds[key][0] += 1
		kinds[key][1] += q[0]
	var rows := kinds.values()
	rows.sort_custom(func(a: Array, b: Array) -> bool: return a[1] > b[1])
	return rows
func _weight(see: Dictionary, lines: Array) -> void:
	see.drawn = [0, 0, 0.0, []]
	see.shapes = []
	if see.tris < 300 or see.tris > 60000: return
	var f := PackedVector3Array()
	for part: Array in see.parts: f.append_array(part[1])
	var n := f.size() / 3
	var up := PackedInt32Array()      # triangles that share a corner are one shape
	up.resize(n)
	for t in n: up[t] = t
	var find := func(t: int) -> int:
		while up[t] != t:
			up[t] = up[up[t]]
			t = up[t]
		return t
	var met := {}
	for t in n: for k in 3:
		var key := Vector3i((f[t * 3 + k] / .0005).round())
		if met.has(key): up[find.call(t)] = find.call(met[key])
		else: met[key] = t
	var shapes := {}      # root: [triangles, box, its triangles]
	for t in n:
		var r: int = find.call(t)
		if not shapes.has(r): shapes[r] = [0, AABB(f[t * 3], Vector3.ZERO), []]
		var q: Array = shapes[r]
		q[0] += 1
		for k in 3: q[1] = (q[1] as AABB).expand(f[t * 3 + k])
		(q[2] as Array).append(t)
	var every := shapes.values().map(func(q: Array) -> Array: return [q[0], q[1]])
	every.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0])
	see.shapes = every
	if shapes.size() < 2: return
	var long: float = (see.box as AABB).get_longest_axis_size()
	var near := clampf(long * .04, .008, .05)
	var body := PackedVector3Array()
	var small := []
	for q: Array in shapes.values():
		if (q[1] as AABB).get_longest_axis_size() >= long * .25: for t: int in q[2]: for k in 3: body.append(f[t * 3 + k])
		else: small.append(q)
	if body.is_empty() or small.is_empty(): return
	var wall := TriangleMesh.new()
	wall.create_from_faces(body)
	var found := []
	for q: Array in small:
		var ts: Array = q[2]
		var step := maxi(1, ts.size() * 3 / 48)
		var tried := 0
		var close := 0
		for i in range(0, ts.size() * 3, step):
			var p := f[ts[i / 3] * 3 + i % 3]
			tried += 1
			for ax in 3:
				var d := Vector3.ZERO
				d[ax] = near
				var hit := wall.intersect_ray(p - d, d / near)
				if hit.is_empty(): hit = wall.intersect_ray(p + d, -d / near)
				if not hit.is_empty() and (hit.position as Vector3).distance_to(p) <= near * 1.001:
					close += 1
					break
		if close >= tried * .85: found.append([q[0], q[1]])
	found.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0])
	var sum := 0
	for q: Array in found: sum += q[0]
	see.drawn = [sum, found.size(), near, found]
	if sum < 250 or sum < see.tris * .3: return
	see.doubts += 1
	var top := []
	for q: Array in found.slice(0, 4):
		var b: AABB = q[1]
		top.append("%d triangles, %s around %s%s" % [q[0], _size(b.size), _v(b.get_center()), _shape_of(b)])
	lines.append("DECIDE: %d of %d triangles (%d %%) are %d small shapes that lie within %s of a larger surface. From where the game is played they read the same drawn on it, with colour and normals: guide(light). The heaviest: %s" % [sum, see.tris, roundi(sum * 100.0 / see.tris), found.size(), _cm(near), "; ".join(top)])
## Which shape of the voxel kit made what fills this box: " (rod 'lid' of line 40)", or nothing
func _shape_of(b: AABB) -> String:
	for note: Array in _notes: if (note[2] as AABB).grow(.004).encloses(b) and (note[2] as AABB).get_volume() < b.grow(.004).get_volume() * 3.0:
		return " (%s%s of line %d)" % [note[1], " '%s'" % note[0] if note[0] else "", note[3]]
	return ""
## Where the triangles are: the shapes of the piece, equal ones together, heaviest first
func _weights(see: Dictionary, lines: Array) -> void:
	if (see.shapes as Array).is_empty():
		lines.append("Weight: %d triangles. %s" % [see.tris, "Too many to tell them apart by shape: show a part of it" if see.tris > 60000 else "Too few to matter"])
		return
	var rows := _kinds(see)
	lines.append("Weight: %d triangles in %d shapes of %d kinds. A shape is what is joined by its corners. Heaviest first:" % [see.tris, (see.shapes as Array).size(), rows.size()])
	for q: Array in rows.slice(0, 12):
		var b: AABB = q[4]
		var wide := maxf(b.get_longest_axis_size(), .001)
		lines.append("  %5d (%2d %%)  %s%d triangles, %s, %s %s%s" % [q[1], roundi(q[1] * 100.0 / see.tris), "%d x " % q[0] if q[0] > 1 else "", q[2], _size(q[3]), "the first around" if q[0] > 1 else "around", _v(b.get_center()), _shape_of(b)])
	if rows.size() > 12:
		var rest := 0
		for q: Array in rows.slice(12): rest += q[1]
		lines.append("  %5d (%2d %%)  the other %d kinds" % [rest, roundi(rest * 100.0 / see.tris), rows.size() - 12])
	var d: Array = see.drawn
	lines.append("Could be drawn instead of modelled (small, within %s of a larger surface): %d triangles in %d shapes. What to do with the heavy ones: guide(light)" % [_cm(d[2]), d[0], d[1]] if d[1] else "Nothing small lies on a larger surface. What to do with the heavy ones: guide(light)")
# --- detail: is everything made with the same grain? ---------------------------------------------------------------------
## How a surface is drawn: ["cubes", 1, 1] if its UV counts cubes, as in this kit; ["pixels", wide, high] of its texture; or nothing that can be measured
static func _drawn(k: Material, ar: Array) -> Array:
	if k is BaseMaterial3D:
		if k.albedo_texture and not k.uv1_triplanar: return ["pixels", k.albedo_texture.get_width() * absf(k.uv1_scale.x), k.albedo_texture.get_height() * absf(k.uv1_scale.y)]
	elif k is ShaderMaterial and k.shader:
		if k.get_shader_parameter("boxed"): return []      # simplify gives one pixel to a plain face, on purpose
		if k.shader.get_shader_uniform_list().any(func(u: Dictionary) -> bool: return u.type == TYPE_OBJECT and k.get_shader_parameter(u.name) is Texture2D): return []
		if k.shader.resource_path.get_base_dir().get_file() == "voxel_forge": return ["cubes", 1, 1]
	if not ar[Mesh.ARRAY_TEX_UV2]: return []
	var uv: PackedVector2Array = ar[Mesh.ARRAY_TEX_UV]      # cubes.gd with another material: whole numbers, and some over 1
	var most := 0.0
	for i in range(0, uv.size(), maxi(1, uv.size() / 300)):
		if uv[i] != uv[i].round(): return []
		most = maxf(most, maxf(uv[i].x, uv[i].y))
	return ["cubes", 1, 1] if most > 1.0 else []
## Size of the cube, or of the pixel, of each triangle, gathered by sizes: {"cubes": [[metres, area, place, {part: area}], ...], "pixels": ...}, the one with most area first
static func _grains(see: Dictionary) -> Dictionary:
	var bins := {"cubes": {}, "pixels": {}}
	var jump := maxi(1, see.tris / 40000)
	for part: Array in see.parts:
		var o: Node3D = part[0]
		if not o is MeshInstance3D: continue
		var f: PackedVector3Array = part[1]
		var at := 0
		for s in (o.mesh as Mesh).get_surface_count():
			var ar: Array = o.mesh.surface_get_arrays(s)
			var ix: Variant = ar[Mesh.ARRAY_INDEX]
			var n: int = ix.size() if ix else ar[Mesh.ARRAY_VERTEX].size()
			var uv: Variant = ar[Mesh.ARRAY_TEX_UV]
			var how := _drawn(o.get_active_material(s), ar) if uv and at + n <= f.size() else []
			if how: for t in range(0, n, 3 * jump):
				var ta: Vector2 = uv[ix[t] if ix else t]
				var tb: Vector2 = (uv[ix[t + 1] if ix else t + 1] - ta) * Vector2(how[1], how[2])
				var tc: Vector2 = (uv[ix[t + 2] if ix else t + 2] - ta) * Vector2(how[1], how[2])
				var det := tb.cross(tc)
				if absf(det) < 1e-6: continue
				var a := f[at + t]
				var b := f[at + t + 1] - a
				var c := f[at + t + 2] - a
				var wide := ((b * tc.y - c * tb.y) / det).length()      # metres of one cube across, and up
				var high := ((c * tb.x - b * tc.x) / det).length()
				if wide < 1e-6 or high < 1e-6 or maxf(wide, high) > minf(wide, high) * 1.6: continue      # stretched on purpose: a smooth bar, a cable
				var size := sqrt(wide * high)
				var area := b.cross(c).length() * .5
				var q: Array = bins[how[0]].get_or_add(roundi(log(size) / log(2.0) * 6.0), [0.0, 0.0, a, {}, 0.0])
				q[0] += size * area
				q[1] += area
				if area > q[4]:
					q[4] = area
					q[2] = a + (b + c) / 3.0
				q[3][o] = q[3].get(o, 0.0) + area
			at += n
	var out := {}
	for kind: String in bins:
		var l: Array = bins[kind].values()
		for q: Array in l: q[0] /= q[1]
		l.sort_custom(func(a: Array, b: Array) -> bool: return a[1] > b[1])
		var groups := []
		for q: Array in l:
			var same := groups.filter(func(g: Array) -> bool: return maxf(g[0], q[0]) < minf(g[0], q[0]) * 1.13)
			if same.is_empty(): groups.append([q[0], q[1], q[2], q[3]])
			else:
				same[0][1] += q[1]
				for o: Node in q[3]: same[0][3][o] = same[0][3].get(o, 0.0) + q[3][o]
		groups.sort_custom(func(a: Array, b: Array) -> bool: return a[1] > b[1])
		if groups: out[kind] = groups
	return out
## One size of cube for everything, and half of it for small details: another one looks brought from another game
func _grain(see: Dictionary, lines: Array) -> void:
	see.grain = _grains(see)
	for kind: String in see.grain:
		var l: Array = see.grain[kind]
		var all := 0.0
		for q: Array in l: all += q[1]
		var base: float = l[0][0]
		for q: Array in l.slice(1, 9):
			if q[1] < all * .004: continue
			var k: float = base / q[0]      # over 1: finer than the rest
			var odd := maxf(k, 1.0 / k)
			if kind == "pixels" and odd < 2.6 or kind == "cubes" and absf(odd - 2.0) < .25: continue
			var l2: Array = q[3].keys()
			l2.sort_custom(func(a: Node, b: Node) -> bool: return q[3][a] > q[3][b])
			var who := ", ".join(l2.slice(0, 3).map(func(o: Node) -> String: return "'%s'" % _called(o))) + (" and %d more" % (l2.size() - 3) if l2.size() > 3 else "")
			var mine := "cubes of %s" % _cm(q[0]) if kind == "cubes" else "%d pixels per metre" % roundi(1.0 / q[0])
			var rest := _cm(base) if kind == "cubes" else str(roundi(1.0 / base))
			lines.append("Note: uneven detail: %s, around %s, has %s, and most of the piece %s: %s. %s" % [who, _v(q[2]), mine, rest, "%.1f times %s" % [odd, "finer" if k > 1.0 else "coarser"], "Use %s, or %s for small details" % [_cm(base), _cm(base * .5)] if kind == "cubes" else "Side by side one looks blurred: give it more or less of the texture"])
static func _cm(m: float) -> String: return "%s cm" % str(snappedf(m * 100.0, .01 if m < .02 else .1))
## Groups of faces that do not touch, largest first: [cells, centre]. Closer than one cell counts as touching
func _chunks(see: Dictionary) -> Array:
	if see.tris > 30000: return []
	var s := maxf(.004, see.box.get_longest_axis_size() / 72.0)
	var full := {}
	for part: Array in see.parts:
		var f: PackedVector3Array = part[1]
		for i in range(0, f.size(), 3):
			var steps := clampi(ceili(maxf(f[i].distance_to(f[i + 1]), f[i].distance_to(f[i + 2])) / s * 1.2), 1, 100)
			for a in steps + 1: for b in steps + 1 - a:
				full[Vector3i(((f[i] + (f[i + 1] - f[i]) * a / steps + (f[i + 2] - f[i]) * b / steps) / s).floor())] = true
	var out := []
	while full:
		var todo: Array[Vector3i] = [full.keys()[0]]
		full.erase(todo[0])
		var n := 0
		var mid := Vector3.ZERO
		while todo:
			var c: Vector3i = todo.pop_back()
			n += 1
			mid += Vector3(c)
			for x in range(-1, 2): for y in range(-1, 2): for z in range(-1, 2):
				var q := c + Vector3i(x, y, z)
				if full.erase(q): todo.append(q)
		out.append([n, (mid / n + Vector3.ONE * .5) * s])
	out.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0])
	return out
## [name, box, node] of each part: the nodes, or what the voxel kit names with f.part
func _named(see: Dictionary) -> Array:
	var out := []
	var by := {}
	for q: Array in _notes: if q[0]: by[q[0]] = (by[q[0]] as AABB).merge(q[2]) if by.has(q[0]) else q[2]
	for k: String in by: out.append([k, by[k], null])
	if out: return out
	for p: Array in see.parts:
		var b := AABB(p[1][0], Vector3.ZERO)
		for v: Vector3 in p[1]: b = b.expand(v)
		var name: String = p[0].name
		if name.begins_with("@"): name = "unnamed %d" % (out.size() + 1)
		var mid := Vector3.ZERO      # the middle of the corners: the box of a 9-sided cone is not centred on its axis
		for v: Vector3 in p[1]: mid += v / p[1].size()
		out.append([name, b, p[0], mid])
	return out
static func _centred(q: Array) -> AABB: return AABB(q[3] - q[1].size * .5, q[1].size) if q.size() > 3 else q[1]
static func _far(a: AABB, b: AABB) -> float:
	var d := ((a.position - b.position).abs()).max((a.end - b.end).abs())
	return d[d.max_axis_index()]
static func _gap(a: AABB, b: AABB) -> float: return (a.position - b.end).max(b.position - a.end).max(Vector3.ZERO).length()
## The two shapes that collide, as far as it is known
func _whose(p: Dictionary) -> String:
	var l := []
	var ax: int = (p.n as Vector3).abs().max_axis_index()
	for q: Array in _notes:
		var b: AABB = q[2]
		if not b.grow(.006).has_point(p.at) or minf(absf(p.at[ax] - b.position[ax]), absf(p.at[ax] - b.end[ax])) > .006: continue
		var t := "%s%s of line %d" % [q[1], " '%s'" % q[0] if q[0] else "", q[3]]
		if not t in l: l.append(t)
	if l.size() > 1: return ": " + " and ".join(l.slice(0, 3))
	return ": '%s' and '%s'" % [p.a.strip_edges(), p.b.strip_edges()] if p.a.strip_edges() and p.b.strip_edges() and p.a != p.b else ""
const LETTERS := "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
static func _letter(i: int) -> String: return LETTERS[i] if i < 26 else LETTERS[i / 26 - 1] + LETTERS[i % 26]
## What the eye takes for equal, centred or joined, and is not quite. Models see this badly in a picture, so it is measured
func _relations(see: Dictionary, lines: Array) -> void:
	var l: Array = see.named
	if l.size() < 2 or l.size() > 400: return
	var out := []
	var big: float = see.box.get_longest_axis_size()
	var faces := {}      # triangles of each part. The voxel kit only gives boxes
	for i in l.size(): if l[i][2]: for p: Array in see.parts: if p[0] == l[i][2]: faces[i] = p[1]
	var near_is := _joint(see)
	var group := range(l.size())      # parts joined by contact
	var limit := Time.get_ticks_msec() + 1500
	for i in l.size(): for j in i: if group[i] != group[j] and _gap(l[i][1], l[j][1]) <= near_is:
		if faces.has(i) and faces.has(j) and Time.get_ticks_msec() < limit and not _touch(faces[i], faces[j], l[i][1], l[j][1], near_is): continue
		var old: int = group[i]
		for k in l.size(): if group[k] == old: group[k] = group[j]
	var main: int = group[0]      # the rest is the group with more parts
	for g: int in group: if group.count(g) > group.count(main): main = g
	var small := []
	var seen := {}
	for i in l.size():
		if seen.has(group[i]) or group[i] == main: continue
		seen[group[i]] = true
		var near := INF
		var who := ""
		for j in l.size(): if group[j] == group[i]: for k in l.size(): if group[k] != group[i] and _gap(l[j][1], l[k][1]) < near:
			near = _gap(l[j][1], l[k][1])
			who = "'%s' and '%s'" % [l[j][0], l[k][0]]
		var mine := range(l.size()).filter(func(j: int) -> bool: return group[j] == group[i])
		if mine.size() > 2 and mine.any(func(j: int) -> bool: return l[j][1].position.y < see.box.position.y + near_is): continue      # stands on the ground by itself, like a box next to a stall
		var names := ", ".join(mine.slice(0, 5).map(func(j: int) -> String: return "'%s'" % l[j][0])) + (" and %d more" % (mine.size() - 5) if mine.size() > 5 else "")
		if mine.size() == 1 and l[i][1].get_longest_axis_size() < big * .06: small.append(names)
		else: out.append("%s not joined to the rest: %s" % [names, "%.1f cm between %s" % [near * 100.0, who] if near > near_is else "it comes close to %s without touching" % who.get_slice(" and ", 1)])
	if small: out.append("Small parts that touch nothing: %s" % ", ".join(small.slice(0, 8)))
	_hover(see, out)
	var alike := {}      # by kind: thirty boards with one name give hundreds of pairs, and the warnings that matter get lost
	if l.size() <= 60: for i in l.size():
		var a: AABB = _centred(l[i])
		if l.size() > 2 and not (l[i][0] as String).begins_with("unnamed"):
			var rest := AABB()
			for j in l.size(): if j != i: rest = _centred(l[j]) if rest.size == Vector3.ZERO else rest.merge(_centred(l[j]))
			for ax: int in [0, 2]:
				var o := a.get_center()[ax] - rest.get_center()[ax]
				if absf(o) > .008 and absf(o) < a.size[ax] * .06: out.append("'%s' is almost centred on the rest: %.1f cm off in %s" % [l[i][0], absf(o) * 100.0, "x" if ax == 0 else "z"])
		a = l[i][1]
		for j in range(i + 1, l.size()):
			var b: AABB = l[j][1]
			var same := (l[i][0] as String).rstrip("0123456789 ._LRlr") == (l[j][0] as String).rstrip("0123456789 ._LRlr") and not (l[i][0] as String).begins_with("unnamed")
			if not same: continue
			var pair: Array = alike.get_or_add((l[i][0] as String).rstrip("0123456789 ._LRlr"), [])
			for ax in 3:
				var d := absf(a.size[ax] - b.size[ax])
				if d > .004 and d < maxf(a.size[ax], b.size[ax]) * .25: pair.append("'%s' and '%s' are almost equal: %s %.1f and %.1f cm" % [l[i][0], l[j][0], ["wide", "tall", "deep"][ax], a.size[ax] * 100, b.size[ax] * 100])
			var e := absf(a.position.y - b.position.y)
			if e > .004 and e < big * .06: pair.append("'%s' and '%s' are almost level: their undersides are at %.1f and %.1f cm" % [l[i][0], l[j][0], a.position.y * 100, b.position.y * 100])
			for ax: int in [0, 2]:
				var c: float = see.box.get_center()[ax]
				var o := a.get_center()[ax] - c + b.get_center()[ax] - c
				if signf(a.get_center()[ax] - c) != signf(b.get_center()[ax] - c) and absf(o) > .008 and absf(o) < minf(big * .08, absf(a.get_center()[ax] - c) * .3): pair.append("'%s' and '%s' are almost mirrored: one is %.1f cm further from the centre in %s" % [l[i][0], l[j][0], absf(o) * 100, "x" if ax == 0 else "z"])
	for k: String in alike:
		if alike[k].size() <= 3: out.append_array(alike[k])
		else: out.append("%s. And %d more like this between the parts called '%s': if they are different on purpose, give them different names" % [alike[k][0], alike[k].size() - 1, (alike[k][0] as String).get_slice("'", 1).rstrip("0123456789 ._")])
	see.doubts += out.size()
	if out:
		lines.append("DECIDE: make each one exact, or clearly different:")
		lines.append_array(out.slice(0, 10).map(func(t: String) -> String: return "  - " + t))
## Boards with a joint between them and rounded edges also count as joined: 3 mm per metre
static func _joint(see: Dictionary) -> float: return clampf(see.box.get_longest_axis_size() * .003, .004, .012)
## Do two surfaces come closer than t? Boxes of tilted parts overlap without the parts doing so
static func _touch(f: PackedVector3Array, g: PackedVector3Array, a: AABB, b: AABB, t: float) -> bool:
	if a.encloses(b) or b.encloses(a): return true
	var zone := a.grow(t).intersection(b.grow(t))
	var x := _inside(f, zone, t)
	var y := _inside(g, zone, t)
	for p: Array in x: for q: Array in y:
		if not (p[3] as AABB).intersects(q[3]): continue
		for k in 3:
			if Geometry3D.segment_intersects_triangle(p[k], p[(k + 1) % 3], q[0], q[1], q[2]) != null or Geometry3D.segment_intersects_triangle(q[k], q[(k + 1) % 3], p[0], p[1], p[2]) != null: return true
			if _near_face(p[k], q, t) or _near_face(q[k], p, t): return true
			for m in 3:
				var c := Geometry3D.get_closest_points_between_segments(p[k], p[(k + 1) % 3], q[m], q[(m + 1) % 3])
				if c[0].distance_to(c[1]) <= t: return true
	return false
static func _inside(f: PackedVector3Array, zone: AABB, t: float) -> Array:
	var out := []
	for i in range(0, f.size(), 3):
		var b := AABB(f[i], Vector3.ZERO).expand(f[i + 1]).expand(f[i + 2]).grow(t * .6)
		if b.intersects(zone): out.append([f[i], f[i + 1], f[i + 2], b])
	return out
static func _near_face(p: Vector3, t: Array, much: float) -> bool:
	var n: Vector3 = (t[1] - t[0]).cross(t[2] - t[0])
	if n.length_squared() < 1e-16: return false
	n = n.normalized()
	var d := n.dot(p - t[0])
	if absf(d) > much: return false
	var u := Geometry3D.get_triangle_barycentric_coords(p - n * d, t[0], t[1], t[2])
	return u.x >= 0 and u.y >= 0 and u.z >= 0
## Things that look placed on another but stay a little above it, held only by a small part. Works by groups: the children of the root
func _hover(see: Dictionary, out: Array) -> void:
	if see.parts.size() < 2 or _mesh == null: return
	var root: Node = see.root
	while root.get_child_count() == 1 and not root.get_child(0) is GeometryInstance3D: root = root.get_child(0)
	var who := []
	for p: Array in see.parts:
		var o: Node = p[0]
		while o != root and o.get_parent() != root and o.get_parent(): o = o.get_parent()
		who.append(o)
	var by := {}      # group: [area looking down, area in contact, lowest corners]
	var step := maxf(.02, see.box.get_longest_axis_size() / 60.0)
	var near_is := _joint(see)
	for i in see.parts.size():
		var f: PackedVector3Array = see.parts[i][1]
		var q: Array = by.get_or_add(who[i], [0.0, 0.0, []])
		var low := INF
		for v in f: low = minf(low, v.y)
		for v in f: if v.y < low + .003: q[2].append(v)
		for k in range(0, f.size(), 3):
			var n := (f[k + 2] - f[k]).cross(f[k + 1] - f[k])
			var area := n.length() * .5
			if area < 1e-7: continue
			n = n.normalized()
			var many := clampi(ceili(sqrt(area) / step), 1, 6)
			for u in many: for v in many - u:
				var p := f[k] + (f[k + 1] - f[k]) * (u + .33) / many + (f[k + 2] - f[k]) * (v + .33) / many
				var hit := _below(p, n)
				if hit and who[hit[1]] == who[i]: continue      # covered by itself
				var bit := area / (many * (many + 1) / 2)
				if hit and hit[0] < near_is: q[1] += bit
				if n.y < -.8:
					q[0] += bit
					q[2].append(p)
	for g: Node in by:
		var q: Array = by[g]
		if q[0] < see.box.size.x * see.box.size.z * .001 or q[1] > q[0] * .10: continue
		var low := INF
		for v: Vector3 in q[2]: low = minf(low, v.y)
		var on := {}      # under its lowest points: {thing: [gaps]}
		var held := 0      # how many of them rest on something
		var many := 0
		var mid := Vector3.ZERO
		for v: Vector3 in q[2]: mid += v / q[2].size()
		for v: Vector3 in q[2]:
			if v.y > low + .003: continue
			var p := v.lerp(Vector3(mid.x, v.y, mid.z), .03)
			var hit := _below(p + Vector3.UP * .0005, Vector3.DOWN)
			if hit and who[hit[1]] == g:
				hit = _below(p - Vector3.UP * .001, Vector3.DOWN)
				if hit and hit[0] > 0.0: hit[0] += .001
			if hit.is_empty() or who[hit[1]] == g: continue
			many += 1
			if hit[0] <= near_is: held += 1
			else: on.get_or_add(who[hit[1]], []).append(hit[0])
		if on.is_empty() or held > many * .1: continue
		var under: Node = on.keys()[0]
		for o: Node in on: if on[o].min() < on[under].min(): under = o
		var gap: float = on[under].min()
		if gap < .12: out.append("'%s' hovers %.1f cm above '%s': it looks placed on it, and hardly anything holds it" % [_called(g), gap * 100.0, _called(under)])
## [distance, part] of the first thing in that direction. From inside another part it is 0
func _below(p: Vector3, d: Vector3) -> Array:
	var hit := _mesh.intersect_ray(p + d * .0004, d)
	if hit.is_empty(): return []
	var i: int = hit.face_index * 3
	var out := (_mesh_faces[i + 2] - _mesh_faces[i]).cross(_mesh_faces[i + 1] - _mesh_faces[i]).dot(d) > 0.0
	return [0.0 if out else p.distance_to(hit.position), _mesh_part[hit.face_index]]
static func _called(n: Node) -> String:
	if not n.name.begins_with("@"): return n.name
	for o in n.get_children(): if not o.name.begins_with("@"): return "group of " + o.name
	return "unnamed"
## What is wrong with the surface itself. Seen from outside, the inner side of a face means a hole or a face turned around
func _geometry(see: Dictionary, lines: Array, marks: Array) -> void:
	var all := PackedVector3Array()
	_mesh_part.clear()
	_mesh = null
	var flat := 0
	var twice := 0
	var hidden := 0
	var where := Vector3.ZERO
	var known := {}
	var open := {}      # parts drawn on both sides on purpose
	for i in see.parts.size():
		var f: PackedVector3Array = see.parts[i][1]
		var k: Material = see.parts[i][0].get_active_material(0) if see.parts[i][0] is MeshInstance3D else null
		if k is BaseMaterial3D and k.cull_mode != BaseMaterial3D.CULL_BACK or k is ShaderMaterial and k.shader and "cull_disabled" in k.shader.code: open[i] = true
		if k and k.get_meta("extras", {}) is Dictionary and k.get_meta("extras", {}).has("toon"): open[i] = true      # its line of ink is a shell turned around
		for t in range(0, f.size(), 3):
			_mesh_part.append(i)
			if (f[t + 1] - f[t]).cross(f[t + 2] - f[t]).length() < 1e-9: flat += 1
			elif see.tris < 40000:
				var c := [f[t].snappedf(.0002), f[t + 1].snappedf(.0002), f[t + 2].snappedf(.0002)]
				c.sort()
				var id := hash(c)
				var up := (f[t + 1] - f[t]).cross(f[t + 2] - f[t])
				if known.has(id) and up.dot(known[id]) < 0.0: hidden += 1
				elif known.has(id):
					if twice == 0: where = (f[t] + f[t + 1] + f[t + 2]) / 3.0
					twice += 1
				known[id] = up
		all.append_array(f)
	if flat > 0: lines.append("Note: %d triangles have no area. They cost and show nothing" % flat)
	if hidden > 20 and hidden > see.tris * .02: lines.append("Note: %d triangles are face to face with an equal one. Nobody sees them: they can go" % hidden)
	if twice > 0:
		see.bad += 1
		marks.append([where, Vector3.UP])
		lines.append("FIX %d: %d triangles are repeated in the same place, the first around %s" % [marks.size(), twice, _v(where)])
	if all.is_empty() or see.tris > 60000: return
	_mesh = TriangleMesh.new()
	_mesh.create_from_faces(all)
	_mesh_faces = all
	var sh := Shader.new()
	sh.code = "shader_type spatial; render_mode unshaded, cull_disabled; void fragment() { ALBEDO = FRONT_FACING ? vec3(0., 1., 0.) : vec3(1., 0., 0.); }"
	var k := ShaderMaterial.new()
	k.shader = sh
	var eyes := []
	for d: Vector3 in [Vector3(0, .05, 1), Vector3(0, .05, -1), Vector3(1, .05, .01), Vector3(-1, .05, .01), Vector3(.75, .55, 1), Vector3(-.75, .55, -1), Vector3(-.75, .55, 1), Vector3(.75, .55, -1), Vector3(.02, 1, .02)]: eyes.append([d, 0.0])
	var seen := await _from(eyes, see, k, 160, false)
	var hurt := {}      # part: [pixels, place, direction]
	for e in eyes.size():
		var im: Image = seen[e][0]
		var cam: Camera3D = seen[e][1]
		var data := im.get_data()
		for y in range(0, 160, 2): for x in range(0, 160, 2):
			var at := (y * 160 + x) * 4
			if data[at + 3] < 200 or data[at] < 128 or data[at + 1] > 100: continue
			# a line one pixel wide is a face seen exactly edge-on, not a hole: it must have red beside it and above or below
			var red := func(px: int, py: int) -> bool:
				if px < 0 or py < 0 or px > 159 or py > 159: return false
				var q := (py * 160 + px) * 4
				return data[q + 3] >= 200 and data[q] >= 128 and data[q + 1] <= 100
			if not ((red.call(x - 1, y) or red.call(x + 1, y)) and (red.call(x, y - 1) or red.call(x, y + 1))): continue
			var from: Vector3 = seen[e][2] * Vector3((x + .5) / 160.0 - .5, .5 - (y + .5) / 160.0, 0)
			var dir: Vector3 = seen[e][3]
			var hit := _mesh.intersect_ray(from, dir)
			if hit.is_empty(): continue
			var i := _mesh_part[hit.face_index]
			if open.has(i): continue
			var h: Array = hurt.get_or_add(i, [0, hit.position, -dir])
			h[0] += 1
	for i: int in hurt:
		if hurt[i][0] < 6: continue
		if see.get("opens", false):
			lines.append("Note: '%s' is open around %s, as its \"open\" says: check the whole it joins, where nothing may show" % [_called(see.parts[i][0]), _v(hurt[i][1])])
			continue
		see.bad += 1
		marks.append([hurt[i][1], hurt[i][2]])
		lines.append("FIX %d: the inside of '%s' can be seen from outside, around %s: a hole, or faces turned around" % [marks.size(), _called(see.parts[i][0]), _v(hurt[i][1])])
## Photographs the piece from many sides at once, small and in one flat material, on nothing. eyes: [[direction, angle of the lens (0: flat)]]
## Returns [[image, camera, plane of the picture in the world, direction]]
## `flat_too`: false leaves out what is only a drawing on a face (relief of the voxel kit): it has one side on purpose
func _from(eyes: Array, see: Dictionary, k: Material, px: int, flat_too := true) -> Array:
	while _tiny.size() < 14:
		var v := SubViewport.new()
		v.world_3d = _world
		v.transparent_bg = true
		var c := Camera3D.new()
		c.environment = Environment.new()
		c.environment.background_mode = Environment.BG_CLEAR_COLOR
		v.add_child(c)
		v.render_target_update_mode = SubViewport.UPDATE_DISABLED
		root.add_child(v)
		_tiny.append(v)
	var was := {}
	var drawn := []      # [mesh, surface, what it had]
	for p: Array in see.parts:
		was[p[0]] = p[0].material_override
		p[0].material_override = k
		if flat_too or not p[0] is MeshInstance3D or p[0].mesh == null: continue
		var o: MeshInstance3D = p[0]
		var some := range(o.mesh.get_surface_count()).filter(func(i: int) -> bool:
			var m := o.get_active_material(i)
			return m is ShaderMaterial and m.shader and m.shader.resource_path.get_file() == "relief.gdshader")
		if some.is_empty(): continue
		o.material_override = null
		for i in o.mesh.get_surface_count():
			drawn.append([o, i, o.get_surface_override_material(i)])
			o.set_surface_override_material(i, _nothing() if i in some else k)
	var grid := _grid.visible
	_grid.visible = false
	var out := []
	var mid: Vector3 = see.box.get_center()
	var r: float = maxf(.001, see.box.size.length() * .5)
	for first in range(0, eyes.size(), _tiny.size()):
		var some := eyes.slice(first, first + _tiny.size())
		for i in some.size():
			var v := _tiny[i]
			var c: Camera3D = v.get_child(0)
			var d: Vector3 = (some[i][0] as Vector3).normalized()
			v.size = Vector2i(px, px)
			var far := r * 3.0
			if some[i][1] > 0.0:
				c.projection = Camera3D.PROJECTION_PERSPECTIVE
				c.fov = some[i][1]
				far = r / sin(deg_to_rad(c.fov * .5)) * 1.03
			else:
				c.projection = Camera3D.PROJECTION_ORTHOGONAL
				c.size = r * 2.06
			c.near = maxf(.0005, (far - r) * .5)
			c.far = far + r * 2.0
			c.look_at_from_position(mid + d * far, mid, Vector3.FORWARD if absf(d.y) > .98 else Vector3.UP)
			v.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		for i in 2: await process_frame
		await RenderingServer.frame_post_draw
		for i in some.size():
			var c: Camera3D = _tiny[i].get_child(0)
			var im := _tiny[i].get_texture().get_image()
			im.convert(Image.FORMAT_RGBA8)
			out.append([im, c, Transform3D(c.global_basis * r * 2.06, c.global_position), -c.global_basis.z])
			_tiny[i].render_target_update_mode = SubViewport.UPDATE_DISABLED
	for o: Object in was: o.material_override = was[o]
	for q: Array in drawn: (q[0] as MeshInstance3D).set_surface_override_material(q[1], q[2])
	_grid.visible = grid
	return out
var _none: ShaderMaterial
func _nothing() -> ShaderMaterial:
	if _none == null:
		_none = ShaderMaterial.new()
		_none.shader = Shader.new()
		_none.shader.code = "shader_type spatial; render_mode unshaded; void fragment() { discard; }"
	return _none
## Every part in its own flat colour and with a letter; the report gives a table with the same letters
func _photo_parts(n: Node3D, see: Dictionary, one: Dictionary, lines: Array) -> Array:
	var l: Array = see.named
	var was := {}
	for i in l.size():
		var o: GeometryInstance3D = l[i][2]
		if o == null: continue
		was[o] = o.material_override
		var k := StandardMaterial3D.new()
		k.albedo_color = Color.from_hsv(fmod(i * .618 + .02, 1.0), .55 if i % 2 else .75, .85 if i % 3 else .62)
		k.roughness = 1.0
		o.material_override = k
	one.tags = []
	for i in mini(l.size(), 40): one.tags.append([_letter(i), (l[i][1] as AABB).get_center()])
	var list := await _photo([["front", one], ["left", one], ["back", one], ["iso", one]])
	for o: GeometryInstance3D in was: o.material_override = was[o]
	lines.append("Letter, part: size (wide x tall x deep) in cm; height of its underside; what it touches")
	for i in mini(l.size(), 40):
		var b: AABB = l[i][1]
		var on := []
		for j in mini(l.size(), 40): if j != i and _gap(b, l[j][1]) <= .004: on.append(_letter(j))
		lines.append("  %s, %s: %.1f x %.1f x %.1f; %.1f; %s" % [_letter(i), l[i][0], b.size.x * 100, b.size.y * 100, b.size.z * 100, b.position.y * 100, " ".join(on) if on else "NOTHING"])
	if l.size() > 40: lines.append("  And %d parts more that are not listed: look at them with only, by the start of their name" % (l.size() - 40))
	if l.size() < 2: lines.append("  Only one part: name the nodes, or use f.part = \"name\" in the voxel kit")
	_relations(see, lines)
	return list
## The tests a designer does by squinting: outline alone, greys alone, and the size it will have in the game
func _photo_read(see: Dictionary, one: Dictionary) -> Array:
	var was := {}
	var black := StandardMaterial3D.new()
	black.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	black.albedo_color = Color.BLACK
	var real := await _photo([["iso", one]])
	for p: Array in see.parts:
		was[p[0]] = p[0].material_override
		p[0].material_override = black
	_grid.visible = false
	var back := _env.background_color
	_env.background_color = Color(.82, .82, .82)
	var list := await _photo([["front", one], ["left", one]])
	_env.background_color = back
	for o: Object in was: o.material_override = was[o]
	list[0].name = "OUTLINE, front"
	list[1].name = "OUTLINE, left"
	for q: Dictionary in list: q.scale = 0.0
	var grey: Image = real[0].image.duplicate()
	grey.convert(Image.FORMAT_L8)
	list.append({"name": "GREYS", "image": grey})
	var far := Image.create_empty(PANEL.x, PANEL.y, false, real[0].image.get_format())
	far.fill(real[0].image.get_pixel(2, 2))
	var x := 40
	for tall: int in [200, 96, 48]:
		var m: Image = real[0].image.duplicate()
		m.resize(tall * PANEL.x / PANEL.y, tall, Image.INTERPOLATE_LANCZOS)
		far.blit_rect(m, Rect2i(Vector2i.ZERO, m.get_size()), Vector2i(x, (PANEL.y - tall) / 2))
		x += m.get_width() + 24
	list.append({"name": "FROM AFAR", "image": far})
	return list
static func _v(p: Vector3) -> String: return "(%.3f, %.3f, %.3f)" % [p.x, p.y, p.z]
static func _size(s: Vector3) -> String:
	var k := 100.0 if s[s.max_axis_index()] < 1.0 else 1.0
	return ("%.1f x %.1f x %.1f cm" if k > 1 else "%.2f x %.2f x %.2f m") % [s.x * k, s.y * k, s.z * k] + " (wide, tall, deep)"
static func _differs(a: Image, b: Image) -> float:
	if a.get_size() != b.get_size(): return 100.0
	var x := a.get_data()
	var y := b.get_data()
	var step := x.size() / (a.get_width() * a.get_height())
	var n := 0
	var all := 0
	for i in range(0, x.size(), step * 7):
		all += 1
		if absi(x[i] - y[i]) + absi(x[i + 1] - y[i + 1]) + absi(x[i + 2] - y[i + 2]) > 24: n += 1
	return 100.0 * n / all

# --- pictures -----------------------------------------------------------------------------------------------------------
## Lines on the ground, every step of the ruler
func _floor(b: AABB) -> void:
	_grid.visible = absf(b.position.y) < b.get_longest_axis_size() * .5
	var s := _step(b.get_longest_axis_size())
	var r := ceilf(maxf(b.size.x, b.size.z) * .9 / s) * s
	var c := (b.get_center() / s).round() * s
	var m := ImmediateMesh.new()
	m.surface_begin(Mesh.PRIMITIVE_LINES)
	for i in range(-roundi(r / s), roundi(r / s) + 1):
		for q: Vector3 in [Vector3(c.x + i * s, -.001, c.z - r), Vector3(c.x + i * s, -.001, c.z + r), Vector3(c.x - r, -.001, c.z + i * s), Vector3(c.x + r, -.001, c.z + i * s)]: m.surface_add_vertex(q)
	m.surface_end()
	var k := StandardMaterial3D.new()
	k.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	k.albedo_color = Color(.11, .12, .135)
	m.surface_set_material(0, k)
	_grid.mesh = m
static func _step(size: float) -> float:
	for s: float in [.005, .01, .02, .05, .1, .2, .5, 1.0, 2.0, 5.0, 10.0, 20.0]: if size / s <= 12.0: return s
	return 50.0
## list: [[view, settings]]. Returns [{name, image, cam, scale, ...}]
func _photo(list: Array) -> Array:
	while _eyes.size() < list.size():
		var v := SubViewport.new()
		v.world_3d = _world
		v.msaa_3d = Viewport.MSAA_4X
		v.add_child(Camera3D.new())
		root.add_child(v)
		_eyes.append(v)
	var out := []
	for i in _eyes.size():
		var v := _eyes[i]
		if i >= list.size():
			v.render_target_update_mode = SubViewport.UPDATE_DISABLED
			continue
		var q: Dictionary = list[i][1]
		var name: String = list[i][0]
		var c: Camera3D = v.get_child(0)
		v.size = PANEL if list.size() > 1 or name in ["front", "iso"] else PANEL * 1.5
		if name == "camera": v.size = Vector2i(1280, 720)
		v.debug_draw = {"wire": Viewport.DEBUG_DRAW_WIREFRAME, "clay": Viewport.DEBUG_DRAW_LIGHTING}.get(q.mode, Viewport.DEBUG_DRAW_DISABLED)
		c.environment = null if q.own else _env
		var b: AABB = q.box
		if q.focus: b = AABB(Vector3(q.focus[0], q.focus[1], q.focus[2]) - Vector3.ONE * q.focus[3], Vector3.ONE * q.focus[3] * 2.0)
		var mid := b.get_center()
		var info := {"name": name, "marks": [], "tags": [], "eye": v, "scale": 0.0}
		if name == "camera":
			c.global_transform = q.camera.global_transform
			c.projection = q.camera.projection
			c.fov = q.camera.fov
			c.size = q.camera.size
			c.keep_aspect = q.camera.keep_aspect
			c.near = q.camera.near
			c.far = q.camera.far
		else:
			var d: Vector3 = (q.get("way", VIEWS.get(name, Vector3.BACK)) as Vector3).normalized()
			var long: float = q.box.size.length() + b.size.length()
			c.near = maxf(.001, long * .02)
			c.far = long * 12.0
			var up := Vector3.FORWARD if name == "top" else Vector3.UP
			if name.begins_with("iso"):
				c.projection = Camera3D.PROJECTION_PERSPECTIVE
				c.fov = 28
				var reach := b.size.length() * .5 / sin(deg_to_rad(14)) * 1.02
				c.look_at_from_position(mid + d * reach, mid, up)
				if q.focus: c.near = .001
			else:
				c.projection = Camera3D.PROJECTION_ORTHOGONAL
				var wide := b.size.z if absf(d.x) > .5 else b.size.x
				var tall := b.size.z if absf(d.y) > .5 else b.size.y
				if not q.focus:      # the same scale in every flat view
					wide = maxf(b.size.x, b.size.z)
					tall = maxf(b.size.y, tall)
				c.size = maxf(tall, wide * v.size.y / v.size.x) * 1.22
				c.look_at_from_position(mid + d * long * 2.0, mid, up)
				info.scale = v.size.y / c.size
				var right := c.global_basis.x
				info.zero = Vector2(v.size) * .5 - Vector2(right.dot(mid), -c.global_basis.y.dot(mid)) * info.scale
				info.flip = signf(right[right.abs().max_axis_index()])
		c.make_current()
		for k: Array in q.get("tags", []): info.tags.append([k[0], c.unproject_position(k[1])])
		for k in q.marks.size():
			var p: Vector3 = q.marks[k][0]
			if (c.global_position - p).normalized().dot(q.marks[k][1]) > .05: info.marks.append([k + 1, c.unproject_position(p)])
		v.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		out.append(info)
	for i in 3: await process_frame
	await RenderingServer.frame_post_draw
	for q: Dictionary in out:
		q.image = q.eye.get_texture().get_image()
		q.eye.render_target_update_mode = SubViewport.UPDATE_DISABLED
	return out
## Puts the panels on one sheet, with names, rulers and marks
func _print(list: Array, ask: Dictionary) -> bool:
	if list.is_empty(): return false
	var many := list.size()
	var cols: int = ask.cols if ask.get("cols", 0) else 1 if many == 1 else 2 if many <= 4 else 3 if many <= 9 else 4 if many <= 16 else 6
	var rows := ceili(many / float(cols))
	var wide: int = 1600 if ask.get("cols", 0) and many > 1 else 1380 if many > 1 else maxi(960, list[0].image.get_width())
	var cell: Vector2 = Vector2(wide / cols, wide / cols * ask.get("shape", .75)) if many > 1 else Vector2(list[0].image.get_size()) * wide / list[0].image.get_width()
	_panels = []
	for i in many:
		var q: Dictionary = list[i]
		q.tex = ImageTexture.create_from_image(q.image)
		var s := minf(cell.x / q.image.get_width(), cell.y / q.image.get_height())
		var at := Vector2(i % cols, i / cols) * cell + Vector2(0, HEAD)
		q.rect = Rect2(at + (cell - Vector2(q.image.get_size()) * s) * .5, Vector2(q.image.get_size()) * s)
		q.cell = Rect2(at, cell)
		q.zoom = s
		_panels.append(q)
	_sheet.size = Vector2i(wide, HEAD + ceili(rows * cell.y) + (250 if _row else 0))
	_paper.size = _sheet.size
	_paper.queue_redraw()
	_sheet.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	for i in 2: await process_frame
	await RenderingServer.frame_post_draw
	_sheet.render_target_update_mode = SubViewport.UPDATE_DISABLED
	return _sheet.get_texture().get_image().save_png(ask.out) == OK
func _draw_paper() -> void:
	var font := ThemeDB.fallback_font
	_paper.draw_rect(Rect2(Vector2.ZERO, _paper.size), Color(.075, .082, .092))
	_paper.draw_string(font, Vector2(10, 23), _title, HORIZONTAL_ALIGNMENT_LEFT, -1, 17, Color(.93, .95, .97))
	if _row: _draw_row(font)
	for q: Dictionary in _panels:
		var r: Rect2 = q.rect
		_paper.draw_texture_rect(q.tex, r, false)
		_paper.draw_rect(q.cell, Color(.45, .10, .08) if q.get("wrong", false) else Color(.075, .082, .092), false, 5.0 if q.get("wrong", false) else 3.0)
		_paper.draw_string_outline(font, r.position + Vector2(10, 22), q.name, HORIZONTAL_ALIGNMENT_LEFT, -1, 16, 5, Color(0, 0, 0, .7))
		_paper.draw_string(font, r.position + Vector2(10, 22), q.name, HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color.WHITE)
		if q.get("net", false):      # lines over the picture every step of the ruler: a place can be named with two numbers
			var z: Vector2 = r.position + q.zero * q.zoom
			var gap: float = _step(r.size.y / (q.scale * q.zoom)) * q.scale * q.zoom
			for axis in 2: for i in range(-40, 41):
				var p := z[axis] + i * gap
				if p <= r.position[axis] or p >= r.end[axis]: continue
				_paper.draw_line(Vector2(p, r.position.y) if axis == 0 else Vector2(r.position.x, p), Vector2(p, r.end.y) if axis == 0 else Vector2(r.end.x, p), Color(.2, .9, 1, .8 if i == 0 else .28), 1.0)
		if q.has("grid"): _pixels(font, q)
		if q.get("scale", 0.0) > 0.0: _rulers(font, q)
		for i in q.get("tones", []).size():
			_paper.draw_rect(Rect2(r.position + Vector2(10 + i * 34, r.size.y - 40), Vector2(30, 30)), q.tones[i].c)
			_paper.draw_rect(Rect2(r.position + Vector2(10 + i * 34, r.size.y - 40), Vector2(30, 30)), Color.WHITE, false, 1.0)
		if q.get("tags", []): _tags(font, q)
		for m: Array in q.get("marks", []):
			var p: Vector2 = r.position + m[1] * q.zoom
			if not r.has_point(p): continue
			_paper.draw_arc(p, 13, 0, TAU, 24, Color(1, .18, .12), 2.5, true)
			_paper.draw_string_outline(font, p + Vector2(15, -7), str(m[0]), HORIZONTAL_ALIGNMENT_LEFT, -1, 16, 5, Color.BLACK)
			_paper.draw_string(font, p + Vector2(15, -7), str(m[0]), HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(1, .45, .4))
func _draw_row(font: Font) -> void:
	var y := _paper.size.y - 26.0
	var wide := .55
	var tall := 1.7
	for q: Array in _row:
		wide += q[2].x
		tall = maxf(tall, q[2].y)
	var k := minf((_paper.size.x - 24.0 * (_row.size() + 2)) / wide, 190.0 / tall)
	_paper.draw_rect(Rect2(0, y - 224, _paper.size.x, 250), Color(.19, .205, .225))
	_paper.draw_string(font, Vector2(10, y - 206), "SAME SCALE, next to a person of 1.70 m", HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)
	var x := 24.0
	var m := Color(.55, .62, .68)      # the person
	var c := x + .27 * k
	_paper.draw_circle(Vector2(c, y - 1.58 * k), .12 * k, m)
	for r: Rect2 in [Rect2(-.20, .82, .40, .60), Rect2(-.27, .80, .06, .60), Rect2(.21, .80, .06, .60), Rect2(-.17, 0, .15, .82), Rect2(.02, 0, .15, .82)]: _paper.draw_rect(Rect2(c + r.position.x * k, y - r.end.y * k, r.size.x * k, r.size.y * k), m)
	x += .55 * k + 24
	for q: Array in _row:
		var size := Vector2(q[2].x, q[2].y) * k
		_paper.draw_texture_rect(q[1], Rect2(Vector2(x, y - size.y), size), false)
		_paper.draw_string(font, Vector2(x, y + 17), q[0], HORIZONTAL_ALIGNMENT_LEFT, -1, 12, LINE)
		x += size.x + 24
func _tags(font: Font, q: Dictionary) -> void:
	var put: Array[Vector2] = []
	for t: Array in q.tags:
		var p: Vector2 = q.rect.position + t[1] * q.zoom
		for turn in 12:      # letters step aside instead of covering each other
			if put.all(func(o: Vector2) -> bool: return o.distance_to(p) > 19.0): break
			p += Vector2.from_angle(turn * 2.1) * 13.0
		put.append(p)
		_paper.draw_circle(p, 10.5, Color(0, 0, 0, .82))
		_paper.draw_string(font, p + Vector2(-11, 5), t[0], HORIZONTAL_ALIGNMENT_CENTER, 22, 14, Color.WHITE)
## Real coordinates along the bottom and the left side, in centimetres or metres
func _rulers(font: Font, q: Dictionary) -> void:
	var r: Rect2 = q.rect
	var k: float = q.scale * q.zoom
	var s := _step(r.size.y / k)
	var zero: Vector2 = r.position + q.zero * q.zoom
	var cm := s < .1
	for axis in 2:
		var a := (r.position[axis] - zero[axis]) / k
		var b := (r.end[axis] - zero[axis]) / k
		for i in range(ceili(a / s), floori(b / s) + 1):
			var p := Vector2(r.position.x, r.end.y)
			p[axis] = zero[axis] + i * s * k
			var into := Vector2(0, -7) if axis == 0 else Vector2(7, 0)
			if p.y < r.position.y + 30: continue
			_paper.draw_line(p, p + into, LINE, 1.0)
			if axis == 0 and p.x < r.position.x + 44: continue
			var v: float = i * s * (q.flip if axis == 0 else -1.0)
			var t := ("%.0f" if s >= .01 else "%.1f") % (v * 100.0) if cm else "%.1f" % v if s < 1.0 else "%.0f" % v
			if t == "-0" or t == "-0.0": t = t.substr(1)
			_paper.draw_string(font, p + (Vector2(-10, -10) if axis == 0 else Vector2(10, 5)), t, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, LINE)
	_paper.draw_string(font, Vector2(r.end.x - 30, r.position.y + 20), "cm" if cm else "m", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, LINE)

# --- reference pictures -------------------------------------------------------------------------------------------------
const READ := 420      # height at which a picture is read: enough for proportions
## The figure apart from its background: {ok, why, image (small), mask (1 byte per pixel), box, count}
func _figure(ask: Dictionary) -> Dictionary:
	var im := Image.load_from_file(ProjectSettings.globalize_path(_path(ask.reference)))
	if im == null: return {"ok": false, "why": "The reference could not be read: %s" % ask.reference}
	if im.is_compressed(): im.decompress()
	im.convert(Image.FORMAT_RGBA8)
	if ask.get("crop", []):
		var c: Array = ask.crop
		im = im.get_region(Rect2i(int(c[0] * im.get_width()), int(c[1] * im.get_height()), maxi(8, int((c[2] - c[0]) * im.get_width())), maxi(8, int((c[3] - c[1]) * im.get_height()))))
	var k := minf(1.0, READ / float(maxi(im.get_height(), im.get_width() * 2 / 3)))
	im.resize(maxi(8, int(im.get_width() * k)), maxi(8, int(im.get_height() * k)), Image.INTERPOLATE_LANCZOS)
	var w := im.get_width()
	var h := im.get_height()
	var d := im.get_data()
	var back := PackedByteArray()      # 1: background
	back.resize(w * h)
	var todo := PackedInt32Array()
	var clear := false
	var holes := 0
	for i in range(3, d.size(), 4): if d[i] < 20:
		clear = true
		break
	if clear: for i in w * h: back[i] = int(d[i * 4 + 3] < 128)
	else:
		# The background goes in from the edges while the colour changes little by little. A soft shadow is crossed, a border stops it
		var step: float = ask.get("limit", 9.0)
		var edge := [0, 0, 0]
		var many := 0
		for x in w: for y: int in [0, h - 1]:
			for c in 3: edge[c] += d[(y * w + x) * 4 + c]
			many += 1
		for y in h: for x: int in [0, w - 1]:
			for c in 3: edge[c] += d[(y * w + x) * 4 + c]
			many += 1
		for c in 3: edge[c] /= many
		for x in w: for y: int in [0, h - 1]: todo.append(y * w + x)
		for y in h: for x: int in [0, w - 1]: todo.append(y * w + x)
		for i in todo: back[i] = 1
		while todo.size() > 0:
			var next := PackedInt32Array()
			for i in todo:
				var x := i % w
				for j: int in [i - 1 if x > 0 else -1, i + 1 if x < w - 1 else -1, i - w, i + w]:
					if j < 0 or j >= w * h or back[j]: continue
					var a := i * 4
					var b := j * 4
					if absi(d[a] - d[b]) + absi(d[a + 1] - d[b + 1]) + absi(d[a + 2] - d[b + 2]) > step: continue
					var r: int = d[b] - edge[0]
					var g: int = d[b + 1] - edge[1]
					var l: int = d[b + 2] - edge[2]
					var tint := maxi(absi(r - g), maxi(absi(g - l), absi(r - l)))      # another hue is not background, however softly it starts
					if tint > 34 or absi(r + g + l) > 330: continue
					back[j] = 1
					next.append(j)
			todo = next
		# the border of a shadow and the horizon stay as thin lines: their colour is between those of the background at both sides
		for turn in 2:
			var gone := PackedInt32Array()
			for y in range(0, h): for x in range(0, w):
				var i := y * w + x
				if back[i]: continue
				for way: Vector2i in [Vector2i(1, 0), Vector2i(0, 1), Vector2i(1, 1), Vector2i(1, -1)]:
					var ends := []
					for side: int in [-1, 1]:
						for far in range(1, 8):
							var q := Vector2i(x, y) + way * side * far
							if q.x < 0 or q.y < 0 or q.x >= w or q.y >= h: break
							if back[q.y * w + q.x]:
								var deep := q + way * side
								if deep.x >= 0 and deep.y >= 0 and deep.x < w and deep.y < h and back[deep.y * w + deep.x]: q = deep
								ends.append((q.y * w + q.x) * 4)
								break
						if ends.is_empty(): break
					if ends.size() < 2: continue
					var between := true
					for c in 3:
						var p: int = d[i * 4 + c]
						if p < mini(d[ends[0] + c], d[ends[1] + c]) - 7 or p > maxi(d[ends[0] + c], d[ends[1] + c]) + 7: between = false
					if between:
						gone.append(i)
						break
			for i in gone: back[i] = 1
		# what shows through (between legs, inside a handle) has the colour of the background next to the figure and is flat
		var seen := PackedByteArray()
		seen.resize(w * h)
		var near := {}      # colour of the background, by blocks
		for i in w * h: if back[i]:
			var key := (i / w / 24) * 1000 + (i % w) / 24
			var q: Array = near.get_or_add(key, [0, 0, 0, 0])
			for c in 3: q[c] += d[i * 4 + c]
			q[3] += 1
		var like := func(i: int) -> bool:
			for r in 6: for a in range(-r, r + 1): for b in range(-r, r + 1):
				if maxi(absi(a), absi(b)) != r: continue
				var q: Array = near.get((i / w / 24 + a) * 1000 + (i % w) / 24 + b, [])
				if q and q[3] > 60: return absi(d[i * 4] - q[0] / q[3]) + absi(d[i * 4 + 1] - q[1] / q[3]) + absi(d[i * 4 + 2] - q[2] / q[3]) < 14
			return false
		for i in w * h:
			if back[i] or seen[i] or not (i % 3 == 0 and like.call(i)): continue
			seen[i] = 1
			var all := PackedInt32Array([i])
			var at := 0
			while at < all.size():
				var j := all[at]
				at += 1
				for m: int in [j - 1 if j % w > 0 else -1, j + 1 if j % w < w - 1 else -1, j - w, j + w]:
					if m < 0 or m >= w * h or back[m] or seen[m]: continue
					if absi(d[m * 4] - d[i * 4]) + absi(d[m * 4 + 1] - d[i * 4 + 1]) + absi(d[m * 4 + 2] - d[i * 4 + 2]) > 14: continue
					seen[m] = 1
					all.append(m)
			if all.size() > w * h * .0008:
				holes += 1
				for j in all: back[j] = 1
	# pieces left, largest first
	var label := PackedInt32Array()
	label.resize(w * h)
	var bits := []
	for i in w * h:
		if back[i] or label[i]: continue
		var id := bits.size() + 1
		label[i] = id
		var line := PackedInt32Array([i])
		var n := 0
		var box := Rect2i(i % w, i / w, 1, 1)
		while line.size() > 0:
			var next := PackedInt32Array()
			for j in line:
				n += 1
				box = box.expand(Vector2i(j % w, j / w))
				for m: int in [j - 1 if j % w > 0 else -1, j + 1 if j % w < w - 1 else -1, j - w, j + w]: if m >= 0 and m < w * h and not back[m] and label[m] == 0:
					label[m] = id
					next.append(m)
			line = next
		bits.append([n, box, id])
	bits = bits.filter(func(q: Array) -> bool: return q[0] > w * h * .0006)
	if bits.is_empty(): return {"ok": false, "why": "No figure was found against the background. Use a picture with a plain background, or crop"}
	bits.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0])
	var figs := bits.filter(func(q: Array) -> bool: return q[1].size.y > bits[0][1].size.y * .45 and q[0] > bits[0][0] * .15)
	figs.sort_custom(func(a: Array, b: Array) -> bool: return a[1].position.x < b[1].position.x)
	var want := int(ask.get("figure", 0))
	if want > figs.size(): return {"ok": false, "why": "There are %d figures, and number %d was asked for" % [figs.size(), want]}
	var keep := {}
	var box := Rect2i()
	if want > 0: keep[figs[want - 1][2]] = true
	elif figs.size() > 1: keep[figs[0][2]] = true
	else: for q: Array in bits: if q[1].intersects(bits[0][1].grow(int(h * .06))): keep[q[2]] = true      # small loose parts next to it are also its own
	for q: Array in bits: if keep.has(q[2]): box = q[1] if box.size == Vector2i.ZERO else box.merge(q[1])
	var mask := PackedByteArray()
	mask.resize(w * h)
	for i in w * h: mask[i] = int(keep.has(label[i]))
	box.end += Vector2i.ONE
	return {"ok": true, "image": im, "mask": mask, "w": w, "h": h, "box": box.intersection(Rect2i(0, 0, w, h)), "count": figs.size(), "holes": holes}
## [[from, to, left, right]] by height, in units of the height, x from the middle. Equal rows go together
static func _profile(mask: PackedByteArray, w: int, box: Rect2i) -> Array:
	var tall := float(box.size.y)
	var mid := box.position.x + box.size.x * .5
	var rows := []
	for y in range(box.end.y - 1, box.position.y - 1, -1):
		var a := -1
		var b := -1
		for x in range(box.position.x, box.end.x): if mask[y * w + x]:
			if a < 0: a = x
			b = x
		rows.append([(a - mid) / tall, (b + 1 - mid) / tall] if a >= 0 else (rows[-1] if rows else [0.0, 0.0]))
	return rows
static func _bands(rows: Array, many := 14) -> Array:
	var out := []      # joins neighbouring rows, always the two most alike, until there are few
	var size := maxi(1, rows.size() / 70)
	for i in range(0, rows.size(), size):
		var q := rows.slice(i, i + size)
		var l := 0.0
		var r := 0.0
		for p: Array in q:
			l += p[0] / q.size()
			r += p[1] / q.size()
		out.append([i, i + q.size(), l, r])
	while out.size() > 2:
		var best := INF
		var at := 0
		for i in out.size() - 1:
			var a: Array = out[i]
			var b: Array = out[i + 1]
			var na: float = a[1] - a[0]
			var nb: float = b[1] - b[0]
			var cost := (absf(a[2] - b[2]) + absf(a[3] - b[3])) * na * nb / (na + nb)
			if cost < best:
				best = cost
				at = i
		if out.size() <= many and best > rows.size() * .0009: break
		var a: Array = out[at]
		var b: Array = out[at + 1]
		var t: float = (a[1] - a[0]) / float(b[1] - a[0])
		out[at] = [a[0], b[1], lerpf(b[2], a[2], t), lerpf(b[3], a[3], t)]
		out.remove_at(at + 1)
	return out
## Reads a reference: proportions as numbers, so nobody has to guess them by eye
func _trace(ask: Dictionary) -> Dictionary:
	var f := _figure(ask)
	if not f.ok: return _fail(f.why, ask)
	var box: Rect2i = f.box
	var real: float = ask.tall if ask.get("tall", 0.0) > 0.0 else ask.wide * box.size.y / box.size.x if ask.get("wide", 0.0) > 0.0 else 1.0
	var guess: bool = not ask.get("tall", 0.0) > 0.0 and not ask.get("wide", 0.0) > 0.0
	var lines := []
	var rows := _profile(f.mask, f.w, box)
	var full := 0
	var same := 0
	for y in range(box.position.y, box.end.y): for x in range(box.position.x, box.end.x):
		var a: int = f.mask[y * f.w + x]
		full += a
		same += int(a == f.mask[y * f.w + box.position.x + box.end.x - 1 - x])
	var mirror := same / float(box.get_area())
	var u := "" if guess else " m"
	lines.append("Figure: %.3f wide x %.3f tall%s. %s" % [real * box.size.x / box.size.y, real, u, "No real measure was given, so its height is 1: give tall or wide" if guess else "The rest comes from the measure you gave"])
	if f.count > 1: lines.append("There are %d figures, left to right. This is number %d; ask for the others with figure" % [f.count, maxi(1, int(ask.get("figure", 1)))])
	if box.position.x <= 1 or box.position.y <= 1 or box.end.x >= f.w - 1 or box.end.y >= f.h - 1: lines.append("CAREFUL: it touches the edge of the picture. Either it is cut, or the background was taken for figure: check it in the picture")
	lines.append("Its two halves are %.0f %% equal%s" % [mirror * 100.0, ": it is seen from the front or the back, or it is symmetric" if mirror > .95 else ": it is seen from the side or at an angle, or it is not symmetric"])
	if f.holes: lines.append("%d areas inside it have the colour of the background and were taken for openings. If they are part of the figure (white on white), use a picture with another background" % f.holes)
	lines.append("Outline from the ground up. Height from-to: left edge, right edge (from the middle), width")
	for q: Array in _bands(rows): lines.append("  %.3f-%.3f: %+.3f, %+.3f, %.3f" % [q[0] * real / rows.size(), q[1] * real / rows.size(), q[2] * real, q[3] * real, (q[3] - q[2]) * real])
	lines.append("Colours, as they look in the picture (its light included). Code for albedo_color; share; where: x from-to, height from-to")
	var tones := _tones(f)
	for q: Dictionary in tones: lines.append("  Color(%.2f, %.2f, %.2f); %.0f %%; x %+.2f to %+.2f, %.2f to %.2f" % [q.c.r, q.c.g, q.c.b, q.share * 100.0, q.box[0] * real, q.box[1] * real, q.box[2] * real, q.box[3] * real])
	lines.append("CHECK in the picture that the outline follows the figure. If it takes a shadow or loses a part, change limit (now %s) or crop" % ask.get("limit", 9))
	var clean: Image = f.image.duplicate()
	var line: Image = f.image.duplicate()
	for y in f.h: for x in f.w:
		var a: int = f.mask[y * f.w + x]
		if not a: line.set_pixel(x, y, (line.get_pixel(x, y) as Color).lerp(Color(.12, .13, .15), .75))
		elif x == 0 or y == 0 or x == f.w - 1 or y == f.h - 1 or not (f.mask[y * f.w + x - 1] and f.mask[y * f.w + x + 1] and f.mask[(y - 1) * f.w + x] and f.mask[(y + 1) * f.w + x]): line.set_pixel(x, y, Color(1, .15, .75))
	_title = (ask.reference as String).get_file()
	var k: float = box.size.y / real
	var zero := Vector2(box.position.x + box.size.x * .5, box.end.y)
	var list := [{"name": "REFERENCE", "image": clean, "scale": k, "zero": zero, "flip": 1.0, "net": true, "metres": true}, {"name": "WHAT WAS UNDERSTOOD", "image": line, "tones": tones}]
	if not await _print(list, ask): return _fail("The picture could not be saved", ask)
	return {"ok": true, "image": ask.out, "text": "\n".join(lines)}
static func _tones(f: Dictionary) -> Array:
	var d: PackedByteArray = f.image.get_data()
	var pts := []
	var box: Rect2i = f.box
	for y in range(maxi(2, box.position.y), mini(f.h - 2, box.end.y), 3): for x in range(maxi(2, box.position.x), mini(f.w - 2, box.end.x), 3):
		var o: int = y * f.w + x
		if not (f.mask[o] and f.mask[o - 2] and f.mask[o + 2] and f.mask[o - 2 * f.w] and f.mask[o + 2 * f.w]): continue      # the border mixes with the background
		var i := o * 4
		pts.append([Vector3(d[i], d[i + 1], d[i + 2]) / 255.0, x, y])
	if pts.is_empty(): return []
	var mid: Array[Vector3] = [pts[pts.size() / 2][0]]
	while mid.size() < 7:      # each new colour is the one furthest from those already there
		var far: Vector3 = pts[0][0]
		var most := -1.0
		for i in range(0, pts.size(), 3):
			var near := INF
			for m in mid: near = minf(near, m.distance_squared_to(pts[i][0]))
			if near > most:
				most = near
				far = pts[i][0]
		mid.append(far)
	var sets := []
	for turn in 8:
		sets = mid.map(func(_m: Vector3) -> Array: return [])
		for p: Array in pts:
			var best := 0
			for i in mid.size(): if mid[i].distance_squared_to(p[0]) < mid[best].distance_squared_to(p[0]): best = i
			sets[best].append(p)
		for i in mid.size(): if sets[i]:
			var sum := Vector3.ZERO
			for p: Array in sets[i]: sum += p[0]
			mid[i] = sum / sets[i].size()
	for i in mid.size(): for j in i: if sets[i] and sets[j] and mid[i].distance_to(mid[j]) < .11:      # light and shadow of the same colour
		mid[j] = (mid[j] * sets[j].size() + mid[i] * sets[i].size()) / (sets[i].size() + sets[j].size())
		sets[j].append_array(sets[i])
		sets[i] = []
	var out := []
	var tall := float(box.size.y)
	for i in mid.size():
		var q: Array = sets[i]
		if q.size() < pts.size() * .015: continue
		var xs := q.map(func(p: Array) -> int: return p[1])
		var ys := q.map(func(p: Array) -> int: return p[2])
		xs.sort()
		ys.sort()
		var a := int(q.size() * .04)      # without the few that are far away
		var b := q.size() - 1 - a
		var c := box.position.x + box.size.x * .5
		out.append({"c": Color(mid[i].x, mid[i].y, mid[i].z), "share": q.size() / float(pts.size()), "box": [(xs[a] - c) / tall, (xs[b] - c) / tall, (box.end.y - ys[b]) / tall, (box.end.y - ys[a]) / tall]})
	out.sort_custom(func(p: Dictionary, q: Dictionary) -> bool: return p.share > q.share)
	return out
## The piece against the reference: where the outline differs, in centimetres
func _compare(ask: Dictionary) -> Dictionary:
	_changed()
	var f := _figure(ask)
	if not f.ok: return _fail(f.why, ask)
	var got := _open(ask)
	if got[2]: return _fail(got[2], ask)
	if got[1].size() > 1 and not ask.get("piece", ""): return _fail("Say which piece: %s" % ", ".join(got[1].map(func(q: Array) -> String: return q[0])), ask)
	var n: Node3D = got[0].make(got[1][0][0], got[1][0][1]) if got[1] else got[0]
	if n == null: return _fail("make() returned nothing", ask)
	_stage.add_child(n)
	await process_frame
	var see := _measure(n)
	if see.parts.is_empty():
		n.free()
		return _fail("There is nothing to see: no mesh was found", ask)
	var white := StandardMaterial3D.new()
	white.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	white.cull_mode = BaseMaterial3D.CULL_DISABLED
	var view: String = ask.get("view", "front")
	var lines := []
	var eye := [VIEWS.get(view, Vector3.BACK), 0.0]
	var fit := view == "fit"
	if fit:
		var found := await _find_eye(f, see, white)
		eye = found[0]
		lines.append("The camera of the reference looks like: turned %.0f degrees to the %s, %.0f degrees from above, lens of %.0f degrees" % [absf(found[1]), "left of the piece" if found[1] > 0 else "right of the piece", found[2], eye[1]])
		if found[3]: lines.append("CAREFUL: from about %s it looks almost the same. Check in the picture that it is not the other side" % found[3])
	var shot := (await _from([eye], see, white, 700))[0] as Array
	var mine: Image = shot[0]
	var used := mine.get_used_rect()
	mine = mine.get_region(used)
	var box: Rect2i = f.box
	var tall: float = see.box.size.y if not fit and view != "top" else 1.0
	var given: float = ask.tall if ask.get("tall", 0.0) > 0.0 else ask.wide * box.size.y / box.size.x if ask.get("wide", 0.0) > 0.0 else 0.0
	# same pixels per metre in both if the real height is known; if not, same height
	var ref_tall := given if given > 0.0 and not fit else tall
	var k: float = box.size.y / ref_tall
	mine.resize(maxi(1, roundi(used.size.x * (k * tall / used.size.y))), maxi(1, roundi(k * tall)), Image.INTERPOLATE_BILINEAR)
	var w := maxi(box.size.x, mine.get_width()) + 40
	var h := maxi(box.size.y, mine.get_height()) + 30
	var a := PackedByteArray()
	var b := PackedByteArray()
	a.resize(w * h)
	b.resize(w * h)
	var data := mine.get_data()
	for y in box.size.y: for x in box.size.x: a[(h - 15 - box.size.y + y) * w + (w - box.size.x) / 2 + x] = f.mask[(box.position.y + y) * f.w + box.position.x + x]
	for y in mine.get_height(): for x in mine.get_width(): b[(h - 15 - mine.get_height() + y) * w + (w - mine.get_width()) / 2 + x] = int(data[(y * mine.get_width() + x) * 4 + 3] > 127)
	# the middle of both boxes may not be the same point of the thing: try a few steps aside
	var best := -1.0
	var slide := 0
	for dx in range(-w / 10, w / 10 + 1, 2):
		var both := 0
		var any := 0
		for y in range(0, h, 2): for x in range(maxi(0, dx), mini(w, w + dx), 2):
			var p := a[y * w + x]
			var q := b[y * w + x - dx]
			both += p & q
			any += p | q
		var score := both / float(maxi(1, any))
		if score > best:
			best = score
			slide = dx
	var diff := Image.create_empty(w, h, false, Image.FORMAT_RGB8)
	diff.fill(Color(.19, .205, .225))
	var moved := PackedByteArray()
	moved.resize(w * h)
	var both := 0
	var any := 0
	for y in h: for x in w:
		var q := b[y * w + x - slide] if x - slide >= 0 and x - slide < w else 0
		moved[y * w + x] = q
		var p := a[y * w + x]
		both += p & q
		any += p | q
		if p or q: diff.set_pixel(x, y, Color(.62, .65, .68) if p and q else Color(.95, .22, .18) if p else Color(.20, .55, 1.0))
	var score := both / float(maxi(1, any))
	lines.push_front("%s against %s, %s view: the outlines match %.0f %%. %s" % [("%s %s" % [got[1][0][0], got[1][0][1]]) if got[1] else (ask.target as String).get_file(), (ask.reference as String).get_file(), view, score * 100.0, "Very close: go on to joints, colour and details" if score > .94 else "Close: fix the largest differences" if score > .85 else "Far: the large shapes come first"])
	var frame := Rect2i(0, 0, w, h)
	var pa := _profile(a, w, Rect2i(0, h - 15 - box.size.y, w, box.size.y))
	var pb := _profile(moved, w, Rect2i(0, h - 15 - mine.get_height(), w, mine.get_height()))
	if not fit:
		var wide := (box.size.x / k)
		lines.append("Reference %.3f wide x %.3f tall m; yours %.3f x %.3f%s" % [wide, box.size.y / k, mine.get_width() / k, mine.get_height() / k, "" if given > 0.0 else ". The height of the reference was not given, so yours was taken"])
		var rows := []
		for y in mini(pa.size(), pb.size()): rows.append([pb[y][0] * pb.size() / k - pa[y][0] * pa.size() / k, pb[y][1] * pb.size() / k - pa[y][1] * pa.size() / k])
		var bad := []
		for q: Array in _bands(rows.map(func(r: Array) -> Array: return [r[0] / ref_tall, r[1] / ref_tall]), 10): for side in 2:
			var d: float = q[2 + side] * ref_tall
			if absf(d) > ref_tall * .012 and q[1] - q[0] > rows.size() * .015: bad.append([absf(d) * (q[1] - q[0]), "  %.2f-%.2f m high, %s edge: %.1f cm %s" % [q[0] / k, q[1] / k, ["left", "right"][side], absf(d) * 100.0, "too far out" if (d < 0) == (side == 0) else "too far in"]])
		bad.sort_custom(func(p: Array, q: Array) -> bool: return p[0] > q[0])
		if bad:
			lines.append("Largest differences of the outline first (left and right as in the picture):")
			lines.append_array(bad.slice(0, 8).map(func(q: Array) -> String: return q[1]))
		else: lines.append("No edge of the outline is off by more than %.1f cm" % (ref_tall * 1.2))
	lines.append("Red: the reference has it and yours does not. Blue: yours has it and the reference does not. The outline says nothing about depth or about what is inside it")
	var one := {"mode": "shaded", "own": false, "marks": [], "focus": [], "box": see.box}
	_lights.visible = true
	_grid.visible = false
	var own: Image
	if fit:
		var v := _tiny[0]
		var c: Camera3D = v.get_child(0)
		var env := c.environment
		c.environment = _env
		v.size = Vector2i(700, 700)
		v.msaa_3d = Viewport.MSAA_4X
		v.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		for i in 3: await process_frame
		await RenderingServer.frame_post_draw
		own = v.get_texture().get_image().get_region(used.grow(20).intersection(Rect2i(0, 0, 700, 700)))
		v.render_target_update_mode = SubViewport.UPDATE_DISABLED
		v.msaa_3d = Viewport.MSAA_DISABLED
		c.environment = env
	else: own = (await _photo([[view, one]]))[0].image
	n.queue_free()
	await process_frame
	var err := _errors(ask)
	_title = "%s against %s: %.0f %%" % [ask.get("piece", (ask.target as String).get_file()), (ask.reference as String).get_file(), score * 100.0]
	await _print([{"name": "REFERENCE", "image": f.image.get_region(box.grow(12).intersection(Rect2i(0, 0, f.w, f.h)))}, {"name": "YOURS", "image": own}, {"name": "DIFFERENCE", "image": diff}], ask)
	return {"ok": err.is_empty(), "image": ask.out, "text": "\n".join(err.map(func(t: String) -> String: return "ERROR " + t) + lines)}
## The point of view from which the piece looks most like the reference: [[direction, lens], turn, height in degrees]
func _find_eye(f: Dictionary, see: Dictionary, k: Material) -> Array:
	const N := 40
	var box: Rect2i = f.box
	var want := Image.create_empty(box.size.x, box.size.y, false, Image.FORMAT_L8)
	for y in box.size.y: for x in box.size.x: if f.mask[(box.position.y + y) * f.w + box.position.x + x]: want.set_pixel(x, y, Color.WHITE)
	want.resize(N, N, Image.INTERPOLATE_BILINEAR)
	var goal := want.get_data()
	var shape := box.size.x / float(box.size.y)
	var best := [-1.0, 0.0, 0.0, 35.0]
	var first := []
	for turn in 4:
		var tries := []
		if turn == 0: for yaw in range(-180, 180, 15): for up: int in [0, 14, 28, 45]: tries.append([yaw, up, 35.0])
		else:
			var s: float = [0, 7.0, 3.5, 1.8][turn]
			for a in range(-1, 2): for b in range(-1, 2): for c in range(-1, 2): tries.append([best[1] + a * s, clampf(best[2] + b * s, -30.0, 85.0), clampf(best[3] * (1.0 + c * s * .05), 6.0, 90.0)])
		var seen := await _from(tries.map(func(t: Array) -> Array: return [_way(t[0], t[1]), t[2]]), see, k, 128)
		for i in tries.size():
			var im: Image = seen[i][0]
			var used := im.get_used_rect()
			if used.size.x < 2 or used.size.y < 2: continue
			var ratio := used.size.x / float(used.size.y) / shape
			im = im.get_region(used)
			im.resize(N, N, Image.INTERPOLATE_BILINEAR)
			var d := im.get_data()
			var both := 0
			var any := 0
			for j in N * N:
				var p := int(goal[j] > 127)
				var q := int(d[j * 4 + 3] > 127)
				both += p & q
				any += p | q
			var score := both / float(any) * minf(ratio, 1.0 / ratio)
			if turn == 0: first.append([score, tries[i][0]])
			if score > best[0]: best = [score, tries[i][0], tries[i][1], tries[i][2]]
	var other := ""      # a square box looks the same from several sides
	var top := 0.0
	for q: Array in first: top = maxf(top, q[0])
	for q: Array in first: if q[0] > top - .015 and absf(angle_difference(deg_to_rad(q[1]), deg_to_rad(best[1]))) > .6: other = "%.0f degrees to the %s" % [absf(q[1]), "left" if q[1] > 0 else "right"]
	return [[_way(best[1], best[2]), best[3]], best[1], best[2], other]
static func _way(yaw: float, up: float) -> Vector3: return Basis(Vector3.UP, deg_to_rad(yaw)) * Basis(Vector3.RIGHT, deg_to_rad(-up)) * Vector3.BACK

# --- through the camera of a reference ----------------------------------------------------------------------------------
## Pictures large, with a grid in their own pixels, to place marks. refs: [{path, zone: [x0, y0, x1, y1], marks: {name: [x, y]}, found: {name: [x, y]}, lines: [[x, y, x, y, colour]]}]
func _look(ask: Dictionary) -> Dictionary:
	var list := []
	for q: Dictionary in ask.refs:
		var im := Image.load_from_file(ProjectSettings.globalize_path(q.path))
		if im == null: return _fail("The reference could not be read: %s" % q.path, ask)
		list.append(_zoomed(im, q, 1300 if ask.refs.size() == 1 else 800))
	_title = "Pixels of each picture: x to the right, y down"
	if list.size() > 1: ask.cols = 2
	if not await _print(list, ask): return _fail("The picture could not be saved", ask)
	return {"ok": true, "image": ask.out, "text": ask.get("say", "")}
func _zoomed(im: Image, q: Dictionary, wide: int) -> Dictionary:
	if im.is_compressed(): im.decompress()
	im.convert(Image.FORMAT_RGB8)
	var z := Rect2i(Vector2i.ZERO, im.get_size())
	if q.get("zone", []): z = Rect2i(int(q.zone[0]), int(q.zone[1]), int(q.zone[2] - q.zone[0]), int(q.zone[3] - q.zone[1])).intersection(z)
	im = im.get_region(z)
	var k := minf(wide / float(z.size.x), wide * (.95 if wide > 1000 else .75) / z.size.y)
	im.resize(maxi(1, int(z.size.x * k)), maxi(1, int(z.size.y * k)), Image.INTERPOLATE_CUBIC)
	return {"name": q.get("name", (q.path as String).get_file()), "image": im, "grid": {"from": Vector2(z.position), "k": k, "marks": q.get("marks", {}), "found": q.get("found", {}), "lines": q.get("lines", [])}}
func _pixels(font: Font, q: Dictionary) -> void:
	var r: Rect2 = q.rect
	var g: Dictionary = q.grid
	var k: float = g.k * q.zoom
	var step := 1
	for w: int in [1, 2, 5, 10, 20, 50, 100, 200, 500]:
		step = w
		if w * k >= 34.0: break
	for ax in 2:
		var from: float = g.from[ax]
		for i in range(ceili(from / step), floori((from + r.size[ax] / k) / step) + 1):
			var p := r.position[ax] + (i * step - from) * k
			var strong := i % 5 == 0
			_paper.draw_line(Vector2(p, r.position.y) if ax == 0 else Vector2(r.position.x, p), Vector2(p, r.end.y) if ax == 0 else Vector2(r.end.x, p), Color(.2, .95, 1, .55 if strong else .22), 1.0)
			if i % 2 and not strong: continue
			var at := Vector2(p + 2, r.end.y - 5) if ax == 0 else Vector2(r.position.x + 3, p - 2)
			_paper.draw_string_outline(font, at, str(i * step), HORIZONTAL_ALIGNMENT_LEFT, -1, 12, 4, Color(0, 0, 0, .85))
			_paper.draw_string(font, at, str(i * step), HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color(1, .95, .4))
	var to := func(p: Array) -> Vector2: return r.position + (Vector2(p[0], p[1]) - g.from) * k
	for l: Array in g.lines:
		var a: Vector2 = to.call([l[0], l[1]])
		var b: Vector2 = to.call([l[2], l[3]])
		if r.has_point(a) and r.has_point(b): _paper.draw_line(a, b, Color(l[4]), 2.5, true)
	for n: String in g.marks:
		var p: Vector2 = to.call(g.marks[n])
		if not r.has_point(p): continue
		_paper.draw_arc(p, 6, 0, TAU, 20, Color.BLACK, 3.5, true)
		_paper.draw_arc(p, 6, 0, TAU, 20, Color(1, .95, .2), 1.5, true)
		_paper.draw_string_outline(font, p + Vector2(8, -6), n, HORIZONTAL_ALIGNMENT_LEFT, -1, 13, 5, Color.BLACK)
		_paper.draw_string(font, p + Vector2(8, -6), n, HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color(1, .95, .2))
	for n: String in g.found:      # where the solved point falls
		var p: Vector2 = to.call(g.found[n])
		if r.has_point(p): for d: Vector2 in [Vector2(5, 5), Vector2(5, -5)]: _paper.draw_line(p - d, p + d, Color(1, .15, .75), 2.0, true)

## The piece seen by that camera, in a picture of size px. how: real, id, normal, albedo
## Hides what is not in the list: a sheet of a head is compared with the head, not with the whole beast
# --- simplify: cubes out, boxes in ----------------------------------------------------------------------------------------
## The piece, and for each of its meshes the cubes that made it: [node, [[MeshInstance3D, cubes], ...], error]
func _from_cubes(ask: Dictionary) -> Array:
	_changed()
	var out: bool = ask.get("op", "") == "neutral"      # asked by export or view, not by simplify
	var kit: GDScript = load("res://voxel_forge/cubes.gd") if FileAccess.file_exists("res://voxel_forge/cubes.gd") else null
	if kit == null or not "made" in kit: return [null, [], "%s pieces made with voxel_forge/cubes.gd%s, and this project has none, or an old one: copy voxel_forge/ again" % ["export and view need" if out else "simplify works with", " or written in JSON" if out else ""]]
	var got := _open(ask)
	if got[2]: return [null, [], got[2]]
	if got[1].is_empty(): return [null, [], "%s a library: a script with LIST and make(name, state)" % ("export and view need cubes.gd or JSON, and from a script" if out else "simplify needs")]
	if got[1].size() > 1 and not ask.get("piece", ""): return [null, [], "Say which piece: %s" % ", ".join(got[1].map(func(q: Array) -> String: return "%s %s" % [q[0], q[1]]))]
	kit.made = []
	var n: Node3D = got[0].make(got[1][0][0], got[1][0][1])
	var made: Array = kit.made
	kit.made = null
	if n == null: return [null, [], "make() returned nothing"]
	var pairs := []
	var other := []
	for o: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false) + ([n] if n is MeshInstance3D else []):
		if o.mesh == null: continue
		if o.mesh is ArrayMesh and o.mesh.get_blend_shape_count() > 0: continue      # a face that moves stays as it is
		# a part may have been moved after it was made: what the shader reads says which one it is, and its corners say where it went
		var mine := _marks_of(o.mesh)
		var hit := made.filter(func(q: Array) -> bool: return _marks_of(q[1]) == mine)
		if hit: pairs.append([o, hit[0][0], _went(_corners(hit[0][1]), _corners(o.mesh))])
		else: other.append(String(o.name))
	if other:
		n.free()
		var why := "export and view need a piece made with cubes.gd, or written in JSON" if out else "simplify cannot read them"
		return [null, [], "These meshes do not come straight from cubes.gd: %s. %s" % [", ".join(other.slice(0, 8)), "Use the state that has its parts loose, not joined in one mesh" if made.size() > 1 else why]]
	# parts that turned the same way share a frame, and only inside one can it be known which faces would flicker: [node, cubes, frame, move in it, its number]
	var frames := [Transform3D()]
	for q: Array in pairs:
		var t: Transform3D = q[2]
		var k := 0
		while k < frames.size() and not _straight(frames[k].affine_inverse() * t): k += 1
		if k == frames.size(): frames.append(t)
		q[2] = frames[k]
		q.append_array([frames[k].affine_inverse() * t, k])
	return [n, pairs, "" if pairs else "The piece has no mesh"]
static func _marks_of(m: Mesh) -> Array:
	var ar := m.surface_get_arrays(0) if m.get_surface_count() == 1 else []
	return [ar[Mesh.ARRAY_TEX_UV], ar[Mesh.ARRAY_TEX_UV2]] if ar else []
## The move that takes some corners to the others
static func _went(a: PackedVector3Array, b: PackedVector3Array) -> Transform3D:
	if a == b: return Transform3D()
	var i := [0, 0, 0, 0]
	var best := [0.0, 0.0, 0.0]
	for k in a.size(): if a[k].distance_to(a[0]) > best[0]: best[0] = a[k].distance_to(a[0]); i[1] = k
	for k in a.size():
		var v := (a[i[1]] - a[0]).cross(a[k] - a[0]).length()
		if v > best[1]: best[1] = v; i[2] = k
	for k in a.size():
		var v := absf((a[i[1]] - a[0]).cross(a[i[2]] - a[0]).dot(a[k] - a[0]))
		if v > best[2]: best[2] = v; i[3] = k
	var from := Basis(a[i[1]] - a[0], a[i[2]] - a[0], a[i[3]] - a[0])
	var to := Basis(b[i[1]] - b[0], b[i[2]] - b[0], b[i[3]] - b[0])
	var t := Transform3D(to * from.inverse(), Vector3.ZERO)
	t.origin = b[0] - t.basis * a[0]
	return t
## Without a turn, simplify can move it itself, and then it sees which faces would flicker
static func _straight(t: Transform3D) -> bool:
	for i in 3: for j in 3: if (i == j and t.basis[i][j] <= 0.0) or (i != j and absf(t.basis[i][j]) > 1e-4): return false
	return true
static func _corners(m: Mesh) -> PackedVector3Array:
	var out := PackedVector3Array()
	for s in m.get_surface_count(): out.append_array(m.surface_get_arrays(s)[Mesh.ARRAY_VERTEX])
	return out
func _cells(ask: Dictionary) -> Dictionary:
	var got := _from_cubes(ask)
	if got[2]: return _fail(got[2], ask)
	var l := []
	var tris := 0
	for q: Array in got[1]:
		var c: RefCounted = q[1]
		tris += _corners(q[0].mesh).size() / 3
		l.append({"name": String(q[0].name), "size": c.size, "grain": c.grain, "move": [q[3].basis.x.x, q[3].basis.y.y, q[3].basis.z.z, q[3].origin.x, q[3].origin.y, q[3].origin.z], "frame": q[4], "cells": c.cells.keys().map(func(p: Vector3i) -> Array:
			var out := [p.x, p.y, p.z, 0]
			for d: Vector3i in c.DIRS:
				var k: Color = c.seen(p, d) if c.has_method("seen") and not c.cells.has(p + d) else (c.drawn.get(d, {}) as Dictionary).get(p, c.cells[p])
				out.append((roundi(clampf(k.r, 0, 1) * 255) << 16) + (roundi(clampf(k.g, 0, 1) * 255) << 8) + roundi(clampf(k.b, 0, 1) * 255) + (1 << 24 if k.a > 1.0 else 0))
			return out)})
	got[0].free()
	var f := FileAccess.open(ask.into, FileAccess.WRITE)
	f.store_string(JSON.stringify(l))
	f.close()
	return {"ok": true, "text": "", "tris": tris, "meshes": l.size()}
## The whole piece in the file of native/forge: from there it goes to any engine, without this one
func _neutral(ask: Dictionary) -> Dictionary:
	_changed()
	var rig: GDScript = load("res://voxel_forge/rig.gd") if FileAccess.file_exists("res://voxel_forge/rig.gd") else null
	if rig and "apart" in rig: rig.apart = true
	var got := _from_cubes(ask)
	if rig and "apart" in rig: rig.apart = false
	if got[2]: return _fail(got[2], ask)
	var n: Node3D = got[0]
	var out := {"name": ask.get("piece", "") if ask.get("piece", "") else "piece", "bones": [], "parts": [], "faces": [], "clips": []}
	var sk: Skeleton3D = n.find_children("*", "Skeleton3D", true, false).pop_front()
	var flat := func(l: Array) -> Array: return l.reduce(func(a: Array, v: Variant) -> Array: a.append_array([v.x, v.y, v.z]); return a, [])
	if sk: for i in sk.get_bone_count():
		var t := sk.get_bone_rest(i)
		out.follow = sk.get_meta("follow", {})
		var q := t.basis.get_rotation_quaternion()
		out.bones.append({"name": sk.get_bone_name(i), "parent": sk.get_bone_name(sk.get_bone_parent(i)) if sk.get_bone_parent(i) >= 0 else "", "at": flat.call([t.origin]), "turn": [q.x, q.y, q.z, q.w]})
	var bone := func(o: MeshInstance3D) -> String:
		var b: Variant = o.mesh.surface_get_arrays(0)[Mesh.ARRAY_BONES]
		return sk.get_bone_name(b[0]) if sk and b else ""
	for q: Array in got[1]:
		var c: RefCounted = q[1]
		var t: Transform3D = (Transform3D() if sk else _in_piece(n, q[0])) * q[2] * q[3] * Transform3D(Basis.from_scale(Vector3.ONE * c.size), Vector3.ZERO) * Transform3D(Basis(), c.move - Vector3(.5, 0, .5))
		var l := []
		for p: Vector3i in c.cells:
			l.append_array([p.x, p.y, p.z])
			for d: Vector3i in c.DIRS:
				var k: Color = c.seen(p, d) if not c.cells.has(p + d) else c.cells[p]
				l.append((roundi(clampf(k.r, 0, 1) * 255) << 16) + (roundi(clampf(k.g, 0, 1) * 255) << 8) + roundi(clampf(k.b, 0, 1) * 255) + (1 << 24 if k.a > 1.0 else 0))
		out.parts.append({"name": String(q[0].name), "bone": bone.call(q[0]), "put": flat.call([t.basis.x, t.basis.y, t.basis.z, t.origin]), "cells": l})
	for o: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false):
		if not o.mesh is ArrayMesh or o.mesh.get_blend_shape_count() == 0: continue
		var ar: Array = o.mesh.surface_get_arrays(0)
		var at: Array = Array(ar[Mesh.ARRAY_INDEX]) if ar[Mesh.ARRAY_INDEX] else range(ar[Mesh.ARRAY_VERTEX].size())
		for i in range(0, at.size(), 3):      # Godot draws the side whose corners go as a clock; the others, the opposite one
			var k: int = at[i + 1]
			at[i + 1] = at[i + 2]
			at[i + 2] = k
		var pick := func(l: PackedVector3Array) -> Array: return flat.call(at.map(func(i: int) -> Vector3: return l[i]))
		var inks := []
		for i in range(0, at.size(), 3):
			var k: Color = ar[Mesh.ARRAY_COLOR][at[i]].linear_to_srgb()
			inks.append((roundi(clampf(k.r, 0, 1) * 255) << 16) + (roundi(clampf(k.g, 0, 1) * 255) << 8) + roundi(clampf(k.b, 0, 1) * 255))
		var shapes := {}
		var others: Array = o.mesh.surface_get_blend_shape_arrays(0)
		for i in others.size(): shapes[String(o.mesh.get_blend_shape_name(i))] = pick.call(others[i][Mesh.ARRAY_VERTEX])
		out.faces.append({"name": String(o.name), "bone": bone.call(o), "points": pick.call(ar[Mesh.ARRAY_VERTEX]), "inks": inks, "shapes": shapes})
	var play: AnimationPlayer = n.find_children("*", "AnimationPlayer", true, false).pop_front()
	if play and sk: for k: String in play.get_animation_list():
		var a := play.get_animation(k)
		var l := []
		for i in a.get_track_count():
			var who := String(a.track_get_path(i).get_concatenated_subnames())
			var kind := a.track_get_type(i)
			if sk.find_bone(who) < 0 or not kind in [Animation.TYPE_ROTATION_3D, Animation.TYPE_POSITION_3D]: continue
			var times := range(a.track_get_key_count(i)).map(func(j: int) -> float: return a.track_get_key_time(i, j))
			var keys := []
			for j in times.size():
				var v: Variant = a.track_get_key_value(i, j)
				keys.append_array([v.x, v.y, v.z, v.w] if v is Quaternion else [v.x, v.y, v.z])
			l.append({"bone": who, "times": times, ("turns" if kind == Animation.TYPE_ROTATION_3D else "places"): keys})
		out.clips.append({"name": k, "tracks": l})
	n.free()
	var f := FileAccess.open(ask.into, FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "", false, true))
	f.close()
	return {"ok": true, "text": ""}
static func _in_piece(n: Node, o: Node3D) -> Transform3D:
	var t := Transform3D()
	while o and o != n:
		t = o.transform * t
		o = o.get_parent() as Node3D
	return t
## Changes each mesh for its boxes, joins them and saves a scene that needs no code
func _boxes(ask: Dictionary) -> Dictionary:
	var got := _from_cubes(ask)
	if got[2]: return _fail(got[2], ask)
	var n: Node3D = got[0]
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(ask.boxes))
	var im := Image.load_from_file(ask.picture)
	var pic := ImageTexture.create_from_image(im)
	var groups := {}      # those with the same skeleton and material become one
	var looks := {}
	for i in got[1].size():
		var o: MeshInstance3D = got[1][i][0]
		var c: RefCounted = got[1][i][1]
		var put: Transform3D = o.transform * got[1][i][2]
		var from: Array = o.mesh.surface_get_arrays(0)
		var look := o.material_override if o.material_override else o.get_active_material(0)
		if not looks.has(look): looks[look] = _boxed(look, pic)
		var key := [o.get_parent(), look, o.skin]
		if not groups.has(key):
			var t := SurfaceTool.new()
			t.begin(Mesh.PRIMITIVE_TRIANGLES)
			groups[key] = [t, o, 0]
		var g: Array = groups[key]
		var t: SurfaceTool = g[0]
		for f: Dictionary in d.parts[i].faces:
			var side := int(f.d)
			var pack := Vector2(int(f.u[0]) + int(f.u[1]) * 128 + side * 16384 + (131072 if c.grain < 1.0 else 0), (int(f.cell[0]) + 128) + (int(f.cell[1]) + 64) * 256 + (int(f.cell[2]) + 128) * 65536)
			for k in 4:
				var x := 1.0 if k in [1, 2] else 0.0
				var y := 1.0 if k > 1 else 0.0
				if from[Mesh.ARRAY_BONES]:
					t.set_bones(PackedInt32Array([from[Mesh.ARRAY_BONES][0], 0, 0, 0]))
					t.set_weights(PackedFloat32Array([1, 0, 0, 0]))
				t.set_normal((put.basis * Vector3(f.n[0], f.n[1], f.n[2])).normalized())
				t.set_color(Color(x, y, 1, int(f.edges) / 31.0))
				t.set_uv(Vector2(f.uv[0] + f.uv[2] * x, f.uv[1] + f.uv[3] * y))
				t.set_uv2(pack)
				t.add_vertex(put * Vector3(f.at[k][0], f.at[k][1], f.at[k][2]))
			for k: int in [0, 2, 1, 0, 3, 2] if f.turn else [0, 1, 2, 0, 2, 3]: t.add_index(g[2] + k)
			g[2] += 4
	for key: Array in groups:
		var g: Array = groups[key]
		var o := MeshInstance3D.new()
		o.name = "body" if groups.size() == 1 else String(g[1].name)
		o.mesh = g[0].commit()
		o.material_override = looks[key[1]]
		o.skin = key[2]
		key[0].add_child(o)
		if g[1].skin: o.skeleton = NodePath("..")
		g.append(o)
	for q: Array in got[1]: q[0].free()
	for key: Array in groups: if groups.size() == 1: groups[key][3].name = "body"
	n.name = String(ask.save).get_file().get_basename().to_pascal_case()
	for o: Node in n.find_children("*", "", true, false): o.owner = n
	var s := PackedScene.new()
	var bad := s.pack(n)
	if bad == OK: bad = ResourceSaver.save(s, ask.save, ResourceSaver.FLAG_COMPRESS)
	n.free()
	return {"ok": true, "text": ""} if bad == OK else _fail("The scene could not be saved in %s: %s" % [ask.save, error_string(bad)], ask)
static func _boxed(look: Material, pic: Texture2D) -> Material:
	var k: Material = look.duplicate() if look else StandardMaterial3D.new()
	if k is ShaderMaterial:
		k.set_shader_parameter("boxed", true)
		k.set_shader_parameter("drawing", pic)
	elif k is BaseMaterial3D:
		k.vertex_color_use_as_albedo = false
		k.albedo_texture = pic
		k.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
		k.texture_repeat = false
	return k

# --- voxelize: any mesh in, cubes out -------------------------------------------------------------------------------------
## Writes what is seen of the piece as whole arrays: one by one, a million of triangles would take minutes here
func _mesh_out(ask: Dictionary) -> Dictionary:
	_changed()
	var got := _open(ask)
	if got[2]: return _fail(got[2], ask)
	if got[1].size() > 1 and not ask.get("piece", ""): return _fail("Say which piece: %s" % ", ".join(got[1].map(func(q: Array) -> String: return "%s %s" % [q[0], q[1]])), ask)
	var n: Node3D = got[0].make(got[1][0][0], got[1][0][1]) if got[1] else got[0]
	if n == null: return _fail("make() returned nothing", ask)
	_stage.add_child(n)
	await process_frame
	var lack := _only(n, ask)
	if lack:
		n.free()
		return _fail(lack, ask)
	var turn := Basis(Vector3.UP, deg_to_rad(float(ask.get("turn", 0.0))))
	var looks := StreamPeerBuffer.new()
	var body := StreamPeerBuffer.new()
	var known := {}
	var many := 0
	for o: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false) + ([n] if n is MeshInstance3D else []):
		if o.mesh == null or not o.is_visible_in_tree(): continue
		for i in o.mesh.get_surface_count():
			if o.mesh is ArrayMesh and o.mesh.surface_get_primitive_type(i) != Mesh.PRIMITIVE_TRIANGLES: continue
			var ar: Array = o.mesh.surface_get_arrays(i)
			var k: Material = o.get_active_material(i)
			if not known.has(k):
				known[k] = known.size()
				var tint := Color.WHITE
				var im: Image
				if k is BaseMaterial3D:
					tint = k.albedo_color
					if k.albedo_texture: im = k.albedo_texture.get_image()
				if im:
					im = im.duplicate()
					if im.is_compressed(): im.decompress()
					im.clear_mipmaps()
					im.convert(Image.FORMAT_RGBA8)
				looks.put_u32(im.get_width() if im else 0)
				looks.put_u32(im.get_height() if im else 0)
				looks.put_u32(1 if im and k.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED else 0)      # leaves: what is clear is not there
				for c: float in [tint.r, tint.g, tint.b]: looks.put_float(c)
				if im: looks.put_data(im.get_data())
			var ps: PackedVector3Array = Transform3D(turn, Vector3.ZERO) * o.global_transform * (ar[Mesh.ARRAY_VERTEX] as PackedVector3Array)
			var at: PackedInt32Array = ar[Mesh.ARRAY_INDEX] if ar[Mesh.ARRAY_INDEX] else PackedInt32Array()
			var inks: bool = ar[Mesh.ARRAY_COLOR] != null and (k is ShaderMaterial or k is BaseMaterial3D and k.vertex_color_use_as_albedo)
			for v: int in [known[k], ps.size(), at.size(), 1 if ar[Mesh.ARRAY_TEX_UV] else 0, 0 if not inks else 1 if k is BaseMaterial3D and k.vertex_color_is_srgb else 2]: body.put_u32(v)
			body.put_data(ps.to_byte_array())
			if ar[Mesh.ARRAY_TEX_UV]: body.put_data((ar[Mesh.ARRAY_TEX_UV] as PackedVector2Array).to_byte_array())
			if inks: body.put_data((ar[Mesh.ARRAY_COLOR] as PackedColorArray).to_byte_array())
			body.put_data(at.to_byte_array())
			many += 1
	n.free()
	if many == 0: return _fail("There is no mesh to read", ask)
	var f := FileAccess.open(ask.into, FileAccess.WRITE)
	f.store_buffer("VXM1".to_ascii_buffer())
	f.store_float(float(ask.cubes))
	for v: int in [int(ask.colours), int(bool(ask.get("mirror", false))), known.size()]: f.store_32(v)
	f.store_buffer(looks.data_array)
	f.store_32(many)
	f.store_buffer(body.data_array)
	f.close()
	return {"ok": true, "text": ""}
## A scene with those cubes, that needs no code. The same file is what cubes.gd reads
func _cubed(ask: Dictionary) -> Dictionary:
	var own := "res://voxel_forge/cubes.gd"
	var kit: GDScript = load(own) if FileAccess.file_exists(own) else load(get_script().resource_path.get_base_dir().path_join("../project/voxel_forge/cubes.gd"))
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(ask.cubes))
	var c: RefCounted = kit.new(d.cube)
	c.read(ask.cubes, Vector3i(0, 0, -int(d.size[2]) / 2))
	c.move = Vector3(.5, 0, .5)
	var n := Node3D.new()
	n.name = String(ask.save).get_file().get_basename().to_pascal_case()
	var o := MeshInstance3D.new()
	o.name = "cubes"
	o.mesh = c.mesh()
	var k := StandardMaterial3D.new()
	k.vertex_color_use_as_albedo = true
	k.roughness = .9
	o.material_override = k
	n.add_child(o)
	o.owner = n
	var tris: int = o.mesh.surface_get_array_len(0) / 3
	var s := PackedScene.new()
	var bad := s.pack(n)
	if bad == OK: bad = ResourceSaver.save(s, ask.save, ResourceSaver.FLAG_COMPRESS)
	n.free()
	return {"ok": true, "text": "", "tris": tris} if bad == OK else _fail("The scene could not be saved in %s: %s" % [ask.save, error_string(bad)], ask)

func _only(n: Node3D, ask: Dictionary) -> String:
	var want: Array = ask.get("only", [])
	if want.is_empty(): return ""
	var names := []
	var kept := 0
	for o: Node in n.find_children("*", "GeometryInstance3D", true, false):
		var who := String(o.name).replace("_", ".")
		names.append(who)
		if want.any(func(w: String) -> bool: return who.begins_with(w.replace("_", "."))): kept += 1
		else: o.visible = false
	return "" if kept else "None of those parts is in the piece. There are: %s" % ", ".join(names.slice(0, 40))
## The piece as it is, through many cameras, each to its own file: for critique, that looks for the framing of a picture
func _shots(ask: Dictionary) -> Dictionary:
	_changed()
	var got := _open(ask)
	if got[2]: return _fail(got[2], ask)
	if got[1].size() > 1 and not ask.get("piece", ""): return _fail("Say which piece: %s" % ", ".join(got[1].map(func(q: Array) -> String: return q[0])), ask)
	var n: Node3D = got[0].make(got[1][0][0], got[1][0][1]) if got[1] else got[0]
	if n == null: return _fail("make() returned nothing", ask)
	for p: AnimationPlayer in n.find_children("*", "AnimationPlayer", true, false): p.autoplay = ""
	_stage.add_child(n)
	await process_frame
	var lack := _only(n, ask)
	if lack:
		n.free()
		return _fail(lack, ask)
	var see := _measure(n)
	if see.parts.is_empty():
		n.free()
		return _fail("There is nothing to see: no mesh was found", ask)
	see.named = _named(see)
	var own := not n.find_children("*", "WorldEnvironment", true, false).is_empty()
	_lights.visible = not own
	_grid.visible = false
	var how: String = ask.get("how", "own" if own else "real")
	var sun := _lit(ask.light) if ask.get("light") and not own else null
	if sun: how = "lit"
	for i in ask.cams.size():
		if ask.get("suns"):      # the same place under many suns
			if sun: sun.free()
			sun = _lit(ask.suns[i])
			how = "lit"
		(await _through(ask.cams[i], Vector2i(int(ask.size[0]), int(ask.size[1])), how, see)).save_png("%s%d.png" % [ask.into, i])
	if sun: sun.free()
	_lights.visible = true
	var parts := {}
	for q: Array in see.named: parts[q[0]] = [q[1].get_center().x, q[1].get_center().y, q[1].get_center().z, q[1].get_longest_axis_size()]
	var names: Array = see.parts.map(func(q: Array) -> String: return String(q[0].name))
	var c: Vector3 = see.box.get_center()
	n.queue_free()
	await process_frame
	var err := _errors(ask)
	return {"ok": err.is_empty(), "text": "\n".join(err), "middle": [c.x, c.y, c.z], "tall": see.box.size.y, "parts": parts, "own": own, "names": names}
var _sky: Environment
## The light of a picture, as critique found it: one sun and what comes from everywhere. Colours in linear light
func _lit(q: Dictionary) -> DirectionalLight3D:
	_lights.visible = false
	var tone := func(a: Array) -> Array:      # colour and energy
		var m: float = maxf(maxf(a[0], a[1]), maxf(a[2], .0001))
		return [Color(a[0] / m, a[1] / m, a[2] / m).linear_to_srgb(), m]
	_sky = Environment.new()
	_sky.background_mode = Environment.BG_CLEAR_COLOR
	_sky.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	var far: Array = tone.call(q.ambient)
	_sky.ambient_light_color = far[0]
	_sky.ambient_light_energy = far[1]
	_sky.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	var l := DirectionalLight3D.new()
	var near: Array = tone.call(q.sun)
	l.light_color = near[0]
	l.light_energy = near[1]
	l.light_specular = 0.0
	l.shadow_enabled = q.get("shadow", true)
	_stage.add_child(l)
	var to := Vector3(q.to[0], q.to[1], q.to[2]).normalized()      # from the piece to the sun
	l.look_at_from_position(Vector3.ZERO, -to, Vector3.RIGHT if absf(to.y) > .99 else Vector3.UP)
	return l
func _through(cam: Dictionary, px: Vector2i, how: String, see: Dictionary) -> Image:
	if _eye == null:
		_eye = SubViewport.new()
		_eye.world_3d = _world
		_eye.transparent_bg = true
		var n := Camera3D.new()
		_eye.add_child(n)
		root.add_child(_eye)
	var c: Camera3D = _eye.get_child(0)
	_eye.size = px
	_eye.transparent_bg = how != "own"
	_eye.msaa_3d = Viewport.MSAA_4X if how in ["real", "own", "lit"] else Viewport.MSAA_DISABLED
	_eye.debug_draw = Viewport.DEBUG_DRAW_UNSHADED if how == "albedo" else Viewport.DEBUG_DRAW_DISABLED
	c.environment = null if how == "own" else _env if how == "real" else _sky if how == "lit" else _tiny_env()
	var v := func(a: Array) -> Vector3: return Vector3(a[0], a[1], a[2])
	c.global_transform = Transform3D(Basis(v.call(cam.right), v.call(cam.up), v.call(cam.back)).orthonormalized(), v.call(cam.at))
	if cam.flat:
		c.projection = Camera3D.PROJECTION_ORTHOGONAL
		c.size = cam.size
	else:
		c.projection = Camera3D.PROJECTION_PERSPECTIVE
		c.fov = clampf(cam.fov, 1.0, 170.0)
	var r: float = see.box.size.length()
	c.near = maxf(.005, cam.far - r * 2.0)
	c.far = cam.far + r * 4.0
	for l: Node in _stage.get_children(): if l is DirectionalLight3D:      # the camera is far: by default its shadows do not arrive there
		l.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
		l.directional_shadow_max_distance = c.far
		l.directional_shadow_fade_start = 1.0
	var was := {}
	if how == "id" or how == "normal":
		var sh := Shader.new()
		if how == "normal": sh.code = "shader_type spatial; render_mode unshaded, cull_disabled; void fragment() { ALBEDO = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.)).xyz) * .5 + .5; }"
		else: sh.code = "shader_type spatial; render_mode unshaded, cull_disabled; uniform vec3 c : source_color; void fragment() { ALBEDO = c; }"
		for i in see.parts.size():
			var k := ShaderMaterial.new()
			k.shader = sh
			if how == "id": k.set_shader_parameter("c", Color8(8 * ((i + 1) % 31 + 1), 8 * ((i + 1) / 31 % 31 + 1), 8 * ((i + 1) / 961 + 1)))
			was[see.parts[i][0]] = see.parts[i][0].material_override
			see.parts[i][0].material_override = k
	_eye.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	for i in 2 if how not in ["real", "lit"] else 3: await process_frame
	await RenderingServer.frame_post_draw
	var im := _eye.get_texture().get_image()
	_eye.render_target_update_mode = SubViewport.UPDATE_DISABLED
	for o: Object in was: o.material_override = was[o]
	im.convert(Image.FORMAT_RGBA8)
	return im
var _plain: Environment
func _tiny_env() -> Environment:
	if _plain == null:
		_plain = Environment.new()
		_plain.background_mode = Environment.BG_CLEAR_COLOR
	return _plain
static func _which(d: PackedByteArray, i: int) -> int: return -1 if d[i * 4 + 3] < 128 else (roundi(d[i * 4] / 8.0) - 1) + (roundi(d[i * 4 + 1] / 8.0) - 1) * 31 + (roundi(d[i * 4 + 2] / 8.0) - 1) * 961 - 1

## The piece against one or several references, each through its own camera. refs: [{path, cam, zone}]
func _match(ask: Dictionary) -> Dictionary:
	_changed()
	var got := _open(ask)
	if got[2]: return _fail(got[2], ask)
	if got[1].size() > 1 and not ask.get("piece", ""): return _fail("Say which piece: %s" % ", ".join(got[1].map(func(q: Array) -> String: return q[0])), ask)
	var n: Node3D = got[0].make(got[1][0][0], got[1][0][1]) if got[1] else got[0]
	if n == null: return _fail("make() returned nothing", ask)
	_stage.add_child(n)
	await process_frame
	var see := _measure(n)
	if see.parts.is_empty():
		n.free()
		return _fail("There is nothing to see: no mesh was found", ask)
	_lights.visible = true
	_grid.visible = false
	var list := []
	var lines := []
	var one: bool = ask.refs.size() == 1
	for q: Dictionary in ask.refs: await _match_one(q, ask, see, list, lines, one)
	n.queue_free()
	await process_frame
	var err := _errors(ask)
	ask.cols = 2 if one else 3
	_title = "%s through the camera of the reference" % ask.get("piece", (ask.target as String).get_file())
	await _print(list, ask)
	return {"ok": err.is_empty(), "image": ask.out, "text": "\n".join(err.map(func(t: String) -> String: return "ERROR " + t) + lines)}
func _match_one(q: Dictionary, ask: Dictionary, see: Dictionary, list: Array, lines: Array, one: bool) -> void:
	var whole := Image.load_from_file(ProjectSettings.globalize_path(q.path))
	if whole.is_compressed(): whole.decompress()
	whole.convert(Image.FORMAT_RGB8)
	var full := whole.get_size()
	var file := (q.path as String).get_file()
	var zone := Rect2i(Vector2i.ZERO, full)
	if q.get("zone", []): zone = Rect2i(int(q.zone[0]), int(q.zone[1]), int(q.zone[2] - q.zone[0]), int(q.zone[3] - q.zone[1])).intersection(zone)
	var name_of := func(i: int) -> String: return _called(see.parts[i][0]) if i >= 0 and i < see.parts.size() else ""
	# numbers, at the size at which the figure is read
	var f := _figure({"reference": q.path, "limit": ask.get("limit", 9.0), "figure": ask.get("figure", 0)})
	var bad := {}
	if f.ok:
		var w: int = f.w
		var h: int = f.h
		var px := Vector2i(w, h)
		# where the piece was built does not matter, only its shape: it is moved to where it matches best
		var full_z := Rect2i(Vector2i(Vector2(zone.position) * w / float(full.x)), Vector2i(Vector2(zone.size) * w / float(full.x)).maxi(1)).intersection(Rect2i(Vector2i.ZERO, px))
		var gone := Vector2.ZERO
		var size_off := 1.0
		for turn in 4:
			var m := _moved(f.mask, (await _through(q.cam, px, "id", see)).get_data(), w, h, full_z)
			if m.is_empty() or m[2] < m[3] + (4.0 if turn == 0 else 1.0): break
			var go: Vector2 = m[0] * full.x / float(w) / float(q.cam.raw[1])      # metres, in the plane of the picture
			q.cam = (q.cam as Dictionary).duplicate()
			q.cam.at = [0, 1, 2].map(func(c: int) -> float: return q.cam.at[c] - q.cam.right[c] * go.x + q.cam.up[c] * go.y)
			gone += go
			if q.cam.flat and absf(m[1] - 1.0) > .015:      # and its size too: a tower of 4 m and one of 4.3 m have the same shape
				size_off *= m[1]
				q.cam.size = q.cam.size / m[1]
				q.cam.raw = [q.cam.raw[0], q.cam.raw[1] * m[1], q.cam.raw[2], q.cam.raw[3], q.cam.raw[4]]
		if gone.length() > .01: lines.append("%s: your piece was moved %.0f cm to lay it over the picture (its origin is not that of the marks). That is not a fault of its shape" % [file, gone.length() * 100.0])
		if absf(size_off - 1.0) > .03: lines.append("%s: and seen %.0f %% %s, to compare only its shape. Is its total height the one you gave as tall?" % [file, absf(size_off - 1.0) * 100.0, "larger" if size_off > 1.0 else "smaller"])
		var ids := (await _through(q.cam, px, "id", see)).get_data()
		var nor := (await _through(q.cam, px, "normal", see)).get_data()
		var alb := (await _through(q.cam, px, "albedo", see)).get_data()
		var ref: PackedByteArray = f.image.get_data()
		var lin := PackedFloat32Array()
		lin.resize(256)
		for i in 256: lin[i] = Color(i / 255.0, 0, 0).srgb_to_linear().r
		var k := w / float(full.x)
		var z := Rect2i(Vector2i(Vector2(zone.position) * k), Vector2i(Vector2(zone.size) * k).maxi(1)).intersection(Rect2i(Vector2i.ZERO, px))
		var wt := _light_of(ref, nor, alb, f.mask, lin, w, h)      # the light of the picture, taken from the faces that both show
		var lit := PackedByteArray()      # the piece under that light
		lit.resize(w * h * 3)
		for i in w * h: if alb[i * 4 + 3] > 127:
			for c in 3: lit[i * 3 + c] = clampi(int(Color(clampf(lin[alb[i * 4 + c]] * maxf(.02, wt[c][0] + wt[c][1] * (nor_of(nor, i, 0, lin)) + wt[c][2] * nor_of(nor, i, 1, lin) + wt[c][3] * nor_of(nor, i, 2, lin)), 0, 1), 0, 0).linear_to_srgb().r * 255.0), 0, 255)
		var back := Vector3.ZERO      # colour of the background, to know a shadow on it
		var many := 0
		for i in range(0, w * h, 7): if not f.mask[i]:
			back += Vector3(lin[ref[i * 4]], lin[ref[i * 4 + 1]], lin[ref[i * 4 + 2]])
			many += 1
		back /= maxi(1, many)
		var both := 0
		var any := 0
		var inside := 0
		var equal := 0
		var shade := 0
		var cell := maxi(5, h / 40)
		var cells := {}      # cell: {kind: [count, ref sum, mine sum, parts]}
		var tints := {}      # part: ratios of its colour
		for y in range(z.position.y, z.end.y, 2): for x in range(z.position.x, z.end.x, 2):
			var i := y * w + x
			var r: bool = f.mask[i]
			var m := alb[i * 4 + 3] > 127
			if not r and not m: continue
			var c := Vector3(ref[i * 4], ref[i * 4 + 1], ref[i * 4 + 2]) / 255.0
			var kind := ""
			if r != m:      # two pixels of border belong to nobody: blur, compression
				var close := false
				for b in range(-2, 3): for a in range(-2, 3):
					var ax := clampi(x + a, 0, w - 1)
					var ay := clampi(y + b, 0, h - 1)
					if (alb[(ay * w + ax) * 4 + 3] > 127) if r else f.mask[ay * w + ax]: close = true
				if close: continue
			if r and not m:
				var t := Vector3(lin[ref[i * 4]], lin[ref[i * 4 + 1]], lin[ref[i * 4 + 2]]) / back.max(Vector3.ONE * .004)
				var mean := (t.x + t.y + t.z) / 3.0
				if mean > .2 and mean < .97 and (t - Vector3.ONE * mean).abs()[(t - Vector3.ONE * mean).abs().max_axis_index()] < .09 * mean + .02:
					shade += 1
					continue
				kind = "missing"
				any += 1
			elif m and not r:
				kind = "extra"
				any += 1
			else:
				both += 1
				any += 1
				inside += 1
				var near := 9.0
				for b in range(-2, 3): for a in range(-2, 3):
					var j := (clampi(y + b, 0, h - 1) * w + clampi(x + a, 0, w - 1))
					if alb[j * 4 + 3] > 127: near = minf(near, (c - Vector3(lit[j * 3], lit[j * 3 + 1], lit[j * 3 + 2]) / 255.0).length())
				if near < .17: equal += 1
				else: kind = "differs"
				var p := _which(ids, i)
				if p >= 0:
					var l: Array = tints.get_or_add(p, [])
					l.append([Vector3(lin[ref[i * 4]] / maxf(.004, lin[lit[i * 3]]), lin[ref[i * 4 + 1]] / maxf(.004, lin[lit[i * 3 + 1]]), lin[ref[i * 4 + 2]] / maxf(.004, lin[lit[i * 3 + 2]])), Vector3(lin[alb[i * 4]], lin[alb[i * 4 + 1]], lin[alb[i * 4 + 2]])])
			if not kind: continue
			var e: Array = cells.get_or_add(Vector2i(x / cell, y / cell), {}).get_or_add(kind, [0, Vector3.ZERO, Vector3.ZERO, {}])
			e[0] += 1
			e[1] += c
			if m:
				e[2] += Vector3(lit[i * 3], lit[i * 3 + 1], lit[i * 3 + 2]) / 255.0
				var p := _which(ids, i)
				e[3][p] = e[3].get(p, 0) + 1
			bad[Vector2i(x, y)] = kind
		lines.append("%s: outline %.0f %%, inside %.0f %% (places that have the colour of the reference, with its light taken into account)%s" % [file, 100.0 * both / maxi(1, any), 100.0 * equal / maxi(1, inside), ". Only that part of the picture" if q.get("zone", []) else ""])
		if 100.0 * both / maxi(1, any) < 80.0: lines.append("  TOO FAR FOR THE NUMBERS TO MEAN ANYTHING (less than 80 %). Look at YOUR EDGES ON THE REFERENCE. Is it turned? Then the camera is wrong: correct its marks. If not, its large proportions are wrong or a large part is missing: read the corners again with measure, and compare its numbers with those of your code")
		if shade > (both + any) * .005: lines.append("  Some of what is missing looks like a shadow on the ground and was not counted")
		lines.append_array(_zones(cells, cell, 1.0 / k, name_of, float(q.cam.raw[1])))
		var said := []
		for p: int in tints:
			var l: Array = tints[p]
			if l.size() < 60: continue
			var ratio := Vector3.ZERO
			var own := Vector3.ZERO
			for c in 3:
				var v := l.map(func(t: Array) -> float: return t[0][c])
				v.sort()
				ratio[c] = v[v.size() / 2]
				var o := l.map(func(t: Array) -> float: return t[1][c])
				o.sort()
				own[c] = o[o.size() / 2]
			var now := Color(own.x, own.y, own.z).linear_to_srgb()
			var then := Color(clampf(own.x * ratio.x, 0, 1), clampf(own.y * ratio.y, 0, 1), clampf(own.z * ratio.z, 0, 1)).linear_to_srgb()
			var d := Vector3(now.r - then.r, now.g - then.g, now.b - then.b).length()
			if d > .09: said.append([d * l.size(), "  '%s': yours Color(%.2f, %.2f, %.2f), the reference would be about Color(%.2f, %.2f, %.2f)" % [name_of.call(p), now.r, now.g, now.b, then.r, then.g, then.b]])
		said.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0])
		if said:
			lines.append("  Colour of whole parts, without light. If the part has the wrong shape or several colours, ignore it:")
			for t: Array in said.slice(0, 6): lines.append("  " + t[1])
	else: lines.append("%s: %s. The picture is still useful: look at the edges" % [file, f.why])
	# pictures
	if f.ok and not q.get("zone", []):      # without the empty background
		var u := full.x / float(f.w)
		zone = Rect2i(Vector2i(Vector2(f.box.position) * u), Vector2i(Vector2(f.box.size) * u)).grow(int(f.box.size.y * u * .07)).intersection(zone)
		q.zone = [zone.position.x, zone.position.y, zone.end.x, zone.end.y]
	var wide := 800 if one else 533
	var a := _zoomed(whole.duplicate(), q, wide)
	var k: float = a.grid.k
	var big := Vector2i(Vector2(full) * k)
	if maxi(big.x, big.y) > 4096: big = Vector2i(Vector2(big) * 4096.0 / maxi(big.x, big.y))
	var t := big.x / float(full.x)
	var cut := Rect2i(Vector2i(Vector2(zone.position) * t), a.image.get_size() if is_equal_approx(t, k) else Vector2i(Vector2(zone.size) * t))
	cut = cut.intersection(Rect2i(Vector2i.ZERO, big))
	var ids := (await _through(q.cam, big, "id", see)).get_region(cut)
	var nor := (await _through(q.cam, big, "normal", see)).get_region(cut)
	var real := await _through(q.cam, big, "real", see)
	var under := Image.create_empty(cut.size.x, cut.size.y, false, Image.FORMAT_RGBA8)
	var tone := whole.get_pixel(2, 2)
	if f.ok:      # the usual colour of the background: in the corner there can be another thing
		var d: PackedByteArray = f.image.get_data()
		for c in 3:
			var l := PackedByteArray()
			for i in range(0, f.w * f.h, 5): if not f.mask[i]: l.append(d[i * 4 + c])
			l.sort()
			if l: tone[c] = l[l.size() / 2] / 255.0
	under.fill(tone)
	under.blend_rect(real, cut, Vector2i.ZERO)
	under.convert(Image.FORMAT_RGB8)
	var over: Image = whole.get_region(zone)
	over.resize(cut.size.x, cut.size.y, Image.INTERPOLATE_CUBIC)
	var o := over.get_data()
	var di := ids.get_data()
	var dn := nor.get_data()
	var sw := cut.size.x
	for i in o.size(): o[i] = 30 + o[i] * 3 / 5
	for y in cut.size.y - 1: for x in sw - 1:
		var i := y * sw + x
		for j: int in [i + 1, i + sw]:
			if absi(di[i * 4] - di[j * 4]) + absi(di[i * 4 + 1] - di[j * 4 + 1]) + absi(di[i * 4 + 3] - di[j * 4 + 3]) > 3 or absi(dn[i * 4] - dn[j * 4]) + absi(dn[i * 4 + 1] - dn[j * 4 + 1]) + absi(dn[i * 4 + 2] - dn[j * 4 + 2]) > 36:
				for b: int in [i, i + 1, i + sw]:
					o[b * 3] = 0
					o[b * 3 + 1] = 255
					o[b * 3 + 2] = 210
				break
	var g: Dictionary = a.grid.duplicate()
	g.k = t
	a.name = "REFERENCE  " + file
	var edges := {"name": "YOUR EDGES ON THE REFERENCE", "image": Image.create_from_data(sw, cut.size.y, false, Image.FORMAT_RGB8, o), "grid": g}
	var mine := {"name": "YOURS, same camera", "image": under, "grid": g}
	if one:
		var map := Image.create_empty(cut.size.x, cut.size.y, false, Image.FORMAT_RGB8)
		map.fill(Color(.19, .205, .225))
		if f.ok:
			var s: float = cut.size.x / float(zone.size.x) * full.x / f.w
			var from: Vector2 = Vector2(zone.position) * f.w / full.x
			for y in range(0, f.h): for x in range(0, f.w): if f.mask[y * f.w + x]:
				var at := Vector2i((Vector2(x, y) - from) * s)
				map.fill_rect(Rect2i(at, Vector2i.ONE * ceili(s)), Color(.36, .38, .41))
			for p: Vector2i in bad: map.fill_rect(Rect2i(Vector2i((Vector2(p) - from) * s), Vector2i.ONE * ceili(s * 2.0)), {"missing": Color(.95, .22, .18), "extra": Color(.20, .55, 1.0), "differs": Color(1.0, .72, .10)}[bad[p]])
		list.append_array([a, mine, edges, {"name": "RED missing, BLUE too much, YELLOW other colour", "image": map, "grid": g}])
	else: list.append_array([a, mine, edges])
	ask.shape = maxf(ask.get("shape", 0.0), clampf(cut.size.y / float(cut.size.x), .4, 1.3))
## Would the outline match if all of it were somewhere else, or of another size? [shift in pixels, scale, percentage, percentage as it is]
static func _moved(ref: PackedByteArray, alb: PackedByteArray, w: int, h: int, z: Rect2i) -> Array:
	var mine := PackedVector2Array()
	var area := 0
	var a := Vector2.ZERO
	var b := Vector2.ZERO
	for y in range(z.position.y, z.end.y, 3): for x in range(z.position.x, z.end.x, 3):
		if ref[y * w + x]:
			area += 1
			a += Vector2(x, y)
	for y in range(0, h, 3): for x in range(0, w, 3): if alb[(y * w + x) * 4 + 3] > 127:
		mine.append(Vector2(x, y))
		b += Vector2(x, y)
	if area < 40 or mine.size() < 40: return []
	a /= area
	b /= mine.size()
	var now := 0
	var here := 0      # only what falls in the zone counts: with a piece that goes on outside of it, the rest would push
	for p in mine: if z.has_point(Vector2i(p)):
		here += 1
		if ref[int(p.y) * w + int(p.x)]: now += 1
	var cut := here < mine.size() * .97
	var best := [Vector2.ZERO, 1.0, 0.0, 100.0 * now / maxi(1, area + here - now)]
	var near := [Vector2.ZERO, 1.0] if cut else [a - b, sqrt(area / float(mine.size()))]
	for step: float in [6.0, 3.0]:
		var from := near.duplicate()
		for s: float in [1.0] if cut else [from[1] * .94, from[1], from[1] * 1.06] if step > 4 else [from[1] * .97, from[1], from[1] * 1.03]: for j in range(-2, 3): for i in range(-2, 3):
			var d: Vector2 = from[0] + Vector2(i, j) * step * h / 400.0
			var both := 0
			var inside := 0
			for p in mine:
				var q := Vector2i((p - b) * s + b + d)
				if z.has_point(q):
					inside += 1
					if ref[q.y * w + q.x]: both += 1
			var t := 100.0 * both * s * s / (area + inside * s * s - both * s * s)
			if t > best[2]:
				best = [d, s, t, best[3]]
				near = [d, s]
	return best
static func nor_of(d: PackedByteArray, i: int, c: int, lin: PackedFloat32Array) -> float: return lin[d[i * 4 + c]] * 2.0 - 1.0
## Per channel: general light and light by direction (x, y, z), so that colour x light looks like the reference. Two rounds, the second without what does not fit
static func _light_of(ref: PackedByteArray, nor: PackedByteArray, alb: PackedByteArray, mask: PackedByteArray, lin: PackedFloat32Array, w: int, h: int) -> Array:
	var use := []
	for y in range(3, h - 3, 3): for x in range(3, w - 3, 3):
		var i := y * w + x
		if mask[i] and alb[i * 4 + 3] > 127 and mask[i - 3] and mask[i + 3]: use.append(i)
	var out := []
	for c in 3:
		var wt := [1.0, 0.0, 0.0, 0.0]
		for turn in 3:
			var a := []
			for r in 4: a.append([0.0, 0.0, 0.0, 0.0, 0.0])
			for r in 4:
				a[r][r] = 2.0
				a[r][4] = 2.0 if r == 0 else 0.0
			for i: int in use:
				var o := lin[alb[i * 4 + c]]
				var v := [o, o * nor_of(nor, i, 0, lin), o * nor_of(nor, i, 1, lin), o * nor_of(nor, i, 2, lin)]
				var t := lin[ref[i * 4 + c]]
				var much := 1.0
				if turn:
					var miss: float = absf(v[0] * wt[0] + v[1] * wt[1] + v[2] * wt[2] + v[3] * wt[3] - t) / (o + .05)
					much = 1.0 / (1.0 + miss * miss * 25.0)
				for r in 4:
					for q in 4: a[r][q] += v[r] * v[q] * much
					a[r][4] += v[r] * t * much
			for r in 4:      # Gauss
				for q in range(r + 1, 4):
					var m: float = a[q][r] / a[r][r]
					for z in range(r, 5): a[q][z] -= a[r][z] * m
			for r: int in [3, 2, 1, 0]:
				var t: float = a[r][4]
				for q in range(r + 1, 4): t -= a[r][q] * wt[q]
				wt[r] = t / a[r][r]
		out.append(wt)
	return out
## Neighbouring cells with the same trouble in the same part, largest first
static func _zones(cells: Dictionary, cell: int, back: float, name_of: Callable, scale: float) -> Array:
	var label := {}
	for c: Vector2i in cells: for kind: String in cells[c]:
		var e: Array = cells[c][kind]
		if e[0] < cell * cell / 4 * .3: continue
		var p := -1
		for i: int in e[3]: if p < 0 or e[3][i] > e[3][p]: p = i
		label[c] = [kind, p] if not label.has(c) or e[0] > cells[c][label[c][0]][0] else label[c]
	var out := []
	while label:
		var first: Vector2i = label.keys()[0]
		var what: Array = label[first]
		var line := [first]
		label.erase(first)
		var box := Rect2i(first, Vector2i.ONE)
		var many := 0
		var a := Vector3.ZERO
		var b := Vector3.ZERO
		while line:
			var c: Vector2i = line.pop_back()
			box = box.merge(Rect2i(c, Vector2i.ONE))
			var e: Array = cells[c][what[0]]
			many += e[0]
			a += e[1]
			b += e[2]
			for d: Vector2i in [Vector2i.LEFT, Vector2i.RIGHT, Vector2i.UP, Vector2i.DOWN, Vector2i(1, 1), Vector2i(-1, 1), Vector2i(1, -1), Vector2i(-1, -1)]: if label.get(c + d, []) == what:
				label.erase(c + d)
				line.append(c + d)
		a /= many
		b /= many
		var k := cell * back
		var where := "x %d-%d, y %d-%d (about %.0f x %.0f cm)" % [box.position.x * k, box.end.x * k, box.position.y * k, box.end.y * k, box.size.x * k / scale * 100.0, box.size.y * k / scale * 100.0]
		var part: String = name_of.call(what[1])
		out.append([many, "  %s: %s" % [where, "MISSING, something of Color(%.2f, %.2f, %.2f)" % [a.x, a.y, a.z] if what[0] == "missing" else "TOO MUCH, '%s' sticks out" % part if what[0] == "extra" else "'%s' is there with Color(%.2f, %.2f, %.2f) and the reference has Color(%.2f, %.2f, %.2f)" % [part, b.x, b.y, b.z, a.x, a.y, a.z]]])
	out.sort_custom(func(p: Array, q: Array) -> bool: return p[0] > q[0])
	return (["  Largest differences first, in pixels of the reference:"] if out else []) + out.slice(0, 10).map(func(p: Array) -> String: return "  " + p[1])

# --- characters that move -----------------------------------------------------------------------------------------------
## Moments of an animation, side by side, and whether the feet stay on the ground
func _photo_clip(n: Node3D, ask: Dictionary, one: Dictionary, lines: Array) -> Array:
	var players := n.find_children("*", "AnimationPlayer", true, false)
	var play: AnimationPlayer
	for p: AnimationPlayer in players: if p.has_animation(ask.clip): play = p
	if play == null:
		var all := []
		for p: AnimationPlayer in players: all.append_array(Array(p.get_animation_list()))
		lines.append("No animation called '%s'. There are: %s" % [ask.clip, ", ".join(all) if all else "none"])
		return []
	var long := play.get_animation(ask.clip).length
	var out := []
	var low := []
	var many := 6
	play.play(ask.clip)
	play.speed_scale = 0.0
	for i in many * 2:
		play.seek(long * i / (many * 2.0), true)
		await process_frame
		var see := _measure(n)
		low.append(see.box.position.y)
		if i % 2: continue
		var shot := await _photo([[ask.view if VIEWS.has(ask.get("view", "")) else "left" if ask.clip == "walk" else "iso", {"mode": one.mode, "own": one.own, "marks": [], "focus": one.focus, "box": one.box.grow(one.box.size.y * .12)}]])
		out.append({"name": "%.2f s" % (long * i / (many * 2.0)), "image": shot[0].image})
	lines.append("%s: %.2f s. Its lowest point goes from %.1f to %.1f cm" % [ask.clip, long, low.min() * 100.0, low.max() * 100.0])
	if low.min() < -.015: lines.append("FIX: it sinks %.1f cm into the ground" % (low.min() * -100.0))
	if low.min() > .015: lines.append("Note: it is never on the ground")
	await _gait(n, play, ask.clip, lines)
	return out
## Of a walk or run on two feet: the speed its feet ask for, if they slide, and if the weight falls when it should
func _gait(n: Node3D, play: AnimationPlayer, clip: String, lines: Array) -> void:
	var a := play.get_animation(clip)
	if a.loop_mode == Animation.LOOP_NONE or not (clip.to_lower().contains("walk") or clip.to_lower().contains("run")): return
	for sk: Skeleton3D in n.find_children("*", "Skeleton3D", true, false):
		var ids := ["LeftFoot", "RightFoot", "Hips"].map(func(b: String) -> int: return sk.find_bone(b))
		if ids.has(-1): continue
		const MANY := 48
		var at := [[], [], []]
		for i in MANY:
			play.seek(a.length * i / MANY, true)
			await process_frame
			for j in 3: at[j].append((sk.global_transform * sk.get_bone_global_pose(ids[j])).origin)
		var span: float = at[0].map(func(p: Vector3) -> float: return p.z).max() - at[0].map(func(p: Vector3) -> float: return p.z).min()
		if span < .02: return      # it does not walk along z
		var going := []      # speed of each foot while it goes back on the ground
		for f in 2:
			var ys: Array = at[f].map(func(p: Vector3) -> float: return p.y)
			for i in MANY:
				var p: Vector3 = at[f][i]
				var q: Vector3 = at[f][(i + 1) % MANY]
				if p.y < ys.min() + (ys.max() - ys.min()) * .06 and q.y < ys.min() + (ys.max() - ys.min()) * .06 and q.z < p.z: going.append((p.z - q.z) * MANY / a.length)
		if going.size() < 6: return
		going.sort()
		var usual: float = going[going.size() / 2]
		lines.append("Speed: its feet go at %.2f m/s. Whoever moves it must use that one, or they slide" % usual)
		var bad := going.filter(func(v: float) -> bool: return absf(v - usual) > usual * .25).size()
		if bad > going.size() * .25: lines.append("Note: the foot on the ground does not go back at an even pace (%.2f to %.2f m/s): it slides in every step" % [going[0], going[-1]])
		if clip.to_lower().contains("run"):
			var knee := sk.find_bone("LeftLowerLeg")
			var hip := sk.find_bone("LeftUpperLeg")
			if knee < 0 or hip < 0: return
			var most := -180.0
			var back := 180.0
			for i in MANY:
				play.seek(a.length * i / MANY, true)
				await process_frame
				var d := sk.global_basis * (sk.get_bone_global_pose(knee).origin - sk.get_bone_global_pose(hip).origin)
				most = maxf(most, rad_to_deg(atan2(d.z, -d.y)))
				back = minf(back, rad_to_deg(atan2(d.z, -d.y)))
			if most < 45.0 or back > -5.0: lines.append("Note: a fast walk, not a run: the thigh goes from %d degrees behind to %d ahead, and a run needs about 15 to 25 behind in the push and 50 to 70 ahead with the knee up" % [roundi(-back), roundi(most)])
			return
		var land := 0      # the heel lands when that foot is furthest ahead
		for i in MANY: if at[0][i].z > at[0][land].z: land = i
		var both := []
		for i in MANY / 2: both.append(at[2][(land + i) % MANY].y + at[2][(land + i + MANY / 2) % MANY].y)
		if both.max() - both.min() < .004: lines.append("Note: the hips do not go up and down: it floats")
		else:
			var down: float = both.find(both.min()) / (MANY * .5)
			if down < .08 or down > .45: lines.append("Note: no weight: the body is lowest at %d %% of the step, and it should be between 15 and 35 %%, just after the heel lands, when the knee gives" % roundi(down * 100))
		return
## The version for the game: one mesh on its skeleton, and perhaps a face that moves. Its parts have no names any more
func _joined(see: Dictionary) -> bool:
	var rest: Array = see.parts.filter(func(p: Array) -> bool: return not (p[0] is MeshInstance3D and p[0].name == "features" and p[0].mesh.get_blend_shape_count() > 0))
	return rest.size() == 1 and rest[0][0] is MeshInstance3D and rest[0][0].skin != null
const BENDS := [["LowerArm", Vector3(-95, 0, 0), "elbow"], ["LowerLeg", Vector3(95, 0, 0), "knee"], ["UpperArm", Vector3(-90, 0, 0), "shoulder, forward"], ["UpperArm", Vector3(0, 0, 80), "shoulder, to the side"], ["UpperLeg", Vector3(-75, 0, 0), "hip"], ["Head", Vector3(25, 35, 0), "neck"]]
## Bends each joint as far as it will go in a game, and looks for daylight in it
func _photo_joints(n: Node3D, facts: Dictionary, one: Dictionary, lines: Array) -> Array:
	var sks := n.find_children("*", "Skeleton3D", true, false)
	if sks.is_empty():
		lines.append("There is no Skeleton3D: this character has no joints to bend. See guide(joints)")
		return []
	for p: AnimationPlayer in n.find_children("*", "AnimationPlayer", true, false): p.stop()
	var sk: Skeleton3D = sks[0]
	sk.reset_bone_poses()
	var out := []
	var fine := []
	var limit: Dictionary = facts.get("bend", {})
	var own: Array = sk.get_meta("bends", [])      # animals bring their own list: [bone, degrees, name]
	for q: Array in own if own else BENDS:
		var worst := [2.0, "", 0.0]
		var shown := false
		for side: String in (["Left", "Right"] if own.is_empty() and q[0] != "Head" else [""]):
			var b := sk.find_bone(side + q[0])
			if b < 0: continue
			var turn: Vector3 = q[1]
			if limit.has(q[0]): turn = turn.normalized() * minf(turn.length(), limit[q[0]])
			if side == "Right": turn.z = -turn.z
			sk.reset_bone_poses()
			sk.force_update_all_bone_transforms()
			var was := _measure(n)
			var c := (sk.global_transform * sk.get_bone_global_pose(b)).origin
			var before := _filled(was, c, INF)
			var bent := Quaternion.from_euler(turn * PI / 180.0)
			sk.set_bone_pose_rotation(b, sk.get_bone_rest(b).basis.get_rotation_quaternion() * bent)      # from how it stands
			var follow: Dictionary = sk.get_meta("follow", {})
			for f: String in follow: if follow[f][0] == side + q[0]: sk.set_bone_pose_rotation(sk.find_bone(f), Quaternion.IDENTITY.slerp(bent, follow[f][1]))
			sk.force_update_all_bone_transforms()
			await process_frame
			var now := _measure(n)
			var after := _filled(now, c, before[1])
			var kept: float = after[0] / maxf(.01, before[0])
			if kept < worst[0] or before[0] < .5: worst = [kept if before[0] >= .5 else -1.0, side, after[1]]
			if not shown:
				shown = true
				var size: float = one.box.size.y * (.30 if q[0] in ["LowerArm", "LowerLeg"] else .42)
				var way := Vector3(1, .12, .28) if turn.z == 0 else Vector3(.25, .15, 1)
				if q[0] == "Head": way = Vector3(.6, .1, 1)
				var shot := await _photo([["joint", {"way": way, "mode": one.mode, "own": one.own, "marks": [], "focus": [c.x, c.y, c.z, size], "box": now.box}]])
				out.append({"name": "%s %.0f" % [q[2], turn.length()], "image": shot[0].image})
		if not shown: continue
		if worst[0] < 0.0: lines.append("FIX: the %s%s turns around a place that is empty: put its joint in the middle of the volume, or fill it" % [q[2], " (%s)" % worst[1] if worst[1] else ""])
		elif worst[0] < .85: lines.append("FIX: the %s opens when it bends%s: %.0f %% of the joint is left empty. End both parts in a disc around the joint, or take one inside the other" % [q[2], " (%s)" % worst[1] if worst[1] else "", (1.0 - worst[0]) * 100.0])
		else: fine.append(q[2])
	sk.reset_bone_poses()
	if fine: lines.append("Closed when bending: %s" % ", ".join(fine))
	lines.append("LOOK for what is not measured: a part that goes through another, a limb that gets thin, a corner that sticks out")
	return out
## [share of a small ball around the joint that is inside the body, its radius]. With INF the radius is found: what fits in the limb
func _filled(see: Dictionary, c: Vector3, r: float) -> Array:
	var m := []      # part by part: where two of them touch, one ray through all would miss a face
	for p: Array in see.parts:
		var t := TriangleMesh.new()
		t.create_from_faces(p[1])
		var b := AABB(p[1][0], Vector3.ZERO)
		for q: Vector3 in p[1]: b = b.expand(q)
		m.append([t, p[1], b])
	if r == INF:
		var near := []
		for i in 24:
			var d := _spread(i, 24)
			for far in range(1, 40):
				if not _in_any(m, c + d * far * see.box.size.y * .004):
					near.append(far * see.box.size.y * .004)
					break
		near.sort()
		r = maxf(see.box.size.y * .012, near[near.size() / 4] if near else see.box.size.y * .156) * .95      # none: the limb is thicker than what was looked at
	var full := 0
	for i in 60: if _in_any(m, c + _spread(i, 60) * r * (.55 if i % 3 == 0 else .95)): full += 1
	return [full / 60.0, r]
static func _spread(i: int, n: int) -> Vector3:
	var y := 1.0 - 2.0 * (i + .5) / n
	var a := i * 2.399963
	return Vector3(cos(a) * sqrt(1.0 - y * y), y, sin(a) * sqrt(1.0 - y * y))
static func _in_any(m: Array, p: Vector3) -> bool: return m.any(func(q: Array) -> bool: return (q[2] as AABB).has_point(p) and _within(q[0], q[1], p))
## Inside some closed part: going out crosses more faces from behind than from the front
static func _within(m: TriangleMesh, f: PackedVector3Array, p: Vector3) -> bool:
	var d := Vector3(.123, .981, .147).normalized()
	var sum := 0
	for i in 60:
		var hit := m.intersect_ray(p, d)
		if hit.is_empty(): break
		var k: int = hit.face_index * 3
		sum += 1 if (f[k + 2] - f[k]).cross(f[k + 1] - f[k]).dot(d) > 0.0 else -1
		p = hit.position + d * .00005
	return sum > 0
