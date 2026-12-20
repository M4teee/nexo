/* Arquitectura V3: convierte plazas, núcleos, recursos y manzanas en edificios hechos de piezas. Puro JavaScript.
   Pieza = { g: "box" | "wedge" | "cyl" | "pantalla", c, s, ry, rx, rz, m: material, v: ventanas, luz, texto, rotulo }.
   Tres familias, siempre distinguibles:
     · emblemas (torre índice de cada foco, torre de cada núcleo): siluetas únicas, corona de luz y rótulo con nombre
     · recursos: una forma por tipo de recurso (concepto = aguja, herramienta = estructura expuesta, ...)
     · relleno ambiental: sin corona ni rótulo, más oscuro, no seleccionable (V-20). */
import { mulberry32 } from "./util.js";
import { CELL, PODIO_HIJO, PODIO_FOCO, ALTO_PODIO_FOCO } from "./urbanismo.js";
import { t } from "./i18n.js";

export const MATERIAL = { hormigon: 0, metal: 1, vidrio: 2, claro: 3 };
const { hormigon: H, metal: M, vidrio: V, claro: C } = MATERIAL;
const P = (g, x, y0, y1, z, w, d, o = {}) => ({ g, c: [x, (y0 + y1) / 2, z], s: [w, y1 - y0, d], ry: o.ry || 0, rx: o.rx || 0, rz: o.rz || 0, m: o.m ?? H, v: o.v ?? 0, luz: o.luz ?? 1, texto: o.texto, rotulo: o.rotulo, normal: o.normal });

