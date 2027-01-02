//! Pictures of a .glb: PNG and JPG to colours, and smaller copies for what is seen from afar.

use crate::draw::share;
use crate::glb::Paper;
use std::borrow::Cow;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::OnceLock;

const LARGEST: usize = 8192; // pixels of a side
const ALL: usize = 64_000_000; // pixels that are kept, of all the pictures

#[derive(Default)]
pub struct Picture {
    pub wide: usize,
    pub high: usize,
    pub rgba: Vec<u8>,
    small: OnceLock<Vec<Picture>>, // each one half of the one before
}

fn linear(v: f32) -> f32 {
    if v <= 0.040_45 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}
/// Of each of the 256 tones, how much light it is
pub fn light() -> &'static [f32; 256] {
    static T: OnceLock<[f32; 256]> = OnceLock::new();
    T.get_or_init(|| std::array::from_fn(|v| linear(v as f32 / 255.0)))
}
/// And back. From a table: it is asked for every pixel
pub fn shown(v: f32) -> u8 {
    static T: OnceLock<Vec<u8>> = OnceLock::new();
    let t = T.get_or_init(|| (0..=16384).map(|i| { let v = (i as f32 / 16384.0).powi(2); ((if v <= 0.003_130_8 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 }) * 255.0).round() as u8 }).collect());
    t[(v.clamp(0.0, 1.0).sqrt() * 16384.0 + 0.5) as usize]
}

impl Picture {
    fn half(&self) -> Self {
        let (w, h, t) = (self.wide.div_ceil(2), self.high.div_ceil(2), light());
        let mut rgba = Vec::with_capacity(w * h * 4);
        for y in 0..h {
            for x in 0..w {
                let (mut sum, mut all) = ([0.0f32; 3], 0.0);
                for k in 0..4 {
                    let at = ((y * 2 + k / 2).min(self.high - 1) * self.wide + (x * 2 + k % 2).min(self.wide - 1)) * 4;
                    let a = f32::from(self.rgba[at + 3]) + 1e-3; // what is clear does not give its colour
                    for (c, s) in sum.iter_mut().enumerate() {
                        *s += t[self.rgba[at + c] as usize] * a;
                    }
                    all += a;
                }
                rgba.extend(sum.map(|s| shown(s / all)));
                rgba.push((all * 0.25) as u8);
            }
        }
        Self { wide: w, high: h, rgba, small: OnceLock::new() }
    }
    fn get(&self, x: i64, y: i64, wrap: [u8; 2]) -> [f32; 4] {
        let put = |v: i64, n: usize, wrap: u8| {
            let n = n as i64;
            (match wrap {
                2 => v.clamp(0, n - 1),
                1 => { let v = v.rem_euclid(n * 2); if v < n { v } else { n * 2 - 1 - v } }
                _ => v.rem_euclid(n),
            }) as usize
        };
        let at = (put(y, self.high, wrap[1]) * self.wide + put(x, self.wide, wrap[0])) * 4;
        let (c, t) = (&self.rgba[at..at + 4], light());
        [t[c[0] as usize], t[c[1] as usize], t[c[2] as usize], f32::from(c[3]) / 255.0]
    }
    /// The colour there. far: how many times each of its pixels goes into one of the photo, as a power of two
    pub fn at(&self, uv: [f32; 2], far: f32, p: &Paper) -> [f32; 4] {
        let level = if p.mips && far > 0.5 { far.round() as usize } else { 0 };
        let me = if level == 0 { self } else {
            let l = self.small.get_or_init(|| {
                let mut l: Vec<Self> = vec![];
                while l.len() < 14 && l.last().unwrap_or(self).wide.max(l.last().unwrap_or(self).high) > 1 {
                    l.push(l.last().unwrap_or(self).half());
                }
                l
            });
            l.get(level.min(l.len()).wrapping_sub(1)).unwrap_or(self)
        };
        let [x, y] = [uv[0] * me.wide as f32, uv[1] * me.high as f32].map(|v| if v.abs() < 1e12 { f64::from(v) } else { 0.0 });
        if p.sharp {
            return me.get(x.floor() as i64, y.floor() as i64, p.wrap);
        }
        let (x, y) = (x - 0.5, y - 0.5);
        let (i, j, u, v) = (x.floor() as i64, y.floor() as i64, (x - x.floor()) as f32, (y - y.floor()) as f32);
        let l = [(0, 0, (1.0 - u) * (1.0 - v)), (1, 0, u * (1.0 - v)), (0, 1, (1.0 - u) * v), (1, 1, u * v)].map(|(a, b, k)| me.get(i + a, j + b, p.wrap).map(|c| c * k));
        std::array::from_fn(|c| l[0][c] + l[1][c] + l[2][c] + l[3][c])
    }
}

