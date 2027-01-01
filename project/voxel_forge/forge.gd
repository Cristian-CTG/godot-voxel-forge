extends RefCounted
## The forge: boxes, round voxel rods, bends, blobs and perforated sheets, gathered into one mesh per material.
## Round shapes read as round through light: every face carries the normal of the true cylinder, not of its cube.
## What metal.gdshaderinc reads: COLOR = linear colour, alpha = how rusty; UV = position in voxels, +y up; UV2 = face size in voxels + 1024 * kind.
## Metres, +y up. Typical use:
##     var f := Forge.new()
##     f.rod(Vector3.ZERO, Vector3(0, 1, 0), .05, Forge.STEEL, .3)
##     f.put(parent)
enum {PAINT, BARE, RUBBER, CLEAN}      # painted metal, polished metal, matte (rubber, cloth, skin), painted with no dirt
const STEEL := Color(.185, .20, .205)
const IRON := Color(.13, .135, .14)
const OXIDE := Color(.335, .125, .09)
const BLACK := Color(.055, .055, .06)
const YELLOW := Color(.62, .43, .07)
const COPPER := Color(.62, .31, .15)
var at := Transform3D()              # where the next shapes land
var s := .025                        # voxel side, in metres
var mat := "metal"                   # shader file used for the next shapes: metal, concrete, wood, tread, glass or holes
var cut := Plane()                   # if it has a normal, whatever goes below height d is trimmed flat
var part := ""                       # name of the part being drawn: f.part = "lid". Reports use it, the mesh does not change
## While it is a list, every shape leaves here what it is: [part, shape, box, line of code]. The studio turns it on
static var notes: Variant = null
func _note(what: String, box: AABB) -> void:
	var line := 0
	for q: Dictionary in get_stack(): if not (q.source as String).begins_with("res://voxel_forge/"):
		line = q.line
		break
	notes.append([part, what, at * box, line])
var _by := {}:
	get:
		if not _busy:
			_raw = true
			_play()
		return _by
var _k := 0
# --- the shelf: while open, orders are only written down. When the mesh is asked for it is read from disk, or carved if missing
const Shelf := preload("res://voxel_forge/shelf.gd")
static var shelf: Shelf = null
## Call before building a scene, and close_shelf() after. Unchanged pieces are then read from disk instead of carved
static func open_shelf() -> void: shelf = Shelf.new()
static func close_shelf() -> void:
	if shelf: shelf.close()
	shelf = null
var _todo := []
var _sum := 0
var _count := 0
var _from := {}
var _busy := false
var _raw := false
func _wait(what: StringName, args: Array, mark: Variant = null) -> bool:
	if shelf == null or _busy or _raw: return false
	_todo.append([what, args, at, s, mat, cut, _k])
	_sum = hash([_sum, what, args if mark == null else mark, at, s, mat, cut, _k])
	_count += 1
	return true
func _play() -> void:
	if _todo.is_empty(): return
	var list := _todo
	_todo = []
	var was := [at, s, mat, cut, _k]
	_busy = true
	for q: Array in list:
		at = q[2]
		s = q[3]
		mat = q[4]
		cut = q[5]
		_k = q[6]
		callv(q[0], q[1])
	_busy = false
	at = was[0]
	s = was[1]
	mat = was[2]
	cut = was[3]
	_k = was[4]
## A shape written as code cannot be compared, but it can be sampled: that tells two different ones apart
static func probe(lo: Vector3, hi: Vector3, f: Callable) -> int:
	var l := []
	for x in 4: for y in 4: for z in 4: l.append(f.call(lo + (hi - lo) * (Vector3(x, y, z) + Vector3.ONE * .5) / 4.0))
	return hash(l)
func _shaped() -> void:
	for q: Dictionary in get_stack(): if not q.source in ["res://voxel_forge/forge.gd", "res://voxel_forge/carve.gd"]:
		_from[q.source] = true
		return

