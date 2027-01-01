//! lighten: merge coplanar axis-aligned rectangles of a voxel mesh (see SPEC.md).

use std::collections::HashMap;
use std::hash::{BuildHasherDefault, Hasher};
use std::process::ExitCode;
use std::time::Instant;

const VERTEX: usize = 14 * 4;
const TRIANGLE: usize = 3 * VERTEX;
const QUAD: usize = 2 * TRIANGLE;

const POS_EPS: f32 = 1e-5;
const ATTR_EPS: f32 = 1e-4;
const UV_EPS: f64 = 1e-3;
/// Slack, in radians, so that rounding does not reject angles equal to the limit.
const ANGLE_EPS: f64 = 1e-4;

type Vertex = [f32; 14];
type Normal = [f32; 3];

/// Bounding cone of all the source normals of a rectangle.
#[derive(Clone, Copy)]
struct Cone {
    dir: [f64; 3],
    radius: f64,
}

#[derive(Clone, Copy)]
struct Rect {
    axis: usize,
    positive: bool,
    plane: f32,
    /// Extent in the in-plane coordinates (a, b).
    lo: [f32; 2],
    hi: [f32; 2],
    color: [f32; 4],
    uv2: [f32; 2],
    /// Corner normals; bit 0 of the index is "a is high", bit 1 is "b is high".
    normals: [Normal; 4],
    cone: Cone,
    o: [f64; 2],
    ju: [f64; 2],
    jv: [f64; 2],
}

/// The in-plane axes, ordered so that counter-clockwise in (a, b) faces +axis.
fn plane_axes(axis: usize) -> (usize, usize) {
    ((axis + 1) % 3, (axis + 2) % 3)
}

fn close(a: f32, b: f32, eps: f32) -> bool {
    (a - b).abs() <= eps
}

fn read_vertex(bytes: &[u8]) -> Vertex {
    let mut v = [0.0; 14];
    for (x, b) in v.iter_mut().zip(bytes.chunks_exact(4)) {
        *x = f32::from_le_bytes([b[0], b[1], b[2], b[3]]);
    }
    v
}

fn unit(n: Normal) -> [f64; 3] {
    let n = n.map(f64::from);
    let len = n.iter().map(|x| x * x).sum::<f64>().sqrt();
    if len > 0.0 {
        n.map(|x| x / len)
    } else {
        n
    }
}

