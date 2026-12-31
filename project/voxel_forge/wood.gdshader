shader_type spatial;
// Planks: the grain follows the long side of each face. Kind 1 draws the holes of a tool board
varying flat vec2 dim;
varying flat float kind;
float h21(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float blur(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }
varying float up;
void vertex() { dim = vec2(mod(UV2.x, 1024.), UV2.y); kind = floor(UV2.x / 1024. + .001); up = normalize((MODEL_MATRIX * vec4(NORMAL, 0.)).xyz).y; }
void fragment() {
	vec2 c = floor(UV + .0005), f = abs(fract(UV + .0005) - .5), g = dim.x > dim.y ? c : c.yx;
	float fw = max(length(dFdx(UV)), length(dFdy(UV))), near = smoothstep(.62, .2, fw), old = COLOR.a;
	float strand = h21(vec2(g.y, 5. + floor((g.x + 40. * h21(vec2(g.y, 3.))) / 19.))), vein = blur(g * vec2(.07, .8) + 11.);
	vec3 col = COLOR.rgb * (.72 + vein * .36 + (strand - .5) * .26 * mix(.4, 1., near));
	col *= 1. - smoothstep(.70 - old * .25, .85, blur(c * .16 + 31.)) * .55;
	col *= 1. - max(smoothstep(.38, .5, f.x), smoothstep(.38, .5, f.y)) * .10 * near;
	if (kind > .5) { vec2 q = mod(c, 5.); if (q.x < 1. && q.y < 1.) col = mix(col, vec3(.012), mix(.3, .92, near)); }
	ALBEDO = col; ROUGHNESS = .78 - vein * .16; SPECULAR = .3;
}
