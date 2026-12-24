/* Architecture V3: turns plazas, towers, resources and blocks into buildings made of parts. Plain JavaScript.
   Part = { g: "box" | "wedge" | "cyl" | "pantalla" (light panel), c, s, ry, rx, rz, m: material, v: windows, light, text, signType }.
   Shape, style, state and resource names are data values (profile, vault): they stay in Spanish.
   Three families, always easy to tell apart:
     · emblems (index tower of each focus island, tower of each child): unique silhouettes, crown of light and a sign with the name
     · resources: one shape per resource type (concepto = spire, herramienta = exposed frame, ...)
     · ambient fill: no crown or sign, darker, not selectable (V-20). */
import { mulberry32 } from "./util.js";
import { CELL, CHILD_PODIUM, FOCUS_PODIUM, FOCUS_PODIUM_HEIGHT } from "./layout.js";
import { t } from "./i18n.js";

export const MATERIAL = { concrete: 0, metal: 1, glass: 2, pale: 3 };
const { concrete: H, metal: M, glass: V, pale: C } = MATERIAL;
export const P = (g, x, y0, y1, z, w, d, o = {}) => ({ g, c: [x, (y0 + y1) / 2, z], s: [w, y1 - y0, d], ry: o.ry || 0, rx: o.rx || 0, rz: o.rz || 0, m: o.m ?? H, v: o.v ?? 0, light: o.light ?? 1, text: o.text, signType: o.signType, normal: o.normal });

/* State of the tower → light (lit when in use; dim when validated or an example; V-21) */
export const STATE_LIGHT = { "en-uso": 1, validado: 0.45, ejemplo: 0.5, "sin-revisar": 0.4, historico: 0.25, inactiva: 0.4, pausado: 0.5, terminado: 0.35, archivo: 0.25 };
export const STATE_NAME = {
  get "en-uso"() { return t("stateInUse"); },
  get validado() { return t("stateValidated"); },
  get ejemplo() { return t("stateExample"); },
  get "sin-revisar"() { return t("stateUnreviewed"); },
  get historico() { return t("stateHistorical"); },
  get inactiva() { return t("stateInactive"); },
  get pausado() { return t("statePaused"); },
  get terminado() { return t("stateFinished"); },
  get archivo() { return t("stateArchived"); }
};
export const RESOURCE_SHAPE = { concepto: "aguja", herramienta: "estructura", investigacion: "observatorio", nota: "monolito", apunte: "terrazas", fuente: "silos", practica: "taller", evaluacion: "monolito", referencia: "archivo", documento: "monolito", datos: "nave", plantilla: "nave", archivado: "archivo", entrada: "nave", taller: "monolito", ficha: "grua", repositorio: "nave" };
export const SHAPE_NAME = {
  get aguja() { return t("shapeSpire"); },
  get estructura() { return t("shapeFrame"); },
  get observatorio() { return t("shapeObservatory"); },
  get terrazas() { return t("shapeTerraces"); },
  get silos() { return t("shapeSilos"); },
  get taller() { return t("shapeWorkshop"); },
  get monolito() { return t("shapeMonolith"); },
  get archivo() { return t("shapeArchive"); },
  get grua() { return t("shapeCrane"); },
  get nave() { return t("shapeHall"); }
};

/* Personality of each district (from the style of the focus island): mix of building types, vacancy (empty lots = plazas),
   heights, curve (how much low buildings dominate) and cluster (how much the height gathers near what has meaning). */
const DISTRICT = {
  mercado: { mix: { terrazas: 0.3, bajo: 0.16, monolito: 0.18, torre: 0.2, megaedificio: 0.16 }, vacancy: 0.03, heights: [10, 74], curve: 1.3, cluster: 0.22 },
  corporativo: { mix: { monolito: 0.34, terrazas: 0.24, torre: 0.2, bajo: 0.22 }, vacancy: 0.16, heights: [14, 46], curve: 0.9, cluster: 0.5 },
  industrial: { mix: { galpon: 0.34, tanque: 0.16, chimenea: 0.12, bajo: 0.3, monolito: 0.08 }, vacancy: 0.08, heights: [6, 28], curve: 1.2, cluster: 0.4 },
  archivo: { mix: { bajo: 0.6, monolito: 0.4 }, vacancy: 0.22, heights: [4, 16], curve: 1, cluster: 0.5 },
  puerto: { mix: { galpon: 0.6, bajo: 0.4 }, vacancy: 0.1, heights: [5, 14], curve: 1, cluster: 0.5 },
  apagado: { mix: { bajo: 1 }, vacancy: 0.3, heights: [3, 8], curve: 1, cluster: 0.5 },
  infraestructura: { mix: { galpon: 0.4, tanque: 0.3, bajo: 0.3 }, vacancy: 0.1, heights: [5, 18], curve: 1, cluster: 0.5 }
};

/* Each building uses its own generator, seeded with its identifier: adding or removing one does not change the shape of the others. */
const hashText = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; };
export const rngFor = (key, seed) => { const g = mulberry32(hashText(key) ^ seed); const r = (a = 0, b = 1) => a + (b - a) * g(); r.raw = g; return r; };

/* Where the text of a sign goes: in front of its panel, however thick it is */
export const signAt = (p) => { const [nx, nz] = p.normal || [0, 1], out = Math.min(p.s[0], p.s[2]) / 2 + 0.08; return [p.c[0] + nx * out, p.c[1], p.c[2] + nz * out]; };

