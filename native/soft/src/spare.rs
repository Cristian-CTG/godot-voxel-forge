//! Fewer triangles with the same look: what is never seen goes away, and points that do not change the shape are joined to their neighbours.
//! Where the skin bends nothing is touched: its loops are there for a reason.

use crate::maths::*;
use crate::motion::{Clip, Rig};
use crate::photo::bent;
use crate::piece::*;
use crate::space::*;
use std::collections::{HashMap, HashSet};

/// Some moments of every clip, and how it was modelled
pub fn moments(rig: &Rig, clips: &[Clip], each: usize) -> Vec<Vec<Place>> {
    std::iter::once(rig.pose(&rig.still())).chain(clips.iter().flat_map(|c| (0..each).map(move |k| &c.frames[(c.frames.len() - 1) * k / each]).map(|f| rig.pose(f)))).collect()
}
pub fn placed(b: &Body, rig: &Rig, now: &[Place]) -> Vec<V3> {
    if rig.bones.is_empty() { b.v.clone() } else { b.v.iter().zip(&b.w).map(|(p, w)| bent(rig, now, *p, w)).collect() }
}

/// Takes away the faces that nobody can see at any moment. What can be taken off covers nothing, and a face that an expression moves stays. Returns how many triangles
pub fn hidden(bodies: &mut [Body], rig: &Rig, clips: &[Clip], moving: &HashSet<usize>) -> usize {
    let ways: Vec<V3> = (0..96).map(|i| { let z = 1.0 - (i as f32 + 0.5) / 96.0; let (s, c) = (i as f32 * 2.399_963).sin_cos(); let r = (1.0 - z * z).sqrt(); [c * r, s * r, z] }).collect();
    // what covered each way the last time is what most likely covers it now
    let mut left: Vec<(usize, usize, Vec<u32>)> = bodies.iter().enumerate().flat_map(|(i, b)| (0..b.f.len()).filter(move |f| !(b.name == "face" && b.f[*f].q.iter().any(|p| moving.contains(p)))).map(move |f| (i, f, vec![]))).collect();
    let look = |now: &[Place], left: Vec<(usize, usize, Vec<u32>)>, alone: bool| {
        let each = |n: usize, work: &(dyn Fn(usize) -> Option<Vec<u32>> + Sync)| -> Vec<Option<Vec<u32>>> { if alone { (0..n).map(work).collect() } else { share(n, work) } };
        let v: Vec<Vec<V3>> = bodies.iter().map(|b| placed(b, rig, now)).collect();
        type Soup = Vec<([V3; 3], u32)>;
        let soup = |own: Option<usize>| -> (Soup, Tree) {
            let mut l: Soup = bodies.iter().enumerate().filter(|(i, b)| !b.off || Some(*i) == own).flat_map(|(i, b)| { let v = &v[i]; b.f.iter().flat_map(move |f| cut(&b.v, &f.q).into_iter().map(move |t| (t.map(|k| v[f.q[k]]), 0))) }).collect();
            l.iter_mut().enumerate().for_each(|(i, t)| t.1 = i as u32);
            (l.clone(), Tree::new(l))
        };
        let soups: Vec<Option<(Soup, Tree)>> = (0..=bodies.len()).map(|i| match i {
            0 => left.iter().any(|l| !bodies[l.0].off).then(|| soup(None)),
            i => (bodies[i - 1].off && left.iter().any(|l| l.0 == i - 1)).then(|| soup(Some(i - 1))),
        }).collect();
        let dark = each(left.len(), &|k| {
            let (i, f, last) = &left[k];
            let (q, v) = (&bodies[*i].f[*f].q, &v[*i]);
            let (tris, tree) = soups[if bodies[*i].off { i + 1 } else { 0 }].as_ref()?;
            let mut seen = Vec::with_capacity(last.len());
            // on its triangles and not on the face: the middle of a folded one is under its own fold, and there nobody sees it
            for t in cut(&bodies[*i].v, q) {
            let t = t.map(|k| q[k]);
            let n = unit(plane(v, &t));
            let (u, mid) = (side(n), middle(v, &t));
            let w = cross(n, u);
            let size = t.iter().map(|p| len(sub(v[*p], mid))).fold(0.0, f32::max);
            for p in std::iter::once(mid).chain(t.iter().enumerate().flat_map(|(k, p)| [lerp(v[*p], mid, 0.08), lerp(mul(add(v[*p], v[t[(k + 1) % 3]]), 0.5), mid, 0.08)])) {
                let p = add(p, mul(n, (size * 0.01).clamp(1e-5, 5e-4)));
                for d in &ways {
                    let d = add(add(mul(u, d[0]), mul(w, d[1])), mul(n, d[2]));
                    let by = last.get(seen.len()).copied().filter(|t| tris.get(*t as usize).is_some_and(|t| crosses(&t.0, p, d)));
                    seen.push(match by { Some(t) => t, None => tree.blocker(p, d)? as u32 });
                }
            }
            }
            Some(seen)
        });
        left.into_iter().zip(dark).filter_map(|((i, f, _), d)| Some((i, f, d?))).collect::<Vec<_>>()
    };
    // the first moments leave few faces. Then each processor looks at its own piece of the clips
    let all = moments(rig, clips, 8);
    let first = all.len().min(2);
    for now in &all[..first] {
        left = look(now, left, false);
    }
    let rest = &all[first..];
    let hands = std::thread::available_parallelism().map_or(4, |v| v.get()).min(rest.len().max(1));
    let size = rest.len().div_ceil(hands).max(1);
    for l in share(rest.len().div_ceil(size), |h| rest[h * size..].iter().take(size).fold(left.clone(), |l, now| if l.is_empty() { l } else { look(now, l, true) }).into_iter().map(|l| (l.0, l.1)).collect::<HashSet<_>>()) {
        left.retain(|f| l.contains(&(f.0, f.1)));
    }
    if left.is_empty() {
        return 0;
    }
    let gone: HashSet<(usize, usize)> = left.into_iter().map(|l| (l.0, l.1)).collect();
    let mut many = 0;
    for (i, b) in bodies.iter_mut().enumerate() {
        let old = std::mem::take(&mut b.f);
        for (k, f) in old.into_iter().enumerate() {
            if gone.contains(&(i, k)) { many += f.q.len() - 2 } else { b.f.push(f) }
        }
    }
    many
}

