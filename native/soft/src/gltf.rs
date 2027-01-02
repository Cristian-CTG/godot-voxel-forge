//! The .glb: writing a character, and reading the clips of another one. Here y looks back and z up; in the file y is up and z ahead.

use crate::json::{parse, quote, Json};
use crate::maths::*;
use crate::motion::{Clip, Rig, FPS};
use crate::piece::{Solid, Weights};
use crate::png;
use crate::space::*;
use std::fmt::Write;

fn out(p: V3) -> V3 {
    [p[0], p[2], -p[1]]
}
fn turn_out(q: Quat) -> Quat {
    [q[0], q[2], -q[1], q[3]]
}
fn into(p: V3) -> V3 {
    [p[0], -p[2], p[1]]
}

pub struct Picture {
    pub side: [usize; 2],
    pub rgb: Vec<u8>,
}
#[derive(Default)]
struct Store {
    bytes: Vec<u8>,
    views: Vec<String>,
    lists: Vec<String>,
}
impl Store {
    fn view(&mut self, b: &[u8], target: u32) -> usize {
        self.bytes.resize(self.bytes.len().next_multiple_of(4), 0);
        let t = if target > 0 { format!(",\"target\":{target}") } else { String::new() };
        self.views.push(format!("{{\"buffer\":0,\"byteOffset\":{},\"byteLength\":{}{t}}}", self.bytes.len(), b.len()));
        self.bytes.extend(b);
        self.views.len() - 1
    }
    fn list(&mut self, b: &[u8], code: u32, count: usize, kind: &str, more: &str, target: u32) -> usize {
        let v = self.view(b, target);
        self.lists.push(format!("{{\"bufferView\":{v},\"componentType\":{code},\"count\":{count},\"type\":\"{kind}\"{more}}}"));
        self.lists.len() - 1
    }
    fn floats<const N: usize>(&mut self, l: &[[f32; N]], target: u32, limits: bool) -> usize {
        let b: Vec<u8> = l.iter().flatten().flat_map(|v| v.to_le_bytes()).collect();
        let edge = |f: fn(f32, f32) -> f32| (0..N).map(|i| format!("{:?}", l.iter().map(|p| p[i]).reduce(f).unwrap_or(0.0))).collect::<Vec<_>>().join(",");
        let more = if limits { format!(",\"min\":[{}],\"max\":[{}]", edge(f32::min), edge(f32::max)) } else { String::new() };
        self.list(&b, 5126, l.len(), ["SCALAR", "VEC2", "VEC3", "VEC4", "MAT4"][if N == 16 { 4 } else { N - 1 }], &more, target)
    }
}
/// The frames that are needed: between them, a straight way is as good as what was there
fn needed<T: Copy>(l: &[T], mix: impl Fn(T, T, f32) -> T, off: impl Fn(T, T) -> bool) -> Vec<usize> {
    let mut keep = vec![0];
    let mut from = 0;
    while from < l.len() - 1 {
        let mut to = from + 1;
        while to + 1 < l.len() && to - from < 30 && (from + 1..=to).all(|i| !off(l[i], mix(l[from], l[to + 1], (i - from) as f32 / (to + 1 - from) as f32))) {
            to += 1;
        }
        keep.push(to);
        from = to;
    }
    keep
}
fn join(l: &[String]) -> String {
    l.join(",")
}

