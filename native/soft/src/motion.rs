//! Skeleton and clips. A clip is a list of frames, one for each 1/30 s, and a frame is, for each bone, how much it moves and turns from its rest.
//! Bones are not turned at rest, so a turn is always in the axes of the character: x to its left, y back, z up.

use crate::gltf::Library;
use crate::json::Json;
use crate::maths::*;
use crate::piece::{many, num, yes};
use crate::space::*;

pub const FPS: f32 = 30.0;
pub struct Bone {
    pub name: String,
    pub parent: Option<usize>,
    pub at: V3,
    pub way: V3, // from its head to its tail
    pub half: Option<usize>, // it turns a share of what this one does: half, to fill the joint, or what a hard plate over it needs
    pub share: f32,
}
pub type Frame = Vec<(V3, Quat)>;
#[derive(Clone)]
pub struct Clip {
    pub name: String,
    pub round: bool, // it repeats
    pub faced: bool, // the piece says where the face looks
    pub frames: Vec<Frame>,
}
impl Clip {
    pub fn long(&self) -> f32 {
        (self.frames.len() - 1) as f32 / FPS
    }
}
pub struct Rig {
    pub bones: Vec<Bone>,
}
type Leg = (usize, usize, usize);

/// Two bones that reach a place. tip: where the second one ends, as it sees it. pole: where the joint looks
fn reach(m: &mut [Place], up: usize, low: usize, tip: V3, goal: V3, pole: Option<V3>) {
    let (h, k) = (m[up].at, m[low].at);
    let (l1, l2, d) = (len(sub(k, h)), len(sub(m[low].of(tip), k)), sub(goal, h));
    let far = len(d).max((l1 - l2).abs() * 1.001 + 1e-5).min((l1 + l2) * 0.9995);
    let u = unit(d);
    let flat = |v: V3| sub(v, mul(u, dot(v, u)));
    let mut bend = flat(pole.unwrap_or(sub(k, h)));
    if len(bend) < 1e-5 {
        bend = flat([0.0, -1.0, 0.0]);
    }
    let a = (l1 * l1 - l2 * l2 + far * far) / (2.0 * far);
    let joint = add(add(h, mul(u, a)), mul(unit(bend), (l1 * l1 - a * a).max(0.0).sqrt()));
    let inner = Place { turn: q_mul(q_back(m[up].turn), m[low].turn), at: q_turn(q_back(m[up].turn), sub(k, h)) };
    m[up].turn = q_unit(q_mul(arc(sub(k, h), sub(joint, h)), m[up].turn));
    m[low] = m[up].then(inner);
    let now = sub(m[low].of(tip), m[low].at);
    m[low].turn = q_unit(q_mul(arc(now, sub(add(h, mul(u, far)), m[low].at)), m[low].turn));
}

