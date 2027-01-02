//! Reads a .glb made by anyone. Nothing in the file is believed: every place, count and number is looked at before it is used.

use crate::ink::{self, Picture};
use crate::json::{parse, Json};
use crate::maths::{q_unit, Quat, V3};
use std::borrow::Cow;
use std::cell::Cell;

const ROOM: usize = 1 << 29; // bytes that all the numbers may take once read: a small file can ask for the same list a million times
const TEXT: usize = 64 << 20; // of JSON: each of its values takes 32 bytes
pub const MANY: usize = 16_000_000; // triangles, or corners, of what is seen

pub struct Node {
    pub name: String,
    pub parent: Option<usize>,
    pub at: V3,
    pub turn: Quat,
    pub size: V3,
    pub fixed: Option<[V3; 4]>, // it came as a matrix
    pub mesh: Option<usize>,
    pub skin: Option<usize>,
    pub shapes: Vec<f32>, // how much of each shape key
    pub seen: bool,       // it hangs from the scene
}
pub struct Skin {
    pub joints: Vec<usize>,
    pub back: Vec<[V3; 4]>,
}
pub struct Prim {
    pub at: Vec<V3>,
    pub n: Vec<V3>, // empty: it has none
    pub uv: Vec<[f32; 2]>,
    pub glow_uv: Vec<[f32; 2]>, // empty: the same
    pub colour: Vec<[f32; 4]>,
    pub who: Vec<[u16; 4]>,
    pub much: Vec<[f32; 4]>, // `who` and `much` have one, two... groups of four for each corner
    pub shapes: Vec<(Vec<V3>, Vec<V3>)>,
    pub tris: Vec<[u32; 3]>,
    pub look: usize,
}
pub struct Mesh {
    pub name: String,
    pub prims: Vec<Prim>,
    pub shapes: Vec<f32>,
    pub names: Vec<String>, // of its shape keys
    pub lit: bool,          // a drawing whose shade is painted
}
#[derive(Clone, Copy, PartialEq)]
pub enum Clear {
    No,
    Cut(f32),
    Mix,
}
#[derive(Clone)]
pub struct Look {
    pub base: [f32; 4],
    pub paint: Option<Paper>,
    pub glow: V3,
    pub shine: Option<Paper>,
    pub clear: Clear,
    pub double: bool,
    pub flat: bool,          // without light: KHR_materials_unlit
    pub toon: Option<V3>, // what is left of the colour in the shade
}
/// A picture and how it is put
#[derive(Clone, Copy)]
pub struct Paper {
    pub picture: usize,
    pub wrap: [u8; 2], // 0 again, 1 mirrored, 2 its edge
    pub sharp: bool,
    pub mips: bool,
    pub set: usize,
    pub put: [f32; 5], // move, scale and turn: KHR_texture_transform
}
pub enum Path {
    At,
    Turn,
    Size,
    Shapes,
}
#[derive(Clone, Copy, PartialEq)]
pub enum Way {
    Step,
    Line,
    Curve,
}
pub struct Track {
    pub node: usize,
    pub path: Path,
    pub times: Vec<f32>,
    pub keys: Vec<f32>,
    pub wide: usize,
    pub way: Way,
}
pub struct Clip {
    pub name: String,
    pub tracks: Vec<Track>,
    pub long: f32,
}
pub struct File {
    pub nodes: Vec<Node>,
    pub order: Vec<usize>, // parents first
    pub meshes: Vec<Mesh>,
    pub skins: Vec<Skin>,
    pub looks: Vec<Look>, // the last one is of what has none
    pub pictures: Vec<Picture>,
    pub clips: Vec<Clip>,
    pub notes: Vec<String>,
    pub lost: Vec<String>, // pictures that could not be read: what is seen is not how it is
}

