//! Where each face goes in the drawing. Neighbours that look the same way stay together, flat; then all is packed as large as it fits.

use crate::maths::*;
use crate::piece::*;
use crate::space::*;
use std::collections::HashMap;

type P2 = [f32; 2];
struct Chart {
    faces: Vec<(usize, usize, Vec<P2>)>, // body, face, and its corners in metres
    size: P2,
    spot: P2,
    lying: bool, // turned a quarter to fit
}
const GAP: f32 = 3.0;
/// The plain colours are a row over the drawing, and nothing else goes there
pub fn row(side: usize) -> usize {
    side / 64
}

fn overlap(a: &[P2; 3], b: &[P2; 3]) -> bool {
    let apart = |a: &[P2; 3], b: &[P2; 3]| (0..3).any(|i| {
        let (p, q) = (a[i], a[(i + 1) % 3]);
        let long = (q[0] - p[0]).hypot(q[1] - p[1]).max(1e-9);
        let n = [(p[1] - q[1]) / long, (q[0] - p[0]) / long];
        let far = |v: P2| (v[0] - p[0]) * n[0] + (v[1] - p[1]) * n[1];
        let inside = far(a[(i + 2) % 3]).signum();
        b.iter().all(|v| far(*v) * inside < 2e-5)
    });
    !apart(a, b) && !apart(b, a)
}

fn charts(who: usize, b: &Body, wanted: &dyn Fn(&Face) -> bool) -> Vec<Chart> {
    let normals: Vec<V3> = b.f.iter().map(|f| plane(&b.v, &f.q)).collect();
    let mut edges: HashMap<(usize, usize, usize), Vec<usize>> = HashMap::new();
    let border = |f: &Face| (0..f.q.len()).map(|k| { let (x, y) = (f.q[k], f.q[(k + 1) % f.q.len()]); (x.min(y), x.max(y), f.part.unwrap_or(0)) }).collect::<Vec<_>>();
    let mut order: Vec<usize> = (0..b.f.len()).filter(|i| wanted(&b.f[*i])).collect();
    order.iter().for_each(|&i| border(&b.f[i]).into_iter().for_each(|e| edges.entry(e).or_default().push(i)));
    order.sort_by(|x, y| len(normals[*y]).total_cmp(&len(normals[*x])));
    let mut done = vec![false; b.f.len()];
    let mut out = vec![];
    for &seed in &order {
        if done[seed] {
            continue;
        }
        let grow = |axis: V3, strict: bool| {
            let u = side(axis);
            let v = cross(axis, u);
            let flat = |f: usize| b.f[f].q.iter().map(|p| [dot(b.v[*p], u), dot(b.v[*p], v)]).collect::<Vec<P2>>();
            let (mut mine, mut seen, mut all): (Vec<(usize, Vec<P2>)>, Vec<usize>, Vec<[P2; 3]>) = (vec![], vec![seed], vec![]);
            let mut next = 0;
            while next < seen.len() {
                let i = seen[next];
                next += 1;
                let p = flat(i);
                if strict && i != seed {
                    let t: Vec<[P2; 3]> = cut(&b.v, &b.f[i].q).iter().map(|t| t.map(|k| p[k])).collect();
                    if t.iter().any(|t| all.iter().any(|a| overlap(t, a))) {
                        continue;
                    }
                }
                all.extend(cut(&b.v, &b.f[i].q).iter().map(|t| t.map(|k| p[k])));
                mine.push((i, p));
                for e in border(&b.f[i]) {
                    for &j in &edges[&e] {
                        if !done[j] && !seen.contains(&j) && dot(unit(normals[j]), axis) > 0.64 {
                            seen.push(j);
                        }
                    }
                }
            }
            mine
        };
        let first = unit(normals[seed]);
        let mid = unit(grow(first, false).iter().fold([0.0; 3], |s, (i, _)| add(s, normals[*i])));
        let mine = grow(if dot(mid, first) > 0.64 { mid } else { first }, true);
        mine.iter().for_each(|m| done[m.0] = true);
        // turned so that it takes the least room
        let room = b.f[seed].part.map_or(1.0, |p| b.room[p]).clamp(0.05, 20.0);
        let spun = |deg: f32| {
            let (s, c) = deg.to_radians().sin_cos();
            let at = |p: &P2| [(p[0] * c - p[1] * s) * room, (p[0] * s + p[1] * c) * room];
            let (lo, hi) = mine.iter().flat_map(|m| &m.1).map(at).fold(([f32::MAX; 2], [f32::MIN; 2]), |(l, h), p| ([l[0].min(p[0]), l[1].min(p[1])], [h[0].max(p[0]), h[1].max(p[1])]));
            ([hi[0] - lo[0], hi[1] - lo[1]], mine.iter().map(|(i, l)| (who, *i, l.iter().map(|p| { let p = at(p); [p[0] - lo[0], p[1] - lo[1]] }).collect())).collect())
        };
        let (size, faces) = (0..18).map(|k| spun(k as f32 * 5.0)).min_by(|a, b| (a.0[0] * a.0[1]).total_cmp(&(b.0[0] * b.0[1]))).unwrap_or_else(|| spun(0.0));
        out.push(Chart { faces, size, spot: [0.0; 2], lying: false });
    }
    out
}

