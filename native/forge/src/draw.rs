//! Photos without a graphics card nor an engine: any camera, one sun with its shadow, and what the second look asks for.

use crate::maths::*;
use crate::mesh::{Atlas, Mesh};
use crate::model::{light_of, shown};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::thread;

const GLOW: f32 = 1.6; // what gives light, over its own colour
const MAP: usize = 1024; // of the shadow

#[derive(Clone)]
pub struct Tri {
    pub p: [V3; 3],
    pub n: V3,
    pub uv: [[f32; 2]; 3],
    pub part: usize,
}
#[derive(Clone)]
pub struct Camera {
    pub right: V3,
    pub up: V3,
    pub back: V3,
    pub at: V3,
    pub flat: bool,
    pub lens: f32, // flat: metres from top to bottom. If not: degrees
}
#[derive(Clone)]
pub struct Light {
    pub to: V3,
    pub sun: V3,
    pub ambient: V3,
}
#[derive(Clone)]
pub enum How {
    Studio,
    Lit(Light),
    Id,
    Normal,
    Paint,
}
pub struct Shot {
    pub cam: Camera,
    pub how: How,
    pub mark: Option<V3>,
}

/// The triangles where they are now. bones: where each one is; rest: where it was built
pub fn posed(meshes: &[Mesh], bones: &[Place], rest: &[Place], look: &str, only: &dyn Fn(&str) -> bool) -> Vec<Tri> {
    let mut out = vec![];
    for (part, o) in meshes.iter().enumerate().filter(|(_, o)| only(&o.name)) {
        let much = o.shapes.iter().find(|s| s.0 == look);
        let at = |i: usize| -> (V3, V3) {
            let p = much.map_or(o.points[i], |s| add(o.points[i], s.1[i]));
            let b = o.bones[i] as usize;
            // at rest no bone is turned
            if bones.is_empty() { (p, o.normals[i]) } else { (bones[b].of(sub(p, rest[b].at)), q_turn(bones[b].turn, o.normals[i])) }
        };
        out.extend(o.corners.as_chunks::<3>().0.iter().map(|c| { let c = c.map(|i| i as usize); Tri { p: c.map(|i| at(i).0), n: at(c[0]).1, uv: c.map(|i| o.uv[i]), part } }));
    }
    out
}
pub fn limits(tris: &[Tri]) -> [V3; 2] {
    tris.iter().flat_map(|t| t.p).fold([[f32::MAX; 3], [f32::MIN; 3]], |[lo, hi], p| [std::array::from_fn(|i| lo[i].min(p[i])), std::array::from_fn(|i| hi[i].max(p[i]))])
}
/// The parts that are between a place and the eye
pub fn between(tris: &[Tri], p: V3, to: V3) -> Vec<usize> {
    let mut out: Vec<usize> = tris.iter().filter(|t| {
        let (g, h, s) = (sub(t.p[1], t.p[0]), sub(t.p[2], t.p[0]), sub(p, t.p[0]));
        let q = cross(to, h);
        let k = dot(g, q);
        if k.abs() < 1e-12 {
            return false;
        }
        let c = cross(s, g);
        let (v, w, far) = (dot(s, q) / k, dot(to, c) / k, dot(h, c) / k);
        v >= 0.0 && w >= 0.0 && v + w <= 1.0 && far > 0.0
    }).map(|t| t.part).collect();
    out.sort_unstable();
    out.dedup();
    out
}
impl Camera {
    /// yaw: degrees to the left of the thing (+x); up: degrees above
    pub fn around(mid: V3, yaw: f32, up: f32, tall: f32) -> Self {
        let ((ys, yc), (us, uc)) = (yaw.to_radians().sin_cos(), up.to_radians().sin_cos());
        let (right, back) = ([yc, 0.0, -ys], [ys * uc, us, yc * uc]);
        Self { right, up: cross(back, right), back, at: add(mid, mul(back, tall * 20.0)), flat: true, lens: tall }
    }
    /// Pixel, and how far ahead
    fn see(&self, p: V3, w: f32, h: f32) -> V3 {
        let d = sub(p, self.at);
        let z = -dot(d, self.back);
        let k = if self.flat { h / self.lens } else { h * 0.5 / (self.lens.to_radians() * 0.5).tan() / z.max(1e-6) };
        [w * 0.5 + dot(d, self.right) * k, h * 0.5 - dot(d, self.up) * k, z]
    }
}

