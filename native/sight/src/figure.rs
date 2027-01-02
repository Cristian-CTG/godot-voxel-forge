//! The figure apart from its background, and what is read in it. A port of _figure, _profile, _bands and _tones of studio.gd:
//! same order of operations and same widths of numbers (GDScript's float is f64; Vector3 and Color are f32).

use crate::pic::{self, Pic};
use std::collections::HashMap;

const READ: usize = 420; // height at which a picture is read: enough for proportions

/// Left, top, width and height, as Godot's Rect2i: the end is not inside
#[derive(Clone, Copy)]
pub struct Rect {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
}
impl Rect {
    pub fn end(&self) -> (i64, i64) {
        (self.x + self.w, self.y + self.h)
    }
    fn grow(&self, n: i64) -> Rect {
        Rect { x: self.x - n, y: self.y - n, w: self.w + 2 * n, h: self.h + 2 * n }
    }
    fn meets(&self, o: &Rect) -> bool {
        self.x < o.end().0 && self.end().0 > o.x && self.y < o.end().1 && self.end().1 > o.y
    }
    fn merge(&self, o: &Rect) -> Rect {
        let (x, y) = (self.x.min(o.x), self.y.min(o.y));
        Rect { x, y, w: self.end().0.max(o.end().0) - x, h: self.end().1.max(o.end().1) - y }
    }
    pub fn clip(&self, w: i64, h: i64) -> Rect {
        let (x, y) = (self.x.max(0), self.y.max(0));
        Rect { x, y, w: (self.end().0.min(w) - x).max(0), h: (self.end().1.min(h) - y).max(0) }
    }
}

pub struct Figure {
    pub image: Pic, // small, RGBA
    pub mask: Vec<u8>,
    pub w: usize,
    pub h: usize,
    pub box_: Rect,
    pub count: usize,
    pub holes: usize,
}

pub struct Ask {
    pub crop: Option<[f64; 4]>,
    pub limit: f64,
    pub figure: i64,
}

struct Bit {
    n: usize,
    box_: Rect,
    id: u32,
}

fn dist(d: &[u8], a: usize, b: usize) -> i32 {
    (0..3).map(|c| (i32::from(d[a + c]) - i32::from(d[b + c])).abs()).sum()
}

fn around(j: usize, w: usize, n: usize) -> [Option<usize>; 4] {
    [
        (j % w > 0).then(|| j - 1),
        (j % w < w - 1).then(|| j + 1),
        j.checked_sub(w),
        Some(j + w).filter(|m| *m < n),
    ]
}

fn cut(im: Pic, c: [f64; 4]) -> Result<Pic, String> {
    let (iw, ih) = (im.w as f64, im.h as f64);
    let (x, y) = ((c[0] * iw) as i64, (c[1] * ih) as i64);
    let (w, h) = ((((c[2] - c[0]) * iw) as i64).max(8), (((c[3] - c[1]) * ih) as i64).max(8));
    pic::fits(w as u64, h as u64).map_err(|e| format!("crop: {e}"))?;
    Ok(im.region(x, y, w as usize, h as usize))
}

/// The background goes in from the edges while the colour changes little by little. A soft shadow is crossed, a border stops it
fn flood(d: &[u8], w: usize, h: usize, step: f64, back: &mut [u8]) {
    let n = w * h;
    let mut edge = [0i64; 3];
    let mut many = 0i64;
    let mut add = |i: usize| {
        for c in 0..3 {
            edge[c] += i64::from(d[i * 4 + c]);
        }
        many += 1;
    };
    let ends: Vec<usize> = (0..w).flat_map(|x| [x, (h - 1) * w + x]).chain((0..h).flat_map(|y| [y * w, y * w + w - 1])).collect();
    ends.iter().for_each(|&i| add(i));
    let edge = edge.map(|v| (v / many) as i32);
    let mut todo = ends;
    for &i in &todo {
        back[i] = 1;
    }
    while !todo.is_empty() {
        let mut next = vec![];
        for &i in &todo {
            for j in around(i, w, n).into_iter().flatten() {
                if back[j] != 0 {
                    continue;
                }
                let (a, b) = (i * 4, j * 4);
                if f64::from(dist(d, a, b)) > step {
                    continue;
                }
                let r = i32::from(d[b]) - edge[0];
                let g = i32::from(d[b + 1]) - edge[1];
                let l = i32::from(d[b + 2]) - edge[2];
                let tint = (r - g).abs().max((g - l).abs().max((r - l).abs())); // another hue is not background, however softly it starts
                if tint > 34 || (r + g + l).abs() > 330 {
                    continue;
                }
                back[j] = 1;
                next.push(j);
            }
        }
        todo = next;
    }
}

