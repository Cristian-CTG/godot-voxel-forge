extends RefCounted
## The workshop: carves an object voxel by voxel from its true shape. Every part says how far a point is from its skin (negative = inside).
## The last part added wins, so parts never leave overlapping faces. Edges are worn lighter and `use` polishes what hands touch.
##     var c := Carve.new(.005)
##     c.add(lo, hi, func(p: Vector3) -> float: return Carve.limb(p, [a, b], [.02, .015]), {"c": Color.BROWN, "grain": true})
## Then either c.into(forge), or several at once through bake.gd (far fewer triangles).
const F := preload("res://voxel_forge/forge.gd")
var s := .005
var _parts := []
var _cells := {}
var _todo := []
var _sum := 0
func _now() -> void:
	for q: Array in _todo: _fill(q[0], q[1], q[2])
	_todo = []
func _init(size := .005) -> void: s = size

## Stick through points `pts` whose radius changes along the way (`r`, one per point)
static func limb(p: Vector3, pts: Array, r: Array) -> float:
	var best := 9.0
	for i in pts.size() - 1:
		var a: Vector3 = pts[i]
		var ab: Vector3 = pts[i + 1] - a
		var t := clampf((p - a).dot(ab) / ab.length_squared(), 0.0, 1.0)
		best = minf(best, p.distance_to(a + ab * t) - lerpf(r[i], r[i + 1], t))
	return best
## Column whose section changes with height: ys and half widths rx, rz, all the same length. `square`: 2 is round, 8 almost a box
static func tube(p: Vector3, c: Vector2, ys: Array, rx: Array, rz: Array, square := 2.0) -> float:
	var y := clampf(p.y, ys[0], ys[-1])
	var i := 0
	while i < ys.size() - 2 and y > ys[i + 1]: i += 1
	var t := inverse_lerp(float(ys[i]), float(ys[i + 1]), y)
	var a: float = lerpf(rx[i], rx[i + 1], t)
	var b: float = lerpf(rz[i], rz[i + 1], t)
	var r := pow(pow(absf(p.x - c.x) / a, square) + pow(absf(p.z - c.y) / b, square), 1.0 / square)
	return maxf((r - 1.0) * minf(a, b), maxf(ys[0] - p.y, p.y - ys[-1]))
## Box with rounded edges: centre, half size, rounding
static func slab(p: Vector3, c: Vector3, half: Vector3, r := .0) -> float:
	var q := (p - c).abs() - half + Vector3.ONE * r
	return q.max(Vector3.ZERO).length() + minf(maxf(q.x, maxf(q.y, q.z)), 0.0) - r
## Bar with flat ends
static func rod(p: Vector3, a: Vector3, b: Vector3, r: float) -> float:
	var d := (b - a).normalized()
	var t := (p - a).dot(d)
	return maxf((p - a - d * t).length() - r, maxf(-t, t - a.distance_to(b)))
## Width at height y, from an ordered list of (y, width)
static func prof(y: float, pts: Array) -> float:
	if y <= pts[0].x: return pts[0].y
	for i in range(1, pts.size()): if y <= pts[i].x: return remap(y, pts[i - 1].x, pts[i].x, pts[i - 1].y, pts[i].y)
	return pts[-1].y

## d(p) gives the distance from p to the skin, in metres: negative is inside. lo and hi are the box where it is asked.
## look: c colour; old rust; kind (see Forge); grain wood along y; use(p) 0..1, how polished by work; chips 0..1, paint lost at the edges; edge, how much lighter they are
func add(lo: Vector3, hi: Vector3, d: Callable, look: Dictionary) -> void:
	_parts.append([d, look])
	_sum = hash([_sum, s, lo, hi, F.probe(lo, hi, d), look.keys(), look.values().filter(func(v: Variant) -> bool: return not v is Callable)]) if F.shelf else 0
	_todo.append([lo, hi, _parts.size() - 1])
	if F.shelf == null: _now()
func _fill(lo: Vector3, hi: Vector3, part: int) -> void:
	var d: Callable = _parts[part][0]
	var a := Vector3i((lo / s).floor())
	var b := Vector3i((hi / s).ceil())
	for x in range(a.x, b.x): for y in range(a.y, b.y): for z in range(a.z, b.z):
		if d.call(Vector3(x + .5, y + .5, z + .5) * s) <= 0.0: _cells[Vector3i(x, y, z)] = part
## Removes a shape. d is a distance too, as in add: negative is inside. Not a bool
func cut(lo: Vector3, hi: Vector3, d: Callable) -> void:
	_sum = hash([_sum, lo, hi, F.probe(lo, hi, d)]) if F.shelf else 0
	_now()
	for c: Vector3i in _cells.keys():
		var p := (Vector3(c) + Vector3.ONE * .5) * s
		if p.x > lo.x and p.y > lo.y and p.z > lo.z and p.x < hi.x and p.y < hi.y and p.z < hi.z and d.call(p) <= 0.0: _cells.erase(c)
