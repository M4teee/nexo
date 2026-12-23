/* Urban layout V3: from the logical model to islands, plazas, road network and blocks. Plain JavaScript, no three.js.
   Rule: each road represents a relation of the model. Kinds of road (values of `kind`):
     anillo     → ring: the index of the focus island (its index note lists all its children)
     avenida    → avenue, containment: from the ring of the focus island to the tower of each child
     troncal    → trunk: documented relation between two focus islands (mega viaduct with a bridge over the water)
     secundaria → secondary: relation with a support island (tube connection)
     servicio   → service: automatic services (ingestion, templates)
   Order: islands → plazas and towers → roads → crossings → reserves → resources → blocks → streets. */
import { mulberry32, inPoly, catmull, smooth, segIntersect, closestOnSeg, lerp } from "./util.js";
import { t, childTypeLabel } from "./i18n.js";

export const CELL = 12, STREET = 3;
export const RING_LEVEL = 26;                                    // ring deck above the plinth of its island
export const ROAD_WIDTH = { anillo: 10, avenida: 7, troncal: 11, secundaria: 7.5, servicio: 6 };
export const FOCUS_PODIUM_HEIGHT = 12;
export const RING_R = 40, CHILD_PLAZA_R = 24, CHILD_PODIUM = 30, FOCUS_PODIUM = 44;
export const MAX_SLOPE = 0.12;
const PRIORITY = { troncal: 5, anillo: 4, secundaria: 3, servicio: 2.5, avenida: 2 };
const ROAD_MARGIN = 3, SEPARATION = 8.5, JUNCTION_RANGE = 16;

/* Nexo's memory (persistent, outside the notes): { islas: {id: {centro, radio}}, nucleos: {id: angle}, lotes: {path: "gx,gz"} }.
   It is saved in the plugin's data.json, so these keys stay in Spanish: islands (center, radius), towers and lots.
   With memory, what already existed keeps its place; what is new takes a free one. Without memory the result is just
   as deterministic: the memory only adds stability, it is never a source of truth. */
export const emptyMemory = () => ({ version: 1, islas: {}, nucleos: {}, lotes: {} });

