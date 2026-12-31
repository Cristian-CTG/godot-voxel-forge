// Worn painted metal, drawn in voxels on each face: chips, rust, drips, dust and bare edges. Works in any direction and needs no texture
varying flat vec2 dim;
varying flat float kind;
varying float up;
float h21(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float blur(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }
float hide(vec2 c) { return blur(c * vec2(.10, .15) + 5.) * .66 + blur(c * .33 + 31.) * .24 + h21(c + 5.) * .10; }
void iron(vec2 uv, vec4 tint, float fw, out vec3 col, out float ru, out float me, out vec2 lean) {
	vec2 c = floor(uv + .0005), f = fract(uv + .0005) - .5;
	float near = smoothstep(.62, .2, fw), az = h21(c + 7.), one = mix(.5, floor(az * 4.) / 3., near);
	col = tint.rgb * (.90 + one * .14);
	lean = vec2(0.);
	vec2 e = smoothstep(.36, .5, abs(f));
	if (kind > 1.5 && kind < 2.5) { me = 0.; ru = .72; col *= .90 + one * .16;
		float stain = smoothstep(.50, .74, blur(c * .17 + 23.) * .8 + h21(c + 3.) * .2) * tint.a;      // cloth and rubber get dirty where metal rusts
		col = mix(col, col * .45 + vec3(.012, .008, .005), stain * .8); }
	else {
		vec2 k = mod(c, 37.), far = dim - 1. - floor(uv - floor(uv / 37.) * 37.);
		float low = clamp(-up, 0., 1.);
		float need = .90 - tint.a * .50 - low * .04, skin = hide(c);
		if (kind > .5) need += .13;
		if (kind > 2.5) need = 2.;
		float bare = step(need, skin), deep = step(need + .09, skin), lip = step(need - .025, skin) * (1. - bare), run = 0.;
		float col_id = h21(vec2(c.x, 4.));
		if (near > .05 && bare < .5 && col_id > .5 && kind < .5) for (int i = 1; i < 4; i++) {
			if (run > 0. || float(i * 4) > 2. + col_id * 13.) break;
			run = step(need + .015, hide(c + vec2(0., float(i * 4)))) * (1. - float(i) * .2);
		}
		col *= 1. - step(.56, blur(c * vec2(.21, .07) + 120.)) * .20 * step(kind, 2.);
		col = mix(col, col * 1.3 + .012, lip * near);
		col = mix(col, mix(col, vec3(.10, .042, .022), .6), run * (1. - bare));
		col = mix(col, mix(vec3(.070, .027, .014), vec3(.120, .048, .024), floor(h21(c + 19.) * 3.) / 2.), bare);
		col = mix(col, vec3(.055, .044, .040) * (.8 + one * .5), deep);
		float worn = max(bare, run * .6);
		me = mix(kind > .5 && kind < 1.5 ? .75 : .22, 0., worn);
		ru = mix((kind > .5 && kind < 1.5 ? .34 : .36) + az * .12, .87, worn);
		float dust = up > .72 && kind < 2. ? step(.6, blur(c * .16 + 14.) * .8 + az * .2) : 0.;
		col = mix(col, vec3(.20, .19, .17), dust * .05); ru = mix(ru, .85, dust * .3);
		col *= mix(1., .62, floor(smoothstep(.1, 1., low) * 4.) / 4.);
		col *= 1. + max(e.x, e.y) * .5 * near * step(.5, kind) * step(kind, 1.5);
	}
	float soft = step(1.5, kind) * step(kind, 2.5);      // cloth, skin and rubber: a softer edge between voxels
	col *= 1. - max(e.x, e.y) * mix(.15, .12, soft) * near;
	lean = sign(f) * e * .10 * near + (vec2(az, h21(c + 41.)) - .5) * .06 * near;
	lean *= 1. - soft * .4;
}
