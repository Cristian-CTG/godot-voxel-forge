//! From boxes to what is seen of them: rectangles that do not step on each other, with their colours and edges.

use crate::search::{Part, Span};

pub const DIRS: [[i64; 3]; 6] = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
type P3 = [f64; 3];
type Plane = (usize, f64, P3, P3); // axis, side, and the corners of a face

/// Colours of a rectangle, row by row
#[derive(Clone, PartialEq, Eq, Hash)]
pub struct Ink {
    pub wide: usize,
    pub v: Vec<u32>,
}

impl Ink {
    pub fn high(&self) -> usize {
        self.v.len() / self.wide
    }
}

pub struct Face {
    pub at: [P3; 4],
    pub u: [usize; 2],
    pub d: usize,
    pub edges: u32,
    pub cell: [i64; 3],
    pub turn: bool,
}

/// Is the point in the box? With a room below 0 the border does not count
fn holds(b: &Span, p: P3, room: f64) -> bool {
    (0..3).all(|i| p[i] > b[2 * i] - room && p[i] < b[2 * i + 1] + room)
}

fn shift(p: P3, v: P3, k: f64) -> P3 {
    std::array::from_fn(|i| p[i] + v[i] * k)
}

fn round6(v: f64) -> f64 {
    (v * 1e6).round_ties_even() / 1e6
}

/// The cells of a part that are seen from one side, to ask which one is nearest. Of several as near, the first of the list
struct Seen {
    lo: [i64; 3],
    n: [i64; 3],
    grid: Vec<u32>,
    off: P3,
}

const NONE: u32 = u32::MAX;

impl Seen {
    fn new(p: &Part, d: usize) -> Self {
        let lo = std::array::from_fn(|i| p.cells.iter().map(|c| c[i]).min().unwrap_or(0));
        let n: [i64; 3] = std::array::from_fn(|i| p.cells.iter().map(|c| c[i]).max().unwrap_or(0) - lo[i] + 1);
        let mut s = Self { lo, n, grid: vec![NONE; (n[0] * n[1] * n[2]) as usize], off: p.off };
        for (i, c) in p.cells.iter().enumerate() {
            if !p.key.contains(&std::array::from_fn(|k| c[k] + DIRS[d][k])) {
                let at = s.at(*c);
                s.grid[at] = s.grid[at].min(i as u32);
            }
        }
        s
    }
    fn at(&self, c: [i64; 3]) -> usize {
        (((c[0] - self.lo[0]) * self.n[1] + c[1] - self.lo[1]) * self.n[2] + c[2] - self.lo[2]) as usize
    }
    fn nearest(&self, q: P3) -> usize {
        let q: P3 = std::array::from_fn(|i| q[i] - self.off[i] - 0.5); // now cell c is at c
        let mid: [i64; 3] = std::array::from_fn(|i| q[i].round() as i64);
        let (mut best, mut who) = (f64::INFINITY, NONE);
        let last = (0..3).map(|i| (mid[i] - self.lo[i]).abs().max((self.lo[i] + self.n[i] - 1 - mid[i]).abs())).max().unwrap_or(0);
        for r in 0..=last {
            // what is r cells away is at least r - .5 from the point
            if (r as f64 - 0.5).max(0.0).powi(2) > best + 1e-6 {
                break;
            }
            let span = |i: usize| (mid[i] - r).max(self.lo[i])..=(mid[i] + r).min(self.lo[i] + self.n[i] - 1);
            for x in span(0) {
                for y in span(1) {
                    let shell = (x - mid[0]).abs() == r || (y - mid[1]).abs() == r;
                    let mut look = |z: i64| {
                        let i = self.grid[self.at([x, y, z])];
                        if i != NONE {
                            let d = (x as f64 - q[0]).powi(2) + (y as f64 - q[1]).powi(2) + (z as f64 - q[2]).powi(2);
                            if d < best - 1e-6 || (d < best + 1e-6 && i < who) {
                                (best, who) = (best.min(d), i);
                            }
                        }
                    };
                    if shell {
                        span(2).for_each(&mut look);
                    } else {
                        [mid[2] - r, mid[2] + r].into_iter().filter(|z| span(2).contains(z)).for_each(&mut look);
                    }
                }
            }
        }
        who as usize
    }
}

/// A side of a box as a table of squares: `w` downwards and `u` across
struct Side {
    v: P3,
    ax: usize,
    u: usize,
    w: usize,
    lo: P3,
    plane: f64,
}

impl Side {
    fn place(&self, i: usize, j: usize) -> P3 {
        let mut p = [0.0; 3];
        p[self.u] = self.lo[self.u] + (j as f64 + 0.5);
        p[self.w] = self.lo[self.w] + (i as f64 + 0.5);
        p[self.ax] = self.plane;
        p
    }
}

