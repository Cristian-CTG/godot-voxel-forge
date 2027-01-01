// The panel: pick a piece of the project, see its sheet and read its report. It asks the plugin's
// entries `targets` (what there is, and the last look) and `sheet` (a look).
const $ = (id) => document.getElementById(id);
const es = (navigator.language || "").toLowerCase().startsWith("es");
const T = es
  ? {
      go: "Ver", all: "Todas las piezas", other: "Otra ruta…", path: "res://… .gd, .tscn o .glb", anyState: "Estado",
      empty: "Elige una pieza y pulsa Ver. La primera vez Godot tarda unos segundos en abrir.",
      none: "Este proyecto no tiene bibliotecas de piezas todavía. Escribe la ruta de una escena, un script o un modelo .glb.",
      ok: "Nada roto", fix: (n) => `${n} por corregir`, decide: (n) => `${n} por decidir`, failed: "No se pudo ver", looking: "Mirando…",
      views: { sheet: "Cuatro vistas", front: "Frente", back: "Atrás", left: "Izquierda", right: "Derecha", top: "Arriba", iso: "3/4", iso_back: "3/4 atrás", parts: "Partes", weight: "Peso", read: "Silueta", joints: "Articulaciones", before: "Antes y ahora", camera: "Cámara de la escena" },
      modes: { shaded: "Con color", wire: "Malla", clay: "Arcilla" },
      lights: { "": "Luz sola", studio: "Estudio", own: "La de la escena", night: "Noche" },
    }
  : {
      go: "Show", all: "All pieces", other: "Another path…", path: "res://… .gd, .tscn or .glb", anyState: "State",
      empty: "Pick a piece and press Show. The first time Godot takes a few seconds to open.",
      none: "This project has no libraries of pieces yet. Type the path of a scene, a script or a .glb model.",
      ok: "Nothing broken", fix: (n) => `${n} to fix`, decide: (n) => `${n} to decide`, failed: "Could not look", looking: "Looking…",
      views: { sheet: "Four views", front: "Front", back: "Back", left: "Left", right: "Right", top: "Top", iso: "3/4", iso_back: "3/4 back", parts: "Parts", weight: "Weight", read: "Outline", joints: "Joints", before: "Before and now", camera: "Scene camera" },
      modes: { shaded: "Shaded", wire: "Wire", clay: "Clay" },
      lights: { "": "Light by itself", studio: "Studio", own: "The scene's own", night: "Night" },
    };

const library = $("library"), piece = $("piece"), state = $("state"), pathBox = $("path"), view = $("view"), mode = $("mode"), light = $("light");
const go = $("go"), board = $("board"), picture = $("picture"), empty = $("empty");
let libraries = [];
let busy = false;

// What each select holds is kept here: a custom element may take a moment to say its new value.
const now = new Map();
const fill = (select, pairs, value) => {
  const picked = pairs.some(([v]) => v === value) ? value : (pairs[0]?.[0] ?? "");
  select.replaceChildren(...pairs.map(([v, label]) => new Option(label, v, v === picked, v === picked)));
  select.value = picked;
  now.set(select, picked);
};
const of = (select) => now.get(select) ?? "";
const full = (where) => (!where || where.includes("://") || where.startsWith("/") ? where : `res://${where}`);
const target = () => (of(library) === "+" ? pathBox.value.trim() : of(library));
const chosen = () => libraries.find((lib) => lib.path === of(library));

function pickLibrary(keepPiece = "", keepState = "") {
  const lib = chosen();
  pathBox.hidden = of(library) !== "+";
  piece.hidden = state.hidden = !lib;
  if (!lib) return;
  fill(piece, [["", T.all], ...lib.pieces.map((p) => [p.name, p.name])], keepPiece);
  pickPiece(keepState);
}
function pickPiece(keepState = "") {
  const states = chosen()?.pieces.find((p) => p.name === of(piece))?.states ?? [];
  state.hidden = states.length < 2;
  fill(state, states.map((s) => [s, s]), keepState);
}

