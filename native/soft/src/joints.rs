//! What goes wrong when it moves: a part that goes through another, a joint without loops to bend, two parts that come apart.

use crate::maths::*;
use crate::motion::{Clip, Rig, FPS};
use crate::piece::*;
use crate::space::*;
use crate::spare::placed;
use std::collections::HashSet;
use std::sync::OnceLock;

/// A part, with its faces in triangles
struct Part {
    body: usize,
    name: String,
    tris: Vec<[usize; 3]>,
    points: Vec<usize>,
    bones: HashSet<usize>,
    soft: bool,
}
pub struct Through {
    pub clip: usize,
    pub frame: usize,
    pub who: [String; 2],
    pub deep: f32,
    out: bool, // it comes out through what covers it
    pub at: V3,
    arm: bool,
}
pub struct Parts<'a> {
    rig: &'a Rig,
    bodies: &'a [Body],
    all: Vec<Part>,
    rest: Moment,
    pub tall: f32,
    swings: Vec<usize>,
}
/// Where everything is at a moment
struct Moment {
    v: Vec<Vec<V3>>,
    ends: Vec<[V3; 2]>,
    trees: Vec<OnceLock<Tree>>,
}

impl<'a> Parts<'a> {
    pub fn new(rig: &'a Rig, bodies: &'a [Body], swings: Vec<usize>) -> Self {
        let mut all = vec![];
        for (i, b) in bodies.iter().enumerate() {
            for (p, name) in b.names.iter().enumerate() {
                let mine: Vec<&Face> = b.f.iter().filter(|f| f.part == Some(p)).collect();
                let mut points: Vec<usize> = mine.iter().flat_map(|f| f.q.iter().copied()).collect();
                points.sort_unstable();
                points.dedup();
                if points.is_empty() {
                    continue;
                }
                let x = points.iter().map(|q| b.v[*q][0]).fold((f32::MAX, f32::MIN), |(a, c), x| (a.min(x), c.max(x)));
                let twin = b.names.iter().filter(|n| *n == name).count() > 1;
                all.push(Part { body: i, name: if twin && x.0 > 0.0 { format!("{name} (left)") } else if twin && x.1 < 0.0 { format!("{name} (right)") } else { name.clone() }, soft: mine.iter().all(|f| f.soft),
                    tris: mine.iter().flat_map(|f| cut(&b.v, &f.q).into_iter().map(|t| t.map(|k| f.q[k]))).collect(), bones: points.iter().filter_map(|q| b.w[*q].first().map(|w| w.0)).collect(), points });
            }
        }
        let z = bodies.iter().flat_map(|b| &b.v).fold((f32::MAX, f32::MIN), |(a, c), p| (a.min(p[2]), c.max(p[2])));
        let rest = Self::moment(bodies, &all, bodies.iter().map(|b| b.v.clone()).collect());
        Self { rig, bodies, all, rest, tall: z.1 - z.0, swings }
    }
    fn moment(_: &[Body], all: &[Part], v: Vec<Vec<V3>>) -> Moment {
        let ends = all.iter().map(|p| p.points.iter().map(|q| v[p.body][*q]).fold([[f32::MAX; 3], [f32::MIN; 3]], |[l, h], p| [std::array::from_fn(|i| l[i].min(p[i])), std::array::from_fn(|i| h[i].max(p[i]))])).collect();
        Moment { v, ends, trees: all.iter().map(|_| OnceLock::new()).collect() }
    }
    fn when(&self, c: &Clip, f: usize) -> Moment {
        let m = self.rig.pose(&c.frames[f]);
        Self::moment(self.bodies, &self.all, self.bodies.iter().map(|b| placed(b, self.rig, &m)).collect())
    }
    fn tree<'m>(&self, m: &'m Moment, p: usize) -> &'m Tree {
        m.trees[p].get_or_init(|| Tree::new(self.all[p].tris.iter().map(|t| (t.map(|q| m.v[self.all[p].body][q]), 0)).collect()))
    }
    fn deep(&self, m: &Moment, p: usize, at: V3) -> f32 {
        let t = self.tree(m, p);
        if t.holds(at) { t.near(at, 1.0, |_| true) } else { 0.0 }
    }
    fn over(&self, b: usize) -> impl Iterator<Item = usize> + '_ {
        std::iter::successors(Some(b), |b| self.rig.bones[*b].parent)
    }
    /// Near the joint that holds them together, a limb always sinks a little in the body
    fn joined(&self, who: usize, point: usize, other: usize) -> bool {
        let p = &self.all[who];
        let Some(k) = self.bodies[p.body].w[point].first().map(|w| w.0) else { return true };
        let holds = |from: usize, at: V3, set: &HashSet<usize>| {
            let mut last = from;
            for (n, b) in self.over(from).enumerate() {
                if set.contains(&b) {
                    return n == 0 || (n < 3 && len(sub(at, self.rig.bones[last].at)) < (len(self.rig.bones[last].way) * 0.6).max(self.tall * 0.05));
                }
                last = b;
            }
            false
        };
        let at = self.bodies[p.body].v[point];
        holds(k, at, &self.all[other].bones) || self.all[other].bones.iter().any(|o| holds(*o, at, &HashSet::from([k])))
    }
    /// A leg that goes up inside of a coat is not seen. It is if its skin comes out through the cloth while its bone stays inside
    fn covered(&self, a: usize, b: usize) -> bool {
        let leg = |n: &str| ["UpperLeg", "FrontUpperLeg", "BackUpperLeg"].iter().any(|k| n.starts_with(k));
        let under = |k: usize| self.over(k).find(|o| leg(&self.rig.bones[*o].name));
        // a whole leg, and its first loop, which is shared with the hips
        let Some(top) = self.all[a].bones.iter().filter_map(|k| under(*k)).min() else { return false };
        let whole = self.all[a].bones.iter().all(|k| under(*k) == Some(top) || self.rig.bones[top].parent == Some(*k));
        let apart = self.all[b].bones.iter().any(|k| under(*k).is_none());
        whole && apart && self.tree(&self.rest, b).holds(add(self.rig.bones[top].at, mul(self.rig.bones[top].way, 0.1)))
    }
    fn out(&self, m: &Moment, pose: &[Place], a: usize, b: usize, q: usize) -> f32 {
        let (body, k) = (self.all[a].body, self.bodies[self.all[a].body].w[q].first().map_or(0, |w| w.0));
        let bone = &self.rig.bones[k];
        let poke = |p: V3, at: Place| {
            let way = q_turn(at.turn, bone.way);
            let core = add(at.at, mul(way, (dot(sub(p, at.at), way) / dot(way, way)).clamp(0.0, 1.0)));
            let t = self.tree(m, b);
            if !t.holds(core) || t.holds(p) {
                return 0.0;
            }
            // under the hem it comes out by where it should
            let (v, still, d) = (&m.v[self.all[b].body], &self.rest.v[self.all[b].body], sub(p, core));
            let by = self.all[b].tris.iter().filter(|t| crosses(&t.map(|q| v[q]), core, d)).min_by(|x, y| {
                let far = |t: &[usize; 3]| { let n = plane(v, t); dot(n, sub(v[t[0]], core)) / dot(n, d) };
                far(x).total_cmp(&far(y))
            });
            if by.is_some_and(|t| unit(plane(still, t))[2] < -0.7) { 0.0 } else { t.near(p, 1.0, |_| true) }
        };
        let now = poke(m.v[body][q], pose[k]);
        if now == 0.0 { return 0.0 }
        let t = self.tree(&self.rest, b);
        let p = self.bodies[body].v[q];
        let core = add(bone.at, mul(bone.way, (dot(sub(p, bone.at), bone.way) / dot(bone.way, bone.way)).clamp(0.0, 1.0)));
        if t.holds(core) && !t.holds(p) { 0.0 } else { now }
    }
    /// What goes through what in each clip, the worst moment of each pair. Only what is deeper than how it was modelled
    pub fn through(&self, clips: &[Clip]) -> Vec<Through> {
        let least = 0.010 * (self.tall / 1.3).max(0.4);
        let times: Vec<(usize, usize)> = clips.iter().enumerate().flat_map(|(i, c)| (0..c.frames.len() - usize::from(c.round)).step_by(2).map(move |f| (i, f))).collect();
        let cover: HashSet<(usize, usize)> = (0..self.all.len()).flat_map(|a| (0..self.all.len()).map(move |b| (a, b))).filter(|(a, b)| a != b && self.covered(*a, *b)).collect();
        let found = share(times.len(), |t| {
            let (clip, frame) = times[t];
            let (m, pose) = (self.when(&clips[clip], frame), self.rig.pose(&clips[clip].frames[frame]));
            let mut out: Vec<(usize, usize, f32, V3)> = vec![];
            for a in (0..self.all.len()).filter(|a| !self.all[*a].soft) {
                for b in (0..self.all.len()).filter(|b| *b != a) {
                    let (x, y) = (&m.ends[a], &m.ends[b]);
                    if (0..3).any(|k| x[1][k] < y[0][k] + least || x[0][k] > y[1][k] - least) || self.all[a].bones == self.all[b].bones && self.all[a].bones.len() == 1 {
                        continue;
                    }
                    let mut worst = (least, [0.0; 3]);
                    if cover.contains(&(b, a)) {
                        continue;
                    }
                    if cover.contains(&(a, b)) {
                        for &q in &self.all[a].points {
                            let d = self.out(&m, &pose, a, b, q);
                            if d > worst.0 {
                                worst = (d, m.v[self.all[a].body][q]);
                            }
                        }
                        if worst.0 > least {
                            out.push((a, b, -worst.0, worst.1));
                        }
                        continue;
                    }
                    for &q in &self.all[a].points {
                        let p = m.v[self.all[a].body][q];
                        if (0..3).any(|k| p[k] < y[0][k] || p[k] > y[1][k]) || self.joined(a, q, b) {
                            continue;
                        }
                        let d = self.deep(&m, b, p);
                        if d > worst.0 {
                            let d = d - self.deep(&self.rest, b, self.bodies[self.all[a].body].v[q]);
                            if d > worst.0 {
                                worst = (d, p);
                            }
                        }
                    }
                    if worst.0 > least {
                        out.push((a, b, worst.0, worst.1));
                    }
                }
            }
            out
        });
        let mut all: Vec<Through> = vec![];
        for ((clip, frame), (a, b, deep, at)) in times.iter().zip(found).flat_map(|(t, l)| l.into_iter().map(move |f| (*t, f))) {
            let who = [self.all[a].name.clone(), self.all[b].name.clone()];
            let (out, deep) = (deep < 0.0, deep.abs());
            let arm = [a, b].iter().any(|p| self.all[*p].bones.iter().any(|b| self.over(*b).any(|o| self.rig.bones[o].name.starts_with("UpperArm."))));
            match all.iter_mut().find(|o| o.clip == clip && (o.who == who || o.who[0] == who[1] && o.who[1] == who[0])) {
                Some(o) if o.deep < deep => *o = Through { clip, frame, who, deep, out, at, arm },
                Some(_) => {}
                None => all.push(Through { clip, frame, who, deep, out, at, arm }),
            }
        }
        all.sort_by(|a, b| b.deep.total_cmp(&a.deep));
        all
    }
    /// How far the arms have to open so that nothing goes through, if that is enough
    fn opening(&self, c: &Clip, hang: &[[f32; 5]]) -> Option<f32> {
        (1..=7).map(|k| k as f32 * 4.0).find(|o| {
            let mut frames = c.frames.clone();
            self.rig.turn(&mut frames, "UpperArm.L", [0.0, -o, 0.0]);
            self.rig.turn(&mut frames, "UpperArm.R", [0.0, *o, 0.0]);
            hang.iter().for_each(|h| self.rig.hang(&mut frames, *h, c.round));
            !self.through(&[Clip { name: c.name.clone(), round: c.round, faced: c.faced, frames }]).iter().any(|t| t.arm)
        })
    }
    pub fn tell(&self, clips: &[Clip], found: &[Through], hang: &[[f32; 5]], opened: &[f32]) -> Vec<String> {
        let mut out = vec![];
        for (i, c) in clips.iter().enumerate() {
            let mine: Vec<&Through> = found.iter().filter(|t| t.clip == i).collect();
            if mine.is_empty() {
                continue;
            }
            let l: Vec<String> = mine.iter().take(4).map(|t| format!("{} {:.1} cm {} {} at {:.2} s", t.who[0], t.deep * 100.0, if t.out { "out of" } else { "into" }, t.who[1], t.frame as f32 / FPS)).collect();
            let way = if !mine.iter().any(|t| t.arm) { String::new() } else { self.opening(c, hang).map_or(". Opening the arms is not enough: change the pose, or make that part thinner".into(), |o| format!(". With \"open\": {:.0} the arms come out", opened[i] + o)) };
            out.push(format!("clip {}: goes through: {}{}{way}", c.name, l.join("; "), if mine.len() > 4 { format!("; and {} more", mine.len() - 4) } else { String::new() }));
        }
        out
    }

    /// Loops where the skin bends, and parts that come apart
    pub fn bends(&self, clips: &[Clip]) -> Vec<String> {
        let (mut out, mut thin) = (vec![], vec![]);
        for b in 0..self.rig.bones.len() {
            let Some(up) = self.rig.bones[b].parent.filter(|_| !self.swings.contains(&b)) else { continue };
            // how much it bends, and when
            let bend = |q: Quat| 2.0 * q[3].abs().min(1.0).acos().to_degrees();
            let Some((most, clip, frame)) = clips.iter().enumerate().flat_map(|(i, c)| c.frames.iter().enumerate().map(move |(k, f)| (bend(f[b].1), i, k))).max_by(|x, y| x.0.total_cmp(&y.0)) else { continue };
            if most < 25.0 {
                continue;
            }
            let (joint, name) = (self.rig.bones[b].at, &self.rig.bones[b].name);
            let below = |p: &Part, q: usize| self.bodies[p.body].w[q].first().is_some_and(|w| self.over(w.0).any(|o| o == b));
            // loops go across the limb: at an ankle, across the shin and not across the foot
            let (shin, own) = (unit(self.rig.bones[up].way), unit(self.rig.bones[b].way));
            let axis = if dot(shin, own) > 0.5 { unit(add(shin, own)) } else { shin };
            for (i, p) in self.all.iter().enumerate() {
                let (v, w) = (&self.bodies[p.body].v, &self.bodies[p.body].w);
                let down = p.points.iter().filter(|q| below(p, **q)).count();
                if down == 0 || down == p.points.len() {
                    continue;
                }
                let along = |q: usize| dot(sub(v[q], joint), axis);
                let mut wide: Vec<f32> = p.points.iter().map(|q| (along(*q).abs(), len(sub(sub(v[*q], joint), mul(axis, along(*q)))))).fold((f32::MAX, vec![]), |(d, mut l), (a, r)| if a < d - 0.005 { (a, vec![r]) } else { if a < d + 0.005 { l.push(r) }; (d.min(a), l) }).1;
                wide.sort_by(f32::total_cmp);
                let r = wide[wide.len() / 2].max(0.005);
                // loops are counted along each side of the limb, because a ring is seldom square to the bone
                let u = side(axis);
                let n = cross(axis, u);
                let mut sides: Vec<Vec<f32>> = vec![vec![]; 8];
                for q in p.points.iter().filter(|q| len(sub(v[**q], joint)) < r * 2.2 && along(**q).abs() < r * 1.5) {
                    let d = sub(v[*q], joint);
                    sides[((dot(d, n).atan2(dot(d, u)) / std::f32::consts::TAU + 0.5) * 8.0) as usize % 8].push(along(*q));
                }
                let mut many: Vec<usize> = sides.iter_mut().filter(|t| !t.is_empty()).map(|t| { t.sort_by(f32::total_cmp); 1 + t.windows(2).filter(|w| w[1] - w[0] > r * 0.18).count() }).collect();
                many.sort_unstable();
                let loops = many.get(many.len() / 2).copied().unwrap_or(0);
                let shared = p.points.iter().any(|q| w[*q].len() > 1 && along(*q).abs() < r * 1.5);
                let need = if most > 50.0 { 3 } else { 2 };
                if loops >= need && !shared {
                    out.push(format!("joint {name} bends {most:.0} degrees in {}, and no point of '{}' is shared by both bones: it breaks in a fold. Give the loop on the joint half to {} and half to {name}", clips[clip].name, p.name, self.rig.bones[up].name));
                    continue;
                }
                if loops < need {
                    out.push(format!("joint {name} bends {most:.0} degrees in {}, and '{}' has {loops} loop{} there. It needs {need}: one on the joint shared by both bones, and {} {:.1} cm from it. limb() makes them", clips[clip].name, p.name, if loops == 1 { "" } else { "s" }, if need == 3 { "one at each side," } else { "another" }, r * 80.0));
                    continue;
                }
                let m = self.when(&clips[clip], frame);
                // the crease always gets near the joint; the outer side is the one that has to keep its width
                let pose = self.rig.pose(&clips[clip].frames[frame]);
                let out = unit(sub(unit(q_turn(pose[up].turn, self.rig.bones[up].way)), unit(q_turn(pose[b].turn, self.rig.bones[b].way))));
                let Some(is) = self.tree(&m, i).ray(pose[b].at, out, 1.0).filter(|_| self.tree(&self.rest, i).holds(joint)) else { continue };
                if is < r * 0.45 {
                    thin.push(format!("joint {name}: '{}' gets thin when it bends {most:.0} degrees in {}: its outer side keeps {:.0} % of its width. Bend it less in that clip, or see that its middle loop is on the joint, half and half", p.name, clips[clip].name, is / r * 100.0));
                }
            }
            // two parts that touch at the joint, one for each bone
            for (i, p) in self.all.iter().enumerate().filter(|(_, p)| !p.soft && p.bones.contains(&b)) {
                for (k, o) in self.all.iter().enumerate().filter(|(k, o)| *k != i && !o.soft && o.bones.contains(&up) && !o.bones.contains(&b) && o.body == p.body) {
                    if p.bones.contains(&up) || (0..3).any(|x| self.rest.ends[i][1][x] + 0.002 < self.rest.ends[k][0][x] || self.rest.ends[i][0][x] > self.rest.ends[k][1][x] + 0.002) {
                        continue;
                    }
                    // if one goes well into the other, turning opens nothing. If they only touch, the outer side opens
                    let into = |a: usize, c: usize| self.all[a].points.iter().map(|q| self.deep(&self.rest, c, self.bodies[self.all[a].body].v[*q])).fold(0.0, f32::max);
                    let touch: Vec<usize> = p.points.iter().copied().filter(|q| self.tree(&self.rest, k).near(self.bodies[p.body].v[*q], 0.01, |_| true) < 0.002).collect();
                    if touch.is_empty() || into(i, k).max(into(k, i)) > 0.005 {
                        continue;
                    }
                    let m = self.when(&clips[clip], frame);
                    let open = touch.iter().map(|q| { let at = m.v[p.body][*q]; let t = self.tree(&m, k); if t.holds(at) { 0.0 } else { t.near(at, 0.5, |_| true) } }).fold(0.0, f32::max);
                    if open > 0.004 {
                        out.push(format!("joint {name}: '{}' and '{}' touch when still and come apart {:.1} cm in {}: make them one part that bends, or let one go further into the other", p.name, o.name, open * 100.0, clips[clip].name));
                    }
                }
            }
        }
        out.extend(thin);
        // the same fault on both sides is one fault
        let mut seen = HashSet::new();
        out.retain(|s| seen.insert(s.split(" bends ").next().unwrap_or(s).replace(".R", ".L").replace("(right)", "(left)") + s.split('\'').nth(1).unwrap_or("").trim_end_matches(" (right)").trim_end_matches(" (left)")));
        out
    }
}
