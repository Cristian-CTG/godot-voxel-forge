//! The paint of a drawing. Nothing is unwrapped by hand: each pixel of the picture knows its place on the body, and here it is decided what is painted there.

use crate::gltf::Picture;
use crate::json::Json;
use crate::maths::*;
use crate::piece::*;
use crate::space::*;
use crate::wrap::row;

type P2 = [f32; 2];
fn step(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}
/// Soft noise in space, from 0 to 1
fn noise(p: V3, size: f32, seed: usize) -> f32 {
    let q = p.map(|v| f64::from(v) / f64::from(size) + seed as f64 * 17.31);
    let i = q.map(f64::floor);
    let f: V3 = std::array::from_fn(|k| { let f = (q[k] - i[k]) as f32; f * f * (3.0 - 2.0 * f) });
    (0..8).map(|k| {
        let o = [k & 1, k >> 1 & 1, k >> 2];
        let c: [i64; 3] = std::array::from_fn(|a| i[a] as i64 + o[a]);
        let h = (c[0].wrapping_mul(73_856_093) ^ c[1].wrapping_mul(19_349_663) ^ c[2].wrapping_mul(83_492_791)) & 0xFF_FFFF;
        let h = (h * 1_103_515_245 + 12345 & 0x7FFF_FFFF) as f32 / 0x7FFF_FFFF as f32;
        h * (0..3).map(|a| if o[a] == 1 { f[a] } else { 1.0 - f[a] }).product::<f32>()
    }).sum()
}
/// Distance to a stroke, and how far along it, from 0 to 1
fn stroke(p: P2, l: &[P2]) -> (f32, f32) {
    let long = |a: P2, b: P2| (b[0] - a[0]).hypot(b[1] - a[1]);
    let all: f32 = l.windows(2).map(|s| long(s[0], s[1])).sum::<f32>().max(1e-9);
    let (mut best, mut along, mut done) = (9.0, 0.0, 0.0);
    for s in l.windows(2) {
        let (d, n) = ([s[1][0] - s[0][0], s[1][1] - s[0][1]], long(s[0], s[1]));
        let t = (((p[0] - s[0][0]) * d[0] + (p[1] - s[0][1]) * d[1]) / (n * n).max(1e-12)).clamp(0.0, 1.0);
        let far = long(p, [s[0][0] + d[0] * t, s[0][1] + d[1] * t]);
        if far < best {
            (best, along) = (far, (done + t * n) / all);
        }
        done += n;
    }
    (best, along)
}
/// Metres from the edge of a shape: + is inside
fn inside(p: P2, l: &[P2]) -> f32 {
    let (mut odd, mut far) = (false, 9.0f32);
    for (i, a) in l.iter().enumerate() {
        let b = l[(i + 1) % l.len()];
        odd ^= (a[1] > p[1]) != (b[1] > p[1]) && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0];
        far = far.min(stroke(p, &[*a, b]).0);
    }
    if odd { far } else { -far }
}

/// What a pixel of the drawing is
struct Dot {
    x: usize,
    y: usize,
    p: V3, // here f looks forward, as it is written in the piece
    n: V3,
    flat: V3, // where its whole face looks
    size: f32, // metres of a pixel here
    part: usize, // among those of all the bodies
    kind: usize,
}
impl Dot {
    /// Across, up, and how much it looks at you. both: the left half is a mirror of the right one, and it is painted once
    fn seen(&self, view: usize, both: bool) -> (P2, f32) {
        let s = if both && self.p[0] < 0.0 { -1.0 } else { 1.0 };
        let (p, n) = ([self.p[0] * s, self.p[1], self.p[2]], [self.n[0] * s, self.n[1], self.n[2]]);
        let (a, u, z, k) = [(0, 2, 1, 1.0), (0, 2, 1, -1.0), (1, 2, 0, 1.0), (1, 2, 0, -1.0), (0, 1, 2, 1.0)][view.min(4)];
        ([p[a], p[u]], n[z] * k)
    }
}
fn mix(a: V3, b: V3, k: f32) -> V3 {
    lerp(a, b, k)
}

