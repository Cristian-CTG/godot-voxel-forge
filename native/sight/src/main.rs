//! sight: reads a picture and answers with text and an annotated picture, without Godot. One question in, one JSON line out.
//!     sight ask.json     or the question on standard input
//! The questions are the ones studio.py sends to studio.gd (op trace and op look), plus op figure and op sheet. See SPEC.md.

mod figure;
mod paper;
mod pic;
mod sheet;
#[path = "../../forge/src/png.rs"]
mod png_out;

use figure::{Ask, Figure};
use paper::{Grid, Panel, Ruler};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

struct Done {
    text: String,
    image: Option<String>,
}

fn words<'a>(q: &'a Value, key: &str) -> Result<&'a str, String> {
    q[key].as_str().filter(|s| !s.is_empty()).ok_or(format!("the question needs {key}"))
}

fn numbers<const N: usize>(v: &Value) -> Option<[f64; N]> {
    let list = v.as_array().filter(|l| l.len() >= N)?;
    let mut out = [0.0; N];
    for (o, v) in out.iter_mut().zip(list) {
        *o = v.as_f64().filter(|v| v.is_finite())?;
    }
    Some(out)
}

fn optional<const N: usize>(q: &Value, key: &str) -> Result<Option<[f64; N]>, String> {
    match &q[key] {
        Value::Null => Ok(None),
        v if v.as_array().is_some_and(Vec::is_empty) => Ok(None),
        v => numbers(v).map(Some).ok_or(format!("{key} is {N} numbers")),
    }
}

fn file_name(path: &str) -> String {
    Path::new(path).file_name().map_or_else(|| path.into(), |n| n.to_string_lossy().into_owned())
}

fn read(path: &str) -> Result<pic::Pic, String> {
    pic::load(Path::new(path)).map_err(|e| format!("The reference could not be read: {path} ({e})"))
}

fn figure_of(q: &Value) -> Result<Figure, String> {
    let ask = Ask { crop: optional(q, "crop")?, limit: q["limit"].as_f64().unwrap_or(9.0), figure: q["figure"].as_f64().unwrap_or(0.0) as i64 };
    figure::figure(read(words(q, "reference")?)?, &ask)
}

fn save(out: &str, data: &[u8]) -> Result<(), String> {
    std::fs::write(out, data).map_err(|e| format!("The picture could not be saved: {e}"))
}

fn draw(q: &Value, title: &str, list: Vec<Panel>, cols: usize) -> Result<String, String> {
    let out = words(q, "out")?;
    let sheet = paper::print(title, list, cols)?;
    save(out, &png_out::write(&sheet.d, sheet.w, sheet.h))?;
    Ok(out.into())
}

