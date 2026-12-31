extends RefCounted
## One cube size for everything, 2.5 cm. Half for details, a quarter only for hand tools: that is what makes it one style.
## Example library: the workshop of the demo. Every piece is a function with real measures, in metres, and one or more states.
## Wall pieces have the wall at z = 0 and look to +z. The rest stand on y = 0.
## A new piece: its function, its row in LIST and its case in make(). Then show it in the studio, and look at the picture.
const Forge := preload("res://voxel_forge/forge.gd")
const Carve := preload("res://voxel_forge/carve.gd")
const Bake := preload("res://voxel_forge/bake.gd")
const LIST := {      # tris: the most it may weigh. floor: it stands on the ground
	"generator": {"states": ["fine", "old"], "tris": 9000, "floor": true},
	"pipes": {"states": ["fine", "old"], "tris": 16000},
	"drum": {"states": ["blue", "old"], "tris": 4000, "floor": true},
	"bench": {"states": ["fine"], "tris": 5000, "floor": true},
	"board": {"states": ["fine"], "tris": 5000},
	"crate": {"states": ["fine"], "tris": 5000, "floor": true},
	"fan": {"states": ["fine"], "tris": 4000},
	"duct": {"states": ["old"], "tris": 2000},
	"tray": {"states": ["fine"], "tris": 9000},
	"pendant": {"states": ["on", "off"], "tris": 6000},
	"toolbox": {"states": ["fine"], "tris": 1500, "floor": true},
	"hammer": {"states": ["fine"], "tris": 1500},
	"wrench": {"states": ["fine"], "tris": 1500},
	"oilcan": {"states": ["fine"], "tris": 2000},
	"vise": {"states": ["fine"], "tris": 3000}}
const WOOD := Color(.46, .29, .15)
const GREEN := Color(.13, .34, .20)

static func make(k: String, state: String) -> Node3D:
	var n := Node3D.new()
	n.name = k
	var old := .52 if state == "old" else .20
	match k:
		"generator": generator(n, old)
		"pipes": pipes(n, old)
		"drum": drum(n, Color(.10, .20, .34) if state == "blue" else Color(.36, .15, .09), .22 if state == "blue" else .58)
		"bench": bench(n)
		"board": board(n)
		"crate": crate(n)
		"fan": fan(n)
		"duct": duct(n, old)
		"tray": tray(n)
		"pendant": pendant(n, state == "on")
		"toolbox": toolbox(n)
		_: tool(n, k)
	return n
## A baked hand tool: all of them share one texture
static func tool(n: Node3D, k: String, at := Transform3D()) -> void:
	var o := MeshInstance3D.new()
	o.mesh = tools()[k]
	o.transform = at
	n.add_child(o)
static var _tools := {}
static func tools() -> Dictionary:
	if _tools.is_empty(): _tools = Bake.cached("tools", ["res://demo/pieces.gd"], func() -> Dictionary: return {"hammer": hammer(), "wrench": wrench(), "oilcan": oilcan(), "vise": vise()})
	return _tools
static func bolt(f: Forge, p: Vector3, d: Vector3, r := .014) -> void:
	var was := f.s
	f.s = .0125
	f.rod(p - d * .01, p + d * .014, r, Forge.IRON, .45, Forge.BARE)
	f.s = was

