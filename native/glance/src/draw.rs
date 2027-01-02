//! Photos without a graphics card nor an engine, of any mesh: the faces that look away are not drawn, unless their material has two sides.

use crate::glb::{Clear, Look};
use crate::ink::{light, shown};
use crate::maths::*;
use crate::pose::{Body, Pose, Tri};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::OnceLock;
use std::thread;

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
    Clay,
    Lit(Light),
    Id,
    Normal,
    Paint,
}
pub struct Shot {
    pub cam: Camera,
    pub how: How,
}

/// Shares the work among the processors. This one works too: without room for more threads, it does all of it
pub fn share(many: usize, most: usize, work: &(dyn Fn(usize) + Sync)) {
    let next = AtomicUsize::new(0);
    let go = || loop {
        let i = next.fetch_add(1, Ordering::Relaxed);
        if i >= many { break }
        work(i);
    };
    thread::scope(|s| {
        for _ in 1..thread::available_parallelism().map_or(4, |v| v.get()).min(many).min(most) {
            if thread::Builder::new().spawn_scoped(s, go).is_err() { break }
        }
        go();
    });
}

impl Camera {
    /// yaw: degrees to the left of the thing (+x); up: degrees above
    pub fn around(mid: V3, yaw: f32, up: f32, tall: f32, far: f32) -> Self {
        let ((ys, yc), (us, uc)) = (yaw.to_radians().sin_cos(), up.to_radians().sin_cos());
        let (right, back) = ([yc, 0.0, -ys], [ys * uc, us, yc * uc]);
        Self { right, up: cross(back, right), back, at: add(mid, mul(back, far)), flat: true, lens: tall }
    }
    /// To the right, up and ahead, in metres
    fn turn(&self, p: V3) -> V3 {
        let d = sub(p, self.at);
        [dot(d, self.right), dot(d, self.up), -dot(d, self.back)]
    }
    fn pixel(&self, d: V3, w: f32, h: f32) -> V3 {
        let k = if self.flat { h / self.lens } else { h * 0.5 / (self.lens.to_radians() * 0.5).tan() / d[2] };
        [w * 0.5 + d[0] * k, h * 0.5 - d[1] * k, d[2]]
    }
    pub fn see(&self, p: V3, w: f32, h: f32) -> V3 {
        self.pixel(self.turn(p), w, h)
    }
}

/// Goes through the pixels of a triangle in the rows from y0 to y1. each(x, y, shares on the screen)
fn fill(q: &[V3; 3], w: usize, y0: usize, y1: usize, mut each: impl FnMut(usize, usize, V3)) {
    let p = q.map(|p| [f64::from(p[0]), f64::from(p[1])]);
    let area = (p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[2][0] - p[0][0]) * (p[1][1] - p[0][1]);
    if area.abs() < 1e-9 || !area.is_finite() {
        return;
    }
    let ends = |k: usize| p.iter().fold((f64::MAX, f64::MIN), |(a, b), p| (a.min(p[k]), b.max(p[k])));
    let ((xa, xb), (ya, yb)) = (ends(0), ends(1));
    let (x0, x1) = (xa.max(0.0) as usize, (xb.ceil().max(0.0) as usize).min(w));
    for y in (ya.max(0.0) as usize).max(y0)..(yb.ceil().max(0.0) as usize).min(y1) {
        let (px, py) = (x0 as f64 + 0.5, y as f64 + 0.5);
        let (mut from, mut to) = (x0 as f64, x1 as f64); // the part of the row that is inside
        let e = [(1, 2), (2, 0), (0, 1)].map(|(a, b)| {
            let (a, b) = (p[a], p[b]);
            let (s, v) = ((a[1] - b[1]) / area, ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) / area);
            if s.abs() < 1e-12 {
                if v < -1e-6 { to = -1.0 }
            } else if s > 0.0 {
                from = from.max(x0 as f64 + ((-1e-6 - v) / s).ceil());
            } else {
                to = to.min(x0 as f64 + ((-1e-6 - v) / s).floor() + 1.0);
            }
            (s, v)
        });
        for x in from.max(0.0) as usize..to.max(0.0) as usize {
            let k = (x - x0) as f64;
            each(x, y, e.map(|(s, v)| (v + s * k) as f32));
        }
    }
}
pub fn limits(pose: &Pose, tris: &[Tri]) -> [V3; 2] {
    tris.iter().flat_map(|t| t.c).map(|c| pose.at[c as usize]).fold([[f32::MAX; 3], [f32::MIN; 3]], |[lo, hi], p| [std::array::from_fn(|i| lo[i].min(p[i])), std::array::from_fn(|i| hi[i].max(p[i]))])
}
pub fn mix<const N: usize>(l: [[f32; N]; 3], e: V3) -> [f32; N] {
    std::array::from_fn(|i| l[0][i] * e[0] + l[1][i] * e[1] + l[2][i] * e[2])
}
/// Its own colour there, without light, and what it gives: of the first, the last number is how solid it is
pub fn paint(body: &Body, t: &Tri, e: V3, far: [f32; 2]) -> ([f32; 4], V3) {
    let k = &body.file.looks[t.look as usize];
    let uv = |s: usize| mix(t.c.map(|c| body.uv[c as usize][s]), e);
    let mut c = k.base;
    if let Some(p) = &k.paint {
        let q = body.file.pictures[p.picture].at(uv(0), far[0], p);
        c = std::array::from_fn(|i| c[i] * q[i]);
    }
    if k.toon.is_none() && !body.colour.is_empty() {
        let q = mix(t.c.map(|c| body.colour[c as usize]), e);
        c = std::array::from_fn(|i| c[i] * q[i]);
    }
    let glow = match &k.shine { Some(p) if k.glow != [0.0; 3] => { let q = body.file.pictures[p.picture].at(uv(1), far[1], p); std::array::from_fn(|i| k.glow[i] * q[i]) }, _ => k.glow };
    (c, glow)
}

