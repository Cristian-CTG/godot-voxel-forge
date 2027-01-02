//! What is wrong with a piece, asked to its cubes and not to its triangles: whether a place is full is known at once.

use crate::json::quote;
use crate::maths::*;
use crate::mesh::Mesh;
use crate::model::*;
use std::collections::HashMap;

const GRID: usize = 64_000_000; // places of the grids of all the parts: 4 bytes each

pub struct Fault {
    pub kind: &'static str,
    pub text: String,
    pub at: V3,
    pub n: V3,
    pub who: Vec<String>, // the parts it speaks of: the others may step aside to see it
}
#[derive(Default)]
pub struct Report {
    pub fix: Vec<Fault>,
    pub notes: Vec<String>,
    pub fine: Vec<String>,
}

/// A part and how to ask whether a place is inside
struct Solid<'a> {
    p: &'a Part,
    back: [V3; 3], // rows that take metres to cells
    lo: V3,
    hi: V3,
    from: Cell, // a grid of its own: to ask it takes one step, and it is asked millions of times
    size: Cell,
    grid: Vec<u32>, // 0: empty. If not, one more than its place in the list
    list: Vec<(Cell, [u32; 6])>,
}
impl<'a> Solid<'a> {
    /// room: what is left of GRID
    fn new(p: &'a Part, room: &mut usize) -> Result<Self, String> {
        let [a, b, c, _] = p.put;
        let k = 1.0 / dot(cross(a, b), c);
        let mut s = Self { p, back: [mul(cross(b, c), k), mul(cross(c, a), k), mul(cross(a, b), k)], lo: [f32::MAX; 3], hi: [f32::MIN; 3], from: [i32::MAX; 3], size: [0; 3], grid: vec![], list: p.cells.iter().map(|(c, k)| (*c, *k)).collect() };
        s.list.sort_unstable();
        let mut end = [i32::MIN; 3];
        for (c, _) in &s.list {
            (s.from, end) = (std::array::from_fn(|i| s.from[i].min(c[i])), std::array::from_fn(|i| end[i].max(c[i] + 1)));
        }
        s.size = std::array::from_fn(|i| end[i] - s.from[i]);
        let many = s.size.iter().try_fold(1usize, |n, v| n.checked_mul(*v as usize)).filter(|n| *n <= *room);
        let Some(many) = many else { return Err(format!("part '{}': its cubes are too far apart to be checked, {} x {} x {} places: bring them closer", p.name, s.size[0], s.size[1], s.size[2])) };
        *room -= many;
        s.grid = vec![0; many];
        for i in 0..s.list.len() {
            let k = s.spot(s.list[i].0).unwrap_or(0);
            s.grid[k] = i as u32 + 1;
        }
        for c in p.cells.keys() {
            for i in 0..8 {
                let q = s.place([c[0] as f32 + (i & 1) as f32, c[1] as f32 + (i >> 1 & 1) as f32, c[2] as f32 + (i >> 2) as f32]);
                (s.lo, s.hi) = (std::array::from_fn(|k| s.lo[k].min(q[k])), std::array::from_fn(|k| s.hi[k].max(q[k])));
            }
        }
        Ok(s)
    }
    fn place(&self, c: V3) -> V3 {
        (0..3).fold(self.p.put[3], |s, i| add(s, mul(self.p.put[i], c[i])))
    }
    fn near(&self, p: V3, room: f32) -> bool {
        (0..3).all(|i| p[i] >= self.lo[i] - room && p[i] <= self.hi[i] + room)
    }
    fn cell(&self, p: V3) -> Cell {
        let d = sub(p, self.p.put[3]);
        self.back.map(|r| dot(r, d).floor() as i32)
    }
    fn spot(&self, c: Cell) -> Option<usize> {
        let d: Cell = std::array::from_fn(|i| c[i] - self.from[i]);
        (0..3).all(|i| d[i] >= 0 && d[i] < self.size[i]).then(|| ((d[1] as usize * self.size[2] as usize) + d[2] as usize) * self.size[0] as usize + d[0] as usize)
    }
    /// Its place in the list, if it is full
    fn who(&self, c: Cell) -> Option<usize> {
        self.spot(c).and_then(|i| (self.grid[i] as usize).checked_sub(1))
    }
    fn has(&self, p: V3) -> bool {
        self.near(p, 0.0) && self.who(self.cell(p)).is_some()
    }
    /// What is seen of it: its place in the list, side, the middle of that face and where it looks
    fn skin(&self) -> impl Iterator<Item = (usize, usize, V3, V3)> + '_ {
        let ways: [V3; 6] = std::array::from_fn(|d| unit(mul(self.p.put[d / 2], if d % 2 == 0 { 1.0 } else { -1.0 })));
        self.list.iter().enumerate().flat_map(move |(i, (c, _))| (0..6).filter(move |d| self.who(beside(*c, *d)).is_none()).map(move |d| {
            let mut m = c.map(|v| v as f32 + 0.5);
            m[d / 2] += if d % 2 == 0 { 0.5 } else { -0.5 };
            (i, d, self.place(m), ways[d])
        }))
    }
}
fn cm(p: V3) -> String {
    format!("({:.3}, {:.3}, {:.3})", p[0], p[1], p[2])
}

