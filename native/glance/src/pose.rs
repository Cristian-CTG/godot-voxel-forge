//! Everything in its place: nodes, bones and shape keys, at rest or in a moment of a clip.

use crate::glb::{Clip, File, Path, Prim, Track, Way, MANY};
use crate::maths::*;
use std::collections::HashMap;

/// Three columns and an origin
pub type M = [V3; 4];
pub const NONE: M = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [0.0; 3]];
const FAR: f32 = 1e7; // metres: beyond, it is not a model

fn way(m: &M, v: V3) -> V3 {
    add(add(mul(m[0], v[0]), mul(m[1], v[1])), mul(m[2], v[2]))
}
fn of(m: &M, p: V3) -> V3 {
    add(way(m, p), m[3])
}
fn then(a: &M, b: &M) -> M {
    [way(a, b[0]), way(a, b[1]), way(a, b[2]), of(a, b[3])]
}
fn sign(m: &M) -> f32 {
    dot(cross(m[0], m[1]), m[2])
}

/// The corners of a group of triangles of a part, one after another with those of the rest
struct Block {
    node: usize,
    mesh: usize,
    prim: usize,
}
#[derive(Clone)]
pub struct Tri {
    pub c: [u32; 3],
    pub part: u32,
    pub look: u32,
}
pub struct Part {
    pub name: String,
    pub lit: bool,
}
pub struct Body {
    pub file: File,
    pub parts: Vec<Part>, // each node with a mesh
    pub tris: Vec<Tri>,
    pub uv: Vec<[[f32; 2]; 2]>, // of the paint, and of what shines
    pub colour: Vec<[f32; 4]>,
    pub bare: usize, // corners that hang from no bone
    blocks: Vec<Block>,
}
pub struct Pose {
    pub at: Vec<V3>,
    pub n: Vec<V3>, // zero: the one of its face
}

impl Body {
    pub fn new(mut file: File) -> Result<Self, String> {
        let (mut parts, mut blocks, mut tris, mut uv, mut colour): (Vec<Part>, Vec<Block>, Vec<Tri>, _, _) = (vec![], vec![], vec![], vec![], vec![]);
        let (mut known, mut bare): (HashMap<String, usize>, usize) = (HashMap::new(), 0);
        let rest = places(&file, None);
        for i in file.order.clone() {
            let node = &file.nodes[i];
            let Some(m) = node.mesh.filter(|m| node.seen && file.meshes[*m].prims.iter().any(|p| !p.tris.is_empty())) else { continue };
            let mesh = &file.meshes[m];
            let own = [&node.name, &mesh.name].into_iter().find(|n| !n.is_empty()).cloned().unwrap_or("unnamed".into());
            let times = known.entry(own.clone()).or_insert(0);
            *times += 1;
            // two with the same name would mix their numbers
            let own = if *times > 1 { format!("{own}{times}") } else { own };
            let turned = node.skin.is_none() && sign(&rest[i]) < 0.0; // a mirrored node turns its faces around
            for (k, p) in mesh.prims.iter().enumerate() {
                let from = uv.len() as u32;
                if uv.len() + p.at.len() > MANY * 2 || tris.len() + p.tris.len() > MANY {
                    return Err(format!("it has more than {} million triangles or corners: too much for here", MANY / 1_000_000));
                }
                uv.extend((0..p.at.len()).map(|i| { let a = p.uv.get(i).copied().unwrap_or([0.0; 2]); [a, p.glow_uv.get(i).copied().unwrap_or(a)] }));
                colour.extend((0..p.at.len()).map(|i| p.colour.get(i).copied().unwrap_or([1.0; 4])));
                tris.extend(p.tris.iter().map(|t| Tri { c: if turned { [t[0], t[2], t[1]] } else { *t }.map(|c| c + from), part: parts.len() as u32, look: p.look as u32 }));
                if node.skin.is_some() && !p.who.is_empty() {
                    bare += p.much.chunks(p.much.len() / p.at.len().max(1)).filter(|w| w.iter().flatten().all(|w| *w == 0.0)).count();
                }
                blocks.push(Block { node: i, mesh: m, prim: k });
            }
            parts.push(Part { name: own, lit: mesh.lit });
        }
        if tris.is_empty() {
            return Err("there is nothing to see: no mesh was found".into());
        }
        if colour.iter().all(|c| *c == [1.0; 4]) {
            colour = vec![];
        }
        file.nodes.shrink_to_fit();
        Ok(Self { file, parts, tris, uv, colour, bare, blocks })
    }
    pub fn clip(&self, n: &str) -> Result<&Clip, String> {
        let all = || self.file.clips.iter().map(|c| c.name.as_str()).collect::<Vec<_>>().join(", ");
        self.file.clips.iter().find(|c| c.name == n).ok_or_else(|| if self.file.clips.is_empty() { "it has no clips".into() } else { format!("there is no clip '{n}': {}", all()) })
    }
    /// Where each corner is. every: only one of each so many, to measure what does not need all of them
    pub fn pose(&self, clip: Option<(&Clip, f32)>, every: usize) -> Result<Pose, String> {
        let now = places(&self.file, clip);
        let mut out = Pose { at: Vec::with_capacity(self.uv.len() / every + 1), n: Vec::with_capacity(if every > 1 { 0 } else { self.uv.len() }) };
        for b in &self.blocks {
            let (node, mesh) = (&self.file.nodes[b.node], &self.file.meshes[b.mesh]);
            let p = &mesh.prims[b.prim];
            let keys = clip.and_then(|(c, t)| c.tracks.iter().find(|k| k.node == b.node && matches!(k.path, Path::Shapes)).map(|k| at(k, t)));
            let much = keys.as_deref().unwrap_or(if node.shapes.is_empty() { &mesh.shapes } else { &node.shapes });
            let shapes: Vec<(f32, &(Vec<V3>, Vec<V3>))> = much.iter().copied().zip(&p.shapes).filter(|(k, _)| *k != 0.0).collect();
            let own = |i: usize| -> (V3, V3) {
                shapes.iter().fold((p.at[i], p.n.get(i).copied().unwrap_or([0.0; 3])), |(a, n), (k, s)| (s.0.get(i).map_or(a, |d| add(a, mul(*d, *k))), s.1.get(i).map_or(n, |d| add(n, mul(*d, *k)))))
            };
            let from = out.at.len();
            if let Some(skin) = node.skin.map(|s| &self.file.skins[s]).filter(|_| !p.who.is_empty()) {
                let bones: Vec<M> = skin.joints.iter().zip(&skin.back).map(|(j, b)| then(&now[*j], b)).collect();
                let each = p.who.len() / p.at.len().max(1);
                for i in (0..p.at.len()).step_by(every) {
                    let m = one(&bones, p, i, each);
                    let (q, n) = own(i);
                    out.at.push(of(&m, q));
                    if every == 1 {
                        out.n.push(way(&m, n));
                    }
                }
            } else {
                let m = &now[b.node];
                // so that what is stretched keeps looking outwards
                let k = if sign(m) < 0.0 { -1.0 } else { 1.0 };
                let side = [mul(cross(m[1], m[2]), k), mul(cross(m[2], m[0]), k), mul(cross(m[0], m[1]), k), [0.0; 3]];
                for i in (0..p.at.len()).step_by(every) {
                    let (q, n) = own(i);
                    out.at.push(of(m, q));
                    if every == 1 {
                        out.n.push(way(&side, n));
                    }
                }
            }
            if out.at[from..].iter().flatten().any(|v| v.is_nan() || v.abs() > FAR) {
                return Err(format!("'{}' goes to infinity{}", if node.name.is_empty() { &mesh.name } else { &node.name }, clip.map_or(String::new(), |c| format!(" in '{}'", c.0.name))));
            }
        }
        Ok(out)
    }
}
/// The mix of bones of a corner
fn one(bones: &[M], p: &Prim, i: usize, each: usize) -> M {
    let mut m = [[0.0; 3]; 4];
    for g in i * each..(i + 1) * each {
        for (b, w) in p.who[g].iter().zip(p.much[g]).filter(|(_, w)| *w > 0.0) {
            let Some(b) = bones.get(*b as usize) else { continue };
            for (c, d) in m.iter_mut().zip(b) {
                *c = add(*c, mul(*d, w));
            }
        }
    }
    m
}

