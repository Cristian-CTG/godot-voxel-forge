// The studio as OhMyGame commands. studio/studio.py stays open per project, listening at a socket, so after
// the first call each look takes well under a second; it closes by itself after 15 minutes without use.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { appendFile, copyFile, mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const STUDIO = path.join(HERE, "studio", "studio.py");
const ASK = path.join(HERE, "studio", "ask.py");
const KIT = path.join(HERE, "project", "voxel_forge");
const TOOLS = JSON.parse(readFileSync(path.join(HERE, "studio", "tools.json"), "utf8")); // python3 studio/studio.py tools
const HOME = ".ohmygame/voxel-forge"; // Godot skips folders that start with a dot

const SUMMARY = {
  show: "See a 3D piece, scene or model from four sides with rulers, and what to fix and where",
  trace: "Read a flat reference picture as numbers: proportions, symmetry and colours",
  look: "See reference pictures large with a pixel grid, whole or one zone",
  measure: "The measures of a thing from one 3/4 picture, pointing at corners and edges",
  camera: "Find from where each reference picture was taken and where its marked points are",
  compare: "Put a piece against its reference picture and say where they differ",
  blueprint: "Turn flat views (front, side, top) into the cubes that fit them all",
  simplify: "Turn a piece of many cubes into a few boxes with a small drawing, for crowds and distance",
  voxelize: "Turn any mesh (.glb, .obj, a scene) into cubes: a draft of volume, with its colours",
  export: "Take a piece to Godot, Roblox, Unity, Unreal, Blender or the web, as .glb",
  view: "One page to see a piece in any browser: turn it, play it and go to each fault",
  soft: "Build a character with skin from a Python file, in low poly or as a cartoon",
  critique: "The strictest look at a piece against a picture: shape, colour, light and detail by zone",
  edit: "A page where a person moves by hand the points of a part of a character",
  weigh: "Find what makes a Godot scene slow without being noticed",
  sheet: "Read a character sheet (front, side, back) into the measures of a body",
  ready: "Say if a .glb is ready for a game on a class of device, and make its LODs",
  guide: "How to make things with the kit and the studio, by topic",
};
const PIECE = ["target", "piece", "state"];
const PLACES = { show: PIECE, compare: PIECE, simplify: PIECE, voxelize: PIECE, export: PIECE, view: PIECE, soft: ["target"], sheet: ["target"], ready: ["target"], critique: PIECE, trace: ["reference"], look: ["pictures"], weigh: ["scene"], guide: ["topic"] };
const SECONDS = { critique: 300, simplify: 150, voxelize: 150, export: 280, view: 150, soft: 150, blueprint: 150, weigh: 320 };

/** A file name from what was looked at: the same look replaces its own picture. */
export function slug(...parts) {
  const words = parts.filter((part) => typeof part === "string" && part).map((part) => part.split(/[\\/]/).pop().replace(/\.[a-z0-9]+$/i, "").replace(/[^\w-]+/g, "_"));
  return words.join("-").slice(0, 80) || "sheet";
}