/// How far a point is from some planes, all together
#[derive(Clone, Copy, Default)]
struct Planes([f64; 10]);
impl Planes {
    fn one(n: V3, p: V3) -> Self {
        let [a, b, c] = n.map(f64::from);
        let d = -(a * f64::from(p[0]) + b * f64::from(p[1]) + c * f64::from(p[2]));
        Self([a * a, a * b, a * c, a * d, b * b, b * c, b * d, c * c, c * d, d * d])
    }
    fn add(&mut self, o: &Self) {
        self.0.iter_mut().zip(o.0).for_each(|(a, b)| *a += b);
    }
    fn far(&self, p: V3) -> f32 {
        let ([x, y, z], q) = (p.map(f64::from), &self.0);
        (q[0] * x * x + 2.0 * q[1] * x * y + 2.0 * q[2] * x * z + 2.0 * q[3] * x + q[4] * y * y + 2.0 * q[5] * y * z + 2.0 * q[6] * y + q[7] * z * z + 2.0 * q[8] * z + q[9]).max(0.0).sqrt() as f32
    }
}
fn alike(a: &Weights, b: &Weights) -> bool {
    a.len() == b.len() && a.iter().all(|x| b.iter().any(|y| x.0 == y.0 && (x.1 - y.1).abs() < 0.02))
}

