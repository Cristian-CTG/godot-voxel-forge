//! The sheet: pictures side by side with names, rulers and marks. A port of _print, _draw_paper, _rulers and _pixels of
//! studio.gd, which draws with Godot's canvas; here a few shapes are painted by hand. Coordinates are f32, as Vector2.

use crate::pic::{self, Pic};
use fontdue::{Font, FontSettings};

const HEAD: f32 = 34.0;
const MOST_HIGH: f32 = 8000.0; // a very tall picture is shown smaller, not on a sheet of a million rows
const DARK: [f32; 4] = [0.075, 0.082, 0.092, 1.0];
const LINE: [f32; 4] = [0.62, 0.72, 0.80, 0.9];
const WHITE: [f32; 4] = [1.0, 1.0, 1.0, 1.0];
const BLACK: [f32; 4] = [0.0, 0.0, 0.0, 1.0];
const YELLOW: [f32; 4] = [1.0, 0.95, 0.2, 1.0];
const PINK: [f32; 4] = [1.0, 0.15, 0.75, 1.0];

/// Open Sans SemiBold, the letters Godot draws with, cut down to Latin (SIL Open Font License, see font/OFL.txt)
const FONT: &[u8] = include_bytes!("../font/OpenSans-SemiBold-latin.ttf");

pub struct Ruler {
    pub k: f32, // pixels of the picture in a metre
    pub zero: (f32, f32),
}

pub struct Grid {
    pub from: (f32, f32),
    pub k: f64,
    pub marks: Vec<(String, [f32; 2])>,
    pub found: Vec<[f32; 2]>,
    pub lines: Vec<([f32; 4], [f32; 4])>, // ends, colour
}

pub struct Panel {
    pub name: String,
    pub image: Pic,
    pub ruler: Option<Ruler>,
    pub grid: Option<Grid>,
    pub tones: Vec<[f32; 3]>,
}

#[derive(Clone, Copy)]
struct Area {
    x: f32,
    y: f32,
    w: f32,
    h: f32,
}
impl Area {
    fn has(&self, p: (f32, f32)) -> bool {
        p.0 >= self.x && p.1 >= self.y && p.0 < self.x + self.w && p.1 < self.y + self.h
    }
}

struct Canvas {
    im: Pic,
    font: Font,
}

impl Canvas {
    fn dot(&mut self, x: i64, y: i64, c: [f32; 4], cover: f32) {
        if x < 0 || y < 0 || x >= self.im.w as i64 || y >= self.im.h as i64 {
            return;
        }
        let a = (c[3] * cover).clamp(0.0, 1.0);
        let at = (y as usize * self.im.w + x as usize) * 3;
        for i in 0..3 {
            let was = f32::from(self.im.d[at + i]);
            self.im.d[at + i] = (was + (c[i] * 255.0 - was) * a).round().clamp(0.0, 255.0) as u8;
        }
    }

    /// Pixels of the sheet that a shape between these corners may touch
    fn reach(&self, x0: f32, y0: f32, x1: f32, y1: f32) -> (std::ops::Range<i64>, std::ops::Range<i64>) {
        let clip = |v: f32, most: usize| (v as i64).clamp(0, most as i64);
        (clip(x0.floor(), self.im.w)..clip(x1.ceil(), self.im.w), clip(y0.floor(), self.im.h)..clip(y1.ceil(), self.im.h))
    }

    /// Filled, by the middle of each pixel
    fn fill(&mut self, r: Area, c: [f32; 4]) {
        let (xs, ys) = self.reach(r.x, r.y, r.x + r.w, r.y + r.h);
        for y in ys {
            for x in xs.clone() {
                if r.has((x as f32 + 0.5, y as f32 + 0.5)) {
                    self.dot(x, y, c, 1.0);
                }
            }
        }
    }

    /// The border of a rectangle, the line centred on its edge
    fn frame(&mut self, r: Area, c: [f32; 4], wide: f32) {
        let h = wide * 0.5;
        self.fill(Area { x: r.x - h, y: r.y - h, w: r.w + wide, h: wide }, c);
        self.fill(Area { x: r.x - h, y: r.y + r.h - h, w: r.w + wide, h: wide }, c);
        self.fill(Area { x: r.x - h, y: r.y + h, w: wide, h: r.h - wide }, c);
        self.fill(Area { x: r.x + r.w - h, y: r.y + h, w: wide, h: r.h - wide }, c);
    }

