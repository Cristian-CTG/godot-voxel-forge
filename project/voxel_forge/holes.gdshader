shader_type spatial;
// Perforated sheet: a 2 x 2 voxel hole every 4. From afar it turns solid and darker, so it does not shimmer
render_mode cull_back;
#include "metal.gdshaderinc"
void vertex() { dim = UV2; kind = 0.; up = normalize((MODEL_MATRIX * vec4(NORMAL, 0.)).xyz).y; }
void fragment() {
	float fw = max(length(dFdx(UV)), length(dFdy(UV)));
	vec2 c = floor(UV + .0005), q = mod(c, 4.);
	bool edge = min(min(c.x, c.y), min(dim.x - 1. - c.x, dim.y - 1. - c.y)) < .8;
	bool hole = q.x > .5 && q.x < 2.5 && q.y > .5 && q.y < 2.5 && !edge;
	if (hole && fw < 1.9) discard;
	vec3 col; float ru, me; vec2 lean;
	iron(UV, COLOR, fw, col, ru, me, lean);
	ALBEDO = col * (fw < 1.9 ? 1. : .72); ROUGHNESS = ru; METALLIC = me;
}
