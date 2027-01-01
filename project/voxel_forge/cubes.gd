extends RefCounted
## Cubes in a grid, for parts that move: one mesh per part, with the edges of its steps marked for cubes.gdshader.
## Cell (x, y, z) is centred on x and z and stands on y: x = 0 is the middle of the body, y = 0 the ground. It faces +z and its left is +x.
##     var c := Cubes.new(.03)
##     c.box(Vector3i(-3, 0, -3), Vector3i(3, 5, 3), Color(...))
##     rig.add("Head", c.mesh(), "head")
const DIRS := [Vector3i(1, 0, 0), Vector3i(-1, 0, 0), Vector3i(0, 1, 0), Vector3i(0, -1, 0), Vector3i(0, 0, 1), Vector3i(0, 0, -1)]
var size: float
var grain := 1.0           # .5 in the half cubes that fine() makes, for faces and details
var move := Vector3.ZERO
var cells := {}      # Vector3i: Color. Alpha over 1 is light of its own
var kin := {}        # the whole limb, in the halves that split() gives: a cut is not an edge, and must not shine like one
## How each colour gets old, for worn.gdshader: {Color: [stains 0..7, difference of tone between cubes 0..3, rust or only dirt]}. It is drawn by the shader: it costs no triangles
var wear := {}
var drawn := {}      # side: {Vector3i: Color}, what is painted on one face only
func _init(s: float) -> void: size = s
func put(p: Vector3i, c: Color) -> void: cells[p] = c
## The same shape in cubes of half the size, to add detail with span()
func fine() -> RefCounted:
	var out: RefCounted = get_script().new(size * .5)
	out.grain = grain * .5
	out.wear = wear
	out.move = Vector3(.5, 0, .5)
	for p: Vector3i in cells: for i in 8: out.cells[Vector3i(p.x * 2 - 1 + (i & 1), p.y * 2 + ((i >> 1) & 1), p.z * 2 - 1 + (i >> 2))] = cells[p]
	return out
## Only after fine(): fills from corner to corner, measured in whole cubes (halves allowed). only: recolours what is there, adds nothing
func span(a: Vector3, b: Vector3, c: Color, only := false) -> void:
	var lo := Vector3i((a.min(b) * 2.0).round())
	var hi := Vector3i((a.max(b) * 2.0).round())
	for x in range(lo.x, hi.x): for y in range(lo.y, hi.y): for z in range(lo.z, hi.z): if not only or cells.has(Vector3i(x, y, z)): cells[Vector3i(x, y, z)] = c
## Takes the cells of the edges between both corners: a box becomes a body with small steps. way: 1 upper edges, -1 lower ones
func bevel(a: Vector3, b: Vector3, way := 1) -> void:
	var lo := Vector3i((a.min(b) * 2.0).round())
	var hi := Vector3i((a.max(b) * 2.0).round())
	var out := []
	for p: Vector3i in cells: if p.x >= lo.x and p.y >= lo.y and p.z >= lo.z and p.x < hi.x and p.y < hi.y and p.z < hi.z and not cells.has(p + Vector3i(0, way, 0)):
		for d: Vector3i in [Vector3i(1, 0, 0), Vector3i(-1, 0, 0), Vector3i(0, 0, 1), Vector3i(0, 0, -1)]: if not cells.has(p + d):
			out.append(p)
			break
	for p: Vector3i in out: cells.erase(p)
## Thickens by half a cube what is between both corners, following its shape: brows, lips, collars
func swell(a: Vector3, b: Vector3, c: Color) -> void:
	var lo := Vector3i((a.min(b) * 2.0).round())
	var hi := Vector3i((a.max(b) * 2.0).round())
	var more := []
	for p: Vector3i in cells: if p.x >= lo.x and p.y >= lo.y and p.z >= lo.z and p.x < hi.x and p.y < hi.y and p.z < hi.z:
		for d: Vector3i in [Vector3i(1, 0, 0), Vector3i(-1, 0, 0), Vector3i(0, 0, 1), Vector3i(0, 0, -1)]: if not cells.has(p + d): more.append_array([p + d, p])
	for p: Vector3i in more: cells[p] = c
func carve(a: Vector3, b: Vector3) -> void:
	var lo := Vector3i((a.min(b) * 2.0).round())
	var hi := Vector3i((a.max(b) * 2.0).round())
	for x in range(lo.x, hi.x): for y in range(lo.y, hi.y): for z in range(lo.z, hi.z): cells.erase(Vector3i(x, y, z))
