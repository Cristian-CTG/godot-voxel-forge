//! glance: any .glb, seen and checked without an engine nor a graphics card. It answers what studio/glance.py asks, as native/forge does for pieces in JSON.

mod against;
mod check;
mod draw;
mod glb;
mod ink;
#[path = "../../simplify/src/json.rs"]
mod json;
#[path = "../../forge/src/maths.rs"]
#[allow(dead_code)]
mod maths;
#[path = "../../forge/src/png.rs"]
mod png_out;
mod pose;
mod sheet;
mod tree;

use draw::{Camera, How, Light, Shot};
use json::{quote, Json};
use maths::*;
use pose::{Body, Pose, Tri};
use sheet::{Page, Tile};
use std::cell::OnceCell;
use std::io::{BufRead, Write};
use std::process::ExitCode;

const USE: &str = "usage: glance check piece.glb       what is wrong with it, in JSON
       glance serve piece.glb       stays open: photos and checks asked in lines of JSON";
const LARGEST: u64 = 1 << 30; // bytes of a file
const SHEET: [f32; 2] = [1500.0, 720.0]; // pixels of a row of photos, more or less

fn three(j: &Json) -> Result<V3, String> {
    let l = j.list()?.iter().map(|v| v.num().map(|n| n as f32)).collect::<Result<Vec<_>, _>>()?;
    l.try_into().ok().filter(|v: &V3| v.iter().all(|v| v.is_finite())).ok_or_else(|| "three numbers were expected".into())
}
fn light(j: &Json) -> Result<How, String> {
    Ok(How::Lit(Light { to: three(j.need("to")?)?, sun: three(j.need("sun")?)?, ambient: three(j.need("ambient")?)? }))
}
fn camera(j: &Json) -> Result<Camera, String> {
    let flat = matches!(j.get("flat"), Some(Json::Bool(true)));
    let lens = j.need(if flat { "size" } else { "fov" })?.num()? as f32;
    if !(lens > 0.0 && lens < if flat { 1e9 } else { 179.0 }) {
        return Err("the lens of a camera is wrong".into());
    }
    Ok(Camera { right: three(j.need("right")?)?, up: three(j.need("up")?)?, back: three(j.need("back")?)?, at: three(j.need("at")?)?, flat, lens })
}
fn save(into: &str, rgb: &[u8], w: usize, h: usize) -> Result<(), String> {
    std::fs::write(into, png_out::write(rgb, w, h)).map_err(|e| format!("{into}: {e}"))
}
fn range([a, b]: [V3; 2], [c, d]: [V3; 2]) -> [V3; 2] {
    [std::array::from_fn(|i| a[i].min(c[i])), std::array::from_fn(|i| b[i].max(d[i]))]
}

