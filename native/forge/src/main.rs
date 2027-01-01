//! forge: a piece made of cubes, without any engine. It reads the file described in SPEC.md.
//!     forge export piece.json out.glb [--texel 1] [--side 2048] [--most 20000] [--loose] [--scale 1]
//!     forge expand piece.json out.json: without steps nor twins, only cubes
//!     forge draw piece.json out.png [--clip walk --time 0.25] [--look smile] [--views 0,0 90,0 180,0 35,20] [--high 720]

mod draw;
mod glb;
#[path = "../../simplify/src/json.rs"]
mod json;
mod maths;
mod mesh;
mod model;
mod png;

use std::process::ExitCode;

const USE: &str = "usage: forge export piece.json out.glb [--texel N] [--side PIXELS] [--most TRIANGLES] [--loose] [--scale N]\n       forge draw piece.json out.png [--clip NAME --time SECONDS] [--look EXPRESSION] [--views TURN,UP ...] [--high PIXELS]";

struct Given(Vec<String>);
impl Given {
    fn at(&self, k: &str) -> Option<usize> {
        self.0.iter().position(|a| a == k)
    }
    fn text(&self, k: &str) -> Option<&str> {
        self.at(k).and_then(|i| self.0.get(i + 1)).map(String::as_str)
    }
    fn num(&self, k: &str, usual: f32, from: f32, to: f32) -> Result<f32, String> {
        let Some(i) = self.at(k) else { return Ok(usual) };
        let v = self.0.get(i + 1).and_then(|s| s.parse::<f32>().ok()).filter(|v| (from..=to).contains(v));
        v.ok_or_else(|| format!("{k} goes from {from} to {to}"))
    }
}

fn run() -> Result<(), String> {
    let g = Given(std::env::args().skip(1).collect());
    let [what, from, into] = g.0.get(..3).ok_or(USE)? else { return Err(USE.into()) };
    let m = model::read(&std::fs::read_to_string(from).map_err(|e| format!("{from}: {e}"))?)?;
    if what == "expand" {
        return std::fs::write(into, m.write()).map_err(|e| format!("{into}: {e}"));
    }
    let mut texel = g.num("--texel", 1.0, 1.0, 16.0)? as usize;
    let side = g.num("--side", 2048.0, 16.0, 8192.0)? as usize;
    let most = g.num("--most", 20000.0, 12.0, 1e9)? as usize;
    let (meshes, atlas) = loop {      // as sharp as it was asked, if it fits
        match mesh::build(&m, texel, most, g.at("--loose").is_some()) {
            Ok((o, a)) if a.wide.max(a.high) <= side => break (o, a),
            Err(e) if texel == 1 || !e.contains("drawing") => return Err(e),
            Ok(_) if texel == 1 => return Err(format!("the drawing does not fit in {side} pixels: give a larger --side, or split the piece")),
            _ => texel -= 1,
        }
    };
    let out = match what.as_str() {
        "export" => glb::write(&m, &meshes, &atlas, g.num("--scale", 1.0, 1e-4, 1e4)?),
        "draw" => {
            let views = g.at("--views").map_or(vec!["0,0".into(), "90,0".into(), "180,0".into(), "35,20".into()], |i| g.0[i + 1..].iter().take_while(|s| !s.starts_with("--")).cloned().collect::<Vec<String>>());
            let views = views.iter().map(|v| v.split_once(',').and_then(|(a, b)| Some(draw::View { yaw: a.parse().ok()?, up: b.parse().ok()? })).ok_or_else(|| format!("'{v}' is not TURN,UP"))).collect::<Result<Vec<_>, _>>()?;
            if views.is_empty() || views.len() > 12 {
                return Err("from 1 to 12 views".into());
            }
            let names = |l: Vec<&str>| l.join(", ");
            let clip = g.text("--clip").map(|n| m.clips.iter().find(|c| c.name == n).ok_or_else(|| format!("there is no clip '{n}': {}", names(m.clips.iter().map(|c| c.name.as_str()).collect())))).transpose()?;
            let look = g.text("--look").unwrap_or("");
            if !look.is_empty() && !meshes.iter().any(|o| o.shapes.iter().any(|s| s.0 == look)) {
                return Err(format!("there is no expression '{look}': {}", names(m.faces.iter().flat_map(|f| f.shapes.iter().map(|s| s.0.as_str())).collect())));
            }
            let high = g.num("--high", 720.0, 32.0, 4096.0)? as usize;
            let (rgb, wide) = draw::sheet(&meshes, &atlas, &views, high, &m.pose(clip.map(|c| (c, g.num("--time", 0.0, 0.0, 1e4).unwrap_or(0.0)))), &m.pose(None), look);
            png::write(&rgb, wide, high)
        }
        _ => return Err(USE.into()),
    };
    std::fs::write(into, &out).map_err(|e| format!("{into}: {e}"))?;
    let each: Vec<String> = meshes.iter().map(|o| format!("{{\"name\": {}, \"triangles\": {}}}", json::quote(&o.name), o.corners.len() / 3)).collect();
    let words = |l: Vec<String>| l.join(", ");
    println!(
        "{{\"triangles\": {}, \"meshes\": [{}], \"drawing\": [{}, {}], \"texel\": {texel}, \"bones\": {}, \"clips\": [{}], \"expressions\": [{}], \"bytes\": {}}}",
        meshes.iter().map(|o| o.corners.len() / 3).sum::<usize>(), words(each), atlas.wide, atlas.high, m.bones.len(),
        words(m.clips.iter().map(|c| json::quote(&c.name)).collect()), words(m.faces.iter().flat_map(|f| f.shapes.iter().map(|s| json::quote(&s.0))).collect()), out.len()
    );
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("forge: {e}");
            ExitCode::FAILURE
        }
    }
}