export function generateLayout(model, memory = emptyMemory()) {
  const org = model.org, rnd = mulberry32(org.seed);
  const deg = (d) => d * Math.PI / 180;
  memory.islas = memory.islas || {}; memory.nucleos = memory.nucleos || {}; memory.lotes = memory.lotes || {};
  const LAYOUT = org.layout || {};

  /* 1. Islands: the radius comes from what they have to hold (documents and towers), with slack to grow without moving */
  const islands = [];
  const mainIsland = model.islands.find(I => LAYOUT[I.id]?.centro) || model.islands[0];
  const neededRadius = (I) => {
    const n = model.get(I.id), nh = n.children.filter(h => model.get(h).type === "nucleo").length;
    const docs = model.descendants(I.id).filter(k => model.get(k).type === "documento").length;
    const min = I.kind === "foco" ? 150 : I.kind === "taller" ? 140 : 95;
    // area: central plaza + tower plazas + 2.4 blocks per document (streets and fill) + reserve
    const area = Math.PI * (RING_R + 20) ** 2 + nh * Math.PI * (CHILD_PLAZA_R + 8) ** 2 + (docs * 2.4 + 40) * CELL * CELL;
    return Math.max(min, Math.ceil(Math.sqrt(area / (Math.PI * 0.5)) / 10) * 10);
  };
  const R0 = memory.islas[mainIsland.id]?.radio || Math.ceil(neededRadius(mainIsland) * 1.15 / 10) * 10;
  for (const I of model.islands) {
    const d = { rumbo: hashText(I.id) % 360, gap: 150, elev: 2, rug: 0.12, ...LAYOUT[I.id] }, R = neededRadius(I);
    const saved = memory.islas[I.id], mem = saved?.centro?.every(Number.isFinite) ? saved : null;
    let center = [0, 0], radius = R, fixed = false;
    if (mem) { center = mem.centro; radius = mem.radio >= R ? mem.radio : Math.ceil(R * 1.2 / 10) * 10; fixed = true; }
    else {
      radius = Math.ceil(R * 1.15 / 10) * 10;   // slack: the island grows only when it runs out of room
      if (I !== mainIsland) { const L = R0 + radius + d.gap; center = [Math.cos(deg(d.rumbo)) * L, Math.sin(deg(d.rumbo)) * L]; }
    }
    const island = makeIsland({ id: I.id, name: I.name, center, radius, elevation: d.elev ?? 2, roughness: d.rug ?? 0.12, data: I, shapeSeed: (hashText(I.id) ^ org.seed) >>> 0 }, null);
    island.fixed = fixed && mem.radio === radius; islands.push(island);
  }
  // minimum separation between coasts: the new island or the one that grew moves; fixed ones do not move relative to each other
  for (let it = 0; it < 30; it++) for (const A of islands) for (const B of islands) {
    if (A === B || A.data === mainIsland || A.fixed) continue;
    const dx = A.center[0] - B.center[0], dz = A.center[1] - B.center[1], L = Math.hypot(dx, dz) || 1, min = (A.radius + B.radius) * 1.12 + 80;
    if (L < min) { const f = (min - L) / L; A.center = [A.center[0] + dx * f, A.center[1] + dz * f]; Object.assign(A, makeIsland({ ...A.src, center: A.center }, mulberry32(A.seed))); }
  }
  // centers in whole units: the remembered island is identical to the computed one (no rounding differences on its edges)
  islands.forEach((I, k) => { const c = I.center.map(Math.round); if (c[0] !== I.center[0] || c[1] !== I.center[1]) islands[k] = Object.assign(makeIsland({ ...I.src, center: c }, mulberry32(I.seed)), { fixed: I.fixed }); });
  for (const I of islands) memory.islas[I.id] = { centro: I.center.slice(), radio: I.radius };
  const island = Object.fromEntries(islands.map(i => [i.id, i]));
  const groundAt = (x, z) => { for (const i of islands) if (inPoly(x, z, i.coast)) return i.elev; return 0; };

  const roads = [];
  const addRoad = (o) => { roads.push(o); return o; };

  /* 2. Relations between islands that are present. Route in plan: straight, or with a detour over the water if it would cross another island */
  const rels = org.relations.filter(r => island[r.from] && island[r.to]);
  const routePlan = new Map();
  for (const r of rels) {
    const A = island[r.from], B = island[r.to], pts = [A.center, B.center];
    for (let it = 0; it < 3; it++) {
      let worst = null;
      for (const C of islands) {
        if (C === A || C === B) continue;
        for (let k = 0; k < pts.length - 1; k++) {
          const [qx, qz] = closestOnSeg(C.center[0], C.center[1], pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]), dd = Math.hypot(qx - C.center[0], qz - C.center[1]);
          if (dd < C.radius * 1.15 + 30 && (!worst || dd < worst.dd)) worst = { C, k, qx, qz, dd };
        }
      }
      if (!worst) break;
      const { C, k, qx, qz } = worst, vx = qx - C.center[0], vz = qz - C.center[1], L = Math.hypot(vx, vz) || 1, sx = L > 1 ? vx / L : -(pts[k + 1][1] - pts[k][1]), sz = L > 1 ? vz / L : pts[k + 1][0] - pts[k][0];
      const S = Math.hypot(sx, sz) || 1, dist = C.radius * 1.3 + 50;
      pts.splice(k + 1, 0, [C.center[0] + sx / S * dist, C.center[1] + sz / S * dist]);
    }
    routePlan.set(r.id, pts);
  }
  const bearings = new Map(islands.map(I => [I.id, []]));
  for (const r of rels) { const p = routePlan.get(r.id), n = p.length; bearings.get(r.from).push(Math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])); bearings.get(r.to).push(Math.atan2(p[n - 2][1] - p[n - 1][1], p[n - 2][0] - p[n - 1][0])); }

  /* 3. Per island: index ring and avenues to each tower. Tower angles are remembered; a new one takes the
        largest angular gap, away from the roads between islands */
  const plazas = [], hubs = [];
  for (const I of islands) {
    const y = I.elev + RING_LEVEL, n = model.get(I.id);
    const children = n.children.filter(h => model.get(h).type === "nucleo");
    I.looseGroups = n.children.filter(h => model.get(h).type === "recurso");
    I.hasRing = children.length > 0;
    I.plaza = { x: I.center[0], z: I.center[1], r: I.hasRing ? RING_R + ROAD_WIDTH.anillo / 2 + 6 : FOCUS_PODIUM * 0.71 + 6 };
    plazas.push(I.plaza);
    if (children.length) {
      const circ = Array.from({ length: 36 }, (_, i) => { const a = i / 36 * Math.PI * 2; return [I.center[0] + Math.cos(a) * RING_R, y, I.center[1] + Math.sin(a) * RING_R]; });
      addRoad({ id: `anillo:${I.id}`, kind: "anillo", node: I.id, start: I.id, end: I.id, closed: true, path: catmull(circ, 3, true), island: I.id,
        name: t("ringName", { name: I.name }), detail: t("ringDetail", { name: I.name, n: children.length, kind: childTypeLabel(n.data.childType, children.length) }) });
    }
    const angles = assignAngles(children, memory.nucleos, bearings.get(I.id));
    const rHub = I.radius * 0.58;
    children.forEach((hid, k) => {
      const a = angles[k], ux = Math.cos(a), uz = Math.sin(a);
      const hub = { id: hid, island: I, x: I.center[0] + ux * rHub, z: I.center[1] + uz * rHub, ang: a };
      const span = rHub - CHILD_PODIUM / 2 - 1 - RING_R;
      hub.height = Math.max(14, RING_LEVEL - span * 0.045); // podium height = where the avenue arrives
      hubs.push(hub); plazas.push({ x: hub.x, z: hub.z, r: CHILD_PLAZA_R });
      const p0 = [I.center[0] + ux * RING_R, y, I.center[1] + uz * RING_R];
      const p1 = [hub.x - ux * (CHILD_PODIUM / 2 + 0.6), I.elev + hub.height + 0.1, hub.z - uz * (CHILD_PODIUM / 2 + 0.6)];
      const px = -uz, pz = ux, curve = (k % 2 ? 1 : -1) * Math.min(9, span * 0.09);
      const ctrl = [p0, [lerp(p0[0], p1[0], 0.33) + px * curve, y, lerp(p0[2], p1[2], 0.33) + pz * curve], [lerp(p0[0], p1[0], 0.7) + px * curve * 0.5, p1[1], lerp(p0[2], p1[2], 0.7) + pz * curve * 0.5], p1];
      addRoad({ id: `avenida:${hid}`, kind: "avenida", node: hid, start: I.id, end: hid, path: gradePath(catmull(ctrl, 2.5), y, p1[1], 0.12, 0.88), island: I.id, terminal: hid,
        label: model.get(hid).name, name: t("avenueName", { name: model.get(hid).name }), detail: t("avenueDetail", { name: model.get(hid).name, island: I.name }) });
    });
  }

  /* 4. Roads between islands: trunk (focus), secondary (support) and service; arc over the water */
  // the road leaves the ring through the gap between towers closest to its bearing, crosses the island along a corridor (no
  // buildings below) and turns towards its destination only at the coast
  // each road uses a different gap (two roads in the same corridor would cross in parallel); on islands without towers,
  // the exits are at least 35° apart
  const usedExits = new Map();
  const exitAngle = (I, desired) => {
    const angs = hubs.filter(h => h.island === I).map(h => h.ang), taken = usedExits.get(I.id) || []; usedExits.set(I.id, taken);
    let cands;
    if (angs.length) {
      const a = angs.map(x => ((x % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)).sort((p, q) => p - q); cands = [];
      for (let i = 0; i < a.length; i++) { const b2 = i + 1 < a.length ? a[i + 1] : a[0] + 2 * Math.PI; cands.push(a[i] + (b2 - a[i]) / 2); }
    } else cands = Array.from({ length: 12 }, (_, i) => desired + (i % 2 ? 1 : -1) * Math.ceil(i / 2) * 0.62);
    cands.sort((p, q) => angDist(p, desired) - angDist(q, desired));
    const chosen = cands.find(c => taken.every(o => angDist(o, c) > 0.6)) ?? cands[0];
    taken.push(chosen); return chosen;
  };
  for (const r of rels) {
    const A = island[r.from], B = island[r.to], pts = routePlan.get(r.id), n0 = pts.length;
    const aA = exitAngle(A, Math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])), aB = exitAngle(B, Math.atan2(pts[n0 - 2][1] - pts[n0 - 1][1], pts[n0 - 2][0] - pts[n0 - 1][0]));
    const dirA = [Math.cos(aA), Math.sin(aA)], dirB = [Math.cos(aB), Math.sin(aB)];
    const radA = A.hasRing ? RING_R : FOCUS_PODIUM / 2 + 0.6, radB = B.hasRing ? RING_R : FOCUS_PODIUM / 2 + 0.6;
    const yA = A.elev + (A.hasRing ? RING_LEVEL : FOCUS_PODIUM_HEIGHT + 0.1), yB = B.elev + (B.hasRing ? RING_LEVEL : FOCUS_PODIUM_HEIGHT + 0.1);
    const P = (I, d, k) => [I.center[0] + d[0] * k, 0, I.center[1] + d[1] * k];
    const ctrl = [P(A, dirA, radA), P(A, dirA, (radA + A.radius) / 2), P(A, dirA, A.radius * 1.12), ...pts.slice(1, -1).map(p => [p[0], 0, p[1]]), P(B, dirB, B.radius * 1.12), P(B, dirB, (radB + B.radius) / 2), P(B, dirB, radB)];
    const planPath = catmull(ctrl, 3);
    const s = [0]; for (let i = 1; i < planPath.length; i++) s.push(s[i - 1] + Math.hypot(planPath[i][0] - planPath[i - 1][0], planPath[i][2] - planPath[i - 1][2]));
    const D = s[s.length - 1], arc = Math.max(0, Math.min(r.level === "troncal" ? 14 : 8, (0.09 * D - 1.6 * Math.abs(yB - yA)) / Math.PI));
    const path = planPath.map((p, i) => { const t = s[i] / D; return [p[0], lerp(yA, yB, smooth(t)) + arc * Math.pow(Math.sin(Math.PI * t), 2), p[2]]; });
    addRoad({ id: `rel:${r.id}`, kind: r.level, node: `rel:${r.id}`, start: A.id, end: B.id, path, name: r.name, detail: `${r.field} · ${r.detail}` });
  }

  resolveCrossings(roads);
  // slope limiter for the roads between islands: it only raises the deck (never reduces the separation of a crossing)
  for (const e of roads) {
    if (e.closed || e.kind === "avenida") continue;
    const P = e.path, k = MAX_SLOPE * 0.88, ds = (i, j) => Math.hypot(P[i][0] - P[j][0], P[i][2] - P[j][2]);
    for (let it = 0; it < 3; it++) {
      for (let i = 2; i < P.length - 1; i++) P[i][1] = Math.max(P[i][1], P[i - 1][1] - k * ds(i, i - 1));
      for (let i = P.length - 3; i > 0; i--) P[i][1] = Math.max(P[i][1], P[i + 1][1] - k * ds(i, i + 1));
    }
  }

  /* 5. Reserves: plazas, corridors below the roads (no buildings: only street) */
  const HC = 16, hash = new Map();
  for (const e of roads) {
    const M = ROAD_WIDTH[e.kind] / 2 + 7, P = e.path, n = P.length - (e.closed ? 0 : 1);
    for (let i = 0; i < n; i++) { const p = P[i], q = P[(i + 1) % P.length];
      for (let gx = Math.floor((Math.min(p[0], q[0]) - M) / HC); gx <= Math.floor((Math.max(p[0], q[0]) + M) / HC); gx++) for (let gz = Math.floor((Math.min(p[2], q[2]) - M) / HC); gz <= Math.floor((Math.max(p[2], q[2]) + M) / HC); gz++) { const k = gx + "," + gz; if (!hash.has(k)) hash.set(k, []); hash.get(k).push([e, p, q]); } }
  }
  const underRoad = (x, z, margin = ROAD_MARGIN) => (hash.get(Math.floor(x / HC) + "," + Math.floor(z / HC)) || []).some(([e, p, q]) => { const [qx, qz] = closestOnSeg(x, z, p[0], p[2], q[0], q[2]); return Math.hypot(qx - x, qz - z) < ROAD_WIDTH[e.kind] / 2 + margin; });
  const inPlaza = (x, z) => plazas.some(p => Math.hypot(x - p.x, z - p.z) < p.r);
  const limit = (x, z) => (inPlaza(x, z) || underRoad(x, z)) ? 0 : Infinity;
  const reserved = (x, z) => limit(x, z) === 0;

  /* 6. Blocks: a single grid per island; free = they touch no plaza or corridor */
  const blocks = [];
  for (const I of islands) {
    const interior = I.shape(0.9, 64), w = CELL - STREET;
    const xs = interior.map(p => p[0]), zs = interior.map(p => p[1]);
    for (let gx = Math.floor(Math.min(...xs) / CELL); gx * CELL < Math.max(...xs); gx++) for (let gz = Math.floor(Math.min(...zs) / CELL); gz * CELL < Math.max(...zs); gz++) {
      const x0 = gx * CELL + STREET / 2, z0 = gz * CELL + STREET / 2, cx = x0 + w / 2, cz = z0 + w / 2;
      if (![[x0, z0], [x0 + w, z0], [x0, z0 + w], [x0 + w, z0 + w]].every(([a, c]) => inPoly(a, c, interior))) continue;
      let free = true;
      for (const fa of [0, 0.5, 1]) for (const fc of [0, 0.5, 1]) if (reserved(x0 - 0.6 + fa * (w + 1.2), z0 - 0.6 + fc * (w + 1.2))) free = false;
      if (!free) continue;
      blocks.push({ gx, gz, x: cx, z: cz, w, d: w, island: I, used: false, centerDist: Math.hypot(cx - I.center[0], cz - I.center[1]) / I.radius });
    }
  }

  /* 7. Documents: one block per document, grouped by type around their tower (or the center of the island).
        Remembered places are respected first; then each new document takes the free block closest to the
        anchor of its group. Adding or removing a document does not move the others. */
  const lots = [], byKey = new Map(blocks.map(m => [m.gx + "," + m.gz, m]));
  const pending = [];
  const anchors = [];
  const anchorGroup = (gid, ax, az, cx, cz, dmin) => { for (const did of model.get(gid).children) pending.push({ did, gid, ax, az, cx, cz, dmin }); anchors.push({ gid, ax, az }); };
  for (const h of hubs) {
    const gr = model.get(h.id).children, n = gr.length, step = Math.min(0.75, 2.6 / Math.max(1, n));
    gr.forEach((gid, k) => {
      const a = h.ang + (k - (n - 1) / 2) * step, docs = model.get(gid).children.length, r = CHILD_PLAZA_R + 12 + 5 * Math.sqrt(docs);
      anchorGroup(gid, h.x + Math.cos(a) * r, h.z + Math.sin(a) * r, h.x, h.z, CHILD_PLAZA_R + 2);
    });
  }
  for (const I of islands) {
    const n = I.looseGroups.length; if (!n) continue;
    const takenAngles = hubs.filter(h => h.island === I).map(h => h.ang);
    I.looseGroups.forEach((gid, k) => {
      const a = takenAngles.length ? largestGap(takenAngles.concat(anchors.filter(x => model.get(x.gid).island === I.id).map(x => Math.atan2(x.az - I.center[1], x.ax - I.center[0])))) : (k / n) * Math.PI * 2 + 0.4;
      const docs = model.get(gid).children.length, r = I.plaza.r + 14 + 5 * Math.sqrt(docs);
      anchorGroup(gid, I.center[0] + Math.cos(a) * r, I.center[1] + Math.sin(a) * r, I.center[0], I.center[1], I.plaza.r + 2);
    });
  }
  const takeRemembered = (q) => {
    const m0 = memory.lotes[q.did] && byKey.get(memory.lotes[q.did]);
    if (m0 && !m0.used && m0.island.id === model.get(q.did).island) { m0.used = true; return m0; }
    return null;
  };
  const unplaced = [];
  for (const q of pending) { const m = takeRemembered(q); if (m) lots.push({ node: q.did, m }); else unplaced.push(q); }
  for (const q of unplaced) {
    const I = island[model.get(q.did).island]; let winner = null, md = Infinity;
    for (const m of blocks) { if (m.island !== I || m.used) continue; const dc = Math.hypot(m.x - q.cx, m.z - q.cz); if (dc < q.dmin) continue; const d = Math.hypot(m.x - q.ax, m.z - q.az); if (d < md) { md = d; winner = m; } }
    if (!winner) continue;
    winner.used = true; lots.push({ node: q.did, m: winner }); memory.lotes[q.did] = winner.gx + "," + winner.gz;
  }
  // the memory forgets the documents that no longer exist
  for (const k of Object.keys(memory.lotes)) if (!model.get(k)) delete memory.lotes[k];
  const withoutBlock = pending.filter(q => !lots.some(l => l.node === q.did)).map(q => q.did);

  /* 8. Streets at ground level: grid clipped by the coast road and the plazas */
  const streets = [];
  for (const I of islands) {
    const coastRoad = I.shape(0.93, 64); I.coastRoad = coastRoad;
    const holes = plazas.filter(p => inPoly(p.x, p.z, I.coast)).map(p => [p.x - p.r * 0.72, p.x + p.r * 0.72, p.z - p.r * 0.72, p.z + p.r * 0.72]);
    const xs = coastRoad.map(p => p[0]), zs = coastRoad.map(p => p[1]);
    for (let k = Math.ceil(Math.min(...xs) / CELL); k * CELL <= Math.max(...xs); k++) spans(coastRoad, true, k * CELL).forEach(iv => cutSpans(iv, holes.filter(r => k * CELL > r[0] && k * CELL < r[1]).map(r => [r[2], r[3]])).forEach(([a, b]) => streets.push([[k * CELL, I.elev, a], [k * CELL, I.elev, b]])));
    for (let k = Math.ceil(Math.min(...zs) / CELL); k * CELL <= Math.max(...zs); k++) spans(coastRoad, false, k * CELL).forEach(iv => cutSpans(iv, holes.filter(r => k * CELL > r[2] && k * CELL < r[3]).map(r => [r[0], r[1]])).forEach(([a, b]) => streets.push([[a, I.elev, k * CELL], [b, I.elev, k * CELL]])));
  }

  const supports = buildSupports(roads, groundAt, islands, hubs);
  const bounds = islands.reduce((c, I) => [Math.min(c[0], I.center[0] - I.radius * 1.2), Math.min(c[1], I.center[1] - I.radius * 1.2), Math.max(c[2], I.center[0] + I.radius * 1.2), Math.max(c[3], I.center[1] + I.radius * 1.2)], [Infinity, Infinity, -Infinity, -Infinity]);
  return { islands, island, hubs, plazas, roads, blocks, lots, withoutBlock, streets, groundAt, limit, reserved, underRoad, bounds, memory, ...supports };
}