function report(text, data, seconds) {
  const lines = text.split("\n").filter((line) => line.trim());
  const took = lines.at(-1)?.match(/^\(([\d.]+) s\)$/);
  if (took) lines.pop();
  const bad = !data.ok;
  const headline = data.fix ? T.fix(data.fix) + (data.decide ? ` · ${T.decide(data.decide)}` : "") : bad ? T.failed : data.decide ? T.decide(data.decide) : T.ok;
  $("verdict").className = `verdict ${bad || data.fix ? "bad" : "good"}`;
  $("headline").textContent = headline;
  $("took").textContent = took ? `${took[1].replace(".", es ? "," : ".")} s` : seconds ? `${seconds} s` : "";
  $("lines").replaceChildren(
    ...lines.map((line) => {
      const item = document.createElement("li");
      item.textContent = line;
      if (line.startsWith("FIX")) item.className = "fix";
      else if (line.startsWith("DECIDE")) item.className = "decide";
      return item;
    }),
  );
  $("slip").hidden = false;
  return headline;
}

function showPicture(base64) {
  picture.hidden = !base64;
  empty.hidden = Boolean(base64);
  if (base64) picture.src = `data:image/png;base64,${base64}`;
}

async function look() {
  const what = target();
  if (!what || busy) return;
  busy = true;
  go.disabled = true;
  board.classList.add("busy");
  if (picture.hidden) empty.textContent = T.looking;
  const input = { target: what, piece: chosen() ? of(piece) : "", state: chosen() && !state.hidden ? of(state) : "", view: of(view), mode: of(mode), light: of(light) };
  try {
    const result = await omg.call("voxel_forge_sheet", input, ({ message }) => {
      if (message && picture.hidden) empty.textContent = message;
    });
    showPicture(result.data?.picture);
    const headline = report(result.text, result.data ?? { ok: false });
    omg.state(`Voxel Forge shows ${[what, input.piece, input.state].filter(Boolean).join(" ")} (${input.view}): ${headline}`, { ...input, report: result.text });
    void omg.store.set("picked", input);
  } catch (error) {
    report(String(error.message ?? error), { ok: false });
    if (picture.hidden) empty.textContent = T.empty;
  } finally {
    busy = false;
    go.disabled = false;
    board.classList.remove("busy");
  }
}

go.textContent = T.go;
pathBox.setAttribute("placeholder", T.path);
empty.textContent = T.empty;
for (const select of [library, piece, state, view, mode, light]) select.addEventListener("change", () => now.set(select, select.value));
library.addEventListener("change", () => pickLibrary());
piece.addEventListener("change", () => pickPiece());
go.addEventListener("click", () => void look());
pathBox.addEventListener("keydown", (event) => event.key === "Enter" && void look());
picture.addEventListener("click", () => board.classList.toggle("near"));

try {
  const { data } = await omg.call("voxel_forge_targets", {});
  libraries = data.libraries;
  const picked = (await omg.store.get("picked").catch(() => null)) ?? data.last?.input ?? {};
  fill(view, data.views.map((v) => [v, T.views[v] ?? v]), picked.view ?? "sheet");
  fill(mode, data.modes.map((v) => [v, T.modes[v] ?? v]), picked.mode ?? "shaded");
  fill(light, ["", ...data.lights].map((v) => [v, T.lights[v] ?? v]), picked.light ?? "");
  const wanted = full(picked.target ?? "");
  const known = libraries.some((lib) => lib.path === wanted);
  fill(library, [...libraries.map((lib) => [lib.path, lib.path.replace("res://", "")]), ["+", T.other]], known ? wanted : picked.target || !libraries.length ? "+" : libraries[0].path);
  if (!known && picked.target) pathBox.value = picked.target;
  pickLibrary(picked.piece ?? "", picked.state ?? "");
  if (!libraries.length) empty.textContent = T.none;
  if (data.last) {      // what an agent or the person looked at last
    showPicture(data.last.picture);
    report(data.last.text, { ok: data.last.ok, ...countOf(data.last.text) });
  }
} catch (error) {
  report(String(error.message ?? error), { ok: false });
}

function countOf(text) {
  const count = (word) => text.split("\n").filter((line) => line.startsWith(word)).length;
  return { fix: count("FIX"), decide: count("DECIDE") };
}
