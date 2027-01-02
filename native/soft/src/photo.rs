//! Photos with the processor only: no window, no graphics card. A drawing in two tones, and low poly with soft light.

use crate::gltf::Picture;
use crate::maths::*;
use crate::motion::Rig;
use crate::piece::{Solid, Weights};
use crate::space::*;

const MAP: usize = 1024;
pub struct Tri {
    p: [V3; 3],
    n: [V3; 3],
    uv: [[f32; 2]; 3],
    shade: V3,
    lit: bool,
    ink: bool,
}
pub struct Shot {
    pub set: usize, // which triangles
    pub turn: f32,  // degrees: 0 the front, 90 its left
    pub up: f32,
    pub mid: V3,
    pub tall: f32,
}

/// Where a point goes with its bones
pub fn bent(rig: &Rig, now: &[Place], p: V3, w: &Weights) -> V3 {
    w.iter().fold([0.0; 3], |s, (b, k)| add(s, mul(now[*b].of(sub(p, rig.bones[*b].at)), *k)))
}
pub fn posed(solids: &[Solid], rig: &Rig, now: Option<&[Place]>, look: &str, bare: bool) -> Vec<Tri> {
    let mut out = vec![];
    for o in solids.iter().filter(|o| !(bare && o.off)) {
        let shape = o.shapes.iter().find(|s| s.0 == look);
        let at: Vec<(V3, V3)> = (0..o.at.len()).map(|i| {
            let p = shape.map_or(o.at[i], |s| add(o.at[i], s.1[i]));
            match now {
                Some(now) if !rig.bones.is_empty() => (bent(rig, now, p, &o.w[i]), unit(o.w[i].iter().fold([0.0; 3], |s, (b, k)| add(s, mul(q_turn(now[*b].turn, o.n[i]), *k))))),
                _ => (p, o.n[i]),
            }
        }).collect();
        out.extend(o.tris.iter().zip(&o.ink).map(|(t, ink)| { let t = t.map(|i| i as usize); Tri { p: t.map(|i| at[i].0), n: t.map(|i| at[i].1), uv: t.map(|i| o.uv[i]), shade: t.map(|i| o.shade[i]), lit: o.name == "face", ink: *ink } }));
    }
    out
}

