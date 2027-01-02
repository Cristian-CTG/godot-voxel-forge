//! What goes wrong when it moves: a part that goes through another, a joint without loops to bend, two parts that come apart.

use crate::maths::*;
use crate::motion::{Clip, Frame, Rig, FPS};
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
    under: HashSet<(usize, usize)>, // one slides under the other, and the piece says so
    hung: Vec<bool>, // the whole part follows what swings
}
/// Where everything is at a moment
struct Moment {
    v: Vec<Vec<V3>>,
    ends: Vec<[V3; 2]>,
    trees: Vec<OnceLock<Tree>>,
}

/// A direction, as long as its angle, as a turn
fn of_vector(v: V3) -> Quat {
    let a = len(v);
    let k = if a < 1e-7 { 0.5 } else { (a * 0.5).sin() / a };
    q_unit([v[0] * k, v[1] * k, v[2] * k, (a * 0.5).cos()])
}

impl<'a> Parts<'a> {
    pub fn new(rig: &'a Rig, bodies: &'a [Body], swings: Vec<usize>, under: &[Vec<String>]) -> Self {
        let mut all = vec![];
        for (i, b) in bodies.iter().enumerate() {
            for (p, name) in b.names.iter().enumerate() {
                // trousers and boots cut from one skin bend as one: measured apart, each has a loop less than there is
                let skin = b.one.get(p).copied().unwrap_or(-1.0);
                if skin >= 0.0 && b.one[..p].contains(&skin) {
                    continue;
                }
                let mine: Vec<&Face> = b.f.iter().filter(|f| f.part == Some(p) || skin >= 0.0 && f.part.is_some_and(|o| b.one[o] == skin)).collect();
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
        // what hangs from one bone is one thing, however many parts it has
        let hung: Vec<bool> = all.iter().map(|p: &Part| p.bones.iter().all(|b| swings.contains(b))).collect();
        for (p, _) in all.iter_mut().zip(&hung).filter(|p| *p.1 && p.0.bones.len() == 1) {
            p.name = p.bones.iter().map(|b| rig.bones[*b].name.clone()).collect();
        }
        let said = |p: &Part| p.name.trim_end_matches(" (left)").trim_end_matches(" (right)").to_string();
        let under = (0..all.len()).flat_map(|a| (0..all.len()).map(move |b| (a, b))).filter(|(a, b)| under.iter().any(|u| [*a, *b].iter().all(|p| u.contains(&said(&all[*p]))))).collect();
        let z = bodies.iter().flat_map(|b| &b.v).fold((f32::MAX, f32::MIN), |(a, c), p| (a.min(p[2]), c.max(p[2])));
        let rest = Self::moment(bodies, &all, bodies.iter().map(|b| b.v.clone()).collect());
        Self { rig, bodies, all, rest, tall: z.1 - z.0, swings, hung, under }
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
        // the bone that fills a joint counts as the one it follows
        let real = |b: usize| self.rig.bones[b].half.unwrap_or(b);
        let Some(k) = self.bodies[p.body].w[point].first().map(|w| real(w.0)) else { return true };
        let theirs: HashSet<usize> = self.all[other].bones.iter().map(|b| real(*b)).collect();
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
        holds(k, at, &theirs) || theirs.iter().any(|o| holds(*o, at, &HashSet::from([k])))
    }
    /// A leg that goes up inside of a coat is not seen. It is if its skin comes out through the cloth while its bone stays inside
    fn covered(&self, a: usize, b: usize) -> bool {
        let leg = |n: &str| ["UpperLeg", "FrontUpperLeg", "BackUpperLeg"].iter().any(|k| n.starts_with(k));
        let under = |k: usize| self.over(k).find(|o| leg(&self.rig.bones[*o].name));
        // a whole leg, and its first loop, which is shared with the hips
        let Some(top) = self.all[a].bones.iter().filter_map(|k| under(*k)).min() else { return false };
        let whole = self.all[a].bones.iter().all(|k| under(*k) == Some(top) || self.rig.bones[top].parent == Some(*k));
        let apart = self.all[b].bones.iter().any(|k| under(*k).is_none());
        // trousers go around the hips, and cover nothing: what is covered is inside already at rest, where the thigh begins
        let (at, way) = (self.rig.bones[top].at, self.rig.bones[top].way);
        let v = &self.bodies[self.all[a].body].v;
        let high: Vec<V3> = self.all[a].points.iter().map(|q| v[*q]).filter(|p| dot(sub(*p, at), way) < 0.3 * dot(way, way)).collect();
        whole && apart && !high.is_empty() && high.iter().filter(|p| self.tree(&self.rest, b).holds(**p)).count() * 5 >= high.len() * 4 && self.tree(&self.rest, b).holds(add(self.rig.bones[top].at, mul(self.rig.bones[top].way, 0.1)))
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
    pub fn through(&self, clips: &[Clip], arms: bool) -> Vec<Through> {
        let arm: Vec<bool> = self.all.iter().map(|p| p.bones.iter().any(|b| self.over(*b).any(|o| self.rig.bones[o].name.starts_with("UpperArm.")))).collect();
        let least = 0.010 * (self.tall / 1.3).max(0.4);
        let times: Vec<(usize, usize)> = clips.iter().enumerate().flat_map(|(i, c)| (0..c.frames.len() - usize::from(c.round)).step_by(2).map(move |f| (i, f))).collect();
        let cover: HashSet<(usize, usize)> = (0..self.all.len()).flat_map(|a| (0..self.all.len()).map(move |b| (a, b))).filter(|(a, b)| a != b && self.covered(*a, *b)).collect();
        let found = share(times.len(), |t| {
            let (clip, frame) = times[t];
            let (m, pose) = (self.when(&clips[clip], frame), self.rig.pose(&clips[clip].frames[frame]));
            let mut out: Vec<(usize, usize, f32, V3)> = vec![];
            for a in (0..self.all.len()).filter(|a| !self.all[*a].soft) {
                for b in (0..self.all.len()).filter(|b| *b != a && !self.under.contains(&(a, *b)) && (!arms || (arm[a] || arm[*b]) && !self.hung[a] && !self.hung[*b])) {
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
            let arm = (arm[a] || arm[b]) && !self.hung[a] && !self.hung[b];
            match all.iter_mut().find(|o| o.clip == clip && (o.who == who || o.who[0] == who[1] && o.who[1] == who[0])) {
                Some(o) if o.deep < deep => *o = Through { clip, frame, who, deep, out, at, arm },
                Some(_) => {}
                None => all.push(Through { clip, frame, who, deep, out, at, arm }),
            }
        }
        all.sort_by(|a, b| b.deep.total_cmp(&a.deep));
        all
    }
    /// What hangs leans on the body and does not go into it. In each frame many slants are tried, and then the way through the whole clip that crosses least and moves least is taken:
    /// pushing frame by frame it would leave by one side and then by the other, or too late
    pub fn clear(&self, c: &mut Clip) {
        let n = c.frames.len() - usize::from(c.round);
        let there: Vec<Moment> = share(n, |i| self.when(c, i));
        for &b in &self.swings {
            let bone = &self.rig.bones[b];
            let free = |o: usize| !self.hung[o] && !self.all[o].soft;
            // its points: some of them, far from each other
            let mut left: Vec<(usize, usize)> = self.all.iter().enumerate().filter(|(_, p)| !p.soft).flat_map(|(i, p)| p.points.iter().filter(|q| self.bodies[p.body].w[**q].first().is_some_and(|w| w.0 == b)).map(move |q| (i, *q))).collect();
            let still = |(i, q): (usize, usize)| self.bodies[self.all[i].body].v[q];
            let wide = left.iter().map(|p| len(sub(still(*p), bone.at))).fold(0.0, f32::max);
            left.retain(|p| len(sub(still(*p), bone.at)) > len(bone.way) * 0.3);
            let mut mine: Vec<(usize, usize)> = vec![];
            while mine.len() < 24 && !left.is_empty() {
                let far = |p: &(usize, usize)| mine.iter().map(|m| len(sub(still(*m), still(*p)))).fold(len(sub(still(*p), bone.at)), f32::min);
                let k = (0..left.len()).max_by(|x, y| far(&left[*x]).total_cmp(&far(&left[*y]))).unwrap_or(0);
                mine.push(left.swap_remove(k));
            }
            if mine.is_empty() {
                continue;
            }
            // how deep it was modelled in each part. None: they are joined there
            let was: Vec<Vec<Option<f32>>> = share(mine.len(), |k| (0..self.all.len()).map(|o| (free(o) && o != mine[k].0 && !self.joined(mine[k].0, mine[k].1, o)).then(|| self.deep(&self.rest, o, still(mine[k])))).collect());
            let whole: Vec<usize> = (0..self.all.len()).filter(|i| self.all[*i].bones.len() == 1 && self.all[*i].bones.contains(&b)).collect();
            let other: Vec<(usize, usize)> = (0..self.all.len()).filter(|o| free(*o) && !whole.is_empty()).flat_map(|o| self.all[o].points.iter().map(move |q| (o, *q))).filter(|(o, q)| !self.joined(*o, *q, whole[0])).collect();
            // slants, in two turns across the bone
            let u = side(bone.way);
            let v = unit(cross(bone.way, u));
            let slants: Vec<V3> = std::iter::once([0.0; 3]).chain([7.0f32, 15.0, 25.0, 38.0, 55.0].into_iter().flat_map(|d| (0..12).map(move |k| (d.to_radians(), k as f32 * std::f32::consts::TAU / 12.0))).map(|(d, a)| add(mul(u, d * a.cos()), mul(v, d * a.sin())))).collect();
            let deep = |i: usize, s: V3| {
                let (m, f) = (&there[i], &c.frames[i]);
                let pose = self.rig.pose(f);
                let now = Place { turn: q_mul(pose[b].turn, of_vector(s)), at: pose[b].at };
                let mut worst = 0.0f32;
                for (p, was) in mine.iter().zip(&was) {
                    let at = now.of(sub(still(*p), bone.at));
                    for (o, was) in was.iter().enumerate() {
                        let (Some(was), e) = (was, &m.ends[o]) else { continue };
                        if (0..3).all(|k| at[k] > e[0][k] && at[k] < e[1][k]) {
                            worst = worst.max(self.deep(m, o, at) - was);
                        }
                    }
                }
                let back = q_back(now.turn);
                for &(o, q) in &other {
                    let d = sub(m.v[self.all[o].body][q], now.at);
                    if dot(d, d) > wide * wide {
                        continue;
                    }
                    let own = add(q_turn(back, d), bone.at);
                    for &i in &whole {
                        let e = &self.rest.ends[i];
                        if (0..3).all(|k| own[k] > e[0][k] && own[k] < e[1][k]) {
                            worst = worst.max(self.deep(&self.rest, i, own) - self.deep(&self.rest, i, self.bodies[self.all[o].body].v[q]));
                        }
                    }
                }
                worst
            };
            let touch: Vec<bool> = share(n, |i| deep(i, [0.0; 3]) >= 0.004);
            if !touch.contains(&true) {
                continue;
            }
            // far in time from any touch it stays as it is, and there is nothing to try
            let close: Vec<bool> = (0..n as i32).map(|i| (-10..=10).any(|d| touch[if c.round { (i + d).rem_euclid(n as i32) } else { (i + d).clamp(0, n as i32 - 1) } as usize])).collect();
            let cost: Vec<Vec<f32>> = share(n, |i| slants.iter().map(|s| { let d = (if close[i] { deep(i, *s) } else { 0.0 } - 0.002).max(0.0) * 100.0; d * d + dot(*s, *s) }).collect());
            let step: Vec<Vec<f32>> = slants.iter().map(|a| slants.iter().map(|b| { let d = sub(*a, *b); dot(d, d) * 30.0 }).collect()).collect();
            // a clip that repeats is walked three times, and the middle one is kept
            let long = if c.round { n * 3 } else { n };
            let (mut sum, mut from) = (cost[0].clone(), vec![]);
            for i in 1..long {
                let best: Vec<(usize, f32)> = step.iter().map(|s| sum.iter().zip(s).map(|(a, b)| a + b).enumerate().fold((0, f32::MAX), |m, k| if k.1 < m.1 { k } else { m })).collect();
                sum = best.iter().zip(&cost[i % n]).map(|(b, c)| b.1 + c).collect();
                from.push(best.into_iter().map(|b| b.0).collect::<Vec<_>>());
            }
            let mut way = vec![(0..slants.len()).fold(0, |m, k| if sum[k] < sum[m] { k } else { m })];
            for f in from.iter().rev() {
                way.push(f[way[way.len() - 1]]);
            }
            way.reverse();
            let n = n as i32;
            let at = |q: i32| slants[way[if c.round { q.rem_euclid(n) + n } else { q.clamp(0, n - 1) } as usize]];
            for (i, f) in c.frames.iter_mut().enumerate() {
                let sum = (-2i32..=2).fold([0.0; 3], |s, d| add(s, mul(at(i as i32 + d), (3 - d.abs()) as f32)));
                f[b].1 = q_unit(q_mul(f[b].1, of_vector(mul(sum, 1.0 / 9.0))));
            }
        }
    }
    /// Opens the arms of a clip a little, if with that they stop going through the body
    pub fn ease(&self, c: &mut Clip, most: f32) -> f32 {
        let mut bad: Vec<usize> = self.through(std::slice::from_ref(c), true).iter().map(|t| t.frame).collect();
        bad.sort_unstable();
        bad.dedup();
        let Some(o) = (!bad.is_empty()).then(|| self.opening(c, &bad)).flatten().filter(|o| *o <= most) else { return 0.0 };
        self.rig.turn(&mut c.frames, "UpperArm.L", [0.0, -o, 0.0]);
        self.rig.turn(&mut c.frames, "UpperArm.R", [0.0, o, 0.0]);
        o
    }
    /// How far the arms have to open so that nothing goes through, if that is enough
    fn opening(&self, c: &Clip, bad: &[usize]) -> Option<f32> {
        // first its worst moments: if they never come out, the rest does not matter
        let worst: Vec<Frame> = bad.iter().map(|f| c.frames[*f].clone()).collect();
        let clean = |o: f32, frames: &[Frame], round: bool| {
            let mut frames = frames.to_vec();
            self.rig.turn(&mut frames, "UpperArm.L", [0.0, -o, 0.0]);
            self.rig.turn(&mut frames, "UpperArm.R", [0.0, o, 0.0]);
            self.through(&[Clip { name: c.name.clone(), round, faced: c.faced, frames }], true).is_empty()
        };
        (1..=7).map(|k| k as f32 * 4.0).find(|o| worst.iter().all(|f| clean(*o, std::slice::from_ref(f), false)) && clean(*o, &c.frames, c.round))
    }
    pub fn tell(&self, clips: &[Clip], found: &[Through], opened: &[f32]) -> Vec<String> {
        let mut out = vec![];
        for (i, c) in clips.iter().enumerate() {
            let mine: Vec<&Through> = found.iter().filter(|t| t.clip == i).collect();
            if mine.is_empty() {
                continue;
            }
            let l: Vec<String> = mine.iter().take(4).map(|t| format!("{} {:.1} cm {} {} at {:.2} s", t.who[0], t.deep * 100.0, if t.out { "out of" } else { "into" }, t.who[1], t.frame as f32 / FPS)).collect();
            let way = if !mine.iter().any(|t| t.arm) { String::new() } else { self.opening(c, &mine.iter().filter(|t| t.arm).map(|t| t.frame).collect::<Vec<_>>()).map_or(". Opening the arms is not enough: change the pose, or make that part thinner".into(), |o| format!(". With \"open\": {:.0} the arms come out", opened[i] + o)) };
            out.push(format!("clip {}: goes through: {}{}{way}", c.name, l.join("; "), if mine.len() > 4 { format!("; and {} more", mine.len() - 4) } else { String::new() }));
        }
        out
    }

    /// An arm or a leg that begins in the air, beside the body and not inside of it
    pub fn loose(&self, clips: &[Clip]) -> Vec<String> {
        let mut out: Vec<String> = vec![];
        for (b, bone) in self.rig.bones.iter().enumerate().filter(|(_, b)| ["UpperArm.", "UpperLeg.", "FrontUpperLeg.", "BackUpperLeg."].iter().any(|n| b.name.starts_with(n))) {
            let real = |k: usize| self.rig.bones[k].half.unwrap_or(k);
            let limb = |k: usize| self.over(real(k)).any(|o| o == b);
            let side = |k: usize| limb(k) || self.rig.bones[real(k)].name.starts_with("Shoulder.");
            // the body that holds it: what follows neither this limb nor its shoulder
            let trunk: Vec<usize> = (0..self.all.len()).filter(|i| !self.all[*i].soft && !self.hung[*i] && self.over(b).skip(1).any(|o| self.all[*i].bones.contains(&o) && !side(o))).collect();
            for (i, p) in self.all.iter().enumerate().filter(|(i, p)| !p.soft && !self.hung[*i] && p.bones.contains(&b)) {
                // the skin of the limb goes from this bone to the next one. A plate on it does not
                if !p.bones.iter().any(|k| limb(*k) && real(*k) != b) || trunk.contains(&i) && p.points.iter().filter(|q| self.bodies[p.body].w[**q].first().is_some_and(|w| !side(w.0))).count() * 3 > p.points.len() {
                    continue;
                }
                let v = &self.rest.v[p.body];
                let along = |q: usize| dot(sub(v[q], bone.at), unit(bone.way));
                let first = p.points.iter().map(|q| along(*q)).fold(f32::MAX, f32::min);
                let inner = p.points.iter().copied().filter(|q| !limb(self.bodies[p.body].w[*q].first().map_or(b, |w| w.0)));
                let mut end: Vec<usize> = inner.collect();
                if end.is_empty() {
                    end = p.points.iter().copied().filter(|q| along(*q) < first + len(bone.way) * 0.06).collect();
                }
                let held = |m: &Moment| end.iter().filter(|q| trunk.iter().any(|t| *t != i && self.tree(m, *t).holds(m.v[p.body][**q]))).count() as f32 / end.len() as f32;
                let still = held(&self.rest);
                if still < 0.4 {
                    out.push(format!("joint {}: '{}' begins in the air: {:.0} % of its end is inside of the body. Take it further in: limb(..., into=(a place inside))", bone.name, p.name, still * 100.0));
                    continue;
                }
                let times: Vec<(usize, usize)> = clips.iter().enumerate().flat_map(|(c, k)| (0..k.frames.len()).step_by(4).map(move |f| (c, f))).collect();
                if let Some((h, (c, f))) = share(times.len(), |t| (held(&self.when(&clips[times[t].0], times[t].1)), times[t])).into_iter().min_by(|a, b| a.0.total_cmp(&b.0)).filter(|w| w.0 < 0.2) {
                    out.push(format!("joint {}: '{}' comes out of the body in {} at {:.2} s: {:.0} % of its end is left inside. Take it further in with into", bone.name, p.name, clips[c].name, f as f32 / FPS, h * 100.0));
                }
            }
        }
        // the same on both sides is said once
        let left: HashSet<String> = out.iter().filter(|s| s.contains(".L:")).map(|s| s.split(':').next().unwrap_or("").replace(".L", ".R")).collect();
        out.retain(|s| !left.contains(s.split(':').next().unwrap_or("")));
        out
    }
    /// The least thickness of a limb just after its joint, as a share of what it has there when still, or farther down if that is less
    fn neck(&self, p: usize, b: usize, up: usize, m: &Moment, pose: &[Place]) -> Option<f32> {
        let (part, bone) = (&self.all[p], &self.rig.bones[b]);
        let (way, far) = (unit(bone.way), len(bone.way));
        let real = |k: usize| self.rig.bones[k].half.unwrap_or(k);
        let w = &self.bodies[part.body].w;
        let mine: Vec<&[usize; 3]> = part.tris.iter().filter(|t| t.iter().all(|q| w[*q].iter().filter(|k| real(k.0) == b).map(|k| k.1).sum::<f32>() > 0.5)).collect(); // the trunk beside a shoulder is not the arm
        let turn = pose[b].turn;
        let bent = unit(q_turn(turn, way));
        let was = unit(q_turn(pose[up].turn, way));
        let side = sub(was, mul(bent, dot(was, bent)));
        if len(side) < 0.05 || far < 1e-4 {
            return None;
        }
        let side = unit(side);
        let still = unit(q_turn([-turn[0], -turn[1], -turn[2], turn[3]], side));
        // a cut across the limb: from where to where it goes, only near its own line
        let wide = |v: &[V3], at: V3, way: V3, side: V3, s: f32, reach: f32| {
            let mut ends = [f32::MAX, f32::MIN];
            for t in &mine {
                let e = t.map(|q| dot(sub(v[q], at), way) - far * s);
                for (x, y) in [(0, 1), (1, 2), (2, 0)] {
                    if (e[x] < 0.0) != (e[y] < 0.0) {
                        let k = e[x] / (e[x] - e[y]);
                        let c = dot(sub(add(v[t[x]], mul(sub(v[t[y]], v[t[x]]), k)), at), side);
                        if c.abs() < reach {
                            ends = [ends[0].min(c), ends[1].max(c)];
                        }
                    }
                }
            }
            (ends[1] > ends[0]).then_some(ends[1] - ends[0])
        };
        let rest = &self.rest.v[part.body];
        let limb = wide(rest, bone.at, way, still, 0.4, far)?;
        (2..=6).filter_map(|k| {
            let s = k as f32 * 0.05;
            let less = wide(rest, bone.at, way, still, s, limb * 2.0)?.min(limb); // a neck or an ankle are thin by themselves
            Some(wide(&m.v[part.body], pose[b].at, bent, side, s, limb * 2.0)? / less)
        }).min_by(f32::total_cmp)
    }
    /// Loops where the skin bends, and parts that come apart
    pub fn bends(&self, clips: &[Clip]) -> Vec<String> {
        let (mut out, mut thin) = (vec![], vec![]);
        for b in 0..self.rig.bones.len() {
            let Some(up) = self.rig.bones[b].parent.filter(|_| !self.swings.contains(&b) && self.rig.bones[b].half.is_none()) else { continue };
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
                // one skin has other limbs too: only what follows this joint says how wide it is
                let real = |k: usize| self.rig.bones[k].half.unwrap_or(k);
                let own = |q: usize| w[q].iter().any(|k| real(k.0) == b || real(k.0) == up);
                let mut wide: Vec<f32> = p.points.iter().filter(|q| own(**q)).map(|q| (along(*q).abs(), len(sub(sub(v[*q], joint), mul(axis, along(*q)))))).fold((f32::MAX, vec![]), |(d, mut l), (a, r)| if a < d - 0.005 { (a, vec![r]) } else { if a < d + 0.005 { l.push(r) }; (d.min(a), l) }).1;
                wide.sort_by(f32::total_cmp);
                let r = wide[wide.len() / 2].max(0.005);
                // loops are counted along each side of the limb, because a ring is seldom square to the bone
                let u = side(axis);
                let n = cross(axis, u);
                let mut sides: Vec<Vec<f32>> = vec![vec![]; 8];
                for q in p.points.iter().filter(|q| own(**q) && len(sub(v[**q], joint)) < r * 2.2 && along(**q).abs() < r * 1.5) {
                    let d = sub(v[*q], joint);
                    sides[((dot(d, n).atan2(dot(d, u)) / std::f32::consts::TAU + 0.5) * 8.0) as usize % 8].push(along(*q));
                }
                let mut many: Vec<usize> = sides.iter_mut().filter(|t| !t.is_empty()).map(|t| { t.sort_by(f32::total_cmp); 1 + t.windows(2).filter(|w| w[1] - w[0] > r * 0.18).count() }).collect();
                many.sort_unstable();
                let loops = many.get(many.len() / 2).copied().unwrap_or(0);
                let shared = p.points.iter().any(|q| (w[*q].len() > 1 || w[*q].iter().any(|k| self.rig.bones[k.0].half == Some(b))) && along(*q).abs() < r * 1.5);
                let finger = r <= self.tall * 0.012;
                let need = if most > 50.0 && !finger { 3 } else if finger && most < 50.0 && shared { 1 } else { 2 }; // a finger folds well with two, and a little with one
                if loops >= need && !shared {
                    out.push(format!("joint {name} bends {most:.0} degrees in {}, and no point of '{}' is shared by both bones: it breaks in a fold. Give the loop on the joint half to {} and half to {name}", clips[clip].name, p.name, self.rig.bones[up].name));
                    continue;
                }
                let few = || format!("joint {name} bends {most:.0} degrees in {}, and '{}' has {loops} loop{} there. It needs {need}: one on the joint shared by both bones, and {} {:.1} cm from it. limb() makes them", clips[clip].name, p.name, if loops == 1 { "" } else { "s" }, if need == 3 { "one at each side," } else { "another" }, r * 80.0);
                let m = self.when(&clips[clip], frame);
                // in one skin the rings lie at a slant, and the joint can be a hair away from the surface: neither loops nor a ray from the joint say anything.
                // What is seen does: how thick the limb is just after the joint, bent and still
                if loops < need && self.bodies[p.body].one.iter().any(|o| *o >= 0.0) {
                    if let Some(keeps) = self.neck(i, b, up, &m, &self.rig.pose(&clips[clip].frames[frame])).filter(|k| *k < 0.75) {
                        out.push(format!("joint {name}: '{}' gets a neck when it bends {most:.0} degrees in {}: just after the joint it keeps {:.0} % of its thickness. Another loop there, the joint nearer to the outer side, or more of the turn for the points around it", p.name, clips[clip].name, keeps * 100.0));
                    }
                    continue;
                }
                // the crease always gets near the joint; the outer side is the one that has to keep its width
                let pose = self.rig.pose(&clips[clip].frames[frame]);
                let away = unit(sub(unit(q_turn(pose[up].turn, self.rig.bones[up].way)), unit(q_turn(pose[b].turn, self.rig.bones[b].way))));
                let Some(is) = self.tree(&m, i).ray(pose[b].at, away, 1.0).filter(|_| self.tree(&self.rest, i).holds(joint)) else {
                    if loops < need { out.push(few()); }
                    continue;
                };
                // against what there was that way when still: a shoulder is never as wide above as it is in front
                let t = q_mix(pose[up].turn, pose[b].turn, 0.5);
                let was = self.tree(&self.rest, i).ray(joint, q_turn([-t[0], -t[1], -t[2], t[3]], away), 1.0).unwrap_or(r).min(r * 1.5);
                if loops < need {
                    out.push(few());
                    continue;
                }
                if is < was * 0.45 {
                    thin.push(format!("joint {name}: '{}' gets thin when it bends {most:.0} degrees in {}: its outer side keeps {:.0} % of its width. {}", p.name, clips[clip].name, is / was * 100.0, if self.rig.bones.iter().any(|o| o.half == Some(b)) { "Bend it less in that clip, or see that its middle loop is on the joint, half and half".into() } else { format!("Put '{name}' in HALF, and a bone that turns half will fill the joint") }));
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
                    if touch.is_empty() || touch.iter().any(|q| self.bodies[p.body].w[*q].len() > 1 || self.bodies[p.body].w[*q].iter().any(|k| self.rig.bones[k.0].half.is_some())) || into(i, k).max(into(k, i)) > 0.005 {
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
