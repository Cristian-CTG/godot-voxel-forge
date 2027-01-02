//! simplify: a piece of many cubes becomes a few boxes with one small drawing.
//! `simplify ask.json` does the same as studio/simplify.py, and gives the same result; what it reads and writes is in SPEC.md.

mod faces;
mod json;
mod png;
mod search;

use faces::{Face, Ink};
use json::{parse, quote, Json};
use search::{search, Cell, Found, Part, Span};
use std::fmt::Write;
use std::process::ExitCode;

const COUNTS: [usize; 9] = [15, 25, 40, 60, 90, 130, 180, 250, 350];
const ROOM: usize = 512; // cells that fit on each side of the middle
const PLACES: usize = 3_000_000; // of the block of one part, which is kept in memory
const WORK: f64 = 1.5e10; // of the search of one part, about its places times the area of its front. Some 20 s
const PIECE: f64 = 6e10; // of all the parts

pub fn other_side(b: &Span) -> Span {
    [-b[1], -b[0], b[2], b[3], b[4], b[5]]
}

fn read_part(d: &Json) -> Result<Part, String> {
    let (mut cells, mut ink): (Vec<Cell>, Vec<[u32; 6]>) = (vec![], vec![]);
    for c in d.need("cells")?.list()? {
        let c = c.list()?.iter().map(Json::num).collect::<Result<Vec<_>, _>>()?;
        if c.len() != 10 {
            return Err("a cell has ten numbers".into());
        }
        if c[..3].iter().any(|v| v.abs() > 4096.0) {
            return Err("a cell is too far from the middle".into());
        }
        cells.push(std::array::from_fn(|i| c[i] as i64));
        ink.push(std::array::from_fn(|i| c[4 + i] as u32));
    }
    if cells.is_empty() {
        return Err("a part has no cells".into());
    }
    let half = d.need("grain")?.num()? < 1.0;
    let mut moved = [1.0, 1.0, 1.0, 0.0, 0.0, 0.0];
    if let Some(l) = d.given("move") {
        let l = l.list()?;
        if l.len() != 6 {
            return Err("move has six numbers".into());
        }
        for (a, b) in moved.iter_mut().zip(l) {
            *a = b.num()?;
        }
    }
    Ok(Part {
        name: d.need("name")?.text()?.to_string(),
        size: d.need("size")?.num()?,
        key: cells.iter().copied().collect(),
        cells,
        ink,
        half,
        off: if half { [0.0; 3] } else { [-0.5, 0.0, -0.5] },
        moved,
        frame: d.given("frame").map_or(Ok(0.0), Json::num)?,
        mirror: false,
        twin: None,
    })
}

/// Which halves are equal, and which part is the other side of another
fn pair(parts: &mut [Part]) {
    for i in 0..parts.len() {
        let f = parts[i].flipped();
        let alike = |o: &Part| f.intersection(&o.key).count() as f64;
        let many = parts[i].key.len() as f64;
        let mirror = alike(&parts[i]) >= 0.95 * many;
        let twin = (0..i).find(|&j| {
            let o = &parts[j];
            !mirror && o.twin.is_none() && o.size == parts[i].size && alike(o) >= 0.95 * many.max(o.key.len() as f64)
        });
        (parts[i].mirror, parts[i].twin) = (mirror, twin);
    }
}

/// A few cells far apart make a block that takes all the memory, and hours
fn fits(parts: &[Part]) -> Result<(), String> {
    let (least, most) = parts.iter().fold((f64::INFINITY, 0.0f64), |(a, b), p| (a.min(p.size), b.max(p.size)));
    if !(least > 0.0 && most <= least * 64.0) {
        return Err("size is the metres of a cell: more than 0, and none more than 64 times another".into());
    }
    let mut all = 0.0;
    for p in parts {
        let (lo, hi) = p.bounds();
        let [x, y, z]: Cell = std::array::from_fn(|i| hi[i] - lo[i]);
        let half = if p.mirror { hi[0] } else { x }; // with both halves equal, one is searched
        let many = [x, y, z].iter().try_fold(1usize, |n, v| n.checked_mul(*v as usize)).filter(|n| *n <= PLACES);
        let work = (half as f64 * y as f64).powi(2) * z as f64;
        all += work;
        if many.is_none() || work > WORK || all > PIECE {
            return Err(format!("part '{}': too large for the search, {x} x {y} x {z} cells: split it, or bring its cells closer", p.name));
        }
    }
    Ok(())
}

