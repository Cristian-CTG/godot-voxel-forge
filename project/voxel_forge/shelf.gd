extends RefCounted
## The shelf: carved pieces kept on disk, so they are not carved on every start.
## Each piece is found by the fingerprint of its orders to the forge. Change one and only that one is carved again. No list to maintain.
## Open it with Forge.open_shelf() before building and Forge.close_shelf() after. An exported game ships the file and never writes it.
## Limit: if a blob calls a function that lives in another file and only that file changes, delete the cache by hand.
const Tidy := preload("res://voxel_forge/tidy.gd")
const PATH := "res://voxel_forge/cache/pieces.res"
const VERSION := 1
const KEEP := 3                      # saves a piece survives without being asked for
static var carved := 0               # how many the last build had to carve
var had := {}                        # fingerprint: list of [mesh, materials, files that shape it, saves without use]
var made := 0
var read := 0
var _used := {}
var _new := {}
var _sums := {}
var _base := ""
var _source := FileAccess.file_exists("res://voxel_forge/forge.gd")

func _init() -> void:
	_base = "%d %s" % [VERSION, Engine.get_version_info().hash] + sum("res://voxel_forge/forge.gd") + sum("res://voxel_forge/carve.gd") + sum("res://voxel_forge/tidy.gd")
	if not ResourceLoader.exists(PATH): return
	var r: Resource = ResourceLoader.load(PATH, "", ResourceLoader.CACHE_MODE_IGNORE)
	if r and (not _source or r.get_meta("base", "") == _base):
		had = r.get_meta("pieces", {})
func sum(file: String) -> String:
	if not _sums.has(file): _sums[file] = FileAccess.get_md5(file) if _source else ""
	return _sums[file]
func fresh(q: Array) -> bool: return same(q[2])
func same(from: Dictionary) -> bool:
	if _source: for f: String in from: if sum(f) != from[f]: return false
	return true
## The stored piece, or an empty list. Equal pieces come out in the order they were stored
func take(key: Vector2i) -> Array:
	var i: int = _used.get(key, 0)
	_used[key] = i + 1
	var all: Array = had.get(key, [])
	if i >= all.size() or not fresh(all[i]):
		made += 1
		return []
	read += 1
	return all[i]
func keep(key: Vector2i, mesh: ArrayMesh, mats: Array, files: Array) -> void:
	if not _source: return
	var raw := []
	for i in mesh.get_surface_count():
		raw.append(mesh.surface_get_arrays(i))
		raw[-1][Mesh.ARRAY_TANGENT] = null
	var from := {}
	for f: String in files: from[f] = sum(f)
	_new[Vector3i(key.x, key.y, _used[key] - 1)] = [raw, mats, from, 0]
## Ready to store: faces that draw the same joined, repeated corners only once
static func packed(ar: Array) -> Array:
	var st := SurfaceTool.new()
	st.create_from_arrays(Tidy.join(ar)[0])
	st.index()
	return st.commit_to_arrays()
## Saves what was carved this time
func close() -> void:
	carved = _new.size()
	if _new.is_empty(): return
	for key: Vector2i in had.keys():
		var all: Array = had[key]
		if _used.has(key): for q: Array in all: q[3] = 0
		else:
			for q: Array in all: q[3] += 1
			if all[0][3] > KEEP or not all.all(fresh): had.erase(key)
	var todo: Array = _new.values()
	if todo: WorkerThreadPool.wait_for_group_task_completion(WorkerThreadPool.add_group_task(func(i: int) -> void: todo[i][0] = todo[i][0].map(packed), todo.size()))
	for q: Array in todo:
		var bare := ArrayMesh.new()
		for ar: Array in q[0]: bare.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, ar)
		q[0] = bare
	for k: Vector3i in _new:
		var all: Array = had.get_or_add(Vector2i(k.x, k.y), [])
		if k.z < all.size(): all[k.z] = _new[k]
		else: all.append(_new[k])
	var r := Resource.new()
	r.set_meta("base", _base)
	r.set_meta("pieces", had)
	DirAccess.make_dir_recursive_absolute(PATH.get_base_dir())
	var own := PATH.get_basename() + "_%d.res" % OS.get_process_id()
	if ResourceSaver.save(r, own, ResourceSaver.FLAG_COMPRESS) != OK or DirAccess.rename_absolute(own, PATH) != OK: DirAccess.remove_absolute(own)
