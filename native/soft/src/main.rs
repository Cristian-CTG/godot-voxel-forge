//! soft: a character with skin, in low poly or as a drawing with a line of ink, without any engine. studio/soft.py calls it with what soft/describe.py wrote.

mod gltf;
#[path = "../../simplify/src/json.rs"]
mod json;
#[path = "../../forge/src/maths.rs"]
#[allow(dead_code)]
mod maths;
mod motion;
mod paint;
mod photo;
mod piece;
#[path = "../../forge/src/png.rs"]
mod png;
mod joints;
mod space;
mod spare;
mod wrap;

use gltf::{Library, Picture};
use json::quote;
use maths::*;
use motion::{Clip, Rig, FPS};
use photo::{bent, posed, Film, Shot, Tri};
use piece::*;
use space::*;
use std::collections::HashSet;
use std::process::ExitCode;
use std::time::Instant;

const USE: &str = "usage: soft piece.json [--style toon|lowpoly] [--out piece.glb] [--picture sheet.png] [--look sheet|head|looks|clips|joints|faults] [--clip NAME [--near BONE]] [--size PIXELS] [--library clips.glb] [--still] [--fine MILLIMETRES]";
const WARM: V3 = [0.50, 0.50, 0.60]; // drawing: what is left of the colour in the shade
const TONES: [f32; 4] = [1.0, 0.955, 1.04, 0.91]; // low poly: the same paint, with the small differences of its faces

struct Given(Vec<String>);
impl Given {
    fn text(&self, k: &str) -> Option<&str> {
        self.0.iter().position(|a| a == k).and_then(|i| self.0.get(i + 1)).map(String::as_str)
    }
    fn has(&self, k: &str) -> bool {
        self.0.iter().any(|a| a == k)
    }
}

/// Low poly: how much sky each corner sees: creases, under a belt, behind a pack
fn creases(bodies: &[Body]) -> Vec<Vec<Vec<f32>>> {
    let tall = bodies.iter().flat_map(|b| &b.v).map(|p| p[2]).fold(0.0, f32::max);
    let far = 0.14 * (tall / 1.7 + 0.2).min(1.0);
    let tree = Tree::new(bodies.iter().flat_map(|b| b.f.iter().flat_map(|f| cut(&b.v, &f.q).into_iter().map(|t| (t.map(|k| b.v[f.q[k]]), 0)))).collect());
    let ways: Vec<V3> = (0..32).map(|i| { let z = 1.0 - (i as f32 + 0.5) / 32.0; let (s, c) = (i as f32 * 2.399_963).sin_cos(); let r = (1.0 - z * z).sqrt(); [c * r, s * r, z] }).collect();
    bodies.iter().map(|b| share(b.f.len(), |i| {
        let f = &b.f[i];
        let n = unit(plane(&b.v, &f.q));
        let (mid, u) = (middle(&b.v, &f.q), side(n));
        let v = cross(n, u);
        f.q.iter().map(|p| {
            let p = add(lerp(b.v[*p], mid, 0.12), mul(n, 0.0015));
            let (mut hit, mut all) = (0.0, 0.0);
            for w in &ways {
                all += w[2];
                if let Some(d) = tree.ray(p, add(add(mul(u, w[0]), mul(v, w[1])), mul(n, w[2])), far) {
                    hit += w[2] * (1.0 - d / far).sqrt();
                }
            }
            1.0 - 0.62 * hit / all * if f.soft { 0.5 } else { 1.0 }
        }).collect()
    })).collect()
}

