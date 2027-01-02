// node --test entries.test.mjs
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import entries, { pieces, slug, verdict } from "./entries.mjs";

test("a library gives its pieces and states, and other scripts give none", () => {
  const code = 'extends RefCounted\nconst LIST := {\n\t"pine": {"states": ["green", "snow"], "tris": 400, "floor": true},\n\t"rock": {"states": ["grey"], "tris": 200}}\n\nstatic func make(k: String, state: String) -> Node3D:\n\tvar other := {"no": {"states": ["x"]}}\n\treturn Node3D.new()\n';
  assert.deepEqual(pieces(code), [{ name: "pine", states: ["green", "snow"] }, { name: "rock", states: ["grey"] }]);
  assert.deepEqual(pieces('const LIST := {"a": {"states": ["x"]}}\n'), []);
  assert.deepEqual(pieces("extends Node3D\n"), []);
  const rows = 'const LIST := {      # name, group, states\n\t"box": ["Junction box", "Cables", ["shut", "open"], "To the wall"],\n\t"pick": ["Pick", .92, "the foot"]}\nstatic func make(k: String, state: String) -> Node3D:\n\treturn null\n';
  assert.deepEqual(pieces(rows), [{ name: "box", states: ["shut", "open"] }, { name: "pick", states: [] }]);
});

test("the same look always has the same file name", () => {
  assert.equal(slug("res://kit/pieces.gd", "lamp", "on", "sheet"), "pieces-lamp-on-sheet");
  assert.equal(slug("/a b/c d.tscn", undefined, ""), "c_d");
  assert.equal(slug(), "sheet");
});

test("the verdict counts what to fix and what to decide", () => {
  assert.deepEqual(verdict("post a: 2 TO FIX\nFIX 1: two faces flicker\nFIX: it should stand\nDECIDE: a bit off\n(0.1 s)"), { fix: 2, decide: 1 });
});

test("every studio tool is a command, and tools.json is what studio.py offers now", () => {
  const tools = JSON.parse(readFileSync(new URL("./studio/tools.json", import.meta.url), "utf8"));
  const names = entries.map((entry) => entry.name);
  for (const tool of tools) assert.ok(names.includes(tool.name), tool.name);
  for (const entry of entries) assert.ok(entry.summary, `${entry.name} has no summary`);
  const now = JSON.parse(execFileSync("python3", [fileURLToPath(new URL("./studio/studio.py", import.meta.url)), "tools"], { encoding: "utf8" }));
  assert.deepEqual(tools, now, "run: python3 studio/studio.py tools > studio/tools.json");
});

test("every guide that the Skill names exists and is offered", () => {
  const topics = entries.find((entry) => entry.name === "guide").input.properties.topic.enum;
  for (const topic of topics) assert.ok(existsSync(new URL(`./references/${topic}.md`, import.meta.url)), topic);
  const skill = readFileSync(new URL("./skills/voxel-forge/SKILL.md", import.meta.url), "utf8");
  for (const [, topic] of skill.matchAll(/`guide ([a-z]+)/g)) assert.ok(topics.includes(topic), topic);
});

test("the plugin and the studio have the same version", () => {
  const plugin = JSON.parse(readFileSync(new URL("./omg-plugin.json", import.meta.url), "utf8"));
  assert.ok(readFileSync(new URL("./studio/studio.py", import.meta.url), "utf8").includes(`"version": "${plugin.version}"`));
});

test("the Skill repeats the options that take several values", () => {
  const skill = readFileSync(new URL("./skills/voxel-forge/SKILL.md", import.meta.url), "utf8");
  assert.doesNotMatch(skill, /--(?:times|zone|from|only|keep|pictures) \S+ [\d.]/);
});

test("what cannot be looked at fails, and what has something to fix does not", async () => {
  const { mkdtempSync, rmSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const project = mkdtempSync(`${tmpdir()}/voxel-forge-`);
  writeFileSync(`${project}/project.godot`, "");
  const answer = (isError, text) => ({
    project, data: `${project}/data`, progress() {}, which: async (name) => name,
    run: async (_command, [, , , got]) => (writeFileSync(got, JSON.stringify({ result: { content: [{ type: "text", text }], isError } })), { exitCode: 0 }),
  });
  const show = entries.find((entry) => entry.name === "show");
  await assert.rejects(show.run({ target: "no.gd" }, answer(true, "File not found: res://no.gd")), /File not found/);
  assert.equal((await show.run({ target: "a.gd" }, answer(false, "a: 1 TO FIX\nFIX 1: two faces flicker"))).data.fix, 1);
  const weigh = entries.find((entry) => entry.name === "weigh");
  assert.equal((await weigh.run({ scene: "a.tscn" }, answer(true, "WEIGHT: 2 to fix"))).data.ok, false);
  await assert.rejects(weigh.run({ scene: "no.tscn" }, answer(true, "WEIGHT: scene not found. Usage: ...")), /scene not found/);
  rmSync(project, { recursive: true });
});