## Loose chunks left. A solid object must give 1
func islands() -> int:
	_now()
	var left := _cells.duplicate()
	var n := 0
	while not left.is_empty():
		n += 1
		var todo: Array = [left.keys()[0]]
		left.erase(todo[0])
		while not todo.is_empty():
			var c: Vector3i = todo.pop_back()
			for q: Vector3i in WAYS: if left.erase(c + q): todo.append(c + q)
	return n
const WAYS: Array[Vector3i] = [Vector3i(1, 0, 0), Vector3i(-1, 0, 0), Vector3i(0, 1, 0), Vector3i(0, -1, 0), Vector3i(0, 0, 1), Vector3i(0, 0, -1)]
static func _r(a: int, b: int, c: int) -> float: return (hash(Vector3i(a, b, c)) & 0xffff) / 65535.0
func into(f: F) -> void: f.carved(self, _sum)
func pour(f: F) -> void:
	_now()
	var sheet := f._sheet()
	var turn := f.at.basis
	for c: Vector3i in _cells:
		var sides: Array[Vector3i] = []
		var axes := Vector3i.ZERO
		for q in WAYS: if not _cells.has(c + q):
			sides.append(q)
			axes = axes.max(q.abs())
		if sides.is_empty(): continue
		var d: Callable = _parts[_cells[c]][0]
		var look: Dictionary = _parts[_cells[c]][1]
		var mid := (Vector3(c) + Vector3.ONE * .5) * s
		var kind: int = look.get("kind", F.BARE)
		var col: Color = look.c
		var old: float = look.get("old", .15)
		var luck := _r(c.x, c.y, c.z)
		var used := 0.0
		if look.has("use"): used = look.use.call(mid)
		if look.get("grain", false):
			var strand := _r(c.x, c.z, 7 + floori((c.y + 40 * _r(c.x, c.z, 3)) / 17.0))
			col = col.darkened(.30 * strand * strand).lightened(.05 * luck)
			col = col.darkened(.34 * used)
		elif used > .42 + luck * .22:
			kind = F.BARE
			col = Color(.44, .45, .45)
			old = .02
		elif axes.x + axes.y + axes.z > 1:
			col = col.lightened(.10)
			if kind == F.PAINT and luck > .74:
				kind = F.BARE
				col = Color(.30, .305, .30)
		var l := f._tone(col, old)
		for n in sides:
			var m := Vector3(n)
			var at := mid + m * s * .5
			var e := s * .6
			var here: float = d.call(at)
			var g := Vector3(d.call(at + Vector3(e, 0, 0)) - here, d.call(at + Vector3(0, e, 0)) - here, d.call(at + Vector3(0, 0, e)) - here).normalized()
			var lit := (g * .72 + m * .28).normalized() if g.dot(m) > .15 else m
			var ax := 0 if n.x else 1 if n.y else 2
			var u := Vector3(0, 0, 1) if ax == 0 else Vector3(1, 0, 0)
			var v := Vector3(0, 0, 1) if ax == 1 else Vector3(0, 1, 0)
			var p := at - (u + v) * s * .5
			var quad := [p, p + u * s, p + (u + v) * s, p + v * s]
			var uv := Vector2(c.z if ax == 0 else c.x, c.z if ax == 1 else c.y) + Vector2(300 + ax * 64, 300)
			var uvs := [uv, uv + Vector2(1, 0), uv + Vector2.ONE, uv + Vector2(0, 1)]
			var world := (turn * lit).normalized()
			for i: int in ([0, 2, 1, 0, 3, 2] if u.cross(v).dot(m) > 0.0 else [0, 1, 2, 0, 2, 3]):
				sheet[0].append(f.at * (quad[i] as Vector3))
				sheet[1].append(world)
				sheet[2].append(l)
				sheet[3].append(uvs[i])
				sheet[4].append(Vector2(900 + 1024 * kind, 900))