/// Low poly: a small picture with a square for each colour and tone
fn squares(bodies: &[Body], c: &paint::Paints, even: bool) -> (Vec<Picture>, Vec<Vec<Vec<[f32; 2]>>>) {
    let mut used: Vec<usize> = bodies.iter().flat_map(|b| b.f.iter().map(|f| f.c)).collect();
    used.sort_unstable();
    used.dedup();
    let (wide, high) = (64, used.len().div_ceil(4).next_power_of_two() * 4);
    let picture = |glow: bool| Picture { side: [wide, high], rgb: (0..wide * high).flat_map(|i| {
        let k = i / wide / 4 * 16 + i % wide / 4;
        used.get(k / 4).map_or([0; 3], |u| c.inks[*u].map(|v| (v * if glow { c.glow[*u] } else { TONES[k % 4] }).clamp(0.0, 1.0)).map(|v| (v * 255.0).round() as u8))
    }).collect() };
    let uv = bodies.iter().map(|b| b.f.iter().map(|f| {
        let t = if even || f.soft || c.plain.contains(&f.c) { 0 } else { [0, 0, 1, 2, 0, 1, 2, 3][((chance(middle(&b.v, &f.q), 11) * 0.5 + 0.5) * 7.99) as usize] };
        let k = used.binary_search(&f.c).unwrap_or(0) * 4 + t;
        vec![[(k % 16 * 4 + 2) as f32 / wide as f32, (k / 16 * 4 + 2) as f32 / high as f32]; f.q.len()]
    }).collect()).collect();
    (if used.iter().any(|u| c.glow[*u] > 0.0) { vec![picture(false), picture(true)] } else { vec![picture(false)] }, uv)
}

/// The bands of the paint, to whole faces
fn striped(b: &mut Body, l: &[Stripe]) {
    for s in l {
        let all: f32 = s.bands.iter().map(|b| b.0).sum();
        for i in 0..b.f.len() {
            let mut m = flip(middle(&b.v, &b.f[i].q));
            if s.both {
                m[0] = m[0].abs();
            }
            let x = (dot(sub(m, s.from), s.way) - s.lo) / (s.hi - s.lo);
            if (0.0..1.0).contains(&x) && s.parts.iter().any(|p| p == b.part(&b.f[i])) {
                let mut at = x * all;
                if let Some((_, c)) = s.bands.iter().find(|k| { let yes = at < k.0; at -= k.0; yes }) {
                    b.f[i].c = *c;
                }
            }
        }
    }
}

struct Bare {
    v: Vec<V3>,
    w: Vec<Weights>,
    who: Vec<String>, // the part of each point
}
/// What can be measured, and a person would say later
fn measure(rig: &Rig, bare: &[Bare], clips: &[Clip], floor: bool) -> Vec<String> {
    let mut fix = vec![];
    let low = bare.iter().flat_map(|b| &b.v).map(|p| p[2]).fold(f32::MAX, f32::min);
    if floor && low.abs() > 0.004 {
        fix.push(format!("it should stand on the ground, and its lowest point is at {low:.3} m"));
    }
    for c in clips {
        if c.round {
            let (a, b) = (rig.pose(&c.frames[0]), rig.pose(&c.frames[c.frames.len() - 1]));
            let (d, n) = (0..a.len()).map(|i| (len(sub(a[i].at, b[i].at)), i)).fold((0.0, 0), |m, k| if k.0 > m.0 { k } else { m });
            if d > 0.01 {
                fix.push(format!("clip {}: it should repeat, and {} jumps {:.0} cm from its end to its beginning", c.name, rig.bones[n].name, d * 100.0));
            }
        }
        if let Some([_, face]) = rig.lean(&c.frames).filter(|f| !c.faced && f[1].abs() > 10.0) {
            fix.push(format!("clip {}: the face looks {:.0} degrees {}. If it is not on purpose: \"face\": 0", c.name, face.abs(), if face > 0.0 { "down" } else { "up" }));
        }
        let lows = share(c.frames.len(), |i| {
            let now = rig.pose(&c.frames[i]);
            bare.iter().flat_map(|b| b.v.iter().zip(&b.w).zip(&b.who)).map(|((p, w), who)| (bent(rig, &now, *p, w)[2], who)).fold((f32::MAX, ""), |m, (z, who)| if z < m.0 { (z, who) } else { m })
        });
        let (at, (deep, who)) = lows.iter().enumerate().fold((0, (f32::MAX, "")), |m, (i, v)| if v.0 < m.1 .0 { (i, *v) } else { m });
        if floor && deep - low.min(0.0) < -0.02 {
            fix.push(format!("clip {}: {who} sinks {:.0} cm into the ground, at {:.2} s", c.name, (low.min(0.0) - deep) * 100.0, at as f32 / FPS));
        }
    }
    fix
}