struct Shadow {
    map: Vec<f32>,
    side: usize,
    cam: Camera,
    step: f32,
}
impl Shadow {
    fn new(body: &Body, pose: &Pose, tris: &[Tri], to: V3, side: usize) -> Self {
        let [lo, hi] = limits(pose, tris);
        let far = dot(sub(hi, lo), sub(hi, lo)).sqrt().max(1e-6) * 1.02;
        let back = unit(to);
        let right = unit(cross(if back[1].abs() > 0.99 { [1.0, 0.0, 0.0] } else { [0.0, 1.0, 0.0] }, back));
        let cam = Camera { right, up: cross(back, right), back, at: add(mul(add(lo, hi), 0.5), mul(back, far * 2.0)), flat: true, lens: far };
        let mut map = vec![f32::MAX; side * side];
        for t in tris {
            let k = &body.file.looks[t.look as usize];
            let p = t.c.map(|c| pose.at[c as usize]);
            // as an engine does: the line of ink of a drawing, that is turned around, gives no shadow
            if k.clear == Clear::Mix || !k.double && dot(cross(sub(p[1], p[0]), sub(p[2], p[0])), back) <= 0.0 {
                continue;
            }
            let q = p.map(|p| cam.see(p, side as f32, side as f32));
            fill(&q, side, 0, side, |x, y, e| {
                let d = e[0] * q[0][2] + e[1] * q[1][2] + e[2] * q[2][2];
                let was = &mut map[y * side + x];
                if d < *was && !matches!(k.clear, Clear::Cut(v) if paint(body, t, e, [0.0; 2]).0[3] < v) {
                    *was = d;
                }
            });
        }
        Self { map, side, cam, step: far / side as f32 }
    }
    /// 1: all the sun arrives
    fn open(&self, p: V3, n: V3) -> f32 {
        let q = self.cam.see(add(p, mul(n, self.step * 2.0)), self.side as f32, self.side as f32);
        let at = |v: f32, d: usize| ((v - 1.0 + d as f32).max(0.0) as usize).min(self.side - 1);
        (0..9).filter(|k| self.map[at(q[1], k / 3) * self.side + at(q[0], k % 3)] >= q[2] - self.step).count() as f32 / 9.0
    }
}

/// A triangle in front of the camera, cut where it comes too near: pixels, and the shares of the whole one
fn ahead(cam: &Camera, p: [V3; 3], near: f32, w: f32, h: f32, mut each: impl FnMut(&[V3; 3], Option<&[V3; 3]>)) {
    let d = p.map(|p| cam.turn(p));
    let back = d.iter().filter(|d| d[2] < near).count();
    if back == 3 {
        return;
    }
    if back == 0 {
        return each(&d.map(|d| cam.pixel(d, w, h)), None);
    }
    let mut l: Vec<(V3, V3)> = vec![];
    for i in 0..3 {
        let (a, b) = (d[i], d[(i + 1) % 3]);
        let own = |i: usize| std::array::from_fn(|k| if k == i % 3 { 1.0 } else { 0.0 });
        if a[2] >= near {
            l.push((a, own(i)));
        }
        if (a[2] >= near) != (b[2] >= near) {
            let u = (near - a[2]) / (b[2] - a[2]);
            let (x, y): (V3, V3) = (own(i), own(i + 1));
            l.push((add(a, mul(sub(b, a), u)), add(x, mul(sub(y, x), u))));
        }
    }
    for i in 1..l.len().saturating_sub(1) {
        let t = [l[0], l[i], l[i + 1]];
        each(&t.map(|t| cam.pixel(t.0, w, h)), Some(&t.map(|t| t.1)));
    }
}

