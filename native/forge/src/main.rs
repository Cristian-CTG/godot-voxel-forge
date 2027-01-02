//! forge: a piece made of cubes, without any engine. It reads the file described in SPEC.md.

mod check;
mod draw;
mod glb;
#[path = "../../simplify/src/json.rs"]
mod json;
mod maths;
mod mesh;
mod model;
mod png;

use draw::{Camera, How, Light, Shot};
use json::{quote, Json};
use maths::{sub, Place, V3};
use std::io::{BufRead, Write};
use std::process::ExitCode;

const USE: &str = "usage: forge export piece.json out.glb [--texel N] [--side PIXELS] [--most TRIANGLES] [--loose] [--scale N]
       forge draw piece.json out.png [--clip NAME --time SECONDS] [--look EXPRESSION] [--views TURN,UP ...] [--high PIXELS]
       forge check piece.json       what is wrong with it
       forge expand piece.json out.json       without steps nor twins, only cubes
       forge serve piece.json       stays open: photos and checks asked in lines of JSON";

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

fn three(j: &Json) -> Result<V3, String> {
    let l = j.list()?.iter().map(|v| v.num().map(|n| n as f32)).collect::<Result<Vec<_>, _>>()?;
    l.try_into().map_err(|_| "three numbers were expected".into())
}
fn light(j: &Json) -> Result<How, String> {
    Ok(How::Lit(Light { to: three(j.need("to")?)?, sun: three(j.need("sun")?)?, ambient: three(j.need("ambient")?)? }))
}
fn camera(j: &Json) -> Result<Camera, String> {
    let flat = matches!(j.get("flat"), Some(Json::Bool(true)));
    Ok(Camera { right: three(j.need("right")?)?, up: three(j.need("up")?)?, back: three(j.need("back")?)?, at: three(j.need("at")?)?, flat, lens: j.need(if flat { "size" } else { "fov" })?.num()? as f32 })
}