## Diesel generator on a skid: 2 m long, 0.9 m deep
static func generator(n: Node3D, old: float) -> void:
	var f := Forge.new()
	for z: float in [-.40, .40]:      # skid of I beams
		f.box(Vector3(-1.12, .0, z - .07), Vector3(1.12, .026, z + .07), Forge.STEEL, old + .1)
		f.box(Vector3(-1.10, .03, z - .013), Vector3(1.10, .14, z + .013), Forge.STEEL, old + .15)
		f.box(Vector3(-1.12, .144, z - .07), Vector3(1.12, .17, z + .07), Forge.STEEL, old + .1)
		for x: float in [-1.06, -.55, 0.0, .55, 1.06]: f.box(Vector3(x - .012, .034, z - .055), Vector3(x + .012, .136, z + .055), Forge.STEEL, old + .2)
	for x: float in [-.95, 0.0, .95]: f.box(Vector3(x - .06, .05, -.33), Vector3(x + .06, .13, .33), Forge.IRON, old + .2)
	f.box(Vector3(-1.0, .175, -.43), Vector3(1.0, .25, .43), Forge.BLACK, .25)
	f.box(Vector3(-.98, .252, -.42), Vector3(.30, 1.16, .42), GREEN, old)      # engine side
	f.box(Vector3(.31, .252, -.42), Vector3(.98, 1.16, .42), GREEN, old + .04)      # control side
	f.box(Vector3(-1.02, 1.164, -.46), Vector3(.292, 1.21, .46), GREEN, old + .08)      # lids
	f.box(Vector3(.318, 1.164, -.46), Vector3(1.02, 1.21, .46), GREEN, old + .05)
	f.box(Vector3(-.90, 1.213, -.36), Vector3(.20, 1.235, .36), GREEN, old)
	for x: float in [-.80, .10]:      # lifting eyes
		for z: float in [-.30, .30]: f.box(Vector3(x - .012, 1.236, z - .035), Vector3(x + .012, 1.29, z + .035), Forge.IRON, .4)
	# radiator grille on the end
	for z: float in [-.36, .36]: f.box(Vector3(-1.02, .32, z - .03), Vector3(-.982, 1.08, z + .03), Forge.STEEL, old * .6)
	for y: float in [.32, .70, 1.08]: f.box(Vector3(-1.018, y - .022, -.33), Vector3(-.983, y + .022, .33), Forge.STEEL, old * .6)
	f.box(Vector3(-1.013, .345, -.02), Vector3(-.984, 1.055, .02), Forge.STEEL, old * .6)
	f.box(Vector3(-.988, .335, -.335), Vector3(-.981, 1.065, .335), Color(.02, .022, .024), 0, Forge.RUBBER)
	for i in 15:
		var y := .366 + i * .046
		if absf(y - .70) < .03: continue
		f.at = Transform3D(Basis(Vector3.BACK, .55), Vector3(-1.0, y, 0))
		for z: float in [-.175, .175]: f.box(Vector3(-.016, -.004, z - .150), Vector3(.016, .004, z + .150), Forge.STEEL, old * .5)
	f.home()
	# door
	var z0 := .424
	for q: Array in [[-.86, .34, .16, .365], [-.86, 1.055, .16, 1.08], [-.86, .37, -.835, 1.05], [.135, .37, .16, 1.05]]: f.box(Vector3(q[0], q[1], z0), Vector3(q[2], q[3], z0 + .018), GREEN, old + .12)
	for y: float in [.48, .94]: f.rod(Vector3(-.875, y - .05, z0 + .012), Vector3(-.875, y + .05, z0 + .012), .016, Forge.IRON, .5)
	for i in 6: f.box(Vector3(-.70, .80 + i * .036, z0 + .004), Vector3(-.34, .816 + i * .036, z0 + .024), GREEN if i % 2 else Forge.BLACK, old)
	for i in 6: f.box(Vector3(-.70, .784 + i * .036, z0), Vector3(-.34, .799 + i * .036, z0 + .006), Color(.02, .022, .022), 0, Forge.RUBBER)
	f.box(Vector3(.0, .66, z0), Vector3(.085, .80, z0 + .014), Forge.BLACK, .1)
	f.box(Vector3(.03, .69, z0 + .017), Vector3(.055, .77, z0 + .045), Forge.STEEL, .1, Forge.BARE)
	# control panel
	f.box(Vector3(.40, .66, z0), Vector3(.90, 1.10, z0 + .016), Color(.045, .05, .052), .05)
	f.s = .0125
	f.box(Vector3(.44, .91, z0 + .019), Vector3(.63, 1.05, z0 + .030), Forge.BLACK, 0, Forge.CLEAN)
	for i in 4: f.box(Vector3(.70 + (i % 2) * .09, .93 + (i / 2) * .07, z0 + .019), Vector3(.745 + (i % 2) * .09, .975 + (i / 2) * .07, z0 + .032), Color(.33, .34, .33), .0, Forge.CLEAN)
	for i in 5: f.rod(Vector3(.47 + i * .085, .83, z0 + .012), Vector3(.47 + i * .085, .83, z0 + .036), .019, [Color(.62, .05, .03), Color(.62, .05, .03), Forge.YELLOW, Color(.08, .42, .12), Color(.08, .42, .12)][i], 0, Forge.CLEAN)
	f.rod(Vector3(.80, .735, z0 + .012), Vector3(.80, .735, z0 + .045), .036, Color(.62, .05, .03), 0, Forge.CLEAN)
	f.box(Vector3(.46, .705, z0 + .018), Vector3(.66, .765, z0 + .028), Color(.50, .48, .40), .1, Forge.CLEAN)
	f.box(Vector3(.80, .40, z0), Vector3(.90, .50, z0 + .008), Forge.YELLOW, .15, Forge.CLEAN)
	for x: float in [.38, .94]: for y: float in [.32, .60, 1.13]: bolt(f, Vector3(x, y, z0), Vector3.BACK, .011)
	# exhaust: silencer in a perforated guard, and an elbow
	f.s = .025
	f.rod(Vector3(-.55, 1.23, -.16), Vector3(-.55, 1.27, -.16), .10, Forge.IRON, .5)
	f.wire([Vector3(-.55, 1.26, -.16), Vector3(-.55, 1.98, -.16), Vector3(-.92, 1.98, -.16)], .12, .052, Forge.STEEL, old + .1)
	f.rod(Vector3(-.55, 1.32, -.16), Vector3(-.55, 1.70, -.16), .078, Forge.IRON, old + .1)
	for y: float in [1.34, 1.68]: f.rod(Vector3(-.55, y - .014, -.16), Vector3(-.55, y + .014, -.16), .092, Forge.STEEL, old)
	f.rod(Vector3(.62, 1.212, .12), Vector3(.62, 1.25, .12), .06, Forge.IRON, .3)
	f.put(n)
	var g := Forge.new()      # what glows on the panel
	g.s = .0125
	g.box(Vector3(.455, .925, z0 + .033), Vector3(.615, 1.035, z0 + .037), Color(.45, .85, .80), 0, Forge.CLEAN)
	var o := g.put(n)
	o.material_override = shine(Color(.35, .85, .78), 1.1)
	o.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