export function generateBuildings(plan, model) {
  const S = model.org.seed;
  const buildings = [];
  const lightOf = (nid) => { let n = model.get(nid); while (n && !(n.type === "nucleo" || n.type === "isla")) n = model.get(n.parent); return STATE_LIGHT[n?.data?.state] ?? 1; };

  /* 1. Main tower (index tower): megatower in three bodies (brutalist plinth, asymmetric shaft, structural crown)
        with a giant vertical screen that shows the name. AGENTS.md = antenna; ESTADO.md = screen on the plinth (only if they belong to the focus island). */
  for (const I of plan.islands) {
    const light = lightOf(I.id), shape = EMBLEM[I.data.emblem] ? I.data.emblem : "archivo-central", r = rngFor(I.id, S);
    const { parts, antenna: ant } = EMBLEM[shape](I.center[0], I.center[1], I.elev, light, r, I.name);
    const isTower = I.data.hubAt === "foco"; // own AGENTS.md and status note on the island hub itself (otherwise on each child tower)
    if (isTower && ant) antenna(parts, I.center[0] + ant[0], I.center[1] + ant[1], I.elev + ant[2], 92, light);
    const e = finish({ type: "emblema", shape, node: I.id, island: I.id, x: I.center[0], z: I.center[1], base: I.elev, light, parts, tower: isTower });
    if (isTower) statusSign(e, I.name, light);
    crown(e, light);
    buildings.push(e);
  }

  /* 2. Child tower: complex of three volumes on the podium (main tower, secondary tower, annex) with the materials
        of its focus island; horizontal sign on the podium and totem with the name. Height from its number of resource groups. */
  const FAMILY = { mercado: { sec: V, annex: H }, corporativo: { sec: H, annex: V }, industrial: { sec: M, annex: M }, archivo: { sec: H, annex: H } };
  plan.hubs.forEach((h) => {
    const n = model.get(h.id), light = lightOf(h.id), y0 = h.island.elev, height = h.height, yT = y0 + height, act = 0.55 * light + 0.08, r = rngFor(h.id, S);
    const shape = n.data.shape || ({ área: ["torre", "aguja", "marco"][hashText(h.id) % 3], materia: "campus", proyecto: "industrial", componente: "torre" }[n.data.childType] || "torre");
    const parts = [P("box", h.x, y0, yT, h.z, CHILD_PODIUM, CHILD_PODIUM, { v: 0.25 * light }), P("box", h.x, yT - 0.5, yT, h.z, CHILD_PODIUM + 0.6, CHILD_PODIUM + 0.6, { m: M })];
    // outer axis (away from the island), snapped to x or z: the totem and the sign go there; the secondary volumes go on the sides
    const ux = Math.cos(h.ang), uz = Math.sin(h.ang), alongX = Math.abs(ux) > Math.abs(uz), sg = alongX ? Math.sign(ux) : Math.sign(uz);
    const lat = (d) => alongX ? [h.x, h.z + d] : [h.x + d, h.z];
    if (n.data.childType === "componente") parts.push(...CHILD_TOWER[shape](h.x, h.z, yT, 0, act, r));
    else {
      const H = 78 + 12 * Math.min(4, n.children.length), fam = FAMILY[h.island.data.style] || FAMILY.mercado;
      parts.push(...(ARCHETYPE[shape] ? ARCHETYPE[shape](h.x, h.z, 14, 14, yT, H, act, r) : (CHILD_TOWER[shape] || CHILD_TOWER.campus)(h.x, h.z, yT, H, act, r)));
      const [sx, sz] = lat(9.6), [ax, az] = lat(-10.6), hs = H * 0.52;
      parts.push(P("box", sx, yT, yT + hs, sz, 6, 6, { m: fam.sec, v: act }), P("box", sx, yT + hs, yT + hs + 1.2, sz, 7.4, 7.4, { m: M }));
      parts.push(P("box", ax, yT, yT + H * 0.24, az, alongX ? 7 : 7, alongX ? 7 : 7, { m: fam.annex, v: act * 0.8 }), P("wedge", ax, yT + H * 0.24, yT + H * 0.24 + 4, az, 7, 7, { ry: alongX ? 0 : Math.PI / 2, m: M }));
    }
    const e = finish({ type: "nucleo", shape, node: h.id, island: h.island.id, x: h.x, z: h.z, base: y0, light, parts, ang: h.ang });
    crown(e, light);
    verticalSign(e, n.name, h, yT, light);
    // horizontal sign on the outer face of the podium
    const ox = alongX ? h.x + sg * (CHILD_PODIUM / 2 + 0.3) : h.x, oz = alongX ? h.z : h.z + sg * (CHILD_PODIUM / 2 + 0.3), hc = Math.min(5, height * 0.3);
    e.parts.push(P("pantalla", ox, yT - 2 - hc, yT - 2, oz, alongX ? 0.3 : 22, alongX ? 22 : 0.3, { light, m: C, text: n.name, signType: "pantalla", normal: alongX ? [sg, 0] : [0, sg] }));
    buildings.push(e);
  });

  /* 3. Documents: one block per document. Silhouette from the type of its group, height from its length (by bands),
        pictogram on the rooftop. A draft has its windows off. */
  for (const { node, m } of plan.lots) {
    const n = model.get(node), light = lightOf(node), shape = RESOURCE_SHAPE[n.resource] || "monolito", r = rngFor(node, S);
    const [lo, hi] = shape === "archivo" ? [10, 20] : shape === "silos" ? [12, 28] : shape === "nave" ? [8, 16] : [22, 54];
    const t = Math.min(1, Math.log2(1 + (n.data.size || 0) / 4000) / 5), h = lo + (hi - lo) * t + r(0, 3);
    const draft = n.data.state === "borrador";
    const parts = RESOURCE[shape](m.x, m.z, m.w, m.d, m.island.elev, h, (draft ? 0.12 : 0.45) * light + 0.06, r);
    const e = finish({ type: "recurso", shape, node, island: m.island.id, x: m.x, z: m.z, base: m.island.elev, light, parts });
    crown(e, light);
    pictogram(e, n.resource, light);
    buildings.push(e);
  }

  /* 4. Ambient fill with a personality per district; never taller than 60% of the nearest building with meaning */
  const meaningful = buildings.slice();
  const usedSpots = new Set(plan.blocks.filter(m => m.used).map(m => m.gx + "," + m.gz));
  const byKey = new Map(plan.blocks.map(m => [m.gx + "," + m.gz, m]));
  for (const m of plan.blocks) {
    const k0 = m.gx + "," + m.gz; if (usedSpots.has(k0)) continue;
    const styleName = m.island.data.style || "corporativo", D = DISTRICT[styleName] || DISTRICT.corporativo;
    const r = rngFor(m.island.id + k0, S), rnd = r.raw;
    if (rnd() < D.vacancy) { usedSpots.add(k0); continue; }
    let t = pickWeighted(D.mix, rnd), x = m.x, z = m.z, w = m.w, d = m.d;
    if (t === "megaedificio") {
      const neighbors = [[1, 0], [0, 1], [1, 1]].map(([a, b]) => byKey.get((m.gx + a) + "," + (m.gz + b)));
      if (neighbors.every(o => o && o.island === m.island && !usedSpots.has(o.gx + "," + o.gz))) { neighbors.forEach(o => usedSpots.add(o.gx + "," + o.gz)); x += CELL / 2; z += CELL / 2; w = d = CELL + m.w; }
      else t = "monolito";
    }
    usedSpots.add(k0);
    let nearest = null, dc = Infinity; for (const s of meaningful) { if (s.island !== m.island.id) continue; const dd = Math.hypot(x - s.x, z - s.z); if (dd < dc) { dc = dd; nearest = s; } }
    const proximity = Math.exp(-Math.pow(dc / (m.island.radius * D.cluster), 2));
    let h = D.heights[0] + (D.heights[1] - D.heights[0]) * Math.pow(rnd(), D.curve) * (0.45 + 0.75 * proximity) * (1.1 - 0.4 * m.centerDist);
    if (t === "megaedificio") h = Math.max(h, 22);
    const ceiling = nearest ? 0.6 * nearest.h : D.heights[1]; h = Math.min(h, ceiling);
    const islandLight = lightOf(m.island.id), act = r(0.06, 0.32) * islandLight;
    const parts = ARCHETYPE[t](x, z, w, d, m.island.elev, Math.max(4, h), act, r);
    buildings.push(finish({ type: "ambiental", shape: t, node: null, island: m.island.id, x, z, base: m.island.elev, light: islandLight, parts, ambient: true }));
  }

  buildings.forEach((e, i) => { e.id = i; });
  return buildings;
}

