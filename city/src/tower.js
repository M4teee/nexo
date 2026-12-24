/* The building of a project, for the projects page: the central tower of an island of Nexo City, made by the same code that
   makes it in the city (architecture.js) and drawn by the same one (render.js), so it cannot look like something else.
   Two things are its own. The shaft is divided in sections, one for each delivery, with a dark joint between them. And its
   lights say how the work goes: a section has a band of floors for each task, lit when the task is done.
   scripts/build_city_plugin.py builds it into src/nexo/data/work-app/towers.js. */
import * as THREE from "three";
import { EMBLEM, ARCHETYPE, MATERIAL, P, crown, finish, rngFor } from "./architecture.js";
import { emptyScene, disposeScene, buildIslands, buildBuildings } from "./render.js";
import { CELL } from "./layout.js";

const SHAPES = ["indice", "gemelas", "megagrua"];          // the central towers whose shaft can be divided
const FOOT = 74, GROUND = 4, SEED = 7, FOV = 30, JOINT = 3, BANDS = 12, OFF = 0.1, GLOW = 1.05;   // GLOW: nearly every window of a finished floor is lit, so that it cannot be taken for one that is not
const LEVEL = { done: 1, doing: 0.3, todo: 0 };

/* The part of a building between two heights. What is tilted, or as thin as a slab, is not cut: its middle decides. */
export function between(parts, a, b) {
  const out = [];
  for (const p of parts) {
    const low = p.c[1] - p.s[1] / 2, high = p.c[1] + p.s[1] / 2;
    if (p.rx || p.rz || p.g === "wedge" || p.s[1] < 1) { if (p.c[1] >= a && p.c[1] < b) out.push(p); continue; }
    const from = Math.max(low, a), to = Math.min(high, b);
    if (to - from > 0.01) out.push({ ...p, c: [p.c[0], (from + to) / 2, p.c[2]], s: [p.s[0], to - from, p.s[2]] });
  }
  return out;
}

/* How lit each band of a section is, from the ground up: what is done, what is in progress and what is left */
export function bandsOf(tasks) {
  const states = ["done", "doing", "todo"].flatMap((state) => tasks.filter((x) => x === state)), n = Math.min(BANDS, Math.max(1, states.length));
  return Array.from({ length: n }, (_, k) => LEVEL[states[Math.floor((k + 0.5) / n * states.length)]] || 0);
}

/* spec: { shape: number, name, sections: [{ tasks: ["done" | "doing" | "todo"] }] from the ground up, base: [state] (what
   belongs to no section; its lights are in the podium) }
   → { buildings (one for each band, with its `section` and its `level`), ranges: [[low, high]] of each section, base: [low, high], top } */
export function towerBuildings({ shape = 0, name = "", sections = [], base = [] }) {
  const kind = SHAPES[shape % SHAPES.length], made = EMBLEM[kind](0, 0, GROUND, 1, rngFor(name + kind, SEED), name).parts;
  const whole = finish({ type: "emblema", x: 0, z: 0, base: GROUND, light: 1, parts: made }), bodies = made.filter((p) => p.g === "box" && p.m === MATERIAL.glass && p.s[1] > 100);
  const foot = Math.min(...bodies.map((p) => p.c[1] - p.s[1] / 2)), roof = Math.max(...bodies.map((p) => p.c[1] + p.s[1] / 2));
  const buildings = [], put = (section, level, parts, more) => { if (parts.length) buildings.push(finish({ type: "emblema", shape: kind, x: 0, z: 0, base: GROUND, light: 1, parts, section, level, ...more })); };
  const solid = made.filter((p) => !p.signType).map((p) => (p.m === MATERIAL.glass && p.v ? { ...p, v: GLOW } : p));   // without the screen of the shaft, which would hide the floors: the page has the name
  const stack = (section, a, b, tasks) => bandsOf(tasks).forEach((level, k, all) => put(section, level, between(solid, a + (b - a) * k / all.length, a + (b - a) * (k + 1) / all.length)));
  stack(-1, 0, foot, base.length ? base : ["done"]);
  // a delivery with more tasks has more floors, but never so many that another one cannot be seen
  const weight = sections.map((x) => 3 + Math.min(BANDS, x.tasks.length)), sum = weight.reduce((n, x) => n + x, 0) || 1, ranges = [];
  let y = foot;
  sections.forEach((section, n) => {
    const from = y + (n ? JOINT : 0), to = n === sections.length - 1 ? roof : y + (roof - foot) * weight[n] / sum;
    if (n) {
      const around = solid.filter((p) => p.g === "box" && p.s[0] > 3 && p.s[2] > 3 && !p.rx && !p.rz && p.c[1] - p.s[1] / 2 < y && p.c[1] + p.s[1] / 2 > from), at = (p, low, high, grow, o) => P("box", p.c[0], low, high, p.c[2], p.s[0] + grow, p.s[2] + grow, { ry: p.ry, m: MATERIAL.metal, ...o });
      put(null, 1, around.flatMap((p) => [at(p, y, from, -3), at(p, y - 0.5, y + 0.3, 2.4), at(p, from - 0.3, from + 0.5, 2.4), { ...at(p, from - 0.75, from - 0.35, 1.6), g: "pantalla", light: 0.75 }]));
    }
    stack(n, from, to, section.tasks);
    ranges.push([from, to]);
    y = to;
  });
  if (!sections.length) put(null, 0, between(solid, foot, roof));
  // the crown is for the end: it is lit when there is nothing left to do
  const every = [...base, ...sections.flatMap((x) => x.tasks)], end = { parts: between(solid, roof, Infinity) };
  crown(Object.assign(end, { parts: [...bodies.map((p) => ({ ...p })), ...end.parts] }), 1);
  put(null, every.length && every.every((x) => x === "done") ? 1 : 0, end.parts.slice(bodies.length));
  // the rest of the district is dark
  for (let gx = -6; gx <= 6; gx++) for (let gz = -6; gz <= 6; gz++) {
    const x = gx * CELL, z = gz * CELL, far = Math.hypot(x, z), r = rngFor(gx + "," + gz, SEED), w = CELL - 3;
    if (far >= FOOT - 11 || (Math.abs(x) <= 28 && Math.abs(z) <= 28) || r() < 0.14) continue;
    buildings.push(finish({ type: "ambiental", x, z, base: GROUND, light: 0.4, parts: ARCHETYPE.bajo(x, z, w, w, GROUND, 4 + r(0, 9) * (1 - far / FOOT * 0.5), 0.05, r), ambient: true, section: null, level: 1 }));
  }
  return { buildings, ranges, base: [GROUND, foot], top: whole.top };
}