type Seen = (Vec<Vec<Tri>>, Vec<Shot>, [usize; 2], usize);
#[allow(clippy::too_many_arguments)]
fn looks(what: &str, near: &[joints::Through], clip: Option<&str>, close: Option<&str>, solids: &[Solid], rig: &Rig, clips: &[Clip], ends: [V3; 2], head: Option<[f32; 4]>) -> Result<Seen, String> {
    let [lo, hi] = ends;
    let (mid, high) = (mul(add(lo, hi), 0.5), hi[2] - lo[2]);
    let span = high.max((hi[0] - lo[0]).max(hi[1] - lo[1]) * 1.15) * 1.08;
    let still = |look: &str, bare: bool| posed(solids, rig, None, look, bare);
    if what == "head" || what == "looks" {
        let [x, f, z, tall] = head.ok_or("to look at the head the piece has to say where it is: HEAD = (x, f, z, size), in metres")?;
        let shot = |set, turn, up| Shot { set, turn, up, mid: [x, -f, z], tall };
        if what == "looks" {
            let names: Vec<&str> = std::iter::once("").chain(solids.iter().flat_map(|o| o.shapes.iter().map(|s| s.0.as_str()))).collect();
            return Ok((names.iter().map(|n| still(n, true)).collect(), (0..names.len()).map(|i| shot(i, 14.0, 0.0)).collect(), [320, 320], 5));
        }
        let sets: Vec<Vec<Tri>> = if solids.iter().any(|o| o.off) { vec![still("", false), still("", true)] } else { vec![still("", false)] };
        let round: Vec<(f32, f32)> = (0..12).map(|k| (k as f32 * 30.0, 0.0)).chain([(0.0, 15.0), (0.0, 30.0), (0.0, 45.0), (30.0, 30.0), (0.0, -25.0), (30.0, -25.0)]).collect();
        let shots = (0..sets.len()).flat_map(|s| round.iter().map(move |r| shot(s, r.0, r.1))).collect();
        return Ok((sets, shots, [300, 300], 6));
    }
    if what == "clips" {
        let mine: Vec<&Clip> = clips.iter().filter(|c| clip.is_none_or(|n| n == c.name)).collect();
        if mine.is_empty() {
            return Err(if clips.is_empty() { "the piece has no clips".into() } else { format!("there is no clip {}. There are: {}", clip.unwrap_or(""), clips.iter().map(|c| c.name.as_str()).collect::<Vec<_>>().join(", ")) });
        }
        let body = rig.find("Body").unwrap_or(0);
        let all: Vec<(usize, usize)> = mine.iter().enumerate().flat_map(|(i, c)| (0..8).map(move |k| (i, ((c.frames.len() - 1) * k) / if c.round { 8 } else { 7 }))).collect();
        let made = share(all.len(), |i| { let (c, f) = all[i]; let m = rig.pose(&mine[c].frames[f]); (m[body].at, posed(solids, rig, Some(&m), "", false)) });
        if let Some(n) = close {
            // one part, from near, in each moment: from its outer side, from the front and from behind
            let b = rig.find(n).ok_or_else(|| format!("near: there is no bone {n}. There are: {}", rig.bones.iter().map(|b| b.name.as_str()).collect::<Vec<_>>().join(", ")))?;
            if mine.len() > 1 {
                return Err("near needs clip: the name of one".into());
            }
            let side = if n.ends_with(".R") { -1.0 } else { 1.0 };
            let at: Vec<V3> = all.iter().map(|(c, f)| rig.pose(&mine[*c].frames[*f])[b].at).collect();
            let shots = [90.0, 15.0, 160.0].into_iter().flat_map(|t| at.iter().enumerate().map(move |(set, mid)| Shot { set, turn: t * side, up: 8.0, mid: *mid, tall: high * 0.34 })).collect();
            return Ok((made.into_iter().map(|m| m.1).collect(), shots, [230, 250], 8));
        }
        let shots = made.iter().enumerate().map(|(set, (at, _))| Shot { set, turn: 50.0, up: 8.0, mid: [at[0], at[1], mid[2]], tall: span * 1.2 }).collect();
        return Ok((made.into_iter().map(|m| m.1).collect(), shots, [230, 290], 8));
    }
    if what == "faults" {
        let worst = &near[..near.len().min(12)];
        if worst.is_empty() {
            return Err("nothing goes through anything in its clips".into());
        }
        let sets = share(worst.len(), |i| posed(solids, rig, Some(&rig.pose(&clips[worst[i].clip].frames[worst[i].frame])), "", false));
        let shots = worst.iter().enumerate().map(|(set, t)| { let d = sub(t.at, mid); Shot { set, turn: d[0].atan2(-d[1]).to_degrees(), up: 12.0, mid: t.at, tall: high * 0.42 } }).collect();
        return Ok((sets, shots, [360, 360], 4));
    }
    if what == "joints" {
        // each joint of a limb when it bends most, seen along the axis of its turn
        let ends = ["UpperArm.L", "LowerArm.L", "UpperLeg.L", "LowerLeg.L", "FrontUpperLeg.L", "FrontLowerLeg.L", "BackUpperLeg.L", "BackLowerLeg.L"];
        let bend = |q: Quat| 2.0 * q[3].abs().min(1.0).acos();
        let worst: Vec<(usize, &motion::Frame)> = ends.iter().filter_map(|n| rig.find(n)).filter_map(|b| clips.iter().filter(|c| clip.is_none_or(|n| n == c.name)).flat_map(|c| &c.frames).max_by(|x, y| bend(x[b].1).total_cmp(&bend(y[b].1))).map(|f| (b, f))).collect();
        if worst.is_empty() {
            return Err("there are no clips, or no limbs with the names of a person: UpperArm.L, LowerArm.L, UpperLeg.L, LowerLeg.L".into());
        }
        let sets = share(worst.len(), |i| posed(solids, rig, Some(&rig.pose(worst[i].1)), "", false));
        let shots = worst.iter().enumerate().flat_map(|(set, (b, f))| {
            let m = rig.pose(f);
            let (q, up) = (f[*b].1, rig.bones[*b].parent.map_or(Place::NONE.turn, |p| m[p].turn));
            let axis = q_turn(up, [q[0], q[1], q[2]]);
            let out = sub(m[*b].at, [m[0].at[0], m[0].at[1], 0.0]);
            let k = if axis[0] * out[0] + axis[1] * out[1] < 0.0 { -1.0 } else { 1.0 };
            let turn = (axis[0] * k).atan2(-axis[1] * k).to_degrees();
            [0.0, 50.0].map(|more| Shot { set, turn: turn + more, up: 5.0, mid: m[*b].at, tall: high * 0.36 })
        }).collect();
        return Ok((sets, shots, [320, 320], 4));
    }
    if what != "sheet" {
        return Err("look can be sheet, head, looks, clips, joints or faults".into());
    }
    Ok((vec![still("", false)], [(0.0, 0.0), (90.0, 0.0), (180.0, 0.0), (35.0, 15.0)].map(|(turn, up)| Shot { set: 0, turn, up, mid, tall: span }).into(), [480, 560], 4))
}