/// What other programs squeeze, with the name that its people know
fn called(e: &str) -> Option<&'static str> {
    Some(match e {
        "KHR_draco_mesh_compression" => "Draco (KHR_draco_mesh_compression)",
        "EXT_meshopt_compression" => "meshopt (EXT_meshopt_compression)",
        "KHR_meshopt_compression" => "meshopt (KHR_meshopt_compression)",
        "KHR_texture_basisu" => "KTX2 (KHR_texture_basisu)",
        "EXT_texture_webp" => "WebP (EXT_texture_webp)",
        "EXT_texture_avif" => "AVIF (EXT_texture_avif)",
        "EXT_mesh_gpu_instancing" => "instances (EXT_mesh_gpu_instancing)",
        _ => return None,
    })
}
fn squeezed(what: &str) -> String {
    format!("it is compressed with {what}, which is not read here. Export it again without that compression")
}
/// A place in a list, or how many of something
fn whole(j: &Json) -> Result<usize, String> {
    let v = j.num()?;
    if v >= 0.0 && v < 9e15 && v.fract() == 0.0 { Ok(v as usize) } else { Err(format!("{v} is not a whole number")) }
}
fn place(o: &Json, k: &str) -> Result<Option<usize>, String> {
    o.get(k).map(whole).transpose().map_err(|e| format!("{k}: {e}"))
}
fn nums<const N: usize>(o: &Json, k: &str) -> Result<Option<[f32; N]>, String> {
    let Some(l) = o.get(k) else { return Ok(None) };
    let v = l.list()?.iter().map(|v| v.num().map(|v| v as f32)).collect::<Result<Vec<_>, _>>()?;
    let v: [f32; N] = v.try_into().map_err(|_| format!("{k} needs {N} numbers"))?;
    if v.iter().all(|v| v.is_finite()) { Ok(Some(v)) } else { Err(format!("{k} has a number without end")) }
}
fn num(o: &Json, k: &str, usual: f32) -> Result<f32, String> {
    let v = o.get(k).map_or(Ok(f64::from(usual)), Json::num)? as f32;
    if v.is_finite() { Ok(v) } else { Err(format!("{k} has no end")) }
}
fn list<'a>(j: &'a Json, k: &str) -> Result<&'a [Json], String> {
    j.get(k).map_or(Ok(&[][..]), Json::list).map_err(|e| format!("{k}: {e}"))
}
fn more<'a>(o: &'a Json, e: &str) -> Option<&'a Json> {
    o.get("extensions")?.get(e)
}
fn name(o: &Json) -> Option<String> {
    o.get("name").and_then(|n| n.text().ok()).filter(|n| !n.is_empty()).map(String::from)
}
fn yes(o: &Json, k: &str) -> bool {
    matches!(o.get(k), Some(Json::Bool(true)))
}
/// data:...;base64,
fn inline(uri: &str) -> Option<Vec<u8>> {
    let (head, text) = uri.strip_prefix("data:")?.split_once(',')?;
    if !head.ends_with(";base64") {
        return None;
    }
    let (mut out, mut held, mut many) = (Vec::with_capacity(text.len() / 4 * 3), 0u32, 0);
    for c in text.bytes().filter(|c| *c != b'=') {
        let v = match c { b'A'..=b'Z' => c - b'A', b'a'..=b'z' => c - b'a' + 26, b'0'..=b'9' => c - b'0' + 52, b'+' | b'-' => 62, b'/' | b'_' => 63, _ => return None };
        held = held << 6 | u32::from(v);
        many += 6;
        if many >= 8 {
            many -= 8;
            out.push((held >> many) as u8);
        }
    }
    Some(out)
}

/// A file next to the .glb, as many packs leave their drawings. Never one of another folder: who made the .glb may not choose what is read
fn beside(folder: &std::path::Path, uri: &str) -> Option<Vec<u8>> {
    let mut b = vec![];
    let mut l = uri.bytes();
    while let Some(c) = l.next() { // %20
        b.push(if c == b'%' { u8::from_str_radix(std::str::from_utf8(&[l.next()?, l.next()?]).ok()?, 16).ok()? } else { c });
    }
    let at = folder.join(String::from_utf8(b).ok()?).canonicalize().ok()?;
    let fine = at.starts_with(folder.canonicalize().ok()?) && std::fs::metadata(&at).is_ok_and(|m| m.is_file() && m.len() < 1 << 28);
    if fine { std::fs::read(at).ok() } else { None }
}