    /// A straight line along an axis, one pixel wide and sharp
    fn rule(&mut self, a: (f32, f32), b: (f32, f32), c: [f32; 4]) {
        if a.0 == b.0 {
            self.fill(Area { x: a.0 - 0.5, y: a.1.min(b.1), w: 1.0, h: (b.1 - a.1).abs() }, c);
        } else {
            self.fill(Area { x: a.0.min(b.0), y: a.1 - 0.5, w: (b.0 - a.0).abs(), h: 1.0 }, c);
        }
    }

    fn line(&mut self, a: (f32, f32), b: (f32, f32), c: [f32; 4], wide: f32) {
        let m = wide * 0.5 + 1.0;
        let (xs, ys) = self.reach(a.0.min(b.0) - m, a.1.min(b.1) - m, a.0.max(b.0) + m, a.1.max(b.1) + m);
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let long = (dx * dx + dy * dy).max(1e-6);
        for y in ys {
            for x in xs.clone() {
                let (px, py) = (x as f32 + 0.5 - a.0, y as f32 + 0.5 - a.1);
                let t = ((px * dx + py * dy) / long).clamp(0.0, 1.0);
                let far = (px - t * dx).hypot(py - t * dy);
                let cover = (wide * 0.5 + 0.5 - far).clamp(0.0, 1.0);
                if cover > 0.0 {
                    self.dot(x, y, c, cover);
                }
            }
        }
    }

    fn ring(&mut self, p: (f32, f32), radius: f32, c: [f32; 4], wide: f32) {
        let m = radius + wide + 1.0;
        let (xs, ys) = self.reach(p.0 - m, p.1 - m, p.0 + m, p.1 + m);
        for y in ys {
            for x in xs.clone() {
                let far = ((x as f32 + 0.5 - p.0).hypot(y as f32 + 0.5 - p.1) - radius).abs();
                let cover = (wide * 0.5 + 0.5 - far).clamp(0.0, 1.0);
                if cover > 0.0 {
                    self.dot(x, y, c, cover);
                }
            }
        }
    }

    /// A picture stretched into a rectangle, smoothing between its pixels
    fn picture(&mut self, im: &Pic, r: Area) {
        let (xs, ys) = self.reach(r.x, r.y, r.x + r.w, r.y + r.h);
        for y in ys {
            for x in xs.clone() {
                let p = (x as f32 + 0.5, y as f32 + 0.5);
                if !r.has(p) {
                    continue;
                }
                let u = ((p.0 - r.x) / r.w * im.w as f32 - 0.5).clamp(0.0, (im.w - 1) as f32);
                let v = ((p.1 - r.y) / r.h * im.h as f32 - 0.5).clamp(0.0, (im.h - 1) as f32);
                let (x0, y0) = (u as usize, v as usize);
                let (x1, y1) = ((x0 + 1).min(im.w - 1), (y0 + 1).min(im.h - 1));
                let (fx, fy) = (u - x0 as f32, v - y0 as f32);
                let mix = |c: usize| {
                    let at = |x: usize, y: usize| f32::from(im.d[(y * im.w + x) * im.ch + c]);
                    let top = at(x0, y0) + (at(x1, y0) - at(x0, y0)) * fx;
                    let low = at(x0, y1) + (at(x1, y1) - at(x0, y1)) * fx;
                    (top + (low - top) * fy) / 255.0
                };
                let alpha = if im.ch == 4 { mix(3) } else { 1.0 };
                self.dot(x, y, [mix(0), mix(1), mix(2), alpha], 1.0);
            }
        }
    }

    /// Text with its baseline at `at`; `rim` > 0 paints only a thick shadow of the letters, that far around them
    fn text(&mut self, at: (f32, f32), text: &str, size: f32, c: [f32; 4], rim: f32) {
        let mut pen = at.0;
        let base = at.1.round() as i64;
        let far = rim.ceil() as i64;
        let mut ink: std::collections::HashMap<(i64, i64), f32> = Default::default(); // overlapping letters must not darken twice
        for ch in text.chars() {
            let (m, bits) = self.font.rasterize(ch, size);
            let left = pen.round() as i64 + i64::from(m.xmin);
            let top = base - i64::from(m.ymin) - m.height as i64;
            for (i, v) in bits.iter().enumerate().filter(|(_, v)| **v > 0) {
                let (x, y) = (left + (i % m.width) as i64, top + (i / m.width) as i64);
                for dy in -far..=far {
                    for dx in -far..=far {
                        let near = (rim + 0.5 - (dx as f32).hypot(dy as f32)).clamp(0.0, 1.0);
                        let cover = f32::from(*v) / 255.0 * if rim > 0.0 { near } else { 1.0 };
                        let was = ink.entry((x + dx, y + dy)).or_insert(0.0);
                        *was = was.max(cover);
                    }
                }
            }
            pen += m.advance_width;
        }
        for ((x, y), cover) in ink {
            self.dot(x, y, c, cover);
        }
    }

