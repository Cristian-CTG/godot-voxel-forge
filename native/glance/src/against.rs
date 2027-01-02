//! The outline of a piece against a reference, as `_compare` and `_match_one` of studio/studio.gd do it: same numbers without Godot.
//! The figure of the reference comes in the file of `sight figure` (one line of JSON, the mask and the small picture).

use crate::draw::{self, Camera, How, Shot};
use crate::ink::light;
use crate::json::{quote, Json};
use crate::maths::*;
use crate::pose::{Body, Pose, Tri};
use crate::sheet::{self, Tile};

const RED: [u8; 4] = [242, 56, 46, 255];
const BLUE: [u8; 4] = [51, 140, 255, 255];
const BOTH: [u8; 4] = [158, 166, 173, 255];
const EMPTY: [u8; 4] = [48, 52, 57, 255];

struct Figure {
    w: usize,
    h: usize,
    bx: [usize; 4], // left, top, width, height
    mask: Vec<bool>,
    rgba: Vec<u8>,
}

fn figure(path: &str) -> Result<Figure, String> {
    let b = std::fs::read(path).map_err(|e| format!("{path}: {e}"))?;
    let end = b.iter().position(|c| *c == b'\n').ok_or("the file of the figure is wrong")?;
    let head = crate::json::parse(std::str::from_utf8(&b[..end]).map_err(|e| e.to_string())?)?;
    let w = head.need("w")?.num()? as usize;
    let h = head.need("h")?.num()? as usize;
    let l = head.need("box")?.list()?.iter().map(|v| v.num().map(|v| v.max(0.0) as usize)).collect::<Result<Vec<_>, _>>()?;
    let bx: [usize; 4] = l.try_into().map_err(|_| "the file of the figure is wrong")?;
    let n = w.checked_mul(h).filter(|n| *n > 0 && *n < 1 << 26).ok_or("the file of the figure is wrong")?;
    let rest = &b[end + 1..];
    if rest.len() < n * 5 || bx[0] + bx[2] > w || bx[1] + bx[3] > h || bx[2] == 0 || bx[3] == 0 {
        return Err("the file of the figure is cut short, or nothing was found in it".into());
    }
    Ok(Figure { w, h, bx, mask: rest[..n].iter().map(|v| *v > 0).collect(), rgba: rest[n..n * 5].to_vec() })
}

fn solid(rgba: &[u8]) -> Vec<bool> {
    rgba.chunks(4).map(|c| c[3] > 127).collect()
}
/// Left, top, width and height of what is not clear
fn used(mask: &[bool], w: usize) -> Option<[usize; 4]> {
    let (mut a, mut b) = ([usize::MAX; 2], [0; 2]);
    for (i, _) in mask.iter().enumerate().filter(|(_, m)| **m) {
        let p = [i % w, i / w];
        for k in 0..2 {
            a[k] = a[k].min(p[k]);
            b[k] = b[k].max(p[k] + 1);
        }
    }
    (a[0] < b[0]).then(|| [a[0], a[1], b[0] - a[0], b[1] - a[1]])
}
/// Left and right edge by height, from the ground up, in heights of the box and from its middle
fn profile(mask: &[bool], w: usize, [x0, y0, bw, bh]: [usize; 4]) -> Vec<[f64; 2]> {
    let (tall, mid) = (bh as f64, x0 as f64 + bw as f64 * 0.5);
    let mut rows: Vec<[f64; 2]> = vec![];
    for y in (y0..y0 + bh).rev() {
        let mut on = (x0..x0 + bw).filter(|x| mask[y * w + x]);
        let row = match on.next() {
            Some(a) => {
                let b = on.last().unwrap_or(a);
                [(a as f64 - mid) / tall, (b as f64 + 1.0 - mid) / tall]
            }
            None => rows.last().copied().unwrap_or([0.0; 2]),
        };
        rows.push(row);
    }
    rows
}
fn pairs(l: &[[f64; 2]]) -> String {
    format!("[{}]", l.iter().map(|r| format!("[{:.5}, {:.5}]", r[0], r[1])).collect::<Vec<_>>().join(", "))
}

