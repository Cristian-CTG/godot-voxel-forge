//! Vectors, turns (x, y, z, w) and placements (three columns and an origin).

pub type V3 = [f32; 3];
pub type Quat = [f32; 4];

pub fn add(a: V3, b: V3) -> V3 {
    std::array::from_fn(|i| a[i] + b[i])
}
pub fn sub(a: V3, b: V3) -> V3 {
    std::array::from_fn(|i| a[i] - b[i])
}
pub fn mul(a: V3, k: f32) -> V3 {
    a.map(|v| v * k)
}
pub fn dot(a: V3, b: V3) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
pub fn cross(a: V3, b: V3) -> V3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
pub fn unit(a: V3) -> V3 {
    mul(a, 1.0 / dot(a, a).sqrt().max(1e-12))
}

pub fn q_mul(a: Quat, b: Quat) -> Quat {
    [
        a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
        a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
        a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
        a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
    ]
}
pub fn q_back(a: Quat) -> Quat {
    [-a[0], -a[1], -a[2], a[3]]
}
pub fn q_unit(a: Quat) -> Quat {
    let n = a.iter().map(|v| v * v).sum::<f32>().sqrt().max(1e-12);
    a.map(|v| v / n)
}
pub fn q_turn(q: Quat, v: V3) -> V3 {
    let u = [q[0], q[1], q[2]];
    let t = mul(cross(u, v), 2.0);
    add(add(v, mul(t, q[3])), cross(u, t))
}
/// Degrees around x, y and z, in the order of most engines for characters: y, then x, then z
pub fn q_degrees(d: V3) -> Quat {
    let one = |i: usize| {
        let h = d[i].to_radians() * 0.5;
        let mut q = [0.0, 0.0, 0.0, h.cos()];
        q[i] = h.sin();
        q
    };
    q_mul(q_mul(one(1), one(0)), one(2))
}
pub fn q_mix(a: Quat, mut b: Quat, t: f32) -> Quat {
    let mut d: f32 = (0..4).map(|i| a[i] * b[i]).sum();
    if d < 0.0 {
        b = b.map(|v| -v);
        d = -d;
    }
    if d > 0.9995 {
        return q_unit(std::array::from_fn(|i| a[i] + (b[i] - a[i]) * t));
    }
    let w = d.acos();
    let (x, y) = (((1.0 - t) * w).sin() / w.sin(), (t * w).sin() / w.sin());
    std::array::from_fn(|i| a[i] * x + b[i] * y)
}

/// Where something is: turn, and then move
#[derive(Clone, Copy)]
pub struct Place {
    pub turn: Quat,
    pub at: V3,
}
impl Place {
    pub const NONE: Self = Self { turn: [0.0, 0.0, 0.0, 1.0], at: [0.0; 3] };
    pub fn then(self, inner: Self) -> Self {
        Self { turn: q_mul(self.turn, inner.turn), at: add(self.at, q_turn(self.turn, inner.at)) }
    }
    pub fn of(self, p: V3) -> V3 {
        add(self.at, q_turn(self.turn, p))
    }
}