/// What is photographed in each place, and from where
struct View {
    name: String,
    yaw: f32,
    up: f32,
    pose: usize,
}
struct Room {
    body: Body,
    rest: Pose,
    found: OnceCell<check::Report>,
}
impl Room {
    fn new(b: &[u8], folder: &std::path::Path) -> Result<Self, String> {
        let body = Body::new(glb::read(b, folder)?)?;
        Ok(Self { rest: body.pose(None, 1)?, body, found: OnceCell::new() })
    }
    fn report(&self) -> &check::Report {
        self.found.get_or_init(|| check::check(&self.body, &self.rest))
    }
    fn tris(&self, only: &[String]) -> Result<Vec<Tri>, String> {
        let plain = |s: &str| s.replace('_', ".");
        let seen: Vec<bool> = self.body.parts.iter().map(|p| only.is_empty() || only.iter().any(|o| plain(&p.name).starts_with(&plain(o)))).collect();
        let l: Vec<Tri> = self.body.tris.iter().filter(|t| seen[t.part as usize]).cloned().collect();
        if l.is_empty() { Err(format!("none of those parts is in the piece. There are: {}", self.names(40))) } else { Ok(l) }
    }
    fn names(&self, many: usize) -> String {
        self.body.parts.iter().take(many).map(|p| p.name.as_str()).collect::<Vec<_>>().join(", ")
    }
    /// Several views at the same size, with rulers, and below, each fault from near. room: only this place, and its radius
    fn sheet(&self, poses: &[Pose], tris: &[Tri], views: &[View], how: &How, room: Option<(V3, f32)>, faults: &[check::Fault]) -> Page {
        let all = poses.iter().map(|p| draw::limits(p, tris)).reduce(range).unwrap_or([[0.0; 3]; 2]);
        let far = dot(sub(all[1], all[0]), sub(all[1], all[0])).sqrt().max(1e-4);
        let mut cams: Vec<Camera> = views.iter().map(|v| Camera::around(mul(add(all[0], all[1]), 0.5), v.yaw, v.up, 1.0, far * 2.0)).collect();
        let mut need = [0.0f32; 2];
        for c in &mut cams { // in the middle of its photo
            let ends = match room {
                Some((p, r)) => [c.right, c.up].map(|w| [dot(p, w) - r, dot(p, w) + r]),
                None => [c.right, c.up].map(|w| poses.iter().flat_map(|p| tris.iter().flat_map(|t| t.c).map(move |c| p.at[c as usize])).fold([f32::MAX, f32::MIN], |[a, b], p| { let v = dot(p, w); [a.min(v), b.max(v)] })),
            };
            for (w, [a, b]) in [c.right, c.up].into_iter().zip(ends) {
                c.at = add(c.at, mul(w, (a + b) * 0.5 - dot(c.at, w)));
            }
            need = [need[0].max(ends[0][1] - ends[0][0]), need[1].max(ends[1][1] - ends[1][0])].map(|v| v.max(far * 1e-3));
        }
        // in one row if they are tall, in two if they are wide: where they come out larger
        let (_, size, cols) = (1..=views.len()).filter(|c| views.len() <= 4 || *c >= views.len().div_ceil(3)).map(|c| {
            let rows = views.len().div_ceil(c) as f32;
            let k = ((SHEET[0] / c as f32 - 50.0) / need[0]).min((if rows > 1.0 { 1180.0 / rows } else { SHEET[1] } - 60.0) / need[1]);
            (k * views.len() as f32 / (rows * c as f32), k, c) // a row that is not full is paper lost
        }).max_by(|a, b| a.0.total_cmp(&b.0)).unwrap_or((1.0, 1.0, 1));
        let [w, h] = [(need[0] * size + 50.0).clamp(150.0, SHEET[0]) as usize, (need[1] * size + 60.0).clamp(110.0, 1180.0) as usize];
        let shot = |c: &Camera, tall: f32| Shot { cam: Camera { lens: tall, ..c.clone() }, how: how.clone() };
        let shots: Vec<Shot> = cams.iter().map(|c| shot(c, h as f32 / size)).collect();
        let mut pictures = vec![];
        for (i, p) in poses.iter().enumerate() {
            let mine: Vec<usize> = (0..views.len()).filter(|k| views[*k].pose == i).collect();
            let l: Vec<Shot> = mine.iter().map(|k| Shot { cam: shots[*k].cam.clone(), how: how.clone() }).collect();
            pictures.extend(mine.into_iter().zip(draw::photos(&self.body, p, tris, &l, w, h)));
        }
        pictures.sort_by_key(|p| p.0);
        let tiles: Vec<(Tile, Option<Camera>)> = pictures.into_iter().map(|(i, rgba)| {
            let (c, v) = (&shots[i].cam, &views[i]);
            let marks = faults.iter().take(8).enumerate().filter(|(_, f)| dot(f.n, c.back) > 0.05).map(|(k, f)| { let q = c.see(f.at, w as f32, h as f32); (k + 1, [q[0], q[1]]) }).collect();
            (Tile { rgba, wide: w, high: h, name: v.name.clone(), marks }, (v.up == 0.0 || v.up > 88.0).then(|| c.clone()))
        }).collect();
        let mut rows: Vec<Vec<_>> = vec![];
        for (i, t) in tiles.into_iter().enumerate() {
            if i % cols == 0 {
                rows.push(vec![]);
            }
            if let Some(r) = rows.last_mut() {
                r.push(t);
            }
        }
        if !faults.is_empty() {
            let small = (w * cols.min(views.len()) / faults.len().clamp(4, 8)).clamp(120, 320);
            let near = faults.iter().take(8).enumerate().map(|(i, f)| {
                let up = f.n[1].atan2(f.n[0].hypot(f.n[2])).to_degrees().clamp(-60.0, 60.0);
                let cam = Camera::around(f.at, f.n[0].atan2(f.n[2]).to_degrees() + 18.0, up + 12.0, far * 0.2, far * 2.0);
                // what is between the fault and the eye steps aside
                let at = add(f.at, mul(f.n, far * 0.001));
                let mut over = vec![false; self.body.parts.len()];
                for t in tris {
                    let p = t.c.map(|c| poses[0].at[c as usize]);
                    let (g, h, s) = (sub(p[1], p[0]), sub(p[2], p[0]), sub(at, p[0]));
                    let (q, c) = (cross(cam.back, h), cross(s, g));
                    let k = dot(g, q);
                    let (v, w, d) = (dot(s, q) / k, dot(cam.back, c) / k, dot(h, c) / k);
                    over[t.part as usize] |= k.abs() > 1e-20 && v >= 0.0 && w >= 0.0 && v + w <= 1.0 && d > 0.0;
                }
                let seen: Vec<Tri> = tris.iter().filter(|t| !over[t.part as usize] || f.who.contains(&t.part)).cloned().collect();
                let rgba = draw::photos(&self.body, &poses[0], &seen, &[Shot { cam, how: how.clone() }], small, small).pop().unwrap_or_default();
                (Tile { rgba, wide: small, high: small, name: String::new(), marks: vec![(i + 1, [small as f32 / 2.0; 2])] }, None)
            }).collect();
            rows.push(near);
        }
        sheet::page(&rows)
    }
    fn facts(&self, pose: &Pose, tris: &[Tri]) -> String {
        let mut each: Vec<Option<[V3; 2]>> = vec![None; self.body.parts.len()];
        for t in tris {
            let b = &mut each[t.part as usize];
            for p in t.c.map(|c| pose.at[c as usize]) {
                *b = Some(b.map_or([p, p], |b| range(b, [p, p])));
            }
        }
        let [lo, hi] = draw::limits(pose, tris);
        let parts: Vec<String> = self.body.parts.iter().zip(&each).filter_map(|(o, b)| {
            let [a, b] = (*b)?;
            let (m, d) = (mul(add(a, b), 0.5), sub(b, a));
            Some(format!("{}: [{:?}, {:?}, {:?}, {:?}]", quote(&o.name), m[0], m[1], m[2], d.into_iter().fold(0.0, f32::max)))
        }).collect();
        let mut looks: Vec<u32> = tris.iter().map(|t| t.look).collect();
        looks.sort_unstable();
        looks.dedup();
        let list = |l: Vec<String>| l.join(", ");
        let f = &self.body.file;
        let mut faces: Vec<&String> = vec![];
        f.meshes.iter().flat_map(|m| m.names.iter()).for_each(|n| if !faces.contains(&n) && faces.len() < 200 { faces.push(n) });
        format!("\"ok\": true, \"text\": \"\", \"own\": false, \"middle\": {:?}, \"tall\": {:?}, \"size\": {:?}, \"from\": {lo:?}, \"to\": {hi:?}, \"triangles\": {}, \"materials\": {}, \"parts\": {{{}}}, \"names\": [{}], \"clips\": [{}], \"shapes\": [{}]",
            mul(add(lo, hi), 0.5), hi[1] - lo[1], sub(hi, lo), tris.len(), looks.len(), list(parts), list(self.body.parts.iter().map(|o| quote(&o.name)).collect()),
            list(f.clips.iter().map(|c| format!("{{\"name\": {}, \"long\": {:?}}}", quote(&c.name), c.long)).collect()), list(faces.into_iter().map(|s| quote(s)).collect()))
    }
    fn answer(&self, line: &str) -> Result<String, String> {
        let j = json::parse(line)?;
        let only = j.given("only").map_or(Ok(vec![]), |l| l.list()?.iter().map(|s| s.text().map(String::from)).collect::<Result<Vec<_>, String>>())?;
        let clip = j.given("clip").map(Json::text).transpose()?.map(|n| self.body.clip(n)).transpose()?;
        let moment = |t: f64| self.body.pose(clip.map(|c| (c, t as f32)), 1);
        let tris = self.tris(&only)?;
        let pair = |v: &Json| -> Result<(f32, f32), String> { match v.list()? { [a, b] => Ok((a.num()? as f32, b.num()? as f32)), _ => Err("a view has two numbers".into()) } };
        let paint = match j.given("how").map(Json::text).transpose()? { Some("id") => How::Id, Some("normal") => How::Normal, Some("albedo") => How::Paint, Some("clay") => How::Clay, _ => How::Studio };
        let room = match j.given("focus") {
            None => None,
            Some(Json::Str(n)) => {
                let i = self.body.parts.iter().position(|p| p.name.starts_with(n.as_str())).ok_or_else(|| format!("No part called '{n}'. There are: {}", self.names(40)))?;
                let mine: Vec<Tri> = self.body.tris.iter().filter(|t| t.part as usize == i).cloned().collect();
                let [lo, hi] = draw::limits(&self.rest, &mine);
                Some((mul(add(lo, hi), 0.5), (dot(sub(hi, lo), sub(hi, lo)).sqrt() * 0.55).max(1e-4)))
            }
            Some(l) => match l.list()? { [x, y, z, r] => { let [x, y, z, r] = [x.num()?, y.num()?, z.num()?, r.num()?].map(|v| v as f32); if !(r > 0.0 && [x, y, z, r].iter().all(|v| v.abs() < 1e6)) { return Err("the radius of focus has to be larger than 0".into()) } Some(([x, y, z], r)) }, _ => return Err("focus is the name of a part, or x, y, z and radius".into()) },
        };
        match j.need("op")?.text()? {
            "shots" => {
                if let Some(e) = self.body.file.lost.first() { // its numbers would speak of another thing
                    return Err(format!("{e}. Seen without its pictures it cannot be compared"));
                }
                let (w, h) = pair(j.need("size")?)?;
                let (w, h) = (w as usize, h as usize);
                let cams = j.need("cams")?.list()?;
                if !(1..=4096).contains(&w) || !(1..=4096).contains(&h) || cams.len() * w * h > 200_000_000 {
                    return Err("size goes from 1 to 4096, and all the photos together up to 200 million pixels".into());
                }
                let suns = j.given("suns").map(Json::list).transpose()?;
                let how = j.given("light").map_or(Ok(paint), light)?;
                let shots = cams.iter().enumerate().map(|(i, c)| Ok(Shot { cam: camera(c)?, how: suns.and_then(|s| s.get(i)).map_or(Ok(how.clone()), light)? })).collect::<Result<Vec<_>, String>>()?;
                let into = j.need("into")?.text()?;
                let now = if clip.is_some() { Some(moment(j.given("time").map_or(Ok(0.0), Json::num)?)?) } else { None };
                let pose = now.as_ref().unwrap_or(&self.rest);
                let pictures = draw::photos(&self.body, pose, &tris, &shots, w, h);
                let bad = std::sync::Mutex::new(None);
                draw::share(pictures.len(), usize::MAX, &|i| if let (Err(e), Ok(mut b)) = (save(&format!("{into}{i}.png"), &pictures[i], w, h), bad.lock()) { *b = Some(e) });
                if let Ok(Some(e)) = bad.into_inner() {
                    return Err(e);
                }
                Ok(format!("{{{}}}", self.facts(pose, &tris)))
            }
            "show" => {
                let named = j.need("views")?.list()?.iter().map(|v| match v.list()? { [n, a, b] => Ok(View { name: n.text()?.into(), yaw: a.num()? as f32, up: b.num()? as f32, pose: 0 }), _ => Err("a view has a name and two numbers".to_string()) }).collect::<Result<Vec<_>, String>>()?;
                if named.is_empty() || named.len() > 12 {
                    return Err("from 1 to 12 views".into());
                }
                let r = self.report();
                let whole = only.is_empty() && room.is_none();
                let p = self.sheet(std::slice::from_ref(&self.rest), &tris, &named, &paint, room, if whole { &r.fix } else { &[] });
                save(j.need("out")?.text()?, &p.rgb, p.wide, p.high)?;
                Ok(format!("{{{}, {}}}", self.facts(&self.rest, &tris), r.json(&self.body)))
            }
            // moments of a clip, each in its own photo
            "film" => {
                let c = clip.ok_or("say which clip")?;
                let times = match j.given("times") { Some(l) => l.list()?.iter().map(|t| t.num().map(|t| t as f32)).collect::<Result<Vec<_>, _>>()?, None => (0..6).map(|i| c.long * i as f32 / 6.0).collect() };
                if times.len() > 12 || times.iter().any(|t| !t.is_finite()) {
                    return Err("from 1 to 12 moments".into());
                }
                let (yaw, up) = j.given("views").and_then(|v| v.list().ok()?.first()).map_or(Ok((if c.name.to_lowercase().contains("walk") { 90.0 } else { 35.0 }, if c.name.to_lowercase().contains("walk") { 0.0 } else { 20.0 })), pair)?;
                let poses = times.iter().map(|t| moment(f64::from(*t))).collect::<Result<Vec<_>, _>>()?;
                let views: Vec<View> = times.iter().enumerate().map(|(i, t)| View { name: format!("{t:.2} s"), yaw, up, pose: i }).collect();
                let p = self.sheet(&poses, &tris, &views, &paint, room, &[]);
                save(j.need("out")?.text()?, &p.rgb, p.wide, p.high)?;
                let [lo, hi] = draw::limits(&self.rest, &self.body.tris);
                let tall = (0..3).map(|i| hi[i] - lo[i]).fold(0.0, f32::max);
                let m = check::motion(&self.body, c, tall, 1)?;
                Ok(format!("{{{}, {}, \"motion\": {{\"long\": {:?}, \"low\": {:?}, \"high\": {:?}, \"when\": {:?}, \"jump\": {}, \"repeats\": {}, \"sinks\": {}}}}}", self.facts(&self.rest, &tris), self.report().json(&self.body), c.long, m.low, m.high, m.when, m.jump.map_or("null".into(), |j| format!("{j:?}")), check::repeats(&c.name, &self.body.file.clips), lo[1].abs() < check::deep(tall) && check::stands(&c.name) && m.low < -check::deep(tall)))
            }
            // the corners of each triangle, as numbers of 4 bytes: to compare with what an engine does
            "corners" => {
                let now = moment(j.given("time").map_or(Ok(0.0), Json::num)?)?;
                let into = j.need("into")?.text()?;
                let b: Vec<u8> = tris.iter().flat_map(|t| t.c).flat_map(|c| now.at[c as usize]).flat_map(f32::to_le_bytes).collect();
                std::fs::write(into, b).map_err(|e| format!("{into}: {e}"))?;
                Ok(format!("{{{}}}", self.facts(&now, &tris)))
            }
            // the outline against a reference, through the camera of it or from a named view
            "against" => against::answer(&self.body, &self.rest, &tris, &j),
            "mesh" => {
                let many = against::mesh(&self.body, &self.rest, &tris, &j)?;
                Ok(format!("{{\"ok\": true, \"text\": \"\", \"triangles\": {many}}}"))
            }
            other => Err(format!("'{other}' is not something to ask: show, film, shots, corners, against, mesh")),
        }
    }
}