/// tone: the piece is a drawing, and this is left of its colour in the shade
pub fn write(name: &str, rig: &Rig, solids: &[Solid], clips: &[Clip], pictures: &[Picture], tone: Option<V3>) -> Vec<u8> {
    let mut s = Store::default();
    let images: Vec<String> = pictures.iter().map(|p| format!("{{\"bufferView\":{},\"mimeType\":\"image/png\"}}", s.view(&png::write(&p.rgb, p.side[0], p.side[1]), 0))).collect();
    let rooted = !rig.bones.is_empty();
    let (mut nodes, mut tops, mut meshes) = (vec![], vec![], vec![]);
    for (i, b) in rig.bones.iter().enumerate() {
        let kids: Vec<String> = (0..rig.bones.len()).filter(|k| rig.bones[*k].parent == Some(i)).map(|k| k.to_string()).collect();
        let kids = if kids.is_empty() { String::new() } else { format!(",\"children\":[{}]", join(&kids)) };
        let [x, y, z] = out(rig.rel(i));
        nodes.push(format!("{{\"name\":{},\"translation\":[{x:?},{y:?},{z:?}]{kids}}}", quote(&b.name)));
        if b.parent.is_none() {
            tops.push(i.to_string());
        }
    }
    for o in solids {
        let turned = |l: &[V3]| l.iter().map(|p| out(*p)).collect::<Vec<_>>();
        let mut with = format!("\"POSITION\":{},\"NORMAL\":{},\"TEXCOORD_0\":{}", s.floats(&turned(&o.at), 34962, true), s.floats(&turned(&o.n), 34962, false), s.floats(&o.uv, 34962, false));
        if o.shade.iter().any(|v| *v < 1.0) {
            let b: Vec<u8> = o.shade.iter().flat_map(|v| { let v = (v * 255.0).round() as u8; [v, v, v, 255] }).collect();
            let _ = write!(with, ",\"COLOR_0\":{}", s.list(&b, 5121, o.shade.len(), "VEC4", ",\"normalized\":true", 34962));
        }
        if rooted {
            let four = |w: &Weights, i: usize| w.get(i).copied().unwrap_or((0, 0.0));
            let b: Vec<u8> = o.w.iter().flat_map(|w| (0..4).map(|i| four(w, i).0 as u16)).flat_map(u16::to_le_bytes).collect();
            let w: Vec<[f32; 4]> = o.w.iter().map(|w| std::array::from_fn(|i| four(w, i).1)).collect();
            let _ = write!(with, ",\"JOINTS_0\":{},\"WEIGHTS_0\":{}", s.list(&b, 5123, o.w.len(), "VEC4", "", 34962), s.floats(&w, 34962, false));
        }
        let small = o.at.len() < 65535;
        let b: Vec<u8> = o.tris.iter().flatten().flat_map(|c| if small { (*c as u16).to_le_bytes().to_vec() } else { c.to_le_bytes().to_vec() }).collect();
        let ix = s.list(&b, if small { 5123 } else { 5125 }, o.tris.len() * 3, "SCALAR", "", 34963);
        let (mut targets, mut extras, mut rest) = (String::new(), vec![], String::new());
        if !o.shapes.is_empty() {
            let l: Vec<String> = o.shapes.iter().map(|(_, d)| format!("{{\"POSITION\":{}}}", s.floats(&turned(d), 34962, true))).collect();
            targets = format!(",\"targets\":[{}]", join(&l));
            rest = format!(",\"weights\":[{}]", vec!["0"; l.len()].join(","));
            extras.push(format!("\"targetNames\":[{}]", join(&o.shapes.iter().map(|k| quote(&k.0)).collect::<Vec<_>>())));
        }
        if tone.is_some() && o.name == "face" {
            extras.push("\"lit\":true".into());
        }
        if !extras.is_empty() {
            let _ = write!(rest, ",\"extras\":{{{}}}", join(&extras));
        }
        tops.push(nodes.len().to_string());
        nodes.push(format!("{{\"name\":{0},\"mesh\":{1}{2}}}", quote(&o.name), meshes.len(), if rooted { ",\"skin\":0" } else { "" }));
        meshes.push(format!("{{\"name\":{},\"primitives\":[{{\"attributes\":{{{with}}},\"indices\":{ix},\"material\":0{targets}}}]{rest}}}", quote(&o.name)));
    }
    let mut skin = String::new();
    if rooted {
        let back: Vec<[f32; 16]> = rig.bones.iter().map(|b| { let [x, y, z] = out(b.at); [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, -x, -y, -z, 1.0] }).collect();
        skin = format!(",\"skins\":[{{\"inverseBindMatrices\":{},\"joints\":[{}]}}]", s.floats(&back, 0, false), join(&(0..back.len()).map(|i| i.to_string()).collect::<Vec<_>>()));
    }
    let mut moves = vec![];
    for c in clips {
        let (mut samplers, mut channels, mut times): (Vec<String>, Vec<String>, Vec<(Vec<usize>, usize)>) = (vec![], vec![], vec![]);
        for b in 0..rig.bones.len() {
            let mut track = |s: &mut Store, keep: Vec<usize>, keys: usize, what: &str| {
                let t = times.iter().find(|t| t.0 == keep).map(|t| t.1).unwrap_or_else(|| {
                    let i = s.floats(&keep.iter().map(|k| [*k as f32 / FPS]).collect::<Vec<_>>(), 0, true);
                    times.push((keep, i));
                    i
                });
                channels.push(format!("{{\"sampler\":{},\"target\":{{\"node\":{b},\"path\":\"{what}\"}}}}", samplers.len()));
                samplers.push(format!("{{\"input\":{t},\"output\":{keys}}}"));
            };
            let mut q: Vec<Quat> = c.frames.iter().map(|f| turn_out(f[b].1)).collect();
            for i in 1..q.len() {
                if (0..4).map(|k| q[i][k] * q[i - 1][k]).sum::<f32>() < 0.0 {
                    q[i] = q[i].map(|v| -v);
                }
            }
            let keep = needed(&q, q_mix, |a, b| (0..4).map(|k| (a[k] - b[k]).powi(2)).sum::<f32>() > 2.5e-7); // a twentieth of a degree
            let mut keys: Vec<Quat> = keep.iter().map(|k| q[*k]).collect();
            // Godot and others take away the tracks that stay at rest, and the bone would keep the turn of the clip before. A tenth of a degree, that nobody sees, keeps them
            if keys.iter().all(|k| k[3].abs() > 0.999_999_9) {
                let last = keys.len() - 1;
                keys[last] = q_unit([0.0008, 0.0, 0.0, 1.0]);
            }
            let keys = s.floats(&keys, 0, false);
            track(&mut s, keep, keys, "rotation");
            let p: Vec<V3> = c.frames.iter().map(|f| out(add(rig.rel(b), f[b].0))).collect();
            if clips.iter().any(|c| c.frames.iter().any(|f| len(f[b].0) > 1e-4)) {
                let keep = needed(&p, lerp, |a, b| len(sub(a, b)) > 2e-4);
                let keys = s.floats(&keep.iter().map(|k| p[*k]).collect::<Vec<_>>(), 0, false);
                track(&mut s, keep, keys, "translation");
            }
        }
        moves.push(format!("{{\"name\":{},\"samplers\":[{}],\"channels\":[{}]}}", quote(&c.name), join(&samplers), join(&channels)));
    }
    let moves = if moves.is_empty() { String::new() } else { format!(",\"animations\":[{}]", join(&moves)) };
    let glow = if pictures.len() > 1 { ",\"emissiveTexture\":{\"index\":1},\"emissiveFactor\":[1,1,1]" } else { "" };
    let (rough, look, used) = tone.map_or((0.82, String::new(), ""), |t| (1.0, format!(",\"extensions\":{{\"KHR_materials_specular\":{{\"specularFactor\":0}}}},\"extras\":{{\"toon\":[{:?},{:?},{:?}]}}", t[0], t[1], t[2]), ",\"extensionsUsed\":[\"KHR_materials_specular\"]"));
    let filter = if tone.is_some() { "\"magFilter\":9729,\"minFilter\":9987" } else { "\"magFilter\":9728,\"minFilter\":9728" };
    s.bytes.resize(s.bytes.len().next_multiple_of(4), 0);
    let mut text = format!("{{\"asset\":{{\"version\":\"2.0\",\"generator\":\"voxel-forge soft\"}}{used},\"scene\":0,\"scenes\":[{{\"name\":{},\"nodes\":[{}]}}],\"nodes\":[{}],\"meshes\":[{}],\"materials\":[{{\"name\":{},\"pbrMetallicRoughness\":{{\"baseColorTexture\":{{\"index\":0}},\"metallicFactor\":0,\"roughnessFactor\":{rough}}}{glow}{look}}}],\"textures\":[{}],\"images\":[{}],\"samplers\":[{{{filter},\"wrapS\":33071,\"wrapT\":33071}}],\"accessors\":[{}],\"bufferViews\":[{}],\"buffers\":[{{\"byteLength\":{}}}]{skin}{moves}}}",
        quote(name), join(&tops), join(&nodes), join(&meshes), quote(name), join(&(0..images.len()).map(|i| format!("{{\"sampler\":0,\"source\":{i}}}")).collect::<Vec<_>>()), join(&images), join(&s.lists), join(&s.views), s.bytes.len());
    while !text.len().is_multiple_of(4) {
        text.push(' ');
    }
    let mut file = b"glTF".to_vec();
    for v in [2, 28 + text.len() + s.bytes.len(), text.len()] {
        file.extend((v as u32).to_le_bytes());
    }
    file.extend(b"JSON");
    file.extend(text.as_bytes());
    file.extend((s.bytes.len() as u32).to_le_bytes());
    file.extend(b"BIN\0");
    file.extend(s.bytes);
    file
}