/** The libraries in a script: its pieces and their states, read from `const LIST := {...}`. */
export function pieces(code) {
  const start = code.search(/^const LIST\s*:?=/m);
  if (start < 0 || !/^static func make\(/m.test(code)) return [];
  const rest = code.slice(start).split("\n");
  const end = rest.findIndex((line, i) => i > 0 && /^(?:static\s+)?(?:func|const|var|class|signal|enum|@)/.test(line));
  const block = (end < 0 ? rest : rest.slice(0, end)).join("\n");
  const states = (text) => [...text.matchAll(/"([^"]*)"/g)].map((m) => m[1]);
  const asFacts = [...block.matchAll(/"([^"]+)"\s*:\s*\{[^{}]*?"states"\s*:\s*\[([^\]]*)\]/g)].map(([, name, list]) => ({ name, states: states(list) }));
  if (asFacts.length) return asFacts;
  // A game that already had its list as rows: "lamp": ["Wall lamp", "Lamps", ["on", "off"], ...]
  return [...block.matchAll(/"([^"]+)"\s*:\s*\[((?:[^\[\]\n]|\[[^\]]*\])*)\]/g)].map(([, name, row]) => ({ name, states: states(row.match(/\[([^\]]*)\]/)?.[1] ?? "") }));
}

/** What the report asks for: how many to fix and to decide. */
export function verdict(text) {
  const count = (word) => text.split("\n").filter((line) => line.startsWith(word)).length;
  return { fix: count("FIX"), decide: count("DECIDE") };
}

/** Where the studio of a project listens: in the plugin's data, or in the temporary folder if that path has no room for a socket (107 bytes). */
function door(host) {
  const name = `${createHash("sha256").update(host.project).digest("hex").slice(0, 12)}.sock`;
  const near = path.join(host.data, name);
  return Buffer.byteLength(near) < 100 ? near : path.join(process.env.XDG_RUNTIME_DIR || tmpdir(), `voxel-forge-${name}`);
}
const open = (host) => {
  try {
    return existsSync(door(host));
  } catch {
    return true; // outside of what the plugin may read: it does not matter, it is only for the message
  }
};

/**
 * One call to the studio of the project. The studio stays open between calls, as a background process of the
 * plugin, and closes alone after 15 minutes without use. Stopping a call, or running out of time,
 * closes it with its Godot: the next call opens another.
 */
async function request(host, python, godot, name, args, seconds) {
  const where = door(host);
  await mkdir(host.data, { recursive: true });
  const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const folder = path.join(host.data, "calls");
  await mkdir(folder, { recursive: true });
  const ask = path.join(folder, `${id}.ask.json`);
  const got = path.join(folder, `${id}.got.json`);
  await writeFile(ask, JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } }));
  const once = () => host.run("python3", [ASK, where, ask, got, String(seconds)], { timeoutMs: (seconds + 15) * 1000, progress: false });
  try {
    let run = await once();
    if (run.exitCode === 3) {
      await host.run("python3", [STUDIO, "--project", host.project, "--listen", where], { background: true, env: { GODOT: godot }, progress: false });
      for (let tries = 0; run.exitCode === 3 && tries < 40; tries++) {
        await new Promise((resolve) => setTimeout(resolve, 150));
        if (host.signal?.aborted) throw new Error("Stopped");
        run = await once();
      }
      if (run.exitCode === 3) throw new Error("The studio did not open.");
    }
    if (run.exitCode) throw new Error(run.exitCode === 4 ? "The look took too long or was stopped; the studio was closed." : `The studio failed.\n${String(run.output ?? "").slice(-1200)}`);
    const message = JSON.parse(await readFile(got, "utf8"));
    if (message.error) throw new Error(message.error.message);
    return message.result;
  } finally {
    await Promise.all([rm(ask, { force: true }), rm(got, { force: true })]);
  }
}

const given = (value) => value !== undefined && value !== null && value !== "" && !(Array.isArray(value) && !value.length);

async function call(tool, input, host) {
  if (!existsSync(path.join(host.project, "project.godot"))) throw new Error("There is no project.godot in this folder. Run it where the Godot project is.");
  const [python, godot] = await Promise.all([host.which("python3"), host.which("godot")]);
  if (!python) throw new Error("Python 3 isn't on this computer.");
  if (!godot) throw new Error("Godot isn't on this computer.");
  const args = Object.fromEntries(Object.entries(input).filter(([, value]) => given(value)));
  const result = await request(host, python, godot, tool, args, SECONDS[tool] ?? 120);
  const text = result.content.filter((part) => part.type === "text").map((part) => part.text).join("\n");
  const picture = result.content.find((part) => part.type === "image")?.data;
  const home = path.join(host.project, HOME);
  await mkdir(home, { recursive: true });
  const file = picture ? path.join(home, `${tool}-${slug(args.target ?? args.scene ?? args.reference, args.piece, args.state, args.view)}.png`) : undefined;
  if (file) await writeFile(file, Buffer.from(picture, "base64"));
  const ok = !result.isError;
  if (tool === "show") await writeFile(path.join(home, "last.json"), JSON.stringify({ input: args, text, ok, file, at: Date.now() }));
  return { text, ok, file, picture };
}

async function last(project) {
  const file = path.join(project, HOME, "last.json");
  if (!existsSync(file)) return null;
  const seen = JSON.parse(await readFile(file, "utf8"));
  const picture = seen.file && existsSync(seen.file) ? (await readFile(seen.file)).toString("base64") : undefined;
  return { ...seen, picture };
}

/** The scripts of the project that are libraries, at most 400 files deep enough to matter. */
async function libraries(project) {
  const found = [];
  const walk = async (folder, depth) => {
    for (const entry of await readdir(folder, { withFileTypes: true })) {
      if (entry.name.startsWith(".") || ["addons", "node_modules", "test_output"].includes(entry.name)) continue;
      const full = path.join(folder, entry.name);
      if (entry.isDirectory()) {
        if (depth < 5) await walk(full, depth + 1);
      } else if (entry.name.endsWith(".gd")) {
        const list = pieces(await readFile(full, "utf8"));
        if (list.length) found.push({ path: `res://${path.relative(project, full).split(path.sep).join("/")}`, pieces: list });
      }
    }
  };
  await walk(project, 0);
  return found.sort((a, b) => a.path.localeCompare(b.path));
}

