//! Triangles kept by where they are, to ask at once which ones are near a place or in a straight line.

use crate::maths::*;

struct Knot {
    lo: V3,
    hi: V3,
    from: u32, // leaf: its first triangle. If not: where its second half is; the first one goes right after
    many: u32, // 0: it is not a leaf
}
pub struct Tree {
    knots: Vec<Knot>,
    order: Vec<u32>,
    pub p: Vec<[V3; 3]>,
}
pub fn around(p: &[V3; 3]) -> [V3; 2] {
    [std::array::from_fn(|i| p[0][i].min(p[1][i]).min(p[2][i])), std::array::from_fn(|i| p[0][i].max(p[1][i]).max(p[2][i]))]
}
impl Tree {
    pub fn new(p: Vec<[V3; 3]>) -> Self {
        let mut t = Self { knots: Vec::with_capacity(p.len()), order: (0..p.len() as u32).collect(), p };
        let mut order = std::mem::take(&mut t.order);
        t.split(&mut order, 0);
        t.order = order;
        t
    }
    fn split(&mut self, l: &mut [u32], from: usize) {
        let [lo, hi] = l.iter().map(|i| around(&self.p[*i as usize])).fold([[f32::MAX; 3], [f32::MIN; 3]], |[a, b], [c, d]| [std::array::from_fn(|i| a[i].min(c[i])), std::array::from_fn(|i| b[i].max(d[i]))]);
        let me = self.knots.len();
        self.knots.push(Knot { lo, hi, from: from as u32, many: l.len() as u32 });
        if l.len() <= 4 {
            return;
        }
        let d = sub(hi, lo);
        let ax = (0..3).max_by(|a, b| d[*a].total_cmp(&d[*b])).unwrap_or(0);
        let half = l.len() / 2;
        let mid = |i: &u32| self.p[*i as usize].iter().map(|p| p[ax]).sum::<f32>();
        l.select_nth_unstable_by(half, |a, b| mid(a).total_cmp(&mid(b)));
        let (a, b) = l.split_at_mut(half);
        self.split(a, from);
        (self.knots[me].from, self.knots[me].many) = (self.knots.len() as u32, 0);
        self.split(b, from + half);
    }
    fn walk(&self, go: impl Fn(&Knot) -> bool, mut each: impl FnMut(u32)) {
        let mut todo = vec![0u32];
        while let Some(i) = todo.pop() {
            let k = &self.knots[i as usize];
            if !go(k) {
                continue;
            }
            if k.many > 0 {
                self.order[k.from as usize..(k.from + k.many) as usize].iter().for_each(|i| each(*i));
            } else if k.from > 0 {
                todo.extend([i + 1, k.from]);
            }
        }
    }
    /// Those whose box touches this one
    pub fn near(&self, lo: V3, hi: V3, each: impl FnMut(u32)) {
        self.walk(|k| (0..3).all(|i| k.lo[i] <= hi[i] && k.hi[i] >= lo[i]), each);
    }
    /// How far in that direction it is, if it is there
    fn cross(&self, i: u32, p: V3, d: V3) -> Option<f32> {
        let t = &self.p[i as usize];
        let (g, h, s) = (sub(t[1], t[0]), sub(t[2], t[0]), sub(p, t[0]));
        let q = cross(d, h);
        let k = dot(g, q);
        if k.abs() < 1e-20 {
            return None;
        }
        let c = cross(s, g);
        let (v, w, far) = (dot(s, q) / k, dot(d, c) / k, dot(h, c) / k);
        (v >= -1e-6 && w >= -1e-6 && v + w <= 1.000_001 && far > 0.0).then_some(far)
    }
    /// Those in that direction nearer than what `most` says
    fn along(&self, p: V3, d: V3, most: impl Fn() -> f32, mut each: impl FnMut(f32, usize)) {
        let inv = d.map(|v| 1.0 / if v.abs() < 1e-12 { 1e-12 } else { v });
        self.walk(|k| {
            let (mut a, mut b) = (0.0f32, most());
            for i in 0..3 {
                let (x, y) = ((k.lo[i] - p[i]) * inv[i], (k.hi[i] - p[i]) * inv[i]);
                (a, b) = (a.max(x.min(y)), b.min(x.max(y)));
            }
            a <= b * 1.00001
        }, |i| if let Some(far) = self.cross(i, p, d) { each(far, i as usize) });
    }
    /// The first one in that direction: how far, and which
    pub fn hit(&self, p: V3, d: V3) -> Option<(f32, usize)> {
        let best = std::cell::Cell::new((f32::MAX, usize::MAX));
        self.along(p, d, || best.get().0, |far, i| if far < best.get().0 { best.set((far, i)) });
        Some(best.get()).filter(|b| b.1 != usize::MAX)
    }
    /// All of them, from near to far
    pub fn hits(&self, p: V3, d: V3) -> Vec<(f32, usize)> {
        let mut l = vec![];
        self.along(p, d, || f32::MAX, |far, i| l.push((far, i)));
        l.sort_by(|a, b| a.0.total_cmp(&b.0));
        l
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn it_finds_the_same_as_asking_all_of_them() {
        let mut seed = 7u32;
        let mut any = || { seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223); (seed >> 8) as f32 / (1 << 24) as f32 };
        let p: Vec<[V3; 3]> = (0..500).map(|_| { let c = [any(), any(), any()]; std::array::from_fn(|_| add(c, mul([any(), any(), any()], 0.2))) }).collect();
        let t = Tree::new(p);
        for _ in 0..200 {
            let (o, d) = ([any(), any(), any()], unit(sub([any(), any(), any()], [0.5; 3])));
            let mut all: Vec<(f32, usize)> = (0..500).filter_map(|i| t.cross(i, o, d).map(|f| (f, i as usize))).collect();
            all.sort_by(|a, b| a.0.total_cmp(&b.0));
            assert_eq!(t.hits(o, d), all);
            assert_eq!(t.hit(o, d), all.first().copied());
        }
    }
}