function pickWeighted(mix, rnd) {
  const e = Object.entries(mix).filter(([, v]) => v > 0), S = e.reduce((a, [, v]) => a + v, 0);
  let x = rnd() * S; for (const [k, v] of e) { x -= v; if (x <= 0) return k; } return e[e.length - 1][0];
}

// Final measures: extent in plan and roof (for traffic, picking and validation)
export function finish(e) {
  let hw = 0, hd = 0, top = 0;
  for (const p of e.parts) {
    const c = Math.abs(Math.cos(p.ry)), s = Math.abs(Math.sin(p.ry));
    hw = Math.max(hw, Math.abs(p.c[0] - e.x) + (p.s[0] * c + p.s[2] * s) / 2);
    hd = Math.max(hd, Math.abs(p.c[2] - e.z) + (p.s[0] * s + p.s[2] * c) / 2);
    top = Math.max(top, p.c[1] + p.s[1] / 2);
  }
  e.hw = hw; e.hd = hd; e.top = top; e.h = top - e.base;
  const solids = e.parts.filter(p => p.g !== "pantalla" && p.s[0] > 2 && p.s[2] > 2);
  const roof = solids.reduce((m, p) => (p.c[1] + p.s[1] / 2 > m.c[1] + m.s[1] / 2 ? p : m), solids[0] || e.parts[0]);
  e.roof = { x: roof.c[0], y: roof.c[1] + roof.s[1] / 2, z: roof.c[2], w: roof.s[0], d: roof.s[2] };
  return e;
}