## Brings the body that blueprint made from flat views. at: cell where its first corner goes (its x is already centred).
## lights: letters of the colours that shine. tint: over every colour, since those of the picture carry its light
func read(path: String, at := Vector3i.ZERO, lights := "", tint := Color.WHITE) -> void:
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
	var tones := {}
	for k: String in d.colours:
		var c := Color(d.colours[k])
		tones[k] = Color(c.r, c.g, c.b, 2.0) if k in lights else c * tint
	var from := at - Vector3i(int(d.size[0]) / 2, 0, 0)
	for y in d.floors.size():
		var rows: PackedStringArray = (d.floors[y] as String).split("/")
		for z in rows.size(): for x in rows[z].length(): if rows[z][x] != ".":
			var c: Color = tones[rows[z][x]]
			cells[from + Vector3i(x, y, z)] = Color(c.r, c.g, c.b) if c.a > 1.0 else c
	var ways := {"front": Vector3i(0, 0, 1), "back": Vector3i(0, 0, -1), "left": Vector3i(1, 0, 0), "right": Vector3i(-1, 0, 0), "top": Vector3i(0, 1, 0)}
	for side: String in d.paint:
		var on: Dictionary = drawn.get_or_add(ways[side], {})
		for k: String in d.paint[side]: for p: Array in d.paint[side][k]: on[from + Vector3i(int(p[0]), int(p[1]), int(p[2]))] = tones[k]
## The cells that keep says, as another part
func part(keep: Callable) -> RefCounted:
	var out: RefCounted = get_script().new(size)
	out.grain = grain
	out.move = move
	out.wear = wear
	out.drawn = drawn
	for p: Vector3i in cells: if keep.call(p): out.cells[p] = cells[p]
	return out
## Both corners included
func box(a: Vector3i, b: Vector3i, c: Color) -> void:
	for x in range(mini(a.x, b.x), maxi(a.x, b.x) + 1): for y in range(mini(a.y, b.y), maxi(a.y, b.y) + 1): for z in range(mini(a.z, b.z), maxi(a.z, b.z) + 1): cells[Vector3i(x, y, z)] = c
## A bar through points, each with its half thickness: [[Vector3, .5], ...]. For horns, necks, tails and limbs
func bar(line: Array, c: Color, flat := Vector3.ONE) -> void:
	for i in line.size() - 1:
		var a: Vector3 = line[i][0]
		var b: Vector3 = line[i + 1][0]
		var n := ceili(a.distance_to(b) * 2.0)
		for k in n + 1:
			var t := k / float(n)
			var p := a.lerp(b, t)
			var r := flat * lerpf(line[i][1], line[i + 1][1], t)
			box(Vector3i((p - r).round()), Vector3i((p + r).round()), c)
## Drawing on what is seen from one side. rows: from top to bottom, "*" paints. at: corner above and to the left, in the two axes of that side,
## as seen from outside. From above, the top of the drawing is towards the head
func paint(from: Vector3i, at: Vector2i, rows: Array, c: Color, deep := 60) -> void:
	for j in rows.size(): for i in (rows[j] as String).length():
		if rows[j][i] != "*": continue
		var u := at.x + i
		var v := at.y - j
		var p := Vector3i(u, v, 0)
		if from.z < 0: p = Vector3i(-u, v, 0)
		elif from.x > 0: p = Vector3i(0, v, -u)
		elif from.x < 0: p = Vector3i(0, v, u)
		elif from.y != 0: p = Vector3i(u, 0, v)
		for k in range(deep, -deep, -1): if cells.has(p + from * k):
			drawn.get_or_add(from, {})[p + from * k] = c
			break
func erase(keep: Callable) -> void: for p: Vector3i in cells.keys(): if not keep.call(p): cells.erase(p)
## Opens room for a part that moves, one cube wider than it: a leg or a neck that turns inside a shell
func socket(part: RefCounted, room := 1, only := Callable()) -> void:
	for p: Vector3i in part.cells: for x in range(-room, room + 1): for y in range(-room, room + 1): for z in range(-room, room + 1):
		var q := p + Vector3i(x, y, z)
		if cells.has(q) and (not only.is_valid() or only.call(q)): cells.erase(q)