impl Rig {
    pub fn read(j: &Json) -> Result<Self, String> {
        let mut bones: Vec<Bone> = vec![];
        for b in j.list()? {
            let [name, p, h, t, of, share] = b.list()? else { return Err("a bone has six things".into()) };
            let (p, h) = (num(p)?, many(h)?);
            if p >= bones.len() as f32 {
                return Err("a bone comes before its parent".into());
            }
            bones.push(Bone { name: name.text()?.into(), parent: (p >= 0.0).then_some(p as usize), at: h, way: sub(many(t)?, h), half: Some(num(of)?).filter(|o| *o >= 0.0).map(|o| o as usize), share: num(share)? });
        }
        if bones.iter().any(|b| b.half.is_some_and(|o| o >= bones.len())) {
            return Err("half of a bone that is not there".into());
        }
        Ok(Self { bones })
    }
    pub fn find(&self, n: &str) -> Option<usize> {
        self.bones.iter().position(|b| b.name == n)
    }
    fn all<const N: usize>(&self, n: [&str; N]) -> Option<[usize; N]> {
        let l: Vec<usize> = n.iter().filter_map(|n| self.find(n)).collect();
        l.try_into().ok()
    }
    /// From its parent
    pub fn rel(&self, b: usize) -> V3 {
        self.bones[b].parent.map_or(self.bones[b].at, |p| sub(self.bones[b].at, self.bones[p].at))
    }
    pub fn still(&self) -> Frame {
        vec![([0.0; 3], Place::NONE.turn); self.bones.len()]
    }
    pub fn pose(&self, f: &Frame) -> Vec<Place> {
        let mut m: Vec<Place> = vec![];
        for b in 0..f.len() {
            let (l, q) = self.halved(f, b);
            let own = Place { turn: q, at: add(self.rel(b), l) };
            m.push(self.bones[b].parent.map_or(own, |p| m[p].then(own)));
        }
        m
    }
    /// A bone that fills a joint has no movement of its own
    fn halved(&self, f: &Frame, b: usize) -> (V3, Quat) {
        self.bones[b].half.map_or(f[b], |o| (f[o].0, q_mix(Place::NONE.turn, f[o].1, self.bones[b].share)))
    }
    /// Writes it in the clip, for who reads it without knowing this
    pub fn settle(&self, clip: &mut [Frame]) {
        for f in clip {
            for b in (0..f.len()).filter(|b| self.bones[*b].half.is_some()) {
                f[b] = self.halved(f, b);
            }
        }
    }
    /// What a bone moves and turns by itself to be where it is
    fn own(&self, m: &[Place], b: usize) -> (V3, Quat) {
        let p = self.bones[b].parent.map_or(Place::NONE, |p| m[p]);
        (sub(q_turn(q_back(p.turn), sub(m[b].at, p.at)), self.rel(b)), q_unit(q_mul(q_back(p.turn), m[b].turn)))
    }
    fn legs(&self) -> Vec<Leg> {
        [("UpperLeg", "LowerLeg", "Foot"), ("FrontUpperLeg", "FrontLowerLeg", "FF"), ("BackUpperLeg", "BackLowerLeg", "FFB")].iter()
            .flat_map(|l| ["L", "R"].map(|s| self.all([l.0, l.1, l.2].map(|n| format!("{n}.{s}")).each_ref().map(String::as_str)))).flatten().map(|[a, b, c]| (a, b, c)).collect()
    }
    fn arm(&self, s: &str) -> Option<[usize; 3]> {
        self.all(["UpperArm", "LowerArm", "Wrist"].map(|n| format!("{n}.{s}")).each_ref().map(String::as_str))
    }
    fn tip(&self, low: usize, end: usize) -> V3 {
        sub(self.bones[end].at, self.bones[low].at)
    }