pub fn faces(parts: &[Part], chosen: &[Vec<Span>]) -> (Vec<Vec<Face>>, Vec<Ink>) {
    let (mut out, mut inks) = (vec![], vec![]);
    let mut before: Vec<(f64, Vec<Plane>)> = vec![];
    // in metres, the box around the boxes of each part
    let limits: Vec<[P3; 2]> = parts.iter().zip(chosen).map(|(p, l)| {
        let far = |i: usize, f: fn(f64, f64) -> f64, from: f64| l.iter().map(|b| b[i]).fold(from, f) * p.size;
        [std::array::from_fn(|i| far(2 * i, f64::min, f64::INFINITY)), std::array::from_fn(|i| far(2 * i + 1, f64::max, f64::NEG_INFINITY))]
    }).collect();
    for (me, (p, boxes)) in parts.iter().zip(chosen).enumerate() {
        let seen: [Seen; 6] = std::array::from_fn(|d| Seen::new(p, d));
        let mut mine: Vec<Face> = vec![];
        for (k, b) in boxes.iter().enumerate() {
            let (lo, hi): (P3, P3) = (std::array::from_fn(|i| b[2 * i]), std::array::from_fn(|i| b[2 * i + 1]));
            let n: [usize; 3] = std::array::from_fn(|i| (hi[i] - lo[i]).round_ties_even().max(1.0) as usize);
            for (d, v) in DIRS.iter().enumerate() {
                let ax = d / 2;
                let (u, w) = (if ax == 0 { 2 } else { 0 }, if ax != 1 { 1 } else { 2 });
                let (rows, cols) = (n[w], n[u]);
                let s = Side { v: v.map(|q| q as f64), ax, u, w, lo, plane: if v[ax] > 0 { hi[ax] } else { lo[ax] } };
                let mut owned = vec![false; rows * cols]; // another box already draws that place
                let mut need = vec![false; rows * cols];
                for i in 0..rows {
                    for j in 0..cols {
                        let q = s.place(i, j);
                        let (up, down) = (shift(q, s.v, 0.02), shift(q, s.v, -0.02));
                        let mut hid = false; // inside another box
                        for (o, other) in boxes.iter().enumerate().filter(|(o, _)| *o != k) {
                            hid |= holds(other, up, -0.001);
                            owned[i * cols + j] |= o < k && (other[2 * ax + usize::from(v[ax] > 0)] - s.plane).abs() < 1e-6 && holds(other, down, 1e-6);
                        }
                        need[i * cols + j] = !hid && !owned[i * cols + j];
                    }
                }
                while let Some(first) = need.iter().position(|q| *q) {
                    // rectangles that cover what is missing without stepping on what another one draws
                    let r = grow([first / cols, first / cols + 1, first % cols, first % cols + 1], rows, cols, &owned);
                    let r = tight(r, cols, &need);
                    for i in r[0]..r[1] {
                        need[i * cols + r[2]..i * cols + r[3]].fill(false);
                        owned[i * cols + r[2]..i * cols + r[3]].fill(true);
                    }
                    let mut ink = Ink { wide: r[3] - r[2], v: vec![] };
                    for i in r[0]..r[1] {
                        ink.v.extend((r[2]..r[3]).map(|j| p.ink[seen[d].nearest(s.place(i, j))][d]));
                    }
                    inks.push(ink);
                    let edge = |side: usize, way: f64, r: [usize; 4]| u32::from(ends(parts, chosen, &limits, me, &s, side, way, r));
                    let edges = edge(u, -1.0, [r[0], r[1], r[2], r[2] + 1]) + 2 * edge(u, 1.0, [r[0], r[1], r[3] - 1, r[3]]) + 4 * edge(w, -1.0, [r[0], r[0] + 1, r[2], r[3]]) + 8 * edge(w, 1.0, [r[1] - 1, r[1], r[2], r[3]]);
                    let at = [(r[2], r[0]), (r[3], r[0]), (r[3], r[1]), (r[2], r[1])].map(|(a, b)| {
                        let mut c = [0.0; 3];
                        c[ax] = s.plane;
                        c[u] = lo[u] + a as f64;
                        c[w] = lo[w] + b as f64;
                        std::array::from_fn(|i| round6(c[i] * p.size * p.moved[i] + p.moved[i + 3]))
                    });
                    let q = s.place(r[0], r[2]);
                    let cell = std::array::from_fn(|i| (q[i] - s.v[i] * 0.5 - p.off[i] + 1e-6).floor() as i64);
                    // u, w and the axis, in this order, turn to the right or to the left
                    let right = (u + 1) % 3 == w;
                    mine.push(Face { at, u: [r[3] - r[2], r[1] - r[0]], d, edges, cell, turn: right == (v[ax] > 0) });
                }
            }
        }
        let at = before.iter().position(|q| q.0 == p.frame).unwrap_or_else(|| {
            before.push((p.frame, vec![]));
            before.len() - 1
        });
        apart(&mut mine, &mut before[at].1);
        out.push(mine);
    }
    (out, inks)
}