/// A list of numbers as the file has it, without gaps
struct Raw {
    code: usize,
    wide: usize,
    norm: bool,
    data: Vec<u8>,
}
struct Store<'a> {
    bins: Vec<Option<Cow<'a, [u8]>>>,
    views: &'a [Json],
    lists: &'a [Json],
    left: Cell<usize>,
}
impl Store<'_> {
    fn spend(&self, much: Option<usize>) -> Result<(), String> {
        let left = much.and_then(|m| self.left.get().checked_sub(m)).ok_or("it asks for more than 512 MB of numbers: too much for here. Split it")?;
        self.left.set(left);
        Ok(())
    }
    fn view(&self, i: usize) -> Result<(&[u8], &Json), String> {
        let v = self.views.get(i).ok_or_else(|| format!("there is no bufferView {i}"))?;
        let bin = self.bins.get(whole(v.need("buffer")?)?).ok_or_else(|| format!("bufferView {i}: its buffer does not exist"))?;
        let Some(bin) = bin else {
            return Err(["EXT_meshopt_compression", "KHR_meshopt_compression"].into_iter().find(|e| more(v, e).is_some()).and_then(called).map_or("its numbers are in another file that is not in its folder, or there are none: export it with everything inside".into(), squeezed));
        };
        let (from, long) = (place(v, "byteOffset")?.unwrap_or(0), whole(v.need("byteLength")?)?);
        let b = from.checked_add(long).and_then(|to| bin.get(from..to)).ok_or_else(|| format!("bufferView {i} goes past the end of the file"))?;
        Ok((b, v))
    }
    /// `count` things of `each` bytes, one after another
    fn cut(&self, view: usize, from: usize, count: usize, each: usize) -> Result<Vec<u8>, String> {
        let (b, v) = self.view(view)?;
        let step = place(v, "byteStride")?.filter(|s| *s > 0).unwrap_or(each);
        if step < each {
            return Err(format!("bufferView {view}: its byteStride is smaller than what it has"));
        }
        if count == 0 {
            return Ok(vec![]);
        }
        let end = (count - 1).checked_mul(step).and_then(|n| n.checked_add(each)).and_then(|n| n.checked_add(from));
        let b = end.and_then(|end| b.get(from..end)).ok_or_else(|| format!("bufferView {view} is shorter than what is asked of it"))?;
        Ok(if step == each { b.to_vec() } else { b.chunks(step).flat_map(|c| &c[..each]).copied().collect() })
    }
    fn raw(&self, i: usize) -> Result<Raw, String> {
        let a = self.lists.get(i).ok_or_else(|| format!("there is no accessor {i}"))?;
        let size = |code: usize| match code { 5120 | 5121 => Ok(1), 5122 | 5123 => Ok(2), 5125 | 5126 => Ok(4), c => Err(format!("accessor {i}: {c} is not a componentType")) };
        let code = whole(a.need("componentType")?)?;
        let wide = match a.need("type")?.text()? { "SCALAR" => 1, "VEC2" => 2, "VEC3" => 3, "VEC4" => 4, "MAT4" => 16, t => return Err(format!("accessor {i}: a {t} is not expected here")) };
        let each = wide * size(code)?;
        let count = whole(a.need("count")?)?;
        self.spend(count.checked_mul(wide * 4))?;
        let mut data = match place(a, "bufferView")? {
            Some(v) => self.cut(v, place(a, "byteOffset")?.unwrap_or(0), count, each)?,
            None => vec![0; count * each],
        };
        if let Some(s) = a.get("sparse") { // only what changes is written
            let (many, at, new) = (whole(s.need("count")?)?, s.need("indices")?, s.need("values")?);
            if many > count {
                return Err(format!("accessor {i}: it changes more than it has"));
            }
            let code = whole(at.need("componentType")?)?;
            let small = size(code)?;
            let at = self.cut(whole(at.need("bufferView")?)?, place(at, "byteOffset")?.unwrap_or(0), many, small)?;
            let new = self.cut(whole(new.need("bufferView")?)?, place(new, "byteOffset")?.unwrap_or(0), many, each)?;
            for (k, v) in at.chunks_exact(small).zip(new.chunks_exact(each)) {
                let k = integer(k) as usize;
                data.get_mut(k.saturating_mul(each)..k.saturating_add(1).saturating_mul(each)).ok_or_else(|| format!("accessor {i}: it changes a place that it does not have"))?.copy_from_slice(v);
            }
        }
        Ok(Raw { code, wide, norm: yes(a, "normalized"), data })
    }
    /// strict: a number that is not one is an error. If not, it is nothing: many programs write a few in what is not seen
    fn floats(&self, i: usize, strict: bool) -> Result<(Vec<f32>, usize), String> {
        let r = self.raw(i)?;
        let k = |top: f32| if r.norm { 1.0 / top } else { 1.0 };
        let mut out: Vec<f32> = match r.code {
            5126 => r.data.as_chunks::<4>().0.iter().map(|b| f32::from_le_bytes(*b)).collect(),
            5125 => r.data.as_chunks::<4>().0.iter().map(|b| u32::from_le_bytes(*b) as f32 * k(u32::MAX as f32)).collect(),
            5123 => r.data.as_chunks::<2>().0.iter().map(|b| f32::from(u16::from_le_bytes(*b)) * k(65535.0)).collect(),
            5122 => r.data.as_chunks::<2>().0.iter().map(|b| (f32::from(i16::from_le_bytes(*b)) * k(32767.0)).max(if r.norm { -1.0 } else { f32::MIN })).collect(),
            5121 => r.data.iter().map(|b| f32::from(*b) * k(255.0)).collect(),
            _ => r.data.iter().map(|b| (f32::from(*b as i8) * k(127.0)).max(if r.norm { -1.0 } else { f32::MIN })).collect(),
        };
        for v in out.iter_mut().filter(|v| !v.is_finite()) {
            if strict {
                return Err(format!("accessor {i} has something that is not a number"));
            }
            *v = 0.0;
        }
        Ok((out, r.wide))
    }
    fn rows<const N: usize>(&self, i: usize, strict: bool) -> Result<Vec<[f32; N]>, String> {
        let (v, wide) = self.floats(i, strict)?;
        if wide != N {
            return Err(format!("accessor {i} should have {N} numbers in each place, and has {wide}"));
        }
        Ok(v.as_chunks::<N>().0.to_vec())
    }
    fn integers(&self, i: usize) -> Result<(Vec<u32>, usize), String> {
        let r = self.raw(i)?;
        match r.code {
            5121 | 5123 | 5125 => Ok((r.data.chunks_exact(if r.code == 5125 { 4 } else if r.code == 5123 { 2 } else { 1 }).map(integer).collect(), r.wide)),
            _ => Err(format!("accessor {i} should have whole numbers without sign")),
        }
    }
}
fn integer(b: &[u8]) -> u32 {
    b.iter().rev().fold(0, |v, b| v << 8 | u32::from(*b))
}