/// A silhouette from around the thing. yaw: degrees to its left; up: above; fov 0: without perspective
#[allow(clippy::too_many_arguments)]
fn around(body: &Body, pose: &Pose, tris: &[Tri], mid: V3, yaw: f32, up: f32, fov: f32, side: usize) -> Vec<u8> {
    let [lo, hi] = draw::limits(pose, tris);
    let r = (dot(sub(hi, lo), sub(hi, lo)).sqrt() * 0.5).max(1e-4);
    let cam = if fov > 0.0 {
        let far = r / (fov.to_radians() * 0.5).sin() * 1.03;
        Camera { flat: false, lens: fov, ..Camera::around(mid, yaw, up, 1.0, far) }
    } else {
        Camera::around(mid, yaw, up, r * 2.06, r * 3.0)
    };
    draw::photos(body, pose, tris, &[Shot { cam, how: How::Id }], side, side).pop().unwrap_or_default()
}

/// A picture made smaller or larger: each place takes the share of the solid pixels under it
fn resize(mask: &[bool], w: usize, [x0, y0, bw, bh]: [usize; 4], to: [usize; 2]) -> Vec<f32> {
    let mut out = vec![0.0; to[0] * to[1]];
    for y in 0..to[1] {
        for x in 0..to[0] {
            let mut sum = 0;
            for k in 0..16 {
                let u = x0 + (((x as f32 + ((k % 4) as f32 + 0.5) / 4.0) / to[0] as f32 * bw as f32) as usize).min(bw - 1);
                let v = y0 + (((y as f32 + ((k / 4) as f32 + 0.5) / 4.0) / to[1] as f32 * bh as f32) as usize).min(bh - 1);
                sum += usize::from(mask[v * w + u]);
            }
            out[y * to[0] + x] = sum as f32 / 16.0;
        }
    }
    out
}

/// The point of view from which the piece looks most like the reference: yaw, up, lens, and another that looks the same
fn find_eye(body: &Body, pose: &Pose, tris: &[Tri], f: &Figure) -> (f32, f32, f32, Option<f32>) {
    const N: usize = 40;
    let [lo, hi] = draw::limits(pose, tris);
    let mid = mul(add(lo, hi), 0.5);
    let want: Vec<bool> = resize(&f.mask, f.w, f.bx, [N, N]).iter().map(|v| *v > 0.5).collect();
    let shape = f.bx[2] as f32 / f.bx[3] as f32;
    let mut best = (-1.0f32, 0.0f32, 0.0f32, 35.0f32);
    let mut first: Vec<(f32, f32)> = vec![];
    for turn in 0..4 {
        let mut tries: Vec<[f32; 3]> = vec![];
        if turn == 0 {
            for yaw in (-180..180).step_by(15) {
                for up in [0.0, 14.0, 28.0, 45.0] {
                    tries.push([yaw as f32, up, 35.0]);
                }
            }
        } else {
            let s = [0.0, 7.0, 3.5, 1.8][turn];
            for a in -1..2 {
                for b in -1..2 {
                    for c in -1..2 {
                        tries.push([best.1 + a as f32 * s, (best.2 + b as f32 * s).clamp(-30.0, 85.0), (best.3 * (1.0 + c as f32 * s * 0.05)).clamp(6.0, 90.0)]);
                    }
                }
            }
        }
        for t in &tries {
            let m = solid(&around(body, pose, tris, mid, t[0], t[1], t[2], 128));
            let Some(u) = used(&m, 128) else { continue };
            if u[2] < 2 || u[3] < 2 { continue }
            let ratio = u[2] as f32 / u[3] as f32 / shape;
            let d = resize(&m, 128, u, [N, N]);
            let (mut both, mut any) = (0, 0);
            for j in 0..N * N {
                let (p, q) = (want[j], d[j] > 0.5);
                both += usize::from(p && q);
                any += usize::from(p || q);
            }
            let score = both as f32 / any.max(1) as f32 * ratio.min(1.0 / ratio);
            if turn == 0 { first.push((score, t[0])) }
            if score > best.0 { best = (score, t[0], t[1], t[2]) }
        }
    }
    // a square box looks the same from several sides
    let top = first.iter().fold(0.0f32, |a, b| a.max(b.0));
    let other = first.iter().filter(|q| q.0 > top - 0.015 && ((q.1 - best.1 + 180.0).rem_euclid(360.0) - 180.0).abs() > 34.4).map(|q| q.1).next_back();
    (best.1, best.2, best.3, other)
}