/// Recognise two triangles as a mergeable rectangle; `None` means pass through.
fn parse_rect(bytes: &[u8]) -> Option<Rect> {
    let v: [Vertex; 6] = std::array::from_fn(|i| read_vertex(&bytes[i * VERTEX..]));
    let first = v[0];
    if v.iter().any(|p| p[..3].iter().any(|x| !x.is_finite())) {
        return None;
    }
    let axis = (0..3).find(|&k| v.iter().all(|p| close(p[k], first[k], POS_EPS)))?;
    let (a, b) = plane_axes(axis);

    let mut lo = [first[a], first[b]];
    let mut hi = lo;
    for p in &v {
        for (i, k) in [a, b].into_iter().enumerate() {
            lo[i] = lo[i].min(p[k]);
            hi[i] = hi[i].max(p[k]);
        }
    }
    if hi[0] - lo[0] <= POS_EPS || hi[1] - lo[1] <= POS_EPS {
        return None;
    }

    let mut corner = [0usize; 6];
    for (c, p) in corner.iter_mut().zip(&v) {
        for (i, k) in [a, b].into_iter().enumerate() {
            if close(p[k], hi[i], POS_EPS) {
                *c |= 1 << i;
            } else if !close(p[k], lo[i], POS_EPS) {
                return None;
            }
        }
    }
    // Each triangle uses three different corners, and the two corners they
    // leave out are opposite, so together they cover the rectangle once.
    let mut missing = [0usize; 2];
    for (m, t) in missing.iter_mut().zip(corner.chunks_exact(3)) {
        if t[0] == t[1] || t[1] == t[2] || t[0] == t[2] {
            return None;
        }
        *m = 6 - t.iter().sum::<usize>();
    }
    if missing[0] ^ missing[1] != 3 {
        return None;
    }

    let turn = |i: usize| {
        let d = |j: usize, k: usize| f64::from(v[j][k]) - f64::from(v[i][k]);
        d(i + 1, a) * d(i + 2, b) - d(i + 1, b) * d(i + 2, a)
    };
    let positive = turn(0) > 0.0;
    if positive != (turn(3) > 0.0) {
        return None;
    }

    // Colour (6..10), uv2 (12..14) and normal (3..6) must be uniform.
    let uniform = (3..10)
        .chain(12..14)
        .all(|k| v.iter().all(|p| close(p[k], first[k], ATTR_EPS)));
    if !uniform {
        return None;
    }

    // Repeated corners must carry the same uv, which the affine fit also checks.
    let at = |c: usize| &v[corner.iter().position(|&x| x == c).unwrap_or(0)];
    let (p00, p10, p01) = (at(0), at(1), at(2));
    let (a0, b0) = (f64::from(lo[0]), f64::from(lo[1]));
    let (w, h) = (f64::from(hi[0]) - a0, f64::from(hi[1]) - b0);
    let (mut o, mut ju, mut jv) = ([0.0; 2], [0.0; 2], [0.0; 2]);
    for i in 0..2 {
        let base = f64::from(p00[10 + i]);
        ju[i] = (f64::from(p10[10 + i]) - base) / w;
        jv[i] = (f64::from(p01[10 + i]) - base) / h;
        o[i] = base - ju[i] * a0 - jv[i] * b0;
        for (p, &c) in v.iter().zip(&corner) {
            let da = if c & 1 != 0 { w } else { 0.0 };
            let db = if c & 2 != 0 { h } else { 0.0 };
            let expected = base + ju[i] * da + jv[i] * db;
            let error = (f64::from(p[10 + i]) - expected).abs();
            if error.is_nan() || error > UV_EPS {
                return None;
            }
        }
    }

    let normal = [first[3], first[4], first[5]];
    Some(Rect {
        axis,
        positive,
        plane: first[axis],
        lo,
        hi,
        color: [first[6], first[7], first[8], first[9]],
        uv2: [first[12], first[13]],
        normals: [normal; 4],
        cone: Cone {
            dir: unit(normal),
            radius: 0.0,
        },
        o,
        ju,
        jv,
    })
}

/// Smallest cone holding both, if no two source normals can then be more than
/// `limit` radians apart. This also stops long chains of small steps.
fn join_cones(x: Cone, y: Cone, limit: f64) -> Option<Cone> {
    let [p, q] = [x.dir, y.dir];
    let dot: f64 = (0..3).map(|i| p[i] * q[i]).sum();
    let cross = [
        p[1] * q[2] - p[2] * q[1],
        p[2] * q[0] - p[0] * q[2],
        p[0] * q[1] - p[1] * q[0],
    ];
    let sin = cross.iter().map(|c| c * c).sum::<f64>().sqrt();
    let theta = sin.atan2(dot);
    if theta + x.radius + y.radius > limit + ANGLE_EPS
        || 2.0 * x.radius.max(y.radius) > limit + ANGLE_EPS
    {
        return None;
    }
    if theta + y.radius <= x.radius {
        return Some(x);
    }
    if theta + x.radius <= y.radius {
        return Some(y);
    }
    let radius = (theta + x.radius + y.radius) / 2.0;
    if sin < 1e-12 {
        return Some(Cone { dir: p, radius });
    }
    // Rotate p towards q (spherical interpolation).
    let t = (radius - x.radius) / theta;
    let (wp, wq) = (((1.0 - t) * theta).sin() / sin, (t * theta).sin() / sin);
    Some(Cone {
        dir: std::array::from_fn(|i| p[i] * wp + q[i] * wq),
        radius,
    })
}

/// Fast non-cryptographic hasher for the small integer keys.
#[derive(Default)]
struct FastHasher(u64);

impl Hasher for FastHasher {
    fn finish(&self) -> u64 {
        self.0 ^ (self.0 >> 32)
    }
    fn write(&mut self, bytes: &[u8]) {
        for chunk in bytes.chunks(8) {
            let mut word = [0; 8];
            word[..chunk.len()].copy_from_slice(chunk);
            self.write_u64(u64::from_le_bytes(word));
        }
    }
    fn write_u64(&mut self, x: u64) {
        self.0 = (self.0.rotate_left(5) ^ x).wrapping_mul(0x517c_c1b7_2722_0a95);
    }
}

