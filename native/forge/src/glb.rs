//! glTF 2.0 in one file: Godot, Unity, Unreal, Roblox, Blender and the web read it.

use crate::json::quote;
use crate::maths::*;
use crate::mesh::{Atlas, Mesh};
use crate::model::Model;
use crate::png;

/// Moments already written, and where
type Known<'a> = Vec<(&'a [f32], usize)>;
#[derive(Default)]
struct Store {
    bytes: Vec<u8>,
    views: Vec<String>,
    lists: Vec<String>,
}
impl Store {
    fn view(&mut self, b: &[u8], target: u32) -> usize {
        while !self.bytes.len().is_multiple_of(4) {
            self.bytes.push(0);
        }
        let t = if target > 0 { format!(",\"target\":{target}") } else { String::new() };
        self.views.push(format!("{{\"buffer\":0,\"byteOffset\":{},\"byteLength\":{}{t}}}", self.bytes.len(), b.len()));
        self.bytes.extend(b);
        self.views.len() - 1
    }
    fn floats<const N: usize>(&mut self, l: &[[f32; N]], target: u32, limits: bool) -> usize {
        let b: Vec<u8> = l.iter().flatten().flat_map(|v| v.to_le_bytes()).collect();
        let v = self.view(&b, target);
        let kind = ["SCALAR", "VEC2", "VEC3", "VEC4", "MAT4"][if N == 16 { 4 } else { N - 1 }];
        let edge = |f: fn(f32, f32) -> f32| (0..N).map(|i| format!("{:?}", l.iter().map(|p| p[i]).reduce(f).unwrap_or(0.0))).collect::<Vec<_>>().join(",");
        let ends = if limits { format!(",\"min\":[{}],\"max\":[{}]", edge(f32::min), edge(f32::max)) } else { String::new() };
        self.lists.push(format!("{{\"bufferView\":{v},\"componentType\":5126,\"count\":{},\"type\":\"{kind}\"{ends}}}", l.len()));
        self.lists.len() - 1
    }
    fn shorts(&mut self, b: &[u8], count: usize, kind: &str, code: u32, target: u32) -> usize {
        let v = self.view(b, target);
        self.lists.push(format!("{{\"bufferView\":{v},\"componentType\":{code},\"count\":{count},\"type\":\"{kind}\"}}"));
        self.lists.len() - 1
    }
    /// The same moments are written once
    fn moments<'a>(&mut self, known: &mut Known<'a>, t: &'a [f32]) -> usize {
        if let Some((_, i)) = known.iter().find(|(k, _)| *k == t) {
            return *i;
        }
        let i = self.floats(&t.iter().map(|v| [*v]).collect::<Vec<_>>(), 0, true);
        known.push((t, i));
        i
    }
}
/// Godot and others take away, when they import, the tracks that stay at rest. With a tenth of a degree, that nobody sees, they stay
fn held(q: Quat) -> Quat {
    if q[3].abs() > 0.999_999 { q_unit([q[0] + 0.000_8, q[1], q[2], q[3]]) } else { q }
}
fn list(v: &[f32]) -> String {
    format!("[{}]", v.iter().map(|v| format!("{v:?}")).collect::<Vec<_>>().join(","))
}