const circle = (r, n = 72) => Array.from({ length: n }, (_, i) => [Math.cos(i / n * Math.PI * 2) * r, Math.sin(i / n * Math.PI * 2) * r]);
function islandPlan() {
  const streets = [];
  for (let g = -6; g <= 5; g++) { const at = (g + 0.5) * CELL, half = Math.sqrt(Math.max(0, (FOOT - 6) ** 2 - at * at)); streets.push([[at, GROUND, -half], [at, GROUND, half]], [[-half, GROUND, at], [half, GROUND, at]]); }
  return { islands: [{ coast: circle(FOOT), promenade: circle(FOOT + 7), coastRoad: circle(FOOT - 3), elev: GROUND, center: [0, 0], radius: FOOT }], plazas: [{ x: 0, z: 0, r: 34 }], streets };
}

/* One renderer for every tower of the page: it draws outside the document and each canvas receives a copy, so a page with
   many towers uses a single WebGL context. Without WebGL there are no towers, and the page says the same in words. */
let renderer = null, broken = false;
function engine() {
  if (renderer || broken) return renderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "low-power" }); renderer.outputColorSpace = THREE.SRGBColorSpace; }
  catch (_) { broken = true; }
  return renderer;
}
/* A view: { y: the height it looks at, span: how much height fits, theta: from which side, phi: from how high, shift: how
   far to the left of the middle the building stands, as a part of the width } */
export function openTower(spec) {
  if (!engine()) return null;
  const made = towerBuildings(spec), { buildings } = made, scene = emptyScene(), camera = new THREE.PerspectiveCamera(FOV, 1, 2, 9000), at = new THREE.Vector3();
  scene.fog.near = 620; scene.fog.far = 2600;   // the horizon is close here: it has to fade, not to be a line
  buildIslands(scene, islandPlan());
  const { meshes } = buildBuildings(scene, buildings);
  const full = meshes.map((m) => ({ m, owner: m.userData.owner, act: m.geometry.attributes.aAct, windows: m.geometry.attributes.aAct.array.slice(), color: m.instanceColor.array.slice(), lamp: m.material.isMeshBasicMaterial }));
  const out = {
    ...made, levels: buildings.map((e) => e.level),
    /* Light each building of `buildings` as `levels` says (0 to 1), and dim it as `shades` says */
    light(levels, shades) {
      for (const { m, owner, act, windows, color, lamp } of full) {
        owner.forEach((k, i) => {
          const on = levels[k], f = (shades ? shades[k] : 1) * (lamp ? OFF + (1 - OFF) * on : 1);
          act.array[i] = windows[i] * on;
          for (let c = i * 3; c < i * 3 + 3; c++) m.instanceColor.array[c] = color[c] * f;
        });
        act.needsUpdate = m.instanceColor.needsUpdate = true;
      }
    },
    /* Draw it into a canvas of w × h */
    draw(canvas, w, h, { y = made.top / 2 - 14, span = made.top + 34, theta = 0.42, phi = 1.36, shift = 0 } = {}) {
      const pen = canvas.getContext && canvas.getContext("2d");
      if (!pen || w < 8 || h < 8) return false;
      const r = span / 2 / Math.tan(FOV * Math.PI / 360);
      camera.aspect = w / h;
      if (shift) camera.setViewOffset(w, h, w * shift, 0, w, h); else camera.clearViewOffset();
      camera.position.set(r * Math.sin(phi) * Math.sin(theta), Math.max(8, y + r * Math.cos(phi)), r * Math.sin(phi) * Math.cos(theta));
      camera.lookAt(0, y, 0); camera.updateProjectionMatrix(); camera.updateMatrixWorld();
      const size = renderer.domElement;
      if (size.width !== w || size.height !== h) renderer.setSize(w, h, false);
      renderer.render(scene, camera);
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      pen.drawImage(size, 0, 0);
      return true;
    },
    /* Where a height of the building is in the last drawing, from 0 (top) to 1 (bottom) */
    project: (y) => (1 - at.set(0, y, 0).project(camera).y) / 2,
    close() { disposeScene(scene); }
  };
  out.light(out.levels);
  return out;
}
