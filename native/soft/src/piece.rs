//! What soft/describe.py writes, and the shapes ready to be drawn.

use crate::json::Json;
use crate::maths::*;
use crate::space::*;
use std::collections::HashMap;

pub type Weights = Vec<(usize, f32)>;
pub struct Body {
    pub name: String,
    pub v: Vec<V3>,
    pub w: Vec<Weights>,
    pub f: Vec<Face>,
    pub names: Vec<String>,
    pub swing: Vec<usize>,
    pub line: Vec<f32>,
    pub room: Vec<f32>,
    pub edge: Vec<f32>,  // metres of the line on its edges
    pub facet: Vec<f32>, // how much lighter or darker each face is by where it looks
    pub off: bool,
    pub one: Vec<f32>, // parts that are pieces of the same skin, cut edge to edge, have the same number. -1: it is a skin by itself
}
#[derive(Clone)]
pub struct Face {
    pub q: Vec<usize>,
    pub c: usize,
    pub soft: bool,
    pub part: Option<usize>, // none: it is the line of ink
}
pub struct Stripe {
    pub parts: Vec<String>,
    pub from: V3,
    pub way: V3,
    pub both: bool,
    pub lo: f32,
    pub hi: f32,
    pub bands: Vec<(f32, usize)>,
}
/// The points of the piece are kept with y backwards; what is painted is said with f forward
pub fn flip(p: V3) -> V3 {
    [p[0], -p[1], p[2]]
}

pub fn num(j: &Json) -> Result<f32, String> {
    let v = j.num()? as f32;
    if v.is_finite() { Ok(v) } else { Err("a number is too large".into()) }
}
pub fn nums(j: &Json) -> Result<Vec<f32>, String> {
    j.list()?.iter().map(num).collect()
}
pub fn many<const N: usize>(j: &Json) -> Result<[f32; N], String> {
    nums(j)?.try_into().map_err(|_| format!("{N} numbers were expected"))
}
pub fn whole(j: &Json) -> Result<usize, String> {
    Ok(j.num()?.max(0.0) as usize)
}
pub fn yes(j: &Json) -> bool {
    matches!(j, Json::Bool(true)) || matches!(j, Json::Num(n) if *n != 0.0)
}
pub fn words(j: &Json) -> Result<Vec<String>, String> {
    j.list()?.iter().map(|s| s.text().map(String::from)).collect()
}
pub fn points(j: &Json) -> Result<Vec<V3>, String> {
    Ok(nums(j)?.as_chunks::<3>().0.iter().map(|p| flip(*p)).collect())
}

pub fn body(j: &Json, bones: usize, colours: usize) -> Result<Body, String> {
    let (v, names) = (points(j.need("v")?)?, words(j.need("names")?)?);
    let w = j.need("w")?.list()?.iter().map(|w| Ok(nums(w)?.as_chunks::<2>().0.iter().map(|p| (p[0] as usize, p[1])).collect())).collect::<Result<Vec<Weights>, String>>()?;
    let (c, soft, pid) = (j.need("c")?.list()?, j.need("soft")?.list()?, j.need("pid")?.list()?);
    let mut f = vec![];
    for (i, q) in j.need("f")?.list()?.iter().enumerate() {
        let mut q = q.list()?.iter().map(whole).collect::<Result<Vec<_>, _>>()?;
        q.reverse(); // the other hand, because y looks back
        let get = |l: &[Json]| l.get(i).ok_or("a face without all its facts".to_string()).and_then(whole);
        f.push(Face { q, c: get(c)?, soft: get(soft)? > 0, part: Some(get(pid)?) });
    }
    let good = w.len() == v.len() && w.iter().flatten().all(|k| k.0 < bones) && f.iter().all(|f| f.q.len() > 2 && f.c < colours && f.part.is_some_and(|p| p < names.len()) && f.q.iter().all(|i| *i < v.len()));
    if !good {
        return Err("the piece names points, bones or colours that are not there".into());
    }
    Ok(Body { name: j.need("name")?.text()?.into(), swing: j.need("swing")?.list()?.iter().map(whole).collect::<Result<_, _>>()?, line: nums(j.need("line")?)?, room: nums(j.need("room")?)?, edge: nums(j.need("edge")?)?, facet: nums(j.need("facet")?)?, off: yes(j.need("off")?), one: nums(j.need("one")?)?, v, w, f, names })
}