/// Two faces in the same plane, looking the same way, with different colour
fn flicker(l: &[Solid], out: &mut Report) {
    const SEAM: f32 = 0.001;
    let mut found: Vec<(f32, usize, usize, V3, V3)> = vec![];
    for (i, a) in l.iter().enumerate() {
        let mut pairs: HashMap<(usize, usize), (f32, V3, Vec<V3>)> = HashMap::new();
        let close: Vec<(usize, &Solid)> = l.iter().enumerate().skip(i + 1).filter(|(_, b)| (0..3).all(|k| a.lo[k] <= b.hi[k] + SEAM && a.hi[k] >= b.lo[k] - SEAM)).collect();
        if close.is_empty() {
            continue;
        }
        for (c, d, mid, n) in a.skin() {
            let (u, v) = (a.p.put[(d / 2 + 1) % 3], a.p.put[(d / 2 + 2) % 3]);
            let area = dot(cross(u, v), cross(u, v)).sqrt() * 1e4 / 4.0;
            for (j, b) in &close {
                if !b.near(mid, 0.05) {
                    continue;
                }
                for k in 0..4 {
                    // not in the middle of anything: the other grid may start there
                    let p = add(add(mid, mul(u, if k % 2 == 0 { -0.27 } else { 0.23 })), mul(v, if k / 2 == 0 { -0.27 } else { 0.23 }));
                    let under = b.cell(sub(p, mul(n, SEAM)));
                    let Some(ink) = b.who(under).map(|i| b.list[i].1) else { continue };
                    if b.who(b.cell(add(p, mul(n, SEAM)))).is_some() {
                        continue;
                    }
                    let Some(e) = (0..6).find(|e| dot(unit(b.p.put[e / 2]), n) * if e % 2 == 0 { 1.0 } else { -1.0 } > 0.999) else { continue };
                    let far = |s: u32| (a.list[c].1[d] >> s & 255).abs_diff(ink[e] >> s & 255);
                    if far(16).max(far(8)).max(far(0)) < 10 || l.iter().any(|o| o.has(add(p, mul(n, SEAM * 1.5)))) {
                        continue; // the same colour, or something covers it
                    }
                    let q = pairs.entry((*j, d)).or_insert((0.0, n, vec![]));
                    q.0 += area;
                    q.2.push(p);
                }
            }
        }
        for ((j, _), (area, n, at)) in pairs {
            let mid = mul(at.iter().fold([0.0; 3], |s, p| add(s, *p)), 1.0 / at.len() as f32);
            let far = |p: &V3| dot(sub(*p, mid), sub(*p, mid));
            if let Some(p) = at.iter().filter(|_| area >= 1.5).min_by(|a, b| far(a).total_cmp(&far(b)).then(a[0].total_cmp(&b[0]))) {
                found.push((area, i, j, *p, n));
            }
        }
    }
    found.sort_by(|a, b| b.0.total_cmp(&a.0).then((a.1, a.2).cmp(&(b.1, b.2))));
    for (area, i, j, at, n) in found {
        out.fix.push(Fault { kind: "flicker", text: format!("two faces flicker, {area:.0} cm2 at {}: '{}' and '{}'. Leave 4 mm between them or bury one", cm(at), l[i].p.name, l[j].p.name), at, n, who: vec![l[i].p.name.clone(), l[j].p.name.clone()] });
    }
}