## Flat rectangles of the object for bake.gd: [corner, side u, side v, normal, width, height, drawing per voxel, corner cell, axis].
## Enclosed air is skipped, and a rectangle may run under covered voxels: a ring becomes a single face
func planes() -> Array:
	_now()
	var lo := Vector3i.ONE * 9999
	var hi := -lo
	for c: Vector3i in _cells:
		lo = lo.min(c)
		hi = hi.max(c)
	lo -= Vector3i.ONE
	hi += Vector3i.ONE
	var air := {lo: true}
	var todo: Array[Vector3i] = [lo]
	while not todo.is_empty():
		var c: Vector3i = todo.pop_back()
		for q in WAYS:
			var n := c + q
			if n.clamp(lo, hi) == n and not air.has(n) and not _cells.has(n):
				air[n] = true
				todo.append(n)
	var out := []
	for ax in 3:
		var u := 2 if ax == 0 else 0
		var v := 2 if ax == 1 else 1
		for e: int in [1, -1]:
			var m := Vector3i.ZERO
			m[ax] = e
			var by := {}
			for c: Vector3i in _cells: if air.has(c + m):
				if not by.has(c[ax]): by[c[ax]] = {}
				by[c[ax]][Vector2i(c[u], c[v])] = true
			for h: int in by:
				var see: Dictionary = by[h]
				var cell := func(q: Vector2i) -> Vector3i:
					var c := Vector3i.ZERO
					c[ax] = h
					c[u] = q.x
					c[v] = q.y
					return c
				var free := func(q: Vector2i) -> bool: return _cells.has(cell.call(q)) and not air.has((cell.call(q) as Vector3i) + m)
				var left := see.duplicate()
				var order := see.keys()
				order.sort()
				var next := 0
				while not left.is_empty():
					var best := Rect2i()
					var most := 0
					while not left.has(order[next]): next += 1
					for tall: bool in [false, true]:
						var r := _grow(order[next], tall, left, free)
						var n := 0
						for x in r.size.x: for y in r.size.y: n += int(left.has(r.position + Vector2i(x, y)))
						if n > most:
							most = n
							best = r
					var a := Vector2i.ONE * 9999
					var b := -a
					for x in best.size.x: for y in best.size.y:
						var q := best.position + Vector2i(x, y)
						if left.erase(q):
							a = a.min(q)
							b = b.max(q)
					var size := b - a + Vector2i.ONE
					var art := []
					for y in size.y: for x in size.x:
						var q := a + Vector2i(x, y)
						art.append(_paint(cell.call(q), m, u, v) if see.has(q) else [])
					var p := Vector3(cell.call(a)) * s
					if e > 0: p[ax] += s
					var U := Vector3.ZERO
					var V := Vector3.ZERO
					U[u] = size.x * s
					V[v] = size.y * s
					out.append([p, U, V, Vector3(m), size.x, size.y, art, a, ax])
	return out
static func _grow(from: Vector2i, tall: bool, left: Dictionary, free: Callable) -> Rect2i:
	var a := from
	var b := from
	for turn in 2:
		var ax := int((turn == 0) == tall)
		for e: int in [1, -1]:
			while true:
				var q := b if e > 0 else a
				q[ax] += e
				var ok := true
				for i in range(a[1 - ax], b[1 - ax] + 1):
					q[1 - ax] = i
					if not left.has(q) and not free.call(q):
						ok = false
						break
				if not ok: break
				if e > 0: b[ax] += 1
				else: a[ax] -= 1
	return Rect2i(a, b - a + Vector2i.ONE)
func _paint(c: Vector3i, n: Vector3i, u: int, v: int) -> Array:
	var axes := 0
	for ax in 3:
		var q := Vector3i.ZERO
		q[ax] = 1
		axes += int(not _cells.has(c + q) or not _cells.has(c - q))
	var d: Callable = _parts[_cells[c]][0]
	var look: Dictionary = _parts[_cells[c]][1]
	var mid := (Vector3(c) + Vector3.ONE * .5) * s
	var kind: int = look.get("kind", F.BARE)
	var col: Color = look.c
	var old: float = look.get("old", .15)
	var luck := _r(c.x, c.y, c.z)
	var used := 0.0
	if look.has("use"): used = look.use.call(mid)
	if look.get("grain", false):
		var strand := _r(c.x, c.z, 7 + floori((c.y + 40 * _r(c.x, c.z, 3)) / 13.0))
		col = col.darkened(.34 * strand * strand).lightened(.07 * luck)
		col = col.darkened(.30 * used)
		if axes > 1: col = col.lightened(.05)
	elif used > .42 + luck * .22:
		kind = F.BARE
		col = Color(.44, .45, .45)
		old = .02
	elif axes > 1:
		if kind == F.RUBBER: col = Color(col.r * 1.12, col.g * 1.12, col.b * 1.12)      # towards white it would outline dark cloth
		else: col = col.lightened(look.get("edge", .13))
		if kind == F.PAINT and luck > 1.0 - look.get("chips", .26):
			kind = F.BARE
			col = Color(.30, .305, .30)
	var shut := 0.0
	for x in range(-1, 2): for y in range(-1, 2):
		var q := c + n
		q[u] += x
		q[v] += y
		shut += float(_cells.has(q)) * (1.0 if x == 0 or y == 0 else .6)
	col = col.darkened(minf(shut * .13, .42))
	var m := Vector3(n)
	var at := mid + m * s * .5
	var e := s * .6
	var here: float = d.call(at)
	var g := Vector3(d.call(at + Vector3(e, 0, 0)) - here, d.call(at + Vector3(0, e, 0)) - here, d.call(at + Vector3(0, 0, e)) - here).normalized()
	var lit := (g * .72 + m * .28).normalized() if g.dot(m) > .15 else m
	return [col, kind, clampf(old, 0.0, 1.0), Vector2(lit[u], lit[v])]
