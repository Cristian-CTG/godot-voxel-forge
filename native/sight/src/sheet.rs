//! The figures of a character sheet, one beside another on white paper, as stretches of ink at equal heights.
//! No resizing: the numbers are pixels of the picture. What they mean is worked out by studio/sheet.py.

use crate::pic::Pic;
use serde_json::{json, Value};

/// Paper is white (every channel at `white` or more) or clear
fn ink(im: &Pic, white: u8) -> Vec<bool> {
    im.d.chunks_exact(im.ch).map(|p| p[0].min(p[1]).min(p[2]) < white && (im.ch < 4 || p[3] >= 128)).collect()
}

/// Runs of true, as [from, end not inside]; a hole of at most `gap` does not break one
fn runs(line: impl Iterator<Item = bool>, gap: usize) -> Vec<[usize; 2]> {
    let mut out: Vec<[usize; 2]> = vec![];
    for (i, v) in line.enumerate() {
        if !v {
            continue;
        }
        match out.last_mut() {
            Some(l) if i - l[1] <= gap => l[1] = i + 1,
            _ => out.push([i, i + 1]),
        }
    }
    out
}

pub fn read(im: &Pic, white: u8, count: usize) -> Result<Value, String> {
    let (w, h) = (im.w, im.h);
    let ink = ink(im, white);
    let columns = runs((0..w).map(|x| (0..h).filter(|y| ink[y * w + x]).count() > 3), 0);
    // from top to bottom, the largest block of each run of columns: a title or a name under a figure is left out
    let blocks: Vec<([usize; 2], [usize; 2])> = columns
        .into_iter()
        .filter(|c| c[1] - c[0] > 3)
        .filter_map(|c| {
            let lines = runs((0..h).map(|y| (c[0]..c[1]).filter(|x| ink[y * w + x]).count() > 2), h / 100);
            lines.into_iter().max_by_key(|l| l[1] - l[0]).map(|l| (c, l))
        })
        .collect();
    // dust, labels and rulers are much lower than a person
    let tallest = blocks.iter().map(|(_, l)| l[1] - l[0]).max().unwrap_or(0);
    let figures: Vec<Value> = blocks
        .iter()
        .filter(|(_, l)| tallest >= 20 && (l[1] - l[0]) * 2 > tallest)
        .map(|&([left, right], [top, end])| {
            let bottom = end - 1;
            let tall = bottom - top;
            // stretches of a few pixels are noise or a single hair
            let least = ((tall * 3) as f64 / 1273.0).round().max(1.0) as usize;
            let rows: Vec<Vec<[usize; 2]>> = (0..=count)
                .map(|k| {
                    let y = (top + (tall as f64 * k as f64 / count as f64).round_ties_even() as usize).min(bottom);
                    runs(ink[y * w + left..y * w + right].iter().copied(), 0).into_iter().filter(|r| r[1] - r[0] > least).collect()
                })
                .collect();
            json!({"box": [left, right, top, bottom], "rows": rows})
        })
        .collect();
    Ok(json!({"w": w, "h": h, "figures": figures}))
}