struct View {
    right: V3,
    up: V3,
    back: V3,
    mid: V3,
    k: f32,
}
impl View {
    fn new(back: V3, mid: V3, k: f32) -> Self {
        let right = unit(if back[2].abs() > 0.999 { [1.0, 0.0, 0.0] } else { cross([0.0, 0.0, 1.0], back) });
        Self { right, up: cross(back, right), back, mid, k }
    }
    /// Pixel, and how near
    fn see(&self, p: V3, w: f32, h: f32) -> V3 {
        let d = sub(p, self.mid);
        [w * 0.5 + dot(d, self.right) * self.k, h * 0.5 - dot(d, self.up) * self.k, dot(d, self.back)]
    }
}
fn fill(q: &[V3; 3], w: usize, y0: usize, y1: usize, mut each: impl FnMut(usize, usize, V3)) {
    let area = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]);
    if area > -1e-9 { // it looks away
        return;
    }
    let ends = |k: usize| q.iter().fold((f32::MAX, f32::MIN), |(a, b), p| (a.min(p[k]), b.max(p[k])));
    let ((xa, xb), (ya, yb)) = (ends(0), ends(1));
    let (x0, x1) = (xa.max(0.0) as usize, (xb.ceil().max(0.0) as usize).min(w));
    let way = |a: V3, b: V3| [(a[1] - b[1]) / area, (b[0] - a[0]) / area, (b[1] * a[0] - b[0] * a[1]) / area]; // share = x * [0] + y * [1] + [2]
    let e = [way(q[1], q[2]), way(q[2], q[0]), way(q[0], q[1])];
    for y in (ya.max(0.0) as usize).max(y0)..(yb.ceil().max(0.0) as usize).min(y1) {
        let py = y as f32 + 0.5;
        for x in x0..x1 {
            let px = x as f32 + 0.5;
            let s = e.map(|e| e[0] * px + e[1] * py + e[2]);
            if s[0] >= -1e-5 && s[1] >= -1e-5 && s[2] >= -1e-5 {
                each(x, y, s);
            }
        }
    }
}
struct Shadow {
    map: Vec<f32>,
    view: View,
}
impl Shadow {
    fn new(tris: &[Tri], to: V3) -> Self {
        let (lo, hi) = tris.iter().flat_map(|t| t.p).fold(([f32::MAX; 3], [f32::MIN; 3]), |(l, h), p| (std::array::from_fn(|i| l[i].min(p[i])), std::array::from_fn(|i| h[i].max(p[i]))));
        let view = View::new(to, mul(add(lo, hi), 0.5), MAP as f32 / (len(sub(hi, lo)).max(1e-3) * 1.02));
        let mut map = vec![f32::MIN; MAP * MAP];
        for t in tris.iter().filter(|t| !t.ink) {
            let q = t.p.map(|p| view.see(p, MAP as f32, MAP as f32));
            fill(&q, MAP, 0, MAP, |x, y, s| { let d = &mut map[y * MAP + x]; *d = d.max(s[0] * q[0][2] + s[1] * q[1][2] + s[2] * q[2][2]); });
        }
        Self { map, view }
    }
    /// 1: all the sun arrives
    fn open(&self, p: V3, n: V3) -> f32 {
        let q = self.view.see(add(p, mul(n, 2.5 / self.view.k)), MAP as f32, MAP as f32);
        let (x, y) = (q[0] - 0.5, q[1] - 0.5);
        let at = |x: f32, y: f32| { let c = |v: f32| (v.max(0.0) as usize).min(MAP - 1); if self.map[c(y) * MAP + c(x)] > q[2] + 1.5 / self.view.k { 0.0 } else { 1.0 } };
        let (fx, fy) = (x - x.floor(), y - y.floor());
        (at(x, y) * (1.0 - fx) + at(x + 1.0, y) * fx) * (1.0 - fy) + (at(x, y + 1.0) * (1.0 - fx) + at(x + 1.0, y + 1.0) * fx) * fy
    }
}
pub struct Film {
    table: Vec<f32>,
    pub toon: Option<V3>,
}
fn shown(v: f32) -> u8 {
    let v = v.clamp(0.0, 1.0);
    ((if v <= 0.003_130_8 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 }) * 255.0).round() as u8
}
impl Film {
    pub fn new(toon: Option<V3>) -> Self {
        Self { table: (0..256).map(|v| { let v = v as f32 / 255.0; if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) } }).collect(), toon }
    }
    fn ink(&self, p: &Picture, uv: [f32; 2]) -> V3 {
        let [w, h] = p.side;
        let at = |x: usize, y: usize| { let i = (y.min(h - 1) * w + x.min(w - 1)) * 3; [p.rgb[i], p.rgb[i + 1], p.rgb[i + 2]].map(|v| self.table[v as usize]) };
        let (x, y) = (uv[0] * w as f32, uv[1] * h as f32);
        if self.toon.is_none() {
            return at(x as usize, y as usize);
        }
        let (x, y) = ((x - 0.5).max(0.0), (y - 0.5).max(0.0));
        let (i, j) = (x as usize, y as usize);
        lerp(lerp(at(i, j), at(i + 1, j), x.fract()), lerp(at(i, j + 1), at(i + 1, j + 1), x.fract()), y.fract())
    }
    /// The photos in RGB, all of the same size. The work is shared in bands among all the processors
    pub fn photos(&self, sets: &[Vec<Tri>], pictures: &[Picture], shots: &[Shot], [w, h]: [usize; 2]) -> Vec<Vec<u8>> {
        let sun = |turn: f32, tilt: f32| { let ((s, c), (ts, tc)) = (turn.to_radians().sin_cos(), tilt.to_radians().sin_cos()); [s * ts, -c * ts, tc] };
        let light: Vec<[V3; 2]> = shots.iter().map(|s| if self.toon.is_some() { [sun(s.turn - 38.0, 44.0); 2] } else { [sun(s.turn - 28.0, 48.0), sun(s.turn + 60.0, 62.0)] }).collect();
        let shadows = share(shots.len(), |i| Shadow::new(&sets[shots[i].set], light[i][0]));
        let bands = 40usize.div_ceil(shots.len().max(1)).clamp(1, h);
        let paper = if self.toon.is_some() { [246.0, 239.0, 224.0] } else { [150.0, 152.0, 158.0f32] };
        let parts = share(shots.len() * bands, |i| {
            let (s, l, shadow, b) = (&shots[i / bands], &light[i / bands], &shadows[i / bands], i % bands);
            let (ww, hh, y0, y1) = (w * 2, h * 2, b * h / bands * 2, (b + 1) * h / bands * 2);
            let ((ts, tc), (us, uc)) = (s.turn.to_radians().sin_cos(), s.up.to_radians().sin_cos());
            let view = View::new([ts * uc, -tc * uc, us], s.mid, hh as f32 / s.tall);
            let (mut depth, mut seen) = (vec![f32::MIN; ww * (y1 - y0)], vec![(u32::MAX, [0.0f32; 3]); ww * (y1 - y0)]);
            let tris = &sets[s.set];
            for (k, t) in tris.iter().enumerate() {
                let q = t.p.map(|p| view.see(p, ww as f32, hh as f32));
                fill(&q, ww, y0, y1, |x, y, e| {
                    let (d, i) = (e[0] * q[0][2] + e[1] * q[1][2] + e[2] * q[2][2], (y - y0) * ww + x);
                    if d > depth[i] {
                        (depth[i], seen[i]) = (d, (k as u32, e));
                    }
                });
            }
            let ink = |(k, e): (u32, V3)| {
                let t = &tris[k as usize];
                let blend = |l: &[V3; 3]| add(add(mul(l[0], e[0]), mul(l[1], e[1])), mul(l[2], e[2]));
                let uv = [0, 1].map(|c| t.uv[0][c] * e[0] + t.uv[1][c] * e[1] + t.uv[2][c] * e[2]);
                let (c, glow) = (self.ink(&pictures[0], uv), pictures.get(1).map_or([0.0; 3], |p| self.ink(p, uv)));
                let much = |to: V3, n: V3| dot(n, to).max(0.0);
                if let Some(dark) = self.toon {
                    if t.lit || t.ink {
                        return add(c, glow);
                    }
                    let n = unit(blend(&t.n));
                    let l0 = much(l[0], n);
                    let k = ((if l0 > 0.17 { l0 * shadow.open(blend(&t.p), n) } else { 0.0 } - 0.17) / 0.04).clamp(0.0, 1.0);
                    return std::array::from_fn(|i| c[i] * (dark[i] + (1.0 - dark[i]) * k) + glow[i]);
                }
                let n = unit(blend(&t.n));
                let l0 = much(l[0], n);
                let light = 0.27 + 0.06 * n[2] + 0.78 * if l0 > 0.0 { l0 * shadow.open(blend(&t.p), n) } else { 0.0 } + 0.14 * much(l[1], n);
                add(mul(c, light * dot(t.shade, e)), glow)
            };
            let mut out = Vec::with_capacity(w * (y1 - y0) / 2 * 3);
            for y in 0..(y1 - y0) / 2 {
                for x in 0..w {
                    let four = [0, 1, ww, ww + 1].map(|k| seen[y * 2 * ww + x * 2 + k]);
                    let (mut sum, mut many) = ([0.0; 3], 0.0);
                    for f in four.into_iter().filter(|f| f.0 != u32::MAX) {
                        sum = add(sum, ink(f).map(|v| v.min(1.0)));
                        many += 1.0;
                    }
                    let a = many / 4.0;
                    out.extend((0..3).map(|k| if many > 0.0 { (f32::from(shown(sum[k] / many)) * a + paper[k] * (1.0 - a)).round() as u8 } else { paper[k] as u8 }));
                }
            }
            out
        });
        parts.chunks(bands).map(<[Vec<u8>]>::concat).collect()
    }
}
/// Photos in rows over dark paper
pub fn sheet(l: &[Vec<u8>], [w, h]: [usize; 2], across: usize) -> Picture {
    let (wide, rows) = (across.min(l.len()) * w, l.len().div_ceil(across));
    let mut rgb = vec![40; wide * rows * h * 3];
    for (i, p) in l.iter().enumerate() {
        for (y, line) in p.chunks(w * 3).enumerate() {
            let at = ((i / across * h + y) * wide + i % across * w) * 3;
            rgb[at..at + w * 3].copy_from_slice(line);
        }
    }
    Picture { side: [wide, rows * h], rgb }
}