/// The border of a shadow and the horizon stay as thin lines: their colour is between those of the background at both sides
fn thin_lines(d: &[u8], w: usize, h: usize, back: &mut [u8]) {
    let (wi, hi) = (w as i64, h as i64);
    let inside = |x: i64, y: i64| x >= 0 && y >= 0 && x < wi && y < hi;
    for _ in 0..2 {
        let mut gone = vec![];
        for y in 0..hi {
            for x in 0..wi {
                let i = (y * wi + x) as usize;
                if back[i] != 0 {
                    continue;
                }
                for way in [(1i64, 0i64), (0, 1), (1, 1), (1, -1)] {
                    let mut ends = [0usize; 2];
                    let mut found = 0;
                    for side in [-1i64, 1] {
                        for far in 1..8 {
                            let (mut qx, mut qy) = (x + way.0 * side * far, y + way.1 * side * far);
                            if !inside(qx, qy) {
                                break;
                            }
                            if back[(qy * wi + qx) as usize] != 0 {
                                let (dx, dy) = (qx + way.0 * side, qy + way.1 * side);
                                if inside(dx, dy) && back[(dy * wi + dx) as usize] != 0 {
                                    (qx, qy) = (dx, dy);
                                }
                                ends[found] = (qy * wi + qx) as usize * 4;
                                found += 1;
                                break;
                            }
                        }
                        if found == 0 {
                            break;
                        }
                    }
                    if found < 2 {
                        continue;
                    }
                    let between = (0..3).all(|c| {
                        let p = i32::from(d[i * 4 + c]);
                        let (a, b) = (i32::from(d[ends[0] + c]), i32::from(d[ends[1] + c]));
                        p >= a.min(b) - 7 && p <= a.max(b) + 7
                    });
                    if between {
                        gone.push(i);
                        break;
                    }
                }
            }
        }
        for i in gone {
            back[i] = 1;
        }
    }
}

/// What shows through (between legs, inside a handle) has the colour of the background next to the figure and is flat
fn openings(d: &[u8], w: usize, h: usize, back: &mut [u8]) -> usize {
    let n = w * h;
    let mut holes = 0;
    let mut seen = vec![0u8; n];
    let mut near: HashMap<i64, [i64; 4]> = HashMap::new(); // colour of the background, by blocks
    for i in 0..n {
        if back[i] == 0 {
            continue;
        }
        let q = near.entry((i / w / 24) as i64 * 1000 + (i % w) as i64 / 24).or_default();
        for c in 0..3 {
            q[c] += i64::from(d[i * 4 + c]);
        }
        q[3] += 1;
    }
    let like = |i: usize| {
        for r in 0..6i64 {
            for a in -r..=r {
                for b in -r..=r {
                    if a.abs().max(b.abs()) != r {
                        continue;
                    }
                    if let Some(q) = near.get(&(((i / w / 24) as i64 + a) * 1000 + (i % w) as i64 / 24 + b)) {
                        if q[3] > 60 {
                            return (0..3).map(|c| (i64::from(d[i * 4 + c]) - q[c] / q[3]).abs()).sum::<i64>() < 14;
                        }
                    }
                }
            }
        }
        false
    };
    for i in 0..n {
        if back[i] != 0 || seen[i] != 0 || !(i % 3 == 0 && like(i)) {
            continue;
        }
        seen[i] = 1;
        let mut all = vec![i];
        let mut at = 0;
        while at < all.len() {
            let j = all[at];
            at += 1;
            for m in around(j, w, n).into_iter().flatten() {
                if back[m] != 0 || seen[m] != 0 || dist(d, m * 4, i * 4) > 14 {
                    continue;
                }
                seen[m] = 1;
                all.push(m);
            }
        }
        if all.len() as f64 > n as f64 * 0.0008 {
            holes += 1;
            for j in all {
                back[j] = 1;
            }
        }
    }
    holes
}