/// Grows a rectangle while what it takes is free: right, down, left and up, again and again
fn grow(mut r: [usize; 4], rows: usize, cols: usize, owned: &[bool]) -> [usize; 4] {
    loop {
        let was = r;
        for side in [3, 1, 2, 0] {
            let mut t = r;
            if side % 2 == 1 {
                t[side] += 1;
            } else if t[side] == 0 {
                continue;
            } else {
                t[side] -= 1;
            }
            if t[1] <= rows && t[3] <= cols && (t[0]..t[1]).all(|i| !owned[i * cols + t[2]..i * cols + t[3]].contains(&true)) {
                r = t;
            }
        }
        if r == was {
            return r;
        }
    }
}

/// The same rectangle, only as large as what is seen of it
fn tight(r: [usize; 4], cols: usize, need: &[bool]) -> [usize; 4] {
    let mut t = [usize::MAX, 0, usize::MAX, 0];
    for i in r[0]..r[1] {
        for j in (r[2]..r[3]).filter(|j| need[i * cols + j]) {
            t = [t[0].min(i), t[1].max(i + 1), t[2].min(j), t[3].max(j + 1)];
        }
    }
    t
}

/// Does the shape end there, or does it go on flat?
#[allow(clippy::too_many_arguments)]
fn ends(parts: &[Part], chosen: &[Vec<Span>], limits: &[[P3; 2]], me: usize, s: &Side, side: usize, way: f64, r: [usize; 4]) -> bool {
    let size = parts[me].size;
    let e: Vec<P3> = (r[0]..r[1]).flat_map(|i| (r[2]..r[3]).map(move |j| (i, j))).map(|(i, j)| {
        let mut q = s.place(i, j);
        q[side] += way * 0.55;
        q
    }).collect();
    // a cut at a joint is not an edge: the limb goes on in another part
    let near: Vec<usize> = (0..parts.len()).filter(|&j| j != me && e.iter().any(|q| (0..3).all(|i| q[i] * size > limits[j][0][i] - 1e-4 && q[i] * size < limits[j][1][i] + 1e-4))).collect();
    let end = e.iter().filter(|q| {
        let (down, up) = (shift(**q, s.v, -0.02), shift(**q, s.v, 0.02));
        let (mut on, mut over) = (false, false);
        for o in &chosen[me] {
            on |= holds(o, down, 1e-6);
            over |= holds(o, up, -0.001);
        }
        for &j in &near {
            let there = |p: P3| p.map(|v| v * size / parts[j].size);
            for o in &chosen[j] {
                on |= holds(o, there(down), 1e-6);
                over |= holds(o, there(up), -0.001);
            }
        }
        !on || over
    }).count();
    end * 2 >= e.len()
}

/// In the plane of a face of another part, both would flicker. The whole plane of this part goes in a little, so that no crack opens;
/// and no face is taken out, because each part moves
fn apart(mine: &mut [Face], before: &mut Vec<Plane>) {
    let edge = |c: &[P3; 4], i: usize| c.iter().map(|p| p[i]).fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), v| (a.min(v), b.max(v)));
    let mut planes: Vec<(usize, f64, f64, usize)> = vec![];
    for f in mine.iter() {
        let (ax, s) = (f.d / 2, if f.d % 2 == 0 { 1.0 } else { -1.0 });
        let h = f.at[0][ax];
        let near: Vec<f64> = before.iter().filter(|(ax2, s2, lo, hi)| *ax2 == ax && *s2 == s && (lo[ax] - h).abs() < 0.03 && (0..3).filter(|i| *i != ax).all(|i| {
            let (a, b) = edge(&f.at, i);
            hi[i].min(b) - lo[i].max(a) > 1e-4
        })).map(|q| q.2[ax]).collect();
        let k = (0..5).find(|k| near.iter().all(|v| (v - (h - s * 0.0045 * *k as f64)).abs() > 0.004)).unwrap_or(0);
        let h: f64 = format!("{h:.5}").parse().unwrap_or(h);
        match planes.iter_mut().find(|q| q.0 == ax && q.1 == s && q.2 == h) {
            Some(q) => q.3 = q.3.max(k),
            None => planes.push((ax, s, h, k)),
        }
    }
    for f in mine {
        let old = f.at;
        let mut c = old;
        for &(ax, s, h, k) in planes.iter().filter(|q| q.3 > 0) {
            for i in 0..4 {
                if (old[i][ax] - h).abs() < 2e-5 {
                    c[i][ax] = h - s * 0.0045 * k as f64;
                }
            }
        }
        f.at = c.map(|p| p.map(round6));
        let around: [(f64, f64); 3] = std::array::from_fn(|i| edge(&c, i));
        before.push((f.d / 2, if f.d % 2 == 0 { 1.0 } else { -1.0 }, around.map(|q| q.0), around.map(|q| q.1)));
    }
}
