//! Few colours, chosen as the eye tells them apart.

#[derive(Clone, Copy, PartialEq)]
pub struct Lab(pub [f32; 3]);

impl Lab {
    pub fn from_linear(c: [f32; 3]) -> Self {
        let q = |a: f32, b: f32, d: f32| (a * c[0] + b * c[1] + d * c[2]).cbrt();
        let (l, m, s) = (q(0.412_221_47, 0.536_332_54, 0.051_445_995), q(0.211_903_5, 0.680_699_5, 0.107_396_96), q(0.088_302_46, 0.281_718_84, 0.629_978_7));
        Self([0.210_454_26 * l + 0.793_617_8 * m - 0.004_072_047 * s, 1.977_998_5 * l - 2.428_592_2 * m + 0.450_593_7 * s, 0.025_904_037 * l + 0.782_771_77 * m - 0.808_675_77 * s])
    }
    pub fn far(self, o: Self) -> f32 {
        (0..3).map(|i| (self.0[i] - o.0[i]).powi(2)).sum::<f32>().sqrt()
    }
    pub fn hex(self) -> String {
        let [l, a, b] = self.0;
        let q = [(0.396_337_78, 0.215_803_76), (-0.105_561_346, -0.063_854_17), (-0.089_484_18, -1.291_485_5)].map(|(x, y)| (l + x * a + y * b).powi(3));
        let c = [[4.076_741_7, -3.307_711_6, 0.230_969_94], [-1.268_438, 2.609_757_4, -0.341_319_4], [-0.004_196_086_3, -0.703_418_6, 1.707_614_7]].map(|m: [f32; 3]| {
            let v = (m[0] * q[0] + m[1] * q[1] + m[2] * q[2]).clamp(0.0, 1.0);
            ((if v <= 0.003_130_8 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 }) * 255.0).round() as u8
        });
        format!("#{:02x}{:02x}{:02x}", c[0], c[1], c[2])
    }
}

/// At most `many` colours, and which one each cell takes. Starts from the farthest apart, so that a small eye keeps its own
pub fn palette(cells: &[Lab], many: usize) -> (Vec<Lab>, Vec<u8>) {
    let mean = |l: &mut dyn Iterator<Item = &Lab>| {
        let (s, n) = l.fold(([0.0f64; 3], 0.0f64), |(s, n), c| (std::array::from_fn(|i| s[i] + f64::from(c.0[i])), n + 1.0));
        Lab(s.map(|v| (v / n.max(1.0)) as f32))
    };
    let mut mids = vec![mean(&mut cells.iter())];
    let mut near: Vec<f32> = cells.iter().map(|c| c.far(mids[0])).collect();
    let mut which = vec![0u8; cells.len()];
    loop {
        for _ in 0..12 {
            let mut moved = false;
            for (i, c) in cells.iter().enumerate() {
                let k = (0..mids.len()).min_by(|a, b| c.far(mids[*a]).total_cmp(&c.far(mids[*b]))).unwrap_or(0);
                moved |= which[i] != k as u8;
                which[i] = k as u8;
                near[i] = c.far(mids[k]);
            }
            for (k, m) in mids.iter_mut().enumerate() {
                if which.contains(&(k as u8)) {
                    *m = mean(&mut cells.iter().zip(&which).filter(|(_, w)| usize::from(**w) == k).map(|(c, _)| c));
                }
            }
            if !moved {
                break;
            }
        }
        if mids.len() == many {
            break;
        }
        // the next one goes where most is lost: far from what there is, and more than a speck
        let worst = |k: u8| cells.iter().zip(&which).zip(&near).filter(|((_, w), _)| **w == k).map(|(_, d)| f64::from(*d).powi(2)).sum::<f64>();
        let Some(k) = (0..mids.len() as u8).max_by(|a, b| worst(*a).total_cmp(&worst(*b))) else { break };
        let Some(i) = (0..cells.len()).filter(|&i| which[i] == k).max_by(|a, b| near[*a].total_cmp(&near[*b])) else { break };
        if near[i] < 0.02 {
            break;
        }
        mids.push(cells[i]);
    }
    let used: Vec<usize> = (0..mids.len()).filter(|k| which.contains(&(*k as u8))).collect();
    let new: Vec<u8> = (0..mids.len()).map(|k| used.iter().position(|u| *u == k).unwrap_or(0) as u8).collect();
    (used.iter().map(|k| mids[*k]).collect(), which.iter().map(|k| new[usize::from(*k)]).collect())
}
