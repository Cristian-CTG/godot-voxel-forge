shader_type spatial;
// Objects baked by bake.gd: the same metal, but colour, kind and round shape of every voxel come from a texture, so one face covers many
#include "metal.gdshaderinc"
uniform sampler2D color_map : source_color, filter_nearest;
uniform sampler2D shape_map : filter_nearest;
uniform float reach = .022;      // metres off the skin where shadows are asked, so a round shape does not shade its own steps
void vertex() { dim = vec2(900.); }
void fragment() {
	vec4 c = texture(color_map, UV);
	float code = floor(c.a * 255. + .5);
	kind = floor(code / 64.);
	vec2 n = texture(shape_map, UV).xy * 2. - 1.;
	vec3 round_ = normalize(TANGENT * n.x + BINORMAL * n.y + NORMAL * sqrt(max(.02, 1. - dot(n, n))));
	up = (INV_VIEW_MATRIX * vec4(round_, 0.)).y;
	vec3 col; float ru, me; vec2 lean;
	iron(UV2, vec4(c.rgb, mod(code, 64.) / 63.), max(length(dFdx(UV2)), length(dFdy(UV2))), col, ru, me, lean);
	ALBEDO = col; ROUGHNESS = ru; METALLIC = me; SPECULAR = kind > 1.5 && kind < 2.5 ? .3 : .5;
	LIGHT_VERTEX = VERTEX + round_ * reach;
	NORMAL = normalize(round_ + vec3(lean, 0.));
}