static var _shine := {}
static func shine(c: Color, power: float) -> StandardMaterial3D:
	if not _shine.has(c):
		_shine[c] = StandardMaterial3D.new()
		_shine[c].albedo_color = c.darkened(.6)
		_shine[c].emission_enabled = true
		_shine[c].emission = c
		_shine[c].emission_energy_multiplier = power
	return _shine[c]

## Main along the wall, with a branch that goes down through a gate valve. 3 m wide; z is the distance from the wall to the axis
static func pipes(n: Node3D, old: float) -> void:
	var f := Forge.new()
	var z := .24
	var r := .105
	f.wire([Vector3(-1.45, .0, z), Vector3(-1.45, 1.95, z), Vector3(1.50, 1.95, z)], .22, r, Color(.30, .17, .11), old + .06)
	for x: float in [-.95, -.05, 1.0]: flange(f, Vector3(x, 1.95, z), Vector3.RIGHT, r, old)
	for x: float in [-.55, .72]: clamp_(f, Vector3(x, 1.95, z), r, old)
	flange(f, Vector3(-1.45, 1.30, z), Vector3.UP, r, old)
	f.rod(Vector3(1.47, 1.95, z), Vector3(1.508, 1.95, z), .20, Forge.STEEL, old + .2)
	# branch
	f.rod(Vector3(.36, 1.90, z), Vector3(.36, 1.62, z), r * .80, Color(.30, .17, .11), old + .1)
	flange(f, Vector3(.36, 1.60, z), Vector3.UP, r, old)
	f.rod(Vector3(.36, 1.558, z), Vector3(.36, 1.147, z), .1375, Forge.IRON, old)
	flange(f, Vector3(.36, 1.105, z), Vector3.UP, r, old)
	f.rod(Vector3(.36, 1.07, z), Vector3(.36, .0, z), r * .95, Color(.30, .17, .11), old + .14)
	f.rod(Vector3(.36, -.004, z), Vector3(.36, .035, z), .18, Forge.STEEL, old + .25)
	f.rod(Vector3(.36, 1.35, z + .06), Vector3(.36, 1.35, z + .22), .10, Forge.IRON, old)      # bonnet
	f.rod(Vector3(.36, 1.35, z + .22), Vector3(.36, 1.35, z + .25), .13, Forge.IRON, old + .1)
	for i in 6: bolt(f, Vector3(.36 + cos(i * TAU / 6) * .105, 1.35 + sin(i * TAU / 6) * .105, z + .252), Vector3.BACK, .012)
	f.s = .0125
	f.rod(Vector3(.36, 1.35, z + .25), Vector3(.36, 1.35, z + .43), .019, Forge.STEEL, .05, Forge.BARE)
	f.at = Transform3D(Basis(Vector3.RIGHT, PI / 2), Vector3(.36, 1.35, z + .40))
	wheel(f, Vector3.ZERO, .17, old * .5)
	f.home()
	f.put(n)
## Holds the main against the wall
static func clamp_(f: Forge, p: Vector3, r: float, old: float) -> void:
	f.box(Vector3(p.x - .07, p.y - .24, .002), Vector3(p.x + .07, p.y + .24, .026), Forge.IRON, old + .1)
	for e: float in [-1.0, 1.0]:
		f.box(Vector3(p.x - .035, p.y + e * .10 - .012, .028), Vector3(p.x + .035, p.y + e * .10 + .012, p.z - .06), Forge.IRON, old + .1)
		bolt(f, Vector3(p.x, p.y + e * .195, .026), Vector3.BACK)
	f.rod(p - Vector3(.032, 0, 0), p + Vector3(.032, 0, 0), r + .026, Forge.IRON, old + .12)
static func flange(f: Forge, p: Vector3, d: Vector3, r: float, old: float) -> void:
	var was := f.s
	for e: float in [-1.0, 1.0]: f.rod(p + d * e * .006, p + d * e * .030, r * 1.6, Forge.STEEL, old + .12)
	f.rod(p - d * .0062, p + d * .0062, r * 1.4, Forge.BLACK, 0, Forge.RUBBER, false)
	f.s = .0125
	var x: Vector3 = Forge.across(d)[0]
	var y: Vector3 = Forge.across(d)[1]
	for i in 8:
		var a := (i + .5) * TAU / 8
		var q := p + (x * cos(a) + y * sin(a)) * r * 1.30
		f.rod(q - d * .055, q + d * .055, .0125, Forge.IRON, .55, Forge.BARE)
	f.s = was
