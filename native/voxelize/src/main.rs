//! voxelize: any mesh becomes cubes. `voxelize mesh.bin out.json`; both are described in SPEC.md.

mod colour;
mod input;

use colour::{palette, Lab};
use input::{read, Mesh};
use std::collections::HashMap;
use std::fmt::Write;
use std::process::ExitCode;
use std::thread;

pub type P3 = [f32; 3];
const NONE: u8 = 255;
/// Colours seen in a cell: a short name for each one, its sum and how much of it
type Seen = HashMap<usize, Vec<(u16, [f32; 3], f32)>>;

fn sub(a: P3, b: P3) -> P3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn dot(a: P3, b: P3) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: P3, b: P3) -> P3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

/// Shares of each corner at the point of the triangle nearest to p (Ericson, Real-Time Collision Detection)
fn nearest(p: P3, t: &[P3; 3]) -> P3 {
    let (ab, ac, ap) = (sub(t[1], t[0]), sub(t[2], t[0]), sub(p, t[0]));
    let (d1, d2) = (dot(ab, ap), dot(ac, ap));
    if d1 <= 0.0 && d2 <= 0.0 {
        return [1.0, 0.0, 0.0];
    }
    let bp = sub(p, t[1]);
    let (d3, d4) = (dot(ab, bp), dot(ac, bp));
    if d3 >= 0.0 && d4 <= d3 {
        return [0.0, 1.0, 0.0];
    }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 {
        let v = d1 / (d1 - d3).max(1e-20);
        return [1.0 - v, v, 0.0];
    }
    let cp = sub(p, t[2]);
    let (d5, d6) = (dot(ab, cp), dot(ac, cp));
    if d6 >= 0.0 && d5 <= d6 {
        return [0.0, 0.0, 1.0];
    }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 {
        let w = d2 / (d2 - d6).max(1e-20);
        return [1.0 - w, 0.0, w];
    }
    let va = d3 * d6 - d5 * d4;
    if va <= 0.0 && d4 - d3 >= 0.0 && d5 - d6 >= 0.0 {
        let w = (d4 - d3) / ((d4 - d3) + (d5 - d6)).max(1e-20);
        return [0.0, 1.0 - w, w];
    }
    let k = 1.0 / (va + vb + vc);
    [1.0 - (vb + vc) * k, vb * k, vc * k]
}

fn at(t: &[P3; 3], s: P3) -> P3 {
    std::array::from_fn(|i| t[0][i] * s[0] + t[1][i] * s[1] + t[2][i] * s[2])
}

/// Triangles measured in cubes: cell (x, y, z) goes from its number to the next one
struct Body<'a> {
    mesh: &'a Mesh,
    tris: Vec<[P3; 3]>,
    n: [usize; 3],
}

