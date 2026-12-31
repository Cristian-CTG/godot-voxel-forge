shader_type spatial;
// Old concrete: large damp stains, streaks that run down, chips and a little rust. COLOR alpha = how neglected
varying flat vec2 dim;
varying flat float kind;
float h21(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float blur(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }
varying float up;
void vertex() { dim = vec2(mod(UV2.x, 1024.), UV2.y); kind = floor(UV2.x / 1024. + .001); up = normalize((MODEL_MATRIX * vec4(NORMAL, 0.)).xyz).y; }
void fragment() {
	vec2 c = floor(UV + .0005), f = abs(fract(UV + .0005) - .5);
	float fw = max(length(dFdx(UV)), length(dFdy(UV))), near = smoothstep(.62, .2, fw), one = mix(.5, h21(c + 7.), near), old = COLOR.a;
	float cloud = blur(c * .028 + 3.) * .6 + blur(c * .08 + 17.) * .3 + h21(c + 2.) * .1;
	float run = up > .5 ? 0. : blur(c * vec2(.26, .014) + 40.) * .75 + blur(c * vec2(.56, .03) + 9.) * .25;
	vec3 col = COLOR.rgb * (.80 + cloud * .34 + (one - .5) * .10);
	col *= 1. - smoothstep(.62 - old * .22, .80, run) * .42;
	float chip = step(.965 - old * .10, blur(c * .13 + 77.) * .8 + h21(floor(c * .5) + 5.) * .28);
	col = mix(col, COLOR.rgb * .52, chip * .8);
	float rust = smoothstep(.80 - old * .16, .90, blur(c * vec2(.10, .022) + 130.)) * step(up, .5);
	col = mix(col, vec3(.17, .075, .035), rust * .55);
	float wet = smoothstep(.66, .80, blur(c * .031 + 60.)) * step(.5, up);
	col *= 1. - wet * .45;
	col *= 1. - max(smoothstep(.40, .5, f.x), smoothstep(.40, .5, f.y)) * .07 * near;
	ALBEDO = col; ROUGHNESS = mix(.92, .34, wet); SPECULAR = .4;
}