/// scale: metres to the unit of the game
pub fn write(m: &Model, meshes: &[Mesh], a: &Atlas, scale: f32) -> Vec<u8> {
    let mut s = Store::default();
    let big = |l: &[V3]| -> Vec<V3> { l.iter().map(|p| mul(*p, scale)).collect() };
    let mut pictures = vec![];
    for p in std::iter::once(&a.rgb).chain(&a.lit) {
        let v = s.view(&png::write(p, a.wide, a.high), 0);
        pictures.push(format!("{{\"bufferView\":{v},\"mimeType\":\"image/png\"}}"));
    }
    let glow = if a.lit.is_some() { ",\"emissiveTexture\":{\"index\":1},\"emissiveFactor\":[1,1,1]" } else { "" };
    let (mut nodes, mut shapes, mut tops): (Vec<String>, Vec<String>, Vec<String>) = (vec![], vec![], vec![]);
    // a bone at the origin that moves nothing: Roblox asks for it, and it is where others put the movement of the whole body
    let extra = usize::from(!m.bones.is_empty() && m.bones[0].name != "Root");
    let rooted = !m.bones.is_empty();
    if extra > 0 {
        let kids: Vec<String> = m.bones.iter().enumerate().filter(|(_, b)| b.parent.is_none()).map(|(i, _)| (i + 1).to_string()).collect();
        nodes.push(format!("{{\"name\":\"Root\",\"children\":[{}]}}", kids.join(",")));
    }
    for (i, b) in m.bones.iter().enumerate() {
        let kids: Vec<String> = m.bones.iter().enumerate().filter(|(_, k)| k.parent == Some(i)).map(|(k, _)| (k + extra).to_string()).collect();
        let kids = if kids.is_empty() { String::new() } else { format!(",\"children\":[{}]", kids.join(",")) };
        nodes.push(format!("{{\"name\":{},\"translation\":{}{kids}}}", quote(&b.name), list(&mul(b.at, scale))));
    }
    if rooted {
        tops.push("0".into());
    }
    for o in meshes {
        let (p, n, t) = (s.floats(&big(&o.points), 34962, true), s.floats(&o.normals, 34962, false), s.floats(&o.uv, 34962, false));
        let mut with = format!("\"POSITION\":{p},\"NORMAL\":{n},\"TEXCOORD_0\":{t}");
        if rooted {
            let j: Vec<u8> = o.bones.iter().flat_map(|b| [*b + extra as u16, 0, 0, 0]).flat_map(u16::to_le_bytes).collect();
            let j = s.shorts(&j, o.bones.len(), "VEC4", 5123, 34962);
            let w = s.floats(&vec![[1.0, 0.0, 0.0, 0.0]; o.bones.len()], 34962, false);
            with += &format!(",\"JOINTS_0\":{j},\"WEIGHTS_0\":{w}");
        }
        let i = if o.points.len() < 65535 {
            s.shorts(&o.corners.iter().flat_map(|c| (*c as u16).to_le_bytes()).collect::<Vec<_>>(), o.corners.len(), "SCALAR", 5123, 34963)
        } else {
            s.shorts(&o.corners.iter().flat_map(|c| c.to_le_bytes()).collect::<Vec<_>>(), o.corners.len(), "SCALAR", 5125, 34963)
        };
        let mut more = (String::new(), String::new());
        if !o.shapes.is_empty() {
            let l: Vec<String> = o.shapes.iter().map(|(_, p, n)| format!("{{\"POSITION\":{},\"NORMAL\":{}}}", s.floats(&big(p), 34962, true), s.floats(n, 34962, false))).collect();
            let names: Vec<String> = o.shapes.iter().map(|q| quote(&q.0)).collect();
            more = (format!(",\"targets\":[{}]", l.join(",")), format!(",\"weights\":[{}],\"extras\":{{\"targetNames\":[{}]}}", vec!["0"; l.len()].join(","), names.join(",")));
        }
        shapes.push(format!("{{\"name\":{},\"primitives\":[{{\"attributes\":{{{with}}},\"indices\":{i},\"material\":0{}}}]{}}}", quote(&o.name), more.0, more.1));
        tops.push(nodes.len().to_string());
        nodes.push(format!("{{\"name\":{},\"mesh\":{}{}}}", quote(&o.name), shapes.len() - 1, if rooted { ",\"skin\":0" } else { "" }));
    }
    let mut skin = String::new();
    if rooted {
        let mut back = vec![];
        let mut one = |at: V3| {
            let mut k = [0.0; 16];
            (k[0], k[5], k[10], k[15]) = (1.0, 1.0, 1.0, 1.0);
            (k[12], k[13], k[14]) = (0.0 - at[0] * scale, 0.0 - at[1] * scale, 0.0 - at[2] * scale);
            back.push(k);
        };
        if extra > 0 {
            one([0.0; 3]);
        }
        m.pose(None).iter().for_each(|p| one(p.at));
        let many: Vec<String> = (0..back.len()).map(|i| i.to_string()).collect();
        skin = format!(",\"skins\":[{{\"inverseBindMatrices\":{},\"joints\":[{}],\"skeleton\":0}}]", s.floats(&back, 0, false), many.join(","));
    }
    let mut clips = vec![];
    for c in &m.clips {
        let ends: Vec<[f32; 2]> = std::iter::once([0.0, 1.0]).chain(c.turns.iter().map(|(_, t, _)| [t[0], t[t.len() - 1]])).collect();
        let (mut samplers, mut channels, mut known): (Vec<String>, Vec<String>, Known) = (vec![], vec![], vec![]);
        let mut track = |b: usize, t: usize, keys: usize, what: &str| {
            channels.push(format!("{{\"sampler\":{},\"target\":{{\"node\":{},\"path\":\"{what}\"}}}}", samplers.len(), b + extra));
            samplers.push(format!("{{\"input\":{t},\"output\":{keys}}}"));
        };
        for (b, t, q) in &c.turns {
            // one that stays still is written too, in two keys: without it, the bone would keep the turn of the clip before
            let still = t.len() > 2 && q.iter().all(|k| k.iter().zip(&q[0]).all(|(a, b)| (a - b).abs() < 1e-6));
            let ends = &ends[if still { ends.iter().position(|e| e[0] == t[0] && e[1] == t[t.len() - 1]).unwrap_or(0) } else { 0 }];
            let t = s.moments(&mut known, if still { ends } else { t });
            track(*b, t, if still { s.floats(&[q[0], held(q[0])], 0, false) } else { s.floats(q, 0, false) }, "rotation");
        }
        for (b, t, p) in &c.moves {
            let t = s.moments(&mut known, t);
            track(*b, t, s.floats(&big(p), 0, false), "translation");
        }
        if !channels.is_empty() {
            clips.push(format!("{{\"name\":{},\"samplers\":[{}],\"channels\":[{}]}}", quote(&c.name), samplers.join(","), channels.join(",")));
        }
    }
    let clips = if clips.is_empty() { String::new() } else { format!(",\"animations\":[{}]", clips.join(",")) };
    let textures: Vec<String> = (0..pictures.len()).map(|i| format!("{{\"sampler\":0,\"source\":{i}}}")).collect();
    while !s.bytes.len().is_multiple_of(4) {
        s.bytes.push(0);
    }
    let mut text = format!(
        "{{\"asset\":{{\"version\":\"2.0\",\"generator\":\"voxel-forge\"}},\"scene\":0,\"scenes\":[{{\"name\":{},\"nodes\":[{}]}}],\"nodes\":[{}],\"meshes\":[{}],\"materials\":[{{\"name\":\"cubes\",\"pbrMetallicRoughness\":{{\"baseColorTexture\":{{\"index\":0}},\"metallicFactor\":0,\"roughnessFactor\":0.9}}{glow}}}],\"textures\":[{}],\"images\":[{}],\"samplers\":[{{\"magFilter\":9728,\"minFilter\":9987,\"wrapS\":33071,\"wrapT\":33071}}],\"accessors\":[{}],\"bufferViews\":[{}],\"buffers\":[{{\"byteLength\":{}}}]{skin}{clips}}}",
        quote(&m.name), tops.join(","), nodes.join(","), shapes.join(","), textures.join(","), pictures.join(","), s.lists.join(","), s.views.join(","), s.bytes.len()
    );
    while !text.len().is_multiple_of(4) {
        text.push(' ');
    }
    let mut out = b"glTF".to_vec();
    for v in [2, 12 + 8 + text.len() + 8 + s.bytes.len(), text.len()] {
        out.extend((v as u32).to_le_bytes());
    }
    out.extend(b"JSON");
    out.extend(text.as_bytes());
    out.extend((s.bytes.len() as u32).to_le_bytes());
    out.extend(b"BIN\0");
    out.extend(s.bytes);
    out
}