    /// Yellow or white words readable over anything: a dark rim first
    fn label(&mut self, at: (f32, f32), text: &str, size: f32, c: [f32; 4], rim: f32, dark: f32) {
        self.text(at, text, size, [0.0, 0.0, 0.0, dark], rim);
        self.text(at, text, size, c, 0.0);
    }

    /// Lines every so many pixels of the picture itself, and what was marked on it
    fn pixels(&mut self, r: Area, zoom: f32, g: &Grid) {
        let k = g.k * f64::from(zoom);
        let mut step = 1i64;
        for w in [1, 2, 5, 10, 20, 50, 100, 200, 500] {
            step = w;
            if w as f64 * k >= 34.0 {
                break;
            }
        }
        for (ax, (from, size)) in [(g.from.0, r.w), (g.from.1, r.h)].into_iter().enumerate() {
            let from = f64::from(from);
            let first = (from / step as f64).ceil() as i64;
            let last = ((from + f64::from(size) / k) / step as f64).floor() as i64;
            for i in first..=last.min(first.saturating_add(20_000)) {
                let v = i.saturating_mul(step);
                let p = (f64::from(if ax == 0 { r.x } else { r.y }) + (v as f64 - from) * k) as f32;
                let strong = i % 5 == 0;
                let blue = [0.2, 0.95, 1.0, if strong { 0.55 } else { 0.22 }];
                if ax == 0 {
                    self.rule((p, r.y), (p, r.y + r.h), blue);
                } else {
                    self.rule((r.x, p), (r.x + r.w, p), blue);
                }
                if i % 2 != 0 && !strong {
                    continue;
                }
                let at = if ax == 0 { (p + 2.0, r.y + r.h - 5.0) } else { (r.x + 3.0, p - 2.0) };
                self.label(at, &v.to_string(), 12.0, [1.0, 0.95, 0.4, 1.0], 1.5, 0.85);
            }
        }
        let to = |x: f32, y: f32| (r.x + (x - g.from.0) * k as f32, r.y + (y - g.from.1) * k as f32);
        for (l, colour) in &g.lines {
            let (a, b) = (to(l[0], l[1]), to(l[2], l[3]));
            if r.has(a) && r.has(b) {
                self.line(a, b, *colour, 2.5);
            }
        }
        for (name, m) in &g.marks {
            let p = to(m[0], m[1]);
            if !r.has(p) {
                continue;
            }
            self.ring(p, 6.0, BLACK, 3.5);
            self.ring(p, 6.0, YELLOW, 1.5);
            self.label((p.0 + 8.0, p.1 - 6.0), name, 13.0, YELLOW, 1.8, 1.0);
        }
        for m in &g.found {
            // where the solved point falls
            let p = to(m[0], m[1]);
            if r.has(p) {
                for d in [(5.0, 5.0), (5.0, -5.0)] {
                    self.line((p.0 - d.0, p.1 - d.1), (p.0 + d.0, p.1 + d.1), PINK, 2.0);
                }
            }
        }
    }

    /// Real coordinates along the bottom and the left side, in centimetres or metres
    fn rulers(&mut self, r: Area, zoom: f32, q: &Ruler) {
        let k = q.k * zoom;
        let s = step(f64::from(r.h / k));
        let zero = (r.x + q.zero.0 * zoom, r.y + q.zero.1 * zoom);
        let cm = s < 0.1;
        for axis in 0..2 {
            let (low, high, z) = if axis == 0 { (r.x, r.x + r.w, zero.0) } else { (r.y, r.y + r.h, zero.1) };
            let first = (f64::from((low - z) / k) / s).ceil() as i64;
            let last = (f64::from((high - z) / k) / s).floor() as i64;
            for i in first..=last.min(first.saturating_add(2000)) {
                let along = z + (i as f64 * s) as f32 * k;
                let p = if axis == 0 { (along, r.y + r.h) } else { (r.x, along) };
                if p.1 < r.y + 30.0 {
                    continue;
                }
                self.rule(p, if axis == 0 { (p.0, p.1 - 7.0) } else { (p.0 + 7.0, p.1) }, LINE);
                if axis == 0 && p.0 < r.x + 44.0 {
                    continue;
                }
                let v = i as f64 * s * if axis == 0 { 1.0 } else { -1.0 };
                let mut t = if cm {
                    format!("{:.*}", usize::from(s < 0.01), v * 100.0)
                } else {
                    format!("{:.*}", usize::from(s < 1.0), v)
                };
                if t == "-0" || t == "-0.0" {
                    t.remove(0);
                }
                let shift = if axis == 0 { (-10.0, -10.0) } else { (10.0, 5.0) };
                self.text((p.0 + shift.0, p.1 + shift.1), &t, 11.0, LINE, 0.0);
            }
        }
        self.text((r.x + r.w - 30.0, r.y + 20.0), if cm { "cm" } else { "m" }, 13.0, LINE, 0.0);
    }
}

