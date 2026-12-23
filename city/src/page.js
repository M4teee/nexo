/* Standalone page (development and screenshots): loads a snapshot made by tools/snapshot.py from the URL in ?data=
   (default ./demo/snapshot.json, git-ignored). Inside Obsidian the city runs as the nexo-city plugin (plugin/main.js). */
import { TEMPLATE } from "./template.js";
import { buildCity, emptyMemory } from "./city.js";
import { startInteraction } from "./interaction.js";

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const root = document.querySelector("#nexo");
root.tabIndex = 0;
root.innerHTML = TEMPLATE;
const params = new URLSearchParams(location.search);
const source = params.get("data") || "./demo/snapshot.json";

let snap = null;
try { snap = await fetch(source, { cache: "no-store" }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); }
catch (err) { root.insertAdjacentHTML("beforeend", `<div class="nogl">No snapshot at ${esc(source)}. Create one with <code>python3 city/tools/snapshot.py VAULT --out city/demo/snapshot.json</code>.</div>`); }

if (snap) {
  const C = buildCity(snap, emptyMemory());
  let scene = null;
  try {
    const probe = document.createElement("canvas");
    if (!(probe.getContext("webgl2") || probe.getContext("webgl"))) throw new Error("no WebGL");
    const { createScene } = await import("./render.js");
    scene = createScene(root.querySelector("#map"), C.plan, C.buildings, C.traffic, { minHeight: C.minHeight, ambient: C.ambient });
  } catch (err) {
    root.querySelector("#map").insertAdjacentHTML("afterbegin", `<div class="nogl">WebGL is not available: ${esc(err.message || err)}</div>`);
  }
  const hostApi = {
    openNode(n) { const path = n.type === "documento" ? n.id : n.data.path; if (path && !n.data.external) location.href = `obsidian://open?vault=${encodeURIComponent(snap.boveda)}&file=${encodeURIComponent(path)}`; },
    settings: { read: () => ({}), save: () => {} },
    update: () => location.reload(),
    state: `SNAPSHOT ${String(snap.generada).slice(0, 16).replace("T", " ")}`
  };
  window.__city = { snap, ...C, scene, ui: startInteraction({ root, C, scene, hostApi }) };
}