    /// A clip from few poses, over the piece at rest or over another clip
    pub fn animate(&self, j: &Json, made: &[Clip]) -> Result<Vec<Frame>, String> {
        let name = j.need("name")?.text()?;
        let (seconds, round) = (num(j.need("seconds")?)?, yes(j.need("loop")?));
        if !(0.0..=120.0).contains(&seconds) {
            return Err(format!("clip {name}: from 0 to 120 seconds"));
        }
        let still = vec![self.still()];
        let (base, frozen) = match j.given("base").map(Json::list).transpose()? {
            Some([n, f]) => { let n = n.text()?; (made.iter().find(|c| c.name == n).map(|c| &c.frames).ok_or_else(|| format!("clip {name}: its base '{n}' was not made"))?, num(f)?) }
            _ => (&still, 0.0),
        };
        let (mut eases, mut tracks, mut with): (Vec<(f32, Ease)>, Vec<(String, Track)>, Vec<(String, usize)>) = (vec![], vec![], vec![]);
        for key in j.need("keys")?.list()? {
            let [t, Json::Map(m)] = key.list()? else { return Err(format!("clip {name}: a key is a time and what it moves")) };
            let t = num(t)?;
            for (what, v) in m {
                if what == "ease" {
                    eases.push((t, Ease::read(v.text()?).ok_or_else(|| format!("clip {name}: ease can be smooth, linear, snap, out or hold"))?));
                } else if let Some(h) = what.strip_suffix(".of") {
                    let b = v.text()?;
                    with.push((h.into(), self.find(b).ok_or_else(|| self.lost(name, b))?));
                } else {
                    let b = what.trim_end_matches(".loc").trim_end_matches(".to");
                    let good = if what.ends_with(".to") { b.strip_prefix("Hand.").is_some_and(|s| self.arm(s).is_some()) } else { b.starts_with("Knee.") || self.find(b).is_some() };
                    if !good {
                        return Err(self.lost(name, b));
                    }
                    let v = many(v).map_err(|e| format!("clip {name}, {what}: {e}"))?;
                    match tracks.iter_mut().find(|q| q.0 == *what) {
                        Some((_, q)) => q.keys.push((t, v, Ease::Smooth)),
                        None => tracks.push((what.clone(), Track { keys: vec![(t, v, Ease::Smooth)] })),
                    }
                }
            }
        }
        for (_, t) in &mut tracks {
            t.keys.iter_mut().for_each(|k| k.2 = eases.iter().find(|e| e.0 == k.0).map_or(Ease::Smooth, |e| e.1));
            if round {
                t.close(seconds);
            }
        }
        let lag = |b: &str| j.get("lag").and_then(|l| l.get(b)).map_or(Ok(0.0), num);
        let track = |n: &str| tracks.iter().find(|t| t.0 == n).map(|t| &t.1);
        let legs = self.legs();
        let mut out = vec![];
        for i in 0..=((seconds * FPS).round() as usize).max(1) {
            let t = i as f32 / FPS;
            let from = &base[if frozen >= 0.0 { (frozen as usize).min(base.len() - 1) } else { i % (base.len() - 1).max(1) }];
            let (m0, mut fr) = (self.pose(from), from.clone());
            let mut step = vec![Place::NONE; legs.len()];
            for (what, k) in tracks.iter().filter(|t| !t.0.ends_with(".to") && !t.0.starts_with("Knee.")) {
                let (b, moves) = what.strip_suffix(".loc").map_or((what.as_str(), false), |b| (b, true));
                let late = t - lag(b)?;
                let v = k.at(if round && late < 0.0 { late.rem_euclid(seconds) } else { late });
                let Some(b) = self.find(b) else { continue };
                if let Some(l) = legs.iter().position(|l| l.2 == b) { // a foot answers to the ground, and not to its leg
                    if moves { step[l].at = v } else { step[l].turn = euler(v) }
                } else if moves {
                    let p = self.bones[b].parent.map_or(Place::NONE.turn, |p| m0[p].turn);
                    fr[b].0 = add(fr[b].0, q_turn(q_back(p), v));
                } else {
                    fr[b].1 = turned(fr[b].1, m0[b].turn, euler(v));
                }
            }
            let mut m = self.pose(&fr);
            for (&(u, l, f), s) in legs.iter().zip(&step) {
                let knee = track(&format!("Knee.{}", &self.bones[u].name[self.bones[u].name.len() - 1..])).map(|k| k.at(t));
                let tip = self.tip(l, f);
                reach(&mut m, u, l, tip, add(m0[f].at, s.at), knee);
                m[f] = Place { turn: q_mul(s.turn, m0[f].turn), at: m[l].of(tip) }; // a leg has an end: the foot never lets go of it
                for b in [u, l, f] {
                    fr[b] = self.own(&m, b);
                }
            }
            for (s, x) in [("L", 0.55), ("R", -0.55)] {
                let hand = format!("Hand.{s}");
                let (Some(k), Some([u, l, w])) = (track(&format!("{hand}.to")), self.arm(s)) else { continue };
                let mut goal = k.at(t);
                if let Some((_, b)) = with.iter().find(|w| w.0 == hand) {
                    goal = m[*b].of(q_turn(q_back(m0[*b].turn), sub(goal, m0[*b].at)));
                }
                reach(&mut m, u, l, self.tip(l, w), goal, Some([x, 0.35, -0.8]));
                for b in [u, l] {
                    fr[b] = self.own(&m, b);
                }
            }
            out.push(fr);
        }
        if round {
            let n = out.len() - 1;
            out[n] = out[0].clone();
        }
        Ok(out)
    }
    fn lost(&self, clip: &str, b: &str) -> String {
        format!("clip {clip}: there is no bone {b}. There are: {}", self.bones.iter().map(|b| b.name.as_str()).collect::<Vec<_>>().join(", "))
    }