/// Reads a reference: proportions as numbers, so nobody has to guess them by eye
fn trace(q: &Value) -> Result<Done, String> {
    let f = figure_of(q)?;
    let b = f.box_;
    let (tall, wide) = (q["tall"].as_f64().filter(|v| *v > 0.0), q["wide"].as_f64().filter(|v| *v > 0.0));
    let real = tall.or(wide.map(|v| v * b.h as f64 / b.w as f64)).unwrap_or(1.0);
    let guess = tall.is_none() && wide.is_none();
    let rows = figure::profile(&f.mask, f.w, b);
    let on = |x: i64, y: i64| f.mask[y as usize * f.w + x as usize];
    let mut same = 0;
    for y in b.y..b.end().1 {
        for x in b.x..b.end().0 {
            same += usize::from(on(x, y) == on(b.x + b.end().0 - 1 - x, y));
        }
    }
    let mirror = same as f64 / (b.w * b.h) as f64;
    let mut lines = vec![format!(
        "Figure: {:.3} wide x {:.3} tall{}. {}",
        real * b.w as f64 / b.h as f64,
        real,
        if guess { "" } else { " m" },
        if guess { "No real measure was given, so its height is 1: give tall or wide" } else { "The rest comes from the measure you gave" }
    )];
    if f.count > 1 {
        let number = (q["figure"].as_f64().unwrap_or(1.0) as i64).max(1);
        lines.push(format!("There are {} figures, left to right. This is number {number}; ask for the others with figure", f.count));
    }
    if b.x <= 1 || b.y <= 1 || b.end().0 >= f.w as i64 - 1 || b.end().1 >= f.h as i64 - 1 {
        lines.push("CAREFUL: it touches the edge of the picture. Either it is cut, or the background was taken for figure: check it in the picture".into());
    }
    let what = if mirror > 0.95 { ": it is seen from the front or the back, or it is symmetric" } else { ": it is seen from the side or at an angle, or it is not symmetric" };
    lines.push(format!("Its two halves are {:.0} % equal{what}", mirror * 100.0));
    if f.holes > 0 {
        lines.push(format!("{} areas inside it have the colour of the background and were taken for openings. If they are part of the figure (white on white), use a picture with another background", f.holes));
    }
    lines.push("Outline from the ground up. Height from-to: left edge, right edge (from the middle), width".into());
    let n = rows.len() as f64;
    for (from, to, left, right) in figure::bands(&rows, 14) {
        lines.push(format!("  {:.3}-{:.3}: {:+.3}, {:+.3}, {:.3}", from as f64 * real / n, to as f64 * real / n, left * real, right * real, (right - left) * real));
    }
    lines.push("Colours, as they look in the picture (its light included). Code for albedo_color; share; where: x from-to, height from-to".into());
    let tones = figure::tones(&f);
    for t in &tones {
        lines.push(format!(
            "  Color({:.2}, {:.2}, {:.2}); {:.0} %; x {:+.2} to {:+.2}, {:.2} to {:.2}",
            t.c[0],
            t.c[1],
            t.c[2],
            t.share * 100.0,
            t.box_[0] * real,
            t.box_[1] * real,
            t.box_[2] * real,
            t.box_[3] * real
        ));
    }
    // as Godot writes a number of JSON, which is always a float there: 12.0; without it, the whole number 9
    let limit = q["limit"].as_f64().map_or("9".into(), |v| format!("{v:?}"));
    lines.push(format!("CHECK in the picture that the outline follows the figure. If it takes a shadow or loses a part, change limit (now {limit}) or crop"));

    let mut line = f.image.clone();
    for y in 0..f.h {
        for x in 0..f.w {
            let i = y * f.w + x;
            let p = &mut line.d[i * 4..i * 4 + 4];
            if f.mask[i] == 0 {
                for (v, to) in p.iter_mut().zip([0.12f32, 0.13, 0.15, 1.0]) {
                    let was = f32::from(*v) / 255.0;
                    *v = ((was + (to - was) * 0.75) * 255.0).round() as u8;
                }
            } else if x == 0 || y == 0 || x == f.w - 1 || y == f.h - 1 || [i - 1, i + 1, i - f.w, i + f.w].iter().any(|&j| f.mask[j] == 0) {
                p.copy_from_slice(&[255, 38, 191, 255]);
            }
        }
    }
    let ruler = Ruler { k: (b.h as f64 / real) as f32, zero: (b.x as f32 + b.w as f32 * 0.5, b.end().1 as f32) };
    let list = vec![
        Panel { name: "REFERENCE".into(), image: f.image.clone(), ruler: Some(ruler), grid: None, tones: vec![] },
        Panel { name: "WHAT WAS UNDERSTOOD".into(), image: line, ruler: None, grid: None, tones: tones.iter().map(|t| t.c).collect() },
    ];
    let image = draw(q, &file_name(words(q, "reference")?), list, 0)?;
    Ok(Done { text: lines.join("\n"), image: Some(image) })
}

fn colour(s: &str) -> [f32; 4] {
    let hex = s.trim_start_matches('#');
    let pair = |i: usize| hex.get(i..i + 2).and_then(|h| u8::from_str_radix(h, 16).ok()).map_or(1.0, |v| f32::from(v) / 255.0);
    [pair(0), pair(2), pair(4), pair(6)]
}

fn point(v: &Value) -> Option<[f32; 2]> {
    numbers::<2>(v).map(|p| [p[0] as f32, p[1] as f32])
}