fn step(size: f64) -> f64 {
    [0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0].into_iter().find(|s| size / s <= 12.0).unwrap_or(50.0)
}

/// Puts the panels on one sheet. `cols` 0: as many as their number asks
pub fn print(title: &str, panels: Vec<Panel>, cols: usize) -> Result<Pic, String> {
    let many = panels.len();
    let first = panels.first().ok_or("nothing to draw")?;
    let asked = cols > 0;
    let cols = match (cols, many) {
        (c, _) if c > 0 => c,
        (_, 1) => 1,
        (_, 2..=4) => 2,
        (_, 5..=9) => 3,
        (_, 10..=16) => 4,
        _ => 6,
    };
    let rows = many.div_ceil(cols);
    let mut wide = if asked && many > 1 { 1600 } else if many > 1 { 1380 } else { first.image.w.max(960) };
    let mut cell = if many > 1 {
        let c = (wide / cols) as f32;
        (c, (f64::from(c) * 0.75) as f32)
    } else {
        let (w, h) = (first.image.w as f32, first.image.h as f32);
        (w * wide as f32 / w, h * wide as f32 / w)
    };
    if many == 1 && cell.1 > MOST_HIGH {
        cell = (cell.0 * MOST_HIGH / cell.1, MOST_HIGH);
        wide = (cell.0.ceil() as usize).max(96);
    }
    let high = (HEAD + (rows as f32 * cell.1).ceil()) as usize;
    pic::fits(wide as u64, high as u64).map_err(|e| format!("the sheet: {e}"))?;
    let font = Font::from_bytes(FONT, FontSettings::default()).map_err(|e| e.to_string())?;
    let mut c = Canvas { im: Pic::new(wide, high, 3), font };
    c.fill(Area { x: 0.0, y: 0.0, w: wide as f32, h: high as f32 }, DARK);
    c.text((10.0, 23.0), title, 17.0, [0.93, 0.95, 0.97, 1.0], 0.0);
    for (i, q) in panels.iter().enumerate() {
        let (iw, ih) = (q.image.w as f32, q.image.h as f32);
        let zoom = f32::min(cell.0 / iw, cell.1 / ih);
        let at = ((i % cols) as f32 * cell.0, (i / cols) as f32 * cell.1 + HEAD);
        let r = Area { x: at.0 + (cell.0 - iw * zoom) * 0.5, y: at.1 + (cell.1 - ih * zoom) * 0.5, w: iw * zoom, h: ih * zoom };
        c.picture(&q.image, r);
        c.frame(Area { x: at.0, y: at.1, w: cell.0, h: cell.1 }, DARK, 3.0);
        c.label((r.x + 10.0, r.y + 22.0), &q.name, 16.0, WHITE, 1.8, 0.7);
        if let Some(ruler) = &q.ruler {
            // lines over the picture every step of the ruler: a place can be named with two numbers
            let z = (r.x + ruler.zero.0 * zoom, r.y + ruler.zero.1 * zoom);
            let gap = (step(f64::from(r.h / (ruler.k * zoom))) * f64::from(ruler.k) * f64::from(zoom)) as f32;
            for axis in 0..2 {
                for i in -40..41 {
                    let p = if axis == 0 { z.0 } else { z.1 } + i as f32 * gap;
                    let (low, high) = if axis == 0 { (r.x, r.x + r.w) } else { (r.y, r.y + r.h) };
                    if p <= low || p >= high {
                        continue;
                    }
                    let blue = [0.2, 0.9, 1.0, if i == 0 { 0.8 } else { 0.28 }];
                    if axis == 0 {
                        c.rule((p, r.y), (p, r.y + r.h), blue);
                    } else {
                        c.rule((r.x, p), (r.x + r.w, p), blue);
                    }
                }
            }
        }
        if let Some(g) = &q.grid {
            c.pixels(r, zoom, g);
        }
        if let Some(ruler) = q.ruler.as_ref().filter(|q| q.k > 0.0) {
            c.rulers(r, zoom, ruler);
        }
        for (n, t) in q.tones.iter().enumerate() {
            let square = Area { x: r.x + 10.0 + n as f32 * 34.0, y: r.y + r.h - 40.0, w: 30.0, h: 30.0 };
            c.fill(square, [t[0], t[1], t[2], 1.0]);
            c.frame(square, WHITE, 1.0);
        }
    }
    Ok(c.im)
}