pub fn stripe(j: &Json) -> Result<Stripe, String> {
    let [n, from, way, both, lo, hi, bands] = j.list()? else { return Err("a stripe has seven things".into()) };
    Ok(Stripe { parts: words(n)?, from: many(from)?, way: many(way)?, both: yes(both), lo: num(lo)?, hi: num(hi)?, bands: bands.list()?.iter().map(|b| { let b: [f32; 2] = many(b)?; Ok((b[0], b[1] as usize)) }).collect::<Result<_, String>>()? })
}

/// Normal of a face of any number of corners, as long as its area
pub fn plane(v: &[V3], q: &[usize]) -> V3 {
    (1..q.len() - 1).fold([0.0; 3], |n, k| add(n, cross(sub(v[q[k]], v[q[0]]), sub(v[q[k + 1]], v[q[0]]))))
}
pub fn middle(v: &[V3], q: &[usize]) -> V3 {
    mul(q.iter().fold([0.0; 3], |s, i| add(s, v[*i])), 1.0 / q.len() as f32)
}
/// How a face is cut in triangles, in numbers of its corners
pub fn cut(v: &[V3], q: &[usize]) -> Vec<[usize; 3]> {
    if q.len() == 3 {
        return vec![[0, 1, 2]];
    }
    let n = plane(v, q);
    if q.len() == 4 {
        let bad = |a: [usize; 3]| dot(cross(sub(v[q[a[1]]], v[q[a[0]]]), sub(v[q[a[2]]], v[q[a[0]]])), n) < 0.0;
        let first = len(sub(v[q[0]], v[q[2]])) <= len(sub(v[q[1]], v[q[3]]));
        let (a, b) = ([[0, 1, 2], [0, 2, 3]], [[0, 1, 3], [1, 2, 3]]);
        return if (first && !a.iter().any(|t| bad(*t))) || b.iter().any(|t| bad(*t)) { a.into() } else { b.into() };
    }
    let (mut left, mut out): (Vec<usize>, Vec<[usize; 3]>) = ((0..q.len()).collect(), vec![]);
    let at = |i: usize| v[q[i]];
    while left.len() > 3 {
        let m = left.len();
        let ear = (0..m).find(|&i| {
            let t = [left[(i + m - 1) % m], left[i], left[(i + 1) % m]];
            let turn = |a: V3, b: V3, c: V3| dot(cross(sub(b, a), sub(c, a)), n);
            turn(at(t[0]), at(t[1]), at(t[2])) > 0.0 && !left.iter().any(|&p| !t.contains(&p) && (0..3).all(|k| turn(at(t[k]), at(t[(k + 1) % 3]), at(p)) >= 0.0))
        }).unwrap_or(1);
        out.push([left[(ear + m - 1) % m], left[ear], left[(ear + 1) % m]]);
        left.remove(ear);
    }
    out.push([left[0], left[1], left[2]]);
    out
}
/// A number from -1 to 1 that is always the same for the same place
pub fn chance(p: V3, seed: u32) -> f32 {
    let mut h = 2_166_136_261 ^ seed;
    for v in p {
        h = (h ^ (v * 1000.0).round() as i32 as u32).wrapping_mul(16_777_619);
        h ^= h >> 13;
    }
    h = h.wrapping_mul(0x5bd1_e995);
    (h ^ h >> 15) as f32 / u32::MAX as f32 * 2.0 - 1.0
}

