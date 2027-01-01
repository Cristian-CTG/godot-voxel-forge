//! End-to-end tests: run the binary on small meshes.

use std::process::Command;
use std::sync::atomic::{AtomicUsize, Ordering};

type Vertex = [f32; 14];
type Quad = [Vertex; 6];

const UP: [f32; 3] = [0.0, 0.0, 1.0];
const WHITE: [f32; 4] = [1.0, 1.0, 1.0, 1.0];

/// Unit square on z = 0 facing +z, with uv = (x, y) + shift.
fn square(x: f32, y: f32, normal: [f32; 3], color: [f32; 4], shift: f32) -> Quad {
    [(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)].map(|(i, j)| {
        let (px, py) = (x + i as f32, y + j as f32);
        let [nx, ny, nz] = normal;
        let [r, g, b, a] = color;
        [px, py, 0.0, nx, ny, nz, r, g, b, a, px + shift, py, 0.5, 0.25]
    })
}

fn plain(x: f32, y: f32) -> Quad {
    square(x, y, UP, WHITE, 0.0)
}

fn encode(vertices: &[Vertex]) -> Vec<u8> {
    let mut out = ((vertices.len() / 3) as u32).to_le_bytes().to_vec();
    for x in vertices.iter().flatten() {
        out.extend_from_slice(&x.to_le_bytes());
    }
    out
}

fn run(vertices: &[Vertex], extra: &[&str]) -> (Vec<Vertex>, String) {
    static NEXT: AtomicUsize = AtomicUsize::new(0);
    let dir = std::path::Path::new(env!("CARGO_TARGET_TMPDIR"));
    let id = format!("{}-{}", std::process::id(), NEXT.fetch_add(1, Ordering::Relaxed));
    let (input, output) = (dir.join(format!("{id}.in")), dir.join(format!("{id}.out")));
    std::fs::write(&input, encode(vertices)).unwrap();
    let result = Command::new(env!("CARGO_BIN_EXE_lighten"))
        .args([&input, &output])
        .args(extra)
        .output()
        .unwrap();
    assert!(result.status.success(), "{result:?}");
    let bytes = std::fs::read(&output).unwrap();
    let count = u32::from_le_bytes(bytes[..4].try_into().unwrap()) as usize;
    assert_eq!(bytes.len(), 4 + count * 3 * 56);
    let floats: Vec<f32> = bytes[4..]
        .chunks_exact(4)
        .map(|b| f32::from_le_bytes(b.try_into().unwrap()))
        .collect();
    let out = floats.chunks_exact(14).map(|v| v.try_into().unwrap()).collect();
    (out, String::from_utf8(result.stdout).unwrap())
}

fn quads(list: &[Quad]) -> Vec<Vertex> {
    list.concat()
}

/// z of the geometric normal of each triangle.
fn facing(vertices: &[Vertex]) -> Vec<f32> {
    vertices
        .chunks_exact(3)
        .map(|t| {
            (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0])
        })
        .collect()
}

#[test]
fn grid_becomes_one_rectangle() {
    let grid: Vec<Quad> = (0..3)
        .flat_map(|x| (0..2).map(move |y| plain(x as f32, y as f32)))
        .collect();
    let (out, line) = run(&quads(&grid), &[]);
    assert!(line.starts_with("quads 6 -> 1, passed 0, "), "{line}");
    assert!(line.ends_with(" ms\n"), "{line}");
    assert_eq!(out.len(), 6);
    let mut corners: Vec<(i32, i32)> = out.iter().map(|v| (v[0] as i32, v[1] as i32)).collect();
    corners.sort();
    corners.dedup();
    assert_eq!(corners, [(0, 0), (0, 2), (3, 0), (3, 2)]);
    for v in &out {
        assert_eq!(v[2], 0.0);
        assert_eq!(v[3..6], UP);
        assert_eq!(v[6..10], WHITE);
        assert_eq!(v[10..12], v[0..2]);
        assert_eq!(v[12..14], [0.5, 0.25]);
    }
    assert!(facing(&out).iter().all(|&z| z > 0.0));
}

