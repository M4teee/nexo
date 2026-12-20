/* Utilidades puras (sin three.js): azar determinista, geometría 2D/3D y curvas. */

export function mulberry32(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

export const lerp = (a, b, t) => a + (b - a) * t;
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const smooth = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };

export function inPoly(x, z, poly) {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, zi] = poly[i], [xj, zj] = poly[j];
    if ((zi > z) !== (zj > z) && x < (xj - xi) * (z - zi) / (zj - zi) + xi) c = !c;
  }
  return c;
}

export function closestOnSeg(px, pz, ax, az, bx, bz) {
  const dx = bx - ax, dz = bz - az, l2 = dx * dx + dz * dz || 1e-9;
  const t = clamp(((px - ax) * dx + (pz - az) * dz) / l2, 0, 1);
  return [ax + dx * t, az + dz * t, t];
}

export function distToPolyline(x, z, pts, closed = false) {
  let m = Infinity;
  const n = pts.length - (closed ? 0 : 1);
  for (let i = 0; i < n; i++) {
    const a = pts[i], b = pts[(i + 1) % pts.length];
    const [qx, qz] = closestOnSeg(x, z, a[0], a[a.length === 3 ? 2 : 1], b[0], b[b.length === 3 ? 2 : 1]);
    m = Math.min(m, Math.hypot(qx - x, qz - z));
  }
  return m;
}

export function nearestOnPoly(x, z, poly) {
  let best = null, bd = Infinity, bi = 0;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length];
    const [qx, qz] = closestOnSeg(x, z, a[0], a[1], b[0], b[1]);
    const d = Math.hypot(qx - x, qz - z);
    if (d < bd) { bd = d; best = [qx, qz]; bi = i; }
  }
  return { p: best, i: bi, d: bd };
}

/* Catmull-Rom centrípeta simplificada sobre puntos 3D; paso aproximado en unidades */
export function catmull(pts, step = 4, closed = false) {
  const P = closed ? pts : pts;
  const n = P.length, out = [];
  const get = (i) => closed ? P[(i + n) % n] : P[clamp(i, 0, n - 1)];
  const segs = closed ? n : n - 1;
  for (let i = 0; i < segs; i++) {
    const p0 = get(i - 1), p1 = get(i), p2 = get(i + 1), p3 = get(i + 2);
    const L = Math.hypot(p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]);
    const k = Math.max(1, Math.round(L / step));
    for (let j = 0; j < k; j++) {
      const t = j / k, t2 = t * t, t3 = t2 * t;
      out.push([0, 1, 2].map(c => 0.5 * (2 * p1[c] + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2 + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3)));
    }
  }
  if (!closed) out.push(P[n - 1].slice());
  return out;
}

export function pathLength(pts, closed = false) {
  let L = 0;
  for (let i = 0; i < pts.length - (closed ? 0 : 1); i++) { const a = pts[i], b = pts[(i + 1) % pts.length]; L += Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]); }
  return L;
}

/* Muestreo por longitud de arco: devuelve punto y tangente en la fracción u (0..1) */
export function makeSampler(pts, closed = false) {
  const segs = []; let L = 0;
  for (let i = 0; i < pts.length - (closed ? 0 : 1); i++) {
    const a = pts[i], b = pts[(i + 1) % pts.length], l = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) || 1e-6;
    segs.push({ a, b, l, s: L }); L += l;
  }
  return {
    L,
    at(u) {
      let d = closed ? (((u % 1) + 1) % 1) * L : clamp(u, 0, 1) * L;
      let lo = 0, hi = segs.length - 1;
      while (lo < hi) { const m = (lo + hi + 1) >> 1; if (segs[m].s <= d) lo = m; else hi = m - 1; }
      const g = segs[lo], t = clamp((d - g.s) / g.l, 0, 1);
      return { p: [lerp(g.a[0], g.b[0], t), lerp(g.a[1], g.b[1], t), lerp(g.a[2], g.b[2], t)], d: [(g.b[0] - g.a[0]) / g.l, (g.b[1] - g.a[1]) / g.l, (g.b[2] - g.a[2]) / g.l] };
    }
  };
}

/* Intersección de segmentos en planta (xz). Devuelve [t, u] o null */
export function segIntersect(p, q, r, s) {
  const d = (q[0] - p[0]) * (s[2] - r[2]) - (q[2] - p[2]) * (s[0] - r[0]);
  if (Math.abs(d) < 1e-9) return null;
  const t = ((r[0] - p[0]) * (s[2] - r[2]) - (r[2] - p[2]) * (s[0] - r[0])) / d;
  const u = ((r[0] - p[0]) * (q[2] - p[2]) - (r[2] - p[2]) * (q[0] - p[0])) / d;
  return t >= 0 && t <= 1 && u >= 0 && u <= 1 ? [t, u] : null;
}

/* Caja orientada (rotación solo en Y; los cilindros se tratan como su caja) → ¿contiene el punto? */
export function inPart(part, x, y, z, pad = 0, padY = pad) {
  if (y < part.c[1] - part.s[1] / 2 - padY || y > part.c[1] + part.s[1] / 2 + padY) return false;
  // three.js: rotation.y = θ lleva el eje local x a (cos θ, −sin θ) y el z a (sin θ, cos θ); acá se invierte
  const c = Math.cos(part.ry || 0), s = Math.sin(part.ry || 0), dx = x - part.c[0], dz = z - part.c[2];
  const lx = dx * c - dz * s, lz = dx * s + dz * c;
  const hw = part.g === "cyl" ? part.s[0] / 2 : part.s[0] / 2, hd = part.s[2] / 2;
  return Math.abs(lx) <= hw + pad && Math.abs(lz) <= hd + pad;
}
