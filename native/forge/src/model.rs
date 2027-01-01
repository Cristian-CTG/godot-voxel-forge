//! The piece, whatever engine it goes to: cubes, bones, faces and movements. SPEC.md describes the file.

use crate::json::{parse, quote, Json};
use crate::maths::*;
use std::collections::HashMap;

pub const LIT: u32 = 1 << 24;
pub type Cell = [i32; 3];

pub struct Bone {
    pub name: String,
    pub parent: Option<usize>,
    pub at: V3, // from its parent
    pub turn: Quat,
    pub stood: Quat, // how it was turned at rest, in the body, before straighten()
}
/// A face with its drawing: four corners, the way it looks, and its colours in rows
#[derive(Clone)]
pub struct Boxed {
    pub at: [V3; 4],
    pub n: V3,
    pub wide: usize,
    pub high: usize,
    pub inks: Vec<u32>,
}
pub struct Part {
    pub name: String,
    pub bone: Option<usize>,
    pub cells: HashMap<Cell, [u32; 6]>, // colour of each side: +x -x +y -y +z -z
    pub put: [V3; 4],                   // from cells to metres: three columns and the origin
    pub boxed: Vec<Boxed>,              // or faces already made, from simplify
}
/// A drawing that changes its expression
pub struct Face {
    pub name: String,
    pub bone: Option<usize>,
    pub points: Vec<V3>, // three for each triangle
    pub inks: Vec<u32>,  // one for each triangle
    pub shapes: Vec<(String, Vec<V3>)>,
}
pub struct Clip {
    pub name: String,
    pub turns: Vec<(usize, Vec<f32>, Vec<Quat>)>,
    pub moves: Vec<(usize, Vec<f32>, Vec<V3>)>,
}
pub struct Model {
    pub name: String,
    pub bones: Vec<Bone>,
    pub parts: Vec<Part>,
    pub faces: Vec<Face>,
    pub clips: Vec<Clip>,
    pub follow: Vec<(usize, usize, f32)>, // who turns in part with another bone
    pub bend: HashMap<String, f32>,       // degrees that a joint turns at most
}

fn floats(j: &Json) -> Result<Vec<f32>, String> {
    let l = j.list()?.iter().map(|v| v.num().map(|n| n as f32)).collect::<Result<Vec<_>, _>>()?;
    if l.iter().all(|v| v.is_finite()) { Ok(l) } else { Err("a number is not finite".into()) }
}
fn some<const N: usize>(j: &Json) -> Result<[f32; N], String> {
    floats(j)?.try_into().map_err(|_| format!("a list of {N} numbers was expected"))
}
fn groups<const N: usize>(j: &Json) -> Result<Vec<[f32; N]>, String> {
    let l = floats(j)?;
    let (g, rest) = l.as_chunks::<N>();
    if rest.is_empty() { Ok(g.to_vec()) } else { Err(format!("a list in groups of {N} was expected")) }
}
fn rows<'a>(j: &'a Json, key: &str) -> Result<&'a [Json], String> {
    j.given(key).map_or(Ok(&[]), Json::list)
}
/// "#rrggbb", and a "!" at the end if it gives light
fn colour(j: &Json) -> Result<u32, String> {
    let s = j.text()?;
    let (h, lit) = s.strip_suffix('!').map_or((s, 0), |h| (h, LIT));
    let h = h.strip_prefix('#').filter(|h| h.len() == 6).ok_or_else(|| format!("'{s}' is not a colour like #a03e24"))?;
    u32::from_str_radix(h, 16).map(|v| v | lit).map_err(|_| format!("'{s}' is not a colour like #a03e24"))
}
fn other_side(s: &str) -> String {
    if s.contains("Left") { s.replace("Left", "Right") } else { s.replace("left", "right") }
}

const WAYS: [Cell; 6] = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
pub fn beside(p: Cell, d: usize) -> Cell {
    std::array::from_fn(|i| p[i] + WAYS[d][i])
}