/* ---------- Signals of the buildings with meaning ---------- */
// crown: band of light on the top edge of the tallest part (the «selectable» mark)
export function crown(e, light) {
  const p = e.parts.filter(q => q.g === "box" && !q.rz && !q.rx && q.s[0] > 3 && q.s[2] > 3).sort((a, b) => (b.c[1] + b.s[1] / 2) - (a.c[1] + a.s[1] / 2))[0];
  if (!p) return;
  const y = p.c[1] + p.s[1] / 2 - 1.2;
  e.parts.push(P("pantalla", p.c[0], y - 0.22, y + 0.22, p.c[2], p.s[0] + 0.24, p.s[2] + 0.24, { ry: p.ry, light, m: C }));
}
// ESTADO.md screen on the south face (+z) of the widest body of the plinth (the giant screen of the shaft is kept for the name)
function statusSign(e, name, light) {
  const f = e.parts.filter(p => p.g === "box" && !p.ry && !p.rz && p.s[1] >= 8 && p.s[1] <= 30 && p.s[0] >= 20 && p.c[1] - p.s[1] / 2 >= e.base + 4).sort((a, b) => b.s[0] - a.s[0])[0];
  if (!f) return;
  const z = f.c[2] + f.s[2] / 2 + 0.4, w = Math.min(f.s[0] * 0.7, 20), hh = Math.min(f.s[1] * 0.78, w * 0.42), y = f.c[1];
  e.parts.push(P("pantalla", f.c[0], y - hh / 2, y + hh / 2, z, w, 0.3, { light, m: C, text: t("statusScreen", { name: name }), signType: "pantalla", normal: [0, 1] }));
}
// pictogram of light on the rooftop of a resource: identifies the type from above, without text
const PICTOGRAM = {
  concepto: [[0, 0, 1.2, 1.2, 0]], herramienta: [[0, 0, 5, 1, 0], [0, 0, 1, 5, 0]], investigacion: [[0, -2, 5, 0.8, 0], [0, 2, 5, 0.8, 0], [-2, 0, 0.8, 5, 0], [2, 0, 0.8, 5, 0]],
  apunte: [[0, -1.6, 5, 0.7, 0], [0, 0, 5, 0.7, 0], [0, 1.6, 3.4, 0.7, 0]], fuente: [[-1, 0, 5, 0.8, 0.6], [1, 0, 5, 0.8, -0.6]], practica: [[-1.8, 0, 0.8, 5, 0], [0, 2.1, 4.4, 0.8, 0]],
  evaluacion: [[0.6, 0, 5.4, 0.8, 0.8], [-1.6, 1, 1.4, 0.8, -0.8]], referencia: [[-1, 0, 0.8, 3, 0], [1, 0, 0.8, 3, 0]], ficha: [[0, 0, 4, 4, 0]], repositorio: [[0, -1, 5, 0.8, 0], [0, 1, 5, 0.8, 0]],
  nota: [[0, 0, 3, 0.8, 0]], documento: [[0, -1.2, 4, 0.7, 0], [0, 1.2, 4, 0.7, 0]], datos: [[-1.5, 0, 0.8, 0.8, 0], [0, 0, 0.8, 0.8, 0], [1.5, 0, 0.8, 0.8, 0]], plantilla: [[0, 0, 4, 0.7, 0], [0, 0, 0.7, 4, 0], [0, 0, 2.6, 2.6, 0.785]], archivado: [[0, 0, 4.4, 0.6, 0]], entrada: [[0, 0, 0.8, 4, 0], [0, 1.6, 2.4, 0.8, 0]], taller: [[0, 0, 3.6, 3.6, 0.785]]
};
function pictogram(e, resource, light) {
  const t = e.roof; if (!t) return;
  const k = Math.min(1, Math.min(t.w, t.d) / 6.4);
  for (const [dx, dz, w, d, ry] of PICTOGRAM[resource] || []) e.parts.push(P("pantalla", t.x + dx * k, t.y + 0.15, t.y + 0.45, t.z + dz * k, w * k, d * k, { ry, light, m: C }));
}
// vertical sign with the name of the tower: totem on the podium, on the outer side of the island (the avenue arrives from the inside)
function verticalSign(e, name, h, yTop, light) {
  const ux = Math.cos(h.ang), uz = Math.sin(h.ang), alongX = Math.abs(ux) > Math.abs(uz), sg = alongX ? Math.sign(ux) : Math.sign(uz);
  const x = h.x + (alongX ? sg * 14 : 0), z = h.z + (alongX ? 0 : sg * 14), height = 30;
  e.parts.push(P("box", x, yTop, yTop + height, z, 1.2, 1.2, { m: M }));
  e.parts.push(P("pantalla", x + (alongX ? sg * 0.75 : 0), yTop + 6, yTop + height - 1, z + (alongX ? 0 : sg * 0.75), alongX ? 0.3 : 3.6, alongX ? 3.6 : 0.3, { light, m: C, text: name, signType: "vertical", normal: alongX ? [sg, 0] : [0, sg] }));
}
// AGENTS.md: control mast with platform and dish, on a corner of the podium
function antenna(out, x, z, y0, h, light) {
  out.push(P("box", x, y0, y0 + h, z, 1.4, 1.4, { m: M }));
  for (let y = y0 + 8; y < y0 + h - 4; y += 9) out.push(P("box", x, y, y + 0.35, z, 3.2, 0.35, { m: C }), P("box", x, y + 4.5, y + 4.85, z, 0.35, 3.2, { m: C }));
  out.push(P("box", x, y0 + h * 0.62, y0 + h * 0.62 + 1.6, z, 6.5, 6.5, { m: M }));
  out.push(P("cyl", x, y0 + h * 0.62 + 1.6, y0 + h * 0.62 + 2.4, z, 5, 5, { m: C }));
  out.push(P("pantalla", x, y0 + h - 1, y0 + h + 0.4, z, 1.8, 1.8, { light, m: C }));
}

