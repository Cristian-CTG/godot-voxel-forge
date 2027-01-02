//! Cubes to faces. The colour goes to a drawing with one square for each cube, so faces join whatever their colour: the same shape with fewer triangles.

use crate::maths::*;
use crate::model::*;
use std::collections::{BTreeMap, HashMap};

pub struct Atlas {
    pub wide: usize,
    pub high: usize,
    pub rgb: Vec<u8>,
    pub lit: Option<Vec<u8>>, // only what gives light
}
pub struct Mesh {
    pub name: String,
    pub points: Vec<V3>,
    pub normals: Vec<V3>,
    pub uv: Vec<[f32; 2]>,
    pub bones: Vec<u16>,
    pub corners: Vec<u32>,
    pub shapes: Vec<(String, Vec<V3>, Vec<V3>)>, // how much each point and its normal change
}
struct Quad {
    part: usize,
    at: [V3; 4],
    n: V3,
    wide: usize,
    high: usize,
    inks: Vec<u32>,
    spot: [usize; 2],
}

/// Largest rectangles of what is seen on each plane
fn quads(who: usize, p: &Part, out: &mut Vec<Quad>) {
    let place = |c: [i32; 3]| -> V3 { (0..3).fold(p.put[3], |s, i| add(s, mul(p.put[i], c[i] as f32))) };
    let turned = dot(cross(p.put[0], p.put[1]), p.put[2]) < 0.0;
    for d in 0..6 {
        let (a, u, v) = (d / 2, (d / 2 + 1) % 3, (d / 2 + 2) % 3);
        let mut floors: BTreeMap<i32, BTreeMap<(i32, i32), u32>> = BTreeMap::new();
        for (c, ink) in &p.cells {
            if !p.cells.contains_key(&beside(*c, d)) {
                floors.entry(c[a]).or_default().insert((c[v], c[u]), ink[d]);
            }
        }
        for (floor, mut left) in floors {
            while let Some((&(v0, u0), _)) = left.first_key_value() {
                let mut wide = 1;
                while left.contains_key(&(v0, u0 + wide)) {
                    wide += 1;
                }
                let mut high = 1;
                while (0..wide).all(|i| left.contains_key(&(v0 + high, u0 + i))) {
                    high += 1;
                }
                let mut inks = vec![];
                for j in 0..high {
                    for i in 0..wide {
                        inks.extend(left.remove(&(v0 + j, u0 + i)));
                    }
                }
                let corner = |i: i32, j: i32| {
                    let mut c = [0; 3];
                    (c[a], c[u], c[v]) = (floor + i32::from(d % 2 == 0), u0 + i, v0 + j);
                    place(c)
                };
                let at = [corner(0, 0), corner(wide, 0), corner(wide, high), corner(0, high)];
                let n = unit(mul(cross(sub(at[1], at[0]), sub(at[3], at[0])), if (d % 2 == 1) != turned { -1.0 } else { 1.0 }));
                let same = inks.iter().all(|c| *c == inks[0]);
                let (wide, high) = if same { (1, 1) } else { (wide as usize, high as usize) };
                inks.truncate(wide * high);
                out.push(Quad { part: who, at, n, wide, high, inks, spot: [0; 2] });
            }
        }
    }
}

/// Places for the rectangles in rows, in the smallest picture that holds them. Returns its size
fn pack(sizes: &[(usize, usize)], spots: &mut [[usize; 2]]) -> Result<(usize, usize), String> {
    let mut order: Vec<usize> = (0..sizes.len()).collect();
    order.sort_by_key(|&i| (std::cmp::Reverse(sizes[i].1), std::cmp::Reverse(sizes[i].0), i));
    let area: usize = sizes.iter().map(|s| s.0 * s.1).sum();
    for k in 4..14 {
        let side = 1usize << k;
        if side * side < area || sizes.iter().any(|s| s.0 > side) {
            continue;
        }
        let (mut x, mut y, mut row) = (0, 0, 0);
        for &i in &order {
            let (w, h) = sizes[i];
            if x + w > side {
                (x, y, row) = (0, y + row, 0);
            }
            spots[i] = [x, y];
            x += w;
            row = row.max(h);
        }
        if y + row <= side {
            return Ok((side, (y + row).next_power_of_two()));
        }
    }
    Err("the drawing does not fit in 8192 pixels: ask for a smaller texel".into())
}

