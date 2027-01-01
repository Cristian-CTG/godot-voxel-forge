extends RefCounted
## What makes a movement be felt, added by the game at the moment it happens. Nothing here changes the animation.
##     const Feel := preload("res://voxel_forge/feel.gd")
##     Feel.stop([me, enemy], .07); Feel.flash(enemy); Feel.shake(camera, .03); Feel.dust(world, foot)
## Use little: one blow needs the stop and one or two more, not all

## Both bodies freeze for an instant when the blow lands. Light .05 s, strong .10, never over .15
static func stop(bodies: Array, seconds := .07) -> void:
	var was := {}
	for b: Node in bodies: for p: AnimationPlayer in b.find_children("*", "AnimationPlayer", true, false):
		if p.has_meta("stopped"): continue      # already frozen by another blow
		p.set_meta("stopped", true)
		was[p] = p.speed_scale
		p.speed_scale = 0.0
	if was.is_empty(): return
	await (bodies[0] as Node).get_tree().create_timer(seconds).timeout
	for p: Variant in was: if is_instance_valid(p):
		p.speed_scale = was[p]
		p.remove_meta("stopped")
## Flattens (+) or stretches (-) a body from its feet, keeping its volume, and lets it spring back. Cubes: .06 to .12, more stops being a solid thing
static func squash(body: Node3D, much := .10, seconds := .28) -> void:
	var full: Vector3 = body.get_meta("full", body.scale)
	body.set_meta("full", full)
	var old: Variant = body.get_meta("squash") if body.has_meta("squash") else null
	if old is Tween and old.is_valid(): old.kill()
	var t := body.create_tween()
	body.set_meta("squash", t)
	t.tween_method(func(u: float) -> void:
		var k := 1.0 - much * exp(-4.0 * u) * cos(u * TAU * 1.25)
		body.scale = full * Vector3(1.0 / sqrt(k), k, 1.0 / sqrt(k)), 0.0, 1.0, seconds)
	t.tween_callback(func() -> void: body.scale = full)
## The body in one flat colour for an instant. One colour for the whole game
static func flash(body: Node3D, c := Color(1, 1, 1, .85), seconds := .07) -> void:
	var k := StandardMaterial3D.new()
	k.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	k.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	k.albedo_color = c
	var l := body.find_children("*", "GeometryInstance3D", true, false)
	for o: GeometryInstance3D in l: o.material_overlay = k
	await body.get_tree().create_timer(seconds).timeout
	for o: Variant in l: if is_instance_valid(o) and o.material_overlay == k: o.material_overlay = null
## Camera shake that dies out, in metres. Offer a switch in the options: some people get sick
static func shake(c: Camera3D, much := .03, seconds := .22) -> void:
	var t := c.create_tween()
	t.tween_method(func(u: float) -> void:
		var k := much * (1.0 - u) * (1.0 - u)
		c.h_offset = k * sin(u * 47.0)
		c.v_offset = k * sin(u * 61.0 + 1.3), 0.0, 1.0, seconds)
	t.tween_callback(func() -> void:
		c.h_offset = 0.0
		c.v_offset = 0.0)
## A puff of little cubes, for steps (4), landings (14) and blows. cube: half of the cubes of the scene
static func dust(into: Node3D, at: Vector3, n := 8, c := Color(.62, .58, .52), cube := .02, force := .7) -> void:
	var p := CPUParticles3D.new()
	var b := BoxMesh.new()
	b.size = Vector3.ONE * cube
	var k := StandardMaterial3D.new()
	k.albedo_color = c
	k.roughness = 1.0
	b.material = k
	p.mesh = b
	p.amount = n
	p.lifetime = .5
	p.one_shot = true
	p.explosiveness = 1.0
	p.direction = Vector3.UP
	p.spread = 75.0
	p.gravity = Vector3(0, -2.2, 0)
	p.initial_velocity_min = force * .5
	p.initial_velocity_max = force
	p.scale_amount_min = .6
	p.scale_amount_max = 1.4
	var fade := Curve.new()
	fade.add_point(Vector2(0, 1))
	fade.add_point(Vector2(1, 0))
	p.scale_amount_curve = fade
	p.position = at
	into.add_child(p)
	p.emitting = true
	p.finished.connect(p.queue_free)
