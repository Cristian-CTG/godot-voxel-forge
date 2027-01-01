//! The mesh as Godot writes it: whole arrays, without going through them one by one.

use crate::P3;

struct Material {
    wide: usize,
    high: usize,
    clear: bool, // where its texture is clear there is nothing
    tint: [f32; 3],
    pixels: Vec<u8>,
}

#[derive(Default)]
pub struct Mesh {
    pub cubes: f32,
    pub colours: usize,
    pub mirror: bool,
    pub points: Vec<P3>,
    uv: Vec<[f32; 2]>,
    ink: Vec<[f32; 3]>,
    pub faces: Vec<([u32; 3], usize)>, // corners and material
    materials: Vec<Material>,
}

struct Reader<'a>(&'a [u8]);

impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> Result<&'a [u8], String> {
        if n > self.0.len() {
            return Err("the mesh file is cut short".into());
        }
        let (a, b) = self.0.split_at(n);
        self.0 = b;
        Ok(a)
    }
    fn int(&mut self) -> Result<usize, String> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().map_err(|_| "wrong number")?) as usize)
    }
    fn floats<const N: usize>(&mut self, n: usize) -> Result<Vec<[f32; N]>, String> {
        let b = self.take(n.checked_mul(N * 4).ok_or("the mesh file is wrong")?)?;
        Ok(b.chunks_exact(N * 4).map(|q| std::array::from_fn(|i| f32::from_le_bytes([q[i * 4], q[i * 4 + 1], q[i * 4 + 2], q[i * 4 + 3]]))).collect())
    }
}

pub fn linear(v: f32) -> f32 {
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}

pub fn read(file: &[u8]) -> Result<Mesh, String> {
    let mut r = Reader(file);
    if r.take(4)? != b"VXM1" {
        return Err("that is not a mesh of the studio".into());
    }
    let mut m = Mesh { cubes: r.floats::<1>(1)?[0][0], colours: r.int()?, mirror: r.int()? > 0, ..Default::default() };
    if !(2.0..=190.0).contains(&m.cubes) || !(1..=62).contains(&m.colours) {
        return Err("cubes goes from 2 to 190, and colours from 1 to 62".into());
    }
    for _ in 0..r.int()? {
        let (wide, high, clear) = (r.int()?, r.int()?, r.int()? > 0);
        let tint = r.floats::<3>(1)?[0].map(linear);
        let pixels = r.take(wide.checked_mul(high).and_then(|v| v.checked_mul(4)).ok_or("a texture is too large")?)?.to_vec();
        m.materials.push(Material { wide, high, clear, tint, pixels });
    }
    for _ in 0..r.int()? {
        let (look, points, corners, uv, ink) = (r.int()?, r.int()?, r.int()?, r.int()?, r.int()?);
        let from = m.points.len() as u32;
        m.points.extend(r.floats::<3>(points)?);
        m.uv.extend(if uv > 0 { r.floats::<2>(points)? } else { vec![[0.0; 2]; points] });
        // 1: as the eye sees them; 2: linear
        m.ink.extend(if ink > 0 { r.floats::<4>(points)?.iter().map(|c| std::array::from_fn(|i| if ink == 1 { linear(c[i]) } else { c[i] })).collect() } else { vec![[1.0; 3]; points] });
        let list: Vec<u32> = if corners > 0 { r.take(corners.checked_mul(4).ok_or("the mesh file is wrong")?)?.as_chunks::<4>().0.iter().map(|b| u32::from_le_bytes(*b)).collect() } else { (0..points as u32).collect() };
        if look >= m.materials.len() || list.iter().any(|i| *i as usize >= points) {
            return Err("a face points to something that is not there".into());
        }
        m.faces.extend(list.as_chunks::<3>().0.iter().map(|c| ([c[0] + from, c[1] + from, c[2] + from], look)));
    }
    if m.points.iter().flatten().any(|v| !v.is_finite()) {
        return Err("a corner of the mesh has no place".into());
    }
    Ok(m)
}

impl Mesh {
    pub fn clear(&self, face: usize) -> bool {
        self.materials[self.faces[face].1].clear
    }

    /// Linear colour at that place of a face, or nothing if it is clear there
    pub fn colour(&self, face: usize, share: P3) -> Option<[f32; 3]> {
        let (c, look) = &self.faces[face];
        let mix = |f: &dyn Fn(usize) -> f32| (0..3).map(|k| f(c[k] as usize) * share[k]).sum::<f32>();
        let k = &self.materials[*look];
        let mut out: [f32; 3] = std::array::from_fn(|i| k.tint[i] * mix(&|p| self.ink[p][i]));
        if k.wide * k.high > 0 {
            let spot = |v: f32, n: usize| (((v - v.floor()) * n as f32) as usize).min(n - 1);
            let at = (spot(mix(&|p| self.uv[p][1]), k.high) * k.wide + spot(mix(&|p| self.uv[p][0]), k.wide)) * 4;
            if k.clear && k.pixels[at + 3] < 128 {
                return None;
            }
            (0..3).for_each(|i| out[i] *= linear(f32::from(k.pixels[at + i]) / 255.0));
        }
        Some(out.map(|v| v.clamp(0.0, 1.0)))
    }
}