pub fn figure(im: Pic, ask: &Ask) -> Result<Figure, String> {
    let im = match ask.crop {
        Some(c) => cut(im, c)?,
        None => im,
    };
    let k = f64::min(1.0, READ as f64 / im.h.max(im.w * 2 / 3) as f64);
    let (w, h) = (((im.w as f64 * k) as usize).max(8), ((im.h as f64 * k) as usize).max(8));
    let im = pic::lanczos(&im, w, h);
    let d = &im.d;
    let n = w * h;
    let mut back = vec![0u8; n]; // 1: background
    let mut holes = 0;
    if d.chunks_exact(4).any(|p| p[3] < 20) {
        for i in 0..n {
            back[i] = u8::from(d[i * 4 + 3] < 128);
        }
    } else {
        flood(d, w, h, ask.limit, &mut back);
        thin_lines(d, w, h, &mut back);
        holes = openings(d, w, h, &mut back);
    }
    // pieces left, largest first
    let mut label = vec![0u32; n];
    let mut bits: Vec<Bit> = vec![];
    for i in 0..n {
        if back[i] != 0 || label[i] != 0 {
            continue;
        }
        let id = bits.len() as u32 + 1;
        label[i] = id;
        let mut line = vec![i];
        let mut count = 0;
        let (mut x0, mut y0) = ((i % w) as i64, (i / w) as i64);
        let (mut x1, mut y1) = (x0 + 1, y0 + 1); // Rect2i(x, y, 1, 1), then expanded to points
        while !line.is_empty() {
            let mut next = vec![];
            for &j in &line {
                count += 1;
                let (x, y) = ((j % w) as i64, (j / w) as i64);
                (x0, y0, x1, y1) = (x0.min(x), y0.min(y), x1.max(x), y1.max(y));
                for m in around(j, w, n).into_iter().flatten() {
                    if back[m] == 0 && label[m] == 0 {
                        label[m] = id;
                        next.push(m);
                    }
                }
            }
            line = next;
        }
        bits.push(Bit { n: count, box_: Rect { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }, id });
    }
    bits.retain(|q| q.n as f64 > n as f64 * 0.0006);
    if bits.is_empty() {
        return Err("No figure was found against the background. Use a picture with a plain background, or crop".into());
    }
    bits.sort_by_key(|q| std::cmp::Reverse(q.n));
    let (tall, most) = (bits[0].box_.h, bits[0].n);
    let mut figs: Vec<&Bit> = bits.iter().filter(|q| q.box_.h as f64 > tall as f64 * 0.45 && q.n as f64 > most as f64 * 0.15).collect();
    figs.sort_by_key(|q| q.box_.x);
    if ask.figure > figs.len() as i64 {
        return Err(format!("There are {} figures, and number {} was asked for", figs.len(), ask.figure));
    }
    let mut keep = vec![false; label.iter().max().map_or(1, |m| *m as usize + 1)];
    if ask.figure > 0 {
        keep[figs[ask.figure as usize - 1].id as usize] = true;
    } else if figs.len() > 1 {
        keep[figs[0].id as usize] = true;
    } else {
        let reach = bits[0].box_.grow((h as f64 * 0.06) as i64); // small loose parts next to it are also its own
        for q in &bits {
            if q.box_.meets(&reach) {
                keep[q.id as usize] = true;
            }
        }
    }
    let mut all = Rect { x: 0, y: 0, w: 0, h: 0 };
    for q in bits.iter().filter(|q| keep[q.id as usize]) {
        all = if all.w == 0 && all.h == 0 { q.box_ } else { all.merge(&q.box_) };
    }
    let mask = label.iter().map(|l| u8::from(keep[*l as usize])).collect();
    let box_ = Rect { x: all.x, y: all.y, w: all.w + 1, h: all.h + 1 }.clip(w as i64, h as i64);
    let count = figs.len();
    Ok(Figure { image: im, mask, w, h, box_, count, holes })
}

/// [left, right] by height, from the ground up, in units of the height, x from the middle
pub fn profile(mask: &[u8], w: usize, b: Rect) -> Vec<[f64; 2]> {
    let tall = b.h as f64;
    let mid = b.x as f64 + b.w as f64 * 0.5;
    let mut rows: Vec<[f64; 2]> = vec![];
    for y in (b.y..b.end().1).rev() {
        let mut span = None;
        for x in b.x..b.end().0 {
            if mask[y as usize * w + x as usize] != 0 {
                span = Some((span.map_or(x, |(a, _)| a), x));
            }
        }
        rows.push(match span {
            Some((a, z)) => [(a as f64 - mid) / tall, ((z + 1) as f64 - mid) / tall],
            None => rows.last().copied().unwrap_or([0.0, 0.0]),
        });
    }
    rows
}

/// [from, to, left, right]: joins neighbouring rows, always the two most alike, until there are few
pub fn bands(rows: &[[f64; 2]], many: usize) -> Vec<(usize, usize, f64, f64)> {
    let size = (rows.len() / 70).max(1);
    let mut out: Vec<(usize, usize, f64, f64)> = rows
        .chunks(size)
        .enumerate()
        .map(|(i, q)| {
            let (mut l, mut r) = (0.0, 0.0);
            for p in q {
                l += p[0] / q.len() as f64;
                r += p[1] / q.len() as f64;
            }
            (i * size, i * size + q.len(), l, r)
        })
        .collect();
    while out.len() > 2 {
        let mut best = f64::INFINITY;
        let mut at = 0;
        for i in 0..out.len() - 1 {
            let (a, b) = (out[i], out[i + 1]);
            let (na, nb) = ((a.1 - a.0) as f64, (b.1 - b.0) as f64);
            let cost = ((a.2 - b.2).abs() + (a.3 - b.3).abs()) * na * nb / (na + nb);
            if cost < best {
                best = cost;
                at = i;
            }
        }
        if out.len() <= many && best > rows.len() as f64 * 0.0009 {
            break;
        }
        let (a, b) = (out[at], out[at + 1]);
        let t = (a.1 - a.0) as f64 / (b.1 - a.0) as f64;
        out[at] = (a.0, b.1, b.2 + (a.2 - b.2) * t, b.3 + (a.3 - b.3) * t);
        out.remove(at + 1);
    }
    out
}