func _sheet() -> Array:
	if not _by.has(mat): _by[mat] = [PackedVector3Array(), PackedVector3Array(), PackedColorArray(), PackedVector2Array(), PackedVector2Array()]
	return _by[mat]
func _quad(p: Array, n: Vector3, c: Array, uv: Array, dim: Vector2) -> void:
	if _wait(&"_quad", [p, n, c, uv, dim]): return
	var q := _sheet()
	var flat_: Vector3 = (p[1] - p[0]).cross(p[3] - p[0])
	var turned := (at.basis * n).normalized()
	for i: int in ([0, 2, 1, 0, 3, 2] if flat_.dot(n) > 0.0 else [0, 1, 2, 0, 2, 3]):
		var w: Vector3 = at * (p[i] as Vector3)
		if cut.normal != Vector3.ZERO and w.y < cut.d: w -= cut.normal * ((w.y - cut.d) / cut.normal.y)
		q[0].append(w)
		q[1].append(turned)
		q[2].append(c[i])
		q[3].append(uv[i])
		q[4].append(dim)
func _tone(c: Color, old: float) -> Color:
	var l := c.srgb_to_linear()
	l.a = clampf(old, 0.0, 1.0)
	return l

## Work against a surface: x across, y away from the wall, z along
func frame(p: Vector3, along: Vector3, wall: Vector3) -> void:
	var y := -wall.slide(along).normalized()
	at = Transform3D(Basis(y.cross(along).normalized(), y, along.normalized()), p)
## Back to the piece's own origin
func home() -> void: at = Transform3D()

## Box from corner a to corner b. `old`: rust from 0 to 1
func box(a: Vector3, b: Vector3, c := STEEL, old := .25, kind := PAINT) -> void:
	if _wait(&"box", [a, b, c, old, kind]):
		_k = (_k + 7) % 29
		return
	_k = (_k + 7) % 29
	if notes != null: _note("box", AABB(a.min(b), (b - a).abs()))
	var g := .0007 * (1 + _k % 4)      # each box grows a little, by its own amount, so that touching boxes do not share a plane
	var lo := a.min(b) - Vector3.ONE * g
	var t := (b - a).abs() + Vector3.ONE * g * 2.0
	var l := _tone(c, old)
	for ax in 3:
		var u := (ax + 1) % 3
		var v := (ax + 2) % 3
		if u == 1:
			u = v
			v = 1
		var A := Vector3.ZERO
		var B := Vector3.ZERO
		A[u] = t[u]
		B[v] = t[v]
		var dim := Vector2(t[u], t[v]) / s
		for e: float in [0.0, 1.0]:
			var p := lo
			p[ax] += t[ax] * e
			var m := Vector3.ZERO
			m[ax] = e * 2.0 - 1.0
			var from := Vector2(_k * 37, _k * 11 + ax * 64)
			_quad([p, p + A, p + A + B, p + B], m, [l, l, l, l], [from, from + Vector2(dim.x, 0), from + dim, from + Vector2(0, dim.y)], Vector2(ceilf(dim.x - .3) + 1024.0 * kind, ceilf(dim.y - .3)))
## Box from its centre and size
func cube(p: Vector3, size: Vector3, c := STEEL, old := .25, kind := PAINT) -> void: box(p - size * .5, p + size * .5, c, old, kind)

static func across(d: Vector3) -> Array:
	var up := Vector3.UP if absf(d.y) < .9 else Vector3.BACK
	var x := up.cross(d).normalized()
	return [x, d.cross(x).normalized()]
func _wide(r: float) -> int: return maxi(2, roundi(r * 2.0 / s))