impl Body {
    pub fn normals(&self, v: &[V3]) -> Vec<V3> {
        let mut out = vec![[0.0; 3]; v.len()];
        for f in &self.f {
            let n = plane(v, &f.q);
            f.q.iter().for_each(|i| out[*i] = add(out[*i], n));
        }
        out.into_iter().map(|n| if len(n) > 1e-12 { unit(n) } else { [0.0, 0.0, 1.0] }).collect()
    }
    /// The line of the drawing: the same shape, a little larger and inside out. Only its far side is seen, so it draws the edge.
    /// lean: the faces that it copies; it can have less than the body, because only its edge is seen.
    /// Returns, for each new point, the one it comes from and how far it is
    pub fn ink(&mut self, colour: usize, lean: &[Face]) -> Vec<(usize, f32)> {
        let (ns, mut new, mut from, mut shell) = (self.normals(&self.v), HashMap::new(), vec![], vec![]);
        for f in lean {
            let d = f.part.map_or(0.0, |p| self.line[p]);
            if d <= 0.0 {
                continue;
            }
            let q = f.q.iter().rev().map(|&p| *new.entry(p).or_insert_with(|| { from.push((p, d)); self.v.len() + from.len() - 1 })).collect();
            shell.push(Face { q, c: colour, soft: false, part: None });
        }
        for &(p, d) in &from {
            self.v.push(add(self.v[p], mul(ns[p], d)));
            self.w.push(self.w[p].clone());
        }
        self.f.extend(shell);
        from
    }
    /// Low poly: each face in triangles, with the diagonal to one side or the other
    pub fn facets(&mut self) {
        let old = std::mem::take(&mut self.f);
        for (i, f) in old.into_iter().enumerate() {
            let parts = if f.q.len() == 4 { if chance([i as f32, 0.0, 0.0], 3) > 0.0 { vec![[0, 1, 2], [0, 2, 3]] } else { vec![[0, 1, 3], [1, 2, 3]] } } else { cut(&self.v, &f.q) };
            self.f.extend(parts.into_iter().map(|t| Face { q: t.map(|k| f.q[k]).into(), ..f.clone() }));
        }
    }
    /// Faces without area are left out, except in a face, where an expression opens them
    pub fn clean(&mut self) {
        let v = &self.v;
        self.f.retain(|f| f.soft || (1..f.q.len() - 1).map(|k| len(cross(sub(v[f.q[k]], v[f.q[0]]), sub(v[f.q[k + 1]], v[f.q[0]])))).sum::<f32>() > 1e-8);
    }
    /// Where two faces of a part meet at an angle, or change of colour: that is where a drawing has its inner lines
    pub fn edges(&self) -> Vec<([V3; 2], usize)> {
        let mut at: HashMap<(usize, usize), (V3, usize, Option<usize>)> = HashMap::new();
        let (mut out, limit) = (vec![], 24f32.to_radians().cos());
        for f in &self.f {
            let Some(p) = f.part.filter(|p| self.edge[*p] > 0.0) else { continue };
            let n = unit(plane(&self.v, &f.q));
            for (k, &a) in f.q.iter().enumerate() {
                let b = f.q[(k + 1) % f.q.len()];
                match at.entry((a.min(b), a.max(b))) {
                    std::collections::hash_map::Entry::Occupied(e) => {
                        if e.get().2 == f.part && (e.get().1 != f.c || dot(e.get().0, n) < limit) {
                            out.push(([self.v[a], self.v[b]], p));
                        }
                    }
                    std::collections::hash_map::Entry::Vacant(e) => { e.insert((n, f.c, f.part)); }
                }
            }
        }
        out
    }
    pub fn part(&self, f: &Face) -> &str {
        f.part.map_or("", |p| &self.names[p])
    }
}

/// A body ready for the card: each point once for each normal and place in the drawing
pub struct Solid {
    pub name: String,
    pub off: bool,
    pub point: Vec<usize>, // which one of the body it is
    pub at: Vec<V3>,
    pub n: Vec<V3>,
    pub uv: Vec<[f32; 2]>,
    pub shade: Vec<f32>,
    pub w: Vec<Weights>,
    pub tris: Vec<[u32; 3]>,
    pub ink: Vec<bool>,
    pub shapes: Vec<(String, Vec<V3>)>, // how much each point moves
}

