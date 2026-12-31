extends Node3D
## The example room: a corner of a workshop. Drag to turn, the wheel zooms, F shows the triangles, Esc quits.
const Forge := preload("res://voxel_forge/forge.gd")
const Figure := preload("res://voxel_forge/figure.gd")
const Pieces := preload("res://demo/pieces.gd")
const CONCRETE := Color(.235, .25, .25)
const LEFT := PI / 2                 # turn of what hangs on the left wall
var _cam := Camera3D.new()
var _yaw := PI / 4
var _pitch := .42
var _far := 13.2
var _walker: Node3D
var _blades: Node3D
var _lap := 2.5

func _ready() -> void:
	RenderingServer.set_debug_generate_wireframes(true)
	var t := Time.get_ticks_msec()
	Forge.open_shelf()
	_room()
	_put("generator", "old", Vector3(1.02, .002, 3.15), LEFT)
	_put("pipes", "old", Vector3(.0, .002, 1.72), LEFT)
	_put("duct", "old", Vector3(.0, 2.60, 1.55), LEFT)
	_put("duct", "old", Vector3(1.62, 2.60, .0))
	_put("drum", "old", Vector3(1.02, .002, .98), .4)
	_put("drum", "blue", Vector3(1.38, .002, .42), 2.0)
	_put("bench", "fine", Vector3(2.72, .002, .42))
	_put("board", "fine", Vector3(2.62, 1.12, .0))
	_blades = _put("fan", "fine", Vector3(3.98, 1.78, .0)).get_node("blades")
	_put("tray", "fine", Vector3(3.78, 2.42, .0))
	_put("crate", "fine", Vector3(4.32, .002, .52), .12)
	_put("toolbox", "fine", Vector3(3.62, .002, 1.12), -.5)
	_put("pendant", "on", Vector3(1.75, 2.93, .92))
	_put("pendant", "on", Vector3(3.35, 2.93, .92))
	Forge.close_shelf()
	var still := Figure.new()
	still.name = "gardener"
	add_child(still)
	still.stance = "hips"
	still.build(Figure.PEOPLE.gardener)
	still.position = Vector3(4.05, .001, 1.75)
	still.rotation.y = -.15
	_walker = Figure.new()
	_walker.name = "worker"
	add_child(_walker)
	_walker.build(Figure.PEOPLE.worker)
	_walker.speed = .75
	print("DEMO: built in %d ms" % (Time.get_ticks_msec() - t))
	add_child(_cam)
	_cam.fov = 24
	_cam.make_current()
	_light()
	_place(0.0)
func _put(k: String, state: String, at: Vector3, turn := 0.0) -> Node3D:
	var n := Pieces.make(k, state)
	n.position = at
	n.rotation.y = turn
	add_child(n)
	return n