## A ring is a thin blob: `only` keeps it cheap by asking just inside its box
static func wheel(f: Forge, c: Vector3, r: float, old: float) -> void:
	var lo := c - Vector3(r + .025, .025, r + .025)
	f.blob(lo, c + Vector3(r + .025, .025, r + .025), func(p: Vector3) -> bool:
		var q := p - c
		return Vector2(Vector2(q.x, q.z).length() - r, q.y).length() < .0165,
		func(p: Vector3) -> Vector3:
			var q := p - c
			var out := Vector2(q.x, q.z).normalized()
			var far := Vector2(q.x, q.z).length() - r
			return Vector3(out.x * far, q.y, out.y * far).normalized(), Color(.42, .07, .05), old)
	for i in 5:
		var a := i * TAU / 5 + .3
		f.rod(c + Vector3(cos(a), 0, sin(a)) * .02, c + Vector3(cos(a), 0, sin(a)) * (r - .008), .0125, Color(.42, .07, .05), old)
	f.rod(c - Vector3(0, .024, 0), c + Vector3(0, .024, 0), .034, Color(.42, .07, .05), old + .1)


## 200 litre drum: 0.58 m across, 0.88 m tall
static func drum(n: Node3D, c: Color, old: float) -> void:
	var f := Forge.new()
	f.s = .025
	f.rod(Vector3(0, .012, 0), Vector3(0, .862, 0), .28, c, old + .1, Forge.PAINT, true, old)
	f.rod(Vector3.ZERO, Vector3(0, .034, 0), .30, c.darkened(.2), old + .15)
	f.blob(Vector3(-.30, .85, -.30), Vector3(.30, .875, .30), func(p: Vector3) -> bool: return absf(Vector2(p.x, p.z).length() - .2875) < .0165, func(_p: Vector3) -> Vector3: return Vector3.ZERO, c.darkened(.2), old + .15)      # the rim is a ring: from above its inner side is seen
	for y: float in [.28, .57]: f.rod(Vector3(0, y, 0), Vector3(0, y + .03, 0), .30, c, old + .08)
	f.s = .0125
	f.rod(Vector3(.15, .855, .08), Vector3(.15, .885, .08), .035, Forge.IRON, .3)
	f.rod(Vector3(-.17, .855, -.06), Vector3(-.17, .880, -.06), .022, Forge.IRON, .3)
	f.put(n)

## Workbench: 1.7 m wide, 0.65 m deep, 0.88 m tall. The front looks to +z
static func bench(n: Node3D) -> void:
	var f := Forge.new()
	f.s = .025
	f.mat = "wood"
	for i in 4: f.box(Vector3(-.87, .82, -.325 + i * .165), Vector3(.87, .88, -.168 + i * .165), WOOD.lightened(.04 * (i % 3)), .5)
	for x: float in [-.77, .77]: for z: float in [-.25, .25]: f.box(Vector3(x - .045, .0, z - .045), Vector3(x + .045, .816, z + .045), WOOD.darkened(.22), .4)
	for z: float in [-.27, .27]: f.box(Vector3(-.72, .66, z - .016), Vector3(.72, .81, z + .016), WOOD.darkened(.12), .4)
	for x: float in [-.79, .79]: f.box(Vector3(x - .016, .66, -.20), Vector3(x + .016, .81, .20), WOOD.darkened(.16), .4)
	for i in 3: f.box(Vector3(-.80, .22, -.27 + i * .182), Vector3(.80, .25, -.10 + i * .182), WOOD.darkened(.18), .5)
	for x: float in [-.40, .40]: f.box(Vector3(x - .29, .675, .290), Vector3(x + .29, .795, .306), WOOD.lightened(.05), .3)      # drawers
	f.mat = "metal"
	f.s = .0125
	for x: float in [-.40, .40]:
		for e: float in [-1.0, 1.0]: f.box(Vector3(x + e * .07 - .008, .727, .308), Vector3(x + e * .07 + .008, .743, .330), Forge.IRON, .2)
		f.box(Vector3(x - .085, .725, .332), Vector3(x + .085, .745, .346), Forge.IRON, .2)
	# on the lower shelf
	for q: Array in [[-.52, Color(.42, .06, .04), .30], [.02, Color(.10, .11, .12), .36], [.50, Color(.10, .22, .30), .26]]:
		f.box(Vector3(q[0] - q[2] * .5, .255, -.13), Vector3(q[0] + q[2] * .5, .40, .11), q[1], .25)
		f.box(Vector3(q[0] - q[2] * .5 - .008, .402, -.138), Vector3(q[0] + q[2] * .5 + .008, .43, .118), q[1].darkened(.15), .3)
	f.put(n)
	tool(n, "vise", Transform3D(Basis(), Vector3(.56, .884, .13)))
	tool(n, "oilcan", Transform3D(Basis(Vector3.UP, .7), Vector3(-.62, .884, -.05)))
	tool(n, "hammer", Transform3D(Basis(Vector3.UP, .5) * Basis(Vector3.RIGHT, PI / 2) * Basis(Vector3.UP, PI / 2), Vector3(-.22, .904, .08)))
	tool(n, "wrench", Transform3D(Basis(Vector3.UP, 1.9) * Basis(Vector3.RIGHT, PI / 2), Vector3(.16, .893, .16)))

