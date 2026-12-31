extends SceneTree
## Photographs pieces so an agent can look at them: two sides and the wireframe. It needs a display:
##   godot --path . --resolution 1200x900 -s voxel_forge/shoot.gd -- [res://my_pieces.gd] [names...]      leaves res://shots/<name>_<state>_{a,b,wire}.png
const Check := preload("res://voxel_forge/check.gd")
func _init() -> void:
	RenderingServer.set_debug_generate_wireframes(true)
	_run.call_deferred()
func _run() -> void:
	var lib := Check.library()
	var only := Array(OS.get_cmdline_user_args()).filter(func(a: String) -> bool: return lib.LIST.has(a))
	DirAccess.make_dir_recursive_absolute("res://shots")
	if not FileAccess.file_exists("res://shots/.gdignore"): FileAccess.open("res://shots/.gdignore", FileAccess.WRITE).close()
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	for q: Array in [["background_mode", Environment.BG_COLOR], ["background_color", Color(.12, .13, .15)], ["ambient_light_source", Environment.AMBIENT_SOURCE_COLOR], ["ambient_light_color", Color(.7, .8, 1)], ["ambient_light_energy", .55], ["tonemap_mode", Environment.TONE_MAPPER_AGX], ["tonemap_exposure", 1.5]]: env.environment.set(q[0], q[1])
	root.add_child(env)
	for q: Array in [[Vector3(-38, 35, 0), 2.6, Color(1, .92, .80)], [Vector3(-18, -140, 0), 1.0, Color(.6, .75, 1)]]:
		var l := DirectionalLight3D.new()
		l.rotation_degrees = q[0]
		l.light_energy = q[1]
		l.light_color = q[2]
		l.shadow_enabled = true
		root.add_child(l)
	var cam := Camera3D.new()
	cam.fov = 32
	cam.near = .02
	root.add_child(cam)
	cam.make_current()
	root.msaa_3d = Viewport.MSAA_4X
	for k: String in lib.LIST: for s: String in lib.LIST[k].states:
		if only and not k in only: continue
		var n: Node3D = lib.make(k, s)
		root.add_child(n)
		var box := AABB()
		for m: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false):
			var b := m.global_transform * m.mesh.get_aabb()
			box = b if box.size == Vector3.ZERO else box.merge(b)
		var c := box.get_center()
		for q: Array in [["a", Vector3(.7, .45, 1), 0], ["b", Vector3(-.8, .35, -1), 0], ["wire", Vector3(.7, .45, 1), 1]]:
			cam.look_at_from_position(c + (q[1] as Vector3).normalized() * box.size.length() * 1.75, c)
			root.debug_draw = Viewport.DEBUG_DRAW_WIREFRAME if q[2] else Viewport.DEBUG_DRAW_DISABLED
			for i in 6: await process_frame
			root.get_texture().get_image().save_png("res://shots/%s_%s_%s.png" % [k, s, q[0]])
		print("  %s %s: %.2f x %.2f x %.2f m, %d triangles" % [k, s, box.size.x, box.size.y, box.size.z, Check.tris(n)])
		n.free()
	print("SHOTS: OK")
	quit()