enum Act {
    Patch(usize, Vec<P2>, V3, bool),
    Band(Stripe),
    Blush(usize, P2, P2, V3, f32, bool),
    Freckles(usize, Vec<V3>, V3),
    Line(usize, Vec<P2>, f32, bool),
}
struct Spot {
    kind: usize,
    at: V3,
    wide: f32,
    k: usize,
    much: f32, // or the way of its strokes
}

pub struct Paints {
    pub inks: Vec<V3>, // from 0 to 1
    pub ink: usize,
    pub plain: Vec<usize>,
    pub glow: Vec<f32>,
}

/// uv: in pixels, for each body, face and corner
pub fn bake(j: &Json, c: &Paints, bodies: &[Body], uv: &[Vec<Vec<P2>>], size: usize) -> Result<Vec<Picture>, String> {
    let (ink, contact) = (c.inks[c.ink], num(j.need("contact")?)?.clamp(0.0, 0.05));
    let first: Vec<usize> = bodies.iter().scan(0, |s, b| { let k = *s; *s += b.names.len(); Some(k) }).collect();
    let names: Vec<&str> = bodies.iter().flat_map(|b| b.names.iter().map(String::as_str)).collect();
    let swing: Vec<usize> = bodies.iter().flat_map(|b| b.swing.iter().copied()).collect();
    let own: Vec<usize> = bodies.iter().enumerate().flat_map(|(i, b)| vec![if b.off { i + 1 } else { 0 }; b.names.len()]).collect();
    let edge: Vec<f32> = bodies.iter().flat_map(|b| b.edge.iter().copied()).collect();
    let facet: Vec<f32> = bodies.iter().flat_map(|b| b.facet.iter().copied()).collect();
    let rims = Tree::new(bodies.iter().zip(&first).flat_map(|(b, k)| b.edges().into_iter().map(move |([p, q], part)| ([flip(p), flip(q), flip(q)], (part + k) as u32))).collect());
    let same = j.need("same")?.list()?.iter().map(words).collect::<Result<Vec<_>, _>>()?;
    let n = names.len();
    // between which parts there is a line where they touch
    let touch: Vec<bool> = (0..n * n).map(|i| { let (a, b) = (i / n, i % n); a != b && own[a] == own[b] && swing[a] == swing[b] && !same.iter().any(|s| [a, b].iter().all(|k| s.iter().any(|m| m == names[*k]))) }).collect();
    let lit = words(j.need("lit")?)?;
    let free: Vec<bool> = names.iter().map(|k| lit.iter().any(|l| l == k)).collect();
    let here = |l: &Json| -> Result<Vec<bool>, String> { let l = words(l)?; Ok(names.iter().map(|k| l.iter().any(|p| p == k)).collect()) };
    let tint = |v: &Json| many::<3>(v).map(|c| c.map(|v| v / 255.0));
    let line = |v: &Json| v.list()?.iter().map(many::<2>).collect::<Result<Vec<_>, String>>();
    let ink_of = |v: &Json| whole(v).and_then(|i| c.inks.get(i).copied().ok_or("a colour that is not there".into()));
    let each = |k: &str| j.need(k).and_then(Json::list);

    // in the order in which a brush would do it: first what the cloth is, then dirt, then the face and the strokes
    let (mut under, mut over): (Vec<(Vec<bool>, Act)>, Vec<(Vec<bool>, Act)>) = (vec![], vec![]);
    for a in each("patches")? {
        let [n, v, e, i, b] = a.list()? else { return Err("a patch has five things".into()) };
        under.push((here(n)?, Act::Patch(whole(v)?, line(e)?, ink_of(i)?, yes(b))));
    }
    for a in each("stripes")? {
        under.push((here(&a.list()?[0])?, Act::Band(stripe(a)?)));
    }
    for a in each("blush")? {
        let [n, v, m, r, i, k, b] = a.list()? else { return Err("a blush has seven things".into()) };
        over.push((here(n)?, Act::Blush(whole(v)?, many(m)?, many(r)?, tint(i)?, num(k)?, yes(b))));
    }
    for a in each("freckles")? {
        let [n, v, l, i] = a.list()? else { return Err("freckles have four things".into()) };
        over.push((here(n)?, Act::Freckles(whole(v)?, l.list()?.iter().map(many::<3>).collect::<Result<_, _>>()?, tint(i)?)));
    }
    let mut strokes = vec![];
    for a in each("strokes")? {
        let [n, v, l, w, b] = a.list()? else { return Err("a stroke has five things".into()) };
        strokes.push((here(n)?, Act::Line(whole(v)?, line(l)?, num(w)?, yes(b))));
    }
    let mut grain = vec![None; c.inks.len()];
    for a in each("grain")? {
        let [k, w] = a.list()? else { return Err("grain has two things".into()) };
        grain[whole(k)?.min(c.inks.len() - 1)] = Some(many::<3>(w)?);
    }
    let mut sheen = vec![0.0; c.inks.len()];
    for a in each("sheen")? {
        let [k, w]: [f32; 2] = many(a)?;
        sheen[(k as usize).min(c.inks.len() - 1)] = w;
    }

    // what each pixel is
    let (mut who, mut dots, mut soup) = (vec![u32::MAX; size * size], vec![], vec![]);
    for (i, b) in bodies.iter().enumerate() {
        let normals = b.normals(&b.v);
        for (f, uv) in b.f.iter().zip(&uv[i]) {
            let Some(part) = f.part.filter(|_| !c.plain.contains(&f.c)).map(|p| p + first[i]) else { continue };
            let flat = flip(unit(plane(&b.v, &f.q)));
            for t in cut(&b.v, &f.q) {
                let (a, p, n) = (t.map(|k| uv[k]), t.map(|k| flip(b.v[f.q[k]])), t.map(|k| flip(normals[f.q[k]])));
                soup.push((p, part as u32));
                let area = (a[1][0] - a[0][0]) * (a[2][1] - a[0][1]) - (a[2][0] - a[0][0]) * (a[1][1] - a[0][1]);
                if area.abs() < 1e-9 {
                    continue;
                }
                let size_here = (len(cross(sub(p[1], p[0]), sub(p[2], p[0]))) / area.abs()).sqrt();
                let ends = |k: usize| (a.iter().map(|p| p[k]).fold(f32::MAX, f32::min).max(0.0) as usize, (a.iter().map(|p| p[k]).fold(0.0, f32::max).ceil() as usize).min(size));
                let ((x0, x1), (y0, y1)) = (ends(0), ends(1));
                for y in y0..y1 {
                    for x in x0..x1 {
                        let q = [x as f32 + 0.5, y as f32 + 0.5];
                        let s: V3 = std::array::from_fn(|k| { let (u, v) = (a[(k + 1) % 3], a[(k + 2) % 3]); ((v[0] - u[0]) * (q[1] - u[1]) - (v[1] - u[1]) * (q[0] - u[0])) / area });
                        if s.iter().any(|v| *v < -0.001) {
                            continue;
                        }
                        let blend = |l: &[V3; 3]| add(add(mul(l[0], s[0]), mul(l[1], s[1])), mul(l[2], s[2]));
                        let d = Dot { x, y, p: blend(&p), n: unit(blend(&n)), flat, size: size_here, part, kind: f.c };
                        let at = &mut who[y * size + x];
                        if *at == u32::MAX {
                            *at = dots.len() as u32;
                            dots.push(d);
                        } else {
                            dots[*at as usize] = d;
                        }
                    }
                }
            }
        }
    }
    let groups: Vec<Option<Tree>> = share(bodies.len() + 1, |g| { let l: Vec<_> = soup.iter().filter(|t| own[t.1 as usize] == g).copied().collect(); (!l.is_empty()).then(|| Tree::new(l)) });

    // shade of what is over it: in few points, and then softened
    let ways: Vec<V3> = (0..18).map(|i| { let z = 1.0 - (i as f32 + 0.5) / 18.0 * 0.9; let (s, c) = (i as f32 * 2.4).sin_cos(); let r = (1.0 - z * z).sqrt(); [c * r, s * r, z] }).collect();
    let few: Vec<&Dot> = dots.iter().filter(|d| d.x % 4 == 0 && d.y % 4 == 0 && !free[d.part]).collect();
    let dark = share(few.len(), |i| {
        let d = few[i];
        let Some(t) = &groups[own[d.part]] else { return 0.0 };
        let u = side(d.n);
        let v = cross(d.n, u);
        let (mut hit, mut all) = (0.0, 0.0);
        for w in &ways {
            all += w[2];
            if let Some(f) = t.ray(add(d.p, mul(d.n, 0.003)), add(add(mul(u, w[0]), mul(v, w[1])), mul(d.n, w[2])), 0.07) {
                hit += w[2] * (1.0 - f / 0.07).sqrt();
            }
        }
        hit / all
    });
    let small = size.div_ceil(4);
    let (mut val, mut has) = (vec![0.0f32; small * small], vec![0.0f32; small * small]);
    for (d, v) in few.iter().zip(&dark) {
        (val[d.y / 4 * small + d.x / 4], has[d.y / 4 * small + d.x / 4]) = (*v, 1.0);
    }
    let sky = |d: &Dot| {
        let (mut v, mut h) = (0.0, 0.0);
        for y in (d.y.saturating_sub(7)).div_ceil(4)..=((d.y + 7) / 4).min(small - 1) {
            for x in (d.x.saturating_sub(7)).div_ceil(4)..=((d.x + 7) / 4).min(small - 1) {
                v += val[y * small + x];
                h += has[y * small + x];
            }
        }
        if h > 0.0 { v / h } else { 0.0 }
    };

    // dirt falls anywhere, and always in the same places
    let (mut spots, mut seed) = (vec![], 7u64);
    let mut luck = || { seed = seed.wrapping_add(0x9E37_79B9_7F4A_7C15); let z = (seed ^ seed >> 30).wrapping_mul(0xBF58_476D_1CE4_E5B9); ((z ^ z >> 27).wrapping_mul(0x94D0_49BB_1331_11EB) >> 40) as f32 / (1u64 << 24) as f32 };
    for a in each("dirt")? {
        let [kind, count]: [f32; 2] = many(a)?;
        let mine: Vec<&Dot> = dots.iter().filter(|d| d.kind == kind as usize).collect();
        for k in 0..if mine.is_empty() { 0 } else { (count as usize).min(2000) } {
            let d = mine[((luck() * mine.len() as f32) as usize).min(mine.len() - 1)];
            spots.push(Spot { kind: d.kind, at: d.p, wide: 0.012 + luck() * 0.022, k, much: if k % 3 > 0 { 0.26 + luck() * 0.22 } else { 0.4 + luck() * 0.7 } });
        }
    }
    let dirt = c.inks[whole(j.need("dirty")?)?.min(c.inks.len() - 1)];

    let done: Vec<[u8; 3]> = share(dots.len(), |i| {
        let d = &dots[i];
        let (p, mut line) = (d.p, 0.0f32);
        // the wash of the brush
        let mut col = mul(c.inks[d.kind], 1.0 + (noise(p, 0.09, 1) - 0.5) * 0.09 + (noise(p, 0.03, 2) - 0.5) * 0.05);
        if facet[d.part] > 0.0 {
            col = mul(col, 1.0 + facet[d.part] * (dot(d.flat, [-0.40, 0.45, 0.80]) + 0.35 * chance(mul(d.flat, 0.5), 5)));
        }
        let act = |a: &Act, col: &mut V3, line: &mut f32| match a {
            Act::Patch(v, edge, i, both) => {
                let (q, ahead) = d.seen(*v, *both);
                let far = if ahead > 0.1 { inside(q, edge) } else { -1.0 };
                *col = mix(*col, *i, step(-0.0007, 0.0007, far));
                *line = line.max(1.0 - step(0.0009, 0.0019, far.abs()));
            }
            Act::Band(s) => {
                let m = if s.both && p[0] < 0.0 { [-p[0], p[1], p[2]] } else { p };
                let t = dot(sub(m, s.from), s.way);
                let x = (t - s.lo) / (s.hi - s.lo);
                let all: f32 = s.bands.iter().map(|b| b.0).sum();
                let mut from = 0.0;
                for (i, (much, ink)) in s.bands.iter().enumerate() {
                    if x >= from / all && x < (from + much) / all {
                        *col = mul(c.inks[*ink], 1.0 + (noise(p, 0.05, 4) - 0.5) * 0.10);
                    }
                    from += much;
                    if i + 1 < s.bands.len() {
                        *line = line.max(0.6 * (1.0 - step(0.0006, 0.0014, (x - from / all).abs() * (s.hi - s.lo))));
                    }
                }
                *line = line.max(1.0 - step(0.0012, 0.0026, (t - s.lo).abs().min((t - s.hi).abs())));
            }
            Act::Blush(v, m, r, i, much, both) => {
                let (q, ahead) = d.seen(*v, *both);
                if ahead > 0.1 {
                    *col = mix(*col, *i, (-((q[0] - m[0]) / r[0]).powi(2) - ((q[1] - m[1]) / r[1]).powi(2)).exp() * much);
                }
            }
            Act::Freckles(v, l, i) => {
                let (q, ahead) = d.seen(*v, false);
                for [a, b, r] in l.iter().filter(|_| ahead > 0.1) {
                    let far = (q[0] - a).hypot(q[1] - b);
                    if far < r * 1.3 {
                        *col = mix(*col, *i, (1.0 - step(r * 0.6, r * 1.3, far)) * 0.55);
                    }
                }
            }
            Act::Line(v, l, half, both) => { // thick in the middle, thin at its ends
                let (q, ahead) = d.seen(*v, *both);
                if ahead > 0.12 {
                    let (far, t) = stroke(q, l);
                    let r = half * if l[0] == l[l.len() - 1] { 1.0 } else { (0.35 + 2.4 * t.min(1.0 - t)).clamp(0.0, 1.0) };
                    *line = line.max(1.0 - step(r - 0.0004, r + 0.0005, far));
                }
            }
        };
        let run = |l: &[(Vec<bool>, Act)], col: &mut V3, line: &mut f32| l.iter().filter(|a| a.0[d.part]).for_each(|a| act(&a.1, col, line));
        run(&under, &mut col, &mut line);
        for s in spots.iter().filter(|s| s.kind == d.kind) {
            let o = sub(p, s.at);
            if len(o) >= s.wide * 1.5 {
                continue;
            }
            let far = len(o) / s.wide + noise(p, 0.010, s.k) - 0.5;
            let much = if s.k % 3 > 0 { (1.0 - step(0.35, 1.0, far)) * s.much } else {
                let h = (o[2] * s.much.cos() + (o[0] + o[1]) * s.much.sin()) / 0.0042 + noise(p, 0.02, s.k) * 0.8;
                (1.0 - step(0.5, 0.9, far)) * (1.0 - step(0.18, 0.34, (h.rem_euclid(1.0) - 0.5).abs())) * 0.55
            };
            col = mix(col, dirt, much);
        }
        run(&over, &mut col, &mut line);
        if let Some(w) = grain[d.kind] { // hair, wood: lines along it
            let q = std::array::from_fn(|k| p[k] * w[k]);
            line = line.max((1.0 - step(0.014, 0.036, (noise(q, 0.0135, 9) - 0.5).abs() + 0.07 * (noise(q, 0.03, 3) - 0.35))) * 0.40);
            col = mul(col, 1.0 + (noise(q, 0.016, 8) - 0.5) * 0.26);
        }
        run(&strokes, &mut col, &mut line);
        if sheen[d.kind] > 0.0 { // light of the brush, with a hard edge
            col = mix(col, [1.0; 3], sheen[d.kind] * step(0.86, 0.90, dot(d.n, [-0.40, 0.45, 0.80]) + (noise(p, 0.02, 11) - 0.5) * 0.12));
        }
        if !free[d.part] {
            let much = step(0.30, 0.345, sky(d) + (noise(p, 0.02, 12) - 0.5) * 0.05);
            col = std::array::from_fn(|k| col[k] * (1.0 - much * [0.34, 0.32, 0.25][k]));
        }
        if edge[d.part] > 0.0 {
            // thinner than a pixel it would be a row of dashes
            let (half, soft) = ((edge[d.part] * 0.5).max(d.size * 0.75), (d.size * 0.4).clamp(0.0003, 0.0015));
            line = line.max(1.0 - step(half - soft, half + soft, rims.near(p, half + soft * 1.1, |o| o as usize == d.part)));
        }
        if let Some(t) = groups[own[d.part]].as_ref().filter(|_| contact > 0.0) {
            line = line.max(1.0 - step(contact * 0.84, contact * 1.29, t.near(p, contact * 1.3, |o| touch[d.part * n + o as usize])));
        }
        mix(col, ink, line).map(|v| (v.clamp(0.0, 1.0) * 255.0).round() as u8)
    });

    let shines = c.glow.iter().any(|g| *g > 0.0);
    let bytes = |v: V3| v.map(|v| (v.clamp(0.0, 1.0) * 255.0).round() as u8);
    let (mut rgb, mut glow) = (vec![[0u8; 3]; size * size], vec![[0u8; 3]; if shines { size * size } else { 0 }]);
    for (d, v) in dots.iter().zip(&done) {
        rgb[d.y * size + d.x] = *v;
        if shines {
            glow[d.y * size + d.x] = bytes(mul(c.inks[d.kind], c.glow[d.kind]));
        }
    }
    // the edges of each piece, a little further: no seam shows
    let mut edge: Vec<usize> = dots.iter().map(|d| d.y * size + d.x).filter(|i| around(*i, size).any(|k| who[k] == u32::MAX)).collect();
    for _ in 0..4 {
        let mut next = vec![];
        for i in edge {
            for k in around(i, size) {
                if who[k] == u32::MAX {
                    who[k] = 0;
                    rgb[k] = rgb[i];
                    if shines {
                        glow[k] = glow[i];
                    }
                    next.push(k);
                }
            }
        }
        edge = next;
    }
    for (k, &i) in c.plain.iter().enumerate() {
        for y in 0..row(size) {
            let at = y * size + k * size / 32;
            rgb[at..at + size / 32].fill(bytes(c.inks[i]));
            if shines {
                glow[at..at + size / 32].fill(bytes(mul(c.inks[i], c.glow[i])));
            }
        }
    }
    let mut out = vec![Picture { side: [size; 2], rgb: rgb.concat() }];
    if shines {
        let s = size / 4;
        out.push(Picture { side: [s; 2], rgb: (0..s * s).flat_map(|i| glow[(i / s * 4 + 2) * size + i % s * 4 + 2]).collect() });
    }
    Ok(out)
}
fn around(i: usize, side: usize) -> impl Iterator<Item = usize> {
    let (x, y) = (i % side, i / side);
    [(x > 0).then(|| i - 1), (x + 1 < side).then_some(i + 1), (y > 0).then(|| i - side), (y + 1 < side).then_some(i + side)].into_iter().flatten()
}