// ------------------------------------------------------------ reading clips
#[derive(Clone, Copy)]
struct Sized {
    place: Place,
    size: f32,
}
struct Node {
    parent: Option<usize>,
    at: V3,
    turn: Quat,
    size: f32,
}
pub struct Library {
    file: Json,
    bytes: Vec<u8>,
    nodes: Vec<Node>,
    joints: Vec<usize>,
    names: Vec<String>,
    pub rest: Vec<Place>,
}
const BAD: &str = "the library is not a .glb that can be read";

impl Library {
    pub fn read(b: &[u8]) -> Result<Self, String> {
        let word = |at: usize| b.get(at..at + 4).and_then(|s| s.try_into().ok()).map(|s| u32::from_le_bytes(s) as usize).ok_or(BAD);
        if b.get(..4) != Some(b"glTF") {
            return Err(BAD.into());
        }
        let n = word(12)?;
        let text = b.get(20..n.saturating_add(20)).and_then(|t| std::str::from_utf8(t).ok()).ok_or(BAD)?;
        let file = parse(text)?;
        let bytes = b.get(28 + n..).ok_or(BAD)?.to_vec();
        let mut nodes = vec![];
        for o in file.need("nodes")?.list()? {
            if o.get("matrix").is_some() {
                return Err("the library places its bones with matrices, and only turns and moves are read".into());
            }
            let get = |k: &str, n: usize| -> Result<Option<Vec<f32>>, String> { o.get(k).map(|v| crate::piece::nums(v).and_then(|v| if v.len() == n { Ok(v) } else { Err(BAD.into()) })).transpose() };
            let (t, r, s) = (get("translation", 3)?, get("rotation", 4)?, get("scale", 3)?);
            nodes.push(Node { parent: None, at: t.map_or([0.0; 3], |t| [t[0], t[1], t[2]]), turn: r.map_or(Place::NONE.turn, |r| q_unit([r[0], r[1], r[2], r[3]])), size: s.map_or(1.0, |s| s[0]) });
        }
        for (i, o) in file.need("nodes")?.list()?.iter().enumerate() {
            for k in o.get("children").map_or(Ok(&[][..]), Json::list)? {
                let k = crate::piece::whole(k)?;
                if k <= i && (k == i || nodes.get(k).is_none_or(|k| k.parent.is_some())) {
                    return Err(BAD.into());
                }
                nodes.get_mut(k).ok_or(BAD)?.parent = Some(i);
            }
        }
        // a chain that bites its tail would never end
        for mut i in 0..nodes.len() {
            let mut left = nodes.len();
            while let Some(p) = nodes[i].parent {
                i = p;
                left = left.checked_sub(1).ok_or(BAD)?;
            }
        }
        let skin = file.get("skins").and_then(|s| s.list().ok()?.first()).ok_or("the library has no skeleton")?;
        let joints = skin.need("joints")?.list()?.iter().map(crate::piece::whole).collect::<Result<Vec<_>, _>>()?;
        if joints.iter().any(|j| *j >= nodes.len()) {
            return Err(BAD.into());
        }
        let names = joints.iter().map(|j| file.need("nodes").and_then(Json::list).ok().and_then(|n| n[*j].get("name")?.text().ok()).unwrap_or("").into()).collect();
        let mut lib = Self { file, bytes, nodes, joints, names, rest: vec![] };
        let skin = &lib.file.need("skins")?.list()?[0];
        lib.rest = match skin.get("inverseBindMatrices") {
            Some(i) => lib.floats(crate::piece::whole(i)?)?.as_chunks::<16>().0.iter().map(|m| {
                let c = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]];
                let size = len(c[0]).max(1e-9);
                let turn = q_back(of_columns(c.map(unit)));
                Place { turn: turn_in(turn), at: into(mul(q_turn(turn, [-m[12], -m[13], -m[14]]), 1.0 / size)) }
            }).collect(),
            None => lib.pose(&|n| (lib.nodes[n].at, lib.nodes[n].turn)),
        };
        if lib.rest.len() != lib.joints.len() {
            return Err(BAD.into());
        }
        Ok(lib)
    }
    pub fn find(&self, n: &str) -> Option<usize> {
        self.names.iter().position(|k| k == n)
    }
    fn floats(&self, i: usize) -> Result<Vec<f32>, String> {
        let get = |j: &Json, k: &str| j.get(k).map_or(Ok(0), crate::piece::whole);
        let a = self.file.need("accessors")?.list()?.get(i).ok_or(BAD)?;
        let v = self.file.need("bufferViews")?.list()?.get(crate::piece::whole(a.need("bufferView")?)?).ok_or(BAD)?;
        let wide = match a.need("type")?.text()? { "SCALAR" => 1, "VEC3" => 3, "VEC4" => 4, "MAT4" => 16, _ => return Err(BAD.into()) };
        let (each, top) = match get(a, "componentType")? { 5126 => (4, 0.0), 5122 => (2, 32767.0), 5120 => (1, 127.0), _ => return Err(BAD.into()) };
        let (count, from, step) = (get(a, "count")?, get(v, "byteOffset")?.saturating_add(get(a, "byteOffset")?), get(v, "byteStride")?.max(wide * each));
        if count > self.bytes.len() {
            return Err(BAD.into());
        }
        let mut out = vec![];
        for p in 0..count {
            let b = from.checked_add(p * step).and_then(|f| self.bytes.get(f..f + wide * each)).ok_or(BAD)?;
            out.extend(b.chunks_exact(each).map(|c| match *c { [a, b, c, d] => f32::from_le_bytes([a, b, c, d]), [a, b] => (f32::from(i16::from_le_bytes([a, b])) / top).max(-1.0), _ => (f32::from(c[0] as i8) / top).max(-1.0) }));
        }
        if out.iter().all(|v| v.is_finite()) { Ok(out) } else { Err(BAD.into()) }
    }
    /// Where each bone is, if its node moves and turns so
    fn pose(&self, now: &dyn Fn(usize) -> (V3, Quat)) -> Vec<Place> {
        let mut known: Vec<Option<Sized>> = vec![None; self.nodes.len()];
        fn one(l: &Library, i: usize, now: &dyn Fn(usize) -> (V3, Quat), known: &mut Vec<Option<Sized>>) -> Sized {
            if let Some(k) = known[i] {
                return k;
            }
            let (at, turn) = now(i);
            let (own, size) = (Place { turn, at }, l.nodes[i].size);
            let k = l.nodes[i].parent.map_or(Sized { place: own, size }, |p| { let p = one(l, p, now, known); Sized { place: p.place.then(Place { at: mul(at, p.size), ..own }), size: p.size * size } });
            known[i] = Some(k);
            k
        }
        self.joints.iter().map(|j| { let p = one(self, *j, now, &mut known).place; Place { turn: turn_in(p.turn), at: into(p.at) } }).collect()
    }
    /// The frames of a clip: where each bone is
    pub fn clip(&self, name: &str) -> Result<Vec<Vec<Place>>, String> {
        let all = self.file.get("animations").map_or(Ok(&[][..]), Json::list)?;
        let named = |a: &Json| a.get("name").and_then(|n| n.text().ok()).unwrap_or("").to_string();
        let a = all.iter().find(|a| named(a) == name).ok_or_else(|| format!("the library has no clip '{name}'. It has: {}", all.iter().map(named).collect::<Vec<_>>().join(", ")))?;
        let samplers = a.need("samplers")?.list()?;
        let mut tracks = vec![];
        for c in a.need("channels")?.list()? {
            let t = c.need("target")?;
            let wide = match t.need("path")?.text()? { "rotation" => 4, "translation" => 3, _ => continue };
            let Some(node) = t.get("node") else { continue };
            let s = samplers.get(crate::piece::whole(c.need("sampler")?)?).ok_or(BAD)?;
            let (times, mut keys) = (self.floats(crate::piece::whole(s.need("input")?)?)?, self.floats(crate::piece::whole(s.need("output")?)?)?);
            let how = s.get("interpolation").map_or(Ok("LINEAR"), Json::text)?;
            if how == "CUBICSPLINE" { // the middle one of each three is the value
                keys = keys.chunks(wide).skip(1).step_by(3).flatten().copied().collect();
            }
            if times.is_empty() || keys.len() < times.len() * wide {
                return Err(BAD.into());
            }
            tracks.push((crate::piece::whole(node)?, wide, times, keys, how == "STEP"));
        }
        let long = tracks.iter().map(|t| t.2[t.2.len() - 1]).fold(0.0, f32::max);
        if long > 600.0 {
            return Err(format!("clip '{name}' of the library is longer than ten minutes"));
        }
        Ok(share((long * FPS).round() as usize + 1, |i| {
            let t = i as f32 / FPS;
            let mut now: Vec<(V3, Quat)> = self.nodes.iter().map(|n| (n.at, n.turn)).collect();
            for (node, wide, times, keys, step) in &tracks {
                let Some(n) = now.get_mut(*node) else { continue };
                let a = times.partition_point(|k| *k <= t).max(1) - 1;
                let b = (a + 1).min(times.len() - 1);
                let k = if *step || a == b { 0.0 } else { ((t - times[a]) / (times[b] - times[a]).max(1e-9)).clamp(0.0, 1.0) };
                let (x, y) = (&keys[a * wide..][..*wide], &keys[b * wide..][..*wide]);
                if *wide == 4 { n.1 = q_mix(q_unit([x[0], x[1], x[2], x[3]]), q_unit([y[0], y[1], y[2], y[3]]), k) } else { n.0 = lerp([x[0], x[1], x[2]], [y[0], y[1], y[2]], k) }
            }
            self.pose(&|n| now[n])
        }))
    }
}
fn turn_in(q: Quat) -> Quat {
    [q[0], -q[2], q[1], q[3]]
}
fn of_columns(c: [V3; 3]) -> Quat {
    let t = c[0][0] + c[1][1] + c[2][2];
    let q = if t > 0.0 {
        [c[1][2] - c[2][1], c[2][0] - c[0][2], c[0][1] - c[1][0], 1.0 + t]
    } else if c[0][0] > c[1][1] && c[0][0] > c[2][2] {
        [1.0 + c[0][0] - c[1][1] - c[2][2], c[0][1] + c[1][0], c[2][0] + c[0][2], c[1][2] - c[2][1]]
    } else if c[1][1] > c[2][2] {
        [c[0][1] + c[1][0], 1.0 + c[1][1] - c[0][0] - c[2][2], c[1][2] + c[2][1], c[2][0] - c[0][2]]
    } else {
        [c[2][0] + c[0][2], c[1][2] + c[2][1], 1.0 + c[2][2] - c[0][0] - c[1][1], c[0][1] - c[1][0]]
    };
    q_unit(q)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn columns_and_back() {
        for d in [[10.0, 20.0, 30.0], [170.0, 5.0, 0.0], [0.0, 175.0, 20.0], [5.0, 0.0, 179.0]] {
            let q = euler(d);
            let p = of_columns([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]].map(|a| q_turn(q, a)));
            assert!((0..4).map(|i| p[i] * q[i]).sum::<f32>().abs() > 0.99999);
        }
    }
    #[test]
    fn few_keys_say_the_same() {
        let l: Vec<V3> = (0..100).map(|i| [if i < 50 { i as f32 } else { 49.0 }, 0.0, 0.0]).collect();
        assert_eq!(needed(&l, lerp, |a, b| len(sub(a, b)) > 1e-3), [0, 30, 49, 79, 99]);
    }
    #[test]
    fn rubbish_is_not_a_library() {
        for b in [&b""[..], b"glTF", b"glTF\0\0\0\0\0\0\0\0\xff\xff\xff\xffJSON", b"glTF\x02\0\0\0\x20\0\0\0\x02\0\0\0JSON{}"] {
            assert!(Library::read(b).is_err());
        }
    }
}