/// Goes through the pixels of a triangle in the rows from y0 to y1. each(x, y, shares on the screen)
fn fill(q: &[V3; 3], w: usize, y0: usize, y1: usize, mut each: impl FnMut(usize, usize, V3)) {
    let area = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]);
    if area.abs() < 1e-9 {
        return;
    }
    let lo = |k: usize| q.iter().map(|p| p[k]).fold(f32::MAX, f32::min);
    let hi = |k: usize| q.iter().map(|p| p[k]).fold(f32::MIN, f32::max);
    let (x0, x1) = (lo(0).max(0.0) as usize, (hi(0).ceil().max(0.0) as usize).min(w));
    for y in (lo(1).max(0.0) as usize).max(y0)..(hi(1).ceil().max(0.0) as usize).min(y1) {
        for x in x0..x1 {
            let (px, py) = (x as f32 + 0.5, y as f32 + 0.5);
            let side = |a: V3, b: V3| ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) / area;
            let s = [side(q[1], q[2]), side(q[2], q[0]), side(q[0], q[1])];
            if s.iter().all(|v| *v >= -1e-5) {
                each(x, y, s);
            }
        }
    }
}

struct Shadow {
    map: Vec<f32>,
    cam: Camera,
    step: f32,
}
impl Shadow {
    fn new(tris: &[Tri], to: V3) -> Self {
        let [lo, hi] = limits(tris);
        let far = dot(sub(hi, lo), sub(hi, lo)).sqrt().max(1e-3) * 1.02;
        let back = unit(to);
        let right = unit(cross(if back[1].abs() > 0.99 { [1.0, 0.0, 0.0] } else { [0.0, 1.0, 0.0] }, back));
        let cam = Camera { right, up: cross(back, right), back, at: add(mul(add(lo, hi), 0.5), mul(back, far * 2.0)), flat: true, lens: far };
        let mut map = vec![f32::MAX; MAP * MAP];
        for t in tris {
            let q = t.p.map(|p| cam.see(p, MAP as f32, MAP as f32));
            fill(&q, MAP, 0, MAP, |x, y, s| { let d = &mut map[y * MAP + x]; *d = d.min(s[0] * q[0][2] + s[1] * q[1][2] + s[2] * q[2][2]); });
        }
        Self { map, cam, step: far / MAP as f32 }
    }
    /// 1: all the sun arrives
    fn open(&self, p: V3, n: V3) -> f32 {
        let q = self.cam.see(add(p, mul(n, self.step * 2.0)), MAP as f32, MAP as f32);
        (0..4).map(|k| {
            let at = |v: f32, d: usize| ((v - 0.5 + d as f32).max(0.0) as usize).min(MAP - 1);
            if self.map[at(q[1], k / 2) * MAP + at(q[0], k % 2)] < q[2] - self.step { 0.0 } else { 0.25 }
        }).sum()
    }
}

