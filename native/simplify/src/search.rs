//! From the cells of a part to the boxes that explain it, from the most useful to the least.

use std::collections::HashSet;

pub type Cell = [i64; 3];
pub type Span = [f64; 6]; // x0, x1, y0, y1, z0, z1, in cells

/// Cells of a part. Its points are measured in cells, from edge to edge: cell p goes from p + off to p + off + 1
pub struct Part {
    pub name: String,
    pub size: f64,
    pub cells: Vec<Cell>,
    pub ink: Vec<[u32; 6]>,
    pub half: bool,
    pub off: [f64; 3],
    pub moved: [f64; 6], // size and place after it was made, when it did not turn
    pub frame: f64, // parts that turned the same way have the same one
    pub key: HashSet<Cell>,
    pub mirror: bool,
    pub twin: Option<usize>,
}

impl Part {
    /// The block of cells that the search keeps for it: from where to where
    pub fn bounds(&self) -> (Cell, Cell) {
        let half = i64::from(self.half);
        let mut lo: Cell = std::array::from_fn(|i| self.cells.iter().map(|c| c[i]).min().unwrap_or(0));
        let mut hi: Cell = std::array::from_fn(|i| self.cells.iter().map(|c| c[i] + 1).max().unwrap_or(1));
        if self.mirror {
            let m = hi[0].max(1 - half - lo[0]);
            (lo[0], hi[0]) = (1 - half - m, m);
        }
        (lo, hi)
    }
    pub fn flipped(&self) -> HashSet<Cell> {
        self.cells.iter().map(|c| [-c[0] - i64::from(self.half), c[1], c[2]]).collect()
    }
    /// Is this place, in metres, inside one of its cells?
    fn fills(&self, at: [f64; 3]) -> bool {
        let mut near = [[0i64; 2]; 3];
        let mut many = [0usize; 3];
        for i in 0..3 {
            let c = (at[i] / self.size - self.off[i]).floor() as i64;
            for k in c - 1..=c + 1 {
                if many[i] < 2 && (at[i] - (k as f64 + self.off[i] + 0.5) * self.size).abs() < self.size * 0.5 + 1e-5 {
                    near[i][many[i]] = k;
                    many[i] += 1;
                }
            }
        }
        (0..many[0]).any(|x| (0..many[1]).any(|y| (0..many[2]).any(|z| self.key.contains(&[near[0][x], near[1][y], near[2][z]]))))
    }
}

pub struct Found {
    pub gain: f64,
    pub cost: usize,
    pub span: Span,
}

/// A block of values: x, y, z
#[derive(Clone)]
struct Block<T> {
    n: [usize; 3],
    v: Vec<T>,
}

impl<T: Copy> Block<T> {
    fn new(n: [usize; 3], with: T) -> Self {
        Self { n, v: vec![with; n[0] * n[1] * n[2]] }
    }
    fn at(&self, p: [usize; 3]) -> usize {
        (p[0] * self.n[1] + p[1]) * self.n[2] + p[2]
    }
    fn place(&self, i: usize) -> [usize; 3] {
        [i / (self.n[1] * self.n[2]), i / self.n[2] % self.n[1], i % self.n[2]]
    }
    /// What there is at a step from a place, or nothing if it is outside
    fn near(&self, p: [usize; 3], d: [i64; 3]) -> Option<T> {
        let mut q = [0; 3];
        for i in 0..3 {
            q[i] = p[i].checked_add_signed(d[i] as isize).filter(|v| *v < self.n[i])?;
        }
        Some(self.v[self.at(q)])
    }
}

const SIDES: [[i64; 3]; 6] = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];

fn around() -> impl Iterator<Item = [i64; 3]> {
    (0..27).map(|i| [i / 9 - 1, i / 3 % 3 - 1, i % 3 - 1])
}

/// Empty places that cannot be reached from outside become part of the body
fn fill_holes(m: &mut Block<bool>) {
    let mut out = Block::new(m.n, false);
    let mut todo: Vec<usize> = (0..m.v.len()).filter(|&i| !m.v[i] && m.place(i).iter().zip(m.n).any(|(p, n)| *p == 0 || p + 1 == n)).collect();
    todo.iter().for_each(|&i| out.v[i] = true);
    while let Some(i) = todo.pop() {
        let p = m.place(i);
        for d in SIDES {
            if m.near(p, d) == Some(false) && out.near(p, d) == Some(false) {
                let j = m.at(std::array::from_fn(|k| (p[k] as i64 + d[k]) as usize));
                out.v[j] = true;
                todo.push(j);
            }
        }
    }
    m.v.iter_mut().zip(&out.v).for_each(|(a, b)| *a = !b);
}

/// Square of the distance, in cells, from each place to the nearest full one
fn distances(m: &Block<bool>) -> Vec<i64> {
    let far = 1 << 40;
    let mut d: Vec<i64> = m.v.iter().map(|f| if *f { 0 } else { far }).collect();
    let steps = [m.n[1] * m.n[2], m.n[2], 1];
    for ax in 0..3 {
        let (n, step) = (m.n[ax], steps[ax]);
        let mut line = vec![0; n];
        for from in (0..d.len()).filter(|&i| m.place(i)[ax] == 0) {
            (0..n).for_each(|i| line[i] = d[from + i * step]);
            for i in 0..n {
                d[from + i * step] = (0..n).map(|j| line[j] + (i as i64 - j as i64).pow(2)).min().unwrap_or(far);
            }
        }
    }
    d
}