## Splits a limb in two at a joint. Each half keeps, inside the other, a ball that fills the hole when it bends and that nobody sees at rest.
## mine: which cells are of the first half. Returns [first, second]
## hinge: for a knee or an elbow, the axis it turns around (0 is x). Then it is an axle from side to side in steps of `step` cells, and not a ball: it closes as well
## with a fifth of the triangles. Leave it out where it turns every way
func split(mine: Callable, joint: Vector3, r: float, hinge := -1, step := 4) -> Array:
	var out := [get_script().new(size), get_script().new(size)]
	var all := kin.merged(cells)
	for o: RefCounted in out:
		o.drawn = drawn
		o.wear = wear
		o.kin = all
		o.grain = grain
		o.move = move
	for p: Vector3i in cells:
		var i := 0 if mine.call(p) else 1
		out[i].cells[p] = cells[p]
		var far := Vector3(p) - joint
		if hinge >= 0:
			far = ((far / step).floor() + Vector3(.5, .5, .5)) * step
			far[hinge] = 0.0
		if far.length() <= r and DIRS.all(func(d: Vector3i) -> bool: return cells.has(p + d)): out[1 - i].cells[p] = cells[p]
	return out
var _ink := {}
static var made: Variant = null      # the studio puts a list here to know from which cubes each mesh comes (simplify)
func mesh() -> ArrayMesh:
	var out := _mesh()
	if made is Array: made.append([self, out])
	return out
func _mesh() -> ArrayMesh:
	var t := SurfaceTool.new()
	t.begin(Mesh.PRIMITIVE_TRIANGLES)
	for n: Vector3i in DIRS:
		_ink = drawn.get(n, {})
		var u := Vector3i(0, 0, 1) if n.x else Vector3i(1, 0, 0)
		var v := Vector3i(0, 1, 0) if not n.y else Vector3i(0, 0, 1)
		var done := {}
		var rows := {}      # Vector3i of its first cell: [length, colour, edges]
		for p: Vector3i in cells:
			if cells.has(p + n) or done.has(p): continue
			var c: Color = _ink.get(p, cells[p])
			var up := _step(p, v, n)
			var down := _step(p, -v, n)
			_walls = Vector2i(_wall(p, -v, n), _wall(p, v, n))
			var a := p      # the longest row of equal faces
			while _same(a, -u, n, v, c, up, down): a -= u
			var b := p
			while _same(b, u, n, v, c, up, down): b += u
			var long := 0
			var q := a
			while true:
				done[q] = true
				long += 1
				if q == b: break
				q += u
			var edges := (1 if _step(a, -u, n) else 0) + (2 if _step(b, u, n) else 0) + (4 if down else 0) + (8 if up else 0) + (16 if c.a > 1.0 else 0)
			rows[a] = [long, c, edges, Vector2i(_wall(a, -u, n) + 2 * _wall(b, u, n), _walls.x + 2 * _walls.y)]
		for a: Vector3i in rows.keys():      # and equal rows, one over the other
			if not rows.has(a) or (rows.has(a - v) and _over(rows[a - v], rows[a])): continue
			var q: Array = rows[a]
			var last: Array = q
			var high := 1
			while rows.has(a + v * high) and _over(last, rows[a + v * high]):
				last = rows[a + v * high]
				rows.erase(a + v * high)
				high += 1
			_face(t, a, n, u, v, q[0], high, Color(q[1].r, q[1].g, q[1].b).srgb_to_linear(), (q[2] & 23) | (last[2] & 8), _old(q[1]), Vector2i(q[3].x, (q[3].y & 1) | (last[3].y & 2)))
	return t.commit()
## A corner: another cube rises from that side of the face. With `wear`, the shader darkens it
var _walls := Vector2i.ZERO
func _wall(p: Vector3i, d: Vector3i, n: Vector3i) -> int: return int(not wear.is_empty() and cells.has(p + d + n))
## Colour of one face with its wear and the shade of its corners, as worn.gdshader draws it: simplify puts it in its drawing
const DIRT := Color(.23, .165, .14)
const RUST := Color(.55, .30, .15)
func seen(p: Vector3i, n: Vector3i) -> Color:
	var flat: Color = (drawn.get(n, {}) as Dictionary).get(p, cells[p])
	if wear.is_empty() or flat.a > 1.0: return flat
	var c := flat.srgb_to_linear()
	var w: Array = wear.get(flat, [0, 0, false])
	var cube := (Vector3(p) * grain).floor()
	var small := Vector3(p) if grain < 1.0 else Vector3(p) * 2.0
	c *= 1.0 + (_hash(cube + Vector3.ONE * 3.7) * .7 + _hash(small + Vector3.ONE * 9.1) * .3 - .5) * .62 * w[1] / 3.0
	var stains: float = w[0] / 7.0
	if stains > 0.0:
		var limit := lerpf(.86, .42, stains)
		var big := _noise(cube / 3.4 + Vector3.ONE * 11.0) * .84 + _hash(cube + Vector3.ONE * 5.3) * .10 + _hash(small + Vector3.ONE * 5.3) * .06
		var other := _noise(cube / 3.4 * 1.15 + Vector3.ONE * 47.0) * .84 + _hash(cube + Vector3.ONE * 1.9) * .10 + _hash(small + Vector3.ONE * 1.9) * .06
		c = c.lerp(RUST.srgb_to_linear() * (.8 + .4 * _hash(cube)), smoothstep(limit - .015, limit + .015, other + (.07 if w[2] else -.05)) * .78)
		var speck := float(_hash(small + Vector3.ONE * 21.0) >= 1.0 - .07 * stains)
		c = c.lerp(DIRT.srgb_to_linear() * (.8 + .4 * _hash(cube + Vector3.ONE * 2.0)), maxf(speck, smoothstep(limit - .015, limit + .015, big)) * .82)
	var light := 1.0
	for d: Vector3i in DIRS: if d != n and d != -n and cells.has(p + d + n): light *= 1.0 - exp(-.75 * grain)
	c *= 1.0 - .5 * (1.0 - light)
	c = c.linear_to_srgb()
	return Color(c.r, c.g, c.b, flat.a)
