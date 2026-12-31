extends RefCounted
## Finds flickering faces: two faces on the same plane, looking the same way, with different drawings, fight for every pixel.
##     var found: Array = await Overlap.new(node).search()      # [{a, b, cm2, at, n}], largest first
const SEAM := .001                   # metres: closer than this, they flicker
const LEAST := 1.5                   # square centimetres from which it shows
const SLAB := .004
var home: Node3D
var _faces := {}
var _plain := StandardMaterial3D.new()
var _solid := {}

func _init(room: Node3D) -> void: home = room

func _look() -> Array:
	var l: Array = []
	for n: MeshInstance3D in home.find_children("*", "MeshInstance3D", true, false):
		if n.mesh == null or not n.is_visible_in_tree() or n.custom_aabb.has_volume() or n.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY: continue
		var mats: Array = []
		for s in n.mesh.get_surface_count():
			var m := n.get_active_material(s)
			if m == null: m = _plain
			if m is BaseMaterial3D and (m.no_depth_test or m.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED): m = null
			elif m is ShaderMaterial and (m.shader.code.contains("ALPHA") or m.shader.code.contains("blend_add")): m = null
			mats.append([m, _tint(m)])
		if not _faces.has(n.mesh):
			var by: Array = []
			for s in n.mesh.get_surface_count():
				var ar := n.mesh.surface_get_arrays(s)
				var v: PackedVector3Array = ar[Mesh.ARRAY_VERTEX]
				var c: PackedColorArray = ar[Mesh.ARRAY_COLOR] if ar[Mesh.ARRAY_COLOR] != null else PackedColorArray()
				if ar[Mesh.ARRAY_INDEX] != null:
					var vv := PackedVector3Array()
					var cc := PackedColorArray()
					for i: int in ar[Mesh.ARRAY_INDEX]:
						vv.append(v[i])
						if c: cc.append(c[i])
					v = vv
					c = cc
				by.append([v, c])
			_faces[n.mesh] = by
			var all := n.mesh.get_faces()
			_solid[n.mesh] = [n.mesh.generate_triangle_mesh(), all, _boxes(all)]
		var at := home.global_transform.affine_inverse() * n.global_transform
		l.append({"id": n.get_instance_id(), "who": who(n), "mesh": n.mesh, "at": at, "back": at.affine_inverse(), "box": (at * n.mesh.get_aabb()).grow(.002), "mats": mats})
	return l
func who(n: Node) -> String:
	var p: String = n.get_meta("piece", "")
	var own := "" if String(n.name).begins_with("@") else " " + n.name
	return (p + " " if p else "") + String(n.get_meta("from", "")) + own
func _tint(m: Material) -> Variant:
	if m is BaseMaterial3D: return [m.albedo_color, m.albedo_texture, m.vertex_color_use_as_albedo]
	if m is ShaderMaterial:
		var l: Array = [m.shader]
		for u: Dictionary in m.shader.get_shader_uniform_list(): if true: l.append(m.get_shader_parameter(u.name))
		return l
	return m

func search(only: Array = []) -> Array:
	var l := _look()
	var out: Array = []
	var job := WorkerThreadPool.add_task(func() -> void: out.append_array(_compare(l, only)))
	while not WorkerThreadPool.is_task_completed(job): await (Engine.get_main_loop() as SceneTree).process_frame
	WorkerThreadPool.wait_for_task_completion(job)
	return out

func _compare(l: Array, only: Array) -> Array:
	var planes := {}
	for i in l.size():
		var o: Dictionary = l[i]
		var mine: bool = only.is_empty() or o.id in only
		var near: Array[AABB] = []
		for j in l.size(): if j != i and (mine or l[j].id in only) and (o.box as AABB).intersects(l[j].box): near.append(o.box.intersection(l[j].box).grow(.001))
		for s in o.mats.size():
			var m: Material = o.mats[s][0]
			if m == null: continue
			var f: Array = _faces[o.mesh][s]
			var whole: bool = mine and not f[1].is_empty()
			if near.is_empty() and not whole: continue
			var v: PackedVector3Array = o.at * f[0]
			for k in range(0, v.size(), 3):
				var a := v[k]
				var b := v[k + 1]
				var c := v[k + 2]
				if not whole:
					var t := AABB(a, Vector3.ZERO).expand(b).expand(c)
					var hit := false
					for q in near:
						if q.intersects(t.grow(.0005)):
							hit = true
							break
					if not hit: continue
				var n := (c - a).cross(b - a)
				if n.length_squared() < 1e-14: continue
				n = n.normalized() * (-1.0 if o.at.basis.determinant() < 0.0 else 1.0)
				var ax := n.abs().max_axis_index()
				var pts := PackedVector2Array([Vector2(a[(ax + 1) % 3], a[(ax + 2) % 3]), Vector2(b[(ax + 1) % 3], b[(ax + 2) % 3]), Vector2(c[(ax + 1) % 3], c[(ax + 2) % 3])])
				var d := n.dot(a)
				var key := Vector4i(roundi(n.x * 100.0), roundi(n.y * 100.0), roundi(n.z * 100.0), floori(d / SLAB))
				if not planes.has(key): planes[key] = []
				planes[key].append([i, o.mats[s][1], Rect2(pts[0], Vector2.ZERO).expand(pts[1]).expand(pts[2]), pts, d, n, [a, b, c], f[1][k] if f[1] else Color.WHITE, key.w])
	var found := {}
	for key: Vector4i in planes:
		var both: Array = planes[key] + planes.get(key + Vector4i(0, 0, 0, 1), [])
		if both.size() < 2: continue
		both.sort_custom(func(p: Array, q: Array) -> bool: return p[2].position.x < q[2].position.x)
		var open: Array = []
		for b: Array in both:
			var rb: Rect2 = b[2]
			var keep: Array = []
			for a: Array in open:
				var ra: Rect2 = a[2]
				if ra.end.x <= rb.position.x + .0005: continue
				keep.append(a)
				if a[8] != key.w and b[8] != key.w: continue
				if ra.end.y <= rb.position.y + .0005 or rb.end.y <= ra.position.y + .0005: continue
				if _apart(a, b) > SEAM or (a[1] == b[1] and (a[7] as Color).is_equal_approx(b[7])): continue
				if only and not l[a[0]].id in only and not l[b[0]].id in only: continue
				_pair(l, a, b, found)
			keep.append(b)
			open = keep
	var out := found.values().filter(func(p: Dictionary) -> bool: return p.cm2 >= LEAST)
	out.sort_custom(func(p: Dictionary, q: Dictionary) -> bool: return p.cm2 > q.cm2)
	return out

