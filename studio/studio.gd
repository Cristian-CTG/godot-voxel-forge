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
var _title := ""
var _stamps := {}
var _swapped := false                 # some script was replaced while running: if something fails, a restart may fix it
var _notes: Array = []                # what the voxel kit says about its shapes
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
	var out: Dictionary = await _show(ask)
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
	return {"ok": err.is_empty(), "image": ask.out, "text": "\n".join(["%s: %s" % [say, "OK" if bad == 0 else "%d TO FIX" % bad]] + err.map(func(s: String) -> String: return "ERROR " + s) + ["%s, %d triangles, %d meshes, built in %.0f ms" % [_size(see.box.size), see.tris, see.parts.size(), ms], "From %s to %s" % [_v(see.box.position), _v(see.box.end)]] + lines)}
## Every piece of a library, small, in one picture
func _all(ask: Dictionary, lib: GDScript, l: Array) -> Dictionary:
	var list := []
	var lines := []
	var bad := 0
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
			var wrong: bool = marks or see.get("bad", 0) or _ear.heard.slice(before).any(func(e: Dictionary) -> bool: return not e.warning)
			bad += int(wrong)
			_floor(see.box)
			if list.size() < 24:
				var shot := await _photo([["iso", {"mode": ask.get("mode", "shaded"), "own": false, "marks": marks, "focus": [], "box": see.box}]])
				list.append({"name": "%s %s" % [q[0], q[1]], "image": shot[0].image, "wrong": wrong})
			lines.append("%s %-12s %-8s %s, %d triangles%s" % ["BAD" if wrong else "ok ", q[0], q[1], _size(see.box.size), see.tris, "".join(notes.filter(func(s: String) -> bool: return s.begins_with("FIX")).map(func(s: String) -> String: return "\n      " + s))])
		n.queue_free()
		await process_frame
	_title = (ask.target as String).get_file()
	var err := _errors(ask)
	await _print(list, ask)
	return {"ok": err.is_empty(), "image": ask.out, "text": "\n".join(["%d pieces: %s" % [l.size(), "OK" if bad == 0 and err.is_empty() else "%d TO FIX" % maxi(bad, 1)]] + err.map(func(s: String) -> String: return "ERROR " + s) + lines + (["Only the first 24 are in the picture."] if l.size() > 24 else []))}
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
	var out := {"parts": [], "tris": 0, "box": AABB()}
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
	if l.size() < 2 or l.size() > 60: return
	var out := []
	var big: float = see.box.get_longest_axis_size()
	var group := range(l.size())      # parts joined by contact
	for i in l.size(): for j in i: if group[i] != group[j] and _gap(l[i][1], l[j][1]) <= .004:
		var old: int = group[i]
		for k in l.size(): if group[k] == old: group[k] = group[j]
	var seen := {}
	for i in l.size():
		if seen.has(group[i]) or group[i] == group[0]: continue
		seen[group[i]] = true
		var near := INF
		var who := ""
		for j in l.size(): if group[j] == group[i]: for k in l.size(): if group[k] != group[i] and _gap(l[j][1], l[k][1]) < near:
			near = _gap(l[j][1], l[k][1])
			who = "'%s' and '%s'" % [l[j][0], l[k][0]]
		out.append("%s not joined to the rest: %.1f cm between %s" % [", ".join(range(l.size()).filter(func(j: int) -> bool: return group[j] == group[i]).slice(0, 5).map(func(j: int) -> String: return "'%s'" % l[j][0])), near * 100.0, who])
	for i in l.size():
		var a: AABB = _centred(l[i])
		if l.size() > 2:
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
				if signf(a.get_center()[ax] - c) != signf(b.get_center()[ax] - c) and absf(o) > .008 and absf(o) < big * .08: out.append("'%s' and '%s' are almost mirrored: one is %.1f cm further from the centre in %s" % [l[i][0], l[j][0], absf(o) * 100, "x" if ax == 0 else "z"])
	if out:
		lines.append("DECIDE: make each one exact, or clearly different:")
		lines.append_array(out.slice(0, 10).map(func(t: String) -> String: return "  - " + t))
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
	_sheet.size = Vector2i(wide, HEAD + ceili(rows * cell.y))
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
	for q: Dictionary in _panels:
		var r: Rect2 = q.rect
		_paper.draw_texture_rect(q.tex, r, false)
		_paper.draw_rect(q.cell, Color(.45, .10, .08) if q.get("wrong", false) else Color(.075, .082, .092), false, 5.0 if q.get("wrong", false) else 3.0)
		_paper.draw_string_outline(font, r.position + Vector2(10, 22), q.name, HORIZONTAL_ALIGNMENT_LEFT, -1, 16, 5, Color(0, 0, 0, .7))
		_paper.draw_string(font, r.position + Vector2(10, 22), q.name, HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color.WHITE)
		if q.get("scale", 0.0) > 0.0: _rulers(font, q)
		if q.get("tags", []): _tags(font, q)
		for m: Array in q.get("marks", []):
			var p: Vector2 = r.position + m[1] * q.zoom
			if not r.has_point(p): continue
			_paper.draw_arc(p, 13, 0, TAU, 24, Color(1, .18, .12), 2.5, true)
			_paper.draw_string_outline(font, p + Vector2(15, -7), str(m[0]), HORIZONTAL_ALIGNMENT_LEFT, -1, 16, 5, Color.BLACK)
			_paper.draw_string(font, p + Vector2(15, -7), str(m[0]), HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(1, .45, .4))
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
