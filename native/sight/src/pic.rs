//! Pictures: reading them, cutting them and resizing them as Godot does (core/io/image.cpp), so the numbers stay the same.

use std::fs::File;
use std::io::{BufReader, Cursor, Read};
use std::path::Path;

/// A small file can promise a picture that does not fit in memory
pub const MOST: u64 = 100_000_000;
const SIDE: u64 = 32_768; // a thin strip under MOST would still ask for gigabytes while it is resized
const HEAVY: u64 = 512 << 20;

#[derive(Clone)]
pub struct Pic {
    pub w: usize,
    pub h: usize,
    pub ch: usize, // 3: RGB, 4: RGBA
    pub d: Vec<u8>,
}

pub fn fits(w: u64, h: u64) -> Result<(), String> {
    if w == 0 || h == 0 {
        return Err("the picture has no pixels".into());
    }
    if w > SIDE || h > SIDE || w * h > MOST {
        return Err(format!("{w} x {h} pixels is too large: at most {} million, and {SIDE} a side. Make it smaller first", MOST / 1_000_000));
    }
    Ok(())
}

impl Pic {
    pub fn new(w: usize, h: usize, ch: usize) -> Pic {
        Pic { w, h, ch, d: vec![0; w * h * ch] }
    }

    /// The part at x, y; what falls outside the picture stays clear
    pub fn region(&self, x: i64, y: i64, w: usize, h: usize) -> Pic {
        let mut out = Pic::new(w, h, self.ch);
        let (x0, x1) = (x.max(0), x.saturating_add(w as i64).min(self.w as i64));
        let (y0, y1) = (y.max(0), y.saturating_add(h as i64).min(self.h as i64));
        if x1 > x0 {
            let n = (x1 - x0) as usize * self.ch;
            for row in y0..y1 {
                let a = (row as usize * self.w + x0 as usize) * self.ch;
                let b = ((row - y) as usize * w + (x0 - x) as usize) * self.ch;
                out.d[b..b + n].copy_from_slice(&self.d[a..a + n]);
            }
        }
        out
    }

    pub fn rgb(&self) -> Pic {
        Pic { w: self.w, h: self.h, ch: 3, d: self.d.chunks_exact(self.ch).flat_map(|p| [p[0], p[1], p[2]]).collect() }
    }
}

fn byte(v: f64) -> u8 {
    v.round_ties_even().clamp(0.0, 255.0) as u8
}

fn sinc(x: f32) -> f32 {
    if x == 0.0 {
        return 1.0;
    }
    let p = x * std::f32::consts::PI;
    p.sin() / p
}

/// One direction of Lanczos: for each new place, where its window starts and what each old pixel weighs
fn windows(from: usize, to: usize) -> Vec<(usize, Vec<f32>)> {
    let scale = from as f32 / to as f32;
    let wide = scale.max(1.0); // a larger window only when it shrinks
    let half = (3.0 * wide) as i64;
    (0..to)
        .map(|i| {
            let at = (i as f32 + 0.5) * scale;
            let start = (at as i64 - half + 1).max(0);
            let end = (at as i64 + half).min(from as i64 - 1);
            let k = (start..=end)
                .map(|j| {
                    let x = (j as f32 + 0.5 - at) / wide;
                    if x.abs() >= 3.0 { 0.0 } else { sinc(x) * sinc(x / 3.0) }
                })
                .collect();
            (start as usize, k)
        })
        .collect()
}

pub fn lanczos(im: &Pic, w: usize, h: usize) -> Pic {
    if (w, h) == (im.w, im.h) {
        return im.clone();
    }
    let ch = im.ch;
    let mut mid = vec![0f32; im.h * w * ch];
    for (x, (start, k)) in windows(im.w, w).iter().enumerate() {
        for y in 0..im.h {
            let mut sum = [0f32; 4];
            let mut weight = 0f32;
            for (j, v) in k.iter().enumerate() {
                weight += v;
                let at = (y * im.w + start + j) * ch;
                for c in 0..ch {
                    sum[c] += f32::from(im.d[at + c]) * v;
                }
            }
            for c in 0..ch {
                mid[(y * w + x) * ch + c] = sum[c] / weight;
            }
        }
    }
    let mut out = Pic::new(w, h, ch);
    for (y, (start, k)) in windows(im.h, h).iter().enumerate() {
        for x in 0..w {
            let mut sum = [0f32; 4];
            let mut weight = 0f32;
            for (j, v) in k.iter().enumerate() {
                weight += v;
                let at = ((start + j) * w + x) * ch;
                for c in 0..ch {
                    sum[c] += mid[at + c] * v;
                }
            }
            for c in 0..ch {
                out.d[(y * w + x) * ch + c] = byte(f64::from(sum[c] / weight));
            }
        }
    }
    out
}

fn kernel(x: f64) -> f64 {
    let x = x.abs();
    if x <= 1.0 {
        (1.5 * x - 2.5) * x * x + 1.0
    } else if x < 2.0 {
        ((-0.5 * x + 2.5) * x - 4.0) * x + 2.0
    } else {
        0.0
    }
}

