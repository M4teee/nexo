/* Tráfico aéreo V3: cada prompt (skill) es un vehículo que sale del hangar de skills del taller y recorre
   solo los lugares donde interviene (modelo.datos.destinos). Regla de V2: cada tramo horizontal vuela por
   encima del techo más alto que tiene debajo, y se sube y baja en vertical sobre una plataforma con columna libre. */
import { inPart } from "./util.js";

export const ESCALA_VEHICULO = 3.4;                 // el casco mide ~23 × 8,5 unidades
const MARGEN = 12, ALTURA_MIN = 60, PASO = 3, RADIO = 7;

export function indiceEspacial(edificios, celda = 24) {
  const grid = new Map(), k = (i, j) => i + "," + j;
  for (const e of edificios) {
    for (let i = Math.floor((e.x - e.hw) / celda); i <= Math.floor((e.x + e.hw) / celda); i++)
      for (let j = Math.floor((e.z - e.hd) / celda); j <= Math.floor((e.z + e.hd) / celda); j++) {
        const key = k(i, j); if (!grid.has(key)) grid.set(key, []); grid.get(key).push(e);
      }
  }
  return {
    cerca(x, z, r = 0) {
      const out = new Set();
      for (let i = Math.floor((x - r) / celda); i <= Math.floor((x + r) / celda); i++) for (let j = Math.floor((z - r) / celda); j <= Math.floor((z + r) / celda); j++) (grid.get(k(i, j)) || []).forEach(e => out.add(e));
      return [...out];
    },
    techo(a, b, r) {
      let top = 0; const L = Math.hypot(b[0] - a[0], b[2] - a[2]), n = Math.max(1, Math.ceil(L / PASO));
      for (let s = 0; s <= n; s++) {
        const x = a[0] + (b[0] - a[0]) * s / n, z = a[2] + (b[2] - a[2]) * s / n;
        for (const e of this.cerca(x, z, r)) if (Math.abs(x - e.x) < e.hw + r && Math.abs(z - e.z) < e.hd + r) top = Math.max(top, e.top);
      }
      return top;
    },
    // techo del edificio que cubre este punto (para la cámara): 0 si no hay ninguno
    techoEn(x, z, pad = 0) { let top = 0; for (const e of this.cerca(x, z, pad + 1)) if (Math.abs(x - e.x) < e.hw + pad && Math.abs(z - e.z) < e.hd + pad) for (const p of e.partes) if (inPart(p, x, p.c[1], z, pad)) top = Math.max(top, p.c[1] + p.s[1] / 2); return top; },
    dentro(x, y, z, pad = 0, padY = pad) {
      for (const e of this.cerca(x, z, pad + 1)) for (const p of e.partes) if (inPart(p, x, y, z, pad, padY)) return e;
      return null;
    }
  };
}

/* Plataforma de aterrizaje: azotea plana más alta con columna libre para un vehículo grande */
export function plataforma(e, idx, urb) {
  if (e.pad !== undefined) return e.pad;
  const cands = [];
  for (const p of e.partes) {
    if (p.g === "pantalla" || p.rx || p.rz || Math.min(p.s[0], p.s[2]) < 8) continue;
    const c = Math.cos(p.ry), s = Math.sin(p.ry), y = p.c[1] + p.s[1] / 2 + 0.1;
    [[0, 0], [0.22, 0.22], [-0.22, 0.22], [0.22, -0.22], [-0.22, -0.22]].forEach(([a, b]) => { const lx = a * p.s[0], lz = b * p.s[2]; cands.push([p.c[0] + lx * c + lz * s, y, p.c[2] - lx * s + lz * c]); });
  }
  cands.sort((a, b) => b[1] - a[1]);
  const libre = (c) => (!urb || !urb.bajoVia(c[0], c[2], RADIO)) && !Array.from({ length: 90 }, (_, k) => c[1] + 1.8 + k * 1.5).some(y => idx.dentro(c[0], y, c[2], RADIO, 0.5));
  e.pad = cands.find(libre) || null;
  // azotea chica (recursos de una manzana): el vehículo no aterriza, queda suspendido sobre el techo más alto del entorno
  if (!e.pad && e.techo) { const q = [e.techo.x, 0, e.techo.z]; e.pad = [q[0], idx.techo(q, q, RADIO + 1) + 3, q[2]]; e.padFlotante = true; }
  return e.pad;
}

