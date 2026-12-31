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
	var out: Dictionary = await call({"trace": &"_trace", "compare": &"_compare"}.get(ask.get("op", "show"), &"_show"), ask)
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
## [node, list of pieces, error]
func _open(ask: Dictionary) -> Array:
	var p := _path(ask.target)
	if not FileAccess.file_exists(p): return [null, [], "File not found: %s" % p]
	match p.get_extension():
		"gd":
			var s := GDScript.new()      # a new copy each time: its static variables start clean
			s.source_code = FileAccess.get_file_as_string(p)
			if s.reload() != OK: return [null, [], "The script does not compile"]
			var known: Dictionary = s.get_script_constant_map().get("LIST", {})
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
			return [d.generate_scene(st), [], ""]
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
	if ask.get("times", []): 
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
	elif view == "read": list = await _photo_read(see, one)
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
func _measure(n: Node3D) -> Dictionary:
	var out := {"parts": [], "tris": 0, "box": AABB(), "root": n}
	for o: Node in [n] + n.find_children("*", "GeometryInstance3D", true, false):
		var m: Mesh
		var at := Transform3D()
		if o is MeshInstance3D and o.is_visible_in_tree(): m = o.mesh
		elif o is CSGShape3D and o.is_root_shape() and o.is_visible_in_tree(): m = o.bake_static_mesh()
		if m == null or m.get_surface_count() == 0: continue
		at = o.global_transform
		var faces := at * m.get_faces()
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
		if fill < box.get_volume() * -.05 and not (k is BaseMaterial3D and k.cull_mode != BaseMaterial3D.CULL_BACK):
			see.bad += 1
			lines.append("FIX: the faces around %s look inwards (%s). Reverse the order of their corners" % [_v(c), o.name])
	if facts.has("size"):
		var want := Vector3(facts.size[0], facts.size[1], facts.size[2]) if facts.size is Array else facts.size as Vector3
		var off := []
		for ax in 3: if want[ax] > 0.0 and absf(see.box.size[ax] - want[ax]) > want[ax] * .03: off.append("%s %.3f m, wanted %.3f" % [["wide", "tall", "deep"][ax], see.box.size[ax], want[ax]])
		if off:
			see.bad += 1
			lines.append("FIX: size: " + "; ".join(off))
	see.named = _named(see)
	for w: String in facts.get("parts", []): if not see.named.any(func(q: Array) -> bool: return (q[0] as String).begins_with(w)):
		see.bad += 1
		lines.append("FIX: the part '%s' is in the brief and not in the piece" % w)
	if facts.get("mirror", false):
		var c := (see.box as AABB).get_center().x
		for q: Array in see.named:
			var b: AABB = q[1]
			var there := b
			there.position.x = 2.0 * c - b.end.x
			if absf(b.get_center().x - c) > b.size.x * .02 + .002 and not see.named.any(func(o: Array) -> bool: return _far(o[1], there) < .004):
				see.bad += 1
				lines.append("FIX: '%s' has no equal on the other side, and the brief says it is symmetric" % q[0])
	await _geometry(see, lines, marks)
	if see.parts.size() > 60: lines.append("Note: %d meshes are drawn one by one. Before using this piece many times, join what does not move: guide(optimize)" % see.parts.size())
	var loose := _chunks(see)
	if loose.size() > 1:
		lines.append("Note: %d separate chunks. The small ones are around %s. Fine if intended, wrong if something should be holding them" % [loose.size(), ", ".join(loose.slice(1, 5).map(func(q: Array) -> String: return _v(q[1])))])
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
			for ax in 3:
				var d := absf(a.size[ax] - b.size[ax])
				if d > .004 and d < maxf(a.size[ax], b.size[ax]) * .25: out.append("'%s' and '%s' are almost equal: %s %.1f and %.1f cm" % [l[i][0], l[j][0], ["wide", "tall", "deep"][ax], a.size[ax] * 100, b.size[ax] * 100])
			var e := absf(a.position.y - b.position.y)
			if e > .004 and e < big * .06: out.append("'%s' and '%s' are almost level: their undersides are at %.1f and %.1f cm" % [l[i][0], l[j][0], a.position.y * 100, b.position.y * 100])
			for ax: int in [0, 2]:
				var c: float = see.box.get_center()[ax]
				var o := a.get_center()[ax] - c + b.get_center()[ax] - c
				if signf(a.get_center()[ax] - c) != signf(b.get_center()[ax] - c) and absf(o) > .008 and absf(o) < minf(big * .08, absf(a.get_center()[ax] - c) * .3): out.append("'%s' and '%s' are almost mirrored: one is %.1f cm further from the centre in %s" % [l[i][0], l[j][0], absf(o) * 100, "x" if ax == 0 else "z"])
	see.doubts = out.size()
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
	var seen := await _from(eyes, see, k, 160)
	var hurt := {}      # part: [pixels, place, direction]
	for e in eyes.size():
		var im: Image = seen[e][0]
		var cam: Camera3D = seen[e][1]
		var data := im.get_data()
		for y in range(0, 160, 2): for x in range(0, 160, 2):
			var at := (y * 160 + x) * 4
			if data[at + 3] < 200 or data[at] < 128 or data[at + 1] > 100: continue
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
		see.bad += 1
		marks.append([hurt[i][1], hurt[i][2]])
		lines.append("FIX %d: the inside of '%s' can be seen from outside, around %s: a hole, or faces turned around" % [marks.size(), _called(see.parts[i][0]), _v(hurt[i][1])])
## Photographs the piece from many sides at once, small and in one flat material, on nothing. eyes: [[direction, angle of the lens (0: flat)]]
## Returns [[image, camera, plane of the picture in the world, direction]]
func _from(eyes: Array, see: Dictionary, k: Material, px: int) -> Array:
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
	for p: Array in see.parts:
		was[p[0]] = p[0].material_override
		p[0].material_override = k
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
	_grid.visible = grid
	return out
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
			c.near = q.camera.near
			c.far = q.camera.far
		else:
			var d: Vector3 = (VIEWS[name] as Vector3).normalized()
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
	var cols := 1 if many == 1 else 2 if many <= 4 else 3 if many <= 9 else 4 if many <= 16 else 6
	var rows := ceili(many / float(cols))
	var wide: int = 1380 if many > 1 else maxi(960, list[0].image.get_width())
	var cell: Vector2 = Vector2(wide / cols, wide / cols * .75) if many > 1 else Vector2(list[0].image.get_size()) * wide / list[0].image.get_width()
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