/// The pieces of a .glb: its text, and its numbers. A .gltf is all text: its numbers are in it or beside it
fn open(b: &[u8]) -> Result<(&str, Option<&[u8]>), String> {
    let word = |at: usize| b.get(at..at + 4).map(|s| integer(s) as usize);
    if b.trim_ascii_start().starts_with(b"{") {
        if b.len() > TEXT {
            return Err("its JSON has more than 64 MB: too much for here".into());
        }
        return Ok((std::str::from_utf8(b).map_err(|_| "the file is broken: its JSON is not text")?, None));
    }
    if b.get(..4) != Some(b"glTF") {
        return Err("it is not a .glb: it does not begin as one".into());
    }
    let (Some(version), Some(long)) = (word(4), word(8)) else { return Err("the file is cut: it ends in its header".into()) };
    if version != 2 {
        return Err(format!("it is a glTF {version}, and only glTF 2 is read"));
    }
    if long > b.len() {
        return Err(format!("the file is cut: it should have {long} bytes and has {}", b.len()));
    }
    let (mut at, mut text, mut bin) = (12, None, None);
    while at + 8 <= long {
        let (Some(n), Some(kind)) = (word(at), b.get(at + 4..at + 8)) else { break };
        let data = (at + 8).checked_add(n).filter(|end| *end <= long).and_then(|end| b.get(at + 8..end)).ok_or("the file is broken: one of its pieces goes past the end")?;
        match kind {
            b"JSON" if text.is_none() => text = Some(data),
            b"BIN\0" if bin.is_none() => bin = Some(data),
            _ => {}
        }
        at += 8 + n.next_multiple_of(4);
    }
    let text = text.ok_or("the file is broken: it has no JSON")?;
    if text.len() > TEXT {
        return Err("its JSON has more than 64 MB: too much for here".into());
    }
    let text = std::str::from_utf8(text).map_err(|_| "the file is broken: its JSON is not text")?;
    Ok((text.trim_end_matches(['\0', ' ']).trim_start_matches('\u{feff}'), bin))
}

fn nodes(j: &Json, meshes: usize, skins: usize) -> Result<(Vec<Node>, Vec<usize>), String> {
    let all = list(j, "nodes")?;
    let mut out = vec![];
    for (i, o) in all.iter().enumerate() {
        let wrong = |e: String| format!("node {i}: {e}");
        let inside = |k: &str, many: usize| place(o, k).map_err(wrong).and_then(|v| if v.is_none_or(|v| v < many) { Ok(v) } else { Err(wrong(format!("its {k} does not exist"))) });
        let m = nums::<16>(o, "matrix").map_err(wrong)?;
        out.push(Node {
            name: name(o).unwrap_or_default(), parent: None, seen: false,
            at: nums(o, "translation").map_err(wrong)?.unwrap_or([0.0; 3]), turn: q_unit(nums(o, "rotation").map_err(wrong)?.filter(|q: &Quat| q.iter().any(|v| *v != 0.0)).unwrap_or([0.0, 0.0, 0.0, 1.0])), size: nums(o, "scale").map_err(wrong)?.unwrap_or([1.0; 3]),
            fixed: m.map(|m| std::array::from_fn(|c| std::array::from_fn(|r| m[c * 4 + r]))),
            mesh: inside("mesh", meshes)?, skin: inside("skin", skins)?,
            shapes: list(o, "weights")?.iter().map(|v| v.num().map(|v| v as f32)).collect::<Result<_, _>>()?,
        });
    }
    let mut kids: Vec<Vec<usize>> = vec![];
    for (i, o) in all.iter().enumerate() {
        let mine = list(o, "children")?.iter().map(whole).collect::<Result<Vec<_>, _>>()?;
        for k in &mine {
            let kid = out.get_mut(*k).ok_or_else(|| format!("node {i}: one of its children does not exist"))?;
            if kid.parent.replace(i).is_some() {
                return Err(format!("node {k} hangs from two places"));
            }
        }
        kids.push(mine);
    }
    let mut order: Vec<usize> = (0..out.len()).filter(|i| out[*i].parent.is_none()).collect();
    let mut next = 0;
    while let Some(i) = order.get(next).copied() {
        order.extend(&kids[i]);
        next += 1;
    }
    if order.len() < out.len() {
        return Err("some of its nodes hang from themselves, in a circle".into());
    }
    let scenes = list(j, "scenes")?;
    match scenes.get(place(j, "scene")?.unwrap_or(0)) {
        Some(s) => for i in list(s, "nodes")? {
            out.get_mut(whole(i)?).ok_or("the scene asks for a node that does not exist")?.seen = true;
        },
        None => for i in &order { // without scenes, everything
            out[*i].seen = true;
        },
    }
    for i in &order {
        out[*i].seen |= out[*i].parent.is_some_and(|p| out[p].seen);
    }
    Ok((out, order))
}