    /// Copies a clip from another humanoid: one with the names of the mannequin of Unreal, or with those of here
    pub fn retarget(&self, lib: &Library, clip: &str) -> Result<Vec<Frame>, String> {
        let same = lib.find("UpperArm.L").is_some();
        let map: Vec<Option<usize>> = self.bones.iter().map(|b| if b.name == "Root" { None } else if same { lib.find(&b.name) } else { lib.find(&mannequin(&b.name)?) }).collect();
        let lack: Vec<&str> = ["Body", "UpperLeg.L", "LowerLeg.L", "Foot.L", "UpperArm.L", "LowerArm.L"].into_iter().filter(|n| self.find(n).is_none_or(|b| map[b].is_none())).collect();
        if !lack.is_empty() {
            return Err(format!("to take clips from a library both skeletons need: {}", lack.join(", ")));
        }
        let legs: Vec<Leg> = self.legs().into_iter().filter(|l| self.bones[l.0].name.starts_with("Upper")).collect();
        let fit: Vec<Quat> = (0..self.bones.len()).map(|d| {
            let (Some(s), n) = (map[d], &self.bones[d].name) else { return Place::NONE.turn };
            let kids: Vec<usize> = (0..self.bones.len()).filter(|k| self.bones[*k].parent == Some(d) && map[*k].is_some()).collect();
            let end = legs.iter().find(|l| l.1 == d).map(|l| l.2).or(if kids.len() == 1 { Some(kids[0]) } else { None });
            match end {
                Some(e) if ["Upper", "Lower", "Index", "Middle", "Ring", "Pinky", "Thumb"].iter().any(|k| n.starts_with(k)) => map[e].map_or(Place::NONE.turn, |o| arc(sub(self.bones[e].at, self.bones[d].at), sub(lib.rest[o].at, lib.rest[s].at))),
                _ => Place::NONE.turn,
            }
        }).collect();
        let (body, thigh) = (self.find("Body"), self.find("UpperLeg.L").unwrap_or(0));
        let size = self.bones[thigh].at[2] / map[thigh].map_or(1.0, |o| lib.rest[o].at[2]).max(1e-3);
        let mut out = vec![];
        for s in lib.clip(clip)? {
            let (mut m, mut fr): (Vec<Place>, Frame) = (vec![], vec![]);
            for b in 0..self.bones.len() {
                let base = self.bones[b].parent.map_or(Place::NONE, |p| m[p]).then(Place { at: self.rel(b), ..Place::NONE });
                let now = map[b].map_or(base, |o| {
                    let turn = q_unit(q_mul(q_mul(s[o].turn, q_back(lib.rest[o].turn)), fit[b]));
                    let at = if Some(b) == body { add(self.bones[b].at, mul(sub(s[o].at, lib.rest[o].at), size)) } else { legs.iter().find(|l| l.2 == b).map_or(base.at, |l| m[l.1].of(self.tip(l.1, b))) };
                    Place { turn, at }
                });
                m.push(now);
                fr.push(self.own(&m, b));
            }
            if !same {
                self.hands(lib, &s, &mut fr);
            }
            out.push(fr);
        }
        Ok(out)
    }
    /// A library starts with the arms spread, and this skeleton with them down: the wrists would be bent. The hand follows the one of the library, and the fingers stay as they were modelled
    fn hands(&self, lib: &Library, s: &[Place], fr: &mut Frame) {
        for (k, l) in [("L", "l"), ("R", "r")] {
            let (Some(w), Some(o), Some(f)) = (self.find(&format!("Wrist.{k}")), lib.find(&format!("hand_{l}")), lib.find(&format!("middle_01_{l}"))) else { continue };
            let mine = self.find(&format!("Middle2.{k}")).map_or(self.bones[w].way, |m| sub(self.bones[m].at, self.bones[w].at));
            let goal = q_mul(q_mul(s[o].turn, q_back(lib.rest[o].turn)), arc(mine, sub(lib.rest[f].at, lib.rest[o].at)));
            let Some(p) = self.bones[w].parent else { continue };
            let mut q = q_unit(q_mul(q_back(self.pose(fr)[p].turn), goal));
            if q[3] < 0.0 {
                q = q.map(|v| -v);
            }
            let (a, most) = (2.0 * q[3].min(1.0).acos(), 40f32.to_radians());
            fr[w] = ([0.0; 3], if a > most { q_mix(Place::NONE.turn, q, most / a) } else { q }); // further, a glove would fold
            for (b, n) in self.bones.iter().enumerate().filter(|(_, b)| b.name.ends_with(k)) {
                if ["Index", "Middle", "Ring", "Pinky", "Thumb"].iter().any(|f| n.name.starts_with(f)) {
                    fr[b] = ([0.0; 3], Place::NONE.turn);
                }
            }
        }
    }
    /// One more turn for a bone, in the whole clip
    pub fn turn(&self, clip: &mut [Frame], bone: &str, deg: V3) {
        let Some(b) = self.find(bone) else { return };
        for f in clip {
            f[b].1 = turned(f[b].1, self.pose(f)[b].turn, euler(deg));
        }
    }
    /// How far the back leans ahead and how far the face looks down: their middle in the clip, in degrees
    pub fn lean(&self, clip: &[Frame]) -> Option<[f32; 2]> {
        let [body, neck, head] = self.all(["Body", "Neck", "Head"])?;
        let ang = |v: V3| (-v[1]).atan2(v[2]).to_degrees();
        let rest = ang(sub(self.bones[neck].at, self.bones[body].at));
        let sum = clip.iter().map(|f| self.pose(f)).fold([0.0; 2], |[a, b], m| [a + ang(sub(m[neck].at, m[body].at)) - rest, b - q_turn(m[head].turn, [0.0, -1.0, 0.0])[2].clamp(-1.0, 1.0).asin().to_degrees()]);
        Some(sum.map(|v| v / clip.len() as f32))
    }
    /// Libraries carry the head low, and with a hat it looks as if it stared at the floor. The movement stays: only its middle changes
    pub fn posture(&self, clip: &mut [Frame], back: Option<f32>, face: Option<f32>) {
        for (goal, which, bones) in [(back, 0, [("Abdomen", 0.6), ("Torso", 0.55)]), (face, 1, [("Neck", 0.45), ("Head", 0.55)])] {
            let bones: Vec<_> = bones.into_iter().filter(|b| self.find(b.0).is_some()).collect();
            let all: f32 = bones.iter().map(|b| b.1).sum();
            for _ in 0..3 {
                let (Some(goal), Some(now)) = (goal, self.lean(clip)) else { break };
                bones.iter().for_each(|(b, k)| self.turn(clip, b, [(goal - now[which]) * k / all, 0.0, 0.0]));
            }
        }
    }
    /// What hangs follows by itself. facts: bone, swings in a second, damping, most degrees, and how much it obeys the body (1) or the ground (0)
    pub fn hang(&self, clip: &mut [Frame], facts: [f32; 5], round: bool) {
        let [b, hz, damp, most, obey] = facts;
        let (b, n, w, most) = (b as usize, clip.len(), std::f32::consts::TAU * hz, most.to_radians());
        let (long, steps) = (len(self.bones[b].way), if round { n - 1 } else { n });
        let free: Vec<Place> = clip.iter().map(|f| self.bones[b].parent.map_or(Place::NONE, |p| self.pose(f)[p]).then(Place { at: self.rel(b), ..Place::NONE })).collect();
        let stiff = |i: usize| unit(q_turn(free[i].turn, self.bones[b].way));
        let aim = |i: usize| unit(add(mul(stiff(i), obey), [0.0, 0.0, obey - 1.0]));
        let (mut pos, mut vel, mut out) = (add(free[0].at, mul(aim(0), long)), [0.0; 3], vec![[0.0; 3]; n]);
        for _ in 0..if round { 4 } else { 1 } {
            for i in 0..steps {
                let j = if round { (i + steps - 1) % steps } else { i.max(1) - 1 };
                for s in 1..=6 {
                    let t = s as f32 / 6.0;
                    let head = lerp(free[j].at, free[i].at, t);
                    let g = unit(lerp(aim(j), aim(i), t));
                    vel = add(vel, mul(sub(mul(sub(add(head, mul(g, long)), pos), w * w), mul(vel, 2.0 * damp * w)), 1.0 / 180.0));
                    pos = add(pos, mul(vel, 1.0 / 180.0));
                    let mut d = unit(sub(pos, head));
                    let a = angle(g, d);
                    if a > most {
                        d = q_turn(q_mix(Place::NONE.turn, arc(g, d), most / a), g);
                        vel = mul(vel, 0.6);
                    }
                    pos = add(head, mul(d, long));
                }
                out[i] = unit(sub(pos, free[i].at));
            }
        }
        if round {
            out[steps] = out[0];
        }
        for (i, f) in clip.iter_mut().enumerate() {
            f[b] = ([0.0; 3], turned(Place::NONE.turn, free[i].turn, arc(stiff(i), out[i])));
        }
    }
    /// Takes out of the ground what is not a foot: a knee, a pack, a back. The whole body goes up and the feet stay where they were. points: those of each bone
    pub fn lift(&self, clip: &mut [Frame], points: &[Vec<V3>], round: bool) {
        let (Some(body), n) = (self.find("Body"), clip.len()) else { return };
        let legs = self.legs();
        let goals: Vec<Vec<V3>> = clip.iter().map(|f| { let m = self.pose(f); legs.iter().map(|l| m[l.2].at).collect() }).collect();
        for _ in 0..4 {
            let deep = share(n, |i| { let m = self.pose(&clip[i]); points.iter().enumerate().filter(|(b, _)| !legs.iter().any(|l| l.2 == *b)).flat_map(|(b, l)| l.iter().map(move |p| (b, p))).map(|(b, p)| -m[b].of(sub(*p, self.bones[b].at))[2]).fold(0.0, f32::max) });
            if deep.iter().all(|d| *d < 0.003) {
                break;
            }
            // it goes up before it touches, and without a jump
            let at = |l: &[f32], i: usize, d: i32| { let k = i as i32 + d; l[if round { k.rem_euclid(n as i32 - 1) } else { k.clamp(0, n as i32 - 1) } as usize] };
            let wide: Vec<f32> = (0..n).map(|i| (-4..=4).map(|d| at(&deep, i, d)).fold(0.0, f32::max)).collect();
            for (i, f) in clip.iter_mut().enumerate() {
                let up = (-4..=4).map(|d| at(&wide, i, d)).sum::<f32>() / 9.0;
                if up < 1e-4 {
                    continue;
                }
                let p = self.bones[body].parent.map_or(Place::NONE.turn, |p| self.pose(f)[p].turn);
                f[body].0 = add(f[body].0, q_turn(q_back(p), [0.0, 0.0, up]));
                let mut m = self.pose(f);
                for (&(u, l, e), goal) in legs.iter().zip(&goals[i]) {
                    let (tip, turn) = (self.tip(l, e), m[e].turn);
                    reach(&mut m, u, l, tip, *goal, None);
                    m[e] = Place { turn, at: m[l].of(tip) };
                    for b in [u, l, e] {
                        f[b] = self.own(&m, b);
                    }
                }
            }
        }
    }
    /// Takes the feet out of the ground, bending the knee. A library was made for other legs: with shorter ones its steps sink. soles: the points of each bone
    pub fn plant(&self, clip: &mut [Frame], soles: &[Vec<V3>]) {
        for (u, l, f) in self.legs() {
            let tip = self.tip(l, f);
            let floor = soles[f].iter().map(|p| p[2]).fold(f32::MAX, f32::min);
            for fr in clip.iter_mut() {
                let mut m = self.pose(fr);
                let low = soles[f].iter().map(|p| m[f].of(sub(*p, self.bones[f].at))[2]).fold(f32::MAX, f32::min);
                if soles[f].is_empty() || low >= floor {
                    continue;
                }
                let goal = add(m[f].at, [0.0, 0.0, floor - low]);
                reach(&mut m, u, l, tip, goal, None);
                m[f].at = m[l].of(tip);
                for b in [u, l, f] {
                    fr[b] = self.own(&m, b);
                }
            }
        }
    }
}
/// A turn in the axes of the character, added to a bone that is turned `now`
fn turned(own: Quat, now: Quat, more: Quat) -> Quat {
    q_unit(q_mul(own, q_mul(q_mul(q_back(now), more), now)))
}
fn mannequin(n: &str) -> Option<String> {
    for (a, b) in [("Body", "pelvis"), ("Abdomen", "spine_01"), ("Torso", "spine_02"), ("Chest", "spine_03"), ("Neck", "neck_01"), ("Head", "Head")] {
        if n == a {
            return Some(b.into());
        }
    }
    let (base, s) = n.split_once('.')?;
    let s = s.to_lowercase();
    for (a, b) in [("Shoulder", "clavicle"), ("UpperArm", "upperarm"), ("LowerArm", "lowerarm"), ("Wrist", "hand"), ("UpperLeg", "thigh"), ("LowerLeg", "calf"), ("Foot", "foot")] {
        if base == a {
            return Some(format!("{b}_{s}"));
        }
    }
    let k = base.chars().last()?.to_digit(10)?;
    let finger = base[..base.len() - 1].to_lowercase();
    if finger == "thumb" { Some(format!("thumb_0{k}_{s}")) } else { Some(format!("{finger}_0{}_{s}", k.checked_sub(1)?)) }
}