/// The photos in RGBA. The work is shared in bands among all the processors
pub fn photos(tris: &[Tri], a: &Atlas, shots: &[Shot], w: usize, h: usize) -> Vec<Vec<u8>> {
    let table: Vec<f32> = (0..256).map(|v| light_of(v)[2]).collect();
    let hands = thread::available_parallelism().map_or(4, |v| v.get());
    // in the studio the sun goes with the camera, so that no side stays dark
    let suns: Vec<Option<Light>> = shots.iter().map(|s| match &s.how {
        How::Studio => Some(Light { to: unit(add(add(mul(s.cam.right, -0.45), mul(s.cam.back, 0.6)), [0.0, 0.75, 0.0])), sun: [0.95; 3], ambient: [0.42; 3] }),
        How::Lit(l) => Some(Light { to: unit(l.to), ..l.clone() }),
        _ => None,
    }).collect();
    let share = |many: usize, work: &(dyn Fn(usize) + Sync)| {
        let next = AtomicUsize::new(0);
        thread::scope(|s| {
            for _ in 0..hands.min(many) {
                s.spawn(|| loop {
                    let i = next.fetch_add(1, Ordering::Relaxed);
                    if i >= many { break }
                    work(i);
                });
            }
        });
    };
    let shadows: Vec<std::sync::OnceLock<Shadow>> = shots.iter().map(|_| std::sync::OnceLock::new()).collect();
    share(shots.len(), &|i| if let Some(l) = &suns[i] { let _ = shadows[i].set(Shadow::new(tris, l.to)); });
    let bands = (hands * 2).div_ceil(shots.len().max(1)).clamp(1, h);
    let done: Vec<std::sync::OnceLock<Vec<u8>>> = (0..shots.len() * bands).map(|_| std::sync::OnceLock::new()).collect();
    share(done.len(), &|i| {
        let (s, b, sun, shadow) = (&shots[i / bands], i % bands, suns[i / bands].as_ref(), shadows[i / bands].get());
        let fine = if sun.is_some() { 2 } else { 1 }; // samples in each direction of a pixel
        let (y0, y1) = (b * h / bands * fine, (b + 1) * h / bands * fine);
        let (ww, hh) = (w * fine, h * fine);
        let mut depth = vec![f32::MAX; ww * (y1 - y0)];
        let mut ink = vec![[0.0f32; 3]; ww * (y1 - y0)];
        for t in tris {
            if dot(t.n, if s.cam.flat { s.cam.back } else { sub(s.cam.at, t.p[0]) }) <= 0.0 {
                continue;
            }
            let q = t.p.map(|p| s.cam.see(p, ww as f32, hh as f32));
            if q.iter().any(|q| q[2] <= 1e-4) {
                continue;
            }
            fill(&q, ww, y0, y1, |x, y, e| {
                // far things get smaller, and so do their shares
                let e = if s.cam.flat { e } else { let k: V3 = std::array::from_fn(|i| e[i] / q[i][2]); mul(k, 1.0 / (k[0] + k[1] + k[2])) };
                let d = e[0] * q[0][2] + e[1] * q[1][2] + e[2] * q[2][2];
                let i = (y - y0) * ww + x;
                if d >= depth[i] {
                    return;
                }
                depth[i] = d;
                let n = t.part + 1;
                ink[i] = match &s.how {
                    How::Id => [n % 31 + 1, n / 31 % 31 + 1, n / 961 + 1].map(|v| table[v * 8]),
                    How::Normal => t.n.map(|v| table[((v * 0.5 + 0.5) * 255.0).round() as usize]),
                    _ => {
                        let spot = |k: usize, n: usize| (((e[0] * t.uv[0][k] + e[1] * t.uv[1][k] + e[2] * t.uv[2][k]) * n as f32) as usize).min(n - 1);
                        let at = (spot(1, a.high) * a.wide + spot(0, a.wide)) * 3;
                        let c = [table[a.rgb[at] as usize], table[a.rgb[at + 1] as usize], table[a.rgb[at + 2] as usize]];
                        let (Some(l), Some(m)) = (sun, shadow) else { ink[i] = c; return };
                        let p = add(add(mul(t.p[0], e[0]), mul(t.p[1], e[1])), mul(t.p[2], e[2]));
                        let lean = dot(t.n, l.to).max(0.0);
                        let much = if lean > 0.0 { lean * m.open(p, t.n) } else { 0.0 };
                        let sky = if matches!(s.how, How::Studio) { 0.16 * t.n[1] } else { 0.0 };
                        let own = a.lit.as_ref().map_or([0.0; 3], |b| [table[b[at] as usize], table[b[at + 1] as usize], table[b[at + 2] as usize]]);
                        std::array::from_fn(|k| c[k] * (l.ambient[k] + sky + l.sun[k] * much) + own[k] * GLOW)
                    }
                };
            });
        }
        let mut out = Vec::with_capacity(w * (y1 - y0) / fine * 4);
        for y in 0..(y1 - y0) / fine {
            for x in 0..w {
                let (mut sum, mut many) = ([0.0; 3], 0);
                for k in 0..fine * fine {
                    let i = (y * fine + k / fine) * ww + x * fine + k % fine;
                    if depth[i] < f32::MAX {
                        sum = add(sum, ink[i].map(|v| v.min(1.0)));
                        many += 1;
                    }
                }
                out.extend(sum.map(|v| shown(v / many.max(1) as f32)));
                out.push((many * 255 / (fine * fine)) as u8);
            }
        }
        let _ = done[i].set(out);
    });
    let mut done = done.into_iter().map(|d| d.into_inner().unwrap_or_default());
    shots.iter().map(|s| {
        let mut p: Vec<u8> = done.by_ref().take(bands).flatten().collect();
        if let Some(m) = s.mark {
            let q = s.cam.see(m, w as f32, h as f32);
            let r = h as f32 * 0.07;
            for (i, c) in p.as_chunks_mut::<4>().0.iter_mut().enumerate() {
                let d = ((i % w) as f32 + 0.5 - q[0]).hypot((i / w) as f32 + 0.5 - q[1]);
                if (d - r).abs() < 1.6 {
                    *c = [255, 40, 60, 255];
                }
            }
        }
        p
    }).collect()
}

/// Rows of photos over dark paper: [[(rgba, width)], height]
pub fn paper(rows: &[(Vec<Vec<u8>>, usize, usize)]) -> (Vec<u8>, usize, usize) {
    const DARK: [u8; 3] = [64, 64, 68];
    let wide = rows.iter().map(|(l, w, _)| l.len() * w).max().unwrap_or(1);
    let mut out = vec![];
    for (l, w, h) in rows {
        for y in 0..*h {
            for x in 0..wide {
                let c = l.get(x / w).map_or(&[0, 0, 0, 0], |p| &p.as_chunks::<4>().0[y * w + x % w]);
                out.extend((0..3).map(|k| ((u32::from(c[k]) * u32::from(c[3]) + u32::from(DARK[k]) * (255 - u32::from(c[3]))) / 255) as u8));
            }
        }
    }
    (out, wide, rows.iter().map(|r| r.2).sum())
}
