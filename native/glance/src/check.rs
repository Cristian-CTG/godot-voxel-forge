//! What is wrong with a mesh of anyone. Only what can be measured without knowing what it is meant to be: a hole, or a part that hangs in the air, can be right.

use crate::draw::{limits, mix, paint, share};
use crate::glb::{Clear, Clip};
use crate::ink::shown;
use crate::json::quote;
use crate::maths::*;
use crate::pose::{Body, Pose, Tri};
use crate::tree::{around, Tree};
use std::collections::HashMap;
use std::sync::atomic::{AtomicI64, Ordering};
use std::sync::OnceLock;

const FULL: usize = 400_000; // triangles that are compared with each other
const PAIRS: i64 = 600_000_000; // work at most in comparing them: equal triangles in the same place would never end
const INK: f32 = 0.008; // a line of ink is never farther than this from what it draws, for each metre of the piece

pub struct Fault {
    pub kind: &'static str,
    pub text: String,
    pub at: V3,
    pub n: V3,
    pub who: Vec<u32>, // parts
}
#[derive(Default)]
pub struct Report {
    pub fix: Vec<Fault>,
    pub more: Vec<String>, // to fix, in no place that can be shown
    pub notes: Vec<String>,
}
fn v(p: V3) -> String {
    format!("({:.3}, {:.3}, {:.3})", p[0], p[1], p[2])
}
/// Centimetres, with more detail for what is small
fn cm(m: f32) -> String {
    let c = m * 100.0;
    if c.abs() < 1.0 { format!("{c:.2} cm") } else { format!("{c:.1} cm") }
}
fn several(n: usize, what: &str) -> String {
    format!("{n} {what}{}", if n == 1 { "" } else { "s" })
}

struct Scene<'a> {
    body: &'a Body,
    tree: Tree,
    n: Vec<V3>,
    size: f32, // its longest side
    eps: f32,
}
impl Scene<'_> {
    fn tri(&self, i: usize) -> &Tri {
        &self.body.tris[i]
    }
    fn double(&self, i: usize) -> bool {
        self.body.file.looks[self.tri(i).look as usize].double
    }
    fn mid(&self, i: usize) -> V3 {
        mix(self.tree.p[i], [1.0 / 3.0; 3])
    }
    /// Can an eye see that place? From outside, or from inside a room: then there is air around it, and not a solid
    fn visible(&self, p: V3, n: V3) -> bool {
        let t = unit(cross(n, if n[1].abs() > 0.9 { [1.0, 0.0, 0.0] } else { [0.0, 1.0, 0.0] }));
        let u = cross(n, t);
        (0..17).filter(|i| {
            let (h, a) = (1.0 - *i as f32 / 17.0 * 0.85, *i as f32 * 2.399_963); // from straight ahead to almost beside
            let r = (1.0 - h * h).sqrt();
            let d = add(mul(n, h), add(mul(t, r * a.cos()), mul(u, r * a.sin())));
            let l: Vec<(f32, usize, bool)> = self.tree.hits(p, d).into_iter().map(|(far, j)| (far, j, dot(self.n[j], d) > 0.0)).collect();
            let mut into = 0;
            // two that touch are at the same distance: first it goes out of one, and then into the other
            for near in l.chunk_by(|a, b| b.0 - a.0 < self.eps) {
                let out = near.iter().filter(|h| h.2).count() as i32;
                if into < out { // it goes out of something without having gone in: the place is inside
                    return false;
                }
                into += near.len() as i32 - 2 * out;
            }
            // from outside, what has its face towards the eye covers it. Or the eye is in the air between both
            l.iter().all(|(_, j, out)| !out && !self.double(*j)) || l.first().is_some_and(|f| f.0 > self.size * 0.1)
        }).count() > 1
    }
}

