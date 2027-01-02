extends RefCounted
## The look of a drawing in Godot: flat paint and one tone of shade. For a .glb made with the soft tool in style toon, which says so in its material.
## The line of ink is part of the mesh, turned around: without hidden back faces everything would be black.
##   Toon.dress(node)                          once, after it is added or in _ready
##   Toon.dress(node, Color(.3, .3, .45))      a darker shade, for a mine or the night
const CODE := """shader_type spatial;
render_mode cull_back, specular_disabled, ambient_light_disabled;
uniform sampler2D paint : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D glow : source_color, hint_default_black, filter_linear_mipmap, repeat_disable;
uniform vec3 shade = vec3(.50, .50, .60);      // what is left of the colour where no light arrives
uniform float lit : hint_range(0, 1) = 0.0;      // 1 in a face: its shade is painted
void fragment() {
	ALBEDO = texture(paint, UV).rgb;
	EMISSION = ALBEDO * shade + texture(glow, UV).rgb;
}
void light() {
	float l = smoothstep(.17, .21, clamp(dot(NORMAL, LIGHT), 0.0, 1.0) * ATTENUATION);
	DIFFUSE_LIGHT += mix(l, 1.0, lit) * LIGHT_COLOR / PI * (1.0 - shade);
}
"""
static var _shader: Shader


static func is_toon(m: Material) -> bool:
	return m != null and m.get_meta("extras", {}) is Dictionary and (m.get_meta("extras", {}) as Dictionary).has("toon")


## Gives the look to every drawing under this node. Returns how many surfaces
static func dress(root: Node, shade: Variant = null) -> int:
	if _shader == null:
		_shader = Shader.new()
		_shader.code = CODE
	var n := 0
	var all: Array[Node] = root.find_children("*", "MeshInstance3D", true, false)
	if root is MeshInstance3D: all.append(root)
	for m: MeshInstance3D in all:
		for i in m.mesh.get_surface_count() if m.mesh else 0:
			var old := m.mesh.surface_get_material(i)
			if not is_toon(old) or not old is BaseMaterial3D: continue
			var t := ShaderMaterial.new()
			t.shader = _shader
			t.set_meta("extras", old.get_meta("extras"))
			var tone: Array = old.get_meta("extras").toon
			t.set_shader_parameter("shade", Vector3(shade.r, shade.g, shade.b) if shade is Color else Vector3(tone[0], tone[1], tone[2]))
			t.set_shader_parameter("paint", (old as BaseMaterial3D).albedo_texture)
			if (old as BaseMaterial3D).emission_texture: t.set_shader_parameter("glow", (old as BaseMaterial3D).emission_texture)
			var of_mesh: Variant = m.mesh.get_meta("extras", {})
			t.set_shader_parameter("lit", 1.0 if of_mesh is Dictionary and of_mesh.get("lit", false) else 0.0)
			m.set_surface_override_material(i, t)
			n += 1
	return n