## Tool board, 1.3 by 0.75 m, with its tools
static func board(n: Node3D) -> void:
	var f := Forge.new()
	f.s = .0125
	f.mat = "wood"
	f.box(Vector3(-.65, .0, .004), Vector3(.65, .75, .022), WOOD.lightened(.10), .25, 1)
	for y: float in [.0, .75]: f.box(Vector3(-.68, y - .022, .008), Vector3(.68, y + .022, .042), WOOD.darkened(.2), .3)
	for x: float in [-.66, .66]: f.box(Vector3(x - .018, .025, .012), Vector3(x + .018, .725, .040), WOOD.darkened(.2), .3)
	f.mat = "metal"
	for x: float in [-.47, -.24]: for e: float in [-.028, .028]: f.box(Vector3(x + e - .005, .575, .024), Vector3(x + e + .005, .587, .075), Forge.IRON, .3)
	for i in 4: f.box(Vector3(.02 + i * .155 - .005, .60 - i * .02, .024), Vector3(.02 + i * .155 + .005, .612 - i * .02, .055), Forge.IRON, .3)
	f.put(n)
	for x: float in [-.47, -.24]: tool(n, "hammer", Transform3D(Basis(Vector3.UP, PI / 2).scaled(Vector3.ONE * (1.25 if x < -.3 else 1.05)), Vector3(x, .39 if x < -.3 else .42, .050)))
	for i in 4: tool(n, "wrench", Transform3D(Basis().scaled(Vector3.ONE * (1.25 - i * .12)), Vector3(.02 + i * .155, .40, .037)))

## Open crate with scrap, 0.62 m
static func crate(n: Node3D) -> void:
	var f := Forge.new()
	f.s = .025
	f.mat = "wood"
	var h := .31
	for side in 4:
		f.at = Transform3D(Basis(Vector3.UP, side * PI / 2), Vector3.ZERO)
		for i in 4: f.box(Vector3(-h + .034, .035 + i * .135 + side % 2 * .004, h - .045), Vector3(h - .034, .160 + i * .135 + side % 2 * .004, h - .024), WOOD.lightened(.05 * ((i + side) % 3)), .35)
		for y: float in [.03, .52]: f.box(Vector3(-h + .036, y, h - .0165), Vector3(h - .036, y + .065, h + .003), WOOD.darkened(.14), .35)
		f.at = Transform3D(Basis(Vector3.UP, side * PI / 2) * Basis(Vector3.BACK, .72), Vector3.ZERO).translated_local(Vector3.ZERO)
		f.at.origin = Basis(Vector3.UP, side * PI / 2) * Vector3(0, .305, h - .010)
		f.box(Vector3(-.262, -.030, -.004), Vector3(.262, .030, .0135), WOOD.darkened(.10), .35)
	f.home()
	for x: float in [-1.0, 1.0]: for z: float in [-1.0, 1.0]: f.box(Vector3(x * h - .032, .0, z * h - .032), Vector3(x * h + .032, .60, z * h + .032), WOOD.darkened(.2), .4)
	f.box(Vector3(-h + .03, .03, -h + .03), Vector3(h - .03, .05, h - .03), WOOD.darkened(.3), .5)
	f.mat = "metal"
	for i in 9:      # scrap, always the same
		var a := i * 2.4
		f.at = Transform3D(Basis.from_euler(Vector3(.5 + sin(a) * .5, a, cos(a * 1.7) * .6)), Vector3(cos(a) * .13, .42 + (i % 3) * .06, sin(a) * .13))
		if i % 3 == 0: f.rod(Vector3(-.16, 0, 0), Vector3(.16, 0, 0), .035, Forge.STEEL, .5)
		elif i % 3 == 1: f.box(Vector3(-.13, -.02, -.05), Vector3(.13, .02, .05), Forge.IRON, .6)
		else: f.rod(Vector3(0, -.02, 0), Vector3(0, .02, 0), .085, Forge.STEEL, .45, Forge.BARE)
	f.put(n)