static var _cuts := {}
static func _round(n: int) -> Array:
	if _cuts.has(n): return _cuts[n]
	var h := n * .5
	var full := func(i: int, j: int) -> bool: return i >= 0 and j >= 0 and i < n and j < n and Vector2(i + .5 - h, j + .5 - h).length() <= h + .02
	var skin := []
	for i in n: for j in n:
		if not full.call(i, j): continue
		for q: Vector2i in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			if full.call(i + q.x, j + q.y): continue
			var mid := Vector2(i + .5 - h, j + .5 - h) + Vector2(q) * .5
			var t := Vector2(q.y, q.x).abs() * .5
			var turn := roundf(atan2(mid.x, mid.y) * h)
			skin.append([mid - t, mid + t, (mid.normalized() * .85 + Vector2(q) * .15).normalized(), 512.0 - absf(turn) + (256.0 if turn < 0 else 0.0)])
	var lid := []
	for j in n:
		var i0 := 0
		while i0 < n and not full.call(i0, j): i0 += 1
		if n - i0 <= i0: continue
		if lid and lid[-1][0].x == i0 and lid[-1][2].y == j:
			lid[-1][2].y = j + 1
			lid[-1][3].y = j + 1
		else: lid.append([Vector2(i0, j), Vector2(n - i0, j), Vector2(n - i0, j + 1), Vector2(i0, j + 1)])
	_cuts[n] = [skin, lid]
	return _cuts[n]
## Round bar from a to b with radius r. `old1`: rust at the far end; `caps`: close the ends
func rod(a: Vector3, b: Vector3, r: float, c := STEEL, old := .25, kind := PAINT, caps := true, old1 := -1.0) -> void:
	var d := (b - a).normalized()
	var long := a.distance_to(b)
	if long < .001: return
	if _wait(&"rod", [a, b, r, c, old, kind, caps, old1]):
		_k = (_k + 7) % 29
		return
	_k = (_k + 7) % 29
	if notes != null:
		var fat := (Vector3.ONE - (d * d)).maxf(0.0)
		fat = Vector3(sqrt(fat.x), sqrt(fat.y), sqrt(fat.z)) * r
		_note("rod", AABB(a.min(b) - fat, (b - a).abs() + fat * 2.0))
	var x: Vector3 = across(d)[0]
	var y: Vector3 = across(d)[1]
	var n := _wide(r)
	var l0 := _tone(c, old)
	var l1 := _tone(c, old1 if old1 >= 0.0 else old)
	var h := n * .5
	var u1 := long / s
	var shape := _round(n)
	for e: Array in shape[0]:
		var p: Vector3 = (x * e[0].x + y * e[0].y) * s
		var w: Vector3 = (x * e[1].x + y * e[1].y) * s
		var v0: float = e[3]
		var uv := [Vector2(_k * 37, v0), Vector2(_k * 37 + u1, v0), Vector2(_k * 37 + u1, v0 + .99), Vector2(_k * 37, v0 + .99)]
		if absf(d.y) > .7: uv = uv.map(func(o: Vector2) -> Vector2: return Vector2(o.y, o.x * signf(d.y) + 1024.0))
		_quad([a + p, b + p, b + w, a + w], x * e[2].x + y * e[2].y, [l0, l1, l1, l0], uv, Vector2(900 + 1024.0 * kind, 900))
	if not caps: return
	for e: int in 2:
		var o := b if e else a
		var l := l1 if e else l0
		for c4: Array in shape[1]:
			_quad(c4.map(func(q: Vector2) -> Vector3: return o + (x * (q.x - h) + y * (q.y - h)) * s), d * (1.0 if e else -1.0), [l, l, l, l], c4.map(func(q: Vector2) -> Vector2: return q + Vector2(_k * 37, 32)), Vector2(900 + 1024.0 * kind, 900))

