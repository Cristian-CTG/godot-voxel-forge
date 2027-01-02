//! What is missing in the maths of forge: turns between two directions, a tree of triangles, and work shared among the processors.

use crate::maths::*;
use std::sync::atomic::{AtomicUsize, Ordering};

pub fn len(a: V3) -> f32 {
    dot(a, a).sqrt()
}
pub fn lerp(a: V3, b: V3, t: f32) -> V3 {
    add(a, mul(sub(b, a), t))
}
/// Shortest turn that takes one direction to another
pub fn arc(a: V3, b: V3) -> Quat {
    let (a, b) = (unit(a), unit(b));
    let w = 1.0 + dot(a, b);
    if w < 1e-6 {
        let c = unit(side(a));
        return [c[0], c[1], c[2], 0.0];
    }
    let c = cross(a, b);
    q_unit([c[0], c[1], c[2], w])
}
/// Some direction at a right angle
pub fn side(n: V3) -> V3 {
    unit(cross(n, if n[0].abs() < 0.6 { [1.0, 0.0, 0.0] } else { [0.0, 1.0, 0.0] }))
}
/// Degrees around x, then y, then z
pub fn euler(d: V3) -> Quat {
    let one = |i: usize| {
        let h = d[i].to_radians() * 0.5;
        let mut q = [0.0, 0.0, 0.0, h.cos()];
        q[i] = h.sin();
        q
    };
    q_mul(q_mul(one(2), one(1)), one(0))
}
pub fn angle(a: V3, b: V3) -> f32 {
    len(cross(a, b)).atan2(dot(a, b))
}

/// The same work for many things, in order
pub fn share<R: Send>(many: usize, work: impl Fn(usize) -> R + Sync) -> Vec<R> {
    let hands = std::thread::available_parallelism().map_or(4, |v| v.get()).min(many);
    if hands < 2 {
        return (0..many).map(work).collect();
    }
    let (next, each) = (AtomicUsize::new(0), (many / (hands * 8)).max(1));
    let mut all: Vec<(usize, Vec<R>)> = std::thread::scope(|s| {
        let l: Vec<_> = (0..hands).map(|_| s.spawn(|| {
            let mut mine = vec![];
            loop {
                let from = next.fetch_add(each, Ordering::Relaxed);
                if from >= many { return mine }
                mine.push((from, (from..(from + each).min(many)).map(&work).collect()));
            }
        })).collect();
        l.into_iter().flat_map(|h| h.join().unwrap_or_else(|e| std::panic::resume_unwind(e))).collect()
    });
    all.sort_unstable_by_key(|a| a.0);
    all.into_iter().flat_map(|a| a.1).collect()
}

/// If a line that begins in o touches a triangle
pub fn crosses(t: &[V3; 3], o: V3, d: V3) -> bool {
    let (g, h, s) = (sub(t[1], t[0]), sub(t[2], t[0]), sub(o, t[0]));
    let q = cross(d, h);
    let k = dot(g, q);
    let c = cross(s, g);
    let (u, v) = (dot(s, q) / k, dot(d, c) / k);
    k.abs() > 1e-14 && u >= 0.0 && v >= 0.0 && u + v <= 1.0 && dot(h, c) / k > 0.0
}

