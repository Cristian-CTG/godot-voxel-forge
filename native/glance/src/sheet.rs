//! Photos side by side over dark paper, with their name, and rulers in metres where there is no perspective.

use crate::draw::Camera;
use crate::maths::*;

const DARK: [u8; 3] = [64, 64, 68];
const LINE: [u8; 3] = [158, 184, 204];
/// Letters of 3 x 5: each digit is a row, from above
const LETTERS: &[(char, &str)] = &[
    ('0', "75557"), ('1', "26227"), ('2', "71747"), ('3', "71717"), ('4', "55711"), ('5', "74717"), ('6', "74757"), ('7', "71122"), ('8', "75757"), ('9', "75717"),
    ('a', "25755"), ('b', "65656"), ('c', "34443"), ('d', "65556"), ('e', "74647"), ('f', "74644"), ('g', "34553"), ('h', "55755"), ('i', "72227"), ('j', "11152"), ('k', "55655"), ('l', "44447"), ('m', "57755"),
    ('n', "65555"), ('o', "25552"), ('p', "65644"), ('q', "25563"), ('r', "65655"), ('s', "34216"), ('t', "72222"), ('u', "55557"), ('v', "55552"), ('w', "55775"), ('x', "55255"), ('y', "55222"), ('z', "71247"),
    ('.', "00002"), ('-', "00700"), ('/', "11244"),
];

pub struct Tile {
    pub rgba: Vec<u8>,
    pub wide: usize,
    pub high: usize,
    pub name: String,
    pub marks: Vec<(usize, [f32; 2])>,
}
pub struct Page {
    pub rgb: Vec<u8>,
    pub wide: usize,
    pub high: usize,
}
impl Page {
    fn dot(&mut self, x: i32, y: i32, c: [u8; 3]) {
        if (0..self.wide as i32).contains(&x) && (0..self.high as i32).contains(&y) {
            let i = (y as usize * self.wide + x as usize) * 3;
            self.rgb[i..i + 3].copy_from_slice(&c);
        }
    }
    fn write(&mut self, x: i32, y: i32, text: &str, big: i32, c: [u8; 3]) {
        for (back, c) in [(1, [20, 20, 22]), (0, c)] { // on any colour
            for (i, l) in text.chars().enumerate() {
                let Some((_, rows)) = LETTERS.iter().find(|k| k.0 == l.to_ascii_lowercase()) else { continue };
                for (r, bits) in rows.bytes().enumerate() {
                    for k in (0..3).filter(|k| (bits - b'0') >> (2 - k) & 1 == 1) {
                        for p in 0..big * big {
                            self.dot(x + (i as i32 * 4 + k) * big + p % big + back, y + r as i32 * big + p / big + back, c);
                        }
                    }
                }
            }
        }
    }
    fn ring(&mut self, x: f32, y: f32, r: f32) {
        let n = (r * 8.0) as i32;
        for i in 0..n {
            let a = i as f32 / n as f32 * std::f32::consts::TAU;
            for k in [0.0, 0.7, 1.4] {
                self.dot((x + a.cos() * (r + k)) as i32, (y + a.sin() * (r + k)) as i32, [255, 40, 60]);
            }
        }
    }
    /// Real places along the left side and the bottom
    fn rulers(&mut self, at: [usize; 2], [w, h]: [usize; 2], cam: &Camera) {
        let k = h as f32 / cam.lens; // pixels of a metre
        let long = h as f32 / k;
        let step = [0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 500.0, 1e3].into_iter().find(|s| long / s <= 10.0).unwrap_or(1e4);
        let cm = step < 0.1;
        for (way, size) in [(cam.right, w), (cam.up, h)] {
            let Some(ax) = (0..3).find(|i| way[*i].abs() > 0.999) else { continue };
            let tall = size == h && way == cam.up;
            let (flip, mid) = (way[ax].signum(), dot(cam.at, way));
            let half = size as f32 * 0.5 / k;
            for i in ((mid - half) / step).ceil() as i64..=((mid + half) / step).floor() as i64 {
                let v = i as f32 * step;
                let p = (size as f32 * 0.5 + (v - mid) * k * if tall { -1.0 } else { 1.0 }) as i32;
                let text = { let v = v * flip * if cm { 100.0 } else { 1.0 }; let t = if cm && step >= 0.01 || step >= 1.0 { format!("{v:.0}") } else { format!("{v:.1}") }; if t.trim_start_matches('-').chars().all(|c| "0.".contains(c)) { "0".into() } else { t } };
                let (x, y) = (at[0] as i32, at[1] as i32);
                if tall {
                    (0..6).for_each(|d| self.dot(x + d, y + p, LINE));
                    if p > 30 && p < h as i32 - 26 { self.write(x + 9, y + p - 5, &text, 2, LINE) }
                } else {
                    (0..6).for_each(|d| self.dot(x + p, y + h as i32 - 1 - d, LINE));
                    if p > 34 && p < w as i32 - 16 && (size as f32 / (step * k) < 7.0 || i % 2 == 0) { self.write(x + p - text.len() as i32 * 4, y + h as i32 - 18, &text, 2, LINE) }
                }
            }
        }
        self.write((at[0] + w) as i32 - 22, at[1] as i32 + 6, if cm { "cm" } else { "m" }, 2, LINE);
    }
}
/// Rows of photos. Those of a row are equally large
pub fn page(rows: &[Vec<(Tile, Option<Camera>)>]) -> Page {
    let wide = rows.iter().map(|r| r.iter().map(|t| t.0.wide).sum()).max().unwrap_or(1);
    let high = rows.iter().map(|r| r.iter().map(|t| t.0.high).max().unwrap_or(0)).sum();
    let mut out = Page { rgb: DARK.repeat(wide * high), wide, high };
    let mut y0 = 0;
    for r in rows {
        let mut x0 = 0;
        for (t, cam) in r {
            for (y, line) in t.rgba.chunks(t.wide * 4).enumerate() {
                for (x, c) in line.as_chunks::<4>().0.iter().enumerate() {
                    let a = u32::from(c[3]);
                    let i = ((y0 + y) * wide + x0 + x) * 3;
                    for k in 0..3 {
                        out.rgb[i + k] = ((u32::from(c[k]) * a + u32::from(DARK[k]) * (255 - a)) / 255) as u8;
                    }
                }
            }
            if let Some(c) = cam {
                out.rulers([x0, y0], [t.wide, t.high], c);
            }
            out.write(x0 as i32 + 8, y0 as i32 + 7, &t.name, 2, [240, 240, 240]);
            for (i, [x, y]) in &t.marks {
                let (x, y) = (x0 as f32 + x, y0 as f32 + y);
                out.ring(x, y, 12.0);
                out.write(x as i32 + 15, y as i32 - 12, &i.to_string(), 2, [255, 120, 110]);
            }
            x0 += t.wide;
        }
        y0 += r.iter().map(|t| t.0.high).max().unwrap_or(0);
    }
    out
}