/// The photos in RGBA. The work is shared in bands
pub fn photos(body: &Body, pose: &Pose, tris: &[Tri], shots: &[Shot], w: usize, h: usize) -> Vec<Vec<u8>> {
    const CLAY: V3 = [0.47, 0.45, 0.43];
    let hands = thread::available_parallelism().map_or(4, |v| v.get());
    // in the studio the sun goes with the camera, so that no side stays dark
    let suns: Vec<Option<Light>> = shots.iter().map(|s| match &s.how {
        How::Studio | How::Clay => Some(Light { to: unit(add(add(mul(s.cam.right, -0.45), mul(s.cam.back, 0.6)), [0.0, 0.75, 0.0])), sun: [0.72; 3], ambient: [0.34; 3] }),
        How::Lit(l) => Some(Light { to: unit(l.to), ..l.clone() }),
        _ => None,
    }).collect();
    let [lo, hi] = limits(pose, tris);
    let size = dot(sub(hi, lo), sub(hi, lo)).sqrt();
    let shadows: Vec<OnceLock<Shadow>> = shots.iter().map(|_| OnceLock::new()).collect();
    share(shots.len(), hands, &|i| if let Some(l) = &suns[i] { let _ = shadows[i].set(Shadow::new(body, pose, tris, l.to, (w.max(h) * 2).clamp(512, 2048))); });
    let bands = (hands * 2).div_ceil(shots.len().max(1)).clamp(1, h);
    let done: Vec<OnceLock<Vec<u8>>> = (0..shots.len() * bands).map(|_| OnceLock::new()).collect();
    share(done.len(), hands, &|i| {
        let (s, b, sun, shadow) = (&shots[i / bands], i % bands, suns[i / bands].as_ref(), shadows[i / bands].get());
        let fine = if sun.is_some() { 2 } else { 1 }; // samples in each direction of a pixel
        let (y0, y1) = (b * h / bands * fine, (b + 1) * h / bands * fine);
        let (ww, hh) = (w * fine, h * fine);
        let near = (size * 0.002).max(1e-6);
        let mut depth = vec![f32::MAX; ww * (y1 - y0)];
        let mut seen = vec![(u32::MAX, [0.0f32; 2]); ww * (y1 - y0)];
        for (id, t) in tris.iter().enumerate() {
            let k: &Look = &body.file.looks[t.look as usize];
            let p = t.c.map(|c| pose.at[c as usize]);
            if !k.double && dot(cross(sub(p[1], p[0]), sub(p[2], p[0])), if s.cam.flat { s.cam.back } else { sub(s.cam.at, p[0]) }) <= 0.0 {
                continue;
            }
            ahead(&s.cam, p, near, ww as f32, hh as f32, |q, cut| fill(q, ww, y0, y1, |x, y, e| {
                // far things get smaller, and so do their shares
                let e = if s.cam.flat { e } else { let k: V3 = std::array::from_fn(|i| e[i] / q[i][2]); mul(k, 1.0 / (k[0] + k[1] + k[2])) };
                let d = e[0] * q[0][2] + e[1] * q[1][2] + e[2] * q[2][2];
                let i = (y - y0) * ww + x;
                if d >= depth[i] {
                    return;
                }
                let e = cut.map_or(e, |c| mix(*c, e));
                match k.clear {
                    Clear::No => {}
                    Clear::Cut(v) => if paint(body, t, e, [0.0; 2]).0[3] < v { return },
                    // of the four samples of a pixel, so many as solid it is: what is behind is seen in the others
                    Clear::Mix => { let a = paint(body, t, e, [0.0; 2]).0[3]; if a < if fine == 1 { 0.5 } else { [0.125, 0.625, 0.875, 0.375][y % 2 * 2 + x % 2] } { return } }
                }
                (depth[i], seen[i]) = (d, (id as u32, [e[0], e[1]]));
            }));
        }
        let mut last = (u32::MAX, [0.0; 3], [0.0; 2]); // its face, and how its pictures shrink: almost always the same as the one before
        let mut ink = |(id, [a, b]): (u32, [f32; 2])| -> V3 {
            let (t, e) = (&tris[id as usize], [a, b, 1.0 - a - b]);
            let k = &body.file.looks[t.look as usize];
            let c = t.c.map(|c| c as usize);
            if last.0 != id {
                let p = c.map(|c| pose.at[c]);
                let out = cross(sub(p[1], p[0]), sub(p[2], p[0]));
                let q = p.map(|p| s.cam.see(p, ww as f32, hh as f32));
                let twice = |a: [f32; 2], b: [f32; 2], c: [f32; 2]| ((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])).abs();
                let on = twice([q[0][0], q[0][1]], [q[1][0], q[1][1]], [q[2][0], q[2][1]]).max(1e-6);
                let far = |p: &Option<crate::glb::Paper>, s: usize| p.as_ref().map_or(0.0, |p| { let g = &body.file.pictures[p.picture]; let u = c.map(|c| body.uv[c][s]); (twice(u[0], u[1], u[2]) * (g.wide * g.high) as f32 / on).max(1e-6).log2() * 0.5 });
                last = (id, unit(out), [far(&k.paint, 0), far(&k.shine, 1)]);
            }
            let (_, mut out, far) = last;
            let (p, n) = (mix(c.map(|c| pose.at[c]), e), mix(c.map(|c| pose.n[c]), e));
            let mut n = if dot(n, n) > 1e-12 { unit(n) } else { out };
            if k.double && dot(out, if s.cam.flat { s.cam.back } else { sub(s.cam.at, p) }) < 0.0 { // its other side
                (n, out) = (mul(n, -1.0), mul(out, -1.0));
            }
            match &s.how {
                How::Id => { let n = t.part as usize + 1; return [n % 31 + 1, n / 31 % 31 + 1, (n / 961 + 1) % 32].map(|v| light()[v * 8]) }
                How::Normal => return n.map(|v| v * 0.5 + 0.5),
                _ => {}
            }
            let (c, glow) = paint(body, t, e, far);
            let c = [c[0], c[1], c[2]];
            // without a sun a drawing is all in its shade, as toon.gd paints it: critique solves the light from here
            let (Some(l), Some(m)) = (sun, shadow) else { return add(k.toon.map_or(c, |dark| std::array::from_fn(|i| c[i] * dark[i])), glow) };
            let clay = matches!(s.how, How::Clay);
            if k.flat && !clay {
                return add(c, glow);
            }
            let lean = dot(n, l.to).max(0.0);
            let open = || if dot(out, l.to) > 0.0 || k.toon.is_some() { m.open(p, out) } else { 0.0 };
            if let (Some(dark), false) = (k.toon, clay) { // as toon.gd
                let k = if body.parts[t.part as usize].lit { 1.0 } else if lean > 0.17 { ((lean * open() - 0.17) / 0.04).clamp(0.0, 1.0) } else { 0.0 };
                let sun = if matches!(s.how, How::Studio) { [1.0; 3] } else { l.sun };
                return std::array::from_fn(|i| c[i] * (dark[i] + (1.0 - dark[i]) * k * sun[i]) + glow[i]);
            }
            let much = if lean > 0.0 { lean * open() } else { 0.0 };
            let (c, glow, sky) = (if clay { CLAY } else { c }, if clay { [0.0; 3] } else { glow }, if matches!(s.how, How::Lit(_)) { 0.0 } else { 0.16 * n[1] });
            std::array::from_fn(|i| c[i] * (l.ambient[i] + sky + l.sun[i] * much) + glow[i])
        };
        let mut out = Vec::with_capacity(w * (y1 - y0) / fine * 4);
        for y in 0..(y1 - y0) / fine {
            for x in 0..w {
                let (mut sum, mut many) = ([0.0; 3], 0);
                for k in 0..fine * fine {
                    let s = seen[(y * fine + k / fine) * ww + x * fine + k % fine];
                    if s.0 != u32::MAX {
                        sum = add(sum, ink(s).map(|v| v.min(1.0)));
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
    shots.iter().map(|_| done.by_ref().take(bands).flatten().collect()).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn two_triangles_leave_no_gap_and_shares_add_up() {
        let q = [[1000.3, 2000.7, 1.0], [1012.9, 2003.1, 1.0], [1009.2, 2014.8, 1.0], [997.1, 2011.3, 1.0]];
        let mut seen = vec![0; 2048 * 20];
        for t in [[q[0], q[1], q[2]], [q[0], q[2], q[3]]] {
            fill(&t, 2048, 1998, 2018, |x, y, e| {
                assert!((e[0] + e[1] + e[2] - 1.0).abs() < 1e-4);
                assert!((mix(t, e)[0] - x as f32 - 0.5).abs() < 1e-2);
                seen[(y - 1998) * 2048 + x] += 1;
            });
        }
        for y in seen.chunks(2048) { // without holes between the first and the last one of a row
            let l: Vec<usize> = (0..2048).filter(|x| y[*x] > 0).collect();
            assert!(l.windows(2).all(|w| w[1] == w[0] + 1));
        }
        fill(&[[f32::NAN, 0.0, 1.0], [1e30, 5.0, 1.0], [-1e30, 9.0, 1.0]], 100, 0, 100, |_, _, _| {});
        fill(&[[-1e30, -1e30, 1.0], [1e30, 0.0, 1.0], [0.0, 1e30, 1.0]], 100, 0, 100, |x, y, _| assert!(x < 100 && y < 100));
    }
}