struct Node {
    lo: V3,
    hi: V3,
    first: u32, // its first triangle, or its second child
    many: u32,  // 0: it has children, and the first one comes next
}
pub struct Tree {
    nodes: Vec<Node>,
    tris: Vec<([V3; 3], u32)>,
}
impl Tree {
    /// Triangles, each with a number of yours
    pub fn new(mut tris: Vec<([V3; 3], u32)>) -> Self {
        let mut nodes = vec![];
        if !tris.is_empty() {
            let n = tris.len();
            Self::split(&mut nodes, &mut tris, 0, n);
        }
        Self { nodes, tris }
    }
    fn split(nodes: &mut Vec<Node>, all: &mut [([V3; 3], u32)], from: usize, to: usize) {
        let t = &mut all[from..to];
        let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
        for p in t.iter().flat_map(|t| t.0) {
            for k in 0..3 {
                lo[k] = lo[k].min(p[k]);
                hi[k] = hi[k].max(p[k]);
            }
        }
        let me = nodes.len();
        nodes.push(Node { lo, hi, first: from as u32, many: (to - from) as u32 });
        if to - from <= 4 {
            return;
        }
        let d = sub(hi, lo);
        let k = (0..3).fold(0, |b, i| if d[i] > d[b] { i } else { b });
        let half = t.len() / 2;
        t.select_nth_unstable_by(half, |a, b| (a.0[0][k] + a.0[1][k] + a.0[2][k]).total_cmp(&(b.0[0][k] + b.0[1][k] + b.0[2][k])));
        Self::split(nodes, all, from, from + half);
        nodes[me].many = 0;
        nodes[me].first = nodes.len() as u32;
        Self::split(nodes, all, from + half, to);
    }
    /// How far the first triangle is, up to far
    pub fn ray(&self, o: V3, d: V3, far: f32) -> Option<f32> {
        self.hit(o, d, far).map(|h| h.0)
    }
    /// Something that is that way, the first one found: its number
    pub fn blocker(&self, o: V3, d: V3) -> Option<usize> {
        let back = d.map(|v| 1.0 / v);
        let (mut todo, mut n) = ([0u32; 64], usize::from(!self.nodes.is_empty()));
        while n > 0 {
            n -= 1;
            let i = todo[n] as usize;
            let b = &self.nodes[i];
            let (mut a, mut z) = (0.0f32, f32::MAX);
            for k in 0..3 {
                let (p, q) = ((b.lo[k] - o[k]) * back[k], (b.hi[k] - o[k]) * back[k]);
                a = a.max(p.min(q));
                z = z.min(p.max(q));
            }
            if a > z {
                continue;
            }
            if b.many == 0 {
                todo[n] = b.first;
                todo[n + 1] = i as u32 + 1;
                n += 2;
            } else if let Some(t) = self.tris[b.first as usize..][..b.many as usize].iter().find(|t| crosses(&t.0, o, d)) {
                return Some(t.1 as usize);
            }
        }
        None
    }
    /// Inside of a shape the first thing in every direction is the back of a face. It works with open shapes too, by votes
    pub fn holds(&self, p: V3) -> bool {
        [[0.31, 0.87, 0.38], [-0.72, 0.21, 0.66], [0.5, -0.6, 0.62], [-0.2, -0.5, -0.84], [0.9, 0.1, -0.42]].into_iter().filter(|d| self.hit(p, *d, 1e6).is_some_and(|h| h.1)).count() > 3
    }
    /// How far the first triangle is, and if its back is what is seen
    fn hit(&self, o: V3, d: V3, far: f32) -> Option<(f32, bool)> {
        let back = d.map(|v| 1.0 / v);
        let (mut best, mut todo, mut n) = (far, [0u32; 64], usize::from(!self.nodes.is_empty()));
        let mut hit = None;
        while n > 0 {
            n -= 1;
            let i = todo[n] as usize;
            let b = &self.nodes[i];
            let (mut a, mut z) = (0.0f32, best);
            for k in 0..3 {
                let (p, q) = ((b.lo[k] - o[k]) * back[k], (b.hi[k] - o[k]) * back[k]);
                a = a.max(p.min(q));
                z = z.min(p.max(q));
            }
            if a > z {
                continue;
            }
            if b.many == 0 {
                todo[n] = b.first;
                todo[n + 1] = i as u32 + 1;
                n += 2;
                continue;
            }
            for (t, _) in &self.tris[b.first as usize..][..b.many as usize] {
                let (g, h, s) = (sub(t[1], t[0]), sub(t[2], t[0]), sub(o, t[0]));
                let q = cross(d, h);
                let k = dot(g, q);
                if k.abs() < 1e-14 {
                    continue;
                }
                let c = cross(s, g);
                let (u, v, f) = (dot(s, q) / k, dot(d, c) / k, dot(h, c) / k);
                if u >= 0.0 && v >= 0.0 && u + v <= 1.0 && f > 0.0 && f < best {
                    best = f;
                    hit = Some(k < 0.0);
                }
            }
        }
        hit.map(|h| (best, h))
    }
    /// Distance to the nearest triangle that is wanted, or reach
    pub fn near(&self, p: V3, reach: f32, want: impl Fn(u32) -> bool) -> f32 {
        self.nearest(p, reach, want).map_or(reach, |q| len(sub(q, p)))
    }
    /// The place of the surface that is nearest, if it is within reach
    pub fn nearest(&self, p: V3, reach: f32, want: impl Fn(u32) -> bool) -> Option<V3> {
        let mut found = None;
        let (mut best, mut todo, mut n) = (reach * reach, [0u32; 64], usize::from(!self.nodes.is_empty()));
        while n > 0 {
            n -= 1;
            let i = todo[n] as usize;
            let b = &self.nodes[i];
            let d: f32 = (0..3).map(|k| (b.lo[k] - p[k]).max(p[k] - b.hi[k]).max(0.0).powi(2)).sum();
            if d >= best {
                continue;
            }
            if b.many == 0 {
                todo[n] = b.first;
                todo[n + 1] = i as u32 + 1;
                n += 2;
                continue;
            }
            for (t, who) in &self.tris[b.first as usize..][..b.many as usize] {
                if want(*who) {
                    let q = closest(p, t);
                    let v = sub(p, q);
                    if dot(v, v) < best {
                        best = dot(v, v);
                        found = Some(q);
                    }
                }
            }
        }
        found
    }
}
/// The place of a triangle that is nearest to p
fn closest(p: V3, t: &[V3; 3]) -> V3 {
    let (ab, ac, ap) = (sub(t[1], t[0]), sub(t[2], t[0]), sub(p, t[0]));
    let (d1, d2) = (dot(ab, ap), dot(ac, ap));
    if d1 <= 0.0 && d2 <= 0.0 { return t[0] }
    let bp = sub(p, t[1]);
    let (d3, d4) = (dot(ab, bp), dot(ac, bp));
    if d3 >= 0.0 && d4 <= d3 { return t[1] }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 { return add(t[0], mul(ab, d1 / (d1 - d3))) }
    let cp = sub(p, t[2]);
    let (d5, d6) = (dot(ab, cp), dot(ac, cp));
    if d6 >= 0.0 && d5 <= d6 { return t[2] }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 { return add(t[0], mul(ac, d2 / (d2 - d6))) }
    let va = d3 * d6 - d5 * d4;
    if va <= 0.0 && d4 - d3 >= 0.0 && d5 - d6 >= 0.0 { return add(t[1], mul(sub(t[2], t[1]), (d4 - d3) / ((d4 - d3) + (d5 - d6)))) }
    let k = 1.0 / (va + vb + vc);
    add(t[0], add(mul(ab, vb * k), mul(ac, vc * k)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn the_tree_finds_the_same_as_looking_at_all() {
        let mut s = 7u32;
        let mut r = || { s = s.wrapping_mul(1_664_525).wrapping_add(1_013_904_223); (s >> 8) as f32 / 16_777_216.0 };
        let tris: Vec<([V3; 3], u32)> = (0..300).map(|i| { let p = [r(), r(), r()]; ([p, add(p, [r() * 0.1, r() * 0.1, 0.0]), add(p, [0.0, r() * 0.1, r() * 0.1])], i) }).collect();
        let (whole, alone) = (Tree::new(tris.clone()), tris.into_iter().map(|t| Tree::new(vec![t])).collect::<Vec<_>>());
        for _ in 0..200 {
            let (p, d) = ([r(), r(), r()], unit([r() - 0.5, r() - 0.5, r() - 0.5]));
            assert_eq!(whole.ray(p, d, 2.0), alone.iter().filter_map(|t| t.ray(p, d, 2.0)).reduce(f32::min));
            assert_eq!(whole.blocker(p, d).is_some(), whole.ray(p, d, 1e6).is_some());
            assert_eq!(whole.near(p, 1.0, |w| w % 2 == 0), alone.iter().map(|t| t.near(p, 1.0, |w| w % 2 == 0)).fold(1.0, f32::min));
        }
    }
    #[test]
    fn an_arc_takes_one_to_the_other() {
        for (a, b) in [([1.0, 0.0, 0.0], [0.0, 1.0, 0.0]), ([0.0, 0.0, 1.0], [0.0, 0.0, -1.0]), ([0.3, -0.5, 0.8], [0.3, -0.5, 0.8])] {
            assert!(len(sub(q_turn(arc(a, b), unit(a)), unit(b))) < 1e-5);
        }
    }
}