/// A picture, or a part of it, made large with a grid in its own pixels
fn zoomed(im: pic::Pic, r: &Value, wide: usize) -> Result<Panel, String> {
    let im = im.rgb();
    let (mut x, mut y, mut w, mut h) = (0i64, 0i64, im.w as i64, im.h as i64);
    if let Some(z) = optional::<4>(r, "zone")? {
        let (zx, zy) = (z[0] as i64, z[1] as i64);
        let (ex, ey) = (zx.saturating_add((z[2] - z[0]) as i64), zy.saturating_add((z[3] - z[1]) as i64));
        (x, y) = (zx.max(0), zy.max(0));
        (w, h) = (ex.min(w) - x, ey.min(h) - y);
        if w <= 0 || h <= 0 {
            return Err(format!("zone is outside the picture, which is {} x {} pixels: give left, top, right, bottom", im.w, im.h));
        }
    }
    let part = im.region(x, y, w as usize, h as usize);
    let wide = wide as f64;
    let k = f64::min(wide / w as f64, wide * if wide > 1000.0 { 0.95 } else { 0.75 } / h as f64);
    let small = pic::cubic(&part, ((w as f64 * k) as usize).max(1), ((h as f64 * k) as usize).max(1));
    let named = |key: &str| r[key].as_object().into_iter().flatten().filter_map(|(n, p)| point(p).map(|p| (n.clone(), p)));
    let grid = Grid {
        from: (x as f32, y as f32),
        k,
        marks: named("marks").collect(),
        found: named("found").map(|(_, p)| p).collect(),
        lines: r["lines"].as_array().into_iter().flatten().filter_map(|l| numbers::<4>(l).map(|e| (e.map(|v| v as f32), colour(l[4].as_str().unwrap_or(""))))).collect(),
    };
    let name = r["name"].as_str().map_or_else(|| file_name(r["path"].as_str().unwrap_or("")), str::to_string);
    Ok(Panel { name, image: small, ruler: None, grid: Some(grid), tones: vec![] })
}

fn look(q: &Value) -> Result<Done, String> {
    let refs = q["refs"].as_array().filter(|l| !l.is_empty() && l.len() <= 16).ok_or("look needs refs: from one to 16 pictures")?;
    let wide = if refs.len() == 1 { 1300 } else { 800 };
    let list = refs.iter().map(|r| zoomed(read(words(r, "path")?)?, r, wide)).collect::<Result<Vec<_>, String>>()?;
    let cols = if list.len() > 1 { 2 } else { 0 };
    let image = draw(q, "Pixels of each picture: x to the right, y down", list, cols)?;
    Ok(Done { text: q["say"].as_str().unwrap_or("").into(), image: Some(image) })
}

/// What is found in a picture, for another program: a line of JSON, the mask and the small picture. See SPEC.md
fn figure_file(q: &Value) -> Result<Done, String> {
    let f = figure_of(q)?;
    let out = words(q, "out")?;
    let b = f.box_;
    let head = json!({"w": f.w, "h": f.h, "box": [b.x, b.y, b.w, b.h], "count": f.count, "holes": f.holes});
    let mut data = format!("{head}\n").into_bytes();
    data.extend(&f.mask);
    data.extend(&f.image.d);
    std::fs::write(out, data).map_err(|e| format!("The figure could not be saved: {e}"))?;
    Ok(Done { text: head.to_string(), image: None })
}

/// The figures of a sheet as rows of stretches, for studio/sheet.py: JSON in the text. See SPEC.md
fn sheet_rows(q: &Value) -> Result<Done, String> {
    let count = q["rows"].as_u64().unwrap_or(200);
    if !(40..=1000).contains(&count) {
        return Err("rows goes from 40 to 1000".into());
    }
    let white = q["white"].as_u64().unwrap_or(238).clamp(1, 255) as u8;
    let found = sheet::read(&read(words(q, "reference")?)?, white, count as usize)?;
    Ok(Done { text: found.to_string(), image: None })
}

fn answer(text: &str) -> Result<Done, String> {
    let q: Value = serde_json::from_str(text).map_err(|e| format!("The question is not JSON: {e}"))?;
    match q["op"].as_str() {
        Some("trace") => trace(&q),
        Some("look") => look(&q),
        Some("figure") => figure_file(&q),
        Some("sheet") => sheet_rows(&q),
        _ => Err("op can be: trace, look, figure, sheet".into()),
    }
}

fn question() -> Result<String, String> {
    let mut text = String::new();
    let from: Option<PathBuf> = std::env::args_os().nth(1).map(PathBuf::from);
    match from {
        Some(p) => std::fs::File::open(&p).and_then(|f| f.take(1 << 24).read_to_string(&mut text)),
        None => std::io::stdin().take(1 << 24).read_to_string(&mut text),
    }
    .map_err(|e| format!("The question could not be read: {e}"))?;
    Ok(text)
}

fn main() {
    // a decoder that trips over a broken file must still leave an answer
    std::panic::set_hook(Box::new(|_| {}));
    let done = std::panic::catch_unwind(|| question().and_then(|q| answer(&q))).unwrap_or_else(|_| Err("The picture could not be read: its file is broken".into()));
    let (ok, out) = match done {
        Ok(d) => (true, json!({"ok": true, "text": d.text, "image": d.image})),
        Err(e) => (false, json!({"ok": false, "text": e, "image": null})),
    };
    // whoever asked may be gone: that is not a reason to fail loudly
    let _ = writeln!(std::io::stdout(), "{out}");
    std::process::exit(i32::from(!ok));
}
