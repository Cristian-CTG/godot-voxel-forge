shader_type spatial;
// Matte cubes for the meshes of cubes.gd: cloth, leather, skin, hair and paint. Each cube has its own tone, and dirt and rust fall in patches of whole cubes.
// All of it is drawn here, from `wear` in cubes.gd: painted cube by cube, the same stains would break the faces in thousands of triangles.
uniform vec3 dirt : source_color = vec3(.23, .165, .14);
uniform vec3 rust : source_color = vec3(.55, .30, .15);
uniform float amount : hint_range(0.0, 2.0) = 1.0;     // over every stain
uniform float tones : hint_range(0.0, 2.0) = 1.0;      // over every difference of tone
uniform float seam : hint_range(0.0, .5) = .07;        // dark line between cubes
uniform float edge : hint_range(0.0, 1.0) = .22;       // light on the edges of the steps
uniform float patch_size : hint_range(1.0, 20.0) = 3.4;      // of the stains, in cubes
uniform float corner : hint_range(0.0, 1.0) = .5;     // shade where another cube rises
uniform float glow : hint_range(0.0, 8.0) = 1.6;       // colours with alpha over 1
uniform bool boxed = false;       // a piece made by simplify: colours, stains and corners come in its drawing
uniform sampler2D drawing : source_color, filter_linear, repeat_disable;
varying vec2 p;
varying vec3 rest;
varying flat vec2 full;
varying flat vec3 au;
varying flat vec3 av;
varying flat int old;
varying flat ivec2 wall;
void vertex() {
	int a = int(UV2.x + .5);
	int b = int(UV2.y + .5);
	int d = (a >> 14) & 7;
	float g = ((a >> 17) & 1) > 0 ? .5 : 1.0;
	old = (a >> 18) & 63;
	full = vec2(float(a & 127), float((a >> 7) & 127)) * g;
	wall = ivec2(UV / 256.0);
	p = boxed ? COLOR.rg * full : (UV - vec2(wall) * 256.0) * g;
	vec3 an = vec3(d == 0 ? 1.0 : d == 1 ? -1.0 : 0.0, d == 2 ? 1.0 : d == 3 ? -1.0 : 0.0, d == 4 ? 1.0 : d == 5 ? -1.0 : 0.0);
	au = d < 2 ? vec3(0, 0, 1) : vec3(1, 0, 0);
	av = d == 2 || d == 3 ? vec3(0, 0, 1) : vec3(0, 1, 0);
	// a little inside the cube, so that its faces agree about which cube it is
	rest = (vec3(float(b & 255) - 128.0, float((b >> 8) & 255) - 64.0, float((b >> 16) & 255) - 128.0) + .5 * (vec3(1.0) - au - av) + an * .25) * g + au * p.x + av * p.y;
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
	vec2 w = max(fwidth(p), vec2(.0001));
	float near = clamp(1.6 - max(w.x, w.y) * 1.6, 0.0, 1.0);      // from afar a cube is smaller than a pixel: only its average stays, or it would flicker
	vec3 cube = floor(rest + .001);
	vec3 half_cube = floor(rest * 2.0 + .001);
	float stains = float(old & 7) / 7.0 * amount;
	float tone = float((old >> 3) & 3) / 3.0 * tones;
	vec3 c = COLOR.rgb;
	float lit = float(f >> 4);
	if (boxed) {      // hard borders between its colours, soft in one pixel of the screen
		vec2 many = vec2(textureSize(drawing, 0));
		vec2 at = UV * many;
		vec2 border = floor(at + .5);
		vec4 ink = texture(drawing, (border + clamp((at - border) / max(fwidth(at), vec2(.0001)), -.5, .5)) / many);
		c = ink.rgb;
		lit = clamp(ink.a * 2.0 - 1.0, 0.0, 1.0);
	}
	c *= 1.0 + (hash(cube + 3.7) * .7 + hash(half_cube + 9.1) * .3 - .5) * .62 * tone * near;
	if (stains > 0.0) {
		float big = noise(cube / patch_size + 11.0) * .84 + hash(cube + 5.3) * .10 + hash(half_cube + 5.3) * .06;
		float other = noise(cube / patch_size * 1.15 + 47.0) * .84 + hash(cube + 1.9) * .10 + hash(half_cube + 1.9) * .06;
		float limit = mix(.86, .42, stains);
		float soft = mix(.18, .015, near);
		bool iron = (old >> 5) > 0;
		float a = smoothstep(limit - soft, limit + soft, big);
		float b = smoothstep(limit - soft, limit + soft, other + (iron ? .07 : -.05));
		float speck = step(1.0 - .07 * stains, hash(half_cube + 21.0)) * near;
		c = mix(c, rust * (.8 + .4 * hash(cube)), b * .78);
		c = mix(c, dirt * (.8 + .4 * hash(cube + 2.0)), max(a, speck) * .82);
	}
	vec2 q = abs(fract(p + .5) - .5);      // distance to the nearest seam
	vec2 thin = 1.0 - smoothstep(vec2(.02), vec2(.05) + w, q);
	if (tone > 0.0) c *= 1.0 - max(thin.x, thin.y) * seam * near;
	vec4 d = vec4(p.x, full.x - p.x, p.y, full.y - p.y);
	vec4 on = vec4(float(f & 1), float((f >> 1) & 1), float((f >> 2) & 1), float((f >> 3) & 1));
	vec4 l = (1.0 - smoothstep(vec4(.06), vec4(.10) + w.xxyy, d)) * on;
	c *= 1.0 + max(max(l.x, l.y), max(l.z, l.w)) * edge * near;
	vec4 in_corner = vec4(float(wall.x & 1), float((wall.x >> 1) & 1), float(wall.y & 1), float((wall.y >> 1) & 1));
	vec4 shade = exp(-d * 1.5) * in_corner;
	c *= 1.0 - corner * (1.0 - (1.0 - shade.x) * (1.0 - shade.y) * (1.0 - shade.z) * (1.0 - shade.w));
	ALBEDO = c;
	ROUGHNESS = .9;
	SPECULAR = .2;
	EMISSION = lit * (boxed ? c : COLOR.rgb) * glow;
}