/// From one of the named views, without a camera
fn view(body: &Body, pose: &Pose, tris: &[Tri], f: &Figure, j: &Json, out: &str) -> Result<String, String> {
    let name = j.need("view")?.text()?;
    let [lo, hi] = draw::limits(pose, tris);
    let mid = mul(add(lo, hi), 0.5);
    let r = (dot(sub(hi, lo), sub(hi, lo)).sqrt() * 0.5).max(1e-4);
    let mut found = None;
    let (yaw, up, fov) = match name {
        "front" => (0.0, 0.0, 0.0),
        "back" => (180.0, 0.0, 0.0),
        "left" => (90.0, 0.0, 0.0),
        "right" => (-90.0, 0.0, 0.0),
        "top" => (0.0, 90.0, 0.0),
        "fit" => {
            let (a, b, c, other) = find_eye(body, pose, tris, f);
            found = Some(format!("[{a:.1}, {b:.1}, {c:.1}, {}]", other.map_or("null".into(), |v| format!("{v:.1}"))));
            (a, b, c)
        }
        _ => return Err("view can be: front, back, left, right, top, fit".into()),
    };
    let fit = name == "fit";
    let [_, _, box_w, box_h] = f.bx;
    let tall = if !fit && name != "top" { f64::from(hi[1] - lo[1]) } else { 1.0 };
    if tall <= 1e-6 {
        return Err("the piece has no height from here: compare it from top".into());
    }
    let (given_tall, given_wide) = (j.given("tall").map_or(Ok(0.0), Json::num)?, j.given("wide").map_or(Ok(0.0), Json::num)?);
    let given = if given_tall > 0.0 { given_tall } else if given_wide > 0.0 { given_wide * box_h as f64 / box_w as f64 } else { 0.0 };
    // same pixels per metre in both if the real height is known; if not, same height
    let ref_tall = if given > 0.0 && !fit { given } else { tall };
    let k = box_h as f64 / ref_tall;
    let high = (k * tall).round().max(1.0) as usize;
    if high > 4000 {
        return Err(format!("the piece is {tall:.2} m tall and the reference {ref_tall:.2} m: too different. Give its real height in tall"));
    }
    // once to know how much of the photo it fills, and again at the size where it fills just what it has to
    let first = used(&solid(&around(body, pose, tris, mid, yaw, up, fov, 700)), 700).ok_or("nothing of the piece is seen from here")?;
    let side = ((high as f64 * 700.0 / first[3] as f64).round() as usize).clamp(8, 4096);
    let shot = solid(&around(body, pose, tris, mid, yaw, up, fov, side));
    let u = used(&shot, side).ok_or("nothing of the piece is seen from here")?;
    let mine_w = ((u[2] as f64 * high as f64 / u[3] as f64).round() as usize).clamp(1, 8000);
    let mine: Vec<bool> = resize(&shot, side, u, [mine_w, high]).iter().map(|v| *v > 127.0 / 255.0).collect();

    let (w, h) = (box_w.max(mine_w) + 40, box_h.max(high) + 30);
    let mut a = vec![false; w * h];
    let mut b = vec![false; w * h];
    for y in 0..box_h {
        for x in 0..box_w {
            a[(h - 15 - box_h + y) * w + (w - box_w) / 2 + x] = f.mask[(f.bx[1] + y) * f.w + f.bx[0] + x];
        }
    }
    for y in 0..high {
        for x in 0..mine_w {
            b[(h - 15 - high + y) * w + (w - mine_w) / 2 + x] = mine[y * mine_w + x];
        }
    }
    // the middle of both boxes may not be the same point of the thing: try a few steps aside
    let (mut best, mut slide) = (-1.0, 0i64);
    let wide = w as i64;
    let mut dx = -wide / 10;
    while dx <= wide / 10 {
        let (mut both, mut any) = (0, 0);
        for y in (0..h).step_by(2) {
            for x in (dx.max(0)..wide.min(wide + dx)).step_by(2) {
                let (p, q) = (a[y * w + x as usize], b[y * w + (x - dx) as usize]);
                both += usize::from(p && q);
                any += usize::from(p || q);
            }
        }
        let score = both as f64 / any.max(1) as f64;
        if score > best {
            (best, slide) = (score, dx);
        }
        dx += 2;
    }
    let mut diff = EMPTY.repeat(w * h);
    let mut moved = vec![false; w * h];
    let (mut both, mut any) = (0, 0);
    for y in 0..h {
        for x in 0..w {
            let s = x as i64 - slide;
            let q = s >= 0 && s < wide && b[y * w + s as usize];
            moved[y * w + x] = q;
            let p = a[y * w + x];
            both += usize::from(p && q);
            any += usize::from(p || q);
            if p || q {
                diff[(y * w + x) * 4..(y * w + x) * 4 + 4].copy_from_slice(if p && q { &BOTH } else if p { &RED } else { &BLUE });
            }
        }
    }
    let score = both as f64 / any.max(1) as f64;

    // the three pictures: the reference, yours with light from the same side, and the difference
    let grow = 12;
    let (x0, y0) = (f.bx[0].saturating_sub(grow), f.bx[1].saturating_sub(grow));
    let (cw, ch) = ((f.bx[0] + box_w + grow).min(f.w) - x0, (f.bx[1] + box_h + grow).min(f.h) - y0);
    let crop: Vec<u8> = (y0..y0 + ch).flat_map(|y| f.rgba[(y * f.w + x0) * 4..(y * f.w + x0 + cw) * 4].to_vec()).collect();
    let cam = {
        let c = if fov > 0.0 { Camera { flat: false, lens: fov, ..Camera::around(mid, yaw, up, 1.0, r / (fov.to_radians() * 0.5).sin() * 1.03) } } else { Camera::around(mid, yaw, up, r * 2.06, r * 3.0) };
        Shot { cam: c, how: How::Studio }
    };
    let photo_side = side.clamp(300, 900);
    let photo = draw::photos(body, pose, tris, &[cam], photo_side, photo_side).pop().unwrap_or_default();
    let p = used(&solid(&photo), photo_side).unwrap_or([0, 0, photo_side, photo_side]);
    let own: Vec<u8> = (p[1]..p[1] + p[3]).flat_map(|y| photo[(y * photo_side + p[0]) * 4..(y * photo_side + p[0] + p[2]) * 4].to_vec()).collect();
    let tile = |rgba, wide, high, name: &str| (Tile { rgba, wide, high, name: name.into(), marks: vec![] }, None);
    let page = sheet::page(&[vec![tile(crop, cw, ch, "reference"), tile(own, p[2], p[3], "yours"), tile(diff, w, h, "difference")]]);
    crate::save(out, &page.rgb, page.wide, page.high)?;

    let pa = profile(&a, w, [0, h - 15 - box_h, w, box_h]);
    let pb = profile(&moved, w, [0, h - 15 - high, w, high]);
    Ok(format!("{{\"ok\": true, \"score\": {score:.5}, \"k\": {k:.6}, \"box\": [{box_w}, {box_h}], \"mine\": [{mine_w}, {high}], \"ref_tall\": {ref_tall:.6}, \"given\": {}, \"found\": {}, \"ref_rows\": {}, \"rows\": {}}}",
        given > 0.0, found.unwrap_or("null".into()), pairs(&pa), pairs(&pb)))
}

