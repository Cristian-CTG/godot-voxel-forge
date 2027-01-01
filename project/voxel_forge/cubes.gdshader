shader_type spatial;
// Cubes of glass, for the meshes of cubes.gd: lit steps, clouds of light at different depths and runes with light of their own.
// It is opaque: true transparency sorts badly in a body that moves, and costs more. The depth is drawn inside, following the eye.
uniform float edge : hint_range(0.0, 1.0) = .70;
uniform float inner : hint_range(0.0, 1.0) = .20;
uniform float cloud : hint_range(0.0, 2.0) = .9;
uniform vec3 core : source_color = vec3(.62, .20, .86);
uniform float rune : hint_range(0.0, 8.0) = 1.5;
uniform vec3 tint = vec3(1.0);            // over every colour, without touching the piece
uniform float milk : hint_range(0.0, 1.0) = 0.0;      // light scattered inside the glass: paler and less vivid
uniform float crisp : hint_range(.02, .3) = .08;      // width of the edges, in cubes
uniform bool boxed = false;               // a piece made by simplify: its colours come from a drawing
uniform sampler2D drawing : source_color, filter_linear, repeat_disable;
varying vec2 p;
varying vec3 rest;
varying flat vec2 full;
varying flat vec3 au;
varying flat vec3 av;
varying flat vec3 an;
void vertex() {
	int a = int(UV2.x + .5);
	int b = int(UV2.y + .5);
	int d = (a >> 14) & 7;
	float g = ((a >> 17) & 1) > 0 ? .5 : 1.0;
	full = vec2(float(a & 127), float((a >> 7) & 127)) * g;
	p = boxed ? COLOR.rg * full : UV * g;
	an = vec3(d == 0 ? 1.0 : d == 1 ? -1.0 : 0.0, d == 2 ? 1.0 : d == 3 ? -1.0 : 0.0, d == 4 ? 1.0 : d == 5 ? -1.0 : 0.0);
	au = d < 2 ? vec3(0, 0, 1) : vec3(1, 0, 0);
	av = d == 2 || d == 3 ? vec3(0, 0, 1) : vec3(0, 1, 0);
	rest = (vec3(float(b & 255) - 128.0, float((b >> 8) & 255) - 64.0, float((b >> 16) & 255) - 128.0) + an * .5) * g + au * p.x + av * p.y;
}
float hash(vec3 q) {
	q = fract(q * .1031);
	q += dot(q, q.zyx + 31.32);
	return fract((q.x + q.y) * q.z);
}
float noise(vec3 q) {
	vec3 i = floor(q);
	vec3 f = fract(q);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
void fragment() {
	int f = int(COLOR.a * 31.0 + .5);
	vec4 d = vec4(p.x, full.x - p.x, p.y, full.y - p.y);
	vec4 on = vec4(float(f & 1), float((f >> 1) & 1), float((f >> 2) & 1), float((f >> 3) & 1));
	vec4 w = max(fwidth(p), vec2(.0001)).xxyy;
	float far = clamp(1.5 - max(w.x, w.z) * 1.4, 0.0, 1.0);
	vec4 l = (1.0 - smoothstep(vec4(crisp) - w * .5, vec4(crisp) + w, d)) * on;
	float line = max(max(l.x, l.y), max(l.z, l.w)) * far;
	vec4 h = exp(-d * 2.6) * on;
	float soft = max(max(h.x, h.y), max(h.z, h.w));
	// the eye, seen from the body at rest
	vec3 px = dFdx(VERTEX);
	vec3 py = dFdy(VERTEX);
	vec2 qx = dFdx(p);
	vec2 qy = dFdy(p);
	float s = sign(qx.x * qy.y - qx.y * qy.x);
	vec3 t = normalize((px * qy.y - py * qx.y) * s + vec3(1e-9));
	vec3 b = normalize((py * qx.x - px * qy.x) * s + vec3(1e-9));
	float nv = clamp(dot(NORMAL, VIEW), 0.05, 1.0);
	vec3 into = normalize(-au * dot(VIEW, t) * .7 - av * dot(VIEW, b) * .7 - an * max(nv, .45));
	float glow = 0.0;
	for (int i = 0; i < 4; i++) {
		vec3 q = rest + into * (.8 + float(i) * 1.7);
		glow += smoothstep(.52, .80, noise(q * .27 + vec3(7.3))) * (1.0 - float(i) * .2);
	}
	glow = min(glow * .55, 1.0) * cloud;
	float dark = smoothstep(.35, .75, noise((rest + into * 2.6) * .16));      // thicker glass
	vec4 ink = vec4(COLOR.rgb, float(f >> 4));
	if (boxed) {      // hard borders between its colours, but soft in one pixel of the screen: with the nearest colour they look like a saw
		vec2 many = vec2(textureSize(drawing, 0));
		vec2 at = UV * many;
		vec2 seam = floor(at + .5);
		ink = texture(drawing, (seam + clamp((at - seam) / max(fwidth(at), vec2(.0001)), -.5, .5)) / many);
		ink.a = clamp(ink.a * 2.0 - 1.0, 0.0, 1.0);
	}
	vec3 c = ink.rgb * tint;
	c = mix(c, vec3(dot(c, vec3(.3, .5, .2))) + vec3(.06, .05, .08), milk * min(dot(c, vec3(.3, .4, .3)) * 8.0, 1.0));
	float vivid = dot(c, vec3(.3, .4, .3));
	vec3 mist = mix(c * 1.7, core, .34) * min(vivid * 5.0, 1.0);
	vec3 rim = c * 1.9 + vec3(.05, .05, .10) * min(vivid * 8.0, 1.0);
	vec3 body = c * mix(1.12, .72, dark) + rim * soft * .13;
	float breath = .55 + .45 * noise(rest * .55 + vec3(3.1)) + soft * .25;      // the light of a rune is uneven, as if it came from inside
	ALBEDO = mix(mix(body, rim, line * edge), c * .6, ink.a);
	ROUGHNESS = .5;
	SPECULAR = .25;
	EMISSION = mix(body * inner + mist * glow * .42 + rim * (line * edge * .40 + pow(1.0 - nv, 3.0) * .10), mix(c, vec3(1), line * .35) * rune * breath * .62, ink.a);
}
