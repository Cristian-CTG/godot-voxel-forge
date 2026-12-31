shader_type spatial;
// Steel floor plate with raised lozenges, polished where feet pass
varying flat vec2 dim;
varying flat float kind;
float h21(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float blur(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }
varying float up;
void vertex() { dim = vec2(mod(UV2.x, 1024.), UV2.y); kind = floor(UV2.x / 1024. + .001); up = normalize((MODEL_MATRIX * vec4(NORMAL, 0.)).xyz).y; }
void fragment() {
	vec2 c = floor(UV + .0005), q = mod(c, 8.);
	float fw = max(length(dFdx(UV)), length(dFdy(UV))), near = smoothstep(.9, .3, fw), one = h21(c + 7.);
	bool a = q.x < 4. && abs(q.x - q.y) < .5, b = q.x >= 4. && abs((q.x - 4.) - (7. - q.y)) < .5;
	float bar = a || b ? 1. : 0., wear = blur(c * .05 + 8.);
	float rust = step(.92 - COLOR.a * .5, blur(c * .10 + 5.) * .75 + h21(c + 5.) * .25) * (1. - bar * .6);
	vec3 col = COLOR.rgb * (.55 + one * .10 * near + bar * mix(.45, 1.15, wear) * near + (1. - near) * .25);
	col = mix(col, vec3(.10, .045, .024), rust);
	ALBEDO = col; METALLIC = .7 * (1. - rust); ROUGHNESS = mix(.62 - bar * .28 * near, .9, rust);
}