pub fn cubic(im: &Pic, w: usize, h: usize) -> Pic {
    if (w, h) == (im.w, im.h) {
        return im.clone();
    }
    let ch = im.ch;
    let (fx, fy) = (im.w as f64 / w as f64, im.h as f64 / h as f64);
    let mut out = Pic::new(w, h, ch);
    for y in 0..h {
        let oy = y as f64 * fy - 0.5;
        let y1 = oy as i64;
        let dy = oy - y1 as f64;
        for x in 0..w {
            let ox = x as f64 * fx - 0.5;
            let x1 = ox as i64;
            let dx = ox - x1 as f64;
            let mut sum = [0f64; 4];
            for n in -1..3i64 {
                let k1 = kernel(dy - n as f64);
                let y2 = (y1 + n).clamp(0, im.h as i64 - 1) as usize;
                for m in -1..3i64 {
                    let k2 = k1 * kernel(m as f64 - dx);
                    let x2 = (x1 + m).clamp(0, im.w as i64 - 1) as usize;
                    let at = (y2 * im.w + x2) * ch;
                    for c in 0..ch {
                        sum[c] += f64::from(im.d[at + c]) * k2;
                    }
                }
            }
            for c in 0..ch {
                out.d[(y * w + x) * ch + c] = byte(sum[c]);
            }
        }
    }
    out
}

/// 1 to 4 channels to RGBA
fn rgba(w: usize, h: usize, each: usize, raw: &[u8]) -> Result<Pic, String> {
    if raw.len() < w * h * each {
        return Err("the picture is cut short".into());
    }
    let mut d = Vec::with_capacity(w * h * 4);
    for p in raw.chunks_exact(each).take(w * h) {
        d.extend(match each {
            1 => [p[0], p[0], p[0], 255],
            2 => [p[0], p[0], p[0], p[1]],
            3 => [p[0], p[1], p[2], 255],
            _ => [p[0], p[1], p[2], p[3]],
        });
    }
    Ok(Pic { w, h, ch: 4, d })
}

fn from_png(data: &[u8]) -> Result<Pic, String> {
    let e = |e: png::DecodingError| e.to_string();
    let mut dec = png::Decoder::new(Cursor::new(data));
    dec.set_transformations(png::Transformations::EXPAND | png::Transformations::STRIP_16);
    let mut r = dec.read_info().map_err(e)?;
    let (w, h) = (r.info().width, r.info().height);
    fits(w.into(), h.into())?;
    let mut raw = vec![0; r.output_buffer_size().ok_or("the picture is too large")?];
    let got = r.next_frame(&mut raw).map_err(e)?;
    rgba(w as usize, h as usize, got.color_type.samples(), &raw)
}

fn from_jpg(data: &[u8]) -> Result<Pic, String> {
    use zune_core::{bytestream::ZCursor, colorspace::ColorSpace, options::DecoderOptions};
    let options = DecoderOptions::default().jpeg_set_out_colorspace(ColorSpace::RGB).set_max_width(SIDE as usize).set_max_height(SIDE as usize).set_strict_mode(false);
    let mut dec = zune_jpeg::JpegDecoder::new_with_options(ZCursor::new(data), options);
    dec.decode_headers().map_err(|e| format!("{e:?}"))?;
    let (w, h) = dec.dimensions().ok_or("no size in its header")?;
    fits(w as u64, h as u64)?;
    let raw = dec.decode().map_err(|e| format!("{e:?}"))?;
    let each = raw.len() / (w * h);
    rgba(w, h, each.max(1), &raw)
}

fn from_webp(data: &[u8]) -> Result<Pic, String> {
    let mut dec = image_webp::WebPDecoder::new(BufReader::new(Cursor::new(data))).map_err(|e| e.to_string())?;
    let (w, h) = dec.dimensions();
    fits(w.into(), h.into())?;
    let mut raw = vec![0; dec.output_buffer_size().ok_or("the picture is too large")?];
    dec.read_image(&mut raw).map_err(|e| e.to_string())?;
    rgba(w as usize, h as usize, if dec.has_alpha() { 4 } else { 3 }, &raw)
}

/// RGBA, told apart by its first bytes and not by its name
pub fn load(path: &Path) -> Result<Pic, String> {
    let meta = std::fs::metadata(path).map_err(|e| e.to_string())?;
    if !meta.is_file() {
        return Err("it is not a file".into());
    }
    if meta.len() > HEAVY {
        return Err("the file is too large: more than 512 MB".into());
    }
    let mut data = vec![];
    File::open(path).and_then(|f| f.take(HEAVY).read_to_end(&mut data)).map_err(|e| e.to_string())?;
    if data.starts_with(b"\x89PNG") {
        from_png(&data)
    } else if data.starts_with(&[0xFF, 0xD8]) {
        from_jpg(&data)
    } else if data.starts_with(b"RIFF") && data.get(8..12) == Some(b"WEBP") {
        from_webp(&data)
    } else {
        Err("it is not a PNG, a JPG or a WebP".into())
    }
}
