extends RefCounted
## Joins neighbouring faces that draw the same: same plane, light, colour, and a drawing that continues from one to the next. The shape never changes.
## It only understands what the forge writes: six corners per face, no index. Boxes stay out, because their wear depends on the size of each face (UV2).
const TILE := 900                    # how the forge marks a face whose drawing does not depend on its size

## [arrays with faces joined, how many faces were saved]
static func join(ar: Array) -> Array:
	var v: PackedVector3Array = ar[Mesh.ARRAY_VERTEX]
	if ar[Mesh.ARRAY_INDEX] or ar[Mesh.ARRAY_TANGENT] or v.size() % 6 or not (ar[Mesh.ARRAY_NORMAL] and ar[Mesh.ARRAY_COLOR]): return [ar, 0]
	var bare: bool = not (ar[Mesh.ARRAY_TEX_UV] and ar[Mesh.ARRAY_TEX_UV2])
	var n: PackedVector3Array = ar[Mesh.ARRAY_NORMAL]
	var c: PackedColorArray = ar[Mesh.ARRAY_COLOR]
	var t := PackedVector2Array()
	var d := PackedVector2Array()
	if bare:
		t.resize(v.size())
		d.resize(v.size())
		d.fill(Vector2(TILE, TILE))
	else:
		t = ar[Mesh.ARRAY_TEX_UV]
		d = ar[Mesh.ARRAY_TEX_UV2]
	var p: Array[PackedVector3Array] = []
	var uv: Array[PackedVector2Array] = []
	var from := PackedInt32Array()
	var back := PackedByteArray()
	var kept := PackedInt32Array()
	for i in range(0, v.size(), 6):
		var turned := v[i + 1] == v[i + 5]
		if int(d[i].x) % 1024 != TILE or c[i] != c[i + 1] or c[i] != c[i + 2] or not turned and v[i + 2] != v[i + 4]:
			kept.append(i)
			continue
		var o: Array = [i, i + 2, i + 1, i + 4] if turned else [i, i + 1, i + 2, i + 5]
		p.append(PackedVector3Array([v[o[0]], v[o[1]], v[o[2]], v[o[3]]]))
		uv.append(PackedVector2Array([t[o[0]], t[o[1]], t[o[2]], t[o[3]]]))
		from.append(i)
		back.append(int(turned))
	var gone := PackedByteArray()
	gone.resize(p.size())
	var saved := 0
	while true:
		var now := 0
		for way in 2:
			var a := 1 if way == 0 else 3
			var b := 3 if way == 0 else 1
			var start := {}
			for q in p.size(): if not gone[q]: start[_edge(p[q][0], p[q][b], uv[q][0], n[from[q]])] = q
			for q in p.size():
				if gone[q]: continue
				while true:
					var next: int = start.get(_edge(p[q][a], p[q][2], uv[q][a], n[from[q]]), -1)
					if next < 0 or next == q or gone[next] or not _same(q, next, a, b, p, uv, from, back, n, c, d): break
					p[q][a] = p[next][a]
					p[q][2] = p[next][2]
					uv[q][a] = uv[next][a]
					uv[q][2] = uv[next][2]
					gone[next] = 1
					now += 1
		saved += now
		if now == 0: break
	if saved == 0: return [ar, 0]
	var out := [PackedVector3Array(), PackedVector3Array(), PackedColorArray(), PackedVector2Array(), PackedVector2Array()]
	for i in kept: for k in 6:
		out[0].append(v[i + k])
		out[1].append(n[i + k])
		out[2].append(c[i + k])
		out[3].append(t[i + k])
		out[4].append(d[i + k])
	for q in p.size(): if not gone[q]: for k: int in ([0, 2, 1, 0, 3, 2] if back[q] else [0, 1, 2, 0, 2, 3]):
		out[0].append(p[q][k])
		out[1].append(n[from[q]])
		out[2].append(c[from[q]])
		out[3].append(uv[q][k])
		out[4].append(d[from[q]])
	var made := []
	made.resize(Mesh.ARRAY_MAX)
	for q: Array in [[Mesh.ARRAY_VERTEX, 0], [Mesh.ARRAY_NORMAL, 1], [Mesh.ARRAY_COLOR, 2]] + ([] if bare else [[Mesh.ARRAY_TEX_UV, 3], [Mesh.ARRAY_TEX_UV2, 4]]): made[q[0]] = out[q[1]]
	return [made, saved]
static func _edge(a: Vector3, b: Vector3, t: Vector2, n: Vector3) -> int: return hash([Vector3i((a * 5000.0).round()), Vector3i((b * 5000.0).round()), Vector2i((t * 8.0).round()), Vector3i((n * 50.0).round())])
static func _same(q: int, r: int, a: int, b: int, p: Array[PackedVector3Array], uv: Array[PackedVector2Array], from: PackedInt32Array, back: PackedByteArray, n: PackedVector3Array, c: PackedColorArray, d: PackedVector2Array) -> bool:
	var i := from[q]
	var j := from[r]
	if back[q] != back[r] or c[i] != c[j] or d[i] != d[j] or n[i].distance_squared_to(n[j]) > 1e-7: return false
	if not p[q][a].is_equal_approx(p[r][0]) or not p[q][2].is_equal_approx(p[r][b]) or not uv[q][2].is_equal_approx(uv[r][b]): return false
	var e := p[q][a] - p[q][0]
	var f := p[r][a] - p[r][0]
	var le := e.length()
	var lf := f.length()
	return le > 1e-6 and lf > 1e-6 and (e / le).distance_squared_to(f / lf) < 1e-8 and ((uv[q][a] - uv[q][0]) / le).distance_to((uv[r][a] - uv[r][0]) / lf) < .05