func _room() -> void:
	var f := Forge.new()
	f.s = .025
	f.mat = "concrete"
	# floor with a notch, so the corner reads as a model on a table
	f.box(Vector3(-.2, -.32, -.2), Vector3(5.0, 0, 3.3), CONCRETE.darkened(.12), .5)
	f.box(Vector3(-.198, -.318, 3.304), Vector3(3.3, -.002, 5.0), CONCRETE.darkened(.12), .5)
	# walls in slabs, with a joint between them
	for i in 4: for j in 2:
		var a := i * 1.25
		var y0 := .004 + j * 1.5
		var c := CONCRETE.lightened(.04 * ((i + j) % 3))
		f.box(Vector3(a + .006, y0, -.194), Vector3(a + 1.244, y0 + 1.488, -.004), c, .35 + .1 * ((i * 2 + j) % 3))
		f.box(Vector3(-.194, y0, a + .006), Vector3(-.004, y0 + 1.488, a + 1.244), c, .35 + .1 * ((i + j * 2) % 3))
	f.box(Vector3(-.196, .0, -.19), Vector3(4.99, 3.0, -.02), Color(.05, .05, .05), .3)      # what shows in the joints
	f.box(Vector3(-.19, .0, -.014), Vector3(-.02, 3.0, 4.99), Color(.05, .05, .05), .3)
	f.box(Vector3(-.24, 3.004, -.24), Vector3(5.02, 3.16, .03), CONCRETE.lightened(.08), .4)      # cap
	f.box(Vector3(-.236, 3.006, .034), Vector3(.03, 3.158, 5.02), CONCRETE.lightened(.08), .4)
	# where the plaster fell off, bricks
	for q: Array in [[Vector3(2.62, 1.925, 0), 0.0, 4], [Vector3(0, .62, 4.55), LEFT, 6]]:
		for j: int in q[2]:
			for i in 3 + (j * 7) % 3:
				f.at = Transform3D(Basis(Vector3.UP, q[1]), q[0]).translated_local(Vector3((i - 1.6) * .165 + (j % 2) * .08, j * .072, 0))
				f.box(Vector3(.004, .004, -.05), Vector3(.158, .066, .0115 + .0035 * ((i + j) % 3)), Color(.36, .13, .075).darkened(.12 * ((i * 3 + j) % 3)), .3)
	f.home()
	# steel floor plates
	f.mat = "tread"
	f.s = .0125
	f.box(Vector3(1.75, .0, 1.05), Vector3(3.24, .012, 1.98), Color(.30, .31, .31), .35)
	f.box(Vector3(1.75, .0, 1.99), Vector3(2.70, .012, 4.30), Color(.30, .31, .31), .4)
	# hazard edge
	f.mat = "metal"
	f.s = .025
	for q: Array in [[Vector3(.0, 0, 4.985), Vector3.RIGHT, 3.28], [Vector3(3.285, 0, 4.87), Vector3.FORWARD, 1.565], [Vector3(3.30, 0, 3.285), Vector3.RIGHT, 1.69], [Vector3(4.985, 0, 3.17), Vector3.FORWARD, 3.17]]:
		var many := roundi(q[2] / .164)
		var d: Vector3 = q[1]
		var side := Vector3(0, 0, -1) if absf(d.x) > .5 else Vector3(-1, 0, 0)
		for i in many:
			var a: Vector3 = q[0] + d * (i * q[2] / many)
			f.box(a, a + d * (q[2] / many - .012) + side * .11 + Vector3(0, .014, 0), Forge.YELLOW if i % 2 else Forge.BLACK, .22)
	# I beams under the cap, and the arms that hold the lamps
	var rust := Color(.27, .21, .17)
	for q: Array in [[0.0, Vector3(.0, 0, .0)], [LEFT, Vector3(.0, 0, .0)]]:
		f.at = Transform3D(Basis(Vector3.UP, q[0]), Vector3.ZERO)
		var lo := .02 if q[0] == 0.0 else -4.96
		var hi := 4.96 if q[0] == 0.0 else -.30
		f.box(Vector3(lo, 2.965, .012), Vector3(hi, 2.998, .27), rust, .55)
		f.box(Vector3(lo + .004, 2.845, .125), Vector3(hi - .004, 2.962, .155), rust, .5)
		f.box(Vector3(lo, 2.812, .014), Vector3(hi, 2.842, .268), rust, .6)
	f.home()
	for x: float in [1.75, 3.35]:
		f.box(Vector3(x - .022, 2.932, .285), Vector3(x + .022, 2.96, .97), Forge.IRON, .45)
		f.box(Vector3(x - .05, 2.90, .272), Vector3(x + .05, 2.99, .30), Forge.IRON, .5)
	# conduits
	f.s = .0125
	f.wire([Vector3(2.02, 2.36, .035), Vector3(2.02, 1.30, .035), Vector3(2.02, .30, .035)], .05, .019, Forge.STEEL, .35)
	f.wire([Vector3(.035, 2.36, .40), Vector3(.035, 2.36, 4.40), Vector3(.035, 1.45, 4.40)], .06, .019, Forge.STEEL, .4)
	f.box(Vector3(1.94, 1.52, .004), Vector3(2.10, 1.7235, .075), Color(.42, .16, .06), .3)
	f.box(Vector3(.004, 1.22, 4.30), Vector3(.085, 1.46, 4.50), Forge.IRON, .3)
	for z: float in [1.2, 2.4, 3.6]: f.box(Vector3(.003, 2.325, z - .02), Vector3(.062, 2.395, z + .02), Forge.IRON, .5)
	# a hose left on the floor
	f.wire([Vector3(1.25, .03, 1.45), Vector3(1.85, .035, 1.30), Vector3(1.95, .035, .75), Vector3(2.35, .035, 1.22), Vector3(2.90, .035, 1.05)], .12, .02, Color(.05, .05, .055), 0, Forge.RUBBER)
	f.put(self).name = "room"