## Extractor, 0.95 m square. Its blades are a separate node that turns: "blades"
static func fan(n: Node3D) -> void:
	var f := Forge.new()
	f.s = .025
	f.box(Vector3(-.40, -.40, .004), Vector3(.40, .40, .012), Color(.012, .013, .014), 0, Forge.RUBBER)
	f.blob(Vector3(-.46, -.46, .13), Vector3(.46, .46, .17), func(p: Vector3) -> bool: return Vector2(p.x, p.y).length() > .372, func(p: Vector3) -> Vector3: return Vector3(0, 0, 1) if p.z > .16 else -Vector3(p.x, p.y, 0).normalized(), Color(.30, .33, .33), .22)
	for q: Array in [[Vector3(-.475, -.475, .002), Vector3(-.445, .475, .19)], [Vector3(.445, -.475, .002), Vector3(.475, .475, .19)], [Vector3(-.443, -.474, .003), Vector3(.443, -.446, .188)], [Vector3(-.443, .446, .003), Vector3(.443, .474, .188)]]: f.box(q[0], q[1], Color(.30, .33, .33), .25)
	for x: float in [-.41, .41]: for y: float in [-.41, .41]: bolt(f, Vector3(x, y, .172), Vector3.BACK)
	f.box(Vector3(-.40, -.018, .035), Vector3(.40, .018, .055), Forge.IRON, .3)
	f.put(n)
	var g := Forge.new()
	g.s = .0125
	g.rod(Vector3(0, 0, -.03), Vector3(0, 0, .035), .062, Forge.STEEL, .15, Forge.BARE)
	for i in 6:
		g.at = Transform3D(Basis(Vector3.BACK, i * TAU / 6) * Basis(Vector3.UP, .42), Vector3.ZERO)
		g.box(Vector3(-.055, .05, -.005), Vector3(.055, .20, .005), Color(.52, .55, .55), .12)
		g.box(Vector3(-.075, .203, -.0045), Vector3(.065, .335, .0045), Color(.52, .55, .55), .16)
	var o := g.put(n)
	o.name = "blades"
	o.position.z = .10
	o.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF      # it never stops: see heavy_check.gd

## Square air duct, 2 m, open at the left end
static func duct(n: Node3D, old: float) -> void:
	var f := Forge.new()
	var c := Color(.33, .36, .36)
	for x: Array in [[-1.0, -.34], [-.33, .33], [.34, 1.0]]:
		f.box(Vector3(x[0], -.17, .038), Vector3(x[1], -.155, .384), c, old * .6)
		f.box(Vector3(x[0], .155, .038), Vector3(x[1], .17, .384), c, old * .6)
		f.box(Vector3(x[0], -.153, .375), Vector3(x[1], .153, .39), c, old * .5)
		f.box(Vector3(x[0], -.153, .03), Vector3(x[1], .153, .045), c, old * .8)
	for x: float in [-1.0, -.335, .335, .99]:
		for y: float in [-.185, .185]: f.box(Vector3(x - .018, y - .015, .012), Vector3(x + .018, y + .015, .408), c.darkened(.15), old)
		for z: float in [.022, .398]: f.box(Vector3(x - .018, -.168, z - .010), Vector3(x + .018, .168, z + .010), c.darkened(.15), old)
	f.box(Vector3(.90, -.15, .05), Vector3(.92, .15, .37), Color(.012, .013, .014), 0, Forge.RUBBER)
	f.put(n)

## Cable tray that runs along the wall and goes down at the right end. 2 m by 1.3 m
static func tray(n: Node3D) -> void:
	var f := Forge.new()
	f.s = .0125
	var c := Color(.34, .37, .37)
	f.box(Vector3(-1.0, -.14, .004), Vector3(1.0, .14, .016), c, .25)
	f.box(Vector3(.72, -1.30, .004), Vector3(1.0, -.142, .016), c, .25)
	for q: Array in [[-1.0, .14, 1.0, .155], [-1.0, -.155, .705, -.14], [.705, -1.30, .72, -.14], [1.0, -1.30, 1.015, .14]]: f.box(Vector3(q[0], q[1], .009), Vector3(q[2], q[3], .088), c, .3)
	var colours := [Color(.05, .05, .055), Color(.42, .08, .05), Color(.05, .05, .055), Color(.50, .36, .06), Color(.10, .26, .16), Color(.05, .05, .055), Color(.34, .15, .07)]
	for i in 7:
		var y := .10 - i * .034
		var x := .96 - i * .034
		var z := .038 + (i % 3) * .013
		var w := sin(i * 2.1) * .010
		f.wire([Vector3(-1.0, y + w, z), Vector3(-.35, y - w, z), Vector3(.25, y + w, z), Vector3(x, y, z), Vector3(x + w * .5, -.62, z), Vector3(x - w * .5, -1.30, z)], .05, .0125 if i % 3 else .017, colours[i], 0, Forge.RUBBER)
	for x: float in [-.70, .0]: f.box(Vector3(x - .008, -.128, .083), Vector3(x + .008, .128, .090), Forge.STEEL, .2)
	for y: float in [-.45, -1.0]: f.box(Vector3(.728, y - .008, .083), Vector3(.992, y + .008, .090), Forge.STEEL, .2)
	f.put(n)