fn quantise(x: f64, step: f64) -> i64 {
    (x / step).round() as i64
}

type Key = [i64; 18];

/// Everything two rectangles must share to be merge candidates. Values in the
/// same bucket differ by less than the tolerance.
fn group_key(r: &Rect, smooth: bool, slack: f64) -> Key {
    let mut key = [0; 18];
    key[0] = (r.axis * 2 + usize::from(r.positive)) as i64;
    key[1] = quantise(r.plane.into(), POS_EPS.into());
    for i in 0..4 {
        key[2 + i] = quantise(r.color[i].into(), ATTR_EPS.into());
    }
    for i in 0..2 {
        key[6 + i] = quantise(r.uv2[i].into(), ATTR_EPS.into());
        // With slack, continuity is checked at the shared edge instead.
        key[8 + i] = if slack > 0.0 { 0 } else { quantise(r.o[i], UV_EPS) };
        key[10 + i] = quantise(r.ju[i], UV_EPS);
        key[12 + i] = quantise(r.jv[i], UV_EPS);
    }
    if !smooth {
        for i in 0..3 {
            key[14 + i] = quantise(r.normals[0][i].into(), ATTR_EPS.into());
        }
    }
    key
}

/// Merge neighbours along in-plane coordinate `d`. `smooth` is in radians.
fn merge_along(rects: &mut Vec<Rect>, d: usize, smooth: Option<f64>, slack: f64) {
    let e = 1 - d;
    let span = |r: &Rect| {
        (
            quantise(r.lo[e].into(), POS_EPS.into()),
            quantise(r.hi[e].into(), POS_EPS.into()),
        )
    };
    rects.sort_unstable_by(|x, y| {
        span(x)
            .cmp(&span(y))
            .then(x.lo[d].total_cmp(&y.lo[d]))
            .then(x.hi[d].total_cmp(&y.hi[d]))
    });
    rects.dedup_by(|next, current| {
        let adjacent = close(current.lo[e], next.lo[e], POS_EPS)
            && close(current.hi[e], next.hi[e], POS_EPS)
            && close(current.hi[d], next.lo[d], POS_EPS);
        if !adjacent {
            return false;
        }
        if slack > 0.0 {
            // The uv map of one must continue on the other at the edge they share.
            let mut at = [0.0f64; 2];
            at[d] = current.hi[d].into();
            at[e] = current.lo[e].into();
            let uv = |r: &Rect, i: usize| r.o[i] + r.ju[i] * at[0] + r.jv[i] * at[1];
            if (0..2).any(|i| (uv(current, i) - uv(next, i)).abs() > slack) {
                return false;
            }
        }
        if let Some(limit) = smooth {
            match join_cones(current.cone, next.cone, limit) {
                Some(cone) => current.cone = cone,
                None => return false,
            }
        }
        current.hi[d] = next.hi[d];
        // The far corners now belong to `next`.
        for c in 0..4 {
            if c & (1 << d) != 0 {
                current.normals[c] = next.normals[c];
            }
        }
        true
    });
}

fn merge(group: &mut Vec<Rect>, smooth: Option<f64>, slack: f64) {
    loop {
        let before = group.len();
        merge_along(group, 0, smooth, slack);
        merge_along(group, 1, smooth, slack);
        if group.len() == before {
            break;
        }
    }
}

fn write_rect(out: &mut Vec<u8>, r: &Rect) {
    let (a, b) = plane_axes(r.axis);
    let order = if r.positive {
        [0, 1, 3, 0, 3, 2]
    } else {
        [0, 3, 1, 0, 2, 3]
    };
    for c in order {
        let pa = if c & 1 != 0 { r.hi[0] } else { r.lo[0] };
        let pb = if c & 2 != 0 { r.hi[1] } else { r.lo[1] };
        let mut v: Vertex = [0.0; 14];
        v[r.axis] = r.plane;
        v[a] = pa;
        v[b] = pb;
        v[3..6].copy_from_slice(&r.normals[c]);
        v[6..10].copy_from_slice(&r.color);
        for i in 0..2 {
            v[10 + i] = (r.o[i] + r.ju[i] * f64::from(pa) + r.jv[i] * f64::from(pb)) as f32;
        }
        v[12..14].copy_from_slice(&r.uv2);
        for x in v {
            out.extend_from_slice(&x.to_le_bytes());
        }
    }
}