/* ---------- Main towers: megatowers in three bodies ----------
   Each function returns { parts, antenna: [dx, dz, baseHeight] } (where the AGENTS.md mast goes, if there is one).
   Common rules: 44 × 44 plinth (12 high) + brutalist upper plinth with deep bands, asymmetric shaft,
   structural crown, giant vertical screen with the name and edges of light along the corners of the shaft. */
const plinth = (out, x, z, y0, act, width = 36, height = 10) => {
  const yP = y0 + FOCUS_PODIUM_HEIGHT;
  out.push(P("box", x, y0, yP, z, FOCUS_PODIUM, FOCUS_PODIUM, { v: act * 0.5 }), P("box", x, yP, yP + 0.8, z, FOCUS_PODIUM + 1, FOCUS_PODIUM + 1, { m: M }));
  out.push(P("box", x, yP + 0.8, yP + 0.8 + height, z, width, width, { v: act * 0.6 }));
  for (let y = yP + 3.2; y < yP + height; y += 3.4) out.push(P("box", x, y, y + 0.7, z, width + 1.6, width + 1.6, { m: M }));
  return yP + 0.8 + height;
};
const lightEdges = (out, x, z, w, d, y0, y1, light) => [[-1, 1], [1, 1]].forEach(([a, b]) => out.push(P("pantalla", x + a * (w / 2 + 0.1), y0, y1, z + b * (d / 2 + 0.1), 0.35, 0.35, { light })));
const giantScreen = (out, x, y0, y1, z, name, light) => out.push(P("pantalla", x, y0, y1, z, 8, 0.4, { light, m: C, text: name, signType: "vertical", normal: [0, 1] }));
export const EMBLEM = {
  // Index emblem: glass shaft with alternating cantilevers and concrete skin, twin shaft linked by bridges, crown gantry and spire
  indice(x, z, y0, light, r, name) {
    const out = [], act = 0.6 * light + 0.1, yZ = plinth(out, x, z, y0, act), top = y0 + 200;
    out.push(P("box", x + 4, yZ, top, z + 2, 20, 20, { m: V, v: act }));
    out.push(P("box", x - 6.9, yZ + 20, y0 + 170, z + 2, 1.8, 16, { m: H, v: act * 0.5 }));                  // concrete skin on the west face
    [[0.3, 1], [0.46, -1], [0.62, 1], [0.78, -1]].forEach(([f, s], i) => out.push(P("box", x + 4 + s * 12, y0 + 240 * f, y0 + 240 * f + 13, z + 2 + (i % 2 ? -4 : 4), 12, 14, { v: act, m: i % 2 ? H : V })));
    out.push(P("box", x - 11, yZ, y0 + 150, z - 9, 12, 12, { m: V, v: act }), P("wedge", x - 11, y0 + 150, y0 + 160, z - 9, 12, 12, { ry: Math.PI / 2 }));
    [84, 120].forEach(y => out.push(P("box", x - 3.5, y0 + y, y0 + y + 3.2, z - 4, 9, 4.5, { m: M, v: act })));
    out.push(P("box", x + 4, top, top + 3, z + 2, 23, 23, { m: M, rz: 0.1 }));
    [[-1, -1], [1, 1]].forEach(([a, b]) => out.push(P("box", x + 4 + a * 10.6, top, top + 32, z + 2 + b * 10.6, 1.3, 1.3, { m: C })));
    out.push(P("box", x + 4, top + 30, top + 32, z + 2, 23, 1.3, { m: C, ry: Math.PI / 4 }));
    out.push(P("cyl", x + 4, top + 3, top + 58, z + 2, 1.6, 1.6, { m: C }));
    for (let y = yZ + 16; y < top - 6; y += 18) out.push(P("pantalla", x + 4, y, y + 0.3, z + 2, 20.3, 20.3, { light: light * 0.5, m: C }));
    lightEdges(out, x + 4, z + 2, 20, 20, yZ, top, light);
    giantScreen(out, x + 4, y0 + 66, y0 + 140, z + 2 + 10.6, name, light);
    return { parts: out, antenna: [14, -15, yZ - y0] };
  },
  // Twin corporate towers on podium, three bridges, wedge crowns
  gemelas(x, z, y0, light, r, name) {
    const out = [], act = 0.55 * light + 0.08, yZ = plinth(out, x, z, y0, act, 38, 8);
    [[-9, 204], [9, 184]].forEach(([dx, h], i) => {
      const zz = z + (i ? -3 : 3);
      out.push(P("box", x + dx, yZ, y0 + h, zz, 14, 16, { m: V, v: act }));
      out.push(P("wedge", x + dx, y0 + h, y0 + h + 12, zz, 14, 16, { ry: i ? Math.PI : 0, m: M }));
      for (let y = yZ + 14; y < y0 + h - 4; y += 20) out.push(P("box", x + dx, y, y + 0.7, zz, 15.4, 17.4, { m: M }));
      lightEdges(out, x + dx, zz, 14, 16, yZ, y0 + h, light);
    });
    [60, 104, 148].forEach(y => out.push(P("box", x, y0 + y, y0 + y + 3.6, z, 6, 6, { m: M, v: act })));
    giantScreen(out, x - 9, y0 + 56, y0 + 128, z + 3 + 8.4, name, light);
    return { parts: out, antenna: null };
  },
  // Support emblem: stepped monolithic archive with cylindrical core and disc; vertical name board
  "archivo-central"(x, z, y0, light, r, name) {
    const out = [], act = 0.5 * light + 0.08, yP = y0 + FOCUS_PODIUM_HEIGHT;
    out.push(P("box", x, y0, yP, z, FOCUS_PODIUM, FOCUS_PODIUM, { v: act * 0.5 }), P("box", x, yP, yP + 0.8, z, FOCUS_PODIUM + 1, FOCUS_PODIUM + 1, { m: M }));
    [[36, 12], [28, 12], [20, 12]].forEach(([w, h], i) => { const y = yP + 0.8 + i * h; out.push(P("box", x, y, y + h, z, w, w, { v: act }), P("box", x, y + h - 0.8, y + h, z, w + 1.2, w + 1.2, { m: M })); });
    out.push(P("cyl", x, yP + 36.8, y0 + 100, z, 11, 11, { m: V, v: act }), P("cyl", x, y0 + 100, y0 + 102.5, z, 24, 24, { m: M }), P("cyl", x, y0 + 102.5, y0 + 107, z, 8, 8, { m: C }));
    out.push(P("box", x, yP + 0.8, y0 + 92, z + 15, 9, 3, { m: H }));
    giantScreen(out, x, y0 + 40, y0 + 88, z + 16.7, name, light);
    return { parts: out, antenna: null };
  },
  // Workshop emblem: sawtooth factory hall, chimneys, control tower with giant screen
  fabrica(x, z, y0, light, r, name) {
    const out = [], act = 0.5 * light + 0.08, yP = y0 + FOCUS_PODIUM_HEIGHT;
    out.push(P("box", x, y0, yP, z, FOCUS_PODIUM, FOCUS_PODIUM, { v: act * 0.4 }), P("box", x, yP, yP + 0.8, z, FOCUS_PODIUM + 1, FOCUS_PODIUM + 1, { m: M }));
    out.push(P("box", x + 4, yP, yP + 16, z + 4, 30, 26, { m: M, v: act * 0.6 }));
    for (let k = -2; k <= 2; k++) out.push(P("wedge", x + 4 + k * 6, yP + 16, yP + 21, z + 4, 6, 26, { ry: Math.PI / 2, m: M }));
    [[-12, -12, 96], [-4, -15, 84]].forEach(([dx, dz, h]) => out.push(P("cyl", x + dx, yP, y0 + h, z + dz, 4.4, 4.4, { m: H }), P("cyl", x + dx, y0 + h - 5, y0 + h - 4, z + dz, 5.6, 5.6, { m: C })));
    out.push(P("box", x + 12, yP, y0 + 150, z - 12, 12, 12, { m: H, v: act }), P("box", x + 12, y0 + 150, y0 + 160, z - 12, 17, 17, { m: V, v: act }), P("box", x + 12, y0 + 160, y0 + 162, z - 12, 19, 19, { m: M, rz: -0.08 }));
    lightEdges(out, x + 12, z - 12, 12, 12, yP + 22, y0 + 150, light);
    giantScreen(out, x + 12, y0 + 70, y0 + 140, z - 12 + 6.6, name, light);
    return { parts: out, antenna: [-15, 15, FOCUS_PODIUM_HEIGHT] };
  },
  // Industrial focus emblem: twin towers with gantry crane
  megagrua(x, z, y0, light, r, name) {
    const o = EMBLEM.gemelas(x, z, y0, light, r, name);
    o.parts.push(P("box", x, y0 + 190, y0 + 193, z, 60, 4, { m: M }));
    return o;
  }
};