type Flat = [f32; 2];
fn turn(a: Flat, b: Flat, c: Flat) -> f32 {
    (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
}
/// What two triangles have in common
fn clip(s: [Flat; 3], c: [Flat; 3]) -> Vec<Flat> {
    let mut r = s.to_vec();
    let side = turn(c[0], c[1], c[2]).signum();
    for i in 0..3 {
        let (a, b) = (c[i], c[(i + 1) % 3]);
        let mut out = vec![];
        for j in 0..r.len() {
            let (p, q) = (r[j], r[(j + 1) % r.len()]);
            let (x, y) = (turn(a, b, p) * side, turn(a, b, q) * side);
            if x >= 0.0 {
                out.push(p);
            }
            if (x >= 0.0) != (y >= 0.0) {
                out.push([0, 1].map(|k| p[k] + (q[k] - p[k]) * x / (x - y)));
            }
        }
        r = out;
        if r.len() < 3 {
            return vec![];
        }
    }
    r
}

/// Two faces in the same plane, seen from the same side, that do not look the same: each pixel shows one or the other
fn flicker(s: &Scene, out: &mut Report) {
    let seam = (s.size * 0.0006).min(0.001);
    let least = (s.size * s.size * 0.5e-4).min(1.5e-4); // square metres from which it shows
    let (many, left) = (s.n.len(), AtomicI64::new(PAIRS));
    let found: Vec<OnceLock<Vec<(f32, usize, usize, V3, V3)>>> = (0..many.div_ceil(256)).map(|_| OnceLock::new()).collect();
    let one = |i: usize, l: &mut Vec<(f32, usize, usize, V3, V3)>| {
        let looks = &s.body.file.looks;
        let (a, na) = (&s.tree.p[i], s.n[i]);
        if na == [0.0; 3] || looks[s.tri(i).look as usize].clear == Clear::Mix || left.load(Ordering::Relaxed) <= 0 {
            return;
        }
        let ax = (0..3).max_by(|x, y| na[*x].abs().total_cmp(&na[*y].abs())).unwrap_or(0);
        let flat = |p: V3| [p[(ax + 1) % 3] - a[0][(ax + 1) % 3], p[(ax + 2) % 3] - a[0][(ax + 2) % 3]];
        let [lo, hi] = around(a);
        let mut seen = 0;
        s.tree.near(lo.map(|v| v - seam), hi.map(|v| v + seam), |j| {
            seen += 1;
            let j = j as usize;
            let lean = dot(na, s.n[j]);
            if j <= i || lean.abs() < 0.9998 || looks[s.tri(j).look as usize].clear == Clear::Mix || lean < 0.0 && !s.double(i) && !s.double(j) {
                return;
            }
            seen += 30;
            let b = &s.tree.p[j];
            let (fa, fb) = (a.map(flat), b.map(flat));
            let both = clip(fa, fb);
            let area = (2..both.len()).map(|k| turn(both[0], both[k - 1], both[k]).abs() * 0.5).sum::<f32>() / na[ax].abs();
            if both.is_empty() || area < least * 1e-3 {
                return;
            }
            let mid = [0, 1].map(|k| both.iter().map(|p| p[k]).sum::<f32>() / both.len() as f32);
            let share = |t: &[Flat; 3], p: Flat| { let k = turn(t[0], t[1], t[2]); let (v, w) = (turn(t[0], p, t[2]) / k, turn(t[0], t[1], p) / k); [1.0 - v - w, v, w] };
            let (mut hits, mut at, mut side) = (0, None, na);
            for p in std::iter::once(mid).chain(both.iter().map(|p| [0, 1].map(|k| mid[k] + (p[k] - mid[k]) * 0.8))) {
                let (ea, eb) = (share(&fa, p), share(&fb, p));
                let (pa, pb) = (mix(*a, ea), mix(*b, eb));
                if dot(sub(pa, pb), na).abs() > seam {
                    continue;
                }
                let ink = |i: usize, e: V3| {
                    let (c, glow) = paint(s.body, s.tri(i), e, [0.0; 2]);
                    let solid = !matches!(looks[s.tri(i).look as usize].clear, Clear::Cut(v) if c[3] < v);
                    solid.then(|| [c[0], c[1], c[2], glow[0], glow[1], glow[2]].map(shown))
                };
                let (Some(x), Some(y)) = (ink(i, ea), ink(j, eb)) else { continue };
                if x.iter().zip(y).all(|(x, y)| x.abs_diff(y) < 10) {
                    continue;
                }
                let visible = |i: usize, n: V3| s.double(i) || dot(s.n[i], n) > 0.0;
                if let Some(n) = [na, mul(na, -1.0)].into_iter().find(|n| visible(i, *n) && visible(j, *n) && s.visible(add(pa, mul(*n, seam * 1.5)), *n)) {
                    hits += 1;
                    (at, side) = (at.or(Some(pa)), n);
                }
            }
            if let Some(p) = at {
                seen += 300;
                l.push((area * hits as f32 / (both.len() + 1) as f32, i, j, p, side));
            }
        });
        left.fetch_sub(seen, Ordering::Relaxed);
    };
    share(found.len(), usize::MAX, &|k| {
        let mut l = vec![];
        (k * 256..((k + 1) * 256).min(many)).for_each(|i| one(i, &mut l));
        let _ = found[k].set(l);
    });
    if left.into_inner() <= 0 {
        out.notes.push("so many faces are in the same place that not all of them were compared: some that flicker may be missing here".into());
    }
    // one for each two parts and each side
    let mut all: HashMap<(u32, u32, [i32; 3]), (f32, f32, V3, V3)> = HashMap::new();
    for (area, i, j, p, n) in found.into_iter().flat_map(|l| l.into_inner().unwrap_or_default()) {
        let (a, b) = (s.tri(i).part, s.tri(j).part);
        let q = all.entry((a.min(b), a.max(b), n.map(|v| v.round() as i32))).or_insert((0.0, 0.0, p, n));
        q.0 += area;
        if area > q.1 {
            (q.1, q.2, q.3) = (area, p, n);
        }
    }
    let mut all: Vec<_> = all.into_iter().filter(|q| q.1.0 >= least).collect();
    all.sort_by(|a, b| b.1.0.total_cmp(&a.1.0).then(a.0.cmp(&b.0)));
    for ((a, b, _), (area, _, at, n)) in all {
        let name = |i: u32| &s.body.parts[i as usize].name;
        let who = if a == b { format!("both of '{}'", name(a)) } else { format!("'{}' and '{}'", name(a), name(b)) };
        let area = area * 1e4;
        out.fix.push(Fault { kind: "flicker", text: format!("two faces flicker, {} cm2 at {}, facing {}: {who}. Leave 4 mm between them or bury one", if area < 1.0 { format!("{area:.2}") } else { format!("{area:.0}") }, v(at), v(n)), at, n, who: vec![a, b] });
    }
}

/// Triangles joined by an edge that only the two of them have
struct Lump {
    tris: Vec<u32>,
    odd: Vec<bool>, // it goes around the other way than the first one
    torn: bool,     // going around by two ways gives two answers: nobody knows which is its outside
    border: usize,  // edges of one triangle, or of more than two
    edges: usize,
}
fn lumps(body: &Body, pose: &Pose) -> Vec<Lump> {
    let mut known: HashMap<(u32, [u32; 3]), u32> = HashMap::new();
    let mut same = vec![u32::MAX; pose.at.len()]; // many files repeat a corner for each face: those of the same part and place are one
    for t in &body.tris {
        for c in t.c {
            let next = known.len() as u32;
            same[c as usize] = *known.entry((t.part, pose.at[c as usize].map(|v| (v + 0.0).to_bits()))).or_insert(next);
        }
    }
    drop(known);
    let sides = |i: usize| { let c = body.tris[i].c.map(|c| same[c as usize]); [(c[0], c[1]), (c[1], c[2]), (c[2], c[0])] };
    let mut edges: HashMap<(u32, u32), (u32, [u32; 2], [bool; 2])> = HashMap::new();
    for i in 0..body.tris.len() {
        for (a, b) in sides(i).into_iter().filter(|(a, b)| a != b) {
            let e = edges.entry((a.min(b), a.max(b))).or_insert((0, [0; 2], [false; 2]));
            if e.0 < 2 {
                (e.1[e.0 as usize], e.2[e.0 as usize]) = (i as u32, a < b);
            }
            e.0 += 1;
        }
    }
    let mut way: Vec<Option<bool>> = vec![None; body.tris.len()];
    let mut out = vec![];
    for first in 0..body.tris.len() {
        if way[first].is_some() {
            continue;
        }
        way[first] = Some(false);
        let mut l = Lump { tris: vec![first as u32], odd: vec![], torn: false, border: 0, edges: 0 };
        let mut next = 0;
        while let Some(i) = l.tris.get(next).copied() {
            next += 1;
            let mine = way[i as usize].unwrap_or(false);
            for (a, b) in sides(i as usize).into_iter().filter(|(a, b)| a != b) {
                let Some((many, who, dir)) = edges.get(&(a.min(b), a.max(b))) else { continue };
                l.edges += 1;
                if *many != 2 {
                    l.border += 1;
                    continue;
                }
                let other = who[usize::from(who[0] == i)];
                let theirs = mine ^ (dir[0] == dir[1]); // two neighbours go along their edge in opposite ways
                match way[other as usize] {
                    None => {
                        way[other as usize] = Some(theirs);
                        l.tris.push(other);
                    }
                    Some(w) => l.torn |= w != theirs,
                }
            }
        }
        l.odd = l.tris.iter().map(|t| way[*t as usize] == Some(true)).collect();
        out.push(l);
    }
    out
}
/// Some of them, the large ones more often
fn some(s: &Scene, l: &[u32], many: usize) -> Vec<usize> {
    let area = |i: u32| { let p = &s.tree.p[i as usize]; let n = cross(sub(p[1], p[0]), sub(p[2], p[0])); dot(n, n).sqrt() };
    let all: f32 = l.iter().map(|i| area(*i)).sum();
    let (mut sum, mut next, mut out) = (0.0, 0.0, vec![]);
    for i in l.iter().filter(|i| s.n[**i as usize] != [0.0; 3]) {
        sum += area(*i);
        if sum > next || l.len() <= many {
            out.push(*i as usize);
            next = sum + all / many as f32;
        }
    }
    out
}

/// Faces turned around: some of a surface against the rest of it, or all of a body, that then shows its inside
fn turned(s: &Scene, pose: &Pose, out: &mut Report) {
    let mut crumbs: HashMap<u32, Vec<u32>> = HashMap::new(); // faces that share no edge are judged together
    let mut whole: Vec<(u32, Vec<u32>)> = vec![];
    let mut bad: HashMap<(u32, bool), Vec<(usize, V3, V3)>> = HashMap::new(); // part, all of it
    let volume = |l: &mut dyn Iterator<Item = (u32, bool)>, c: V3| l.map(|(i, odd)| { let [a, b, d] = s.tree.p[i as usize].map(|p| sub(p, c)); dot(a, cross(b, d)) / if odd { -6.0 } else { 6.0 } }).sum::<f32>();
    let free = |p: V3, d: V3| s.tree.hit(add(p, mul(d, s.eps)), d).is_none();
    for l in lumps(s.body, pose) {
        let part = s.tri(l.tris[0] as usize).part;
        if l.tris.iter().any(|i| s.double(*i as usize) || s.body.file.looks[s.tri(*i as usize).look as usize].toon.is_some()) {
            continue; // both sides are seen, or its line of ink is turned around on purpose
        }
        let real = |odd: bool| l.tris.iter().zip(&l.odd).filter(move |(i, o)| **o == odd && s.n[**i as usize] != [0.0; 3]).map(|(i, _)| *i).collect::<Vec<u32>>();
        let (a, b) = (real(false), real(true));
        if !b.is_empty() && !a.is_empty() {
            if l.torn {
                continue;
            }
            let c = s.mid(l.tris[0] as usize);
            let full = volume(&mut l.tris.iter().copied().zip(l.odd.iter().copied()), c);
            let wrong = if l.border * 10 <= l.edges && full.abs() > 1e-9 * s.size.powi(3) { if full > 0.0 { b } else { a } } else if b.len() <= a.len() { b } else { a };
            if let Some(i) = some(s, &wrong, 32).into_iter().find(|i| free(s.mid(*i), mul(s.n[*i], -1.0))) {
                bad.entry((part, false)).or_default().push((wrong.len(), s.mid(i), mul(s.n[i], -1.0)));
            }
        } else if l.tris.len() < 12 {
            crumbs.entry(part).or_default().extend(&l.tris);
        } else {
            whole.push((part, l.tris));
        }
    }
    whole.extend(crumbs);
    whole.retain(|l| l.1.len() > 5);
    whole.sort_by_key(|l| (usize::MAX - l.1.len(), l.0));
    whole.truncate(2000);
    for (part, l) in whole {
        let [lo, hi] = l.iter().map(|i| around(&s.tree.p[*i as usize])).fold([[f32::MAX; 3], [f32::MIN; 3]], |[a, b], [c, d]| [std::array::from_fn(|i| a[i].min(c[i])), std::array::from_fn(|i| b[i].max(d[i]))]);
        if volume(&mut l.iter().map(|i| (*i, false)), mul(add(lo, hi), 0.5)) >= 0.0 {
            continue;
        }
        let tests = some(s, &l, 48);
        let (mut seen, mut own, mut other, mut first) = (0, 0, 0, None);
        for i in &tests {
            let (p, n) = (s.mid(*i), s.n[*i]);
            if !free(p, mul(n, -1.0)) { // nobody sees it from there
                continue;
            }
            seen += 1;
            let p = add(p, mul(n, s.eps));
            let Some((far, j)) = s.tree.hit(p, n).filter(|(_, j)| dot(s.n[*j], n) < 0.0) else { continue };
            // just in front of something that goes on behind: it is a line of ink, and it is right
            if far < s.size * INK && s.tree.hit(add(p, mul(n, far + s.eps)), n).is_some() {
                continue;
            }
            if s.tri(j).part == part { own += 1 } else { other += 1 }
            first = first.or(Some((s.mid(*i), mul(n, -1.0))));
        }
        let Some((at, n)) = first.filter(|_| seen * 3 >= tests.len() && own * 2 >= seen && (own + other) * 5 >= seen * 4) else { continue };
        if other * 10 > seen {
            out.notes.push(format!("the faces of '{}' look inwards, towards what it has inside: right for a room or a sky, and wrong for anything else", s.body.parts[part as usize].name));
        } else {
            bad.entry((part, true)).or_default().push((l.len(), at, n));
        }
    }
    let mut bad: Vec<_> = bad.into_iter().collect();
    bad.sort_by_key(|b| b.0);
    for ((part, all), l) in bad {
        let Some((_, at, n)) = l.iter().max_by_key(|q| q.0).copied() else { continue };
        let (many, name) = (l.iter().map(|q| q.0).sum::<usize>(), &s.body.parts[part as usize].name);
        let text = if all {
            format!("the faces around {} look inwards ({many} triangles of '{name}'): from outside its inner side is seen. Reverse the order of their corners", v(at))
        } else {
            format!("{} of '{name}' look{} the other way than {} neighbours, around {}: from outside there is a hole. Turn {} around", several(many, "triangle"), if many == 1 { "s" } else { "" }, if many == 1 { "its" } else { "their" }, v(at), if many == 1 { "it" } else { "them" })
        };
        out.fix.push(Fault { kind: "inside", text, at, n, who: vec![part] });
    }
}

fn words(name: &str) -> Vec<String> {
    let mut words = vec![String::new()];
    let mut low = false;
    for c in name.chars() {
        if !c.is_alphabetic() || c.is_uppercase() && low {
            words.push(String::new());
        }
        low = c.is_lowercase();
        if let (true, Some(w)) = (c.is_alphabetic(), words.last_mut()) {
            w.extend(c.to_lowercase());
        }
    }
    words
}
/// In the water or in the air there is no ground to sink into
pub fn stands(name: &str) -> bool {
    !words(name).iter().any(|w| ["swim", "swimming", "dive", "jump", "fall", "falling", "air", "climb", "climbing", "ladder", "hang", "hanging", "fly", "flying", "float"].contains(&w.as_str()))
}
/// Should its end join its beginning? Its name says so, or nobody knows: the file has no place for it. all: the clips of the file
pub fn repeats(name: &str, all: &[Clip]) -> bool {
    let says = |n: &str| words(n).iter().any(|w| ["loop", "looping", "cycle"].contains(&w.as_str()));
    if all.iter().any(|c| says(&c.name)) { // who marks those that repeat, marks all of them
        return says(name);
    }
    let words = words(name);
    let has = |l: &[&str]| words.iter().any(|w| l.contains(&w.as_str()));
    has(&["idle", "walk", "walking", "run", "running", "jog", "jogging", "sprint", "sprinting", "trot", "gallop", "swim", "swimming", "fly", "flying", "breathe", "breathing"])
        && !has(&["start", "begin", "stop", "end", "to", "in", "out", "into", "from", "enter", "exit", "turn", "land", "jump", "attack", "hit", "shoot", "slide", "death", "die", "transition", "punch", "kick", "throw"])
}
pub struct Motion {
    pub low: f32,
    pub high: f32, // where its lowest point is, at most
    pub when: f32,
    pub jump: Option<f32>, // it should repeat, and this much is between its end and its beginning
}
pub fn motion(body: &Body, c: &Clip, size: f32, every: usize) -> Result<Motion, String> {
    let get = |t: f32| body.pose(Some((c, t)), every).map(|p| p.at);
    let mut m = Motion { low: f32::MAX, high: f32::MIN, when: 0.0, jump: None };
    for i in 0..16 {
        let t = c.long * i as f32 / 15.0;
        let low = get(t)?.iter().map(|p| p[1]).fold(f32::MAX, f32::min);
        if low < m.low {
            (m.low, m.when) = (low, t);
        }
        m.high = m.high.max(low);
    }
    if repeats(&c.name, &body.file.clips) && c.long > 0.0 {
        let keys = c.tracks.iter().map(|t| t.times.len()).max().unwrap_or(2).max(2);
        let step = (c.long / (keys - 1) as f32).clamp(1.0 / 60.0, 0.1).min(c.long);
        let far = |a: &[V3], b: &[V3]| { // without what it walks
            let all = a.iter().zip(b).map(|(a, b)| sub(*b, *a)).fold([0.0f64; 3], |s, d| std::array::from_fn(|i| s[i] + f64::from(d[i])));
            let gone = [(all[0] / a.len().max(1) as f64) as f32, 0.0, (all[2] / a.len().max(1) as f64) as f32];
            a.iter().zip(b).map(|(a, b)| { let d = sub(sub(*b, *a), gone); dot(d, d).sqrt() }).fold(0.0, f32::max)
        };
        let (first, last) = (get(0.0)?, get(c.long)?);
        let jump = far(&last, &first);
        // some leave out the last frame, that is like the first one: then it is one step away, and not a jump
        let usual = far(&first, &get(step)?).max(far(&get(c.long - step)?, &last));
        m.jump = (jump > size * 0.015 + usual * 2.0).then_some(jump);
    }
    Ok(m)
}
/// From how much it is seen that it sinks
pub fn deep(size: f32) -> f32 {
    (size * 0.01).max(0.005)
}
fn clips(body: &Body, pose: &Pose, size: f32, ground: bool, out: &mut Report) {
    let all = &body.file.clips;
    let every = (pose.at.len() * all.len() / 4_000_000).max(1);
    let done: Vec<OnceLock<Result<Motion, String>>> = all.iter().map(|_| OnceLock::new()).collect();
    share(all.len(), usize::MAX, &|i| { let _ = done[i].set(motion(body, &all[i], size, every)); });
    let list = |l: Vec<String>| { let more = l.len().saturating_sub(8); l.into_iter().take(8).collect::<Vec<_>>().join(", ") + &if more > 0 { format!(" and {more} more") } else { String::new() } };
    let (mut sink, mut jump) = (vec![], vec![]);
    for (c, m) in all.iter().zip(done) {
        match m.into_inner() {
            Some(Ok(m)) => {
                if ground && stands(&c.name) && m.low < -deep(size) {
                    sink.push((m.low, format!("'{}' {} at {:.2} s", c.name, cm(-m.low), m.when)));
                }
                if let Some(j) = m.jump {
                    jump.push((-j, format!("'{}' {}", c.name, cm(j))));
                }
            }
            Some(Err(e)) => out.more.push(e),
            None => {}
        }
    }
    let worst = |mut l: Vec<(f32, String)>| { l.sort_by(|a, b| a.0.total_cmp(&b.0)); list(l.into_iter().map(|l| l.1).collect()) };
    if !sink.is_empty() {
        out.notes.push(format!("it goes under the ground in {}: {}. See with clip whether it shows", several(sink.len(), "clip"), worst(sink)));
    }
    if !jump.is_empty() {
        out.more.push(format!("{} should repeat, and {} last moment is not like {} first: {}", several(jump.len(), "clip"), if jump.len() == 1 { "its" } else { "their" }, if jump.len() == 1 { "its" } else { "their" }, worst(jump)));
    }
}

pub fn check(body: &Body, pose: &Pose) -> Report {
    let mut out = Report { notes: body.file.notes.clone(), ..Report::default() };
    out.more.extend(body.file.lost.clone());
    let [lo, hi] = limits(pose, &body.tris);
    let size = (0..3).map(|i| hi[i] - lo[i]).fold(1e-6, f32::max);
    let p: Vec<[V3; 3]> = body.tris.iter().map(|t| t.c.map(|c| pose.at[c as usize])).collect();
    let n: Vec<V3> = p.iter().map(|p| { let n = cross(sub(p[1], p[0]), sub(p[2], p[0])); if dot(n, n).sqrt() < 4e-10 * size * size { [0.0; 3] } else { unit(n) } }).collect();
    let flat = n.iter().filter(|n| **n == [0.0; 3]).count();
    if flat > 0 {
        out.notes.push(format!("{} {} no area. They cost and show nothing", several(flat, "triangle"), if flat == 1 { "has" } else { "have" }));
    }
    let ground = lo[1].abs() <= ((hi[1] - lo[1]) * 0.005).max(0.003);
    if !ground {
        out.notes.push(format!("its lowest point is at {} from the ground", cm(lo[1])));
    }
    if body.tris.len() > FULL {
        out.notes.push(format!("it has more than {FULL} triangles: which of them flicker, are repeated or are turned around was not measured"));
    } else {
        let mut once: HashMap<[[u32; 3]; 3], V3> = HashMap::new();
        let (mut twice, mut first) = (0, None);
        for (i, t) in body.tris.iter().enumerate().filter(|(i, _)| n[*i] != [0.0; 3]) {
            let mut c = p[i].map(|p| p.map(|v| (v + 0.0).to_bits()));
            c.sort_unstable();
            if once.insert(c, n[i]).is_some_and(|o| dot(o, n[i]) > 0.0) {
                twice += 1;
                first = first.or(Some((mix(p[i], [1.0 / 3.0; 3]), n[i], t.part)));
            }
        }
        let s = Scene { body, tree: Tree::new(p), n, size, eps: size * 2e-5 };
        flicker(&s, &mut out);
        turned(&s, pose, &mut out);
        if let Some((at, n, part)) = first {
            out.fix.push(Fault { kind: "twice", text: format!("{} repeated in the same place, the first around {}", if twice == 1 { "1 triangle is".into() } else { format!("{twice} triangles are") }, v(at)), at, n, who: vec![part] });
        }
    }
    clips(body, pose, size, ground, &mut out);
    if body.bare > 0 {
        out.notes.push(format!("{} from no bone: engines take them to the origin", if body.bare == 1 { "1 corner hangs".into() } else { format!("{} corners hang", body.bare) }));
    }
    if body.parts.len() > 60 {
        out.notes.push(format!("{} meshes are drawn one by one. Before using this piece many times, join what does not move", body.parts.len()));
    }
    out
}

impl Report {
    pub fn json(&self, body: &Body) -> String {
        let list = |l: &[String]| l.iter().map(|s| quote(s)).collect::<Vec<_>>().join(", ");
        let fix: Vec<String> = self.fix.iter().map(|f| format!("{{\"kind\": \"{}\", \"text\": {}, \"at\": {:?}, \"n\": {:?}, \"who\": [{}]}}", f.kind, quote(&f.text), f.at, f.n, f.who.iter().map(|i| quote(&body.parts[*i as usize].name)).collect::<Vec<_>>().join(", "))).collect();
        format!("\"fix\": [{}], \"more\": [{}], \"notes\": [{}]", fix.join(", "), list(&self.more), list(&self.notes))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn named(l: &[&str]) -> Vec<Clip> {
        l.iter().map(|n| Clip { name: n.to_string(), tracks: vec![], long: 1.0 }).collect()
    }
    #[test]
    fn a_name_says_whether_a_clip_repeats() {
        let all = named(&["walk", "RunFast", "walk_to_idle", "Run_Stop", "punch", "sidewalk"]);
        assert_eq!(all.iter().map(|c| repeats(&c.name, &all)).collect::<Vec<_>>(), [true, true, false, false, false, false]);
        let all = named(&["Walk_Loop", "Run_Next", "JumpLoop"]); // who marks them, marks all
        assert_eq!(all.iter().map(|c| repeats(&c.name, &all)).collect::<Vec<_>>(), [true, false, true]);
    }
    #[test]
    fn what_two_triangles_share() {
        let a = [[0.0, 0.0], [2.0, 0.0], [0.0, 2.0]];
        let area = |l: Vec<Flat>| (2..l.len()).map(|k| turn(l[0], l[k - 1], l[k]).abs() * 0.5).sum::<f32>();
        assert!((area(clip(a, a)) - 2.0).abs() < 1e-6);
        assert!((area(clip(a, [[0.0, 0.0], [0.0, 1.0], [1.0, 0.0]])) - 0.5).abs() < 1e-6); // the other way around too
        assert!(area(clip(a, [[2.0, 0.0], [2.0, 2.0], [0.0, 2.0]])) < 1e-6); // only an edge
    }
}
