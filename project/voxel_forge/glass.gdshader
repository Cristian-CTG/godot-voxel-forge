shader_type spatial;
// Thick dirty glass, solid. Brighter near the filament (`from`..`to`, in metres of the piece); dirt covers it by voxels
#include "metal.gdshaderinc"
uniform float glow = 0.;
uniform vec3 light : source_color = vec3(1., .72, .38);
uniform vec3 from;
uniform vec3 to;
uniform float wide = .07;
uniform float dirt = .35;
uniform float burnt = 0.;
varying vec3 lp;
void vertex() { dim = UV2; kind = 0.; up = 0.; lp = VERTEX; }
void fragment() {
	vec2 c = floor(UV + .0005);
	float fw = max(length(dFdx(UV)), length(dFdy(UV))), near = smoothstep(.62, .2, fw), az = h21(c + 3.);
	vec3 way = to - from;
	float t = clamp(dot(lp - from, way) / max(dot(way, way), .0001), 0., 1.), d = length(lp - from - way * t);
	float spot = step(1. - dirt, blur(c * .22 + 9.) * .75 + az * .25), end = burnt * smoothstep(.13, .0, min(t, 1. - t));
	float hot = floor(exp(-d * d / (wide * wide)) * 7. + az * near) / 7.;
	vec3 g = vec3(.115, .125, .105) * (.8 + az * .35);
	g = mix(g, vec3(.060, .052, .038), spot * .75);
	g = mix(g, vec3(.02), end);
	ALBEDO = g; ROUGHNESS = mix(.12, .6, spot); SPECULAR = .6;
	EMISSION = light * glow * (.35 + hot * 1.5) * (1. - spot * .62) * (1. - end * .95);
}
