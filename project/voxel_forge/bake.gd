extends RefCounted
## Turns several carved objects into light meshes that share one texture: flat faces are joined, and the drawing of every voxel goes to the texture.
##     var meshes := Bake.make({"hammer": carve_a, "head": carve_b})          # name: ArrayMesh
##     var meshes := Bake.cached("tools", ["res://my_tools.gd"], func() -> Dictionary: return {...})      # carved only when a file changes
const Forge := preload("res://voxel_forge/forge.gd")
const FOLDER := "res://voxel_forge/cache/"
const WIDE := 256
const WAYS: Array[Vector2i] = [Vector2i(1, 1), Vector2i(-1, 1), Vector2i(1, -1), Vector2i(-1, -1), Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]

## Reads res://voxel_forge/cache/<name>.res, or calls `carve` (which returns {name: Carve}) and stores the result. `files`: other scripts the shapes depend on. The one that calls is always counted
static func cached(name: String, files: Array, carve: Callable) -> Dictionary:
	var path := FOLDER + name + ".res"
	var source := FileAccess.file_exists("res://voxel_forge/carve.gd")      # an exported game has no source to compare
	var mark := str(Engine.get_version_info().hash)
	if source and carve.get_object() is GDScript: mark += (carve.get_object() as GDScript).source_code.md5_text()      # the script that asks counts without being listed
	if source: for f: String in files + ["res://voxel_forge/carve.gd", "res://voxel_forge/bake.gd"]: mark += FileAccess.get_md5(f)
	if ResourceLoader.exists(path):
		var r: Resource = ResourceLoader.load(path, "", ResourceLoader.CACHE_MODE_IGNORE)
		if r and (not source or r.get_meta("mark", "") == mark): return r.get_meta("meshes")
	var made := make(carve.call())
	if source:
		DirAccess.make_dir_recursive_absolute(FOLDER)
		var r := Resource.new()
		r.set_meta("mark", mark)
		r.set_meta("meshes", made)
		var own := FOLDER + "%s_%d.res" % [name, OS.get_process_id()]      # another run may be reading the good one
		if ResourceSaver.save(r, own, ResourceSaver.FLAG_COMPRESS) != OK or DirAccess.rename_absolute(own, path) != OK: DirAccess.remove_absolute(own)
	return made

static func make(objects: Dictionary) -> Dictionary:
	var names: Array = objects.keys()
	var made := []
	made.resize(names.size())
	WorkerThreadPool.wait_for_group_task_completion(WorkerThreadPool.add_group_task(func(i: int) -> void: made[i] = objects[names[i]].planes(), names.size()))
	var all := []
	for list: Array in made: for q: Array in list:
		q.append(Vector2i.ZERO)
		q.append(q[5] > q[4])      # lying down it fits better
		all.append(q)
	all.sort_custom(func(a: Array, b: Array) -> bool: return mini(a[4], a[5]) > mini(b[4], b[5]) if mini(a[4], a[5]) != mini(b[4], b[5]) else maxi(a[4], a[5]) > maxi(b[4], b[5]))
	var same := {}      # equal drawings share one place
	var rows := []      # [y, height, next free x]
	var high := 0
	for q: Array in all:
		var w: int = maxi(q[4], q[5]) + 2      # one voxel of margin all around: antialiasing reads a little outside the face
		var h: int = mini(q[4], q[5]) + 2
		assert(w <= WIDE, "Object wider than %d voxels: use a larger voxel" % WIDE)
		var id := hash([q[4], q[5], q[6]])
		if same.has(id):
			q[9] = same[id]
			continue
		var row := -1
		for i in rows.size(): if rows[i][1] >= h and rows[i][2] + w <= WIDE and (row < 0 or rows[i][1] < rows[row][1]): row = i
		if row < 0 or rows[row][1] > h + 2 and h > 1:
			rows.append([high, h, 0])
			row = rows.size() - 1
			high += h
		q[9] = Vector2i(rows[row][2], rows[row][0])
		same[id] = q[9]
		rows[row][2] += w
	var tall := maxi(4, ceili(high / 4.0) * 4)
	var color := Image.create_empty(WIDE, tall, false, Image.FORMAT_RGBA8)
	var shape := Image.create_empty(WIDE, tall, false, Image.FORMAT_RG8)
	var out := {}
	for n in names.size():
		var part := [PackedVector3Array(), PackedVector3Array(), PackedVector2Array(), PackedVector2Array(), PackedFloat32Array()]
		for q: Array in made[n]:
			var wide: int = q[4]
			var deep: int = q[5]
			var art: Array = q[6]
			var from: Vector2i = (q[9] as Vector2i) + Vector2i.ONE
			for i in art.size():
				var c: Array = art[i]
				if c.is_empty(): continue
				var x := i % wide
				var y := i / wide
				var tone := Color(c[0].r, c[0].g, c[0].b, (int(c[1]) * 64 + roundi(float(c[2]) * 63.0)) / 255.0)
				var turn := Color(c[3].x * .5 + .5, c[3].y * .5 + .5, 0)
				var to := from + (Vector2i(y, x) if q[10] else Vector2i(x, y))
				color.set_pixelv(to, tone)
				shape.set_pixelv(to, turn)
				for w in WAYS:      # antialiasing reads a little outside: margins and covered voxels copy a neighbour
					var X := x + w.x
					var Y := y + w.y
					if X >= 0 and Y >= 0 and X < wide and Y < deep and art[Y * wide + X]: continue
					to = from + (Vector2i(Y, X) if q[10] else Vector2i(X, Y))
					color.set_pixelv(to, tone)
					shape.set_pixelv(to, turn)
			var U: Vector3 = q[1]
			var V: Vector3 = q[2]
			var du := Vector2(0, q[4]) if q[10] else Vector2(q[4], 0)
			var dv := Vector2(q[5], 0) if q[10] else Vector2(0, q[5])
			var cell := Vector2(q[7]) + Vector2(300 + int(q[8]) * 64, 300)
			var corners := [[Vector3.ZERO, Vector2.ZERO, Vector2.ZERO], [U, du, Vector2(q[4], 0)], [U + V, du + dv, Vector2(q[4], q[5])], [V, dv, Vector2(0, q[5])]]
			var right := U.cross(V).dot(q[3]) > 0.0
			var way := U.normalized()
			for i: int in ([0, 2, 1, 0, 3, 2] if right else [0, 1, 2, 0, 2, 3]):
				part[0].append((q[0] as Vector3) + (corners[i][0] as Vector3))
				part[1].append(q[3])
				part[2].append((Vector2(q[9]) + Vector2.ONE + corners[i][1]) / Vector2(WIDE, tall))
				part[3].append(cell + corners[i][2])
				part[4].append_array([way.x, way.y, way.z, 1.0 if right else -1.0])
		out[names[n]] = part
	var mat := ShaderMaterial.new()
	mat.shader = load("res://voxel_forge/baked.gdshader")
	mat.set_shader_parameter("color_map", ImageTexture.create_from_image(color))
	mat.set_shader_parameter("shape_map", ImageTexture.create_from_image(shape))
	for k: String in out:
		var ar := []
		ar.resize(Mesh.ARRAY_MAX)
		for q: Array in [[Mesh.ARRAY_VERTEX, 0], [Mesh.ARRAY_NORMAL, 1], [Mesh.ARRAY_TEX_UV, 2], [Mesh.ARRAY_TEX_UV2, 3], [Mesh.ARRAY_TANGENT, 4]]: ar[q[0]] = out[k][q[1]]
		var m := ArrayMesh.new()
		m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, ar)
		m.surface_set_material(0, mat)
		out[k] = m
	return out
