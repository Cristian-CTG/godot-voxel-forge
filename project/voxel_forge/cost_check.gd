extends SceneTree
## Says what the graphics card spends its time on in a scene, by taking each thing away and measuring again. Needs a display:
##   godot --path . --resolution 1920x1080 --disable-vsync -s voxel_forge/cost_check.gd -- res://my_scene.tscn [eye x y z  x y z]      ends with COST: ... ms
## Without `eye` it looks through the camera of the scene; with it, from the first point to the second.
## Counting triangles is not measuring: in the game this kit comes from, 14 % fewer triangles did not move the time, and half the resolution took two thirds of it.
## Run it alone on the card. Differences below the noise it reports mean nothing.
const WARM := 20                     # frames thrown away after each change
const FRAMES := 60                   # frames measured; the middle one counts
const WIDE := 6                      # how many of the widest lights with shadow are tried together
var w: Node
var view: Viewport
var rid: RID
var bases := []
func _init() -> void: _run.call_deferred()
func _run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.is_empty() or not ResourceLoader.exists(args[0]):
		print("COST: scene not found. Usage: ... -s voxel_forge/cost_check.gd -- res://my_scene.tscn [eye x y z  x y z]")
		return quit(2)
	if DisplayServer.get_name() == "headless":
		print("COST: needs a display: without one nothing is drawn. Run it without --headless")
		return quit(2)
	Engine.max_fps = 0
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	w = load(args[0]).instantiate()
	root.add_child(w)
	view = root
	rid = view.get_viewport_rid()
	RenderingServer.viewport_set_measure_render_time(rid, true)
	for i in 120: await process_frame      # let everything settle, and the shaders compile
	var at := args.find("eye")
	if at >= 0 and args.size() >= at + 7:
		var cam := Camera3D.new()
		root.add_child(cam)
		var v := Array(args.slice(at + 1, at + 7)).map(func(s: String) -> float: return float(s))
		cam.look_at_from_position(Vector3(v[0], v[1], v[2]), Vector3(v[3], v[4], v[5]))
		cam.make_current()
	var cam := view.get_camera_3d()
	if cam == null:
		print("COST: the scene has no 3D camera. Give one: eye x y z  x y z")
		return quit(2)
	var eye := cam.global_position
	var lights: Array = w.find_children("*", "Light3D", true, false).filter(func(l: Light3D) -> bool: return l.is_visible_in_tree())
	var dark: Array = lights.filter(func(l: Light3D) -> bool: return l.shadow_enabled)
	var near: Array = dark.filter(func(l: Light3D) -> bool: return not l is DirectionalLight3D and l.global_position.distance_to(eye) < _reach(l))
	near.sort_custom(func(a: Light3D, b: Light3D) -> bool: return _reach(a) > _reach(b))
	near = near.slice(0, WIDE)
	var first: float = await _gpu()
	var size := view.get_visible_rect().size
	print("  from %s: %.1f ms of graphics card at %dx%d (%d frames a second), %d triangles in %d draws" % [_place(eye), first, size.x, size.y, roundi(1000.0 / maxf(first, .01)),
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME), RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)])
	print("  %d lights on, %d with shadow, %d of those reach the eye" % [lights.size(), dark.size(), dark.filter(func(l: Light3D) -> bool: return l is DirectionalLight3D or l.global_position.distance_to(eye) < _reach(l)).size()])
	var env: Environment = cam.environment if cam.environment else view.world_3d.environment
	if env == null: for e: WorldEnvironment in w.find_children("*", "WorldEnvironment", true, false): env = e.environment
	var tests := [
		["half the resolution", func() -> void: view.scaling_3d_scale = .5, func() -> void: view.scaling_3d_scale = 1.0],
		["nothing shaded: only the shapes", func() -> void: view.debug_draw = Viewport.DEBUG_DRAW_UNSHADED, func() -> void: view.debug_draw = Viewport.DEBUG_DRAW_DISABLED]]
	if not lights.is_empty(): tests.append(["no lights", func() -> void: for l: Light3D in lights: l.visible = false, func() -> void: for l: Light3D in lights: l.visible = true])
	if not dark.is_empty(): tests.append(["no shadows", func() -> void: for l: Light3D in dark: l.shadow_enabled = false, func() -> void: for l: Light3D in dark: l.shadow_enabled = true])
	if not near.is_empty():
		var wide := "the %d widest lights with shadow, off (%s m)" % [near.size(), "%.0f" % _reach(near[0]) if is_equal_approx(_reach(near[-1]), _reach(near[0])) else "%.0f to %.0f" % [_reach(near[-1]), _reach(near[0])]] if near.size() > 1 else "the widest light with shadow, off (%.0f m)" % _reach(near[0])
		tests.append([wide, func() -> void: for l: Light3D in near: l.visible = false, func() -> void: for l: Light3D in near: l.visible = true])
		var was: Array = near.map(_reach)
		tests.append(["those lights reaching two thirds", func() -> void: for l: Light3D in near: _set_reach(l, _reach(l) * .667), func() -> void: for i in near.size(): _set_reach(near[i], was[i])])
	if env: for e: Array in [["ssr_enabled", "reflections on screen"], ["ssao_enabled", "shade in corners (SSAO)"], ["ssil_enabled", "light that bounces on screen (SSIL)"], ["sdfgi_enabled", "light that bounces (SDFGI)"], ["volumetric_fog_enabled", "fog with volume"], ["glow_enabled", "glow"]]:
		if env.get(e[0]): tests.append(["no " + e[1], func() -> void: env.set(e[0], false), func() -> void: env.set(e[0], true)])
	var got := {}
	for t: Array in tests:
		var base: float = await _gpu()
		bases.append(base)
		t[1].call()
		var now: float = await _gpu()
		t[2].call()
		got[t[0]] = (now - base) / maxf(base, .001)
		print("  %-52s %5.1f -> %5.1f ms  (%+.0f %%)" % [t[0], base, now, got[t[0]] * 100.0])
	bases.append(await _gpu())
	var lo: float = bases.min()
	var hi: float = bases.max()
	var noise := (hi - lo) / maxf(lo, .001)
	print("  noise: the same view went from %.1f to %.1f ms (%.0f %%)" % [lo, hi, noise * 100.0])
	if noise > .3: print("  Note: too much noise to trust it. Another program is using the graphics card: wait for it and measure again. Do not close what is not yours")
	var half: float = -got["half the resolution"]
	var shapes: float = 1.0 + got["nothing shaded: only the shapes"]
	if half > .4: print("  Pixels are the limit: fewer triangles will change little here. What pays: fewer and shorter lights over the same place, simpler shadows, and a lower render scale")
	elif shapes > .6: print("  Shapes are the limit: fewer triangles and fewer draws pay here. See the guide `light`")
	else: print("  Neither pixels nor shapes stand out: look at the lines above, largest first")
	for k: String in got: if k != "half the resolution" and not k.begins_with("nothing") and not k.begins_with("no lights") and -got[k] > maxf(.15, noise): print("  Worth it: %s, %.0f %% of the frame" % [k, -got[k] * 100.0])
	print("COST: %.1f ms" % first)
	quit()
func _gpu() -> float:
	for i in WARM: await process_frame
	var g := []
	for i in FRAMES:
		await process_frame
		g.append(RenderingServer.viewport_get_measured_render_time_gpu(rid))
	g.sort()
	return g[g.size() / 2]
static func _reach(l: Light3D) -> float: return l.omni_range if l is OmniLight3D else l.spot_range if l is SpotLight3D else INF
static func _set_reach(l: Light3D, r: float) -> void:
	if l is OmniLight3D: l.omni_range = r
	elif l is SpotLight3D: l.spot_range = r
static func _place(p: Vector3) -> String: return "(%.1f, %.1f, %.1f)" % [p.x, p.y, p.z]