/// What a track says at a moment
fn at(k: &Track, t: f32) -> Vec<f32> {
    let (n, wide) = (k.times.len(), k.wide);
    let a = k.times.partition_point(|v| *v <= t).max(1) - 1;
    let b = (a + 1).min(n - 1);
    let gap = k.times[b] - k.times[a];
    let u = if gap > 0.0 { ((t - k.times[a]) / gap).clamp(0.0, 1.0) } else { 0.0 };
    let get = |i: usize| &k.keys[i * wide..(i + 1) * wide];
    let fix = |v: Vec<f32>| if let (Path::Turn, [x, y, z, w]) = (&k.path, &v[..]) { q_unit([*x, *y, *z, *w]).to_vec() } else { v };
    match k.way {
        Way::Step => fix(get(a).to_vec()),
        Way::Line => if let (Path::Turn, [a, b, c, d], [e, f, g, h]) = (&k.path, get(a), get(b)) {
            q_mix(q_unit([*a, *b, *c, *d]), q_unit([*e, *f, *g, *h]), u).to_vec()
        } else {
            get(a).iter().zip(get(b)).map(|(x, y)| x + (y - x) * u).collect()
        },
        Way::Curve => { // each moment has how it arrives, its value and how it leaves
            let (u2, u3) = (u * u, u * u * u);
            let (p, go, q, come) = (get(a * 3 + 1), get(a * 3 + 2), get(b * 3 + 1), get(b * 3));
            fix((0..wide).map(|i| p[i] * (2.0 * u3 - 3.0 * u2 + 1.0) + go[i] * gap * (u3 - 2.0 * u2 + u) + q[i] * (3.0 * u2 - 2.0 * u3) + come[i] * gap * (u3 - u2)).collect())
        }
    }
}
/// Where each node is
fn places(f: &File, clip: Option<(&Clip, f32)>) -> Vec<M> {
    let mut own: Vec<(V3, Quat, V3, Option<M>)> = f.nodes.iter().map(|n| (n.at, n.turn, n.size, n.fixed)).collect();
    if let Some((c, t)) = clip {
        for k in &c.tracks {
            let (v, o) = (at(k, t), &mut own[k.node]);
            match (&k.path, &v[..]) {
                (Path::At, [x, y, z]) => o.0 = [*x, *y, *z],
                (Path::Turn, [x, y, z, w]) => o.1 = [*x, *y, *z, *w],
                (Path::Size, [x, y, z]) => o.2 = [*x, *y, *z],
                _ => continue,
            }
            o.3 = None;
        }
    }
    let mut out = vec![NONE; own.len()];
    for i in &f.order {
        let (at, turn, size, fixed) = own[*i];
        let m = fixed.unwrap_or_else(|| [q_turn(turn, [size[0], 0.0, 0.0]), q_turn(turn, [0.0, size[1], 0.0]), q_turn(turn, [0.0, 0.0, size[2]]), at]);
        out[*i] = f.nodes[*i].parent.map_or(m, |p| then(&out[p], &m));
    }
    out
}