/// Lumps of cubes that nothing holds
fn loose(l: &[Solid], long: f32, out: &mut Report) {
    let mut who: Vec<Vec<usize>> = vec![];
    let mut lumps: Vec<(usize, usize, V3)> = vec![]; // part, cubes, one of its places
    for (i, s) in l.iter().enumerate() {
        let mut mine = vec![usize::MAX; s.list.len()];
        for first in 0..s.list.len() {
            if mine[first] < usize::MAX {
                continue;
            }
            let id = lumps.len();
            let (mut todo, mut many) = (vec![first], 0);
            mine[first] = id;
            while let Some(k) = todo.pop() {
                many += 1;
                let c = s.list[k].0;
                for k in 0..27 {
                    if let Some(q) = s.who([c[0] + k % 3 - 1, c[1] + k / 3 % 3 - 1, c[2] + k / 9 - 1]).filter(|q| mine[*q] == usize::MAX) {
                        mine[q] = id;
                        todo.push(q);
                    }
                }
            }
            lumps.push((i, many, s.place(s.list[first].0.map(|v| v as f32 + 0.5))));
        }
        who.push(mine);
    }
    let mut up: Vec<usize> = (0..lumps.len()).collect();
    fn top(up: &mut [usize], mut i: usize) -> usize {
        while up[i] != i {
            up[i] = up[up[i]];
            i = up[i];
        }
        i
    }
    let near = (long * 0.003).clamp(0.004, 0.012);
    for (i, a) in l.iter().enumerate() {
        for (c, _, mid, n) in a.skin() {
            for (j, b) in l.iter().enumerate() {
                if i == j || !b.near(mid, near) {
                    continue;
                }
                for p in [add(mid, mul(n, near)), sub(mid, mul(n, near * 0.1))] {
                    if let Some(k) = b.who(b.cell(p)) {
                        let (x, y) = (top(&mut up, who[i][c]), top(&mut up, who[j][k]));
                        up[x] = y;
                    }
                }
            }
        }
    }
    let tops: Vec<usize> = (0..lumps.len()).map(|i| top(&mut up, i)).collect();
    let weight = |g: usize| (0..lumps.len()).filter(|i| tops[*i] == g).map(|i| lumps[i].1).sum::<usize>();
    let mut each: Vec<usize> = tops.clone();
    each.sort_unstable();
    each.dedup();
    let Some(main) = each.iter().copied().max_by_key(|g| weight(*g)) else { return };
    for g in each.into_iter().filter(|g| *g != main) {
        let mut names: Vec<&str> = (0..lumps.len()).filter(|i| tops[*i] == g).map(|i| l[lumps[i].0].p.name.as_str()).collect();
        names.dedup();
        out.fix.push(Fault { kind: "loose", text: format!("nothing holds {} cubes of '{}', around {}", weight(g), names.join("', '"), cm(lumps[g].2)), at: lumps[g].2, n: [0.5, 0.2, 1.0], who: names.iter().map(|s| s.to_string()).collect() });
    }
}