fn fract(v: f32) -> f32 {
    v - v.floor()
}
fn hash(q: V3, more: f32) -> f32 {
    let q = q.map(|v| fract((v + more) * 0.1031));
    let k = q[0] * q[2] + q[1] * q[1] + q[2] * q[0] + 31.32 * (q[0] + q[1] + q[2]);
    fract((q[0] + k + q[1] + k) * (q[2] + k))
}
fn noise(q: V3, more: f32) -> f32 {
    let q = q.map(|v| v + more);
    let i = q.map(f32::floor);
    let f: V3 = std::array::from_fn(|k| { let t = q[k] - i[k]; t * t * (3.0 - 2.0 * t) });
    (0..8).map(|k| {
        let on = [k & 1, k >> 1 & 1, k >> 2];
        let share: f32 = (0..3).map(|a| if on[a] == 1 { f[a] } else { 1.0 - f[a] }).product();
        share * hash(std::array::from_fn(|a| i[a] + on[a] as f32), 0.0)
    }).sum()
}
fn step(a: f32, b: f32, v: f32) -> f32 {
    let t = ((v - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}
pub fn linear(v: f32) -> f32 {
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}
pub fn shown(v: f32) -> u8 {
    let v = v.clamp(0.0, 1.0);
    ((if v <= 0.003_130_8 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 }) * 255.0).round() as u8
}
pub fn light_of(c: u32) -> V3 {
    [16, 8, 0].map(|s| linear((c >> s & 255) as f32 / 255.0))
}
/// Dirt, rust, difference between cubes and shade in the corners: the same as cubes.gd (seen), so that both look equal
fn old(cells: &HashMap<Cell, u32>, p: Cell, d: usize, grain: f32, wear: &HashMap<u32, V3>) -> u32 {
    let flat = cells[&p];
    if wear.is_empty() || flat & LIT > 0 {
        return flat;
    }
    let [stains, tone, iron] = wear.get(&flat).copied().unwrap_or([0.0; 3]);
    let at = p.map(|v| v as f32);
    let cube = at.map(|v| (v * grain).floor());
    let small = if grain < 1.0 { at } else { mul(at, 2.0) };
    let mut c = mul(light_of(flat), 1.0 + (hash(cube, 3.7) * 0.7 + hash(small, 9.1) * 0.3 - 0.5) * 0.62 * tone / 3.0);
    let over = |c: V3, with: u32, k: f32, much: f32| -> V3 { let w = mul(light_of(with), k); std::array::from_fn(|i| c[i] + (w[i] - c[i]) * much) };
    let stains = stains / 7.0;
    if stains > 0.0 {
        let limit = 0.86 + (0.42 - 0.86) * stains;
        let big = noise(mul(cube, 1.0 / 3.4), 11.0) * 0.84 + hash(cube, 5.3) * 0.10 + hash(small, 5.3) * 0.06;
        let more = noise(mul(cube, 1.15 / 3.4), 47.0) * 0.84 + hash(cube, 1.9) * 0.10 + hash(small, 1.9) * 0.06;
        c = over(c, 0x8C_4D26, 0.8 + 0.4 * hash(cube, 0.0), step(limit - 0.015, limit + 0.015, more + if iron > 0.0 { 0.07 } else { -0.05 }) * 0.78);
        let speck = f32::from(u8::from(hash(small, 21.0) >= 1.0 - 0.07 * stains));
        c = over(c, 0x3B_2A24, 0.8 + 0.4 * hash(cube, 2.0), speck.max(step(limit - 0.015, limit + 0.015, big)) * 0.82);
    }
    let out = beside(p, d);
    let walls = (0..6).filter(|k| k / 2 != d / 2 && cells.contains_key(&beside(out, *k))).count() as i32;
    let c = mul(c, 1.0 - 0.5 * (1.0 - (1.0 - (-0.75 * grain).exp()).powi(walls)));
    c.iter().fold(0, |k, v| k << 8 | u32::from(shown(*v)))
}

/// Cubes written as steps: box, carve, bevel, mirror
fn carved(l: &[Json], grain: f32) -> Result<HashMap<Cell, u32>, String> {
    let mut cells: HashMap<Cell, u32> = HashMap::new();
    for s in l {
        let s = s.list()?;
        let what = s.first().ok_or("an empty step")?.text()?;
        let span = || -> Result<[Cell; 2], String> {
            let (a, b): (V3, V3) = (some(s.get(1).ok_or("a corner is missing")?)?, some(s.get(2).ok_or("a corner is missing")?)?);
            let at = |v: f32| (v / grain).round() as i32;
            let out = [std::array::from_fn(|i| at(a[i].min(b[i]))), std::array::from_fn(|i| at(a[i].max(b[i])))];
            if out.iter().flatten().any(|v| v.abs() > 1000) { Err("a corner is too far: 1000 cubes at most".into()) } else { Ok(out) }
        };
        match what {
            "box" | "carve" => {
                let [a, b] = span()?;
                let c = if what == "box" { Some(colour(s.get(3).ok_or("box needs a colour")?)?) } else { None };
                for x in a[0]..b[0] {
                    for y in a[1]..b[1] {
                        for z in a[2]..b[2] {
                            match c {
                                Some(c) => { cells.insert([x, y, z], c); }
                                None => { cells.remove(&[x, y, z]); }
                            }
                        }
                    }
                }
                if cells.len() > 4_000_000 {
                    return Err("too many cubes in one part".into());
                }
            }
            "bevel" => {
                let [a, b] = span()?;
                let way = if s.get(3).is_some_and(|v| v.num().is_ok_and(|v| v < 0.0)) { 3 } else { 2 };
                let out: Vec<Cell> = cells.keys().filter(|p| (0..3).all(|i| p[i] >= a[i] && p[i] < b[i]) && !cells.contains_key(&beside(**p, way)) && [0, 1, 4, 5].iter().any(|d| !cells.contains_key(&beside(**p, *d)))).copied().collect();
                out.iter().for_each(|p| { cells.remove(p); });
            }
            "mirror" => {
                let all: Vec<_> = cells.iter().map(|(p, c)| ([-1 - p[0], p[1], p[2]], *c)).collect();
                all.into_iter().for_each(|(p, c)| { cells.entry(p).or_insert(c); });
            }
            other => return Err(format!("'{other}' is not a step: box, carve, bevel, mirror")),
        }
    }
    Ok(cells)
}

pub fn read(text: &str) -> Result<Model, String> {
    let d = parse(text)?;
    let cube = d.given("cube").map_or(Ok(1.0), Json::num)? as f32;
    let mut m = Model { name: d.given("name").map_or(Ok("piece"), Json::text)?.to_string(), bones: vec![], parts: vec![], faces: vec![], clips: vec![], follow: vec![], bend: HashMap::new() };
    let mut joints: Vec<V3> = vec![];
    let who = |m: &Model, j: Option<&Json>| -> Result<Option<usize>, String> {
        let Some(j) = j else { return Ok(None) };
        let s = j.text()?;
        if s.is_empty() {
            return Ok(None);
        }
        m.bones.iter().position(|b| b.name == s).map(Some).ok_or_else(|| format!("there is no bone '{s}' (a bone goes after its parent)"))
    };
    for b in rows(&d, "bones")? {
        for twin in [false, true] {
            if twin && b.given("twin").is_none() {
                continue;
            }
            let side = |s: &str| if twin { other_side(s) } else { s.to_string() };
            let name = side(b.need("name")?.text()?);
            if m.bones.iter().any(|q| q.name == name) {
                return Err(format!("two bones are called '{name}'"));
            }
            let up = b.given("parent").map(Json::text).transpose()?.filter(|s| !s.is_empty()).map(|s| { let s = side(s); m.bones.iter().position(|q| q.name == s).ok_or(format!("there is no bone '{s}' (a bone goes after its parent)")) }).transpose()?;
            let turn = b.given("turn").map_or(Ok(Place::NONE.turn), some)?;
            let (at, joint) = if let Some(j) = b.get("joint") {
                let mut j = mul(some(j)?, cube); // where it is in the body, in cubes
                if twin {
                    j[0] = -j[0];
                }
                (sub(j, up.map_or([0.0; 3], |u| joints[u])), j)
            } else {
                (b.given("at").map_or(Ok([0.0; 3]), some)?, [0.0; 3])
            };
            joints.push(joint);
            m.bones.push(Bone { name, parent: up, at, turn: q_unit(turn), stood: Place::NONE.turn });
        }
    }
    if let Some(Json::Map(l)) = d.get("follow") {
        for (k, v) in l {
            let [a, b] = v.list()? else { return Err("follow: {bone: [other bone, how much]}".into()) };
            let (k, a) = (who(&m, Some(&Json::Str(k.clone())))?, who(&m, Some(a))?);
            if let (Some(k), Some(a)) = (k, a) {
                m.follow.push((k, a, b.num()? as f32));
            }
        }
    }
    if let Some(Json::Map(l)) = d.get("bend") {
        for (k, v) in l {
            m.bend.insert(k.clone(), v.num()? as f32);
        }
    }
    let mut wear = HashMap::new();
    if let Some(Json::Map(l)) = d.get("wear") {
        for (k, v) in l {
            wear.insert(colour(&Json::Str(k.clone()))?, some(v)?);
        }
    }
    for p in rows(&d, "parts")? {
        let name = p.need("name")?.text()?.to_string();
        let wrong = |e: String| format!("part '{name}': {e}");
        if let Some(l) = p.get("do") {
            let grain = p.given("grain").map_or(Ok(1.0), Json::num)? as f32;
            if grain != 1.0 && grain != 0.5 {
                return Err(wrong("grain is 1 or 0.5".into()));
            }
            let flat = carved(l.list()?, grain).map_err(wrong)?;
            let s = cube * grain;
            let cells: HashMap<Cell, [u32; 6]> = flat.keys().map(|p| (*p, std::array::from_fn(|k| if flat.contains_key(&beside(*p, k)) { flat[p] } else { old(&flat, *p, k, grain, &wear) }))).collect();
            let put = [[s, 0.0, 0.0], [0.0, s, 0.0], [0.0, 0.0, s], [0.0; 3]];
            if p.given("twin").is_some() {
                let bone = p.given("bone").map(Json::text).transpose()?.map(|b| Json::Str(other_side(b)));
                let cells = cells.iter().map(|(p, c)| ([-1 - p[0], p[1], p[2]], [c[1], c[0], c[2], c[3], c[4], c[5]])).collect();
                let part = Part { name: other_side(&name), bone: who(&m, bone.as_ref()).map_err(wrong)?, cells, put, boxed: vec![] };
                m.parts.push(part);
            }
            let bone = who(&m, p.given("bone")).map_err(wrong)?;
            m.parts.push(Part { name, bone, cells, put, boxed: vec![] });
        } else if let Some(l) = p.get("boxed") {
            let mut boxed = vec![];
            for f in l.list()? {
                let (wide, high) = (f.need("wide")?.num()? as usize, f.need("high")?.num()? as usize);
                let inks: Vec<u32> = floats(f.need("inks")?)?.iter().map(|v| *v as u32).collect();
                if inks.is_empty() || inks.len() != wide.saturating_mul(high) {
                    return Err(wrong("a face has not one colour for each of its squares".into()));
                }
                boxed.push(Boxed { at: groups(f.need("at")?)?.try_into().map_err(|_| wrong("a face has four corners".into()))?, n: unit(some(f.need("n")?)?), wide, high, inks });
            }
            let bone = who(&m, p.given("bone")).map_err(wrong)?;
            m.parts.push(Part { name, bone, cells: HashMap::new(), put: [[0.0; 3]; 4], boxed });
        } else {
            let l: Vec<[f32; 9]> = groups(p.need("cells")?).map_err(wrong)?;
            let put: Vec<V3> = groups(p.need("put")?).map_err(wrong)?;
            let bone = who(&m, p.given("bone")).map_err(wrong)?;
            m.parts.push(Part { bone, cells: l.iter().map(|c| ([c[0] as i32, c[1] as i32, c[2] as i32], std::array::from_fn(|i| c[3 + i] as u32))).collect(), put: put.try_into().map_err(|_| wrong("put has twelve numbers".into()))?, name, boxed: vec![] });
        }
    }
    m.parts.retain(|p| !p.cells.is_empty() || !p.boxed.is_empty());
    for f in rows(&d, "faces")? {
        let points: Vec<V3> = groups(f.need("points")?)?;
        let mut shapes = vec![];
        if let Some(Json::Map(l)) = f.get("shapes") {
            for (k, v) in l {
                shapes.push((k.clone(), groups(v)?));
            }
        }
        let inks: Vec<u32> = floats(f.need("inks")?)?.iter().map(|v| *v as u32).collect();
        if points.len() != inks.len() * 3 || shapes.iter().any(|(_, s)| s.len() != points.len()) {
            return Err("a face has other points in one of its expressions, or not one colour for each triangle".into());
        }
        m.faces.push(Face { name: f.need("name")?.text()?.to_string(), bone: who(&m, f.given("bone"))?, points, inks, shapes });
    }
    for c in rows(&d, "clips")? {
        let mut clip = Clip { name: c.need("name")?.text()?.to_string(), turns: vec![], moves: vec![] };
        for t in rows(c, "tracks")? {
            let b = who(&m, t.given("bone"))?.ok_or("a track has no bone")?;
            let times = floats(t.need("times")?)?;
            if times.is_empty() || times[0] < 0.0 || times.windows(2).any(|w| w[0] >= w[1]) {
                return Err(format!("clip '{}': the times have to go up", clip.name));
            }
            let same = |n: usize| if n == times.len() { Ok(()) } else { Err(format!("clip '{}': as many keys as times", clip.name)) };
            if let Some(q) = t.get("turns") {
                let q: Vec<Quat> = groups(q)?;
                same(q.len())?;
                clip.turns.push((b, times, q.into_iter().map(q_unit).collect()));
            } else if let Some(q) = t.get("degrees") {
                let q: Vec<V3> = groups(q)?;
                same(q.len())?;
                clip.turns.push((b, times, q.into_iter().map(|d| q_mul(m.bones[b].turn, q_degrees(d))).collect()));
            } else {
                let q: Vec<V3> = groups(t.need("places")?)?;
                same(q.len())?;
                clip.moves.push((b, times, q));
            }
        }
        m.clips.push(clip);
    }
    if m.parts.is_empty() && m.faces.is_empty() {
        return Err("the piece has no cubes".into());
    }
    straighten(&mut m);
    Ok(m)
}

/// Roblox and others want bones that are not turned at rest. Everything stays where it is; what changes is from where each turn is counted
fn straighten(m: &mut Model) {
    let mut rest: Vec<Quat> = vec![];
    for b in &m.bones {
        let up = b.parent.map_or(Place::NONE.turn, |p| rest[p]);
        rest.push(q_unit(q_mul(up, b.turn)));
    }
    let ups: Vec<Quat> = m.bones.iter().map(|b| b.parent.map_or(Place::NONE.turn, |p| rest[p])).collect();
    for c in &mut m.clips {
        for (b, _, q) in &mut c.turns {
            q.iter_mut().for_each(|q| *q = q_unit(q_mul(q_mul(ups[*b], *q), q_back(rest[*b]))));
        }
        for (b, _, p) in &mut c.moves {
            p.iter_mut().for_each(|p| *p = q_turn(ups[*b], *p));
        }
    }
    for ((b, up), stood) in m.bones.iter_mut().zip(&ups).zip(&rest) {
        b.stood = *stood;
        b.at = q_turn(*up, b.at);
        b.turn = Place::NONE.turn;
    }
}

impl Model {
    /// The same piece without steps, twins or wear left to do: cubes with their colours. Other tools start from it
    pub fn write(&self) -> String {
        let list = |l: &[f32]| format!("[{}]", l.iter().map(|v| format!("{v:?}")).collect::<Vec<_>>().join(","));
        let bone = |b: Option<usize>| quote(b.map_or("", |b| &self.bones[b].name));
        let whole = |l: &[u32]| format!("[{}]", l.iter().map(u32::to_string).collect::<Vec<_>>().join(","));
        let bones: Vec<String> = self.bones.iter().map(|b| format!("{{\"name\":{},\"parent\":{},\"at\":{}}}", quote(&b.name), bone(b.parent), list(&b.at))).collect();
        let parts: Vec<String> = self.parts.iter().map(|p| {
            let mut l: Vec<_> = p.cells.iter().collect();
            l.sort();
            let cells: Vec<String> = l.iter().flat_map(|(c, k)| c.iter().map(i32::to_string).chain(k.iter().map(u32::to_string))).collect();
            format!("{{\"name\":{},\"bone\":{},\"put\":{},\"cells\":[{}]}}", quote(&p.name), bone(p.bone), list(p.put.as_flattened()), cells.join(","))
        }).collect();
        let faces: Vec<String> = self.faces.iter().map(|f| {
            let shapes: Vec<String> = f.shapes.iter().map(|(k, p)| format!("{}:{}", quote(k), list(p.as_flattened()))).collect();
            format!("{{\"name\":{},\"bone\":{},\"points\":{},\"inks\":{},\"shapes\":{{{}}}}}", quote(&f.name), bone(f.bone), list(f.points.as_flattened()), whole(&f.inks), shapes.join(","))
        }).collect();
        let clips: Vec<String> = self.clips.iter().map(|c| {
            let turns = c.turns.iter().map(|(b, t, q)| format!("{{\"bone\":{},\"times\":{},\"turns\":{}}}", bone(Some(*b)), list(t), list(q.as_flattened())));
            let moves = c.moves.iter().map(|(b, t, p)| format!("{{\"bone\":{},\"times\":{},\"places\":{}}}", bone(Some(*b)), list(t), list(p.as_flattened())));
            format!("{{\"name\":{},\"tracks\":[{}]}}", quote(&c.name), turns.chain(moves).collect::<Vec<_>>().join(","))
        }).collect();
        format!("{{\"name\":{},\"bones\":[{}],\"parts\":[{}],\"faces\":[{}],\"clips\":[{}]}}", quote(&self.name), bones.join(","), parts.join(","), faces.join(","), clips.join(","))
    }

    /// At rest, with some joints bent. Each turn is counted from how the bone stands
    pub fn bent(&self, turns: &[(usize, Quat)]) -> Vec<Place> {
        let mut out: Vec<Place> = vec![];
        for (i, b) in self.bones.iter().enumerate() {
            let turn = turns.iter().find(|t| t.0 == i).map_or(b.turn, |t| q_mul(q_mul(b.stood, t.1), q_back(b.stood)));
            let own = Place { turn, at: b.at };
            out.push(b.parent.map_or(own, |p| out[p].then(own)));
        }
        out
    }
    /// Where each bone is: at rest, or at a moment of a clip
    pub fn pose(&self, clip: Option<(&Clip, f32)>) -> Vec<Place> {
        let mut own: Vec<Place> = self.bones.iter().map(|b| Place { turn: b.turn, at: b.at }).collect();
        if let Some((c, t)) = clip {
            let near = |times: &[f32]| {
                let i = times.partition_point(|v| *v <= t).clamp(1, times.len().max(2) - 1);
                if times.len() < 2 { (0, 0, 0.0) } else { (i - 1, i, ((t - times[i - 1]) / (times[i] - times[i - 1])).clamp(0.0, 1.0)) }
            };
            for (b, times, q) in &c.turns {
                let (i, j, k) = near(times);
                own[*b].turn = q_mix(q[i], q[j], k);
            }
            for (b, times, p) in &c.moves {
                let (i, j, k) = near(times);
                own[*b].at = add(p[i], mul(sub(p[j], p[i]), k));
            }
        }
        let mut out: Vec<Place> = vec![];
        for (b, o) in self.bones.iter().zip(own) {
            out.push(b.parent.map_or(o, |p| out[p].then(o)));
        }
        out
    }
}
