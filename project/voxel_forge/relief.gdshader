shader_type spatial;
// A drawing with height on a flat face, in two triangles: what is small and lies on a surface (bolt heads, ribs, plates, slots).
// Each cell of `heights` is a voxel and its red is how many levels it rises; 0 is nothing, and the face below is seen.
// The steps between levels lean the normal as a real edge would, so light and rust behave as in the modelled version.
render_mode cull_back;
#include "metal.gdshaderinc"
uniform sampler2D heights : filter_nearest, repeat_disable;
varying flat vec2 from;
void vertex() {
	dim = vec2(mod(UV2.x, 1024.), mod(UV2.y, 1024.)); kind = floor(UV2.x / 1024. + .001);
	from = floor(UV2.y / 1024. + .001) * vec2(37., 11.);
	up = normalize((MODEL_MATRIX * vec4(NORMAL, 0.)).xyz).y;
}
float high(vec2 c) {
	if (c.x < 0. || c.y < 0. || c.x >= dim.x || c.y >= dim.y) return 0.;
	return floor(texelFetch(heights, ivec2(c), 0).r * 255. + .5);
}
void fragment() {
	float fw = max(length(dFdx(UV)), length(dFdy(UV)));
	vec2 at = UV - from + .0005, c = floor(at), f = fract(at) - .5;
	float h = high(c);
	if (h < .5) discard;
	vec3 col; float ru, me; vec2 lean;
	iron(UV, COLOR, fw, col, ru, me, lean);
	// each side of the cell: a lower neighbour makes an edge that leans out, a higher one leaves a dark corner
	vec4 d = vec4(high(c + vec2(1., 0.)), high(c - vec2(1., 0.)), high(c + vec2(0., 1.)), high(c - vec2(0., 1.))) - h;
	vec4 near = smoothstep(.22, .5, vec4(f.x, -f.x, f.y, -f.y));
	vec4 drop = clamp(-d, 0., 2.) * near, rise = clamp(d, 0., 2.) * near;
	vec2 g = vec2(drop.x - drop.y, drop.z - drop.w) * .55;
	float soft = smoothstep(2.6, .9, fw);      // from afar the edges would shimmer: they fade, and the tone stays
	col *= 1. + (h - 1.) * .05;
	col *= 1. - max(max(rise.x, rise.y), max(rise.z, rise.w)) * .35 * soft;
	col *= 1. + max(max(drop.x, drop.y), max(drop.z, drop.w)) * .10 * soft;
	ALBEDO = col; ROUGHNESS = ru; METALLIC = me; SPECULAR = kind > 1.5 && kind < 2.5 ? .3 : .5;
	vec3 px = dFdx(VERTEX), py = dFdy(VERTEX);
	vec2 ux = dFdx(UV), uy = dFdy(UV);
	float det = ux.x * uy.y - ux.y * uy.x;
	vec3 t = (px * uy.y - py * ux.y) * sign(det), b = (py * ux.x - px * uy.x) * sign(det);
	vec3 n = normalize(NORMAL + vec3(lean, 0.));
	if (length(t) > 1e-9 && length(b) > 1e-9) n = normalize(n + (normalize(t) * g.x + normalize(b) * g.y) * soft);
	NORMAL = n;
}