/* Estado del núcleo → luz (en uso iluminado; validado o de ejemplo en penumbra; V-21) */
export const LUZ = { "en-uso": 1, validado: 0.45, ejemplo: 0.5, "sin-revisar": 0.4, historico: 0.25, inactiva: 0.4, pausado: 0.5, terminado: 0.35, archivo: 0.25 };
export const NOMBRE_ESTADO = {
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
export const FORMA_RECURSO = { concepto: "aguja", herramienta: "estructura", investigacion: "observatorio", nota: "monolito", apunte: "terrazas", fuente: "silos", practica: "taller", evaluacion: "monolito", referencia: "archivo", documento: "monolito", datos: "nave", plantilla: "nave", archivado: "archivo", entrada: "nave", taller: "monolito", ficha: "grua", repositorio: "nave" };
export const NOMBRE_FORMA = {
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

/* Personalidad de cada distrito (sale del estilo del foco): mezcla de tipologías, densidad (vacío = plazas),
   alturas, curva (cuánto predominan los bajos) y racimo (cuánto se concentran las alturas cerca de lo significativo). */
const DISTRITO = {
  mercado: { tabla: { terrazas: 0.3, bajo: 0.16, monolito: 0.18, torre: 0.2, megaedificio: 0.16 }, vacio: 0.03, alturas: [10, 74], curva: 1.3, racimo: 0.22 },
  corporativo: { tabla: { monolito: 0.34, terrazas: 0.24, torre: 0.2, bajo: 0.22 }, vacio: 0.16, alturas: [14, 46], curva: 0.9, racimo: 0.5 },
  industrial: { tabla: { galpon: 0.34, tanque: 0.16, chimenea: 0.12, bajo: 0.3, monolito: 0.08 }, vacio: 0.08, alturas: [6, 28], curva: 1.2, racimo: 0.4 },
  archivo: { tabla: { bajo: 0.6, monolito: 0.4 }, vacio: 0.22, alturas: [4, 16], curva: 1, racimo: 0.5 },
  puerto: { tabla: { galpon: 0.6, bajo: 0.4 }, vacio: 0.1, alturas: [5, 14], curva: 1, racimo: 0.5 },
  apagado: { tabla: { bajo: 1 }, vacio: 0.3, alturas: [3, 8], curva: 1, racimo: 0.5 },
  infraestructura: { tabla: { galpon: 0.4, tanque: 0.3, bajo: 0.3 }, vacio: 0.1, alturas: [5, 18], curva: 1, racimo: 0.5 }
};

/* Cada edificio usa su propio generador, sembrado con su identificador: agregar o quitar uno no cambia la forma de los demás. */
const hashTexto = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; };
const rngDe = (clave, semilla) => { const g = mulberry32(hashTexto(clave) ^ semilla); const r = (a = 0, b = 1) => a + (b - a) * g(); r.crudo = g; return r; };

export function generarEdificios(urb, modelo) {
  const S = modelo.org.semilla;
  const edificios = [];
  const luzDe = (nid) => { let n = modelo.get(nid); while (n && !(n.tipo === "nucleo" || n.tipo === "isla")) n = modelo.get(n.padre); return LUZ[n?.datos?.estado] ?? 1; };

  /* 1. Núcleo principal (torre índice): megatorre de tres cuerpos —zócalo brutalista, fuste asimétrico, corona estructural—
        con megapantalla vertical con el nombre. AGENTS.md = antena; ESTADO.md = pantalla en el zócalo (solo si son del foco). */
  for (const I of urb.islas) {
    const luz = luzDe(I.id), forma = EMBLEMA[I.datos.emblema] ? I.datos.emblema : "archivo-central", r = rngDe(I.id, S);
    const { partes, antena: ant } = EMBLEMA[forma](I.centro[0], I.centro[1], I.elev, luz, r, I.nombre);
    const esNucleo = I.datos.nucleoEn === "foco"; // own AGENTS.md and status note on the island hub itself (otherwise on each child tower)
    if (esNucleo && ant) antena(partes, I.centro[0] + ant[0], I.centro[1] + ant[1], I.elev + ant[2], 92, luz);
    const e = cerrar({ tipo: "emblema", forma, nodo: I.id, isla: I.id, x: I.centro[0], z: I.centro[1], base: I.elev, luz, partes, nucleo: esNucleo });
    if (esNucleo) cartelEstado(e, I.nombre, luz);
    corona(e, luz);
    edificios.push(e);
  }

  /* 2. Subtema: complejo de tres volúmenes sobre el podio (torre principal, torre secundaria, anexo) con la familia
        de materiales de su foco; cartel horizontal en el podio y tótem con el nombre. Altura según sus tipos de recurso. */
  const FAMILIA = { mercado: { sec: V, anexo: H }, corporativo: { sec: H, anexo: V }, industrial: { sec: M, anexo: M }, archivo: { sec: H, anexo: H } };
  urb.hubs.forEach((h) => {
    const n = modelo.get(h.id), luz = luzDe(h.id), y0 = h.isla.elev, alto = h.alto, yT = y0 + alto, act = 0.55 * luz + 0.08, r = rngDe(h.id, S);
    const forma = n.datos.forma || ({ área: ["torre", "aguja", "marco"][hashTexto(h.id) % 3], materia: "campus", proyecto: "industrial", componente: "torre" }[n.datos.tipoHijo] || "torre");
    const partes = [P("box", h.x, y0, yT, h.z, PODIO_HIJO, PODIO_HIJO, { v: 0.25 * luz }), P("box", h.x, yT - 0.5, yT, h.z, PODIO_HIJO + 0.6, PODIO_HIJO + 0.6, { m: M })];
    // eje exterior (hacia afuera de la isla), ajustado a x o z: ahí van tótem y cartel; los volúmenes secundarios van a los lados
    const ux = Math.cos(h.ang), uz = Math.sin(h.ang), enX = Math.abs(ux) > Math.abs(uz), sg = enX ? Math.sign(ux) : Math.sign(uz);
    const lat = (d) => enX ? [h.x, h.z + d] : [h.x + d, h.z];
    if (n.datos.tipoHijo === "componente") partes.push(...TORRE_HIJO[forma](h.x, h.z, yT, 0, act, r));
    else {
      const H = 78 + 12 * Math.min(4, n.hijos.length), fam = FAMILIA[h.isla.datos.estilo] || FAMILIA.mercado;
      partes.push(...(ARQ[forma] ? ARQ[forma](h.x, h.z, 14, 14, yT, H, act, r) : (TORRE_HIJO[forma] || TORRE_HIJO.campus)(h.x, h.z, yT, H, act, r)));
      const [sx, sz] = lat(9.6), [ax, az] = lat(-10.6), hs = H * 0.52;
      partes.push(P("box", sx, yT, yT + hs, sz, 6, 6, { m: fam.sec, v: act }), P("box", sx, yT + hs, yT + hs + 1.2, sz, 7.4, 7.4, { m: M }));
      partes.push(P("box", ax, yT, yT + H * 0.24, az, enX ? 7 : 7, enX ? 7 : 7, { m: fam.anexo, v: act * 0.8 }), P("wedge", ax, yT + H * 0.24, yT + H * 0.24 + 4, az, 7, 7, { ry: enX ? 0 : Math.PI / 2, m: M }));
    }
    const e = cerrar({ tipo: "nucleo", forma, nodo: h.id, isla: h.isla.id, x: h.x, z: h.z, base: y0, luz, partes, ang: h.ang });
    corona(e, luz);
    rotuloVertical(e, n.nombre, h, yT, luz);
    // cartel horizontal en la cara exterior del podio
    const ox = enX ? h.x + sg * (PODIO_HIJO / 2 + 0.3) : h.x, oz = enX ? h.z : h.z + sg * (PODIO_HIJO / 2 + 0.3), hc = Math.min(5, alto * 0.3);
    e.partes.push(P("pantalla", ox, yT - 2 - hc, yT - 2, oz, enX ? 0.3 : 22, enX ? 22 : 0.3, { luz, m: C, texto: n.nombre, rotulo: "pantalla", normal: enX ? [sg, 0] : [0, sg] }));
    edificios.push(e);
  });

  /* 3. Documentos: una manzana por documento. Silueta según el tipo de su grupo, altura según su extensión (por tramos),
        pictograma en la azotea. Un borrador tiene las ventanas apagadas. */
  for (const { nodo, m } of urb.lotes) {
    const n = modelo.get(nodo), luz = luzDe(nodo), forma = FORMA_RECURSO[n.recurso] || "monolito", r = rngDe(nodo, S);
    const [lo, hi] = forma === "archivo" ? [10, 20] : forma === "silos" ? [12, 28] : forma === "nave" ? [8, 16] : [22, 54];
    const t = Math.min(1, Math.log2(1 + (n.datos.tam || 0) / 4000) / 5), h = lo + (hi - lo) * t + r(0, 3);
    const borrador = n.datos.estado === "borrador";
    const partes = RECURSO[forma](m.x, m.z, m.w, m.d, m.isla.elev, h, (borrador ? 0.12 : 0.45) * luz + 0.06, r);
    const e = cerrar({ tipo: "recurso", forma, nodo, isla: m.isla.id, x: m.x, z: m.z, base: m.isla.elev, luz, partes });
    corona(e, luz);
    pictograma(e, n.recurso, luz);
    edificios.push(e);
  }

  /* 4. Relleno ambiental con personalidad por distrito; nunca supera el 60 % del edificio con significado más cercano */
  const significativos = edificios.slice();
  const usados = new Set(urb.manzanas.filter(m => m.usada).map(m => m.gx + "," + m.gz));
  const porClave = new Map(urb.manzanas.map(m => [m.gx + "," + m.gz, m]));
  for (const m of urb.manzanas) {
    const k0 = m.gx + "," + m.gz; if (usados.has(k0)) continue;
    const est = m.isla.datos.estilo || "corporativo", D = DISTRITO[est] || DISTRITO.corporativo;
    const r = rngDe(m.isla.id + k0, S), rnd = r.crudo;
    if (rnd() < D.vacio) { usados.add(k0); continue; }
    let t = elegir(D.tabla, rnd), x = m.x, z = m.z, w = m.w, d = m.d;
    if (t === "megaedificio") {
      const vec = [[1, 0], [0, 1], [1, 1]].map(([a, b]) => porClave.get((m.gx + a) + "," + (m.gz + b)));
      if (vec.every(o => o && o.isla === m.isla && !usados.has(o.gx + "," + o.gz))) { vec.forEach(o => usados.add(o.gx + "," + o.gz)); x += CELL / 2; z += CELL / 2; w = d = CELL + m.w; }
      else t = "monolito";
    }
    usados.add(k0);
    let cerca = null, dc = Infinity; for (const s of significativos) { if (s.isla !== m.isla.id) continue; const dd = Math.hypot(x - s.x, z - s.z); if (dd < dc) { dc = dd; cerca = s; } }
    const prox = Math.exp(-Math.pow(dc / (m.isla.radio * D.racimo), 2));
    let h = D.alturas[0] + (D.alturas[1] - D.alturas[0]) * Math.pow(rnd(), D.curva) * (0.45 + 0.75 * prox) * (1.1 - 0.4 * m.dCentro);
    if (t === "megaedificio") h = Math.max(h, 22);
    const tope = cerca ? 0.6 * cerca.h : D.alturas[1]; h = Math.min(h, tope);
    const luzI = luzDe(m.isla.id), act = r(0.06, 0.32) * luzI;
    const partes = ARQ[t](x, z, w, d, m.isla.elev, Math.max(4, h), act, r);
    edificios.push(cerrar({ tipo: "ambiental", forma: t, nodo: null, isla: m.isla.id, x, z, base: m.isla.elev, luz: luzI, partes, ambiental: true }));
  }

  edificios.forEach((e, i) => { e.id = i; });
  return edificios;
}

function elegir(tabla, rnd) {
  const e = Object.entries(tabla).filter(([, v]) => v > 0), S = e.reduce((a, [, v]) => a + v, 0);
  let x = rnd() * S; for (const [k, v] of e) { x -= v; if (x <= 0) return k; } return e[e.length - 1][0];
}

// Medidas finales: extensión en planta y techo (para tráfico, picking y validación)
export function cerrar(e) {
  let hw = 0, hd = 0, top = 0;
  for (const p of e.partes) {
    const c = Math.abs(Math.cos(p.ry)), s = Math.abs(Math.sin(p.ry));
    hw = Math.max(hw, Math.abs(p.c[0] - e.x) + (p.s[0] * c + p.s[2] * s) / 2);
    hd = Math.max(hd, Math.abs(p.c[2] - e.z) + (p.s[0] * s + p.s[2] * c) / 2);
    top = Math.max(top, p.c[1] + p.s[1] / 2);
  }
  e.hw = hw; e.hd = hd; e.top = top; e.h = top - e.base;
  const solidas = e.partes.filter(p => p.g !== "pantalla" && p.s[0] > 2 && p.s[2] > 2);
  const techo = solidas.reduce((m, p) => (p.c[1] + p.s[1] / 2 > m.c[1] + m.s[1] / 2 ? p : m), solidas[0] || e.partes[0]);
  e.techo = { x: techo.c[0], y: techo.c[1] + techo.s[1] / 2, z: techo.c[2], w: techo.s[0], d: techo.s[2] };
  return e;
}

/* ---------- Señales de los edificios con significado ---------- */
// corona: banda de luz en el borde superior de la pieza más alta (marca de «seleccionable»)
function corona(e, luz) {
  const p = e.partes.filter(q => q.g === "box" && !q.rz && !q.rx && q.s[0] > 3 && q.s[2] > 3).sort((a, b) => (b.c[1] + b.s[1] / 2) - (a.c[1] + a.s[1] / 2))[0];
  if (!p) return;
  const y = p.c[1] + p.s[1] / 2 - 1.2;
  e.partes.push(P("pantalla", p.c[0], y - 0.22, y + 0.22, p.c[2], p.s[0] + 0.24, p.s[2] + 0.24, { ry: p.ry, luz, m: C }));
}
// pantalla de ESTADO.md en la cara sur (+z) del cuerpo más ancho del zócalo (la megapantalla del fuste queda para el nombre)
function cartelEstado(e, nombre, luz) {
  const f = e.partes.filter(p => p.g === "box" && !p.ry && !p.rz && p.s[1] >= 8 && p.s[1] <= 30 && p.s[0] >= 20 && p.c[1] - p.s[1] / 2 >= e.base + 4).sort((a, b) => b.s[0] - a.s[0])[0];
  if (!f) return;
  const z = f.c[2] + f.s[2] / 2 + 0.4, w = Math.min(f.s[0] * 0.7, 20), hh = Math.min(f.s[1] * 0.78, w * 0.42), y = f.c[1];
  e.partes.push(P("pantalla", f.c[0], y - hh / 2, y + hh / 2, z, w, 0.3, { luz, m: C, texto: t("statusScreen", { name: nombre }), rotulo: "pantalla", normal: [0, 1] }));
}
// pictograma de luz en la azotea de un recurso: identifica el tipo desde arriba, sin texto
const PICTO = {
  concepto: [[0, 0, 1.2, 1.2, 0]], herramienta: [[0, 0, 5, 1, 0], [0, 0, 1, 5, 0]], investigacion: [[0, -2, 5, 0.8, 0], [0, 2, 5, 0.8, 0], [-2, 0, 0.8, 5, 0], [2, 0, 0.8, 5, 0]],
  apunte: [[0, -1.6, 5, 0.7, 0], [0, 0, 5, 0.7, 0], [0, 1.6, 3.4, 0.7, 0]], fuente: [[-1, 0, 5, 0.8, 0.6], [1, 0, 5, 0.8, -0.6]], practica: [[-1.8, 0, 0.8, 5, 0], [0, 2.1, 4.4, 0.8, 0]],
  evaluacion: [[0.6, 0, 5.4, 0.8, 0.8], [-1.6, 1, 1.4, 0.8, -0.8]], referencia: [[-1, 0, 0.8, 3, 0], [1, 0, 0.8, 3, 0]], ficha: [[0, 0, 4, 4, 0]], repositorio: [[0, -1, 5, 0.8, 0], [0, 1, 5, 0.8, 0]],
  nota: [[0, 0, 3, 0.8, 0]], documento: [[0, -1.2, 4, 0.7, 0], [0, 1.2, 4, 0.7, 0]], datos: [[-1.5, 0, 0.8, 0.8, 0], [0, 0, 0.8, 0.8, 0], [1.5, 0, 0.8, 0.8, 0]], plantilla: [[0, 0, 4, 0.7, 0], [0, 0, 0.7, 4, 0], [0, 0, 2.6, 2.6, 0.785]], archivado: [[0, 0, 4.4, 0.6, 0]], entrada: [[0, 0, 0.8, 4, 0], [0, 1.6, 2.4, 0.8, 0]], taller: [[0, 0, 3.6, 3.6, 0.785]]
};
function pictograma(e, recurso, luz) {
  const t = e.techo; if (!t) return;
  const k = Math.min(1, Math.min(t.w, t.d) / 6.4);
  for (const [dx, dz, w, d, ry] of PICTO[recurso] || []) e.partes.push(P("pantalla", t.x + dx * k, t.y + 0.15, t.y + 0.45, t.z + dz * k, w * k, d * k, { ry, luz, m: C }));
}
// rótulo vertical con el nombre del núcleo: tótem sobre el podio, del lado de afuera de la isla (la avenida llega por adentro)
function rotuloVertical(e, nombre, h, yTop, luz) {
  const ux = Math.cos(h.ang), uz = Math.sin(h.ang), enX = Math.abs(ux) > Math.abs(uz), sg = enX ? Math.sign(ux) : Math.sign(uz);
  const x = h.x + (enX ? sg * 14 : 0), z = h.z + (enX ? 0 : sg * 14), alto = 30;
  e.partes.push(P("box", x, yTop, yTop + alto, z, 1.2, 1.2, { m: M }));
  e.partes.push(P("pantalla", x + (enX ? sg * 0.75 : 0), yTop + 6, yTop + alto - 1, z + (enX ? 0 : sg * 0.75), enX ? 0.3 : 3.6, enX ? 3.6 : 0.3, { luz, m: C, texto: nombre, rotulo: "vertical", normal: enX ? [sg, 0] : [0, sg] }));
}
// AGENTS.md: mástil de control con plataforma y plato, en una esquina del podio
function antena(out, x, z, y0, h, luz) {
  out.push(P("box", x, y0, y0 + h, z, 1.4, 1.4, { m: M }));
  for (let y = y0 + 8; y < y0 + h - 4; y += 9) out.push(P("box", x, y, y + 0.35, z, 3.2, 0.35, { m: C }), P("box", x, y + 4.5, y + 4.85, z, 0.35, 3.2, { m: C }));
  out.push(P("box", x, y0 + h * 0.62, y0 + h * 0.62 + 1.6, z, 6.5, 6.5, { m: M }));
  out.push(P("cyl", x, y0 + h * 0.62 + 1.6, y0 + h * 0.62 + 2.4, z, 5, 5, { m: C }));
  out.push(P("pantalla", x, y0 + h - 1, y0 + h + 0.4, z, 1.8, 1.8, { luz, m: C }));
}

/* ---------- Núcleos principales: megatorres de tres cuerpos ----------
   Cada función devuelve { partes, antena: [dx, dz, alturaBase] } (dónde va el mástil de AGENTS.md, si corresponde).
   Reglas comunes: zócalo de 44 × 44 (12 de alto) + zócalo superior brutalista con bandas profundas, fuste asimétrico,
   corona estructural, megapantalla vertical con el nombre y filos de luz en las aristas del fuste. */
const zocalo = (out, x, z, y0, act, ancho = 36, alto = 10) => {
  const yP = y0 + ALTO_PODIO_FOCO;
  out.push(P("box", x, y0, yP, z, PODIO_FOCO, PODIO_FOCO, { v: act * 0.5 }), P("box", x, yP, yP + 0.8, z, PODIO_FOCO + 1, PODIO_FOCO + 1, { m: M }));
  out.push(P("box", x, yP + 0.8, yP + 0.8 + alto, z, ancho, ancho, { v: act * 0.6 }));
  for (let y = yP + 3.2; y < yP + alto; y += 3.4) out.push(P("box", x, y, y + 0.7, z, ancho + 1.6, ancho + 1.6, { m: M }));
  return yP + 0.8 + alto;
};
const filos = (out, x, z, w, d, y0, y1, luz) => [[-1, 1], [1, 1]].forEach(([a, b]) => out.push(P("pantalla", x + a * (w / 2 + 0.1), y0, y1, z + b * (d / 2 + 0.1), 0.35, 0.35, { luz })));
const megapantalla = (out, x, y0, y1, z, nombre, luz) => out.push(P("pantalla", x, y0, y1, z, 8, 0.4, { luz, m: C, texto: nombre, rotulo: "vertical", normal: [0, 1] }));
const EMBLEMA = {
  // Index emblem: glass shaft with alternating cantilevers and concrete skin, twin shaft linked by bridges, crown gantry and spire
  indice(x, z, y0, luz, r, nombre) {
    const out = [], act = 0.6 * luz + 0.1, yZ = zocalo(out, x, z, y0, act), top = y0 + 200;
    out.push(P("box", x + 4, yZ, top, z + 2, 20, 20, { m: V, v: act }));
    out.push(P("box", x - 6.9, yZ + 20, y0 + 170, z + 2, 1.8, 16, { m: H, v: act * 0.5 }));                  // piel de hormigón en la cara oeste
    [[0.3, 1], [0.46, -1], [0.62, 1], [0.78, -1]].forEach(([f, s], i) => out.push(P("box", x + 4 + s * 12, y0 + 240 * f, y0 + 240 * f + 13, z + 2 + (i % 2 ? -4 : 4), 12, 14, { v: act, m: i % 2 ? H : V })));
    out.push(P("box", x - 11, yZ, y0 + 150, z - 9, 12, 12, { m: V, v: act }), P("wedge", x - 11, y0 + 150, y0 + 160, z - 9, 12, 12, { ry: Math.PI / 2 }));
    [84, 120].forEach(y => out.push(P("box", x - 3.5, y0 + y, y0 + y + 3.2, z - 4, 9, 4.5, { m: M, v: act })));
    out.push(P("box", x + 4, top, top + 3, z + 2, 23, 23, { m: M, rz: 0.1 }));
    [[-1, -1], [1, 1]].forEach(([a, b]) => out.push(P("box", x + 4 + a * 10.6, top, top + 32, z + 2 + b * 10.6, 1.3, 1.3, { m: C })));
    out.push(P("box", x + 4, top + 30, top + 32, z + 2, 23, 1.3, { m: C, ry: Math.PI / 4 }));
    out.push(P("cyl", x + 4, top + 3, top + 58, z + 2, 1.6, 1.6, { m: C }));
    for (let y = yZ + 16; y < top - 6; y += 18) out.push(P("pantalla", x + 4, y, y + 0.3, z + 2, 20.3, 20.3, { luz: luz * 0.5, m: C }));
    filos(out, x + 4, z + 2, 20, 20, yZ, top, luz);
    megapantalla(out, x + 4, y0 + 66, y0 + 140, z + 2 + 10.6, nombre, luz);
    return { partes: out, antena: [14, -15, yZ - y0] };
  },
  // Twin corporate towers on podium, three bridges, wedge crowns
  gemelas(x, z, y0, luz, r, nombre) {
    const out = [], act = 0.55 * luz + 0.08, yZ = zocalo(out, x, z, y0, act, 38, 8);
    [[-9, 204], [9, 184]].forEach(([dx, h], i) => {
      const zz = z + (i ? -3 : 3);
      out.push(P("box", x + dx, yZ, y0 + h, zz, 14, 16, { m: V, v: act }));
      out.push(P("wedge", x + dx, y0 + h, y0 + h + 12, zz, 14, 16, { ry: i ? Math.PI : 0, m: M }));
      for (let y = yZ + 14; y < y0 + h - 4; y += 20) out.push(P("box", x + dx, y, y + 0.7, zz, 15.4, 17.4, { m: M }));
      filos(out, x + dx, zz, 14, 16, yZ, y0 + h, luz);
    });
    [60, 104, 148].forEach(y => out.push(P("box", x, y0 + y, y0 + y + 3.6, z, 6, 6, { m: M, v: act })));
    megapantalla(out, x - 9, y0 + 56, y0 + 128, z + 3 + 8.4, nombre, luz);
    return { partes: out, antena: null };
  },
  // Support emblem: stepped monolithic archive with cylindrical core and disc; vertical name board
  "archivo-central"(x, z, y0, luz, r, nombre) {
    const out = [], act = 0.5 * luz + 0.08, yP = y0 + ALTO_PODIO_FOCO;
    out.push(P("box", x, y0, yP, z, PODIO_FOCO, PODIO_FOCO, { v: act * 0.5 }), P("box", x, yP, yP + 0.8, z, PODIO_FOCO + 1, PODIO_FOCO + 1, { m: M }));
    [[36, 12], [28, 12], [20, 12]].forEach(([w, h], i) => { const y = yP + 0.8 + i * h; out.push(P("box", x, y, y + h, z, w, w, { v: act }), P("box", x, y + h - 0.8, y + h, z, w + 1.2, w + 1.2, { m: M })); });
    out.push(P("cyl", x, yP + 36.8, y0 + 100, z, 11, 11, { m: V, v: act }), P("cyl", x, y0 + 100, y0 + 102.5, z, 24, 24, { m: M }), P("cyl", x, y0 + 102.5, y0 + 107, z, 8, 8, { m: C }));
    out.push(P("box", x, yP + 0.8, y0 + 92, z + 15, 9, 3, { m: H }));
    megapantalla(out, x, y0 + 40, y0 + 88, z + 16.7, nombre, luz);
    return { partes: out, antena: null };
  },
  // Workshop emblem: sawtooth factory hall, chimneys, control tower with giant screen
  fabrica(x, z, y0, luz, r, nombre) {
    const out = [], act = 0.5 * luz + 0.08, yP = y0 + ALTO_PODIO_FOCO;
    out.push(P("box", x, y0, yP, z, PODIO_FOCO, PODIO_FOCO, { v: act * 0.4 }), P("box", x, yP, yP + 0.8, z, PODIO_FOCO + 1, PODIO_FOCO + 1, { m: M }));
    out.push(P("box", x + 4, yP, yP + 16, z + 4, 30, 26, { m: M, v: act * 0.6 }));
    for (let k = -2; k <= 2; k++) out.push(P("wedge", x + 4 + k * 6, yP + 16, yP + 21, z + 4, 6, 26, { ry: Math.PI / 2, m: M }));
    [[-12, -12, 96], [-4, -15, 84]].forEach(([dx, dz, h]) => out.push(P("cyl", x + dx, yP, y0 + h, z + dz, 4.4, 4.4, { m: H }), P("cyl", x + dx, y0 + h - 5, y0 + h - 4, z + dz, 5.6, 5.6, { m: C })));
    out.push(P("box", x + 12, yP, y0 + 150, z - 12, 12, 12, { m: H, v: act }), P("box", x + 12, y0 + 150, y0 + 160, z - 12, 17, 17, { m: V, v: act }), P("box", x + 12, y0 + 160, y0 + 162, z - 12, 19, 19, { m: M, rz: -0.08 }));
    filos(out, x + 12, z - 12, 12, 12, yP + 22, y0 + 150, luz);
    megapantalla(out, x + 12, y0 + 70, y0 + 140, z - 12 + 6.6, nombre, luz);
    return { partes: out, antena: [-15, 15, ALTO_PODIO_FOCO] };
  },
  // Industrial focus emblem: twin towers with gantry crane
  megagrua(x, z, y0, luz, r, nombre) {
    const o = EMBLEMA.gemelas(x, z, y0, luz, r, nombre);
    o.partes.push(P("box", x, y0 + 190, y0 + 193, z, 60, 4, { m: M }));
    return o;
  }
};

/* ---------- Torres de los núcleos hijos (sobre el podio) ---------- */
const TORRE_HIJO = {
  torre: (x, z, y0, h, act, r) => ARQ.torre(x, z, 18, 18, y0, h, act, r),
  aguja: (x, z, y0, h, act, r) => ARQ.aguja(x, z, 20, 20, y0, Math.max(h, 70), act, r),
  marco: (x, z, y0, h, act, r) => ARQ.marco(x, z, 20, 20, y0, h, act, r),
  campus: (x, z, y0, h, act, r) => [...ARQ.terrazas(x - 3, z, 18, 20, y0, h * 0.7, act, r), P("box", x + 7, y0, y0 + h, z + 6, 8, 8, { m: V, v: act })],
  industrial: (x, z, y0, h, act, r) => [...ARQ.chimenea(x, z, 22, 22, y0, h * 0.8, act, r)],
  // componentes del taller
  fabrica: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 14, z, 24, 22, { m: M, v: act }), ...[-8, 0, 8].map(dx => P("wedge", x + dx, y0 + 14, y0 + 18, z, 8, 22, { ry: Math.PI / 2, m: M })), P("cyl", x + 8, y0, y0 + 44, z - 8, 3.6, 3.6, { m: H })],
  hangar: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 12, z, 26, 24, { m: M, v: act * 0.6 }), P("wedge", x, y0 + 12, y0 + 18, z, 26, 12, { m: M }), P("box", x, y0 + 12, y0 + 18.1, z + 6, 26, 12, { m: M }), P("box", x, y0 + 18.1, y0 + 18.7, z + 6, 26.4, 12.4, { m: C })],
  antena: (x, z, y0, h, act, r) => { const o = []; antena(o, x, z, y0, 70, 1); o.push(P("box", x + 6, y0, y0 + 18, z + 6, 10, 10, { m: V, v: act })); return o; },
  control: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 46, z, 9, 9, { m: H, v: act }), P("box", x, y0 + 46, y0 + 52, z, 16, 16, { m: V, v: act }), P("box", x, y0 + 52, y0 + 53, z, 18, 18, { m: M })],
  registro: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 64, z, 10, 16, { m: H, v: act }), ...[12, 26, 40, 54].map(y => P("box", x, y0 + y, y0 + y + 1, z, 12, 18, { m: M }))],
  deposito: (x, z, y0, h, act, r) => [P("box", x, y0, y0 + 9, z, 24, 20, { m: H, v: act * 0.3 }), P("box", x, y0 + 9, y0 + 9.6, z, 25, 21, { m: M })]
};