/// Would the outline match if all of it were somewhere else, or of another size? shift in pixels, scale, percentage, percentage as it is
fn moved(want: &[bool], mine: &[bool], w: usize, h: usize, z: [usize; 4]) -> Option<([f32; 2], f32, f32, f32)> {
    let inside = |x: f32, y: f32| x >= z[0] as f32 && y >= z[1] as f32 && x < (z[0] + z[2]) as f32 && y < (z[1] + z[3]) as f32 && (x as usize) < w && (y as usize) < h;
    let (mut area, mut a, mut b) = (0usize, [0.0f32; 2], [0.0f32; 2]);
    for y in (z[1]..z[1] + z[3]).step_by(3) {
        for x in (z[0]..z[0] + z[2]).step_by(3) {
            if want[y * w + x] {
                area += 1;
                a = [a[0] + x as f32, a[1] + y as f32];
            }
        }
    }
    let mut own: Vec<[f32; 2]> = vec![];
    for y in (0..h).step_by(3) {
        for x in (0..w).step_by(3) {
            if mine[y * w + x] {
                own.push([x as f32, y as f32]);
                b = [b[0] + x as f32, b[1] + y as f32];
            }
        }
    }
    if area < 40 || own.len() < 40 {
        return None;
    }
    let a = [a[0] / area as f32, a[1] / area as f32];
    let b = [b[0] / own.len() as f32, b[1] / own.len() as f32];
    let (mut now, mut here) = (0, 0); // only what falls in the zone counts: with a piece that goes on outside of it, the rest would push
    for p in &own {
        if inside(p[0], p[1]) {
            here += 1;
            now += usize::from(want[p[1] as usize * w + p[0] as usize]);
        }
    }
    let cut = (here as f32) < own.len() as f32 * 0.97;
    let was = 100.0 * now as f32 / (area + here - now).max(1) as f32;
    let (mut best, mut near) = (([0.0f32; 2], 1.0f32, 0.0f32), if cut { ([0.0f32; 2], 1.0f32) } else { ([a[0] - b[0], a[1] - b[1]], (area as f32 / own.len() as f32).sqrt()) });
    for step in [6.0f32, 3.0] {
        let from = near;
        let k = if step > 4.0 { 0.06 } else { 0.03 };
        let scales = if cut { vec![1.0] } else { vec![from.1 * (1.0 - k), from.1, from.1 * (1.0 + k)] };
        for s in scales {
            for j in -2..3 {
                for i in -2..3 {
                    let d = [from.0[0] + i as f32 * step * h as f32 / 400.0, from.0[1] + j as f32 * step * h as f32 / 400.0];
                    let (mut both, mut within) = (0, 0);
                    for p in &own {
                        let q = [((p[0] - b[0]) * s + b[0] + d[0]).trunc(), ((p[1] - b[1]) * s + b[1] + d[1]).trunc()];
                        if inside(q[0], q[1]) {
                            within += 1;
                            both += usize::from(want[q[1] as usize * w + q[0] as usize]);
                        }
                    }
                    let (both, within) = (both as f32, within as f32);
                    let t = 100.0 * both * s * s / (area as f32 + within * s * s - both * s * s);
                    if t > best.2 {
                        best = (d, s, t);
                        near = (d, s);
                    }
                }
            }
        }
    }
    Some((best.0, best.1, best.2, was))
}