/// Joins points to a neighbour while the shape moves less than `most` metres. Returns how many triangles went away
pub fn fewer(b: &mut Body, most: &dyn Fn(Option<usize>) -> f32, moving: &HashSet<usize>) -> usize {
    let old = std::mem::take(&mut b.f);
    let before: usize = old.iter().map(|f| f.q.len() - 2).sum();
    let mut groups: HashMap<Option<usize>, Vec<Face>> = HashMap::new();
    let mut order = vec![];
    for f in old {
        groups.entry(f.part).or_insert_with(|| { order.push(f.part); vec![] }).push(f);
    }
    let much: Vec<f32> = order.iter().map(|p| most(*p)).collect();
    let done = share(order.len(), |i| part(&b.v, &b.w, &groups[&order[i]], much[i], &|p| b.name == "face" && moving.contains(&p)));
    b.f = done.into_iter().flatten().collect();
    before - b.f.iter().map(|f| f.q.len() - 2).sum::<usize>()
}
fn part(v: &[V3], w: &[Weights], faces: &[Face], most: f32, kept: &dyn Fn(usize) -> bool) -> Vec<Face> {
    let mut f: Vec<Option<Face>> = faces.iter().flat_map(|f| cut(v, &f.q).into_iter().map(|t| Some(Face { q: t.map(|k| f.q[k]).into(), ..f.clone() }))).collect();
    let edge = |a: usize, b: usize| (a.min(b), a.max(b));
    let sides = |q: &[usize]| [(q[0], q[1]), (q[1], q[2]), (q[2], q[0])];
    let mut at: HashMap<usize, Vec<usize>> = HashMap::new();
    let mut edges: HashMap<(usize, usize), Vec<usize>> = HashMap::new();
    for (i, t) in f.iter().enumerate() {
        let Some(t) = t else { continue };
        t.q.iter().for_each(|p| at.entry(*p).or_default().push(i));
        sides(&t.q).iter().for_each(|e| edges.entry(edge(e.0, e.1)).or_default().push(i));
    }
    let normal = |q: &[usize]| cross(sub(v[q[1]], v[q[0]]), sub(v[q[2]], v[q[0]]));
    let mut planes: HashMap<usize, Planes> = HashMap::new();
    for t in f.iter().flatten() {
        let p = Planes::one(unit(normal(&t.q)), v[t.q[0]]);
        t.q.iter().for_each(|i| planes.entry(*i).or_default().add(&p));
    }
    // a border, and a change of colour, can only get shorter along itself
    let mut seam: HashSet<(usize, usize)> = HashSet::new();
    let mut ids: Vec<_> = edges.iter().collect();
    ids.sort_unstable_by_key(|e| *e.0);
    for (&(a, c), l) in ids {
        let colour = |i: usize| f[i].as_ref().map(|f| f.c);
        if l.len() == 2 && colour(l[0]) == colour(l[1]) {
            continue;
        }
        seam.insert((a, c));
        let n = f[l[0]].as_ref().map_or([0.0; 3], |t| unit(normal(&t.q)));
        let p = Planes::one(unit(cross(sub(v[c], v[a]), n)), v[a]);
        [a, c].iter().for_each(|i| planes.entry(*i).or_default().add(&p));
    }
    let near = |at: &HashMap<usize, Vec<usize>>, f: &[Option<Face>], p: usize| { let mut l: Vec<usize> = at[&p].iter().filter_map(|i| f[*i].as_ref()).flat_map(|t| t.q.iter().copied()).filter(|q| *q != p).collect(); l.sort_unstable(); l.dedup(); l };
    // a point that bends, or that has beside it one that does, stays
    let still: HashSet<usize> = at.keys().copied().filter(|p| !kept(*p) && near(&at, &f, *p).iter().all(|q| alike(&w[*p], &w[*q]))).collect();
    loop {
        let mut best: Option<(f32, usize, usize)> = None;
        let mut points: Vec<usize> = at.keys().copied().filter(|p| still.contains(p)).collect();
        points.sort_unstable();
        for u in points {
            let around = near(&at, &f, u);
            let bound: Vec<usize> = around.iter().copied().filter(|q| seam.contains(&edge(u, *q))).collect();
            if !bound.is_empty() && bound.len() != 2 {
                continue;
            }
            for &to in if bound.is_empty() { &around } else { &bound } {
                let mut all = planes[&u];
                all.add(&planes[&to]);
                let cost = all.far(v[to]);
                if cost > most || best.is_some_and(|b| b.0 <= cost) {
                    continue;
                }
                let mine: Vec<&Face> = at[&u].iter().filter_map(|i| f[*i].as_ref()).collect();
                let lost = mine.iter().filter(|t| t.q.contains(&to)).count();
                if near(&at, &f, to).iter().filter(|q| around.contains(q)).count() != lost || mine.len() <= lost {
                    continue;
                }
                let fits = mine.iter().filter(|t| !t.q.contains(&to)).all(|t| {
                    let q: Vec<usize> = t.q.iter().map(|p| if *p == u { to } else { *p }).collect();
                    let (a, b) = (normal(&t.q), normal(&q));
                    let long = sides(&q).iter().map(|e| len(sub(v[e.0], v[e.1]))).fold(0.0, f32::max);
                    dot(unit(a), unit(b)) > 0.85 && len(b) > long * long * 0.06
                });
                if fits {
                    best = Some((cost, u, to));
                }
            }
        }
        let Some((_, u, to)) = best else { break };
        let add = planes[&u];
        planes.entry(to).or_default().add(&add);
        for i in at.remove(&u).unwrap_or_default() {
            let Some(t) = &mut f[i] else { continue };
            if t.q.contains(&to) {
                f[i] = None;
                continue;
            }
            t.q.iter_mut().for_each(|p| if *p == u { *p = to });
            at.entry(to).or_default().push(i);
        }
        let ends: Vec<usize> = seam.iter().filter(|e| e.0 == u || e.1 == u).map(|e| if e.0 == u { e.1 } else { e.0 }).collect();
        for e in ends {
            seam.remove(&edge(u, e));
            if e != to {
                seam.insert(edge(to, e));
            }
        }
    }
    f.into_iter().flatten().collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    fn tube(rings: usize, bends: bool) -> Body {
        let v: Vec<V3> = (0..rings * 8).map(|i| { let (s, c) = ((i % 8) as f32 * 0.785_398).sin_cos(); [c * 0.1, s * 0.1, (i / 8) as f32 * 0.1] }).collect();
        let f = (0..(rings - 1) * 8).map(|i| { let (r, k) = (i / 8 * 8, i % 8); Face { q: vec![r + k, r + (k + 1) % 8, r + 8 + (k + 1) % 8, r + 8 + k], c: 0, soft: false, part: Some(0) } }).collect();
        let w = (0..v.len()).map(|i| vec![(usize::from(bends && i / 8 >= rings / 2), 1.0)]).collect();
        Body { name: "b".into(), v, w, f, names: vec!["t".into()], swing: vec![0], line: vec![0.0], room: vec![1.0], edge: vec![0.0], facet: vec![0.0], off: false, one: vec![-1.0] }
    }
    #[test]
    fn rings_that_say_nothing_go_away() {
        let mut b = tube(9, false);
        fewer(&mut b, &|_| 1e-4, &HashSet::new());
        assert_eq!(b.f.len(), 16);
    }
    #[test]
    fn the_loops_of_a_joint_stay() {
        let mut b = tube(9, true);
        fewer(&mut b, &|_| 1e-4, &HashSet::new());
        let rings: HashSet<usize> = b.f.iter().flat_map(|f| f.q.iter().map(|p| p / 8)).collect();
        assert!([0, 3, 4, 8].iter().all(|r| rings.contains(r)) && rings.len() == 4, "{rings:?}");
    }
    #[test]
    fn what_is_inside_of_another_goes_away() {
        let mut out = tube(2, false);
        out.f.push(Face { q: (0..8).rev().collect(), c: 0, soft: false, part: Some(0) });
        out.f.push(Face { q: (8..16).collect(), c: 0, soft: false, part: Some(0) });
        let mut small = tube(2, false);
        small.v.iter_mut().for_each(|p| *p = add(mul(*p, 0.5), [0.0, 0.0, 0.02]));
        let mut l = [out, small];
        let rig = Rig { bones: vec![] };
        assert_eq!(hidden(&mut l, &rig, &[], &HashSet::new()), 16);
        assert_eq!((l[0].f.len(), l[1].f.len()), (10, 0));
    }
}