export function generarTrafico(modelo, edificios, idx, urb) {
  const porNodo = new Map(); edificios.forEach(e => { if (e.nodo && !porNodo.has(e.nodo)) porNodo.set(e.nodo, e); });
  const todos = modelo.prompts().map((n, k) => {
    const destinos = n.datos.destinos.map(id => porNodo.get(id)).filter(e => e && plataforma(e, idx, urb));
    const pts = [];
    destinos.forEach((e, i) => {
      const f = destinos[(i + 1) % destinos.length], pa = e.pad, pb = f.pad;
      const alt = Math.max(ALTURA_MIN, pa[1] + MARGEN, pb[1] + MARGEN, idx.techo(pa, pb, RADIO) + MARGEN) + (k % 4) * 5;
      pts.push([pa[0], pa[1] + 2.2, pa[2]], [pa[0], alt, pa[2]], [pb[0], alt, pb[2]]);
    });
    const segs = []; let T = 0;
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length], L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
      const vertical = Math.hypot(b[0] - a[0], b[2] - a[2]) < 0.5, dur = L / (24 * (vertical ? 0.4 : 1)) + (vertical && b[1] < a[1] ? 2.5 : 0);
      segs.push({ a, b, t0: T, dur, vertical }); T += dur;
    }
    // model from the islands it works on: a single focus island = freighter; only support islands = interceptor; several = utility
    const focos = new Set(n.datos.recorre.map(d => d.split(":")[0]));
    const clase = (id) => modelo.get(id)?.clase;
    const modeloV = focos.size === 1 && clase([...focos][0]) === "foco" ? "carguero" : focos.size && [...focos].every(f => clase(f) !== "foco") ? "interceptor" : "utilitario";
    return { id: n.id, nodo: n, nombre: n.nombre, modelo: modeloV, destinos, pts, segs, T, desfase: (k * 0.37) % 1, omitidos: n.datos.destinos.filter(id => !porNodo.get(id)) };
  });
  const validos = todos.filter(v => v.destinos.length >= 2 && v.T > 0);
  validos.descartados = todos.filter(v => !validos.includes(v)).map(v => ({ nombre: v.nombre, sinLugar: v.omitidos }));
  return validos;
}

/* Posición, rumbo, alabeo y cabeceo en el tiempo t (segundos). Aceleración suave en cada tramo.
   En los tramos verticales el vehículo gira de a poco del rumbo anterior al siguiente, inclinándose en la curva. */
const rumboDe = (g) => Math.atan2(-(g.b[2] - g.a[2]), g.b[0] - g.a[0]);
const difAng = (a, b) => { let d = b - a; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; return d; };
export function estadoEn(v, t) {
  let tt = ((t + v.desfase * v.T) % v.T + v.T) % v.T, s = v.segs[0], i = 0;
  for (let k = 0; k < v.segs.length; k++) { const g = v.segs[k]; if (tt >= g.t0 && tt < g.t0 + g.dur) { s = g; i = k; break; } }
  const u = Math.min(1, (tt - s.t0) / Math.max(0.01, s.dur - (s.vertical && s.b[1] < s.a[1] ? 2.5 : 0)));
  const e = u * u * (3 - 2 * u);
  const p = [s.a[0] + (s.b[0] - s.a[0]) * e, s.a[1] + (s.b[1] - s.a[1]) * e, s.a[2] + (s.b[2] - s.a[2]) * e];
  const horiz = (k, paso) => { for (let n = 1; n <= v.segs.length; n++) { const g = v.segs[(k + paso * n + v.segs.length * 4) % v.segs.length]; if (!g.vertical) return g; } return s; };
  if (!s.vertical) return { p, rumbo: rumboDe(s), alabeo: 0, cabeceo: -0.04, vertical: false };
  const r0 = rumboDe(horiz(i, -1)), r1 = rumboDe(horiz(i, 1)), d = difAng(r0, r1);
  return { p, rumbo: r0 + d * e, alabeo: -Math.sign(d) * Math.min(0.35, Math.abs(d) * 0.25) * Math.sin(Math.PI * u), cabeceo: s.b[1] > s.a[1] ? 0.08 : -0.03, vertical: true };
}

/* Tráfico ambiental (V-34): sin significado ni selección. Elipses altas sobre cada isla, por encima de todo techo. */
export function generarAmbiental(urb, edificios, porIsla = 3) {
  const techo = Math.max(...edificios.map(e => e.top)), out = [];
  urb.islas.forEach((I, n) => {
    for (let k = 0; k < porIsla; k++) {
      const alt = techo + 18 + ((n * porIsla + k) % 5) * 7, rx = I.radio * (0.55 + 0.12 * k), rz = I.radio * (0.42 + 0.1 * k), giro = n * 0.9 + k * 0.6, sentido = k % 2 ? -1 : 1;
      const pts = Array.from({ length: 48 }, (_, j) => { const a = sentido * j / 48 * Math.PI * 2; const x = Math.cos(a) * rx, z = Math.sin(a) * rz; return [I.centro[0] + x * Math.cos(giro) - z * Math.sin(giro), alt, I.centro[1] + x * Math.sin(giro) + z * Math.cos(giro)]; });
      let L = 0; const acc = [0]; for (let j = 1; j <= pts.length; j++) { L += Math.hypot(pts[j % pts.length][0] - pts[j - 1][0], pts[j % pts.length][2] - pts[j - 1][2]); acc.push(L); }
      out.push({ pts, acc, L, vel: 16 + k * 4, desfase: (n * 0.31 + k * 0.23) % 1 });
    }
  });
  return out;
}
export function estadoAmbiental(a, t) {
  const d = ((t * a.vel + a.desfase * a.L) % a.L + a.L) % a.L; let j = 1; while (j < a.acc.length - 1 && a.acc[j] < d) j++;
  const p0 = a.pts[j - 1], p1 = a.pts[j % a.pts.length], f = (d - a.acc[j - 1]) / Math.max(1e-6, a.acc[j] - a.acc[j - 1]);
  return { p: [p0[0] + (p1[0] - p0[0]) * f, p0[1], p0[2] + (p1[2] - p0[2]) * f], rumbo: Math.atan2(-(p1[2] - p0[2]), p1[0] - p0[0]) };
}