type Rows = Vec<Vec<(Tile, Option<Camera>)>>;

/// Through the camera of a reference: the outline, and the edges of the piece drawn over the picture
fn through(body: &Body, pose: &Pose, tris: &[Tri], j: &Json, rows: &mut Rows) -> Result<String, String> {
    let f = figure(j.need("figure")?.text()?)?;
    let mut cam = crate::camera(j.need("cam")?)?;
    let (w, h) = (f.w, f.h);
    let full = j.need("full")?.list()?.iter().map(|v| v.num()).collect::<Result<Vec<_>, _>>()?;
    let scale = j.need("pixels_per_metre")?.num()? as f32;
    if full.len() != 2 || !(full[0] > 0.0 && full[1] > 0.0 && scale > 0.0) {
        return Err("full has the width and height of the picture".into());
    }
    let k = w as f64 / full[0];
    let z = match j.given("zone") {
        Some(l) => {
            let v = l.list()?.iter().map(|v| v.num().map(|v| (v * k).max(0.0) as usize)).collect::<Result<Vec<_>, _>>()?;
            if v.len() != 4 {
                return Err("zone has left, top, right, bottom".into());
            }
            let (x, y) = (v[0].min(w - 1), v[1].min(h - 1));
            [x, y, v[2].saturating_sub(v[0]).clamp(1, w - x), v[3].saturating_sub(v[1]).clamp(1, h - y)]
        }
        None => [0, 0, w, h],
    };
    let shoot = |cam: &Camera, how: How| draw::photos(body, pose, tris, &[Shot { cam: cam.clone(), how }], w, h).pop().unwrap_or_default();
    // where the piece was built does not matter, only its shape: it is moved to where it matches best
    let (mut gone, mut size_off) = ([0.0f32; 2], 1.0f32);
    for turn in 0..4 {
        let Some((shift, s, better, was)) = moved(&f.mask, &solid(&shoot(&cam, How::Id)), w, h, z) else { break };
        if better < was + if turn == 0 { 4.0 } else { 1.0 } {
            break;
        }
        let go = [shift[0] * full[0] as f32 / w as f32 / scale, shift[1] * full[0] as f32 / w as f32 / scale]; // metres, in the plane of the picture
        cam.at = add(sub(cam.at, mul(cam.right, go[0])), mul(cam.up, go[1]));
        gone = [gone[0] + go[0], gone[1] + go[1]];
        if cam.flat && (s - 1.0).abs() > 0.015 {
            size_off *= s;
            cam.lens /= s;
        }
    }
    let ids = shoot(&cam, How::Id);
    let normals = shoot(&cam, How::Normal);
    let mine = solid(&ids);
    let lin = light();
    let tone = |i: usize| [lin[f.rgba[i * 4] as usize], lin[f.rgba[i * 4 + 1] as usize], lin[f.rgba[i * 4 + 2] as usize]];
    let (mut back, mut many) = ([0.0f32; 3], 0);
    for i in (0..w * h).step_by(7).filter(|i| !f.mask[*i]) {
        back = add(back, tone(i));
        many += 1;
    }
    let back = mul(back, 1.0 / many.max(1) as f32).map(|v| v.max(0.004));
    let (mut both, mut any, mut shade) = (0, 0, 0);
    let cell = (h / 40).max(5);
    let mut cells: std::collections::BTreeMap<(usize, usize, u8), (usize, usize, usize)> = Default::default(); // cell and kind: how many, sum of x and y
    let mut map = EMPTY.repeat(w * h);
    for i in (0..w * h).filter(|i| f.mask[*i]) {
        map[i * 4..i * 4 + 4].copy_from_slice(&[92, 97, 105, 255]);
    }
    for y in (z[1]..z[1] + z[3]).step_by(2) {
        for x in (z[0]..z[0] + z[2]).step_by(2) {
            let i = y * w + x;
            let (r, m) = (f.mask[i], mine[i]);
            if !r && !m {
                continue;
            }
            if r == m {
                both += 1;
                any += 1;
                continue;
            }
            // two pixels of border belong to nobody: blur, compression
            let close = (0..25).any(|n| {
                let j = (y + n / 5).saturating_sub(2).min(h - 1) * w + (x + n % 5).saturating_sub(2).min(w - 1);
                if r { mine[j] } else { f.mask[j] }
            });
            if close {
                continue;
            }
            if r {
                let t: [f32; 3] = std::array::from_fn(|c| tone(i)[c] / back[c]);
                let mean = (t[0] + t[1] + t[2]) / 3.0;
                if mean > 0.2 && mean < 0.97 && t.iter().all(|v| (v - mean).abs() < 0.09 * mean + 0.02) {
                    shade += 1;
                    continue;
                }
            }
            any += 1;
            let e = cells.entry((x / cell, y / cell, u8::from(!r))).or_default();
            *e = (e.0 + 1, e.1 + x, e.2 + y);
            for p in [i, i + 1, i + w, i + w + 1] {
                if p < w * h {
                    map[p * 4..p * 4 + 4].copy_from_slice(if r { &RED } else { &BLUE });
                }
            }
        }
    }
    let score = both as f64 / any.max(1) as f64;
    // the edges of the piece over the reference, made dim
    let mut over: Vec<u8> = f.rgba.chunks(4).flat_map(|c| [30 + c[0] / 5 * 3, 30 + c[1] / 5 * 3, 30 + c[2] / 5 * 3, 255]).collect();
    for y in 0..h - 1 {
        for x in 0..w - 1 {
            let i = (y * w + x) * 4;
            let edge = [i + 4, i + w * 4].iter().any(|j| {
                let d = |l: &[u8], c: usize| l[i + c].abs_diff(l[*j + c]) as usize;
                d(&ids, 0) + d(&ids, 1) + d(&ids, 3) > 3 || d(&normals, 0) + d(&normals, 1) + d(&normals, 2) > 36
            });
            if edge {
                over[i..i + 4].copy_from_slice(&[0, 255, 210, 255]);
            }
        }
    }
    let studio = shoot(&cam, How::Studio);
    let tile = |rgba, name: &str| (Tile { rgba, wide: w, high: h, name: name.into(), marks: vec![] }, None);
    rows.push(vec![tile(f.rgba.clone(), "reference"), tile(studio, "yours, same camera")]);
    rows.push(vec![tile(over, "your edges on the reference"), tile(map, "red missing, blue too much")]);
    // the zones that differ most: cells side by side of the same kind are one
    let mut left: Vec<_> = cells.into_iter().collect();
    let mut zones: Vec<(usize, usize, usize, u8)> = vec![];
    while let Some((first, v)) = left.pop() {
        let (mut sum, mut todo) = ((v.0, v.1, v.2), vec![first]);
        while let Some(at) = todo.pop() {
            let mut i = 0;
            while i < left.len() {
                let c = left[i].0;
                if c.2 == at.2 && c.0.abs_diff(at.0) <= 1 && c.1.abs_diff(at.1) <= 1 {
                    let (c, v) = left.swap_remove(i);
                    sum = (sum.0 + v.0, sum.1 + v.1, sum.2 + v.2);
                    todo.push(c);
                } else {
                    i += 1;
                }
            }
        }
        zones.push((sum.0, sum.1 / sum.0, sum.2 / sum.0, first.2));
    }
    zones.sort_by_key(|z| std::cmp::Reverse(z.0));
    let list: Vec<String> = zones.iter().take(8).filter(|z| z.0 >= 6).map(|z| format!("{{\"at\": [{:.0}, {:.0}], \"kind\": {}, \"share\": {:.4}}}", z.1 as f64 / k, z.2 as f64 / k, quote(if z.3 == 0 { "missing" } else { "extra" }), z.0 as f64 / any.max(1) as f64)).collect();
    Ok(format!("{{\"ok\": true, \"score\": {score:.5}, \"moved\": {:.4}, \"size_off\": {size_off:.4}, \"shade\": {}, \"zones\": [{}]}}", gone[0].hypot(gone[1]), shade as f64 > (both + any) as f64 * 0.005, list.join(", ")))
}