/// A piece with one mesh for each part, ready for photos
struct Room {
    m: model::Model,
    meshes: Vec<mesh::Mesh>,
    atlas: mesh::Atlas,
    rest: Vec<Place>,
}
impl Room {
    fn new(m: model::Model) -> Result<Self, String> {
        let (meshes, atlas) = mesh::build(&m, 1, usize::MAX, true)?;
        Ok(Self { rest: m.pose(None), m, meshes, atlas })
    }
    fn pose(&self, clip: Option<&str>, t: f32) -> Result<Vec<Place>, String> {
        let Some(n) = clip else { return Ok(self.rest.clone()) };
        let c = self.m.clips.iter().find(|c| c.name == n).ok_or_else(|| format!("there is no clip '{n}': {}", self.m.clips.iter().map(|c| c.name.as_str()).collect::<Vec<_>>().join(", ")))?;
        Ok(self.m.pose(Some((c, t))))
    }
    fn look<'a>(&self, k: &'a str) -> Result<&'a str, String> {
        if k.is_empty() || self.meshes.iter().any(|o| o.shapes.iter().any(|s| s.0 == k)) {
            return Ok(k);
        }
        Err(format!("there is no expression '{k}': {}", self.m.faces.iter().flat_map(|f| f.shapes.iter().map(|s| s.0.as_str())).collect::<Vec<_>>().join(", ")))
    }
    fn tris(&self, now: &[Place], look: &str, only: &[String]) -> Result<Vec<draw::Tri>, String> {
        let plain = |s: &str| s.replace('_', ".");
        let l = draw::posed(&self.meshes, now, &self.rest, look, &|n| only.is_empty() || only.iter().any(|o| plain(n).starts_with(&plain(o))));
        if l.is_empty() { Err(format!("none of those parts is in the piece. There are: {}", self.meshes.iter().map(|o| o.name.as_str()).collect::<Vec<_>>().join(", "))) } else { Ok(l) }
    }
    /// Several views at the same size, and below, each fault from near
    fn sheet(&self, tris: &[draw::Tri], views: &[(f32, f32)], high: usize, faults: &[check::Fault]) -> (Vec<u8>, usize, usize) {
        let [lo, hi] = draw::limits(tris);
        let mid = maths::mul(maths::add(lo, hi), 0.5);
        let d = sub(hi, lo);
        let flat = d[0].hypot(d[2]);
        let tall = views.iter().map(|(_, u)| d[1] * u.to_radians().cos() + flat * u.to_radians().sin().abs()).fold(1e-4, f32::max) / 0.94;
        let wide = ((flat / tall * high as f32) as usize).clamp(16, 4096);
        let shots: Vec<Shot> = views.iter().map(|(y, u)| Shot { cam: Camera::around(mid, *y, *u, tall), how: How::Studio, mark: None }).collect();
        let mut rows = vec![(draw::photos(tris, &self.atlas, &shots, wide, high), wide, high)];
        if !faults.is_empty() {
            let small = (wide * views.len() / faults.len().clamp(4, 8)).clamp(64, 320);
            let near = faults.iter().take(8).flat_map(|f| {
                let up = f.n[1].atan2(f.n[0].hypot(f.n[2])).to_degrees().clamp(-60.0, 60.0);
                let cam = Camera::around(f.at, f.n[0].atan2(f.n[2]).to_degrees() + 18.0, up + 12.0, d[1] * 0.28);
                let over = draw::between(tris, maths::add(f.at, maths::mul(f.n, 0.002)), cam.back);
                let seen: Vec<draw::Tri> = tris.iter().filter(|t| !over.contains(&t.part) || f.who.contains(&self.meshes[t.part].name)).cloned().collect();
                draw::photos(&seen, &self.atlas, &[Shot { cam, how: How::Studio, mark: Some(f.at) }], small, small)
            }).collect();
            rows.push((near, small, small));
        }
        draw::paper(&rows)
    }
    fn facts(&self, tris: &[draw::Tri]) -> String {
        let [lo, hi] = draw::limits(tris);
        let parts: Vec<String> = self.meshes.iter().enumerate().filter_map(|(i, o)| {
            let mine = tris.iter().filter(|t| t.part == i).flat_map(|t| t.p).fold(None, |b: Option<[V3; 2]>, p| Some(b.map_or([p, p], |[a, b]| [std::array::from_fn(|k| a[k].min(p[k])), std::array::from_fn(|k| b[k].max(p[k]))])))?;
            let d = sub(mine[1], mine[0]);
            Some(format!("{}: [{:?}, {:?}, {:?}, {:?}]", quote(&o.name), (mine[0][0] + mine[1][0]) / 2.0, (mine[0][1] + mine[1][1]) / 2.0, (mine[0][2] + mine[1][2]) / 2.0, d.into_iter().fold(0.0, f32::max)))
        }).collect();
        format!("\"ok\": true, \"text\": \"\", \"own\": false, \"middle\": [{:?}, {:?}, {:?}], \"tall\": {:?}, \"size\": {:?}, \"triangles\": {}, \"parts\": {{{}}}, \"names\": [{}]",
            (lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0, (lo[2] + hi[2]) / 2.0, hi[1] - lo[1], sub(hi, lo), tris.len(), parts.join(", "), self.meshes.iter().map(|o| quote(&o.name)).collect::<Vec<_>>().join(", "))
    }
    fn answer(&self, line: &str) -> Result<String, String> {
        let j = json::parse(line)?;
        let words = |k: &str| j.given(k).map_or(Ok(vec![]), |l| l.list()?.iter().map(|s| s.text().map(String::from)).collect::<Result<Vec<_>, String>>());
        let clip = j.given("clip").map(Json::text).transpose()?;
        let time = j.given("time").map_or(Ok(0.0), Json::num)? as f32;
        let look = self.look(j.given("look").map_or(Ok(""), Json::text)?)?;
        let only = words("only")?;
        let tris = self.tris(&self.pose(clip, time)?, look, &only)?;
        match j.need("op")?.text()? {
            "shots" => {
                let size = j.need("size")?.list()?.iter().map(Json::num).collect::<Result<Vec<_>, _>>()?;
                let [w, h] = size[..] else { return Err("size has two numbers".into()) };
                let (w, h) = (w as usize, h as usize);
                if !(1..=8192).contains(&w) || !(1..=8192).contains(&h) {
                    return Err("size goes from 1 to 8192".into());
                }
                let suns = j.given("suns").map(Json::list).transpose()?;
                let how = match (j.given("light"), j.given("how").map(Json::text).transpose()?) {
                    (Some(l), _) => light(l)?,
                    (_, Some("id")) => How::Id,
                    (_, Some("normal")) => How::Normal,
                    (_, Some("albedo")) => How::Paint,
                    _ => How::Studio,
                };
                let shots = j.need("cams")?.list()?.iter().enumerate().map(|(i, c)| Ok(Shot { cam: camera(c)?, how: suns.and_then(|s| s.get(i)).map_or(Ok(how.clone()), light)?, mark: None })).collect::<Result<Vec<_>, String>>()?;
                let into = j.need("into")?.text()?;
                let pictures = draw::photos(&tris, &self.atlas, &shots, w, h);
                std::thread::scope(|s| {
                    let l: Vec<_> = pictures.iter().enumerate().map(|(i, p)| s.spawn(move || std::fs::write(format!("{into}{i}.png"), png::write(p, w, h)))).collect();
                    l.into_iter().map(|h| h.join().map_err(|_| "a photo stopped".to_string())?.map_err(|e| format!("{into}: {e}"))).collect::<Result<Vec<_>, String>>()
                })?;
                Ok(format!("{{{}}}", self.facts(&tris)))
            }
            "show" => {
                let views = j.need("views")?.list()?.iter().map(|v| { let l = v.list()?; Ok((l.first().ok_or("a view has two numbers")?.num()? as f32, l.get(1).ok_or("a view has two numbers")?.num()? as f32)) }).collect::<Result<Vec<_>, String>>()?;
                if views.is_empty() || views.len() > 12 {
                    return Err("from 1 to 12 views".into());
                }
                let high = j.given("high").map_or(Ok(620.0), Json::num)?.clamp(32.0, 4096.0) as usize;
                let r = check::check(&self.m, &self.meshes)?;
                let moving = clip.is_some();
                let (rgb, w, h) = self.sheet(&tris, &views, high, if moving || !only.is_empty() { &[] } else { &r.fix });
                let out = j.need("out")?.text()?;
                std::fs::write(out, png::write(&rgb, w, h)).map_err(|e| format!("{out}: {e}"))?;
                Ok(format!("{{{}, {}}}", self.facts(&tris), r.json()))
            }
            // each joint bent, or each moment of a clip, in its own photo
            "film" => {
                let poses: Vec<Vec<Place>> = if let Some(c) = clip {
                    j.need("times")?.list()?.iter().map(|t| self.pose(Some(c), t.num()? as f32)).collect::<Result<_, _>>()?
                } else {
                    check::bends(&self.m).into_iter().filter(|b| !b.0.ends_with("Right")).map(|b| b.2).collect()
                };
                if poses.is_empty() || poses.len() > 12 {
                    return Err("it has no joints to bend, or more than 12 moments were asked".into());
                }
                let way = j.given("views").and_then(|v| v.list().ok()?.first()?.list().ok()).map_or(Ok((55.0, 8.0)), |l| match l { [a, b] => Ok((a.num()? as f32, b.num()? as f32)), _ => Err("a view has two numbers".to_string()) })?;
                let all: Vec<Vec<draw::Tri>> = poses.iter().map(|p| self.tris(p, look, &only)).collect::<Result<_, _>>()?;
                let box_ = all.iter().map(|t| draw::limits(t)).fold([[f32::MAX; 3], [f32::MIN; 3]], |[a, b], [c, d]| [std::array::from_fn(|i| a[i].min(c[i])), std::array::from_fn(|i| b[i].max(d[i]))]);
                let d = sub(box_[1], box_[0]);
                let mid = maths::mul(maths::add(box_[0], box_[1]), 0.5);
                let tall = (d[1] + d[0].hypot(d[2]) * way.1.to_radians().sin().abs()) / 0.94;
                let high = 460;
                let wide = ((d[0].hypot(d[2]) / tall * high as f32) as usize).clamp(16, 700);
                let shot = Shot { cam: Camera::around(mid, way.0, way.1, tall), how: How::Studio, mark: None };
                let l: Vec<Vec<u8>> = all.iter().flat_map(|t| draw::photos(t, &self.atlas, std::slice::from_ref(&shot), wide, high)).collect();
                let rows: Vec<_> = l.chunks(6).map(|r| (r.to_vec(), wide, high)).collect();
                let (rgb, w, h) = draw::paper(&rows);
                let out = j.need("out")?.text()?;
                std::fs::write(out, png::write(&rgb, w, h)).map_err(|e| format!("{out}: {e}"))?;
                Ok(format!("{{{}, {}}}", self.facts(&tris), check::check(&self.m, &self.meshes)?.json()))
            }
            other => Err(format!("'{other}' is not something to ask: shots, show, film")),
        }
    }
}

