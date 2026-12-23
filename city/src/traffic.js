/* Air traffic V3: each prompt (skill) is a vehicle that leaves the workshop's skills hangar and visits
   only the places it works on (model.data.stops). V2 rule: each horizontal stretch flies above
   the highest roof below it, and goes up and down vertically over a landing pad with a free column. */
import { inPart } from "./util.js";

export const VEHICLE_SCALE = 3.4;                 // the hull measures ~23 × 8.5 units
const CLEARANCE = 12, MIN_ALTITUDE = 60, STEP = 3, RADIUS = 7;

export function spatialIndex(buildings, cellSize = 24) {
  const grid = new Map(), k = (i, j) => i + "," + j;
  for (const e of buildings) {
    for (let i = Math.floor((e.x - e.hw) / cellSize); i <= Math.floor((e.x + e.hw) / cellSize); i++)
      for (let j = Math.floor((e.z - e.hd) / cellSize); j <= Math.floor((e.z + e.hd) / cellSize); j++) {
        const key = k(i, j); if (!grid.has(key)) grid.set(key, []); grid.get(key).push(e);
      }
  }
  return {
    near(x, z, r = 0) {
      const out = new Set();
      for (let i = Math.floor((x - r) / cellSize); i <= Math.floor((x + r) / cellSize); i++) for (let j = Math.floor((z - r) / cellSize); j <= Math.floor((z + r) / cellSize); j++) (grid.get(k(i, j)) || []).forEach(e => out.add(e));
      return [...out];
    },
    roof(a, b, r) {
      let top = 0; const L = Math.hypot(b[0] - a[0], b[2] - a[2]), n = Math.max(1, Math.ceil(L / STEP));
      for (let s = 0; s <= n; s++) {
        const x = a[0] + (b[0] - a[0]) * s / n, z = a[2] + (b[2] - a[2]) * s / n;
        for (const e of this.near(x, z, r)) if (Math.abs(x - e.x) < e.hw + r && Math.abs(z - e.z) < e.hd + r) top = Math.max(top, e.top);
      }
      return top;
    },
    // roof of the building that covers this point (for the camera): 0 if there is none
    roofAt(x, z, pad = 0) { let top = 0; for (const e of this.near(x, z, pad + 1)) if (Math.abs(x - e.x) < e.hw + pad && Math.abs(z - e.z) < e.hd + pad) for (const p of e.parts) if (inPart(p, x, p.c[1], z, pad)) top = Math.max(top, p.c[1] + p.s[1] / 2); return top; },
    inside(x, y, z, pad = 0, padY = pad) {
      for (const e of this.near(x, z, pad + 1)) for (const p of e.parts) if (inPart(p, x, y, z, pad, padY)) return e;
      return null;
    }
  };
}

/* Landing pad: highest flat rooftop with a free column for a large vehicle */
export function landingPad(e, idx, plan) {
  if (e.pad !== undefined) return e.pad;
  const cands = [];
  for (const p of e.parts) {
    if (p.g === "pantalla" || p.rx || p.rz || Math.min(p.s[0], p.s[2]) < 8) continue;
    const c = Math.cos(p.ry), s = Math.sin(p.ry), y = p.c[1] + p.s[1] / 2 + 0.1;
    [[0, 0], [0.22, 0.22], [-0.22, 0.22], [0.22, -0.22], [-0.22, -0.22]].forEach(([a, b]) => { const lx = a * p.s[0], lz = b * p.s[2]; cands.push([p.c[0] + lx * c + lz * s, y, p.c[2] - lx * s + lz * c]); });
  }
  cands.sort((a, b) => b[1] - a[1]);
  const free = (c) => (!plan || !plan.underRoad(c[0], c[2], RADIUS)) && !Array.from({ length: 90 }, (_, k) => c[1] + 1.8 + k * 1.5).some(y => idx.inside(c[0], y, c[2], RADIUS, 0.5));
  e.pad = cands.find(free) || null;
  // small rooftop (resources of one block): the vehicle does not land, it hovers above the highest roof around
  if (!e.pad && e.roof) { const q = [e.roof.x, 0, e.roof.z]; e.pad = [q[0], idx.roof(q, q, RADIUS + 1) + 3, q[2]]; e.floatingPad = true; }
  return e.pad;
}