/* ---------- Road supports (pure logic: the render draws them and the validation checks them) ----------
   pillars  · on land: single shaft every ~16 units with a capital; over the water: double pier every ~44 (trunk) or ~30
   frames   · trunk roads over the water: hexagonal ring that embraces the deck (megastructure, no pylons or cables)
   ribs     · secondary and service roads: arches every 6 units that form an open tube over the deck */
export const BEAM = 2.4;
function buildSupports(roads, groundAt, islands, hubs) {
  const pillars = [], frames = [], ribs = [], signs = [];
  const PILLAR_SHAPE = { anillo: "cil", avenida: "t", troncal: "cuchilla", secundaria: "t", servicio: "t" };
  const onIsland = (x, z) => islands.some(I => inPoly(x, z, I.promenade));
  const nextTo = (x, z, m) => hubs.some(h => Math.abs(x - h.x) < CHILD_PODIUM / 2 + m && Math.abs(z - h.z) < CHILD_PODIUM / 2 + m) || islands.some(I => Math.abs(x - I.center[0]) < FOCUS_PODIUM / 2 + m && Math.abs(z - I.center[1]) < FOCUS_PODIUM / 2 + m);
  for (const e of roads) {
    const P = e.path, w = ROAD_WIDTH[e.kind], n = P.length;
    const s = [0]; for (let i = 1; i < n; i++) s.push(s[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]));
    const L = s[n - 1], tang = (i) => { const a = P[Math.max(0, i - 1)], b = P[Math.min(n - 1, i + 1)], l = Math.hypot(b[0] - a[0], b[2] - a[2]) || 1; return [(b[0] - a[0]) / l, (b[2] - a[2]) / l]; };
    let nextLand = 8, nextWater = 20, nextRib = 10;
    for (let i = 0; i < n; i++) {
      const p = P[i], [tx, tz] = tang(i), ry = -Math.atan2(tz, tx), water = !onIsland(p[0], p[2]);
      const near = !e.closed && (s[i] < 6 || L - s[i] < 6);
      if (!water && s[i] >= nextLand && !near && !nextTo(p[0], p[2], 3.5)) {
        nextLand = s[i] + (e.kind === "anillo" ? 14 : 16);
        const g = groundAt(p[0], p[2]), height = p[1] - BEAM - g;
        if (height > 2.5) {
          const shape = PILLAR_SHAPE[e.kind], a = e.kind === "troncal" || e.kind === "anillo" ? 2.6 : 1.8;
          pillars.push({ p: [p[0], g + height / 2, p[2]], s: shape === "cuchilla" ? [5.5, height, 1.4] : [a, height, a], ry, road: e.id, shape });
          if (shape !== "cil") pillars.push({ p: [p[0], p[1] - BEAM - 0.5, p[2]], s: [1.8, 1, w * 0.6], ry, road: e.id, capital: true });
        }
      }
      if (water && s[i] >= nextWater && !near) {
        const step = e.kind === "troncal" ? 44 : 30; nextWater = s[i] + step;
        const lx = -tz, lz = tx, sep = e.kind === "troncal" ? w / 2 + 2.2 : 0, base = -0.4;
        if (e.kind === "troncal") {
          const R = w / 2 + 3.4, yc = p[1] + 1.2, bottom = yc - R * Math.cos(Math.PI / 6);
          frames.push({ c: [p[0], yc, p[2]], t: [tx, 0, tz], l: [lx, 0, lz], r: R, road: e.id });
          [-1, 1].forEach(k => pillars.push({ p: [p[0] + lx * k * sep, (base + bottom) / 2, p[2] + lz * k * sep], s: [5.5, bottom - base, 1.4], ry, road: e.id, pier: true }));
        } else {
          const height = p[1] - BEAM - base;
          pillars.push({ p: [p[0], base + height / 2, p[2]], s: [2.2, height, 2.2], ry, road: e.id, pier: true });
          pillars.push({ p: [p[0], p[1] - BEAM - 0.5, p[2]], s: [2.2, 1, w * 0.7], ry, road: e.id, capital: true });
        }
      }
      if ((e.kind === "secundaria" || e.kind === "servicio") && s[i] >= nextRib && s[i] > 10 && L - s[i] > 10) {
        nextRib = s[i] + 6;
        ribs.push({ c: [p[0], p[1] + 1, p[2]], t: [tx, 0, tz], l: [-tz, 0, tx], r: w / 2 + 0.8, road: e.id });
      }
    }
  }
  /* Avenue–ring interchanges: widening of the deck at the junction (slab on three columns) and a gantry with the
     name of the tower the avenue leads to. The route of the roads does not change. */
  for (const e of roads.filter(a => a.kind === "avenida")) {
    const P = e.path, w = ROAD_WIDTH.avenida; let s = 0, i6 = 0, i12 = 0;
    for (let i = 1; i < P.length; i++) { s += Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]); if (!i6 && s >= 6) i6 = i; if (!i12 && s >= 13) { i12 = i; break; } }
    if (!i6 || !i12) continue;
    const a = P[i6], tx0 = P[i6 + 1][0] - P[i6 - 1][0], tz0 = P[i6 + 1][2] - P[i6 - 1][2], L = Math.hypot(tx0, tz0) || 1, tx = tx0 / L, tz = tz0 / L, lx = -tz, lz = tx, ry = -Math.atan2(tz, tx);
    const g = groundAt(a[0], a[2]), ySlab = a[1] - 0.8;
    pillars.push({ p: [a[0], ySlab, a[2]], s: [14, 1.5, w + 6], ry, road: e.id, slab: true });
    for (const k of [-1, 0, 1]) { const x = a[0] + lx * k * (w / 2 + 1.6), z = a[2] + lz * k * (w / 2 + 1.6), height = ySlab - 0.75 - g; if (height > 2) pillars.push({ p: [x, g + height / 2, z], s: [1.6, height, 1.6], ry, road: e.id, shape: "cil" }); }
    const b = P[i12], height = 8.5;
    for (const k of [-1, 1]) pillars.push({ p: [b[0] + lx * k * (w / 2 + 0.7), b[1] + height / 2, b[2] + lz * k * (w / 2 + 0.7)], s: [0.7, height, 0.7], ry, road: e.id, gantry: true });
    pillars.push({ p: [b[0], b[1] + height, b[2]], s: [1.1, 1.1, w + 2.4], ry, road: e.id, gantry: true });
    signs.push({ c: [b[0] - tx * 0.6, b[1] + height - 2.2, b[2] - tz * 0.6], w: w - 0.4, h: 2.6, normal: [-tx, -tz], text: e.label || e.name, road: e.id });
  }
  return { pillars, frames, ribs, signs };
}