pub struct Tone {
    pub c: [f32; 3],
    pub share: f64,
    pub box_: [f64; 4], // x from-to from the middle, height from-to, in units of the height
}

fn apart(a: [f32; 3], b: [f32; 3]) -> f32 {
    let d = [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
}

/// The main colours of the figure and where each one is
pub fn tones(f: &Figure) -> Vec<Tone> {
    let (d, b, w, h) = (&f.image.d, f.box_, f.w as i64, f.h as i64);
    let mut pts: Vec<([f32; 3], i64, i64)> = vec![];
    for y in (b.y.max(2)..(h - 2).min(b.end().1)).step_by(3) {
        for x in (b.x.max(2)..(w - 2).min(b.end().0)).step_by(3) {
            let o = y * w + x;
            if [o, o - 2, o + 2, o - 2 * w, o + 2 * w].iter().any(|&i| f.mask[i as usize] == 0) {
                continue; // the border mixes with the background
            }
            let i = o as usize * 4;
            pts.push(([f32::from(d[i]) / 255.0, f32::from(d[i + 1]) / 255.0, f32::from(d[i + 2]) / 255.0], x, y));
        }
    }
    if pts.is_empty() {
        return vec![];
    }
    let mut mid = vec![pts[pts.len() / 2].0];
    while mid.len() < 7 {
        // each new colour is the one furthest from those already there
        let mut far = pts[0].0;
        let mut most = -1.0f32;
        for p in pts.iter().step_by(3) {
            let near = mid.iter().fold(f32::INFINITY, |n, m| n.min(apart(*m, p.0)));
            if near > most {
                most = near;
                far = p.0;
            }
        }
        mid.push(far);
    }
    let mut sets: Vec<Vec<usize>> = vec![];
    for _ in 0..8 {
        sets = vec![vec![]; mid.len()];
        for (k, p) in pts.iter().enumerate() {
            let mut best = 0;
            for i in 0..mid.len() {
                if apart(mid[i], p.0) < apart(mid[best], p.0) {
                    best = i;
                }
            }
            sets[best].push(k);
        }
        for i in 0..mid.len() {
            if !sets[i].is_empty() {
                let mut sum = [0f32; 3];
                for &k in &sets[i] {
                    for c in 0..3 {
                        sum[c] += pts[k].0[c];
                    }
                }
                mid[i] = sum.map(|v| v / sets[i].len() as f32);
            }
        }
    }
    for i in 0..mid.len() {
        for j in 0..i {
            if !sets[i].is_empty() && !sets[j].is_empty() && apart(mid[i], mid[j]).sqrt() < 0.11 {
                // light and shadow of the same colour
                let (ni, nj) = (sets[i].len() as f32, sets[j].len() as f32);
                let all = (sets[i].len() + sets[j].len()) as f32;
                for c in 0..3 {
                    mid[j][c] = (mid[j][c] * nj + mid[i][c] * ni) / all;
                }
                let mut gone = std::mem::take(&mut sets[i]);
                sets[j].append(&mut gone);
            }
        }
    }
    let tall = b.h as f64;
    let c = b.x as f64 + b.w as f64 * 0.5;
    let mut out = vec![];
    for (i, q) in sets.iter().enumerate() {
        if q.is_empty() || (q.len() as f64) < pts.len() as f64 * 0.015 {
            continue;
        }
        let mut xs: Vec<i64> = q.iter().map(|&k| pts[k].1).collect();
        let mut ys: Vec<i64> = q.iter().map(|&k| pts[k].2).collect();
        xs.sort_unstable();
        ys.sort_unstable();
        let a = (q.len() as f64 * 0.04) as usize; // without the few that are far away
        let z = q.len() - 1 - a;
        let bottom = b.end().1;
        out.push(Tone { c: mid[i], share: q.len() as f64 / pts.len() as f64, box_: [(xs[a] as f64 - c) / tall, (xs[z] as f64 - c) / tall, (bottom - ys[z]) as f64 / tall, (bottom - ys[a]) as f64 / tall] });
    }
    out.sort_by(|p, q| q.share.total_cmp(&p.share));
    out
}