fn run() -> Result<(), String> {
    let g: Vec<String> = std::env::args().skip(1).collect();
    let [what, from] = &g[..] else { return Err(USE.into()) };
    if !["check", "serve"].contains(&what.as_str()) {
        return Err(USE.into());
    }
    let wrong = |e: std::io::Error| format!("{from}: {e}");
    if std::fs::metadata(from).map_err(wrong)?.len() > LARGEST {
        return Err(format!("{from} has more than 1 GB: too much for here"));
    }
    let folder = std::path::Path::new(from).parent().filter(|p| !p.as_os_str().is_empty()).unwrap_or(std::path::Path::new("."));
    let r = Room::new(&std::fs::read(from).map_err(wrong)?, folder)?;
    let mut out = std::io::stdout();
    if what == "check" {
        return writeln!(out, "{{{}, {}}}", r.facts(&r.rest, &r.body.tris), r.report().json(&r.body)).map_err(|e| e.to_string());
    }
    for line in std::io::stdin().lock().lines() {
        let line = line.map_err(|e| e.to_string())?;
        let said = r.answer(&line).unwrap_or_else(|e| format!("{{\"ok\": false, \"text\": {}}}", quote(&e)));
        writeln!(out, "{said}").and_then(|()| out.flush()).map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("glance: {e}");
            ExitCode::FAILURE
        }
    }
}