/* ---------- Child towers (on the podium) ---------- */
const CHILD_TOWER = {
  torre: (x, z, y0, h, act, r) => ARCHETYPE.torre(x, z, 18, 18, y0, h, act, r),
  aguja: (x, z, y0, h, act, r) => ARCHETYPE.aguja(x, z, 20, 20, y0, Math.max(h, 70), act, r),
  marco: (x, z, y0, h, act, r) => ARCHETYPE.marco(x, z, 20, 20, y0, h, act, r),
  campus: (x, z, y0, h, act, r) => [...ARCHETYPE.terrazas(x - 3, z, 18, 20, y0, h * 0.7, act, r), P("box", x + 7, y0, y0 + h, z + 6, 8, 8, { m: V, v: act })],
  industrial: (x, z, y0, h, act, r) => [...ARCHETYPE.chimenea(x, z, 22, 22, y0, h * 0.8, act, r)],
  // workshop components
  fabrica: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 14, z, 24, 22, { m: M, v: act }), ...[-8, 0, 8].map(dx => P("wedge", x + dx, y0 + 14, y0 + 18, z, 8, 22, { ry: Math.PI / 2, m: M })), P("cyl", x + 8, y0, y0 + 44, z - 8, 3.6, 3.6, { m: H })],
  hangar: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 12, z, 26, 24, { m: M, v: act * 0.6 }), P("wedge", x, y0 + 12, y0 + 18, z, 26, 12, { m: M }), P("box", x, y0 + 12, y0 + 18.1, z + 6, 26, 12, { m: M }), P("box", x, y0 + 18.1, y0 + 18.7, z + 6, 26.4, 12.4, { m: C })],
  antena: (x, z, y0, h, act, r) => { const o = []; antenna(o, x, z, y0, 70, 1); o.push(P("box", x + 6, y0, y0 + 18, z + 6, 10, 10, { m: V, v: act })); return o; },
  control: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 46, z, 9, 9, { m: H, v: act }), P("box", x, y0 + 46, y0 + 52, z, 16, 16, { m: V, v: act }), P("box", x, y0 + 52, y0 + 53, z, 18, 18, { m: M })],
  registro: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 64, z, 10, 16, { m: H, v: act }), ...[12, 26, 40, 54].map(y => P("box", x, y0 + y, y0 + y + 1, z, 12, 18, { m: M }))],
  deposito: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 9, z, 24, 20, { m: H, v: act * 0.3 }), P("box", x, y0 + 9, y0 + 9.6, z, 25, 21, { m: M })]
};

