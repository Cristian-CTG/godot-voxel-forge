shader_type spatial;
// Cubes of glass or stone, for the meshes of cubes.gd: lit steps, light seen through the edges and runes with light of their own.
// It is opaque: true transparency sorts badly in a body that moves, and costs more.
uniform float edge : hint_range(0.0, 1.0) = .55;
uniform float inner : hint_range(0.0, 1.0) = .30;
uniform float rune : hint_range(0.0, 8.0) = 1.6;
void fragment() {
	int f = int(COLOR.a * 31.0 + .5);
	vec4 d = vec4(UV.x, UV2.x - UV.x, UV.y, UV2.y - UV.y);
	vec4 on = vec4(float(f & 1), float((f >> 1) & 1), float((f >> 2) & 1), float((f >> 3) & 1));
	vec2 wide = max(fwidth(UV), vec2(.0001));
	vec4 w = wide.xxyy;
	vec4 l = (1.0 - smoothstep(vec4(.09) - w * .5, vec4(.09) + w, d)) * on;
	float line = max(max(l.x, l.y), max(l.z, l.w)) * clamp(1.6 - max(wide.x, wide.y) * 1.6, 0.0, 1.0);
	float side = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.0);
	vec3 c = COLOR.rgb;
	vec3 rim = c * 2.2 + vec3(.02, .03, .07);      // the edge is the same glass, with more light
	ALBEDO = mix(c, rim, line * edge);
	ROUGHNESS = .6;
	SPECULAR = .2;
	EMISSION = c * inner + rim * (line * edge * .35 + side * inner * .35) + c * rune * float(f >> 4);
}