## Any shape, voxel by voxel. inside(p) and normal(p) in metres; a normal of Vector3.ZERO leaves flat faces. `only`: outside that box nothing is asked, which makes thin shapes cheap
func blob(lo: Vector3, hi: Vector3, inside: Callable, normal: Callable, c := STEEL, old := .25, kind := PAINT, only := AABB()) -> void:
	if shelf and not _busy and not _raw:
		_shaped()
		_wait(&"blob", [lo, hi, inside, normal, c, old, kind, only], [lo, hi, probe(lo, hi, inside), probe(lo, hi, normal), c, old, kind, only])
		_k = (_k + 7) % 29
		return
	_k = (_k + 7) % 29
	if notes != null: _note("blob", AABB(lo, hi - lo))
	var n := Vector3i(((hi - lo) / s).round())
	var i0 := Vector3i.ZERO
	var i1 := n
	if only.has_volume():
		i0 = Vector3i(((only.position - lo) / s).floor()).clamp(Vector3i.ZERO, n)
		i1 = Vector3i(((only.end - lo) / s).ceil()).clamp(Vector3i.ZERO, n)
	var has := PackedByteArray()
	has.resize(n.x * n.y * n.z)
	for x in range(i0.x, i1.x): for y in range(i0.y, i1.y): for z in range(i0.z, i1.z):
		if inside.call(lo + (Vector3(x, y, z) + Vector3.ONE * .5) * s): has[(x * n.y + y) * n.z + z] = 1
	var l := _tone(c, old)
	var sheet := _sheet()
	var dim := Vector2(900 + 1024.0 * kind, 900)
	var step := Vector3i(n.y * n.z, n.z, 1)
	for ax in 3:
		var u := (ax + 1) % 3
		var v := (ax + 2) % 3
		if u == 1:
			u = v
			v = 1
		var A := Vector3.ZERO
		var B := Vector3.ZERO
		A[u] = s
		B[v] = s
		var wide: int = i1[u] - i0[u]
		var tall: int = i1[v] - i0[v]
		for e: int in [-1, 1]:
			var m := Vector3.ZERO
			m[ax] = e
			var order: Array = [0, 2, 1, 0, 3, 2] if A.cross(B).dot(m) > 0.0 else [0, 1, 2, 0, 2, 3]
			for k in range(i0[ax], i1[ax]):
				var lit := {}
				var o := Vector3i.ZERO
				o[ax] = k
				var edge: bool = k + e < 0 or k + e >= n[ax]
				for j in tall: for i in wide:
					o[u] = i0[u] + i
					o[v] = i0[v] + j
					var id := o.x * step.x + o.y * step.y + o.z
					if not has[id] or not edge and has[id + e * step[ax]]: continue
					var p := lo + Vector3(o) * s
					if e > 0: p[ax] += s
					var r: Vector3 = normal.call(p + (A + B) * .5)
					lit[j * wide + i] = (r * .8 + m * .2).normalized() if r.dot(m) > 0.0 else m
				for id: int in lit.keys():
					if not lit.has(id): continue
					var r: Vector3 = lit[id]
					var i := id % wide
					var j := id / wide
					var w := 1
					while i + w < wide and lit.has(id + w) and lit[id + w] == r: w += 1
					var h := 1
					while j + h < tall:
						var whole := true
						for q in w: if not lit.has(id + h * wide + q) or lit[id + h * wide + q] != r:
							whole = false
							break
						if not whole: break
						h += 1
					for y in h: for q in w: lit.erase(id + y * wide + q)
					o[u] = i0[u] + i
					o[v] = i0[v] + j
					var p := lo + Vector3(o) * s
					if e > 0: p[ax] += s
					var f := Vector2(o[u] + _k * 37, o[v] + 64 * ax)
					var quad := [at * p, at * (p + A * w), at * (p + A * w + B * h), at * (p + B * h)]
					var uv := [f, f + Vector2(w, 0), f + Vector2(w, h), f + Vector2(0, h)]
					var turned := (at.basis * r).normalized()
					for q: int in order:
						sheet[0].append(quad[q])
						sheet[1].append(turned)
						sheet[2].append(l)
						sheet[3].append(uv[q])
						sheet[4].append(dim)

## Something made in the workshop (carve.gd), inside this piece
func carved(c: RefCounted, mark: int) -> void:
	if shelf: _shaped()
	if not _wait(&"carved", [c, mark], [mark]): c.pour(self)