/* ---------- Resources: one silhouette per type ---------- */
const RESOURCE = {
  aguja: (x, z, w, d, y0, h, act, r) => ARCHETYPE.aguja(x, z, w, d, y0, h + 18, act, r),
  estructura: (x, z, w, d, y0, h, act, r) => ARCHETYPE.marco(x, z, w, d, y0, h, act, r),
  observatorio: (x, z, w, d, y0, h, act, r) => [P("box", x, y0, y0 + h, z, w * 0.62, d * 0.62, { m: H, v: act }), P("cyl", x, y0 + h, y0 + h + 2, z, w * 0.95, w * 0.95, { m: M }), P("cyl", x, y0 + h + 2, y0 + h + 6, z, w * 0.7, w * 0.7, { m: V, v: act }), P("cyl", x, y0 + h + 6, y0 + h + 6.6, z, w * 0.3, w * 0.3, { m: C })],
  terrazas: (x, z, w, d, y0, h, act, r) => ARCHETYPE.terrazas(x, z, w, d, y0, h, act, r),
  silos: (x, z, w, d, y0, h, act, r) => [[-0.24, -0.24], [0.24, -0.24], [0, 0.24]].flatMap(([a, b]) => [P("cyl", x + a * w, y0, y0 + h, z + b * d, w * 0.42, w * 0.42, { m: M }), P("cyl", x + a * w, y0 + h, y0 + h + 1.2, z + b * d, w * 0.24, w * 0.24, { m: C })]),
  taller: (x, z, w, d, y0, h, act, r) => [...ARCHETYPE.galpon(x, z + d * 0.12, w, d * 0.7, y0, 12, act, r), P("box", x - w * 0.25, y0, y0 + h * 0.8, z - d * 0.3, w * 0.4, d * 0.3, { v: act })],
  monolito: (x, z, w, d, y0, h, act, r) => ARCHETYPE.monolito(x, z, w, d, y0, h, act, r),
  archivo: (x, z, w, d, y0, h, act, r) => [P("box", x, y0, y0 + h * 0.6, z, w * 0.96, d * 0.96, { v: act }), P("box", x, y0 + h * 0.6, y0 + h, z, w * 0.7, d * 0.7, { v: act }), P("box", x, y0 + h, y0 + h + 0.5, z, w * 0.74, d * 0.74, { m: M })],
  grua: (x, z, w, d, y0, h, act, r) => [P("box", x, y0, y0 + 8, z, w * 0.9, d * 0.9, { m: M, v: act }), P("box", x - w * 0.3, y0 + 8, y0 + h, z - d * 0.3, 1.6, 1.6, { m: C }), P("box", x, y0 + h - 2, y0 + h, z - d * 0.3, w * 0.95, 1.4, { m: C })],
  nave: (x, z, w, d, y0, h, act, r) => ARCHETYPE.galpon(x, z, w, d, y0, Math.min(h, 20), act, r)
};