struct Stats {
    quads_in: usize,
    quads_out: usize,
    passed: usize,
}

fn lighten(input: &[u8], degrees: f64, slack: f64) -> Result<(Vec<u8>, Stats), String> {
    let header: [u8; 4] = input
        .get(..4)
        .and_then(|h| h.try_into().ok())
        .ok_or("file too short for the triangle count")?;
    let triangles = u32::from_le_bytes(header) as usize;
    let body = &input[4..];
    if triangles.checked_mul(TRIANGLE) != Some(body.len()) {
        return Err(format!(
            "header says {triangles} triangles but {} bytes follow",
            body.len()
        ));
    }
    let smooth = (degrees > 0.0).then(|| degrees.to_radians());

    let mut index: HashMap<Key, usize, BuildHasherDefault<FastHasher>> = HashMap::default();
    let mut groups: Vec<Vec<Rect>> = Vec::new();
    let mut passed: Vec<&[u8]> = Vec::new();
    // A trailing odd triangle is a short chunk and is passed through.
    for chunk in body.chunks(QUAD) {
        match (chunk.len() == QUAD).then(|| parse_rect(chunk)).flatten() {
            Some(rect) => {
                let id = *index
                    .entry(group_key(&rect, smooth.is_some(), slack))
                    .or_insert_with(|| {
                        groups.push(Vec::new());
                        groups.len() - 1
                    });
                groups[id].push(rect);
            }
            None => passed.push(chunk),
        }
    }

    let mut out = Vec::with_capacity(input.len());
    out.extend_from_slice(&[0; 4]);
    let mut merged = 0;
    for group in &mut groups {
        merge(group, smooth, slack);
        merged += group.len();
        for rect in group.iter() {
            write_rect(&mut out, rect);
        }
    }
    for chunk in &passed {
        out.extend_from_slice(chunk);
    }
    let count = ((out.len() - 4) / TRIANGLE) as u32;
    out[..4].copy_from_slice(&count.to_le_bytes());

    let stats = Stats {
        quads_in: body.len().div_ceil(QUAD),
        quads_out: merged + passed.len(),
        passed: passed.len(),
    };
    Ok((out, stats))
}

fn run(args: &[String]) -> Result<(), String> {
    const USAGE: &str = "usage: lighten IN.bin OUT.bin [--smooth DEGREES] [--uv CELLS]";
    if args.len() < 2 || args.len() % 2 != 0 {
        return Err(USAGE.into());
    }
    let (input, output) = (&args[0], &args[1]);
    let mut degrees = 0.0f64;
    // How far, in uv units, the drawing of two neighbours may be from continuing exactly.
    let mut slack = 0.0f64;
    for pair in args[2..].chunks(2) {
        let value: f64 = pair[1].parse().map_err(|_| format!("bad number: {}", pair[1]))?;
        match pair[0].as_str() {
            "--smooth" if (0.0..=180.0).contains(&value) => degrees = value,
            "--smooth" => return Err("the angle must be between 0 and 180".into()),
            "--uv" if value >= 0.0 => slack = value,
            _ => return Err(USAGE.into()),
        }
    }
    let start = Instant::now();
    let data = std::fs::read(input).map_err(|e| format!("{input}: {e}"))?;
    let (out, stats) = lighten(&data, degrees, slack).map_err(|e| format!("{input}: {e}"))?;
    std::fs::write(output, out).map_err(|e| format!("{output}: {e}"))?;
    println!(
        "quads {} -> {}, passed {}, {} ms",
        stats.quads_in,
        stats.quads_out,
        stats.passed,
        start.elapsed().as_millis()
    );
    Ok(())
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match run(&args) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("lighten: {e}");
            ExitCode::FAILURE
        }
    }
}