fn run() -> Result<(), String> {
    let g = Given(std::env::args().skip(1).collect());
    let (Some(what), Some(from)) = (g.0.first(), g.0.get(1)) else { return Err(USE.into()) };
    let m = model::read(&std::fs::read_to_string(from).map_err(|e| format!("{from}: {e}"))?)?;
    match what.as_str() {
        "check" => {
            let r = Room::new(m)?;
            println!("{{{}}}", check::check(&r.m, &r.meshes)?.json());
            return Ok(());
        }
        "serve" => {
            let r = Room::new(m)?;
            let mut out = std::io::stdout();
            for line in std::io::stdin().lock().lines() {
                let line = line.map_err(|e| e.to_string())?;
                let said = r.answer(&line).unwrap_or_else(|e| format!("{{\"ok\": false, \"text\": {}}}", quote(&e)));
                writeln!(out, "{said}").and_then(|()| out.flush()).map_err(|e| e.to_string())?;
            }
            return Ok(());
        }
        _ => {}
    }
    let into = g.0.get(2).ok_or(USE)?;
    let save = |b: &[u8]| std::fs::write(into, b).map_err(|e| format!("{into}: {e}"));
    match what.as_str() {
        "expand" => save(m.write().as_bytes()),
        "draw" => {
            let views = g.at("--views").map_or(vec!["0,0".into(), "90,0".into(), "180,0".into(), "35,20".into()], |i| g.0[i + 1..].iter().take_while(|s| !s.starts_with("--")).cloned().collect::<Vec<String>>());
            let views = views.iter().map(|v| v.split_once(',').and_then(|(a, b)| Some((a.parse().ok()?, b.parse().ok()?))).ok_or_else(|| format!("'{v}' is not TURN,UP"))).collect::<Result<Vec<_>, _>>()?;
            if views.is_empty() || views.len() > 12 {
                return Err("from 1 to 12 views".into());
            }
            let r = Room::new(m)?;
            let tris = r.tris(&r.pose(g.text("--clip"), g.num("--time", 0.0, 0.0, 1e4)?)?, r.look(g.text("--look").unwrap_or(""))?, &[])?;
            let (rgb, w, h) = r.sheet(&tris, &views, g.num("--high", 720.0, 32.0, 4096.0)? as usize, &[]);
            save(&png::write(&rgb, w, h))?;
            println!("{{\"triangles\": {}, \"picture\": [{w}, {h}]}}", tris.len());
            Ok(())
        }
        "export" => {
            let mut texel = g.num("--texel", 1.0, 1.0, 16.0)? as usize;
            let side = g.num("--side", 2048.0, 16.0, 8192.0)? as usize;
            let most = g.num("--most", 20000.0, 12.0, 1e9)? as usize;
            let (meshes, atlas) = loop { // as sharp as it was asked, if it fits
                match mesh::build(&m, texel, most, g.at("--loose").is_some()) {
                    Ok((o, a)) if a.wide.max(a.high) <= side => break (o, a),
                    Err(e) if texel == 1 || !e.contains("drawing") => return Err(e),
                    Ok(_) if texel == 1 => return Err(format!("the drawing does not fit in {side} pixels: give a larger --side, or split the piece")),
                    _ => texel -= 1,
                }
            };
            let out = glb::write(&m, &meshes, &atlas, g.num("--scale", 1.0, 1e-4, 1e4)?);
            save(&out)?;
            let words = |l: Vec<String>| l.join(", ");
            println!(
                "{{\"triangles\": {}, \"meshes\": [{}], \"drawing\": [{}, {}], \"texel\": {texel}, \"bones\": {}, \"clips\": [{}], \"expressions\": [{}], \"bytes\": {}}}",
                meshes.iter().map(|o| o.corners.len() / 3).sum::<usize>(), words(meshes.iter().map(|o| format!("{{\"name\": {}, \"triangles\": {}}}", quote(&o.name), o.corners.len() / 3)).collect()), atlas.wide, atlas.high, m.bones.len(),
                words(m.clips.iter().map(|c| quote(&c.name)).collect()), words(m.faces.iter().flat_map(|f| f.shapes.iter().map(|s| quote(&s.0))).collect()), out.len()
            );
            Ok(())
        }
        _ => Err(USE.into()),
    }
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