/* ---------- Archetypes (from V2) ---------- */
export const ARCHETYPE = {
  torre(x, z, w, d, y0, h, act, r) {
    const ph = Math.max(6, h * r(0.1, 0.16)), sx = r() < 0.5 ? -1 : 1, out = [];
    const sw = w * r(0.56, 0.68), sd = d * r(0.56, 0.7), ox = x + sx * w * 0.12, y1 = y0 + h * 0.72, y2 = y0 + h * 0.9;
    out.push(P("box", x, y0, y0 + ph, z, w, d, { v: act }), P("box", x, y0 + ph, y0 + ph + 0.6, z, w * 1.02, d * 1.02, { m: M }));
    out.push(P("box", ox, y0 + ph, y1, z, sw, sd, { m: V, v: act }));
    out.push(P("box", x - sx * w * 0.08, y1, y2, z + d * 0.06, w * r(0.4, 0.5), d * r(0.42, 0.56), { m: V, v: act }));
    out.push(P("box", x - sx * w * 0.06, y2, y0 + h, z + d * 0.04, w * 0.56, d * 0.54, { m: M, rz: sx * 0.2 }));
    out.push(P("box", ox + sx * (sw / 2 + 0.2), y0 + ph, y0 + h * 1.04, z, 0.6, sd * 0.42, { m: C }));
    for (let k = 1; k <= 3; k++) { const y = y0 + ph + (y1 - y0 - ph) * k / 4; out.push(P("box", ox, y, y + 0.5, z, sw * 1.1, sd * 1.1, { m: M })); }
    return out;
  },
  monolito(x, z, w, d, y0, h, act, r) {
    const sx = r() < 0.5 ? -1 : 1, out = [];
    out.push(P("box", x, y0, y0 + h * 0.8, z, w * 0.92, d * 0.82, { v: act }));
    out.push(P("wedge", x, y0 + h * 0.8, y0 + h, z, w * 0.92, d * 0.82, { ry: r() < 0.5 ? 0 : Math.PI }));
    out.push(P("box", x + sx * w * 0.24, y0 + h * 0.38, y0 + h * 0.5, z, w * 0.44, d * 0.5, { m: M, v: act }));
    [0.3, 0.6].forEach(f => out.push(P("box", x, y0 + h * f, y0 + h * f + 0.7, z, w * 0.96, d * 0.86, { m: M })));
    return out;
  },
  terrazas(x, z, w, d, y0, h, act, r) {
    const f = [1, 0.8, 0.62, 0.46], hs = [0.3, 0.56, 0.8, 1], out = []; let y = y0;
    f.forEach((k, i) => {
      const y1 = y0 + h * hs[i], ox = x + (i % 2 ? 1 : -1) * w * 0.05 * i;
      out.push(P("box", ox, y, y1, z, w * k * 0.94, d * k * 0.94, { v: act }));
      out.push(P("box", ox, y1, y1 + 0.5, z, w * k * 0.98, d * k * 0.98, { m: M }));
      y = y1 + 0.5;
    });
    return out;
  },
  aguja(x, z, w, d, y0, h, act, r) {
    const n = 8, a0 = r(0, 1.2), da = r(0.08, 0.12) * (r() < 0.5 ? -1 : 1), b = Math.min(w, d) * 0.84, out = [];
    for (let i = 0; i < n; i++) { const sc = 1 - i * 0.05, y1 = y0 + h * (i + 1) / n; out.push(P("box", x, y0 + h * i / n, y1, z, b * sc, b * 0.62 * sc, { ry: a0 + da * i, m: V, v: act })); }
    out.push(P("cyl", x, y0 + h, y0 + h * 1.1, z, 0.45, 0.45, { m: C }));
    return out;
  },
  marco(x, z, w, d, y0, h, act, r) {
    const out = [P("box", x, y0, y0 + h, z, w * 0.62, d * 0.62, { m: V, v: act })];
    [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([a, b]) => out.push(P("box", x + a * w * 0.42, y0, y0 + h * 1.05, z + b * d * 0.42, 0.7, 0.7, { m: M })));
    for (let y = y0 + 10; y < y0 + h; y += 12) {
      out.push(P("box", x, y, y + 0.6, z - d * 0.42, w * 0.9, 0.45, { m: M }), P("box", x, y, y + 0.6, z + d * 0.42, w * 0.9, 0.45, { m: M }));
      out.push(P("box", x - w * 0.42, y, y + 0.6, z, 0.45, d * 0.9, { m: M }), P("box", x + w * 0.42, y, y + 0.6, z, 0.45, d * 0.9, { m: M }));
    }
    out.push(P("box", x, y0 + h, y0 + h + 1.4, z, w * 0.9, d * 0.9, { m: M }));
    return out;
  },
  megaedificio(x, z, w, d, y0, h, act, r) {
    const t = w * 0.28, out = [];
    out.push(P("box", x, y0, y0 + h, z - d / 2 + t / 2, w, t, { v: act }));
    out.push(P("box", x, y0, y0 + h * 0.76, z + d / 2 - t / 2, w, t, { v: act }));
    out.push(P("box", x - w / 2 + t / 2, y0, y0 + h * 0.88, z, t, d - 2 * t, { v: act }));
    out.push(P("box", x + w / 2 - t / 2, y0, y0 + h * 0.68, z, t, d - 2 * t, { v: act }));
    [0.38, 0.58].forEach(f => out.push(P("box", x, y0 + h * f, y0 + h * f + 2.2, z, w - 2 * t, 3, { m: M })));
    return out;
  },
  bajo(x, z, w, d, y0, h, act, r) {
    const out = [P("box", x, y0, y0 + h, z, w * 0.9, d * 0.9, { v: act * 0.6 })];
    if (h > 5 && r() < 0.6) out.push(P("box", x + r(-1.5, 1.5), y0 + h, y0 + h + r(0.8, 2), z + r(-1.5, 1.5), r(1.4, 2.6), r(1.4, 2.6), { m: M }));
    return out;
  },
  tanque(x, z, w, d, y0, h, act, r) {
    const rr = Math.min(w, d) * 0.46, hh = Math.min(h, 12);
    return [P("cyl", x, y0, y0 + hh, z, rr * 2, rr * 2, { m: M }), P("cyl", x, y0 + hh, y0 + hh + 1.4, z, rr * 1.1, rr * 1.1, { m: M })];
  },
  chimenea(x, z, w, d, y0, h, act, r) {
    return [P("box", x - w * 0.15, y0, y0 + Math.min(12, h * 0.3), z + d * 0.08, w * 0.62, d * 0.78, { v: act * 0.4 }),
      P("cyl", x + w * 0.3, y0, y0 + h, z - d * 0.26, 2.6, 2.6, { m: H }), P("cyl", x + w * 0.3, y0 + h * 0.82, y0 + h * 0.86, z - d * 0.26, 3.4, 3.4, { m: M })];
  },
  galpon(x, z, w, d, y0, h, act, r) {
    return [P("box", x, y0, y0 + h * 0.62, z, w * 0.94, d * 0.9, { m: M, v: act * 0.3 }), P("wedge", x, y0 + h * 0.62, y0 + h, z, w * 0.94, d * 0.9, { m: M, ry: r() < 0.5 ? Math.PI / 2 : -Math.PI / 2 })];
  }
};