/// The boxes of each part when there are `count` for all: always the one that explains most
fn choose(parts: &[Part], seqs: &[Vec<Found>], want: &[String], count: usize) -> Vec<Vec<Span>> {
    let twice: Vec<bool> = (0..parts.len()).map(|i| parts.iter().any(|p| p.twin == Some(i))).collect();
    let kept = |p: &Part| want.iter().any(|w| p.name.replace('_', ".").starts_with(w));
    let mut take = vec![0; parts.len()];
    let mut used = 0;
    let mut queue: Vec<(f64, usize)> = (0..parts.len()).filter(|&i| !seqs[i].is_empty()).map(|i| (f64::INFINITY, i)).collect(); // no part disappears
    while !queue.is_empty() {
        let k = (0..queue.len()).reduce(|a, b| if queue[b].0 > queue[a].0 || (queue[b].0 == queue[a].0 && queue[b].1 < queue[a].1) { b } else { a }).unwrap_or(0);
        let (_, i) = queue.swap_remove(k);
        let c = seqs[i][take[i]].cost * if twice[i] { 2 } else { 1 };
        if used + c > count && take[i] > 0 {
            continue;
        }
        used += c;
        take[i] += 1;
        if let Some(next) = seqs[i].get(take[i]) {
            queue.push((next.gain * parts[i].size.powi(2) * if kept(&parts[i]) { 4.0 } else { 1.0 }, i));
        }
    }
    parts.iter().enumerate().map(|(i, p)| {
        let j = p.twin.unwrap_or(i);
        let mut l = vec![];
        for f in &seqs[j][..take[j]] {
            l.push(if p.twin.is_none() { f.span } else { other_side(&f.span) });
            if parts[j].mirror && f.cost == 2 {
                l.push(other_side(&f.span));
            }
        }
        l
    }).collect()
}

/// Filled squares seen from the front, the side and above
struct Outline([Vec<bool>; 3]);

impl Outline {
    fn new() -> Self {
        Self(std::array::from_fn(|_| vec![false; 4 * ROOM * ROOM]))
    }
    /// A block of points, given by its places along each axis
    fn add(&mut self, at: &[Vec<f64>; 3], step: f64) {
        let q: [Vec<usize>; 3] = std::array::from_fn(|i| at[i].iter().map(|v| ((v / step + 1e-4).floor() + ROOM as f64).clamp(0.0, 2.0 * ROOM as f64 - 1.0) as usize).collect());
        for (out, (a, b)) in self.0.iter_mut().zip([(1, 2), (0, 2), (0, 1)]) {
            for i in &q[a] {
                for j in &q[b] {
                    out[i * 2 * ROOM + j] = true;
                }
            }
        }
    }
    fn likeness(&self, o: &Outline) -> f64 {
        self.0.iter().zip(&o.0).map(|(a, b)| {
            let (both, any) = a.iter().zip(b).fold((0usize, 0usize), |(x, y), (a, b)| (x + usize::from(a & b), y + usize::from(a | b)));
            both as f64 / any.max(1) as f64
        }).sum::<f64>() / 3.0
    }
}

fn likeness(parts: &[Part], real: &Outline, chosen: &[Vec<Span>], step: f64) -> f64 {
    let mut mine = Outline::new();
    for (p, l) in parts.iter().zip(chosen) {
        for b in l {
            let at = std::array::from_fn(|i| {
                let long = b[2 * i + 1] - b[2 * i];
                let n = (long * p.size / step - 1e-6).ceil().max(1.0);
                (0..n as usize).map(|k| (b[2 * i] + (k as f64 + 0.5) * long / n) * p.size).collect()
            });
            mine.add(&at, step);
        }
    }
    real.likeness(&mine)
}