#[test]
fn different_colours_do_not_merge() {
    let red = square(1.0, 0.0, UP, [1.0, 0.0, 0.0, 1.0], 0.0);
    let (out, _) = run(&quads(&[plain(0.0, 0.0), red]), &[]);
    assert_eq!(out.len(), 12);
}

#[test]
fn discontinuous_uv_does_not_merge() {
    let shifted = square(1.0, 0.0, UP, WHITE, 0.5);
    let (out, _) = run(&quads(&[plain(0.0, 0.0), shifted]), &[]);
    assert_eq!(out.len(), 12);
}

#[test]
fn opposite_sides_do_not_merge() {
    let mut back = plain(1.0, 0.0);
    back.swap(1, 2);
    back.swap(4, 5);
    let (out, _) = run(&quads(&[plain(0.0, 0.0), back]), &[]);
    assert_eq!(out.len(), 12);
    let sides = facing(&out);
    assert_eq!(sides.iter().filter(|&&z| z < 0.0).count(), 2);
    assert_eq!(sides.iter().filter(|&&z| z > 0.0).count(), 2);
}

fn tilted(degrees: f32) -> [f32; 3] {
    let r = degrees.to_radians();
    [r.sin(), 0.0, r.cos()]
}

#[test]
fn smooth_controls_merging_and_keeps_corner_normals() {
    let n = tilted(10.0);
    let mesh = quads(&[plain(0.0, 0.0), square(1.0, 0.0, n, WHITE, 0.0)]);
    let (out, _) = run(&mesh, &["--smooth", "20"]);
    assert_eq!(out.len(), 6);
    for v in &out {
        let expected = if v[0] == 0.0 { UP } else { n };
        assert_eq!(v[3..6], expected);
    }
    assert_eq!(run(&mesh, &["--smooth", "5"]).0.len(), 12);
    assert_eq!(run(&mesh, &[]).0.len(), 12);
}

#[test]
fn smooth_does_not_chain_past_the_limit() {
    let strip: Vec<Quad> = (0..6)
        .map(|i| square(i as f32, 0.0, tilted(10.0 * i as f32), WHITE, 0.0))
        .collect();
    let (out, _) = run(&quads(&strip), &["--smooth", "20"]);
    // 0..=50 degrees in steps of 10: groups of at most three.
    assert_eq!(out.len(), 12);
}

#[test]
fn non_rectangle_and_odd_triangle_pass_through() {
    let mut bent = plain(5.0, 5.0);
    for i in [2, 4] {
        bent[i][0] += 0.5;
    }
    let mut mesh = quads(&[bent, plain(0.0, 0.0)]);
    mesh.extend_from_slice(&plain(9.0, 9.0)[..3]);
    let (out, line) = run(&mesh, &[]);
    assert!(line.starts_with("quads 3 -> 3, passed 2, "), "{line}");
    // Passed-through triangles come after the rectangles, bit for bit.
    assert_eq!(out.len(), 15);
    assert_eq!(out[6..12], mesh[0..6]);
    assert_eq!(out[12..], mesh[12..]);
}

#[test]
fn l_shape_gives_two_rectangles() {
    let mesh = quads(&[plain(0.0, 0.0), plain(1.0, 0.0), plain(0.0, 1.0)]);
    let (out, line) = run(&mesh, &[]);
    assert!(line.starts_with("quads 3 -> 2, passed 0, "), "{line}");
    assert_eq!(out.len(), 12);
}

#[test]
fn uv_slack_joins_drawings_that_almost_continue() {
    // as the faces of a rod: each cube advances .99 of a cell, so the next one starts .01 early
    let near = square(1.0, 0.0, UP, WHITE, -0.01);
    let mesh = quads(&[plain(0.0, 0.0), near]);
    assert_eq!(run(&mesh, &[]).0.len(), 12);
    assert_eq!(run(&mesh, &["--uv", "0.08"]).0.len(), 6);
    let far = square(1.0, 0.0, UP, WHITE, 0.5);
    assert_eq!(run(&quads(&[plain(0.0, 0.0), far]), &["--uv", "0.08"]).0.len(), 12);
}
