//! Photos without a graphics card nor an engine: the piece from several sides, with one light.

use crate::maths::*;
use crate::mesh::{Atlas, Mesh};
use crate::model::{light_of, shown};
use std::thread;

const FINE: usize = 2; // samples in each direction of a pixel

pub struct View {
    pub yaw: f32,
    pub up: f32,
}

/// Each view in a column of a picture `high` pixels tall. Returns its bytes and its width. bones: where each one is now; rest: where it was built
pub fn sheet(meshes: &[Mesh], a: &Atlas, views: &[View], high: usize, bones: &[Place], rest: &[Place], look: &str) -> (Vec<u8>, usize) {
    let tris: Vec<([V3; 3], V3, [[f32; 2]; 3])> = meshes.iter().flat_map(|o| {
        let much = o.shapes.iter().find(|s| s.0 == look);
        let at = |i: u32| -> (V3, V3) {
            let i = i as usize;
            let p = much.map_or(o.points[i], |s| add(o.points[i], s.1[i]));
            let b = o.bones[i] as usize;
            // at rest no bone is turned
            if bones.is_empty() { (p, o.normals[i]) } else { (bones[b].of(sub(p, rest[b].at)), q_turn(bones[b].turn, o.normals[i])) }
        };
        o.corners.as_chunks::<3>().0.iter().map(move |c| (c.map(|i| at(i).0), at(c[0]).1, c.map(|i| o.uv[i as usize]))).collect::<Vec<_>>()
    }).collect();
    let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
    for p in tris.iter().flat_map(|t| t.0) {
        for i in 0..3 {
            (lo[i], hi[i]) = (lo[i].min(p[i]), hi[i].max(p[i]));
        }
    }
    let mid = mul(add(lo, hi), 0.5);
    let far = dot(sub(hi, lo), sub(hi, lo)).sqrt();
    let flat = ((hi[0] - lo[0]).powi(2) + (hi[2] - lo[2]).powi(2)).sqrt().max(1e-6);
    let tall = views.iter().map(|v| (hi[1] - lo[1]) * v.up.to_radians().cos() + flat * v.up.to_radians().sin().abs()).fold(1e-6, f32::max);
    let scale = (high * FINE) as f32 * 0.94 / tall;
    let wide = ((flat * scale / 0.94 / FINE as f32) as usize).clamp(16, 4096);
    let (w, h) = (wide * FINE, high * FINE);
    let one = |v: &View| -> Vec<u8> {
        let (ys, yc) = v.yaw.to_radians().sin_cos();
        let (us, uc) = v.up.to_radians().sin_cos();
        let (right, out) = ([yc, 0.0, -ys], [ys * uc, us, yc * uc]); // out: towards the eye
        let top = cross(out, right);
        let sun = unit(add(add(mul(right, -0.45), mul(out, 0.6)), [0.0, 0.75, 0.0]));
        let mut depth = vec![-far * 4.0; w * h];
        let mut ink = vec![[0.055f32; 3]; w * h];
        for (p, n, uv) in &tris {
            if dot(*n, out) <= 0.0 {
                continue;
            }
            let q = p.map(|p| { let d = sub(p, mid); [w as f32 / 2.0 + dot(d, right) * scale, h as f32 / 2.0 - dot(d, top) * scale, dot(d, out)] });
            let area = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]);
            if area.abs() < 1e-9 {
                continue;
            }
            let span = |k: usize, n: usize| (q.iter().map(|p| p[k]).fold(f32::MAX, f32::min).max(0.0) as usize, (q.iter().map(|p| p[k]).fold(f32::MIN, f32::max).ceil().max(0.0) as usize).min(n));
            let ((x0, x1), (y0, y1)) = (span(0, w), span(1, h));
            let shade = 0.42 + 0.16 * n[1] + 0.85 * dot(*n, sun).max(0.0);
            for y in y0..y1 {
                for x in x0..x1 {
                    let (px, py) = (x as f32 + 0.5, y as f32 + 0.5);
                    let side = |a: V3, b: V3| ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) / area;
                    let s = [side(q[1], q[2]), side(q[2], q[0]), side(q[0], q[1])];
                    if s.iter().any(|v| *v < -1e-5) {
                        continue;
                    }
                    let d = s[0] * q[0][2] + s[1] * q[1][2] + s[2] * q[2][2];
                    let i = y * w + x;
                    if d <= depth[i] {
                        continue;
                    }
                    depth[i] = d;
                    let t = |k: usize, n: usize| (((s[0] * uv[0][k] + s[1] * uv[1][k] + s[2] * uv[2][k]) * n as f32) as usize).min(n - 1);
                    let at = (t(1, a.high) * a.wide + t(0, a.wide)) * 3;
                    let c = |b: &[u8]| light_of(u32::from(b[at]) << 16 | u32::from(b[at + 1]) << 8 | u32::from(b[at + 2]));
                    ink[i] = mul(c(&a.rgb), shade);
                    if let Some(l) = &a.lit {
                        ink[i] = add(ink[i], c(l));
                    }
                }
            }
        }
        (0..wide * high).flat_map(|i| {
            let (x, y) = (i % wide * FINE, i / wide * FINE);
            let sum = (0..FINE * FINE).fold([0.0; 3], |s, k| add(s, ink[(y + k / FINE) * w + x + k % FINE]));
            sum.map(|v| shown(v / (FINE * FINE) as f32))
        }).collect()
    };
    let photos: Vec<Vec<u8>> = thread::scope(|s| {
        let l: Vec<_> = views.iter().map(|v| s.spawn(|| one(v))).collect();
        l.into_iter().map(|h| h.join().unwrap_or_else(|_| vec![0; wide * high * 3])).collect()
    });
    ((0..high).flat_map(|y| photos.iter().flat_map(move |p| p[y * wide * 3..(y + 1) * wide * 3].iter().copied())).collect(), wide * views.len())
}