/// texel: pixels for each cube in the drawing. most: triangles of one mesh at most. loose: one mesh for each part
pub fn build(m: &Model, texel: usize, most: usize, loose: bool) -> Result<(Vec<Mesh>, Atlas), String> {
    let mut all = vec![];
    for (i, p) in m.parts.iter().enumerate() {
        all.extend(p.boxed.iter().map(|b| Quad { part: i, at: b.at, n: b.n, wide: b.wide, high: b.high, inks: b.inks.clone(), spot: [0; 2] }));
        quads(i, p, &mut all);
    }
    let mut tones: Vec<u32> = m.faces.iter().flat_map(|f| f.inks.iter().copied()).collect();
    tones.sort_unstable();
    tones.dedup();
    // one pixel more around each one: what is next to it in the drawing does not show at its border
    let mut sizes: Vec<(usize, usize)> = all.iter().map(|q| (q.wide * texel + 2, q.high * texel + 2)).collect();
    sizes.extend(tones.iter().map(|_| (4, 4)));
    let mut spots = vec![[0; 2]; sizes.len()];
    let (wide, high) = pack(&sizes, &mut spots)?;
    let mut ink = vec![0u32; wide * high];
    for (q, s) in all.iter_mut().zip(&spots) {
        q.spot = [s[0] + 1, s[1] + 1];
        for y in 0..q.high * texel + 2 {
            for x in 0..q.wide * texel + 2 {
                let at = |v: usize, n: usize| (v.max(1) - 1).min(n * texel - 1) / texel;
                ink[(s[1] + y) * wide + s[0] + x] = q.inks[at(y, q.high) * q.wide + at(x, q.wide)];
            }
        }
    }
    let mut known = HashMap::new();
    for (t, s) in tones.iter().zip(&spots[all.len()..]) {
        for y in 0..4 {
            ink[(s[1] + y) * wide + s[0]..][..4].fill(*t);
        }
        known.insert(*t, [(s[0] + 2) as f32 / wide as f32, (s[1] + 2) as f32 / high as f32]);
    }
    let bytes = |c: u32| [(c >> 16) as u8, (c >> 8) as u8, c as u8];
    let lit = ink.iter().any(|c| c & LIT > 0).then(|| ink.iter().flat_map(|c| if c & LIT > 0 { bytes(*c) } else { [0; 3] }).collect());
    let atlas = Atlas { wide, high, rgb: ink.iter().flat_map(|c| bytes(*c)).collect(), lit };

    let empty = |name: &str| Mesh { name: name.into(), points: vec![], normals: vec![], uv: vec![], bones: vec![], corners: vec![], shapes: vec![] };
    let mut out: Vec<Mesh> = vec![];
    let mut from = 0;
    for (i, p) in m.parts.iter().enumerate() {
        let many = all[from..].iter().take_while(|q| q.part == i).count();
        if many * 2 > most {
            return Err(format!("part '{}' alone has {} triangles, and {most} is the most for one mesh: split it", p.name, many * 2));
        }
        if loose || out.last().is_none_or(|o| o.corners.len() / 3 + many * 2 > most) {
            out.push(empty(if loose { &p.name } else { "body" }));
        }
        let o = out.len() - 1;
        let o = &mut out[o];
        for q in &all[from..from + many] {
            let first = o.points.len() as u32;
            let (x, y) = (q.spot[0] as f32 / wide as f32, q.spot[1] as f32 / high as f32);
            let (w, h) = ((q.wide * texel) as f32 / wide as f32, (q.high * texel) as f32 / high as f32);
            for (k, at) in q.at.iter().enumerate() {
                o.points.push(*at);
                o.normals.push(q.n);
                o.uv.push([if k == 1 || k == 2 { x + w } else { x }, if k > 1 { y + h } else { y }]);
                o.bones.push(p.bone.unwrap_or(0) as u16);
            }
            let front = dot(cross(sub(q.at[1], q.at[0]), sub(q.at[2], q.at[0])), q.n) > 0.0;
            o.corners.extend(if front { [0, 1, 2, 0, 2, 3] } else { [0, 2, 1, 0, 3, 2] }.map(|k| first + k));
        }
        from += many;
    }
    if out.len() > 1 && !loose {
        out.iter_mut().enumerate().for_each(|(i, o)| o.name = format!("body_{}", i + 1));
    }
    for f in &m.faces {
        let normals = |p: &[V3]| -> Vec<V3> { p.as_chunks::<3>().0.iter().flat_map(|t| [unit(cross(sub(t[1], t[0]), sub(t[2], t[0]))); 3]).collect() };
        // a part of an expression can be closed: then its normal is that of its neighbours, forward
        let flat = |p: &[V3]| -> Vec<V3> { normals(p).into_iter().map(|n| if dot(n, n) < 0.5 { [0.0, 0.0, 1.0] } else { n }).collect() };
        let mut o = empty(&f.name);
        o.normals = flat(&f.points);
        o.points.clone_from(&f.points);
        o.uv = f.inks.iter().flat_map(|c| [known[c]; 3]).collect();
        o.bones = vec![f.bone.unwrap_or(0) as u16; f.points.len()];
        o.corners = (0..f.points.len() as u32).collect();
        o.shapes = f.shapes.iter().map(|(k, p)| (k.clone(), p.iter().zip(&f.points).map(|(a, b)| sub(*a, *b)).collect(), flat(p).iter().zip(&o.normals).map(|(a, b)| sub(*a, *b)).collect())).collect();
        out.push(o);
    }
    Ok((out, atlas))
}