const studioEntries = TOOLS.filter((tool) => tool.name !== "guide").map((tool) => {
  const { project: _project, ...properties } = tool.inputSchema.properties;
  return {
    name: tool.name,
    summary: SUMMARY[tool.name],
    description: tool.description,
    risk: "write", // it keeps its picture in the project's .ohmygame/voxel-forge
    scope: "project",
    positional: PLACES[tool.name],
    input: { type: "object", properties, required: tool.inputSchema.required },
    async run(input, host) {
      host.progress(open(host) ? tool.name : "Opening Godot, a few seconds the first time");
      const { text, ok, file } = await call(tool.name, input, host);
      // what could not be done has to fail, or a script goes on as if nothing had happened. What is to FIX in a piece is an answer, and so is what weigh finds
      if (!ok && !/^WEIGHT: \d+ to fix/m.test(text)) throw new Error(file ? `${text}\nPicture: ${file}` : text);
      return { text: file ? `${text}\nPicture: ${file}` : text, files: file ? [file] : [], data: { ok, file, ...verdict(text) } };
    },
  };
});

// what the studio's own guide offers; "start" is for agents without this plugin: here its Skill says it
const TOPICS = TOOLS.find((tool) => tool.name === "guide").inputSchema.properties.topic.enum.filter((topic) => topic !== "start");

export default [
  ...studioEntries,
  {
    name: "guide",
    summary: SUMMARY.guide,
    description: "method (how to design and how to look), picture (working from a reference), blueprint (flat views to cubes), compare (what still differs), pieces (voxel functions, materials, mistakes), characters, joints, motion, animals, styles (low poly, smooth and imported models), simplify, light (fewer triangles with the same look), optimize, studio.",
    risk: "read",
    positional: ["topic"],
    input: { type: "object", properties: { topic: { type: "string", enum: TOPICS, default: "method" } } },
    examples: [{ input: { topic: "method" }, about: "How to design a piece and how to look at it" }],
    async run({ topic }) {
      return { text: await readFile(path.join(HERE, "references", `${topic}.md`), "utf8"), data: { topic } };
    },
  },
  {
    name: "kit",
    summary: "Copy the voxel kit (forge, carve, figure, rig, shaders) into this Godot project, at res://voxel_forge/",
    description: "Only voxel pieces need it; other styles use the studio alone. Files you changed there are kept unless --force. Adds voxel_forge/cache/ to .gitignore.",
    risk: "write",
    scope: "project",
    input: { type: "object", properties: { force: { type: "boolean", default: false, description: "Replace kit files that were changed in the project" } } },
    async run({ force }, host) {
      if (!existsSync(path.join(host.project, "project.godot"))) throw new Error("There is no project.godot in this folder. Run it where the Godot project is.");
      const to = path.join(host.project, "voxel_forge");
      const names = (await readdir(KIT)).filter((name) => /\.(gd|gdshader|gdshaderinc)$/.test(name));
      const differs = async (name) => existsSync(path.join(to, name)) && !(await readFile(path.join(to, name))).equals(await readFile(path.join(KIT, name)));
      const changed = [];
      for (const name of names) if (await differs(name)) changed.push(name);
      if (changed.length && !force) throw new Error(`These kit files were changed in the project: ${changed.join(", ")}. Nothing was copied. Use --force to replace them.`);
      await mkdir(to, { recursive: true });
      for (const name of names) await copyFile(path.join(KIT, name), path.join(to, name));
      const ignore = path.join(host.project, ".gitignore");
      const ignored = existsSync(ignore) && (await readFile(ignore, "utf8")).split("\n").some((line) => line.trim() === "voxel_forge/cache/");
      if (!ignored) await appendFile(ignore, `${existsSync(ignore) ? "\n" : ""}voxel_forge/cache/\n`);
      return { text: `Copied ${names.length} files to res://voxel_forge/${changed.length ? `, replacing ${changed.join(", ")}` : ""}.`, data: { files: names, replaced: changed } };
    },
  },
  {
    name: "targets",
    summary: "For the panel: the libraries of the project, their pieces and the last look",
    agents: false,
    risk: "read",
    scope: "project",
    input: { type: "object", properties: {} },
    async run(_input, host) {
      const show = TOOLS.find((tool) => tool.name === "show").inputSchema.properties;
      const libs = await libraries(host.project);
      return { text: `${libs.length} libraries`, data: { libraries: libs, views: show.view.enum, modes: show.mode.enum, lights: show.light.enum, last: await last(host.project) } };
    },
  },
  {
    name: "sheet",
    summary: "For the panel: a look, with its picture inside the answer",
    agents: false,
    risk: "write",
    scope: "project",
    input: { type: "object", properties: { target: { type: "string" }, piece: { type: "string" }, state: { type: "string" }, view: { type: "string" }, mode: { type: "string" }, light: { type: "string" } }, required: ["target"] },
    async run(input, host) {
      host.progress(open(host) ? "Looking" : "Opening Godot, a few seconds the first time");
      const { text, ok, file, picture } = await call("show", input, host);
      return { text, files: file ? [file] : [], data: { ok, picture, ...verdict(text) } };
    },
  },
];