/// With refs, each reference through its own camera. With view, one outline from there
pub fn answer(body: &Body, pose: &Pose, tris: &[Tri], j: &Json) -> Result<String, String> {
    let out = j.need("out")?.text()?;
    let Some(refs) = j.given("refs") else { return view(body, pose, tris, &figure(j.need("figure")?.text()?)?, j, out) };
    let mut rows: Rows = vec![];
    let said = refs.list()?.iter().map(|r| through(body, pose, tris, r, &mut rows)).collect::<Result<Vec<_>, _>>()?;
    let page = sheet::page(&rows);
    crate::save(out, &page.rgb, page.wide, page.high)?;
    Ok(format!("{{\"ok\": true, \"refs\": [{}]}}", said.join(", ")))
}

/// The mesh in the file that native/voxelize reads (its SPEC.md), as studio.gd writes it from Godot
pub fn mesh(body: &Body, pose: &Pose, tris: &[Tri], j: &Json) -> Result<usize, String> {
    let into = j.need("into")?.text()?;
    let cubes = j.need("cubes")?.num()? as f32;
    let colours = j.need("colours")?.num()? as u32;
    let mirror = matches!(j.get("mirror"), Some(Json::Bool(true)));
    let (s, c) = (j.given("turn").map_or(Ok(0.0), Json::num)? as f32).to_radians().sin_cos();
    let mut looks: Vec<u32> = tris.iter().map(|t| t.look).collect();
    looks.sort_unstable();
    looks.dedup();
    let mut out = b"VXM1".to_vec();
    let int = |out: &mut Vec<u8>, v: usize| out.extend((v as u32).to_le_bytes());
    let float = |out: &mut Vec<u8>, v: f32| out.extend(v.to_le_bytes());
    float(&mut out, cubes);
    for v in [colours as usize, usize::from(mirror), looks.len()] {
        int(&mut out, v);
    }
    let eye = |v: f32| if v <= 0.003_130_8 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 };
    for l in &looks {
        let k = &body.file.looks[*l as usize];
        let picture = k.paint.as_ref().map(|p| &body.file.pictures[p.picture]);
        int(&mut out, picture.map_or(0, |p| p.wide));
        int(&mut out, picture.map_or(0, |p| p.high));
        int(&mut out, usize::from(picture.is_some() && k.clear != crate::glb::Clear::No));
        for v in 0..3 {
            float(&mut out, eye(k.base[v].clamp(0.0, 1.0)));
        }
        if let Some(p) = picture {
            out.extend(&p.rgba);
        }
    }
    int(&mut out, looks.len());
    for (n, l) in looks.iter().enumerate() {
        let mine: Vec<&Tri> = tris.iter().filter(|t| t.look == *l).collect();
        let inks = !body.colour.is_empty() && body.file.looks[*l as usize].toon.is_none();
        for v in [n, mine.len() * 3, 0, 1, if inks { 2 } else { 0 }] {
            int(&mut out, v);
        }
        let corners = || mine.iter().flat_map(|t| t.c).map(|c| c as usize);
        for i in corners() {
            let p = pose.at[i];
            for v in [p[0] * c + p[2] * s, p[1], p[2] * c - p[0] * s] {
                float(&mut out, v);
            }
        }
        for i in corners() {
            float(&mut out, body.uv[i][0][0]);
            float(&mut out, body.uv[i][0][1]);
        }
        if inks {
            for i in corners() {
                body.colour[i].iter().for_each(|v| float(&mut out, *v));
            }
        }
    }
    std::fs::write(into, out).map_err(|e| format!("{into}: {e}"))?;
    Ok(tris.len())
}