/// Width and height, before taking any memory for them
fn size(b: &[u8]) -> Option<(usize, usize)> {
    let two = |at: usize| b.get(at..at + 2).map(|v| usize::from(v[0]) << 8 | usize::from(v[1]));
    if b.starts_with(b"\x89PNG\r\n\x1a\n") {
        let four = |at: usize| Some(two(at)? << 16 | two(at + 2)?);
        return Some((four(16)?, four(20)?));
    }
    let mut at = 2;
    while b.starts_with(&[0xFF, 0xD8]) {
        match (*b.get(at)?, *b.get(at + 1)?) {
            (0xFF, 0xFF) => at += 1,
            (0xFF, k) if (0xC0..=0xCF).contains(&k) && ![0xC4, 0xC8, 0xCC].contains(&k) => return Some((two(at + 7)?, two(at + 5)?)),
            (0xFF, k) if k == 1 || (0xD0..=0xD9).contains(&k) => at += 2,
            (0xFF, _) => at += 2 + two(at + 2)?,
            _ => at += 1,
        }
    }
    None
}
fn png(b: &[u8]) -> Result<Picture, String> {
    let wrong = |e: png::DecodingError| e.to_string();
    let mut d = png::Decoder::new_with_limits(std::io::Cursor::new(b), png::Limits { bytes: LARGEST * LARGEST * 4 });
    d.set_transformations(png::Transformations::EXPAND | png::Transformations::STRIP_16);
    let mut r = d.read_info().map_err(wrong)?;
    let mut raw = vec![0; r.output_buffer_size().filter(|n| *n <= LARGEST * LARGEST * 8).ok_or("it is too large")?];
    let i = r.next_frame(&mut raw).map_err(wrong)?;
    raw.truncate(i.buffer_size());
    Ok(Picture { wide: i.width as usize, high: i.height as usize, rgba: four(raw, i.color_type.samples()), small: OnceLock::new() })
}
/// Greys and colours, with or without what is clear, always in four numbers
fn four(raw: Vec<u8>, each: usize) -> Vec<u8> {
    match each {
        1 => raw.iter().flat_map(|v| [*v, *v, *v, 255]).collect(),
        2 => raw.as_chunks::<2>().0.iter().flat_map(|[v, a]| [*v, *v, *v, *a]).collect(),
        3 => raw.as_chunks::<3>().0.iter().flat_map(|[r, g, b]| [*r, *g, *b, 255]).collect(),
        _ => raw,
    }
}
fn jpg(b: &[u8]) -> Result<Picture, String> {
    use zune_jpeg::zune_core::{bytestream::ZCursor, colorspace::ColorSpace, options::DecoderOptions};
    let how = DecoderOptions::default().set_max_width(LARGEST).set_max_height(LARGEST).jpeg_set_out_colorspace(ColorSpace::RGB);
    let mut d = zune_jpeg::JpegDecoder::new_with_options(ZCursor::new(b), how);
    let raw = d.decode().map_err(|e| e.to_string())?;
    let (wide, high) = d.dimensions().ok_or("it has no size")?;
    let each = raw.len() / (wide * high).max(1);
    Ok(Picture { wide, high, rgba: four(raw, each), small: OnceLock::new() })
}
/// All of them, several at the same time. Large ones are kept smaller, if together they are too many
pub fn read(l: &[Result<Cow<[u8]>, String>]) -> Result<Vec<Result<Picture, String>>, String> {
    let sizes: Vec<(usize, usize)> = l.iter().map(|b| b.as_ref().ok().and_then(|b| size(b)).filter(|s| s.0.max(s.1) <= LARGEST).unwrap_or((0, 0))).collect();
    let kept = |side: usize| sizes.iter().map(|(w, h)| { let k = w.max(h).div_ceil(side).max(1); (w / k) * (h / k) }).sum::<usize>();
    if sizes.iter().map(|(w, h)| w * h).sum::<usize>() > 30 * ALL {
        return Err("its pictures have too many pixels for here".into());
    }
    let side = [LARGEST, 4096, 2048, 1024, 512, 256].into_iter().find(|s| kept(*s) <= ALL).unwrap_or(128);
    let done: Vec<OnceLock<Result<Picture, String>>> = l.iter().map(|_| OnceLock::new()).collect();
    share(l.len(), if sizes.iter().any(|(w, h)| w * h > 1 << 24) { 2 } else { 8 }, &|i| {
        let what = || -> Result<Picture, String> {
            let b = l[i].as_ref().map_err(String::clone)?;
            let (w, h) = size(b).ok_or(if b.starts_with(b"\xabKTX 20") { "it is a KTX2" } else if b.get(8..12) == Some(b"WEBP") { "it is a WebP" } else { "it is neither a PNG nor a JPG" })?;
            if w.max(h) > LARGEST || w * h == 0 {
                return Err(format!("it has {w} x {h} pixels, and up to {LARGEST} are read"));
            }
            let mut p = if b[0] == 0xFF { jpg(b)? } else { png(b)? };
            if p.wide * p.high == 0 || p.rgba.len() != p.wide * p.high * 4 {
                return Err("it is broken".into());
            }
            while p.wide.max(p.high) > side {
                p = p.half();
            }
            Ok(p)
        };
        // the readers are of others: whatever a broken picture does to them stays here
        let _ = done[i].set(catch_unwind(AssertUnwindSafe(what)).unwrap_or_else(|_| Err("it is broken".into())));
    });
    Ok(done.into_iter().map(|d| d.into_inner().unwrap_or_else(|| Err("it was not read".into()))).collect())
}