fn run() -> Result<(), String> {
    let path = std::env::args().nth(1).ok_or("usage: simplify ask.json")?;
    let ask = parse(&std::fs::read_to_string(&path).map_err(|e| format!("{path}: {e}"))?)?;
    let mut parts = ask.need("parts")?.list()?.iter().map(read_part).collect::<Result<Vec<_>, _>>()?;
    if parts.is_empty() {
        return Err("there are no parts".into());
    }
    let want = ask.given("keep").map_or(Ok(vec![]), |k| k.list()?.iter().map(|n| Ok(n.text()?.replace('_', "."))).collect::<Result<Vec<_>, String>>())?;
    let strict = ask.given("strict").map_or(Ok(6.0), Json::num)?;
    let boxes = ask.given("boxes").map(Json::num).transpose()?.map(|n| n.max(0.0) as usize);
    pair(&mut parts);
    fits(&parts)?;
    let parts = &parts;

    let most = boxes.unwrap_or(COUNTS[COUNTS.len() - 1]).min(120);
    // the parts do not depend on each other. The largest first, so that no core waits for it at the end
    let mut order: Vec<usize> = (0..parts.len()).filter(|&i| parts[i].twin.is_none()).collect();
    order.sort_by_key(|&i| std::cmp::Reverse(parts[i].cells.len()));
    let next = std::sync::atomic::AtomicUsize::new(0);
    let mut seqs: Vec<Vec<Found>> = parts.iter().map(|_| vec![]).collect();
    std::thread::scope(|s| {
        let many = std::thread::available_parallelism().map_or(1, |n| n.get()).min(order.len());
        let hands: Vec<_> = (0..many).map(|_| s.spawn(|| {
            let mut mine = vec![];
            while let Some(&i) = order.get(next.fetch_add(1, std::sync::atomic::Ordering::Relaxed)) {
                mine.push((i, search(parts, i, strict, most)));
            }
            mine
        })).collect();
        for h in hands {
            for (i, l) in h.join().map_err(|_| "the search of a part stopped")? {
                seqs[i] = l;
            }
        }
        Ok::<(), String>(())
    })?;

    // how much of the outline stays, seen from three sides
    let step = parts.iter().map(|p| p.size).fold(f64::INFINITY, f64::min);
    let mut real = Outline::new();
    for p in parts {
        let k = (p.size / step).round_ties_even().max(1.0);
        for c in &p.cells {
            real.add(&std::array::from_fn(|i| (0..k as usize).map(|o| (c[i] as f64 + p.off[i] + (o as f64 + 0.5) / k) * p.size).collect()), step);
        }
    }
    let count = |c: &[Vec<Span>]| c.iter().map(Vec::len).sum::<usize>();
    let mut table: Vec<(usize, f64)> = vec![];
    let chosen = if let Some(n) = boxes {
        let c = choose(parts, &seqs, &want, n);
        table.push((count(&c), likeness(parts, &real, &c, step)));
        c
    } else {
        let mut all = vec![];
        for n in COUNTS {
            let c = choose(parts, &seqs, &want, n);
            if table.last().is_some_and(|t| t.0 == count(&c)) {
                break;
            }
            table.push((count(&c), likeness(parts, &real, &c, step)));
            all.push(c);
        }
        let top = table.iter().map(|t| t.1).fold(0.0, f64::max);
        let i = table.iter().position(|t| t.1 >= (top - 0.01).min(0.95)).unwrap_or(0);
        all.swap_remove(i)
    };

    let (out, inks) = faces::faces(parts, &chosen);
    let (spots, [wide, high], rgba) = drawing(&inks);
    let picture = ask.need("picture")?.text()?;
    std::fs::write(picture, png::write(&rgba, wide, high)).map_err(|e| format!("{picture}: {e}"))?;
    let save = ask.need("save")?.text()?;
    std::fs::write(save, written(parts, &out, &spots, [wide, high])).map_err(|e| format!("{save}: {e}"))?;

    let n: usize = out.iter().map(Vec::len).sum();
    let table: Vec<String> = table.iter().map(|(n, v)| format!("[{n}, {v:?}]")).collect();
    let each: Vec<String> = parts.iter().zip(&chosen).map(|(p, l)| format!("{}: {}", quote(&p.name), l.len())).collect();
    println!("{{\"boxes\": {}, \"triangles\": {}, \"vertices\": {}, \"drawing\": [{wide}, {high}], \"table\": [{}], \"outline\": {:?}, \"each\": {{{}}}}}", count(&chosen), n * 2, n * 4, table.join(", "), likeness(parts, &real, &chosen, step), each.join(", "));
    Ok(())
}