fn mesh(s: &Store, o: &Json, i: usize, looks: &[Look], notes: &mut Vec<String>, spare: &mut usize) -> Result<Mesh, String> {
    let mut prims = vec![];
    for p in o.need("primitives")?.list()? {
        let mode = place(p, "mode")?.unwrap_or(4);
        if mode < 4 {
            *spare += 1;
            continue;
        }
        let a = p.need("attributes")?;
        let draco = more(p, "KHR_draco_mesh_compression").is_some();
        let real = |i: usize| s.lists.get(i).is_some_and(|a| a.get("bufferView").is_some());
        let Some(at) = place(a, "POSITION")? else { continue };
        if draco && !real(at) {
            return Err(called("KHR_draco_mesh_compression").map(squeezed).unwrap_or_default());
        }
        let at: Vec<V3> = s.rows(at, true)?;
        let same = |n: usize, k: &str| if n == at.len() { Ok(()) } else { Err(format!("{k} has {n} places, and there are {} corners", at.len())) };
        let n: Vec<V3> = place(a, "NORMAL")?.map_or(Ok(vec![]), |i| s.rows(i, false).and_then(|l| same(l.len(), "NORMAL").map(|()| l)))?;
        let look = match place(p, "material")? { Some(m) if m + 1 < looks.len() => m, Some(_) => return Err("its material does not exist".into()), None => looks.len() - 1 };
        let uv = |p: Option<Paper>| -> Result<Vec<[f32; 2]>, String> {
            let Some(p) = p else { return Ok(vec![]) };
            let Some(i) = place(a, &format!("TEXCOORD_{}", p.set))? else { return Ok(vec![]) };
            let l: Vec<[f32; 2]> = s.rows(i, false)?;
            same(l.len(), "TEXCOORD")?;
            let [x, y, w, h, turn] = p.put;
            let (sin, cos) = turn.sin_cos();
            Ok(if p.put == [0.0, 0.0, 1.0, 1.0, 0.0] { l } else { l.into_iter().map(|[u, v]| [u * w * cos + v * h * sin + x, v * h * cos - u * w * sin + y]).collect() })
        };
        let k = &looks[look];
        let alike = |a: Paper, b: Paper| a.set == b.set && a.put == b.put;
        let split = matches!((k.paint, k.shine), (Some(a), Some(b)) if !alike(a, b));
        let colour = match place(a, "COLOR_0")? {
            Some(i) => {
                let (v, wide) = s.floats(i, false)?;
                if !(3..=4).contains(&wide) {
                    return Err("COLOR_0 needs 3 or 4 numbers".into());
                }
                v.chunks_exact(wide).map(|c| [c[0], c[1], c[2], c.get(3).copied().unwrap_or(1.0)].map(|v| v.clamp(0.0, 16.0))).collect()
            }
            None => vec![],
        };
        if !colour.is_empty() {
            same(colour.len(), "COLOR_0")?;
        }
        let (mut who, mut much) = (vec![], vec![]);
        let mut sets = vec![];
        while let (Some(j), Some(w)) = (place(a, &format!("JOINTS_{}", sets.len()))?, place(a, &format!("WEIGHTS_{}", sets.len()))?) {
            let ((j, a), w) = (s.integers(j)?, s.rows::<4>(w, false)?);
            if a != 4 {
                return Err("JOINTS needs 4 numbers".into());
            }
            same(j.len() / 4, "JOINTS")?;
            same(w.len(), "WEIGHTS")?;
            sets.push((j, w));
            if sets.len() == 4 {
                break;
            }
        }
        if !sets.is_empty() {
            for c in 0..at.len() {
                let all: f32 = sets.iter().flat_map(|(_, w)| w[c]).map(|w| w.max(0.0)).sum();
                for (j, w) in &sets {
                    who.push(std::array::from_fn(|k| if w[c][k] > 0.0 { j[c * 4 + k].min(65535) as u16 } else { 0 }));
                    much.push(w[c].map(|w| if all > 0.0 { w.max(0.0) / all } else { 0.0 }));
                }
            }
        }
        let mut shapes = vec![];
        for t in list(p, "targets")? {
            let get = |k: &str| -> Result<Vec<V3>, String> { place(t, k)?.map_or(Ok(vec![]), |i| s.rows(i, false).and_then(|l| same(l.len(), "a shape key").map(|()| l))) };
            shapes.push((get("POSITION")?, get("NORMAL")?));
        }
        let ix: Vec<u32> = match place(p, "indices")? {
            Some(i) => s.integers(i)?.0,
            None => (0..at.len() as u32).collect(),
        };
        if let Some(bad) = ix.iter().find(|v| **v as usize >= at.len()) {
            return Err(format!("a triangle asks for corner {bad}, and there are {}", at.len()));
        }
        let tris: Vec<[u32; 3]> = match mode {
            4 => ix.as_chunks::<3>().0.to_vec(),
            5 => ix.windows(3).enumerate().map(|(i, t)| if i % 2 == 0 { [t[0], t[1], t[2]] } else { [t[1], t[0], t[2]] }).collect(),
            6 => ix.get(1..).unwrap_or_default().windows(2).map(|t| [ix[0], t[0], t[1]]).collect(),
            m => return Err(format!("{m} is not a mode of drawing")),
        };
        if mode == 4 && ix.len() % 3 > 0 {
            notes.push(format!("mesh {i} has {} corners left over, that do not make a triangle", ix.len() % 3));
        }
        prims.push(Prim { uv: uv(k.paint.or(k.shine))?, glow_uv: if split { uv(k.shine)? } else { vec![] }, at, n, colour, who, much, shapes, tris, look });
    }
    let extras = o.get("extras");
    let names = extras.and_then(|e| e.get("targetNames")).and_then(|l| l.list().ok()).map_or(vec![], |l| l.iter().filter_map(|n| n.text().ok().map(String::from)).collect());
    Ok(Mesh { name: name(o).unwrap_or_default(), prims, names, shapes: list(o, "weights")?.iter().map(|v| v.num().map(|v| v as f32)).collect::<Result<_, _>>()?, lit: extras.is_some_and(|e| yes(e, "lit")) })
}