static func eats(d1: Vector3, d2: Vector3, R: float) -> float: return R * tan(d1.angle_to(d2) * .5)
## Round elbow at corner p, from direction d1 to d2, with turning radius R
func bend(p: Vector3, d1: Vector3, d2: Vector3, R: float, r: float, c := STEEL, old := .25, kind := PAINT) -> void:
	var turn := d1.angle_to(d2)
	if turn < .02: return
	if _wait(&"bend", [p, d1, d2, R, r, c, old, kind]):
		_k = (_k + 7) % 29
		return
	var y := (d2 - d1 * d1.dot(d2)).normalized()
	var keep := at
	at = keep * Transform3D(Basis(d1, y, d1.cross(y)), p - d1 * eats(d1, d2, R))
	var h := _wide(r) * s * .5
	var far := R + h
	var hi := Vector3(ceilf(far * (sin(turn) if turn < PI / 2 else 1.0) / s + .5) * s, ceilf((far - (R - h) * cos(turn)) / s + .5) * s - h, h)
	blob(Vector3(0, -h, -h), hi, func(q: Vector3) -> bool:
		var a := atan2(q.x, R - q.y)
		return a >= -.001 and a <= turn + s * .3 / R and Vector2(Vector2(q.x, q.y - R).length() - R, q.z).length() <= h + s * .02,
		func(q: Vector3) -> Vector3:
			var v := Vector2(q.x, q.y - R)
			var out := v.normalized() * (v.length() - R)
			return Vector3(out.x, out.y, q.z).normalized(), c, old, kind)
	at = keep

## Bar through several points, with elbows
func wire(path: Array, R: float, r: float, c := STEEL, old := .25, kind := PAINT, caps := true) -> void:
	for q: Array in legs(path, R): rod(q[0], q[1], r, c, old, kind, caps)
	for i in range(1, path.size() - 1): bend(path[i], (path[i] - path[i - 1]).normalized(), (path[i + 1] - path[i]).normalized(), R, r, c, old, kind)
## The straight stretches of a path, without what the elbows take
static func legs(path: Array, R: float) -> Array:
	var out := []
	for i in path.size() - 1:
		var d: Vector3 = (path[i + 1] - path[i]).normalized()
		var a: Vector3 = path[i]
		var b: Vector3 = path[i + 1]
		if i > 0: a += d * eats((path[i] - path[i - 1]).normalized(), d, R)
		if i < path.size() - 2: b -= d * eats(d, (path[i + 2] - path[i + 1]).normalized(), R)
		out.append([a, b])
	return out

## Perforated sheet with real holes. u and v are its two sides
func sheet(a: Vector3, u: Vector3, v: Vector3, c := STEEL, old := .25, both := true, hole := 0.0) -> void:
	var was := mat
	mat = "holes"
	var n := u.cross(v).normalized()
	var l := _tone(c, old)
	var dim := Vector2(u.length(), v.length()) / (hole if hole > 0.0 else s)
	for m: Vector3 in ([n, -n] if both else [n]): _quad([a + m * .001, a + u + m * .001, a + u + v + m * .001, a + v + m * .001], m, [l, l, l, l], [Vector2.ZERO, Vector2(dim.x, 0), dim, Vector2(0, dim.y)], dim)
	mat = was