/// The normal of each corner of each face. Two faces share theirs if they lean apart less than `most`; in low poly, only those of a soft face
pub fn corners(b: &Body, flat: bool, most: impl Fn(&Face) -> f32) -> Vec<Vec<V3>> {
    // a mouth that is closed has faces without area until it opens: they look ahead, as the face does
    let planes: Vec<V3> = b.f.iter().map(|f| unit(plane(&b.v, &f.q))).map(|n| if len(n) > 0.5 { n } else { [0.0, -1.0, 0.0] }).collect();
    let mut of: Vec<Vec<(usize, usize)>> = vec![vec![]; b.v.len()];
    for (i, f) in b.f.iter().enumerate() {
        f.q.iter().enumerate().for_each(|(k, p)| of[*p].push((i, k)));
    }
    let mut out: Vec<Vec<V3>> = b.f.iter().zip(&planes).map(|(f, n)| vec![*n; f.q.len()]).collect();
    let limit: Vec<f32> = b.f.iter().map(|f| most(f).to_radians().cos()).collect();
    for (p, mine) in of.iter().enumerate() {
        let next = |(i, k): (usize, usize)| { let q = &b.f[i].q; [q[(k + 1) % q.len()], q[(k + q.len() - 1) % q.len()]] };
        let mut group: Vec<usize> = (0..mine.len()).collect();
        for x in 0..mine.len() {
            for y in 0..x {
                let (i, j) = (mine[x].0, mine[y].0);
                let soft = if flat { b.f[i].soft && b.f[j].soft } else { dot(planes[i], planes[j]) >= limit[i] };
                if soft && next(mine[x]).iter().any(|a| next(mine[y]).contains(a)) {
                    let (from, to) = (group[x], group[y]);
                    group.iter_mut().for_each(|g| if *g == from { *g = to });
                }
            }
        }
        for g in 0..mine.len() {
            let sum = mine.iter().zip(&group).filter(|(_, k)| **k == g).fold([0.0; 3], |s, (&m, _)| {
                let [a, c] = next(m).map(|q| sub(b.v[q], b.v[p]));
                add(s, mul(planes[m.0], angle(a, c)))
            });
            if len(sum) > 1e-9 {
                mine.iter().zip(&group).filter(|(_, k)| **k == g).for_each(|(&(i, k), _)| out[i][k] = unit(sum));
            }
        }
    }
    out
}

/// uv and shade: of each corner of each face
pub fn solid(b: &Body, normals: &[Vec<V3>], uv: &[Vec<[f32; 2]>], shade: &[Vec<f32>], looks: &[(String, Vec<V3>)]) -> Solid {
    let mut o = Solid { name: b.name.clone(), off: b.off, point: vec![], at: vec![], n: vec![], uv: vec![], shade: vec![], w: vec![], tris: vec![], ink: vec![], shapes: vec![] };
    let mut known = HashMap::new();
    for (i, f) in b.f.iter().enumerate() {
        let at: Vec<u32> = f.q.iter().enumerate().map(|(k, &p)| {
            let (n, t, s) = (normals[i][k], uv[i][k], shade.get(i).map_or(1.0, |s| s[k]));
            *known.entry((p, n.map(|v| (v * 2000.0).round() as i32), t.map(f32::to_bits), (s * 255.0).round() as u8)).or_insert_with(|| {
                o.point.push(p);
                o.at.push(b.v[p]);
                o.n.push(n);
                o.uv.push(t);
                o.shade.push(s);
                o.w.push(b.w[p].clone());
                o.at.len() as u32 - 1
            })
        }).collect();
        for t in cut(&b.v, &f.q) {
            o.tris.push(t.map(|k| at[k]));
            o.ink.push(f.part.is_none());
        }
    }
    o.shapes = looks.iter().map(|(k, v)| (k.clone(), o.point.iter().map(|&p| sub(v[p], b.v[p])).collect())).collect();
    o
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn a_face_with_a_hollow_is_cut_inside() {
        let v: Vec<V3> = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (2.0, 1.0), (0.0, 4.0)].map(|(x, y)| [x, y, 0.0]).into();
        let q = [0, 1, 2, 3, 4];
        let area: f32 = cut(&v, &q).iter().map(|t| { let p = t.map(|k| v[k]); let a = cross(sub(p[1], p[0]), sub(p[2], p[0]))[2]; assert!(a > 0.0); a / 2.0 }).sum();
        assert!((area - 10.0).abs() < 1e-4, "{area}");
    }
}