/// The material, and which pictures it needs
fn look(o: &Json, textures: &[Result<Paper, String>], lost: &mut Vec<String>) -> Result<Look, String> {
    let none = Json::Null;
    let pbr = o.get("pbrMetallicRoughness").unwrap_or(&none);
    let old = more(o, "KHR_materials_pbrSpecularGlossiness"); // from before glTF settled on metal and roughness
    let mut paper = |t: Option<&Json>| -> Result<Option<Paper>, String> {
        let Some(t) = t else { return Ok(None) };
        let mut p = match textures.get(whole(t.need("index")?)?) {
            Some(Ok(p)) => *p,
            Some(Err(e)) => {
                if !lost.contains(e) {
                    lost.push(e.clone());
                }
                return Ok(None);
            }
            None => return Err("its texture does not exist".into()),
        };
        p.set = place(t, "texCoord")?.unwrap_or(0);
        if let Some(m) = more(t, "KHR_texture_transform") {
            let ([x, y], [w, h]) = (nums(m, "offset")?.unwrap_or([0.0; 2]), nums(m, "scale")?.unwrap_or([1.0; 2]));
            p.put = [x, y, w, h, num(m, "rotation", 0.0)?];
            p.set = place(m, "texCoord")?.unwrap_or(p.set);
        }
        Ok(Some(p))
    };
    let paint = paper(old.and_then(|o| o.get("diffuseTexture")).or_else(|| pbr.get("baseColorTexture")))?;
    let shine = paper(o.get("emissiveTexture"))?;
    let strong = more(o, "KHR_materials_emissive_strength").map_or(Ok(1.0), |e| num(e, "emissiveStrength", 1.0))?;
    let toon = o.get("extras").and_then(|e| nums::<3>(e, "toon").ok().flatten());
    let base = match old { Some(o) => nums(o, "diffuseFactor")?, None => nums(pbr, "baseColorFactor")? };
    Ok(Look {
        base: base.unwrap_or([1.0; 4]), paint, glow: nums(o, "emissiveFactor")?.unwrap_or([0.0; 3]).map(|v: f32| v * strong), shine,
        clear: match o.get("alphaMode").map_or(Ok("OPAQUE"), Json::text)? { "MASK" => Clear::Cut(num(o, "alphaCutoff", 0.5)?), "BLEND" => Clear::Mix, _ => Clear::No },
        double: yes(o, "doubleSided"), flat: more(o, "KHR_materials_unlit").is_some(), toon,
    })
}