/// One drawing for all: equal ones share their place, and a plain one is a single point. Gives where each one is: x, y, wide, high
fn drawing(inks: &[Ink]) -> (Vec<[usize; 4]>, [usize; 2], Vec<u8>) {
    let all: usize = inks.iter().map(|c| c.v.len()).sum();
    let mut wide = 64;
    while wide * wide < all && wide < 1024 {
        wide *= 2;
    }
    wide = wide.max(inks.iter().map(|c| c.wide).max().unwrap_or(0) + 2);
    let mut order: Vec<usize> = (0..inks.len()).collect();
    order.sort_by_key(|&i| std::cmp::Reverse(inks[i].high()));
    let mut place: std::collections::HashMap<Ink, [usize; 2]> = Default::default();
    let mut spots = vec![[0; 4]; inks.len()];
    let (mut x, mut y, mut row) = (0, 0, 0);
    for i in order {
        let mut c = inks[i].clone();
        if c.v.iter().all(|v| *v == c.v[0]) {
            c = Ink { wide: 1, v: vec![c.v[0]] };
        }
        let (w, h) = (c.wide, c.high());
        let at = *place.entry(c).or_insert_with(|| {
            if x + w + 2 > wide {
                (x, y, row) = (0, y + row, 0);
            }
            let at = [x + 1, y + 1];
            x += w + 2;
            row = row.max(h + 2);
            at
        });
        spots[i] = [at[0], at[1], w, h];
    }
    let high = (y + row).div_ceil(4) * 4;
    let mut im = vec![0u32; high * wide];
    for (c, at) in &place {
        for j in 0..c.high() + 2 {
            for i in 0..c.wide + 2 {
                let from = (j.max(1) - 1).min(c.high() - 1) * c.wide + (i.max(1) - 1).min(c.wide - 1);
                im[(at[1] - 1 + j) * wide + at[0] - 1 + i] = c.v[from];
            }
        }
    }
    let rgba = im.iter().flat_map(|v| [(v >> 16) as u8, (v >> 8) as u8, *v as u8, if v >> 24 > 0 { 255 } else { 128 }]).collect();
    (spots, [wide, high], rgba)
}

fn written(parts: &[Part], out: &[Vec<Face>], spots: &[[usize; 4]], size: [usize; 2]) -> String {
    let mut s = String::from("{\"parts\": [");
    let mut spot = spots.iter();
    for (i, (p, l)) in parts.iter().zip(out).enumerate() {
        let _ = write!(s, "{}{{\"name\": {}, \"fine\": {}, \"faces\": [", if i > 0 { ", " } else { "" }, quote(&p.name), p.half);
        for (k, (f, at)) in l.iter().zip(&mut spot).enumerate() {
            let uv = [at[0] as f64 / size[0] as f64, at[1] as f64 / size[1] as f64, at[2] as f64 / size[0] as f64, at[3] as f64 / size[1] as f64];
            let _ = write!(s, "{}{{\"at\": {:?}, \"n\": {:?}, \"u\": {:?}, \"d\": {}, \"edges\": {}, \"cell\": {:?}, \"turn\": {}, \"uv\": {uv:?}}}", if k > 0 { ", " } else { "" }, f.at, faces::DIRS[f.d], f.u, f.d, f.edges, f.cell, f.turn);
        }
        s.push_str("]}");
    }
    s + "]}"
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("simplify: {e}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parts(l: &str) -> Vec<Part> {
        let mut parts: Vec<Part> = parse(l).unwrap().list().unwrap().iter().map(|p| read_part(p).unwrap()).collect();
        pair(&mut parts);
        parts
    }
    fn part(name: &str, far: i32, size: f64) -> String {
        format!(r#"{{"name":"{name}","size":{size},"grain":1,"cells":[[0,0,0,0,1,1,1,1,1,1],[{far},{far},{far},0,1,1,1,1,1,1]]}}"#)
    }

    #[test]
    fn a_block_too_large_is_said_before_making_it() {
        assert!(fits(&parts(&format!("[{}]", part("leg", 60, 0.1)))).is_ok());
        let e = fits(&parts(&format!("[{}]", part("wide", 4096, 0.1)))).unwrap_err();
        assert!(e.contains("part 'wide': too large"), "{e}");
        assert!(fits(&parts(&format!("[{}]", part("flat", 1200, 0.1).replace("1200,1200,1200", "1200,1200,0")))).is_err());
        let many: Vec<String> = (0..9).map(|i| part(&format!("p{i}"), 99, 0.1)).collect();
        assert!(fits(&parts(&format!("[{}]", many.join(",")))).unwrap_err().contains("part 'p6'"));
        let e = fits(&parts(&format!("[{},{}]", part("a", 1, 1.0), part("b", 1, 1e-9)))).unwrap_err();
        assert!(e.contains("64 times"), "{e}");
    }
}