/// Every piece as low as it can, over the line of those before it
fn pack(all: &mut [Chart], scale: f32, wide: f32, high: f32) -> bool {
    let mut line = vec![(0.0f32, 0.0f32, wide)]; // from, height, width
    for c in all {
        let box_ = c.size.map(|v| (v * scale).ceil() + GAP);
        let mut best: Option<(f32, f32, f32, bool)> = None;
        for lying in [false, true] {
            let (w, h) = if lying { (box_[1], box_[0]) } else { (box_[0], box_[1]) };
            for (i, s) in line.iter().enumerate() {
                if s.0 + w > wide {
                    break;
                }
                let y = line[i..].iter().take_while(|k| k.0 < s.0 + w).map(|k| k.1).fold(0.0, f32::max);
                if y + h <= high && best.is_none_or(|b| y + h < b.0) {
                    best = Some((y + h, s.0, y, lying));
                }
            }
        }
        let Some((top, x, y, lying)) = best else { return false };
        (c.spot, c.lying) = ([x, y], lying);
        let end = x + if lying { box_[1] } else { box_[0] };
        let mut next = vec![];
        for &(from, h, w) in &line {
            if from < x {
                next.push((from, h, w.min(x - from)));
            }
            if from + w > end {
                let a = from.max(end);
                next.push((a, h, from + w - a));
            }
        }
        next.push((x, top, end - x));
        next.sort_by(|a, b| a.0.total_cmp(&b.0));
        line = next.into_iter().filter(|s| s.2 > 0.0).collect();
    }
    true
}

/// For each body, face and corner, its place in the drawing, in pixels
pub fn wrap(bodies: &[Body], plain: &[usize], side: usize) -> Result<Vec<Vec<Vec<P2>>>, String> {
    let mut out: Vec<Vec<Vec<P2>>> = bodies.iter().map(|b| b.f.iter().map(|f| {
        let k = plain.iter().position(|c| *c == f.c).unwrap_or(0);
        vec![[(k as f32 + 0.5) * side as f32 / 32.0, row(side) as f32 / 2.0]; f.q.len()]
    }).collect()).collect();
    let mut all: Vec<Chart> = share(bodies.len(), |i| charts(i, &bodies[i], &|f| f.part.is_some() && !plain.contains(&f.c))).into_iter().flatten().collect();
    if all.is_empty() {
        return Ok(out);
    }
    all.sort_by(|a, b| b.size[0].max(b.size[1]).total_cmp(&a.size[0].max(a.size[1])));
    let top = (row(side) * 2) as f32;
    let (wide, high) = (side as f32 - GAP, side as f32 - top - GAP);
    let area: f32 = all.iter().map(|c| c.size[0] * c.size[1]).sum();
    let (mut lo, mut hi) = (0.0, (wide * high / area.max(1e-9)).sqrt());
    for _ in 0..12 {
        let mid = (lo + hi) / 2.0;
        if pack(&mut all, mid, wide, high) { lo = mid } else { hi = mid }
    }
    if lo == 0.0 || !pack(&mut all, lo, wide, high) {
        return Err(format!("the piece has {} loose patches, and they do not fit in a drawing of {side} pixels: give a larger size", all.len()));
    }
    for c in &all {
        for (b, f, l) in &c.faces {
            out[*b][*f] = l.iter().map(|p| { let p = if c.lying { [p[1], p[0]] } else { *p }; [p[0] * lo + c.spot[0] + GAP, p[1] * lo + c.spot[1] + GAP + top] }).collect();
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn no_two_faces_share_a_pixel() {
        // a tube that turns over itself
        let (mut v, mut f) = (vec![], vec![]);
        for i in 0..40 {
            let a = i as f32 * 0.4;
            for k in 0..8 {
                let t = k as f32 * std::f32::consts::TAU / 8.0;
                let r = 1.0 + 0.2 * t.cos();
                v.push([a.cos() * r, a.sin() * r, 0.2 * t.sin() + a * 0.08]);
            }
        }
        for i in 0..39 {
            for k in 0..8 {
                let q = vec![i * 8 + k, i * 8 + (k + 1) % 8, (i + 1) * 8 + (k + 1) % 8, (i + 1) * 8 + k];
                f.push(Face { q, c: 0, soft: false, part: Some(0) });
            }
        }
        let b = Body { name: "b".into(), w: vec![vec![]; v.len()], v, f, names: vec!["a".into()], swing: vec![0], edge: vec![0.0], facet: vec![0.0], line: vec![0.0], room: vec![1.0], off: false, one: vec![-1.0] };
        let uv = wrap(&[b], &[], 256).unwrap();
        let t: Vec<[P2; 3]> = uv[0].iter().flat_map(|q| [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]).collect();
        for i in 0..t.len() {
            assert!(t[i].iter().flatten().all(|v| (0.0..=256.0).contains(v)));
            assert!((0..i).all(|j| !overlap(&t[i].map(|p| p.map(|v| v / 100.0)), &t[j].map(|p| p.map(|v| v / 100.0)))), "{i}");
        }
    }
}