func _light() -> void:
	var e := WorldEnvironment.new()
	e.environment = Environment.new()
	for q: Array in [["background_mode", Environment.BG_COLOR], ["background_color", Color(.010, .017, .022)], ["ambient_light_source", Environment.AMBIENT_SOURCE_COLOR], ["ambient_light_color", Color(.42, .60, .72)], ["ambient_light_energy", .42],
			["tonemap_mode", Environment.TONE_MAPPER_AGX], ["tonemap_exposure", 1.45], ["ssao_enabled", true], ["ssao_radius", .8], ["ssao_intensity", 1.8], ["ssao_detail", 0.0], ["ssil_enabled", true], ["ssil_radius", 2.5], ["ssil_intensity", 1.2], ["glow_enabled", true], ["glow_intensity", .55], ["glow_bloom", .05],
			["volumetric_fog_enabled", true], ["volumetric_fog_density", .012], ["volumetric_fog_albedo", Color(.75, .88, .95)], ["volumetric_fog_length", 26.0], ["volumetric_fog_ambient_inject", 0.0],
			["adjustment_enabled", true], ["adjustment_contrast", 1.10], ["adjustment_saturation", 1.12]]: e.environment.set(q[0], q[1])
	add_child(e)
	for q: Array in [["moon", Vector3(3.4, 5.6, 10.5), Vector3(1.2, .8, 1.8), Color(.45, .76, .95), 26.0, 17.0, 24.0], ["fill", Vector3(10.5, 6.0, 5.5), Vector3(2.4, .7, 1.2), Color(1, .84, .68), 9.0, 16.0, 24.0]]:
		var l := SpotLight3D.new()
		l.name = q[0]
		l.light_color = q[3]
		l.light_energy = q[4]
		l.spot_range = q[5]
		l.spot_angle = q[6]
		l.spot_attenuation = .6
		l.shadow_enabled = true
		l.shadow_blur = 1.6
		l.shadow_normal_bias = 4.0      # or every small step of a round shape shades the next one
		l.light_volumetric_fog_energy = .7 if q[0] == "moon" else .1
		add_child(l)
		l.look_at_from_position(q[1], q[2])

func _place(dt: float) -> void:
	_lap = fposmod(_lap + _walker.speed * dt / .62, TAU)      # a circle of 62 cm
	_walker.position = Vector3(2.42 + cos(_lap) * .62, .013, 2.72 + sin(_lap) * .62)
	_walker.rotation.y = -_lap
	_blades.rotate_z(dt * 6.0)
	var c := Vector3(2.02, 1.02, 2.02)
	_cam.position = c + Basis.from_euler(Vector3(-_pitch, _yaw, 0)) * Vector3(0, 0, _far)
	_cam.look_at(c)
func _process(dt: float) -> void: _place(dt)
func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventMouseMotion and e.button_mask & MOUSE_BUTTON_MASK_LEFT:
		_yaw = clampf(_yaw - e.relative.x * .006, .05, PI / 2 - .05)
		_pitch = clampf(_pitch + e.relative.y * .006, .02, 1.3)
	if e is InputEventMouseButton and e.pressed:
		if e.button_index == MOUSE_BUTTON_WHEEL_UP: _far = maxf(_far * .92, 3.0)
		if e.button_index == MOUSE_BUTTON_WHEEL_DOWN: _far = minf(_far * 1.08, 20.0)
	if e is InputEventKey and e.pressed:
		if e.keycode == KEY_F: get_viewport().debug_draw = Viewport.DEBUG_DRAW_DISABLED if get_viewport().debug_draw else Viewport.DEBUG_DRAW_WIREFRAME
		if e.keycode == KEY_ESCAPE: get_tree().quit()
