shader_type spatial;
#include "metal.gdshaderinc"
varying vec3 wn;
void vertex() { dim = vec2(mod(UV2.x, 1024.), UV2.y); kind = floor(UV2.x / 1024. + .001); wn = (MODEL_MATRIX * vec4(NORMAL, 0.)).xyz; up = normalize(wn).y; }
void fragment() {
	vec3 col; float ru, me; vec2 lean;
	iron(UV, COLOR, max(length(dFdx(UV)), length(dFdy(UV))), col, ru, me, lean);
	ALBEDO = col; ROUGHNESS = ru; METALLIC = me; SPECULAR = kind > 1.5 && kind < 2.5 ? .3 : .5;
	NORMAL = normalize(NORMAL + vec3(lean, 0.));
}