const BENDS: [(&str, V3, &str); 6] = [("LowerArm", [-95.0, 0.0, 0.0], "elbow"), ("LowerLeg", [95.0, 0.0, 0.0], "knee"), ("UpperArm", [-90.0, 0.0, 0.0], "shoulder, forward"), ("UpperArm", [0.0, 0.0, 80.0], "shoulder, to the side"), ("UpperLeg", [-75.0, 0.0, 0.0], "hip"), ("Head", [25.0, 35.0, 0.0], "neck")];

/// The joints that this piece has, bent: name, bone and pose
pub fn bends(m: &Model) -> Vec<(String, usize, Vec<Place>)> {
    let mut out = vec![];
    for (bone, turn, name) in BENDS {
        for side in if bone == "Head" { &[""][..] } else { &["Left", "Right"] } {
            let Some(b) = m.bones.iter().position(|q| q.name == format!("{side}{bone}")) else { continue };
            let long = dot(turn, turn).sqrt();
            let mut t = mul(turn, m.bend.get(bone).map_or(1.0, |v| v.min(long) / long));
            if *side == "Right" {
                t[2] = -t[2];
            }
            let q = q_degrees(t);
            let mut turns = vec![(b, q)];
            turns.extend(m.follow.iter().filter(|f| f.1 == b).map(|f| (f.0, q_mix(Place::NONE.turn, q, f.2))));
            out.push((format!("{name}{}{side}", if side.is_empty() { "" } else { " " }), b, m.bent(&turns)));
        }
    }
    out
}

/// Bends each joint as far as it goes in a game, and looks for emptiness in it
fn joints(m: &Model, l: &[Solid], tall: f32, out: &mut Report) {
    let rest = m.pose(None);
    let inside = |now: &[Place], p: V3| l.iter().any(|s| match s.p.bone {
        Some(b) => s.has(add(rest[b].at, q_turn(q_back(now[b].turn), sub(p, now[b].at)))),
        None => s.has(p),
    });
    let way = |i: usize, n: usize| -> V3 {
        let y = 1.0 - 2.0 * (i as f32 + 0.5) / n as f32;
        let a = i as f32 * 2.399_963;
        let r = (1.0 - y * y).sqrt();
        [a.cos() * r, y, a.sin() * r]
    };
    // what hangs from that bone, and from the one that holds it
    let of = |b: usize| l.iter().filter(|s| s.p.bone == Some(b) || s.p.bone.is_some() && s.p.bone == m.bones[b].parent).map(|s| s.p.name.clone()).collect::<Vec<_>>();
    for (name, b, now) in bends(m) {
        let c = rest[b].at;
        // the ball that fits in the limb
        let mut near: Vec<f32> = (0..24).filter_map(|i| (1..40).map(|k| k as f32 * tall * 0.004).find(|r| !inside(&rest, add(c, mul(way(i, 24), *r))))).collect();
        near.sort_by(f32::total_cmp);
        let r = near.get(near.len() / 4).copied().unwrap_or(tall * 0.156).max(tall * 0.012) * 0.95;
        let full = |now: &[Place], c: V3| (0..60).filter(|i| inside(now, add(c, mul(way(*i, 60), r * if i % 3 == 0 { 0.55 } else { 0.95 })))).count() as f32 / 60.0;
        let (was, is) = (full(&rest, c), full(&now, now[b].at));
        let n = [0.9, 0.15, 0.3];
        if was < 0.5 {
            out.fix.push(Fault { kind: "joint", text: format!("the {name} turns around a place that is empty: put its joint in the middle of the volume, or fill it"), at: c, n, who: of(b) });
        } else if is / was < 0.85 {
            out.fix.push(Fault { kind: "joint", text: format!("the {name} opens when it bends: {:.0} % of the joint is left empty. End both parts in a ball around the joint, or take one inside the other", (1.0 - is / was) * 100.0), at: c, n, who: of(b) });
        } else {
            out.fine.push(name);
        }
    }
}