/* ---------- Recursos: una silueta por tipo ---------- */
const RECURSO = {
  aguja: (x, z, w, d, y0, h, act, r) => ARQ.aguja(x, z, w, d, y0, h + 18, act, r),
  estructura: (x, z, w, d, y0, h, act, r) => ARQ.marco(x, z, w, d, y0, h, act, r),
  observatorio: (x, z, w, d, y0, h, act, r) => [P("box", x, y0, y0 + h, z, w * 0.62, d * 0.62, { m: H, v: act }), P("cyl", x, y0 + h, y0 + h + 2, z, w * 0.95, w * 0.95, { m: M }), P("cyl", x, y0 + h + 2, y0 + h + 6, z, w * 0.7, w * 0.7, { m: V, v: act }), P("cyl", x, y0 + h + 6, y0 + h + 6.6, z, w * 0.3, w * 0.3, { m: C })],
  terrazas: (x, z, w, d, y0, h, act, r) => ARQ.terrazas(x, z, w, d, y0, h, act, r),
  silos: (x, z, w, d, y0, h, act, r) => [[-0.24, -0.24], [0.24, -0.24], [0, 0.24]].flatMap(([a, b]) => [P("cyl", x + a * w, y0, y0 + h, z + b * d, w * 0.42, w * 0.42, { m: M }), P("cyl", x + a * w, y0 + h, y0 + h + 1.2, z + b * d, w * 0.24, w * 0.24, { m: C })]),
  taller: (x, z, w, d, y0, h, act, r) => [...ARQ.galpon(x, z + d * 0.12, w, d * 0.7, y0, 12, act, r), P("box", x - w * 0.25, y0, y0 + h * 0.8, z - d * 0.3, w * 0.4, d * 0.3, { v: act })],
  monolito: (x, z, w, d, y0, h, act, r) => ARQ.monolito(x, z, w, d, y0, h, act, r),
  archivo: (x, z, w, d, y0, h, act, r) => [P("box", x, y0, y0 + h * 0.6, z, w * 0.96, d * 0.96, { v: act }), P("box", x, y0 + h * 0.6, y0 + h, z, w * 0.7, d * 0.7, { v: act }), P("box", x, y0 + h, y0 + h + 0.5, z, w * 0.74, d * 0.74, { m: M })],
  grua: (x, z, w, d, y0, h, act, r) => [P("box", x, y0, y0 + 8, z, w * 0.9, d * 0.9, { m: M, v: act }), P("box", x - w * 0.3, y0 + 8, y0 + h, z - d * 0.3, 1.6, 1.6, { m: C }), P("box", x, y0 + h - 2, y0 + h, z - d * 0.3, w * 0.95, 1.4, { m: C })],
  nave: (x, z, w, d, y0, h, act, r) => ARQ.galpon(x, z, w, d, y0, Math.min(h, 20), act, r)
};

/* ---------- Arquetipos (de V2) ---------- */
const ARQ = {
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