fn clip(s: &Store, o: &Json, i: usize, nodes: &[Node]) -> Result<Clip, String> {
    let (samplers, mut tracks) = (list(o, "samplers")?, vec![]);
    for c in list(o, "channels")? {
        let t = c.need("target")?;
        let (path, mut wide) = match t.need("path")?.text()? { "translation" => (Path::At, 3), "rotation" => (Path::Turn, 4), "scale" => (Path::Size, 3), "weights" => (Path::Shapes, 0), _ => continue }; // what others animate is not seen here
        let Some(node) = place(t, "node")? else { continue };
        if node >= nodes.len() {
            return Err("it moves a node that does not exist".into());
        }
        let k = samplers.get(whole(c.need("sampler")?)?).ok_or("one of its samplers does not exist")?;
        let times = s.rows::<1>(whole(k.need("input")?)?, true)?.concat();
        let (keys, each) = s.floats(whole(k.need("output")?)?, true)?;
        let way = match k.get("interpolation").map_or(Ok("LINEAR"), Json::text)? { "STEP" => Way::Step, "CUBICSPLINE" => Way::Curve, _ => Way::Line };
        let three = if way == Way::Curve { 3 } else { 1 };
        if times.is_empty() {
            continue;
        }
        if wide == 0 {
            wide = keys.len() / times.len() / three;
        } else if each != wide {
            return Err("its keys do not have the numbers that they should".into());
        }
        if Some(keys.len()) != times.len().checked_mul(wide * three) {
            return Err(format!("it has {} moments and {} keys", times.len(), keys.len() / (wide * three).max(1)));
        }
        if times[0] < 0.0 || times.windows(2).any(|t| t[1] < t[0]) {
            return Err("its moments are not in order".into());
        }
        tracks.push(Track { node, path, times, keys, wide, way });
    }
    let long = tracks.iter().filter_map(|t| t.times.last()).fold(0.0f32, |a, b| a.max(*b));
    Ok(Clip { name: name(o).unwrap_or_else(|| format!("clip {}", i + 1)), tracks, long })
}