/// meshes: one for each part
pub fn check(m: &Model, meshes: &[Mesh]) -> Result<Report, String> {
    let mut out = Report::default();
    let mut room = GRID;
    let l: Vec<Solid> = m.parts.iter().filter(|p| !p.cells.is_empty()).map(|p| Solid::new(p, &mut room)).collect::<Result<_, _>>()?;
    if l.len() < m.parts.len() {
        out.notes.push("the parts made by simplify are not checked: check the original".into());
    }
    let (lo, hi) = l.iter().fold(([f32::MAX; 3], [f32::MIN; 3]), |(a, b), s| (std::array::from_fn(|i| a[i].min(s.lo[i])), std::array::from_fn(|i| b[i].max(s.hi[i]))));
    if l.is_empty() {
        return Ok(out);
    }
    flicker(&l, &mut out);
    loose(&l, (0..3).map(|i| hi[i] - lo[i]).fold(0.0, f32::max), &mut out);
    joints(m, &l, hi[1] - lo[1], &mut out);
    if lo[1].abs() > 0.003 {
        out.notes.push(format!("its lowest point is at {:.1} cm from the ground", lo[1] * 100.0));
    }
    let rest = m.pose(None);
    for c in &m.clips {
        let long = c.turns.iter().map(|t| &t.1).chain(c.moves.iter().map(|t| &t.1)).filter_map(|t| t.last()).fold(0.0f32, |a, b| a.max(*b));
        let (low, when, at) = (0..16).map(|i| {
            let t = long * i as f32 / 16.0;
            let now = m.pose(Some((c, t)));
            let low = meshes.iter().flat_map(|o| o.points.iter().zip(&o.bones)).map(|(p, b)| now.get(*b as usize).map_or(*p, |q| q.of(sub(*p, rest[*b as usize].at)))).min_by(|a, b| a[1].total_cmp(&b[1])).unwrap_or([0.0; 3]);
            (low[1], t, low)
        }).min_by(|a, b| a.0.total_cmp(&b.0)).unwrap_or((0.0, 0.0, [0.0; 3]));
        if low < lo[1].min(0.0) - 0.015 {
            out.fix.push(Fault { kind: "clip", text: format!("'{}' sinks {:.1} cm into the ground at {when:.2} s", c.name, -low * 100.0), at, n: [0.9, 0.1, 0.4], who: vec![] });
        }
    }
    let mut names: Vec<&str> = m.parts.iter().map(|p| p.name.as_str()).collect();
    names.sort_unstable();
    if let Some(w) = names.windows(2).find(|w| w[0] == w[1]) {
        out.notes.push(format!("two parts are called '{}': their numbers will be mixed", w[0]));
    }
    Ok(out)
}

impl Report {
    pub fn json(&self) -> String {
        let list = |l: &[String]| l.iter().map(|s| quote(s)).collect::<Vec<_>>().join(", ");
        let fix: Vec<String> = self.fix.iter().map(|f| format!("{{\"kind\": \"{}\", \"text\": {}, \"at\": {:?}, \"n\": {:?}, \"who\": [{}]}}", f.kind, quote(&f.text), f.at, f.n, list(&f.who))).collect();
        format!("\"fix\": [{}], \"notes\": [{}], \"closed\": [{}]", fix.join(", "), list(&self.notes), list(&self.fine))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cubes_far_apart_are_said_and_not_kept_in_memory() {
        let m = read(r#"{"parts":[{"name":"wide","put":[1,0,0,0,1,0,0,0,1,0,0,0],"cells":[0,0,0,1,1,1,1,1,1,1500,1500,1500,1,1,1,1,1,1]}]}"#).unwrap();
        let (meshes, _) = crate::mesh::build(&m, 1, usize::MAX, true).unwrap();
        let e = check(&m, &meshes).err().unwrap_or_default();
        assert!(e.contains("part 'wide': its cubes are too far apart"), "{e}");
    }
}