/* ---------- Helpers ---------- */
function angDist(a, b) { let d = Math.abs(a - b) % (Math.PI * 2); return d > Math.PI ? Math.PI * 2 - d : d; }
function hashText(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function norm2(x, z) { const L = Math.hypot(x, z) || 1; return [x / L, z / L]; }
// center of the largest angular gap between the given angles
function largestGap(angs) {
  const a = angs.map(x => ((x % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)).sort((p, q) => p - q);
  if (!a.length) return 0; let winner = 0, gap = -1;
  for (let i = 0; i < a.length; i++) { const b = i + 1 < a.length ? a[i + 1] : a[0] + 2 * Math.PI, g = b - a[i]; if (g > gap) { gap = g; winner = a[i] + g / 2; } }
  return winner;
}
/* Angles of the towers of an island: remembered ones are respected; without memory, evenly spread away from the roads;
   a new tower takes the largest gap. Writes the memory. */
function assignAngles(ids, mem, bearings) {
  const known = ids.filter(id => typeof mem[id] === "number");
  if (!known.length) {
    const n = ids.length; let winner = 0, winnerDist = -1;
    for (let s = 0; s < 72; s++) { const phase = s / 72 * (Math.PI * 2 / Math.max(1, n)); const d = Math.min(Infinity, ...Array.from({ length: n }, (_, k) => phase + k * Math.PI * 2 / n).flatMap(a => bearings.map(b => angDist(a, b)))); if (d > winnerDist + 1e-6) { winnerDist = d; winner = phase; } }
    ids.forEach((id, k) => { mem[id] = winner + k * Math.PI * 2 / n; });
  } else {
    const usedSpots = known.map(id => mem[id]).concat(bearings);
    for (const id of ids) if (typeof mem[id] !== "number") { mem[id] = largestGap(usedSpots); usedSpots.push(mem[id]); }
  }
  return ids.map(id => mem[id]);
}
function gradePath(path, y0, y1, a, b) {
  const s = [0]; for (let i = 1; i < path.length; i++) s.push(s[i - 1] + Math.hypot(path[i][0] - path[i - 1][0], path[i][2] - path[i - 1][2]));
  const L = s[s.length - 1]; return path.map((p, i) => [p[0], y0 + (y1 - y0) * smooth((s[i] / L - a) / (b - a)), p[2]]);
}
export function nearestOnRoad(e, x, z) {
  let best = { d: Infinity, y: 0 }; const P = e.path, n = P.length - (e.closed ? 0 : 1);
  for (let i = 0; i < n; i++) { const a = P[i], b = P[(i + 1) % P.length]; const [qx, qz, t] = closestOnSeg(x, z, a[0], a[2], b[0], b[2]); const d = Math.hypot(qx - x, qz - z); if (d < best.d) best = { d, y: lerp(a[1], b[1], t) }; }
  return best;
}
function makeIsland(r, rnd) {
  const seed = r.shapeSeed ?? Math.floor(rnd() * 1e9);   // with shapeSeed, the shape does not depend on the order of creation
  const g = mulberry32(seed), ph = [g() * 6.283, g() * 6.283, g() * 6.283];
  const k = (a) => 1 + r.roughness * (0.55 * Math.sin(2 * a + ph[0]) + 0.3 * Math.sin(3 * a + ph[1]) + 0.15 * Math.sin(5 * a + ph[2]));
  const shape = (scale, n) => Array.from({ length: n }, (_, i) => { const a = i / n * Math.PI * 2; return [r.center[0] + Math.cos(a) * r.radius * k(a) * scale, r.center[1] + Math.sin(a) * r.radius * k(a) * scale]; });
  return { id: r.id, name: r.name, center: r.center, radius: r.radius, elev: r.elevation, data: r.data, shape, coast: shape(1, 72), promenade: shape(1.05, 72), src: r, seed };
}
function spans(poly, vertical, c) {
  const v = [];
  for (let i = 0; i < poly.length; i++) {
    const [x1, z1] = poly[i], [x2, z2] = poly[(i + 1) % poly.length];
    const a1 = vertical ? x1 : z1, a2 = vertical ? x2 : z2, b1 = vertical ? z1 : x1, b2 = vertical ? z2 : x2;
    if ((a1 <= c && a2 > c) || (a2 <= c && a1 > c)) v.push(b1 + (c - a1) * (b2 - b1) / (a2 - a1));
  }
  v.sort((p, q) => p - q);
  const out = []; for (let i = 0; i + 1 < v.length; i += 2) out.push([v[i], v[i + 1]]); return out;
}
function cutSpans(iv, holes) { return holes.reduce((acc, [h0, h1]) => acc.flatMap(([a, b]) => (h1 <= a || h0 >= b) ? [[a, b]] : [[a, h0], [h1, b]].filter(([p, q]) => q - p > 2)), [iv]); }

/* Crossings (from V2): if two roads cross in plan with less than SEPARATION of height between them, the lower-ranked one
   goes over with a long transition. Repeated until none are left. */
function resolveCrossings(roads) {
  for (let iter = 0; iter < 5; iter++) {
    let changes = 0;
    for (let i = 0; i < roads.length; i++) for (let j = i + 1; j < roads.length; j++) {
      const A = roads[i], B = roads[j];
      for (const [ia, ib] of crossingsBetween(A, B)) {
        if (crossingAtJunction(A, B, ia, ib)) continue;
        const ha = A.path[ia][1], hb = B.path[ib][1];
        if (Math.abs(ha - hb) >= SEPARATION) continue;
        // the lower-ranked one goes up; if the crossing is near its end (no room to climb), the other goes up
        let raiseA = PRIORITY[A.kind] <= PRIORITY[B.kind];
        const distToEnd = (E, k) => { if (E.closed) return Infinity; let s = 0, u = 0; for (let i = 1; i <= k; i++) s += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); for (let i = k + 1; i < E.path.length; i++) u += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); return Math.min(s, u); };
        const distA = distToEnd(A, ia), distB = distToEnd(B, ib);
        if (raiseA && distA < 110 && distB > distA) raiseA = false; else if (!raiseA && distB < 110 && distA > distB) raiseA = true;
        const [raised, k, ho] = raiseA ? [A, ia, hb] : [B, ib, ha];
        const delta = ho + SEPARATION + 0.5 - raised.path[k][1];
        let acc = 0; const s0 = []; raised.path.forEach((p, n) => { if (n) acc += Math.hypot(p[0] - raised.path[n - 1][0], p[2] - raised.path[n - 1][2]); s0.push(acc); });
        const sig = raised.kind === "avenida" ? 40 : 80;   // the long roads between islands climb with a longer transition
        raised.path.forEach((p, n) => { const d = Math.abs(s0[n] - s0[k]); p[1] += delta * Math.exp(-(d * d) / (2 * sig * sig)); });
        changes++;
      }
    }
    if (!changes) break;
  }
}
export function crossingAtJunction(A, B, ia, ib) {
  const shareEnd = A.start === B.start || A.start === B.end || A.end === B.start || A.end === B.end || A.node === B.start || B.node === A.start;
  if (!shareEnd) return false;
  const dExt = (E, k) => { if (E.closed) return Infinity; let s = 0; for (let i = 1; i <= k; i++) s += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); let t = 0; for (let i = k + 1; i < E.path.length; i++) t += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); return Math.min(s, t); };
  return dExt(A, ia) < JUNCTION_RANGE || dExt(B, ib) < JUNCTION_RANGE;
}
export function crossingsBetween(A, B) {
  const out = [], na = A.path.length - (A.closed ? 0 : 1), nb = B.path.length - (B.closed ? 0 : 1);
  for (let i = 0; i < na; i++) for (let j = 0; j < nb; j++) {
    const p = A.path[i], q = A.path[(i + 1) % A.path.length], r = B.path[j], s = B.path[(j + 1) % B.path.length];
    if (Math.max(p[0], q[0]) < Math.min(r[0], s[0]) || Math.max(r[0], s[0]) < Math.min(p[0], q[0]) || Math.max(p[2], q[2]) < Math.min(r[2], s[2]) || Math.max(r[2], s[2]) < Math.min(p[2], q[2])) continue;
    const hit = segIntersect(p, q, r, s);
    if (hit) out.push([hit[0] < 0.5 ? i : (i + 1) % A.path.length, hit[1] < 0.5 ? j : (j + 1) % B.path.length]);
  }
  return out;
}
