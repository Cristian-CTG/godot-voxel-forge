extends SceneTree
## Finds what costs a lot without being noticed, in any scene. No display needed:
##   godot --headless --path . --fixed-fps 60 -s voxel_forge/heavy_check.gd -- res://my_scene.tscn [all]      expect WEIGHT: OK
## 1. Awake shadows: something that never stops moving and casts a shadow makes every light in range redraw its whole surroundings each frame.
##    Fix: cast_shadow = off on that part. For a character, which must move, add it to the group "heavy_check_ignore".
## 2. Extra faces: neighbours that draw the same and are still separate. Pieces from the forge join themselves when the shelf stores them.
## 3. Loose meshes: hundreds of tiny ones that never move, each drawn on its own. Join them, or use MultiMesh if they are equal.
## 4. With `all`: the heaviest meshes, the densest for their size, and equal ones that do not share a mesh. Only information.
const Tidy := preload("tidy.gd")
const IGNORE := &"heavy_check_ignore"
const FRAMES := 60
const OFTEN := 20                    # of those frames, how many it must move in: one knock does not count
const WASTE := [300, .25]            # extra faces, and share of the mesh, from which it fails
var w: Node
const LOOSE := 200                   # tiny still meshes from which it fails
var bad := 0
var _moving := {}
func _init() -> void: _run.call_deferred()
func _run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.is_empty() or not ResourceLoader.exists(args[0]):
		print("WEIGHT: scene not found. Usage: ... -s voxel_forge/heavy_check.gd -- res://my_scene.tscn [all]")
		return quit(2)
	w = load(args[0]).instantiate()
	root.add_child(w)
	var shelf: GDScript = load("res://voxel_forge/shelf.gd") if ResourceLoader.exists("res://voxel_forge/shelf.gd") else null      # only if the project uses the kit
	if shelf and shelf.carved > 0 and not "again" in args:      # just carved and not joined yet: look from a second run, which reads the shelf
		var said := []
		var how := OS.execute(OS.get_executable_path(), ["--headless", "--path", ProjectSettings.globalize_path("res://"), "--fixed-fps", "60", "-s", get_script().resource_path, "--"] + Array(args) + ["again"], said, true)
		print("\n".join(said))
		return quit(how)
	for i in 120: await process_frame      # let everything settle
	await _shadows()
	_loose()
	_faces("all" in args)
	print("WEIGHT: ", "OK" if bad == 0 else "%d to fix" % bad)
	quit(int(bad > 0))
func _skip(o: Node) -> bool:
	while o:
		if o.is_in_group(IGNORE): return true
		o = o.get_parent()
	return false

func _shadows() -> void:
	var lit := []
	for l: Light3D in w.find_children("*", "Light3D", true, false): if l.shadow_enabled and l.is_visible_in_tree(): lit.append(l)
	var was := {}
	for o: GeometryInstance3D in w.find_children("*", "GeometryInstance3D", true, false): if o.cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_OFF and not _skip(o): was[o] = _state(o)
	var moved := {}
	for f in FRAMES:
		await process_frame
		for o: Variant in was.keys():
			if not is_instance_valid(o):
				was.erase(o)
				moved.erase(o)
				continue
			var now := _state(o)
			if now != was[o]: moved[o] = moved.get(o, 0) + 1
			was[o] = now
	var found := 0
	_moving = moved
	for o: Variant in moved:
		if not is_instance_valid(o) or moved[o] < OFTEN: continue
		var box: AABB = o.global_transform * o.get_aabb()
		var who := []
		for l: Light3D in lit:
			if l is DirectionalLight3D: continue      # it redraws its shadows every frame anyway
			if l.global_position.distance_to(l.global_position.clamp(box.position, box.end)) < (l.omni_range if l is OmniLight3D else l.spot_range): who.append(str(w.get_path_to(l)))
		if who.is_empty(): continue
		found += 1
		print("  SHADOW  %s, %.2f m, keeps moving and wakes %d lights: %s" % [w.get_path_to(o), box.size.length(), who.size(), ", ".join(who.slice(0, 4))])
	bad += found
	print("  awake shadows: %d" % found)
func _loose() -> void:
	var by := {}      # equal mesh and material go together by themselves
	var looks := {}
	var tris := 0
	for o: MeshInstance3D in w.find_children("*", "MeshInstance3D", true, false):
		if o.mesh == null or not o.is_visible_in_tree() or o.skin or _moving.has(o): continue
		for i in o.mesh.get_surface_count():
			by[[o.mesh, i, o.get_active_material(i)]] = o
			looks[o.get_active_material(i)] = true
		tris += o.mesh.get_faces().size() / 3
	var few := tris / maxf(1.0, by.size())
	if by.size() > LOOSE and few < 150.0:
		bad += 1
		print("  LOOSE   %d different meshes of about %d triangles that never move, with %d materials: join the ones of each piece, and share materials of the same colour" % [by.size(), few, looks.size()])
