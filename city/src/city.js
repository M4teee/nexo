/* Full construction of the city from a snapshot of the real vault. Plain JavaScript (no three.js).
   Used by the Obsidian plugin, the standalone page and the tests: a single pipeline for all three.
   The memory of places is saved in the plugin's data.json, so its keys (islas, nucleos, lotes, centro, radio) stay as they are. */
import { PROFILE } from "./profile.js";
import { adapt, signature } from "./adapter.js";
import { createModel } from "./model.js";
import { generateLayout, emptyMemory } from "./layout.js";
import { generateBuildings } from "./architecture.js";
import { spatialIndex, generateTraffic, generateAmbient } from "./traffic.js";

export { emptyMemory, signature };

export function buildCity(snapshot, memory = emptyMemory(), profile = PROFILE) {
  const t0 = performance.now();
  const org = adapt(snapshot, profile);
  const model = createModel(org);
  const plan = generateLayout(model, memory);
  const buildings = generateBuildings(plan, model);
  const idx = spatialIndex(buildings);
  const traffic = generateTraffic(model, buildings, idx, plan);
  const ambient = generateAmbient(plan, buildings);
  const minHeight = (x, z) => Math.max(plan.groundAt(x, z) + 4, idx.roofAt(x, z, 3) + 5);
  return { org, model, plan, buildings, idx, traffic, ambient, minHeight, memory: plan.memory, signature: signature(org), timings: { generationMs: Math.round(performance.now() - t0) } };
}

/* Rename or move in the memory: transfers lots and angles from one path (or folder) to another, without regenerating anything. */
export function renameInMemory(memory, oldPath, newPath) {
  const move = (obj, prefix) => { for (const k of Object.keys(obj)) { const bare = k.startsWith(prefix) ? k.slice(prefix.length) : null; if (bare === null) continue; for (const [a, b] of [[oldPath, newPath], [oldPath + "/", newPath + "/"]]) if (bare === a || (a.endsWith("/") && bare.startsWith(a))) { obj[prefix + b + bare.slice(a.length)] = obj[k]; delete obj[k]; break; } } };
  move(memory.lotes || {}, ""); move(memory.nucleos || {}, "n:");
  return memory;
}

/* Reconciliation on open: if a file moved while Nexo was closed (terminal, Git), it recovers its place by matching,
   by file name, the remembered paths that no longer exist with the new paths that have no place. */
export function reconcile(memory, snapshot) {
  const exists = new Set(snapshot.archivos.map(a => a.ruta));
  const lost = Object.keys(memory.lotes || {}).filter(k => !exists.has(k));
  if (!lost.length) return 0;
  const unplaced = snapshot.archivos.map(a => a.ruta).filter(r => !(r in memory.lotes));
  const name = (r) => r.split("/").pop();
  let n = 0;
  for (const p of lost) {
    const cands = unplaced.filter(r => name(r) === name(p));
    if (cands.length === 1) { memory.lotes[cands[0]] = memory.lotes[p]; delete memory.lotes[p]; unplaced.splice(unplaced.indexOf(cands[0]), 1); n++; }
  }
  return n;
}