## A drawing with height on a flat face, in two triangles: what is small and lies on a surface (bolt heads, ribs, plates,
## slots) reads the same from where the game is played, and a modelled bolt head costs 44. `a` is its lower left corner, u and v
## where its width and its height go; each character of `rows` is a voxel, the first row on top: "." nothing, "1" to "9" how
## many levels it rises. It lies `lift` over the face it is on. See dot() for round ones.
##     f.relief(Vector3(0, .2, .1), Vector3.RIGHT, Vector3.UP, ["111", "121", "111"], Forge.IRON, .4, Forge.BARE)
func relief(a: Vector3, u: Vector3, v: Vector3, rows: Array, c := STEEL, old := .25, kind := PAINT, lift := .002) -> void:
	if rows.is_empty() or (rows[0] as String).is_empty(): return
	_k = (_k + 7) % 29
	if notes != null: _note("relief", AABB(a, Vector3.ZERO).expand(a + u.normalized() * (rows[0] as String).length() * s + v.normalized() * rows.size() * s))
	var was := mat
	mat = "relief:" + "/".join(rows)
	var n := u.cross(v).normalized()
	var dim := Vector2((rows[0] as String).length(), rows.size())
	var U := u.normalized() * dim.x * s
	var V := v.normalized() * dim.y * s
	var l := _tone(c, old)
	var k := _k % 29
	var o := Vector2(k * 37, k * 11)
	_quad([a + n * lift, a + U + n * lift, a + U + V + n * lift, a + V + n * lift], n, [l, l, l, l], [o, o + Vector2(dim.x, 0), o + dim, o + Vector2(0, dim.y)], Vector2(dim.x + 1024.0 * kind, dim.y + 1024.0 * k))
	mat = was
## Rows for relief(): a round dot `n` voxels wide, its middle one level higher if it has room. A bolt head, a rivet, a knob
static func dot(n: int, level := 1) -> Array:
	var rows := []
	var h := n * .5
	for y in n:
		var row := ""
		for x in n:
			var r := Vector2(x + .5 - h, y + .5 - h).length()
			row += "." if r > h * 1.02 and n > 2 else str(level + 1) if n >= 4 and r < h - 1.2 else str(level)
		rows.append(row)
	return rows

## Triangles so far
func tris() -> int:
	var n := 0
	for k: String in _by: n += _by[k][0].size() / 3
	return n
static var _mats := {}
static func material(k: String) -> ShaderMaterial:
	if not _mats.has(k):
		_mats[k] = ShaderMaterial.new()
		if k.begins_with("relief:"):      # its rows are its name: the shelf brings it back with nothing else
			var rows := k.trim_prefix("relief:").split("/")
			var im := Image.create_empty(rows[0].length(), rows.size(), false, Image.FORMAT_R8)
			for y in rows.size(): for x in mini(rows[y].length(), rows[0].length()): im.set_pixel(x, rows.size() - 1 - y, Color(rows[y][x].to_int() / 255.0, 0, 0))
			_mats[k].shader = load("res://voxel_forge/relief.gdshader")
			_mats[k].set_shader_parameter("heights", ImageTexture.create_from_image(im))
		else: _mats[k].shader = load("res://voxel_forge/%s.gdshader" % k)
	return _mats[k]
## The finished mesh
func mesh() -> ArrayMesh:
	if shelf == null or _raw: return _mesh()
	var key := Vector2i(_sum, _count)
	var had := shelf.take(key)
	if had:
		for i in had[1].size(): had[0].surface_set_material(i, material(had[1][i]))
		return had[0]
	_play()
	var m := _mesh()
	_busy = true
	shelf.keep(key, m, _by.keys(), _from.keys())
	_busy = false
	return m
func _mesh() -> ArrayMesh:
	_play()
	_busy = true
	var m := ArrayMesh.new()
	for k: String in _by:
		var ar := []
		ar.resize(Mesh.ARRAY_MAX)
		for q: Array in [[Mesh.ARRAY_VERTEX, 0], [Mesh.ARRAY_NORMAL, 1], [Mesh.ARRAY_COLOR, 2], [Mesh.ARRAY_TEX_UV, 3], [Mesh.ARRAY_TEX_UV2, 4]]: ar[q[0]] = _by[k][q[1]]
		if _by[k].size() > 5: ar[Mesh.ARRAY_TANGENT] = _by[k][5]
		m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, ar)
		m.surface_set_material(m.get_surface_count() - 1, material(k))
	_busy = false
	return m
## Adds the finished mesh to a node
func put(to: Node3D) -> MeshInstance3D:
	var o := MeshInstance3D.new()
	o.mesh = mesh()
	to.add_child(o)
	return o