static func _state(o: GeometryInstance3D) -> Array: return [o.global_transform, true] if o.is_visible_in_tree() else [false]

func _faces(more: bool) -> void:
	var by := {}      # each mesh once: [who wears it, how many use it]
	for o: MeshInstance3D in w.find_children("*", "MeshInstance3D", true, false): if o.mesh is ArrayMesh: by.get_or_add(o.mesh, [o, 0])[1] += 1
	var list := []
	for m: ArrayMesh in by: for i in m.get_surface_count(): if m.surface_get_primitive_type(i) == Mesh.PRIMITIVE_TRIANGLES: list.append([m, m.surface_get_arrays(i)])
	if list.is_empty(): return
	var res := []
	res.resize(list.size())
	WorkerThreadPool.wait_for_group_task_completion(WorkerThreadPool.add_group_task(func(i: int) -> void: res[i] = _look(list[i][1]), list.size()))
	var sum := {}
	for i in list.size():
		var q: Array = sum.get_or_add(list[i][0], [0, 0, 0.0, 0])
		for k in 3: q[k] += res[i][k]
		q[3] = hash([q[3], res[i][3]])
	var all := 0
	var over := 0
	var keys: Array = sum.keys()
	keys.sort_custom(func(a: ArrayMesh, b: ArrayMesh) -> bool: return sum[a][1] > sum[b][1])
	for m: ArrayMesh in keys:
		var q: Array = sum[m]
		all += q[0] * by[m][1]
		over += q[1] * 2 * by[m][1]
		if q[1] < WASTE[0] or q[1] * 2.0 / q[0] < WASTE[1]: continue
		bad += 1
		print("  FACES   %s: %d triangles, %d too many" % [w.get_path_to(by[m][0]), q[0], q[1] * 2])
	print("  %d triangles in %d meshes; %d could be joined" % [all, keys.size(), over])
	if not more: return
	keys.sort_custom(func(a: ArrayMesh, b: ArrayMesh) -> bool: return sum[a][0] * by[a][1] > sum[b][0] * by[b][1])
	print("  -- heaviest")
	for m: ArrayMesh in keys.slice(0, 15): print("  %8d  %s%s" % [sum[m][0] * by[m][1], w.get_path_to(by[m][0]), " x%d" % by[m][1] if by[m][1] > 1 else ""])
	print("  -- densest (triangles per square metre)")
	var dense := keys.filter(func(m: ArrayMesh) -> bool: return sum[m][0] > 1500)
	dense.sort_custom(func(a: ArrayMesh, b: ArrayMesh) -> bool: return sum[a][0] / sum[a][2] > sum[b][0] / sum[b][2])
	for m: ArrayMesh in dense.slice(0, 15): print("  %8d  %s, %d triangles" % [sum[m][0] / sum[m][2], w.get_path_to(by[m][0]), sum[m][0]])
	var same := {}
	for m: ArrayMesh in sum: same.get_or_add(sum[m][3], []).append(m)
	var twins: Array = same.values().filter(func(l: Array) -> bool: return l.size() > 1)
	twins.sort_custom(func(a: Array, b: Array) -> bool: return sum[a[0]][0] * a.size() > sum[b[0]][0] * b.size())
	print("  -- equal, each with its own mesh: %d groups" % twins.size())
	for l: Array in twins.slice(0, 10): print("  %8d  %s x%d" % [sum[l[0]][0] * l.size(), w.get_path_to(by[l[0]][0]), l.size()])
## [triangles, extra faces, square metres, fingerprint]
static func _look(ar: Array) -> Array:
	var v: PackedVector3Array = ar[Mesh.ARRAY_VERTEX]
	var x: Variant = ar[Mesh.ARRAY_INDEX]
	ar[Mesh.ARRAY_TANGENT] = null      # Godot makes them up when reading
	var mark := hash([v, ar[Mesh.ARRAY_TEX_UV], ar[Mesh.ARRAY_COLOR], x])
	if x:      # tidy.gd only understands loose corners
		for k: int in [Mesh.ARRAY_VERTEX, Mesh.ARRAY_NORMAL, Mesh.ARRAY_COLOR, Mesh.ARRAY_TEX_UV, Mesh.ARRAY_TEX_UV2]: if ar[k]:
			var to: Variant = ar[k].duplicate()
			to.resize(x.size())
			for i: int in x.size(): to[i] = ar[k][x[i]]
			ar[k] = to
		ar[Mesh.ARRAY_INDEX] = null
		v = ar[Mesh.ARRAY_VERTEX]
	var area := 0.0
	for i in range(0, v.size() - 2, 3): area += (v[i + 1] - v[i]).cross(v[i + 2] - v[i]).length() * .5
	return [v.size() / 3, Tidy.join(ar)[1], maxf(area, 1e-4), mark]