impl Body<'_> {
    fn cell(&self, x: usize, y: usize, z: usize) -> usize {
        (y * self.n[2] + z) * self.n[0] + x
    }

    /// How many times each cell is enclosed, seen along one axis. A closed body gives 1 or -1, also where several overlap
    fn inside(&self, axis: usize) -> Vec<bool> {
        let (u, v) = ((axis + 1) % 3, (axis + 2) % 3);
        let (nu, nv) = (self.n[u], self.n[v]);
        let mut hits: Vec<Vec<(f32, i32)>> = vec![vec![]; nu * nv];
        for (_, t) in self.tris.iter().enumerate().filter(|(i, _)| !self.mesh.clear(*i)) {
            // a hair away from the middle: a ray through an edge would count twice
            let q: [[f64; 2]; 3] = std::array::from_fn(|i| [f64::from(t[i][u]) - 0.5 - 1.3e-4, f64::from(t[i][v]) - 0.5 - 2.9e-4]);
            let area = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]);
            if area.abs() < 1e-12 {
                continue;
            }
            let span = |k: usize, n: usize| {
                let (lo, hi) = q.iter().fold((f64::MAX, f64::MIN), |(a, b), p| (a.min(p[k]), b.max(p[k])));
                (lo.ceil().max(0.0) as usize, (hi.floor().min(n as f64 - 1.0) + 1.0).max(0.0) as usize)
            };
            let ((u0, u1), (v0, v1)) = (span(0, nu), span(1, nv));
            for j in v0..v1 {
                for i in u0..u1 {
                    let (x, y) = (i as f64, j as f64);
                    let side = |a: [f64; 2], b: [f64; 2]| ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area;
                    let (a, b, c) = (side(q[1], q[2]), side(q[2], q[0]), side(q[0], q[1]));
                    if a >= 0.0 && b >= 0.0 && c >= 0.0 {
                        hits[j * nu + i].push(((a * f64::from(t[0][axis]) + b * f64::from(t[1][axis]) + c * f64::from(t[2][axis])) as f32, if area > 0.0 { 1 } else { -1 }));
                    }
                }
            }
        }
        let mut out = vec![false; self.n.iter().product()];
        for j in 0..nv {
            for i in 0..nu {
                let l = &mut hits[j * nu + i];
                l.sort_by(|a, b| a.0.total_cmp(&b.0));
                let (mut k, mut turns) = (0, 0);
                for d in 0..self.n[axis] {
                    while k < l.len() && l[k].0 <= d as f32 + 0.5 {
                        turns += l[k].1;
                        k += 1;
                    }
                    if turns != 0 && k < l.len() {
                        let mut p = [0; 3];
                        (p[axis], p[u], p[v]) = (d, i, j);
                        out[self.cell(p[0], p[1], p[2])] = true;
                    }
                }
            }
        }
        out
    }

    /// For the floors from y0 to y1: how far the surface is from the middle of each cell, and what colours are seen there
    fn skin(&self, y0: usize, y1: usize) -> (Vec<f32>, Seen) {
        let floor = self.n[0] * self.n[2];
        let mut far = vec![f32::MAX; (y1 - y0) * floor];
        let mut seen = Seen::new();
        for (who, t) in self.tris.iter().enumerate() {
            let lo: P3 = std::array::from_fn(|i| t.iter().map(|p| p[i]).fold(f32::MAX, f32::min));
            let hi: P3 = std::array::from_fn(|i| t.iter().map(|p| p[i]).fold(f32::MIN, f32::max));
            if hi[1] + 1.0 < y0 as f32 || lo[1] - 1.0 > y1 as f32 {
                continue;
            }
            let no = cross(sub(t[1], t[0]), sub(t[2], t[0]));
            let ax = (0..3).max_by(|a, b| no[*a].abs().total_cmp(&no[*b].abs())).unwrap_or(0);
            let (u, v) = ((ax + 1) % 3, (ax + 2) % 3);
            let limit = |i: usize| ((lo[i] - 0.9).floor().max(0.0) as usize, ((hi[i] + 0.9).ceil().max(0.0) as usize).min(self.n[i]));
            let ((u0, u1), (v0, v1), (w0, w1)) = (limit(u), limit(v), limit(ax));
            for a in u0..u1 {
                for b in v0..v1 {
                    // the plane leans 45 degrees at most along its main axis: few cells of each column are near
                    let (mut s, mut e) = (w0, w1);
                    if no[ax].abs() > 1e-12 {
                        let d = t[0][ax] - (no[u] * (a as f32 + 0.5 - t[0][u]) + no[v] * (b as f32 + 0.5 - t[0][v])) / no[ax];
                        s = s.max((d - 2.5).floor().max(0.0) as usize);
                        e = e.min((d + 2.5).ceil().max(0.0) as usize);
                    }
                    for c in s..e {
                        let mut p = [0; 3];
                        (p[u], p[v], p[ax]) = (a, b, c);
                        if p[1] < y0 || p[1] >= y1 {
                            continue;
                        }
                        let mid: P3 = p.map(|q| q as f32 + 0.5);
                        let d = sub(at(t, nearest(mid, t)), mid);
                        let d = dot(d, d).sqrt();
                        if d > 0.87 {
                            continue;
                        }
                        let i = self.cell(p[0], p[1] - y0, p[2]);
                        for k in 0..9 {      // nine places of the cell, on the plane of the face
                            let mut q = mid;
                            q[u] += (k % 3) as f32 * 0.33 - 0.33;
                            q[v] += (k / 3) as f32 * 0.33 - 0.33;
                            let share = nearest(q, t);
                            let near = sub(at(t, share), q);
                            let much = 1.0 / (0.05 + dot(near, near));
                            let Some(c) = self.mesh.colour(who, share) else { continue };
                            far[i] = far[i].min(d);
                            let list = seen.entry(i).or_default();
                            let key = c.iter().fold(0u16, |k, v| k << 4 | (v.sqrt() * 15.0) as u16); // about as the eye sees the steps
                            match list.iter_mut().find(|q| q.0 == key) {
                                Some(q) => {
                                    (0..3).for_each(|i| q.1[i] += c[i] * much);
                                    q.2 += much;
                                }
                                None => list.push((key, c.map(|v| v * much), much)),
                            }
                        }
                    }
                }
            }
        }
        (far, seen)
    }
}

fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().collect();
    let [_, from, into] = &args[..] else { return Err("usage: voxelize mesh.bin out.json".into()) };
    let mesh = read(&std::fs::read(from).map_err(|e| format!("{from}: {e}"))?)?;
    let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
    for p in &mesh.points {
        for i in 0..3 {
            (lo[i], hi[i]) = (lo[i].min(p[i]), hi[i].max(p[i]));
        }
    }
    let long = (0..3).map(|i| hi[i] - lo[i]).fold(0.0, f32::max);
    if mesh.faces.is_empty() || long.is_nan() || long <= 0.0 {
        return Err("the mesh is empty".into());
    }
    let tall = if hi[1] - lo[1] > long * 1e-3 { hi[1] - lo[1] } else { long };
    let size = tall / mesh.cubes;
    let n: [usize; 3] = std::array::from_fn(|i| {
        let k = ((hi[i] - lo[i]) / size - 1e-3).ceil().max(1.0) as usize;
        if i == 1 { k } else { k + k % 2 } // even: the middle falls between two cubes, as in fine()
    });
    if n[0] > 250 || n[1] > 190 || n[2] > 250 {
        return Err(format!("{} x {} x {} cubes are too many: 250 x 190 x 250 at most. Ask for fewer", n[0], n[1], n[2]));
    }
    // centred on x and z, and standing on y
    let shift: P3 = std::array::from_fn(|i| if i == 1 { -lo[1] / size } else { n[i] as f32 / 2.0 - (lo[i] + hi[i]) / 2.0 / size });
    let place = |i: u32| -> P3 { std::array::from_fn(|k| mesh.points[i as usize][k] / size + shift[k]) };
    let body = Body { mesh: &mesh, tris: mesh.faces.iter().map(|f| f.0.map(place)).collect(), n };

    let hands = thread::available_parallelism().map_or(4, |v| v.get());
    let (rays, skins) = thread::scope(|s| {
        let rays: Vec<_> = (0..3).map(|a| s.spawn({ let b = &body; move || b.inside(a) })).collect();
        let step = n[1].div_ceil(hands * 2);
        let skins: Vec<_> = (0..n[1]).step_by(step).map(|y| s.spawn({ let b = &body; move || b.skin(y, (y + step).min(n[1])) })).collect();
        (rays.into_iter().map(|h| h.join()).collect::<Result<Vec<_>, _>>(), skins.into_iter().map(|h| h.join()).collect::<Result<Vec<_>, _>>())
    });
    let rays = rays.map_err(|_| "a count stopped")?;
    let skins = skins.map_err(|_| "a count stopped")?;
    let all = n[0] * n[1] * n[2];
    let mut full: Vec<bool> = (0..all).map(|i| rays.iter().filter(|r| r[i]).count() >= 2).collect();
    let mut ink: Vec<Option<Lab>> = vec![None; all];
    let (mut from, mut near) = (0, vec![f32::MAX; all]);
    for (far, seen) in skins {
        near[from..from + far.len()].copy_from_slice(&far);
        for (i, l) in seen {
            // the colour that covers most, and not the average: a border between two would give a third one
            if let Some(q) = l.iter().max_by(|a, b| a.2.total_cmp(&b.2).then(b.0.cmp(&a.0))) {
                ink[from + i] = Some(Lab::from_linear(q.1.map(|v| v / q.2)));
            }
        }
        from += far.len();
    }
    let sides = |i: usize| {
        let p = [i % n[0], i / (n[0] * n[2]), i / n[0] % n[2]];
        let step = [1, n[0] * n[2], n[0]];
        (0..3).flat_map(move |k| [(p[k] > 0).then(|| i - step[k]), (p[k] + 1 < n[k]).then(|| i + step[k])]).flatten()
    };
    // what has no inside (a cape, a leaf) is as thin as its surface
    let solid = full.clone();
    let mut thin = 0;
    for i in 0..all {
        if !solid[i] && near[i] <= 0.5 && !sides(i).any(|j| solid[j]) {
            full[i] = true;
            thin += 1;
        }
    }
    if mesh.mirror {
        for y in 0..n[1] {
            for z in 0..n[2] {
                for x in 0..n[0] / 2 {
                    let (a, b) = (body.cell(n[0] - 1 - x, y, z), body.cell(x, y, z)); // her left rules: +x
                    full[b] = full[a];
                    ink[b] = ink[a];
                }
            }
        }
    }
    let many = full.iter().filter(|f| **f).count();
    if many == 0 {
        return Err("no cube was filled: ask for more cubes".into());
    }
    // a cell at the surface whose middle is far from it takes the colour of its neighbours
    let shown: Vec<usize> = (0..all).filter(|&i| full[i] && (sides(i).count() < 6 || sides(i).any(|j| !full[j]))).collect();
    for _ in 0..3 {
        let new: Vec<_> = shown.iter().filter(|&&i| ink[i].is_none()).filter_map(|&i| sides(i).find_map(|j| ink[j]).map(|c| (i, c))).collect();
        new.into_iter().for_each(|(i, c)| ink[i] = Some(c));
    }
    let tones: Vec<Lab> = shown.iter().map(|&i| ink[i].unwrap_or(Lab([0.6, 0.0, 0.0]))).collect();
    let (colours, which) = palette(&tones, mesh.colours);
    let mut pick = vec![NONE; all];
    shown.iter().zip(&which).for_each(|(&i, &k)| pick[i] = k);
    // a cube alone in its colour is noise of the picture, unless it stands out much, as an eye does
    let was = pick.clone();
    for &i in &shown {
        let near: Vec<u8> = sides(i).map(|j| was[j]).filter(|k| *k != NONE).collect();
        if near.len() > 2 && !near.contains(&was[i]) {
            if let Some(&k) = near.iter().max_by_key(|k| near.iter().filter(|q| q == k).count()) {
                if colours[k as usize].far(colours[was[i] as usize]) < 0.12 {
                    pick[i] = k;
                }
            }
        }
    }
    let usual = (0..colours.len() as u8).max_by_key(|k| which.iter().filter(|q| *q == k).count()).unwrap_or(0);
    const LETTERS: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    let mut s = format!("{{\"size\": [{}, {}, {}], \"cube\": {size:?}, \"colours\": {{", n[0], n[1], n[2]);
    for (i, c) in colours.iter().enumerate() {
        let _ = write!(s, "{}\"{}\": \"{}\"", if i > 0 { ", " } else { "" }, LETTERS[i] as char, c.hex());
    }
    s.push_str("}, \"paint\": {}, \"floors\": [");
    for y in 0..n[1] {
        s.push_str(if y > 0 { ", \"" } else { "\"" });
        for z in 0..n[2] {
            if z > 0 {
                s.push('/');
            }
            for x in 0..n[0] {
                let i = body.cell(x, y, z);
                s.push(if !full[i] { '.' } else { LETTERS[usize::from(if pick[i] == NONE { usual } else { pick[i] })] as char });
            }
        }
        s.push('"');
    }
    s.push_str("]}");
    std::fs::write(into, s).map_err(|e| format!("{into}: {e}"))?;
    println!("{{\"size\": [{}, {}, {}], \"cube\": {size:?}, \"cubes\": {many}, \"thin\": {thin}, \"colours\": {}, \"triangles\": {}}}", n[0], n[1], n[2], colours.len(), mesh.faces.len());
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("voxelize: {e}");
            ExitCode::FAILURE
        }
    }
}