/// What sticks out and is thin makes the character of the outline: claws, horns, ears
fn thin(m: &Block<bool>) -> Vec<bool> {
    let core: Vec<bool> = (0..m.v.len()).map(|i| around().all(|d| m.near(m.place(i), d) == Some(true))).collect();
    let core = Block { n: m.n, v: core };
    (0..m.v.len()).map(|i| m.v[i] && !around().any(|d| core.near(m.place(i), d) == Some(true))).collect()
}

struct Best {
    gain: f64,
    cost: usize,
    b: [usize; 6],
}

/// The box with the greatest sum for what it costs, exact. With mirror, x = 0 is the middle: a box that does not touch it is two
fn best_box(v: &Block<f64>, mirror: bool, s: &mut Vec<f64>) -> Best {
    let [nx, ny, nz] = v.n;
    let w = (ny + 1) * nz;
    s.clear();
    s.resize((nx + 1) * w, 0.0);
    for x in 0..nx {
        for i in 0..ny * nz {
            s[(x + 1) * w + nz + i] = v.v[x * ny * nz + i] + s[x * w + nz + i];
        }
    }
    for x in 1..=nx {
        for i in x * w + nz..(x + 1) * w {
            s[i] += s[i - nz];
        }
    }
    let row = |x: usize, y: usize| &s[x * w + y * nz..][..nz];
    let mut best = Best { gain: 0.0, cost: 1, b: [0; 6] };
    for x0 in 0..nx {
        let cost = if mirror && x0 > 0 { 2 } else { 1 };
        for dy in 1..=ny {
            let (mut top, mut at) = (0.0, (0, 0, 0));
            for x1 in x0 + 1..=nx {
                for y in 0..=ny - dy {
                    let (a, b, c, d) = (row(x1, y + dy), row(x0, y + dy), row(x1, y), row(x0, y));
                    let (mut sum, mut low) = (0.0f64, 0.0f64);
                    for z in 0..nz {
                        sum += (a[z] - b[z]) - (c[z] - d[z]);
                        if sum < low {
                            low = sum;
                        }
                        if sum - low > top {
                            (top, at) = (sum - low, (x1, y, z + 1));
                        }
                    }
                }
            }
            if top / cost as f64 > best.gain / best.cost as f64 + 1e-9 {
                let (x1, y, z1) = at;
                let (a, b, c, d) = (row(x1, y + dy), row(x0, y + dy), row(x1, y), row(x0, y));
                let (mut sum, mut low, mut z0) = (0.0f64, 0.0f64, 0);
                for z in 0..z1 {
                    sum += (a[z] - b[z]) - (c[z] - d[z]);
                    if sum < low {
                        (low, z0) = (sum, z + 1);
                    }
                }
                best = Best { gain: top, cost, b: [x0, x1, y, y + dy, z0, z1] };
            }
        }
    }
    best
}

/// Boxes of a part, from the most useful to the least. Empty space inside a box counts against it, the more the farther from the shape
pub fn search(parts: &[Part], me: usize, strict: f64, most: usize) -> Vec<Found> {
    let p = &parts[me];
    let (lo, hi) = p.bounds();
    let mut m = Block::new(std::array::from_fn(|i| (hi[i] - lo[i]) as usize), false);
    for c in &p.cells {
        let q: [usize; 3] = std::array::from_fn(|i| (c[i] - lo[i]) as usize);
        let i = m.at(q);
        m.v[i] = true;
        if p.mirror {
            let i = m.at([m.n[0] - 1 - q[0], q[1], q[2]]);
            m.v[i] = true;
        }
    }
    fill_holes(&mut m);
    let (far, thin) = (distances(&m), thin(&m));
    let start = if p.mirror { -lo[0] as usize } else { 0 };
    let mut v = Block::new([m.n[0] - start, m.n[1], m.n[2]], 0.0);
    for i in 0..v.v.len() {
        let q = v.place(i);
        let at = [q[0] + start, q[1], q[2]];
        let j = m.at(at);
        v.v[i] = if m.v[j] {
            let skin = around().any(|d| d.iter().map(|k| k * k).sum::<i64>() <= 2 && m.near(at, d) != Some(true));
            (if skin { 1.0 } else { 0.25 }) + if thin[j] { 1.5 } else { 0.0 }
        } else {
            // what another part fills is not seen: a box can go in there
            let place = std::array::from_fn(|k| (at[k] as f64 + lo[k] as f64 + p.off[k] + 0.5) * p.size);
            if parts.iter().enumerate().any(|(k, o)| k != me && o.fills(place)) { -0.02 } else { -(far[j] as f64).sqrt() * strict }
        };
        if p.mirror && !p.half && q[0] == 0 {
            v.v[i] *= 0.5;
        }
    }
    let mut base: [f64; 3] = std::array::from_fn(|i| lo[i] as f64 + p.off[i]);
    if p.mirror {
        base[0] = if p.half { 0.0 } else { -0.5 };
    }
    let (mut out, mut sums) = (vec![], vec![]);
    while out.len() < most {
        let t = best_box(&v, p.mirror, &mut sums);
        if t.gain < 2.0 {
            break;
        }
        let mut span: Span = std::array::from_fn(|i| t.b[i] as f64 + base[i / 2]);
        if p.mirror && t.cost == 1 {
            span[0] = -span[1];
        }
        for x in t.b[0]..t.b[1] {
            for y in t.b[2]..t.b[3] {
                let i = v.at([x, y, 0]);
                v.v[i + t.b[4]..i + t.b[5]].fill(0.0);
            }
        }
        out.push(Found { gain: t.gain / t.cost as f64 * if p.mirror { 2.0 } else { 1.0 }, cost: t.cost, span });
    }
    out
}