## Caged lamp that hangs from the origin
static func pendant(n: Node3D, on: bool) -> void:
	var f := Forge.new()
	f.s = .0125
	f.rod(Vector3(0, -.02, 0), Vector3(0, .0, 0), .045, Forge.IRON, .4)
	f.rod(Vector3(0, -.56, 0), Vector3(0, -.02, 0), .010, Forge.IRON, .5)
	f.rod(Vector3(0, -.60, 0), Vector3(0, -.555, 0), .045, Forge.IRON, .4)
	f.rod(Vector3(0, -.655, 0), Vector3(0, -.60, 0), .085, Color(.24, .14, .09), .5)
	f.rod(Vector3(0, -.675, 0), Vector3(0, -.652, 0), .105, Color(.24, .14, .09), .5)
	f.s = .00625
	for i in 6:
		var a := i * TAU / 6
		var out := Vector3(cos(a), 0, sin(a))
		f.rod(out * .092 + Vector3(0, -.672, 0), out * .092 + Vector3(0, -.900, 0), .006, Forge.IRON, .4)
	f.s = .0125
	for y: float in [-.745, -.825]: _hoop(f, y, .092)
	f.rod(Vector3(0, -.920, 0), Vector3(0, -.898, 0), .100, Color(.24, .14, .09), .5)
	f.put(n)
	var g := Forge.new()
	g.s = .0125
	g.mat = "glass"
	g.rod(Vector3(0, -.885, 0), Vector3(0, -.677, 0), .066)
	var o := g.put(n)
	var m: ShaderMaterial = o.mesh.surface_get_material(0).duplicate()      # its own: one lamp may be off while another is on
	for q: Array in [["glow", 2.6 if on else 0.0], ["from", Vector3(0, -.85, 0)], ["to", Vector3(0, -.71, 0)], ["wide", .075], ["dirt", .22]]: m.set_shader_parameter(q[0], q[1])
	o.material_override = m
	for q: Node in n.get_children(): q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF      # or the cage would draw bars across the whole room
	if on:
		var l := OmniLight3D.new()
		l.name = "light"
		l.position = Vector3(0, -.80, 0)
		l.light_color = Color(1, .62, .27)
		l.light_energy = 3.2
		l.omni_range = 5.5
		l.omni_attenuation = 1.3
		l.shadow_enabled = true
		l.shadow_blur = 1.5
		l.shadow_normal_bias = 4.0
		n.add_child(l)
static func _hoop(f: Forge, y: float, r: float) -> void:
	f.blob(Vector3(-r - .02, y - .01, -r - .02), Vector3(r + .02, y + .01, r + .02), func(p: Vector3) -> bool: return absf(Vector2(p.x, p.z).length() - r) < .0075, func(p: Vector3) -> Vector3: return Vector3(p.x, 0, p.z).normalized(), Forge.IRON, .4)

static func toolbox(n: Node3D) -> void:
	var f := Forge.new()
	f.s = .0125
	var c := Color(.46, .07, .04)
	f.box(Vector3(-.22, .0, -.11), Vector3(.22, .15, .11), c, .22)
	f.box(Vector3(-.228, .153, -.118), Vector3(.228, .20, .118), c, .28)
	for x: float in [-.13, .13]: f.box(Vector3(x - .02, .11, .112), Vector3(x + .02, .18, .128), Forge.STEEL, .1, Forge.BARE)
	for x: float in [-.10, .10]: f.box(Vector3(x - .008, .203, -.008), Vector3(x + .008, .245, .008), Forge.IRON, .2)
	f.rod(Vector3(-.12, .25, 0), Vector3(.12, .25, 0), .0125, Forge.IRON, .2)
	f.put(n)

## Carved, not built from boxes: a hand tool needs small voxels. Handle along y, origin where the hand grips
static func hammer() -> Carve:
	var c := Carve.new(.00625)
	c.add(Vector3(-.03, -.14, -.03), Vector3(.03, .22, .03), func(p: Vector3) -> float:
		var r := Carve.prof(p.y, [Vector2(-.13, .017), Vector2(-.10, .0155), Vector2(.0, .0165), Vector2(.10, .012), Vector2(.20, .013)])
		return maxf(Vector2(p.x * 1.18, p.z * .88).length() - r, absf(p.y - .035) - .165), {"c": Color(.52, .34, .18), "kind": Forge.RUBBER, "old": 0.0, "grain": true, "use": func(p: Vector3) -> float: return smoothstep(.08, .0, absf(p.y + .02)) * .8})
	var steel := {"c": Color(.24, .25, .26), "kind": Forge.PAINT, "old": .22, "use": func(p: Vector3) -> float: return smoothstep(.045, .058, p.z)}
	c.add(Vector3(-.03, .15, -.09), Vector3(.03, .21, .07), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .18, .0), Vector3(.017, .018, .026), .004), steel)
	c.add(Vector3(-.03, .15, .02), Vector3(.03, .21, .07), func(p: Vector3) -> float: return minf(Carve.rod(p, Vector3(0, .18, .02), Vector3(0, .18, .046), .014), Carve.rod(p, Vector3(0, .18, .042), Vector3(0, .18, .06), .0205)), steel)
	c.add(Vector3(-.03, .12, -.10), Vector3(.03, .21, -.01), func(p: Vector3) -> float:      # claw: it curves down and splits
		var t := clampf((-.02 - p.z) / .065, 0.0, 1.0)
		var body := Carve.slab(p, Vector3(0, .184 - t * t * .036, -.05), Vector3(.0165, .012 - t * .006, .036), .003)
		return maxf(body, .0045 * t * 1.6 - absf(p.x) if t > .3 else -1.0), steel)
	return c