/// folder: where the file is
pub fn read(b: &[u8], folder: &std::path::Path) -> Result<File, String> {
    let (text, bin) = open(b)?;
    let j = parse(text)?;
    let mut notes = vec![];
    const FINE: [&str; 9] = ["KHR_mesh_quantization", "KHR_texture_transform", "KHR_lights_punctual", "KHR_xmp_json_ld", "KHR_node_visibility", "KHR_animation_pointer", "KHR_texture_basisu", "EXT_texture_webp", "EXT_texture_avif"];
    for e in list(&j, "extensionsRequired")? {
        let e = e.text()?;
        if e.contains("meshopt") || e.contains("draco") || !FINE.contains(&e) && !e.starts_with("KHR_materials_") {
            return Err(called(e).filter(|_| !e.contains("instancing")).map_or(format!("it cannot be read without {e}, which is not known here"), squeezed));
        }
    }
    for e in list(&j, "extensionsUsed")?.iter().filter_map(|e| e.text().ok()).filter(|e| *e == "EXT_mesh_gpu_instancing") {
        notes.push(format!("{}: only the first one of each is seen", called(e).unwrap_or(e)));
    }
    let bins = list(&j, "buffers")?.iter().enumerate().map(|(i, o)| Ok(match o.get("uri").map(Json::text).transpose()? {
        Some(u) => inline(u).or_else(|| beside(folder, u)).map(Cow::Owned),
        None if i == 0 && !["EXT_meshopt_compression", "KHR_meshopt_compression"].iter().any(|e| more(o, e).is_some()) => bin.map(Cow::Borrowed),
        None => None,
    })).collect::<Result<Vec<_>, String>>()?;
    let s = Store { bins, views: list(&j, "bufferViews")?, lists: list(&j, "accessors")?, left: Cell::new(ROOM) };
    let (images, samplers) = (list(&j, "images")?, list(&j, "samplers")?);
    let textures = list(&j, "textures")?.iter().map(|o| -> Result<Result<Paper, String>, String> {
        let other = ["KHR_texture_basisu", "EXT_texture_webp", "EXT_texture_avif"].into_iter().find(|e| more(o, e).is_some()).and_then(called);
        let Some(picture) = place(o, "source")? else {
            return Ok(Err(other.map_or("a texture has no picture".into(), |e| format!("its pictures are {e}, which is not read here"))));
        };
        if picture >= images.len() {
            return Err("a texture asks for a picture that does not exist".into());
        }
        let none = Json::Null;
        let k = match place(o, "sampler")? { Some(i) => samplers.get(i).ok_or("a texture asks for a sampler that does not exist")?, None => &none };
        let wrap = |w: &str| Ok::<_, String>(match place(k, w)?.unwrap_or(10497) { 33071 => 2, 33648 => 1, _ => 0 });
        let (big, small) = (place(k, "magFilter")?.unwrap_or(9729), place(k, "minFilter")?.unwrap_or(9987));
        Ok(Ok(Paper { picture, wrap: [wrap("wrapS")?, wrap("wrapT")?], sharp: big == 9728, mips: small > 9729, set: 0, put: [0.0, 0.0, 1.0, 1.0, 0.0] }))
    }).collect::<Result<Vec<_>, String>>()?;
    let mut lost = vec![];
    let mut looks = list(&j, "materials")?.iter().enumerate().map(|(i, o)| look(o, &textures, &mut lost).map_err(|e| format!("material {i}: {e}"))).collect::<Result<Vec<_>, _>>()?;
    looks.push(Look { base: [1.0; 4], paint: None, glow: [0.0; 3], shine: None, clear: Clear::No, double: false, flat: false, toon: None });
    let (all, skins) = (list(&j, "meshes")?, list(&j, "skins")?);
    let (nodes, order) = nodes(&j, all.len(), skins.len())?;
    let used: Vec<bool> = (0..all.len()).map(|i| nodes.iter().any(|n| n.seen && n.mesh == Some(i))).collect();
    let mut spare = 0;
    let mut meshes = vec![];
    for (i, o) in all.iter().enumerate() { // those that nobody sees are not read
        meshes.push(if used[i] { mesh(&s, o, i, &looks, &mut notes, &mut spare).map_err(|e| format!("mesh {i}{}: {e}", name(o).map_or(String::new(), |n| format!(" '{n}'"))))? } else { Mesh { name: String::new(), prims: vec![], shapes: vec![], names: vec![], lit: false } });
    }
    if spare > 0 {
        notes.push(format!("{spare} group{} of lines or points: only triangles are seen here", if spare > 1 { "s" } else { "" }));
    }
    let skins = skins.iter().enumerate().map(|(i, o)| {
        let wrong = |e: String| format!("skin {i}: {e}");
        let joints = o.need("joints").and_then(Json::list).and_then(|l| l.iter().map(whole).collect::<Result<Vec<_>, _>>()).map_err(wrong)?;
        if joints.iter().any(|j| *j >= nodes.len()) {
            return Err(wrong("one of its bones does not exist".into()));
        }
        let back: Vec<[V3; 4]> = match place(o, "inverseBindMatrices").map_err(wrong)? {
            Some(m) => s.rows::<16>(m, true).map_err(wrong)?.iter().map(|m| std::array::from_fn(|c| std::array::from_fn(|r| m[c * 4 + r]))).collect(),
            None => vec![crate::pose::NONE; joints.len()],
        };
        if back.len() < joints.len() { Err(wrong(format!("it has {} bones and {} inverseBindMatrices", joints.len(), back.len()))) } else { Ok(Skin { joints, back }) }
    }).collect::<Result<Vec<_>, String>>()?;
    for (i, n) in nodes.iter().enumerate().filter(|(_, n)| n.seen) {
        let (Some(m), Some(k)) = (n.mesh, n.skin) else { continue };
        if meshes[m].prims.iter().flat_map(|p| &p.who).flatten().any(|b| *b as usize >= skins[k].joints.len()) {
            return Err(format!("node {i} '{}': it asks for a bone that its skin does not have", n.name));
        }
    }
    let clips = list(&j, "animations")?.iter().enumerate().map(|(i, o)| clip(&s, o, i, &nodes).map_err(|e| format!("animation {i}{}: {e}", name(o).map_or(String::new(), |n| format!(" '{n}'"))))).collect::<Result<Vec<_>, _>>()?;
    // only the pictures that are seen
    let mut need: Vec<usize> = meshes.iter().flat_map(|m| &m.prims).map(|p| p.look).flat_map(|l| [looks[l].paint, looks[l].shine]).flatten().map(|p| p.picture).collect();
    need.sort_unstable();
    need.dedup();
    let raw = need.iter().map(|i| {
        let o = &images[*i];
        Ok(match (place(o, "bufferView")?, o.get("uri").map(Json::text).transpose()?) {
            (Some(v), _) => Ok(Cow::Borrowed(s.view(v).map_err(|e| format!("picture {i}: {e}"))?.0)),
            (_, Some(u)) => inline(u).or_else(|| beside(folder, u)).map(Cow::Owned).ok_or_else(|| format!("it is in another file, '{}', that is not in the folder of this one", if u.starts_with("data:") { "data" } else { u })),
            _ => return Err(format!("picture {i} is nowhere")),
        })
    }).collect::<Result<Vec<_>, String>>()?;
    let called = |i: usize| name(&images[need[i]]).map_or(format!("picture {}", need[i]), |n| format!("picture {} '{n}'", need[i]));
    let mut pictures: Vec<Picture> = (0..images.len()).map(|_| Picture::default()).collect();
    for (i, p) in ink::read(&raw)?.into_iter().enumerate() {
        match p {
            Ok(p) => pictures[need[i]] = p,
            Err(e) => lost.push(format!("{} cannot be read: {e}", called(i))),
        }
    }
    for l in &mut looks { // without its picture, only its colour
        l.paint = l.paint.filter(|p| pictures[p.picture].wide > 0);
        l.shine = l.shine.filter(|p| pictures[p.picture].wide > 0);
    }
    drop(raw);
    Ok(File { nodes, order, meshes, skins, looks, pictures, clips, notes, lost })
}