func _apart(a: Array, b: Array) -> float:
	var big := a if (a[2] as Rect2).get_area() >= (b[2] as Rect2).get_area() else b
	return absf((big[5] as Vector3).dot(b[6][0] - a[6][0]))
func _pair(l: Array, a: Array, b: Array, found: Dictionary) -> void:
	var pol := _clip(a[3], b[3])
	if pol.is_empty(): return
	var area := 0.0
	var mid := Vector2.ZERO
	for i in pol.size():
		mid += pol[i] / pol.size()
		if i > 1: area += absf((pol[i - 1] - pol[0]).cross(pol[i] - pol[0])) * .5
	if area < 1e-6: return
	var n: Vector3 = a[5]
	var seen := 0
	var at := Vector3.ZERO
	var tests: Array = [mid]
	for p in pol: tests.append(mid.lerp(p, .8))
	for u: Vector2 in tests:
		var w := _lift(a, u)
		if _buried(l, w, n): continue
		seen += 1
		at = w
	if seen == 0: return
	area *= float(seen) / tests.size() / maxf(.5, n.abs()[n.abs().max_axis_index()])
	var k := "%d|%d|%s" % [mini(a[0], b[0]), maxi(a[0], b[0]), Vector3i(n.round())]
	if not found.has(k): found[k] = {"a": l[a[0]].who, "b": l[b[0]].who, "ids": [l[a[0]].id, l[b[0]].id], "cm2": 0.0, "at": at, "n": n, "top": 0.0}
	found[k].cm2 += area * 1e4
	if area > found[k].top:
		found[k].top = area
		found[k].at = at

func _lift(t: Array, p: Vector2) -> Vector3:
	var q: PackedVector2Array = t[3]
	var d := (q[1] - q[0]).cross(q[2] - q[0])
	var v := (p - q[0]).cross(q[2] - q[0]) / d
	var w := (q[1] - q[0]).cross(p - q[0]) / d
	return t[6][0] * (1.0 - v - w) + t[6][1] * v + t[6][2] * w
func _buried(l: Array, p: Vector3, n: Vector3) -> bool:
	p += n * .0015
	var t := n.cross(Vector3(.31, .83, .46)).normalized()
	var u := n.cross(t)
	for o: Dictionary in l:
		if not (o.box as AABB).has_point(p): continue
		if _solid[o.mesh][2]:
			var q: Vector3 = o.back * p
			for b: AABB in _solid[o.mesh][2]: if q.clamp(b.position, b.end) == q: return true
			continue
		if _behind(o, p, n): return true
		var out := 0
		for d: Vector3 in [t, -t, u, -u]: out += int(_behind(o, p, d))
		if out >= 2: return true
	return false
func _boxes(v: PackedVector3Array) -> Array[AABB]:
	var l: Array[AABB] = []
	if v.size() % 36: return l
	for i in range(0, v.size(), 36):
		var b := AABB(v[i], Vector3.ZERO)
		for k in range(1, 36): b = b.expand(v[i + k])
		var e := b.end
		for k in 36:
			var p := v[i + k]
			for x in 3: if minf(absf(p[x] - b.position[x]), absf(p[x] - e[x])) > 1e-5: return []
		if not b.has_volume(): return []
		l.append(b.grow(-.0002))
	return l
func _behind(o: Dictionary, p: Vector3, d: Vector3) -> bool:
	d = (o.back.basis * d).normalized()
	var h: Dictionary = (_solid[o.mesh][0] as TriangleMesh).intersect_ray(o.back * p, d)
	if h.is_empty(): return false
	var c: PackedVector3Array = _solid[o.mesh][1]
	var i: int = h.face_index * 3
	return (c[i + 2] - c[i]).cross(c[i + 1] - c[i]).dot(d) > 0.0
func _clip(s: PackedVector2Array, c: PackedVector2Array) -> PackedVector2Array:
	var r := s
	var sg := signf((c[1] - c[0]).cross(c[2] - c[0]))
	for i in 3:
		var a := c[i]
		var e := c[(i + 1) % 3] - a
		var o := PackedVector2Array()
		for j in r.size():
			var p := r[j]
			var q := r[(j + 1) % r.size()]
			var dp := e.cross(p - a) * sg
			var dq := e.cross(q - a) * sg
			if dp >= 0.0: o.append(p)
			if (dp >= 0.0) != (dq >= 0.0): o.append(p.lerp(q, dp / (dp - dq)))
		r = o
		if r.size() < 3: return PackedVector2Array()
	return r