## Open-ended wrench, 0.26 m, flat on z
static func wrench() -> Carve:
	var c := Carve.new(.00625)
	var steel := {"c": Color(.44, .46, .47), "kind": Forge.BARE, "old": .10}
	c.add(Vector3(-.02, -.12, -.008), Vector3(.02, .12, .008), func(p: Vector3) -> float: return Carve.slab(p, Vector3.ZERO, Vector3(Carve.prof(absf(p.y), [Vector2(0, .009), Vector2(.10, .012)]), .11, .0042), .002), steel)
	for e: float in [-1.0, 1.0]:
		c.add(Vector3(-.035, e * .115 - .04, -.008), Vector3(.035, e * .115 + .04, .008), func(p: Vector3) -> float: return maxf(Vector2(p.x, p.y - e * .115).length() - (.027 if e > 0 else .023), absf(p.z) - .0062), steel)
		c.cut(Vector3(-.035, e * .115 - .04, -.01), Vector3(.035, e * .115 + .05, .01), func(p: Vector3) -> float: return maxf(absf(p.x - (p.y - e * .115) * .18 * e) - (.0125 if e > 0 else .0095), -(p.y - e * .115) * e - .004))
	return c
## Oil can with a long spout
static func oilcan() -> Carve:
	var c := Carve.new(.00625)
	var red := {"c": Color(.55, .08, .05), "kind": Forge.PAINT, "old": .2}
	var iron := {"c": Color(.30, .31, .31), "kind": Forge.BARE, "old": .2}
	c.add(Vector3(-.08, .0, -.08), Vector3(.08, .16, .08), func(p: Vector3) -> float: return Carve.tube(p, Vector2.ZERO, [.0, .012, .09, .125, .145], [.060, .063, .063, .038, .022], [.060, .063, .063, .038, .022]), red)
	c.add(Vector3(-.03, .13, -.03), Vector3(.19, .29, .03), func(p: Vector3) -> float: return Carve.limb(p, [Vector3(0, .14, 0), Vector3(.05, .19, 0), Vector3(.17, .265, 0)], [.016, .011, .006]), iron)
	c.add(Vector3(-.13, .02, -.02), Vector3(-.04, .15, .02), func(p: Vector3) -> float: return Carve.limb(p, [Vector3(-.055, .035, 0), Vector3(-.105, .055, 0), Vector3(-.105, .105, 0), Vector3(-.045, .118, 0)], [.008, .008, .008, .008]), iron)
	return c
## Bench vise, 0.3 m long. The jaws open along z
static func vise() -> Carve:
	var c := Carve.new(.00625)
	var blue := {"c": Color(.13, .24, .32), "kind": Forge.PAINT, "old": .22}
	var steel := {"c": Color(.42, .44, .45), "kind": Forge.BARE, "old": .08}
	c.add(Vector3(-.10, .0, -.10), Vector3(.10, .04, .10), func(p: Vector3) -> float: return Carve.rod(p, Vector3.ZERO, Vector3(0, .026, 0), .085), blue)
	c.add(Vector3(-.06, .02, -.08), Vector3(.06, .10, .08), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .06, -.01), Vector3(.042, .04, .06), .01), blue)
	c.add(Vector3(-.09, .08, -.09), Vector3(.09, .20, .01), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .135, -.045), Vector3(.075 if p.y > .13 else .045, .052, .032), .008), blue)
	c.add(Vector3(-.09, .06, .02), Vector3(.09, .20, .13), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .130, .072), Vector3(.075 if p.y > .13 else .040, .057, .028), .008), blue)
	c.add(Vector3(-.03, .07, -.05), Vector3(.03, .12, .10), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .095, .02), Vector3(.022, .018, .07)), steel)
	for z: float in [-.014, .042]: c.add(Vector3(-.08, .15, z - .01), Vector3(.08, .20, z + .01), func(p: Vector3) -> float: return Carve.slab(p, Vector3(0, .172, z), Vector3(.070, .016, .0065)), steel)
	c.add(Vector3(-.02, .08, .09), Vector3(.02, .12, .19), func(p: Vector3) -> float: return Carve.rod(p, Vector3(0, .098, .09), Vector3(0, .098, .175), .014), steel)
	c.add(Vector3(-.09, .0, .15), Vector3(.09, .18, .18), func(p: Vector3) -> float: return Carve.limb(p, [Vector3(-.030, .02, .163), Vector3(.030, .176, .163)], [.0075, .0075]), steel)
	return c