export function generateTraffic(model, buildings, idx, plan) {
  const byNode = new Map(); buildings.forEach(e => { if (e.node && !byNode.has(e.node)) byNode.set(e.node, e); });
  const all = model.prompts().map((n, k) => {
    const stops = n.data.stops.map(id => byNode.get(id)).filter(e => e && landingPad(e, idx, plan));
    const pts = [];
    stops.forEach((e, i) => {
      const f = stops[(i + 1) % stops.length], pa = e.pad, pb = f.pad;
      const alt = Math.max(MIN_ALTITUDE, pa[1] + CLEARANCE, pb[1] + CLEARANCE, idx.roof(pa, pb, RADIUS) + CLEARANCE) + (k % 4) * 5;
      pts.push([pa[0], pa[1] + 2.2, pa[2]], [pa[0], alt, pa[2]], [pb[0], alt, pb[2]]);
    });
    const segs = []; let T = 0;
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length], L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
      const vertical = Math.hypot(b[0] - a[0], b[2] - a[2]) < 0.5, dur = L / (24 * (vertical ? 0.4 : 1)) + (vertical && b[1] < a[1] ? 2.5 : 0);
      segs.push({ a, b, t0: T, dur, vertical }); T += dur;
    }
    // model from the islands it works on: a single focus island = freighter; only support islands = interceptor; several = utility
    const islandIds = new Set(n.data.visits.map(d => d.split(":")[0]));
    const kind = (id) => model.get(id)?.kind;
    const vehicleModel = islandIds.size === 1 && kind([...islandIds][0]) === "foco" ? "carguero" : islandIds.size && [...islandIds].every(f => kind(f) !== "foco") ? "interceptor" : "utilitario";
    return { id: n.id, node: n, name: n.name, model: vehicleModel, stops, pts, segs, T, phaseOffset: (k * 0.37) % 1, skipped: n.data.stops.filter(id => !byNode.get(id)) };
  });
  const valid = all.filter(v => v.stops.length >= 2 && v.T > 0);
  valid.dropped = all.filter(v => !valid.includes(v)).map(v => ({ name: v.name, noPlace: v.skipped }));
  return valid;
}

/* Position, heading, roll and pitch at time t (seconds). Smooth acceleration on each stretch.
   On vertical stretches the vehicle turns gradually from the previous heading to the next, leaning into the turn. */
const headingOf = (g) => Math.atan2(-(g.b[2] - g.a[2]), g.b[0] - g.a[0]);
const angleDiff = (a, b) => { let d = b - a; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; return d; };
export function stateAt(v, t) {
  let tt = ((t + v.phaseOffset * v.T) % v.T + v.T) % v.T, s = v.segs[0], i = 0;
  for (let k = 0; k < v.segs.length; k++) { const g = v.segs[k]; if (tt >= g.t0 && tt < g.t0 + g.dur) { s = g; i = k; break; } }
  const u = Math.min(1, (tt - s.t0) / Math.max(0.01, s.dur - (s.vertical && s.b[1] < s.a[1] ? 2.5 : 0)));
  const e = u * u * (3 - 2 * u);
  const p = [s.a[0] + (s.b[0] - s.a[0]) * e, s.a[1] + (s.b[1] - s.a[1]) * e, s.a[2] + (s.b[2] - s.a[2]) * e];
  const horiz = (k, step) => { for (let n = 1; n <= v.segs.length; n++) { const g = v.segs[(k + step * n + v.segs.length * 4) % v.segs.length]; if (!g.vertical) return g; } return s; };
  if (!s.vertical) return { p, heading: headingOf(s), roll: 0, pitch: -0.04, vertical: false };
  const r0 = headingOf(horiz(i, -1)), r1 = headingOf(horiz(i, 1)), d = angleDiff(r0, r1);
  return { p, heading: r0 + d * e, roll: -Math.sign(d) * Math.min(0.35, Math.abs(d) * 0.25) * Math.sin(Math.PI * u), pitch: s.b[1] > s.a[1] ? 0.08 : -0.03, vertical: true };
}

/* Ambient traffic (V-34): no meaning or selection. High ellipses above each island, over every roof. */
export function generateAmbient(plan, buildings, perIsland = 3) {
  const roof = Math.max(...buildings.map(e => e.top)), out = [];
  plan.islands.forEach((I, n) => {
    for (let k = 0; k < perIsland; k++) {
      const alt = roof + 18 + ((n * perIsland + k) % 5) * 7, rx = I.radius * (0.55 + 0.12 * k), rz = I.radius * (0.42 + 0.1 * k), spin = n * 0.9 + k * 0.6, turnSign = k % 2 ? -1 : 1;
      const pts = Array.from({ length: 48 }, (_, j) => { const a = turnSign * j / 48 * Math.PI * 2; const x = Math.cos(a) * rx, z = Math.sin(a) * rz; return [I.center[0] + x * Math.cos(spin) - z * Math.sin(spin), alt, I.center[1] + x * Math.sin(spin) + z * Math.cos(spin)]; });
      let L = 0; const acc = [0]; for (let j = 1; j <= pts.length; j++) { L += Math.hypot(pts[j % pts.length][0] - pts[j - 1][0], pts[j % pts.length][2] - pts[j - 1][2]); acc.push(L); }
      out.push({ pts, acc, L, speed: 16 + k * 4, phaseOffset: (n * 0.31 + k * 0.23) % 1 });
    }
  });
  return out;
}
export function ambientStateAt(a, t) {
  const d = ((t * a.speed + a.phaseOffset * a.L) % a.L + a.L) % a.L; let j = 1; while (j < a.acc.length - 1 && a.acc[j] < d) j++;
  const p0 = a.pts[j - 1], p1 = a.pts[j % a.pts.length], f = (d - a.acc[j - 1]) / Math.max(1e-6, a.acc[j] - a.acc[j - 1]);
  return { p: [p0[0] + (p1[0] - p0[0]) * f, p0[1], p0[2] + (p1[2] - p0[2]) * f], heading: Math.atan2(-(p1[2] - p0[2]), p1[0] - p0[0]) };
}