static func _hash(q: Vector3) -> float:
	q *= .1031
	q -= q.floor()
	q += Vector3.ONE * (q.dot(Vector3(q.z, q.y, q.x)) + 31.32 * (q.x + q.y + q.z))
	return fposmod((q.x + q.y) * q.z, 1.0)
static func _noise(q: Vector3) -> float:
	var i := q.floor()
	var f := q - i
	f = f * f * (Vector3.ONE * 3.0 - 2.0 * f)
	var h := range(8).map(func(k: int) -> float: return _hash(i + Vector3(k & 1, (k >> 1) & 1, k >> 2)))
	return lerpf(lerpf(lerpf(h[0], h[1], f.x), lerpf(h[2], h[3], f.x), f.y), lerpf(lerpf(h[4], h[5], f.x), lerpf(h[6], h[7], f.x), f.y), f.z)
func _old(c: Color) -> int:
	var w: Array = wear.get(c, [])
	return clampi(w[0], 0, 7) + clampi(w[1], 0, 3) * 8 + (32 if w[2] else 0) if w else 0
static func _over(low: Array, up: Array) -> bool: return low[0] == up[0] and low[1] == up[1] and not (low[2] & 8) and not (up[2] & 4) and (low[2] & 19) == (up[2] & 19) and low[3].x == up[3].x
func _step(p: Vector3i, d: Vector3i, n: Vector3i) -> bool:
	if cells.has(p + d + n): return true
	if cells.has(p + d): return kin.has(p + d + n) and not kin.has(p + n)
	return not kin.has(p + d) or kin.has(p + d + n) or kin.has(p + n)
func _same(p: Vector3i, d: Vector3i, n: Vector3i, v: Vector3i, c: Color, up: bool, down: bool) -> bool:
	# seen from both: at a cut, one cell may end where the other goes on, and a row that joins only one way is drawn twice
	return cells.has(p + d) and not _step(p, d, n) and not _step(p + d, -d, n) and _ink.get(p + d, cells[p + d]) == c and _step(p + d, v, n) == up and _step(p + d, -v, n) == down and (wear.is_empty() or _walls == Vector2i(_wall(p + d, -v, n), _wall(p + d, v, n)))
func _face(t: SurfaceTool, a: Vector3i, n: Vector3i, u: Vector3i, v: Vector3i, long: int, high: int, c: Color, edges: int, old := 0, walls := Vector2i.ZERO) -> void:
	var o := Vector3(a) + move + Vector3(0, .5, 0) + (Vector3(n) - Vector3(u) - Vector3(v)) * .5
	var l := Vector3(u) * long
	var h := Vector3(v) * high
	var w := [o, o + l, o + l + h, o + h]
	var uv := [Vector2(0, 0), Vector2(long, 0), Vector2(long, high), Vector2(0, high)]
	c.a = edges / 31.0
	# whole numbers for the shader: size and side of the face, and where it is with the body at rest
	var pack := Vector2(long + high * 128 + DIRS.find(n) * 16384 + (131072 if grain < 1.0 else 0) + old * 262144, (a.x + 128) + (a.y + 64) * 256 + (a.z + 128) * 65536)
	for i: int in [0, 2, 1, 0, 3, 2] if Vector3(u).cross(Vector3(v)).dot(Vector3(n)) > 0 else [0, 1, 2, 0, 2, 3]:
		t.set_normal(Vector3(n))
		t.set_color(c)
		t.set_uv(uv[i] + Vector2(walls) * 256.0)
		t.set_uv2(pack)
		t.add_vertex(w[i] * size)