fn run() -> Result<String, String> {
    let g = Given(std::env::args().skip(1).collect());
    let t0 = Instant::now();
    let file = |p: &str| std::fs::read(p).map_err(|e| format!("{p}: {e}"));
    let j = json::parse(&String::from_utf8(file(g.0.first().ok_or(USE)?)?).map_err(|e| e.to_string())?)?;
    let name = j.need("name")?.text()?;
    let style = g.text("--style").map_or_else(|| j.need("style")?.text(), Ok)?;
    let quads = yes(j.need("quads")?);
    let toon = match style { "toon" => true, "lowpoly" => false, _ => return Err("style can be toon or lowpoly".into()) };
    let size = g.text("--size").map_or(Ok(1024), str::parse).ok().filter(|s| [512, 1024, 2048, 4096].contains(s)).ok_or("size can be 512, 1024, 2048 or 4096")?;
    let rig = Rig::read(j.need("bones")?)?;
    let inks = j.need("paint")?.list()?.iter().map(|c| many::<3>(c).map(|c| c.map(|v| v / 255.0))).collect::<Result<Vec<_>, _>>()?;
    let mut glow = vec![0.0; inks.len()];
    for k in j.need("glow")?.list()? {
        let [c, v]: [f32; 2] = many(k)?;
        *glow.get_mut(c as usize).ok_or("GLOW names a colour that is not there")? = v;
    }
    let plain = j.need("plain")?.list()?.iter().map(whole).collect::<Result<Vec<_>, _>>()?;
    let paints = paint::Paints { ink: whole(j.need("ink")?)?.min(inks.len() - 1), plain, glow, inks };
    let mut bodies = j.need("bodies")?.list()?.iter().map(|b| body(b, rig.bones.len(), paints.inks.len())).collect::<Result<Vec<_>, _>>()?;
    let stripes = j.need("stripes")?.list()?.iter().map(stripe).collect::<Result<Vec<_>, _>>()?;
    if stripes.iter().any(|s| s.hi <= s.lo || s.bands.iter().any(|b| b.1 >= paints.inks.len())) {
        return Err("STRIPES: a band goes from a smaller to a larger number".into());
    }
    let bare: Vec<Bare> = bodies.iter().map(|b| {
        let mut who = vec![String::new(); b.v.len()];
        b.f.iter().for_each(|f| f.q.iter().for_each(|p| who[*p] = b.part(f).into()));
        Bare { v: b.v.clone(), w: b.w.clone(), who }
    }).collect();

    let mut shapes: Vec<(String, Vec<V3>)> = vec![];
    for k in j.need("looks")?.list()? {
        let [n, v] = k.list()? else { return Err("an expression has two things".into()) };
        shapes.push((n.text()?.into(), points(v)?));
    }
    let (mut clips, mut lack, mut opened): (Vec<Clip>, Vec<String>, Vec<f32>) = (vec![], vec![], vec![]);
    let lib = g.text("--library").filter(|_| !g.has("--still")).map(|p| Library::read(&file(p)?)).transpose()?;
    let mut soles = vec![vec![]; rig.bones.len()];
    for (p, w) in bare.iter().flat_map(|b| b.v.iter().zip(&b.w)) {
        if let Some((b, _)) = w.first().filter(|w| ["Foot", "FF", "FFB"].contains(&rig.bones[w.0].name.split('.').next().unwrap_or(""))) {
            soles[*b].push(*p);
        }
    }
    let hang = j.need("hang")?.list()?.iter().map(many::<5>).collect::<Result<Vec<_>, _>>()?;
    let mut touch = vec![vec![]; rig.bones.len()];
    for (p, w) in bare.iter().flat_map(|b| b.v.iter().zip(&b.w)) {
        if let Some((b, _)) = w.first().filter(|w| !hang.iter().any(|h| h[0] as usize == w.0)) {
            touch[*b].push(*p);
        }
    }
    let (mut lent, mut made): (Vec<String>, HashSet<String>) = (vec![], HashSet::new());
    for c in if g.has("--still") { &[] } else { j.need("clips")?.list()? } {
        let n = c.need("name")?.text()?;
        let own = c.get("own").filter(|_| lib.is_none());
        let c = own.unwrap_or(c);
        if own.is_some() {
            lent.push(n.into());
        }
        let wanted = |k: &str| c.get(k).map(num).transpose();
        let mut frames = match c.get("from") {
            Some(from) => {
                let Some(lib) = &lib else { lack.push(n.into()); continue };
                rig.retarget(lib, from.text()?).map_err(|e| format!("clip {n}: {e}"))?
            }
            None => rig.animate(c, &clips)?,
        };
        rig.posture(&mut frames, wanted("back")?, wanted("face")?);
        if let Some(o) = wanted("open")? {
            rig.turn(&mut frames, "UpperArm.L", [0.0, -o, 0.0]);
            rig.turn(&mut frames, "UpperArm.R", [0.0, o, 0.0]);
        }
        if c.get("plant").is_some_and(yes) {
            let round = yes(c.need("loop")?);
            rig.plant(&mut frames, &soles);
            rig.lift(&mut frames, &touch, round);
            rig.plant(&mut frames, &soles);
        }
        if c.get("ease_arms").is_some_and(yes) && wanted("open")?.is_none() {
            made.insert(n.into());
        }
        opened.push(wanted("open")?.unwrap_or(0.0));
        clips.push(Clip { name: n.into(), round: yes(c.need("loop")?), faced: yes(c.need("faced")?), frames });
    }
    for c in &mut clips {
        for h in &hang {
            rig.hang(&mut c.frames, *h, c.round);
        }
    }
    let t1 = t0.elapsed();
    // what an expression moves stays as it is
    let face = bodies.iter().position(|b| b.name == "face");
    if face.is_some_and(|f| shapes.iter().any(|s| s.1.len() != bodies[f].v.len())) {
        return Err("an expression has other points than the face".into());
    }
    let moving: HashSet<usize> = face.map_or(HashSet::new(), |f| (0..bodies[f].v.len()).filter(|i| shapes.iter().any(|s| len(sub(s.1[*i], bodies[f].v[*i])) > 1e-6)).collect());
    let whole_tris = |l: &[Body]| l.iter().flat_map(|b| &b.f).map(|f| f.q.len() - 2).sum::<usize>();
    let was = whole_tris(&bodies);
    let (faults, near) = if clips.is_empty() { (vec![], vec![]) } else {
        let p = joints::Parts::new(&rig, &bodies, hang.iter().map(|h| h[0] as usize).collect(), &j.need("under")?.list()?.iter().map(words).collect::<Result<Vec<_>, _>>()?);
        if !hang.is_empty() {
            clips.iter_mut().for_each(|c| p.clear(c));
        }
        for (c, o) in clips.iter_mut().zip(&mut opened) {
            if made.contains(&c.name) {
                *o += p.ease(c, 20.0);
            }
        }
        let l = p.through(&clips, false);
        let mut t = p.tell(&clips, &l, &opened);
        t.extend(p.loose(&clips));
        t.extend(p.bends(&clips));
        (t, l)
    };
    clips.iter_mut().for_each(|c| rig.settle(&mut c.frames));
    let t2 = t0.elapsed();
    let tall = bare.iter().flat_map(|b| &b.v).map(|p| p[2]).fold(f32::MIN, f32::max) - bare.iter().flat_map(|b| &b.v).map(|p| p[2]).fold(f32::MAX, f32::min);
    let fine = g.text("--fine").map_or(Ok(tall * 2.0), |v| v.parse().map_err(|_| "fine is a number of millimetres"))? / 1000.0;
    // without clips nobody knows what will be seen later
    let unseen = if fine > 0.0 && (rig.bones.is_empty() || !clips.is_empty()) { spare::hidden(&mut bodies, &rig, &clips, &moving) } else { 0 };
    let mut joined = 0;
    for b in &mut bodies {
        if !toon && quads {
            // each face of four sides is one plane for the eye, as it was modelled: cut and joined, it looks like crumpled paper
            b.clean();
            continue;
        }
        if !toon {
            b.facets();
            striped(b, &stripes);
            b.clean();
            joined += if fine > 0.0 { spare::fewer(b, &|_| fine, &moving) } else { 0 };
            continue;
        }
        b.clean();
        let was: Vec<Vec<V3>> = if b.name == "face" { shapes.iter().map(|s| b.normals(&s.1)).collect() } else { vec![] };
        let from = if fine > 0.0 {
            joined += spare::fewer(b, &|_| fine, &moving);
            // the line only shows its edge: it can have less, while it stays out of the body
            let (kept, line) = (b.f.clone(), b.line.clone());
            spare::fewer(b, &|p| p.map_or(0.0, |p| line[p] * 0.6), &moving);
            let lean = std::mem::replace(&mut b.f, kept);
            b.ink(paints.ink, &lean)
        } else {
            let all = b.f.clone();
            b.ink(paints.ink, &all)
        };
        for ((_, v), ns) in shapes.iter_mut().zip(&was) {
            for &(p, d) in &from {
                v.push(add(v[p], mul(ns[p], d)));
            }
        }
    }
    bodies.iter_mut().for_each(Body::clean);
    let (pictures, uv, shade) = if toon {
        let uv = wrap::wrap(&bodies, &paints.plain, size)?;
        let p = paint::bake(&j, &paints, &bodies, &uv, size)?;
        (p, uv.into_iter().map(|b| b.into_iter().map(|f| f.into_iter().map(|c| c.map(|v| v / size as f32)).collect()).collect()).collect(), vec![vec![]; bodies.len()])
    } else {
        let (p, uv) = squares(&bodies, &paints, quads);
        (p, uv, creases(&bodies))
    };
    let head = j.given("head").map(many::<4>).transpose()?;
    let solids: Vec<Solid> = bodies.iter().enumerate().map(|(i, b)| {
        let mut n = corners(b, !toon, |f| if f.part.is_some_and(|p| b.edge[p] > 0.0) { 24.0 } else { 48.0 });
        if let Some([x, _, z, _]) = head { // the face takes its light from its place, as an egg: the light never carves it
            let much = if toon { 0.88 } else { 0.80 };
            for (face, n) in b.f.iter().zip(&mut n).filter(|(f, _)| f.soft) {
                for (p, n) in face.q.iter().zip(n).filter(|(_, n)| n[1] < -0.1) {
                    *n = unit(add(mul(unit([(b.v[*p][0] - x) * 6.0, -1.0, (b.v[*p][2] - z) * 1.2]), much), mul(*n, 1.0 - much)));
                }
            }
        }
        solid(b, &n, &uv[i], &shade[i], if b.name == "face" { &shapes } else { &[] })
    }).collect();

    let mut fix = measure(&rig, &bare, &clips, yes(j.need("floor")?));
    fix.extend(faults);
    let tris: usize = solids.iter().map(|o| o.tris.len()).sum();
    let limit = whole(j.need("tris")?)?;
    if limit > 0 && tris > limit {
        fix.push(format!("{tris} triangles, and TRIS says {limit}"));
    }
    let save = |p: &str, b: &[u8]| std::fs::write(p, b).map_err(|e| format!("{p}: {e}"));
    let tone = toon.then_some(WARM);
    if let Some(p) = g.text("--out") {
        save(p, &gltf::write(name, &rig, &solids, &clips, &pictures, tone))?;
    }
    let t3 = t0.elapsed();
    let (lo, hi) = bare.iter().flat_map(|b| &b.v).fold(([f32::MAX; 3], [f32::MIN; 3]), |(l, h), p| (std::array::from_fn(|i| l[i].min(p[i])), std::array::from_fn(|i| h[i].max(p[i]))));
    if let Some(p) = g.text("--picture") {
        let clip = g.text("--clip");
        let (sets, shots, side, across) = looks(if clip.is_some() || g.text("--near").is_some() { "clips" } else { g.text("--look").unwrap_or("sheet") }, &near, clip, g.text("--near"), &solids, &rig, &clips, [lo, hi], head)?;
        let s = photo::sheet(&Film::new(tone).photos(&sets, &pictures, &shots, side), side, across);
        save(p, &png::write(&s.rgb, s.side[0], s.side[1]))?;
    }

    let mut parts: Vec<(&str, usize)> = vec![];
    for (b, f) in bodies.iter().flat_map(|b| b.f.iter().map(move |f| (b, f))).filter(|(_, f)| f.part.is_some()) {
        let (n, k) = (b.part(f), f.q.len() - 2);
        match parts.iter_mut().find(|p| p.0 == n) { Some(p) => p.1 += k, None => parts.push((n, k)) }
    }
    parts.sort_by_key(|p| std::cmp::Reverse(p.1));
    let line: usize = solids.iter().map(|o| o.ink.iter().filter(|i| **i).count()).sum();
    let cut = whole(j.need("cut")?)?;
    let notes = if cut > 0 { quote(&format!("{cut} points followed more than 4 bones: only the 4 strongest stay")) } else { String::new() };
    let list = |l: Vec<String>| l.join(", ");
    let d = sub(hi, lo);
    Ok(format!("{{\"ok\": true, \"style\": {}, \"size\": [{:.3}, {:.3}, {:.3}], \"triangles\": {{{}}}, \"line\": {line}, \"parts\": [{}], \"bones\": {}, \"clips\": {{{}}}, \"lack\": [{}], \"lent\": [{}], \"looks\": [{}], \"drawing\": {:?}, \"fix\": [{}], \"notes\": [{notes}], \"was\": {was}, \"unseen\": {unseen}, \"joined\": {joined}, \"ms\": {{\"clips\": {}, \"joints\": {}, \"shape, paint and file\": {}, \"photos\": {}}}}}",
        quote(style), d[0], d[1], d[2], list(solids.iter().map(|o| format!("{}: {}", quote(&o.name), o.tris.len())).collect()), list(parts.iter().map(|p| format!("[{}, {}]", quote(p.0), p.1)).collect()), rig.bones.len(),
        list(clips.iter().map(|c| format!("{}: {:.3}", quote(&c.name), c.long())).collect()), list(lack.iter().map(|l| quote(l)).collect()), list(lent.iter().map(|l| quote(l)).collect()), list(shapes.iter().map(|s| quote(&s.0)).collect()), pictures[0].side, list(fix.iter().map(|f| quote(f)).collect()),
        t1.as_millis(), (t2 - t1).as_millis(), (t3 - t2).as_millis(), (t0.elapsed() - t3).as_millis()))
}

fn main() -> ExitCode {
    match run() {
        Ok(s) => {
            println!("{s}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}