#[derive(Clone, Copy, PartialEq)]
enum Ease {
    Smooth,
    Linear,
    Snap,
    Out,
    Hold,
}
impl Ease {
    fn read(s: &str) -> Option<Self> {
        Some(match s { "smooth" => Self::Smooth, "linear" => Self::Linear, "snap" => Self::Snap, "out" => Self::Out, "hold" => Self::Hold, _ => return None })
    }
}
struct Track {
    keys: Vec<(f32, V3, Ease)>,
}
impl Track {
    /// It repeats: what comes after the end is the beginning
    fn close(&mut self, long: f32) {
        let first = self.keys[0];
        if self.keys[self.keys.len() - 1].0 < long - 1e-6 {
            self.keys.push((first.0 + long, first.1, Ease::Smooth));
        }
        if first.0 > 1e-6 && self.keys.len() > 1 {
            let k = self.keys[self.keys.len() - 2];
            self.keys.insert(0, (k.0 - long, k.1, Ease::Smooth));
        }
    }
    /// It goes through its keys and never beyond them
    fn at(&self, t: f32) -> V3 {
        let (k, n) = (&self.keys, self.keys.len());
        if n == 1 || t <= k[0].0 {
            return k[0].1;
        }
        if t >= k[n - 1].0 {
            return k[n - 1].1;
        }
        let i = k.partition_point(|k| k.0 <= t) - 1;
        let h = k[i + 1].0 - k[i].0;
        let x = (t - k[i].0) / h;
        let s = match k[i + 1].2 { Ease::Smooth => None, Ease::Linear => Some(x), Ease::Snap => Some(x * x * x), Ease::Out => Some(1.0 - (1.0 - x).powi(3)), Ease::Hold => Some(0.0) };
        if let Some(s) = s {
            return lerp(k[i].1, k[i + 1].1, s);
        }
        std::array::from_fn(|c| {
            let slope = |j: usize| {
                if j == 0 || j == n - 1 {
                    return 0.0;
                }
                let (h0, h1) = (k[j].0 - k[j - 1].0, k[j + 1].0 - k[j].0);
                let (d0, d1) = ((k[j].1[c] - k[j - 1].1[c]) / h0, (k[j + 1].1[c] - k[j].1[c]) / h1);
                let (w0, w1) = (2.0 * h1 + h0, h1 + 2.0 * h0);
                if d0 * d1 > 0.0 { (w0 + w1) / (w0 / d0 + w1 / d1) } else { 0.0 }
            };
            let (x2, x3) = (x * x, x * x * x);
            (2.0 * x3 - 3.0 * x2 + 1.0) * k[i].1[c] + (x3 - 2.0 * x2 + x) * h * slope(i) + (3.0 * x2 - 2.0 * x3) * k[i + 1].1[c] + (x3 - x2) * h * slope(i + 1)
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn a_leg_reaches_and_keeps_its_length() {
        let mut m = vec![Place { at: [0.0, 0.0, 1.0], ..Place::NONE }, Place { at: [0.0, -0.02, 0.5], ..Place::NONE }];
        reach(&mut m, 0, 1, [0.0, 0.02, -0.5], [0.1, 0.1, 0.2], None);
        assert!(len(sub(m[1].of([0.0, 0.02, -0.5]), [0.1, 0.1, 0.2])) < 1e-4);
        assert!((len(sub(m[1].at, m[0].at)) - 0.5004).abs() < 1e-3 && m[1].at[1] < 0.0);
    }
    #[test]
    fn the_names_of_the_mannequin() {
        assert_eq!([mannequin("UpperLeg.L"), mannequin("Index2.R"), mannequin("Thumb1.L"), mannequin("Hat1")], [Some("thigh_l".into()), Some("index_01_r".into()), Some("thumb_01_l".into()), None]);
    }
}
