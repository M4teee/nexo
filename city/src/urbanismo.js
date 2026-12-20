/* Urbanismo V3: del modelo lógico a islas, plazas, red vial y manzanas. Puro JavaScript, sin three.js.
   Regla: cada vía representa una relación del modelo.
     anillo     → el índice del foco (su portada lista a todos sus hijos)
     avenida    → contención: del anillo del foco a la torre de cada núcleo hijo
     troncal    → relación documentada entre dos focos (megaviaducto con puente sobre el agua)
     secundaria → relación con un espacio de soporte (conexión tubular)
     servicio   → servicios automáticos (ingesta, plantillas)
   Orden: islas → plazas y núcleos → vías → cruces → reservas → recursos → manzanas → calles. */
import { mulberry32, inPoly, catmull, smooth, segIntersect, closestOnSeg, lerp } from "./util.js";

export const CELL = 12, CALLE = 3;
export const NIVEL_ANILLO = 26;                                    // tablero del anillo sobre el zócalo de su isla
export const ANCHO = { anillo: 10, avenida: 7, troncal: 11, secundaria: 7.5, servicio: 6 };
export const ALTO_PODIO_FOCO = 12;
export const R_ANILLO = 40, R_PLAZA_HIJO = 24, PODIO_HIJO = 30, PODIO_FOCO = 44;
export const PENDIENTE_MAX = 0.12;
const PRIORIDAD = { troncal: 5, anillo: 4, secundaria: 3, servicio: 2.5, avenida: 2 };
const MARGEN_VIA = 3, SEPARACION = 8.5, CERCA_EMPALME = 16;

/* Memoria de Nexo (persistente, fuera de las notas): { islas: {id: {centro, radio}}, nucleos: {id: ángulo}, lotes: {ruta: "gx,gz"} }.
   Con memoria, lo que ya existía conserva su lugar; lo nuevo ocupa un lugar libre. Sin memoria, el resultado es igual
   de determinista: la memoria solo aporta estabilidad, nunca es fuente de verdad. */
export const memoriaVacia = () => ({ version: 1, islas: {}, nucleos: {}, lotes: {} });

export function generarUrbanismo(modelo, memoria = memoriaVacia()) {
  const org = modelo.org, rnd = mulberry32(org.semilla);
  const deg = (d) => d * Math.PI / 180;
  memoria.islas = memoria.islas || {}; memoria.nucleos = memoria.nucleos || {}; memoria.lotes = memoria.lotes || {};
  const DISP = org.disposicion || {};

  /* 1. Islas: el radio sale de lo que tienen que alojar (documentos y núcleos), con holgura para crecer sin moverse */
  const islas = [];
  const principal = modelo.islas.find(I => DISP[I.id]?.centro) || modelo.islas[0];
  const radioNecesario = (I) => {
    const n = modelo.get(I.id), nh = n.hijos.filter(h => modelo.get(h).tipo === "nucleo").length;
    const docs = modelo.descendientes(I.id).filter(k => modelo.get(k).tipo === "documento").length;
    const min = I.clase === "foco" ? 150 : I.clase === "taller" ? 140 : 95;
    // área: plaza central + plazas de núcleos + 2,4 manzanas por documento (calles y relleno) + reserva
    const area = Math.PI * (R_ANILLO + 20) ** 2 + nh * Math.PI * (R_PLAZA_HIJO + 8) ** 2 + (docs * 2.4 + 40) * CELL * CELL;
    return Math.max(min, Math.ceil(Math.sqrt(area / (Math.PI * 0.5)) / 10) * 10);
  };
  const R0 = memoria.islas[principal.id]?.radio || Math.ceil(radioNecesario(principal) * 1.15 / 10) * 10;
  for (const I of modelo.islas) {
    const d = DISP[I.id] || { rumbo: (hashTexto(I.id) % 360), gap: 150, elev: 2, rug: 0.12 }, R = radioNecesario(I), mem = memoria.islas[I.id];
    let centro = [0, 0], radio = R, fija = false;
    if (mem) { centro = mem.centro; radio = mem.radio >= R ? mem.radio : Math.ceil(R * 1.2 / 10) * 10; fija = true; }
    else {
      radio = Math.ceil(R * 1.15 / 10) * 10;   // holgura: la isla crece solo cuando se queda sin lugar
      if (I !== principal) { const L = R0 + radio + d.gap; centro = [Math.cos(deg(d.rumbo)) * L, Math.sin(deg(d.rumbo)) * L]; }
    }
    const isla = crearIsla({ id: I.id, nombre: I.nombre, centro, radio, elevacion: d.elev ?? 2, rugosidad: d.rug ?? 0.12, datos: I, semillaForma: (hashTexto(I.id) ^ org.semilla) >>> 0 }, null);
    isla.fija = fija && mem.radio === radio; islas.push(isla);
  }
  // separación mínima entre costas: se mueve la isla nueva o la que creció; las fijas no se mueven entre sí
  for (let it = 0; it < 30; it++) for (const A of islas) for (const B of islas) {
    if (A === B || A.datos === principal || A.fija) continue;
    const dx = A.centro[0] - B.centro[0], dz = A.centro[1] - B.centro[1], L = Math.hypot(dx, dz) || 1, min = (A.radio + B.radio) * 1.12 + 80;
    if (L < min) { const f = (min - L) / L; A.centro = [A.centro[0] + dx * f, A.centro[1] + dz * f]; Object.assign(A, crearIsla({ ...A.src, centro: A.centro }, mulberry32(A.semilla))); }
  }
  // centros en unidades enteras: la isla recordada es idéntica a la calculada (sin diferencias de redondeo en sus bordes)
  islas.forEach((I, k) => { const c = I.centro.map(Math.round); if (c[0] !== I.centro[0] || c[1] !== I.centro[1]) islas[k] = Object.assign(crearIsla({ ...I.src, centro: c }, mulberry32(I.semilla)), { fija: I.fija }); });
  for (const I of islas) memoria.islas[I.id] = { centro: I.centro.slice(), radio: I.radio };
  const isla = Object.fromEntries(islas.map(i => [i.id, i]));
  const suelo = (x, z) => { for (const i of islas) if (inPoly(x, z, i.costa)) return i.elev; return 0; };

  const aristas = [];
  const arista = (o) => { aristas.push(o); return o; };

  /* 2. Relaciones entre islas presentes. Recorrido en planta: recto, o con un desvío por el agua si pasaría sobre otra isla */
  const rels = org.relaciones.filter(r => isla[r.de] && isla[r.a]);
  const trazado = new Map();
  for (const r of rels) {
    const A = isla[r.de], B = isla[r.a], pts = [A.centro, B.centro];
    for (let it = 0; it < 3; it++) {
      let peor = null;
      for (const C of islas) {
        if (C === A || C === B) continue;
        for (let k = 0; k < pts.length - 1; k++) {
          const [qx, qz] = closestOnSeg(C.centro[0], C.centro[1], pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]), dd = Math.hypot(qx - C.centro[0], qz - C.centro[1]);
          if (dd < C.radio * 1.15 + 30 && (!peor || dd < peor.dd)) peor = { C, k, qx, qz, dd };
        }
      }
      if (!peor) break;
      const { C, k, qx, qz } = peor, vx = qx - C.centro[0], vz = qz - C.centro[1], L = Math.hypot(vx, vz) || 1, sx = L > 1 ? vx / L : -(pts[k + 1][1] - pts[k][1]), sz = L > 1 ? vz / L : pts[k + 1][0] - pts[k][0];
      const S = Math.hypot(sx, sz) || 1, dist = C.radio * 1.3 + 50;
      pts.splice(k + 1, 0, [C.centro[0] + sx / S * dist, C.centro[1] + sz / S * dist]);
    }
    trazado.set(r.id, pts);
  }
  const rumbos = new Map(islas.map(I => [I.id, []]));
  for (const r of rels) { const p = trazado.get(r.id), n = p.length; rumbos.get(r.de).push(Math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])); rumbos.get(r.a).push(Math.atan2(p[n - 2][1] - p[n - 1][1], p[n - 2][0] - p[n - 1][0])); }

  /* 3. Por isla: anillo del índice y avenidas a cada núcleo. Los ángulos de los núcleos se recuerdan; uno nuevo ocupa el
        hueco angular más grande, lejos de las vías entre islas */
  const plazas = [], hubs = [];
  for (const I of islas) {
    const y = I.elev + NIVEL_ANILLO, n = modelo.get(I.id);
    const hijos = n.hijos.filter(h => modelo.get(h).tipo === "nucleo");
    I.gruposSueltos = n.hijos.filter(h => modelo.get(h).tipo === "recurso");
    I.conAnillo = hijos.length > 0;
    I.plaza = { x: I.centro[0], z: I.centro[1], r: I.conAnillo ? R_ANILLO + ANCHO.anillo / 2 + 6 : PODIO_FOCO * 0.71 + 6 };
    plazas.push(I.plaza);
    if (hijos.length) {
      const circ = Array.from({ length: 36 }, (_, i) => { const a = i / 36 * Math.PI * 2; return [I.centro[0] + Math.cos(a) * R_ANILLO, y, I.centro[1] + Math.sin(a) * R_ANILLO]; });
      arista({ id: `anillo:${I.id}`, clase: "anillo", nodo: I.id, desde: I.id, hasta: I.id, cerrado: true, path: catmull(circ, 3, true), isla: I.id,
        nombre: `Anillo índice · ${I.nombre}`, detalle: `La portada de ${I.nombre} indexa a sus ${hijos.length} ${plural(n.datos.tipoHijo || "núcleo")}` });
    }
    const angulos = asignarAngulos(hijos, memoria.nucleos, rumbos.get(I.id));
    const rHub = I.radio * 0.58;
    hijos.forEach((hid, k) => {
      const a = angulos[k], ux = Math.cos(a), uz = Math.sin(a);
      const hub = { id: hid, isla: I, x: I.centro[0] + ux * rHub, z: I.centro[1] + uz * rHub, ang: a };
      const largo = rHub - PODIO_HIJO / 2 - 1 - R_ANILLO;
      hub.alto = Math.max(14, NIVEL_ANILLO - largo * 0.045); // altura del podio = llegada de la avenida
      hubs.push(hub); plazas.push({ x: hub.x, z: hub.z, r: R_PLAZA_HIJO });
      const p0 = [I.centro[0] + ux * R_ANILLO, y, I.centro[1] + uz * R_ANILLO];
      const p1 = [hub.x - ux * (PODIO_HIJO / 2 + 0.6), I.elev + hub.alto + 0.1, hub.z - uz * (PODIO_HIJO / 2 + 0.6)];
      const px = -uz, pz = ux, curva = (k % 2 ? 1 : -1) * Math.min(9, largo * 0.09);
      const ctrl = [p0, [lerp(p0[0], p1[0], 0.33) + px * curva, y, lerp(p0[2], p1[2], 0.33) + pz * curva], [lerp(p0[0], p1[0], 0.7) + px * curva * 0.5, p1[1], lerp(p0[2], p1[2], 0.7) + pz * curva * 0.5], p1];
      arista({ id: `avenida:${hid}`, clase: "avenida", nodo: hid, desde: I.id, hasta: hid, path: perfil(catmull(ctrl, 2.5), y, p1[1], 0.12, 0.88), isla: I.id, terminal: hid,
        nombre: `Avenida a ${modelo.get(hid).nombre}`, detalle: `Contención: ${modelo.get(hid).nombre} pertenece a ${I.nombre}` });
    });
  }

  /* 4. Vías entre islas: troncales (focos), secundarias (soporte) y de servicio; arco sobre el agua */
  // la vía sale del anillo por el hueco entre núcleos más cercano a su rumbo, cruza la isla por un corredor (sin
  // edificios debajo) y recién en la costa gira hacia su destino
  // cada vía usa un hueco distinto (dos vías por el mismo corredor se cruzarían en paralelo); en islas sin núcleos,
  // las salidas se separan al menos 35°
  const usadas = new Map();
  const salida = (I, deseado) => {
    const angs = hubs.filter(h => h.isla === I).map(h => h.ang), ocup = usadas.get(I.id) || []; usadas.set(I.id, ocup);
    let cands;
    if (angs.length) {
      const a = angs.map(x => ((x % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)).sort((p, q) => p - q); cands = [];
      for (let i = 0; i < a.length; i++) { const b2 = i + 1 < a.length ? a[i + 1] : a[0] + 2 * Math.PI; cands.push(a[i] + (b2 - a[i]) / 2); }
    } else cands = Array.from({ length: 12 }, (_, i) => deseado + (i % 2 ? 1 : -1) * Math.ceil(i / 2) * 0.62);
    cands.sort((p, q) => angDist(p, deseado) - angDist(q, deseado));
    const elegido = cands.find(c => ocup.every(o => angDist(o, c) > 0.6)) ?? cands[0];
    ocup.push(elegido); return elegido;
  };
  for (const r of rels) {
    const A = isla[r.de], B = isla[r.a], pts = trazado.get(r.id), n0 = pts.length;
    const aA = salida(A, Math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])), aB = salida(B, Math.atan2(pts[n0 - 2][1] - pts[n0 - 1][1], pts[n0 - 2][0] - pts[n0 - 1][0]));
    const dirA = [Math.cos(aA), Math.sin(aA)], dirB = [Math.cos(aB), Math.sin(aB)];
    const radA = A.conAnillo ? R_ANILLO : PODIO_FOCO / 2 + 0.6, radB = B.conAnillo ? R_ANILLO : PODIO_FOCO / 2 + 0.6;
    const yA = A.elev + (A.conAnillo ? NIVEL_ANILLO : ALTO_PODIO_FOCO + 0.1), yB = B.elev + (B.conAnillo ? NIVEL_ANILLO : ALTO_PODIO_FOCO + 0.1);
    const P = (I, d, k) => [I.centro[0] + d[0] * k, 0, I.centro[1] + d[1] * k];
    const ctrl = [P(A, dirA, radA), P(A, dirA, (radA + A.radio) / 2), P(A, dirA, A.radio * 1.12), ...pts.slice(1, -1).map(p => [p[0], 0, p[1]]), P(B, dirB, B.radio * 1.12), P(B, dirB, (radB + B.radio) / 2), P(B, dirB, radB)];
    const plano = catmull(ctrl, 3);
    const s = [0]; for (let i = 1; i < plano.length; i++) s.push(s[i - 1] + Math.hypot(plano[i][0] - plano[i - 1][0], plano[i][2] - plano[i - 1][2]));
    const D = s[s.length - 1], arco = Math.max(0, Math.min(r.nivel === "troncal" ? 14 : 8, (0.09 * D - 1.6 * Math.abs(yB - yA)) / Math.PI));
    const path = plano.map((p, i) => { const t = s[i] / D; return [p[0], lerp(yA, yB, smooth(t)) + arco * Math.pow(Math.sin(Math.PI * t), 2), p[2]]; });
    arista({ id: `rel:${r.id}`, clase: r.nivel, nodo: `rel:${r.id}`, desde: A.id, hasta: B.id, path, nombre: r.nombre, detalle: `${r.campo} · ${r.detalle}` });
  }

  resolverCruces(aristas);
  // limitador de pendiente para las vías entre islas: solo eleva el tablero (nunca reduce la separación de un cruce)
  for (const e of aristas) {
    if (e.cerrado || e.clase === "avenida") continue;
    const P = e.path, k = PENDIENTE_MAX * 0.88, ds = (i, j) => Math.hypot(P[i][0] - P[j][0], P[i][2] - P[j][2]);
    for (let it = 0; it < 3; it++) {
      for (let i = 2; i < P.length - 1; i++) P[i][1] = Math.max(P[i][1], P[i - 1][1] - k * ds(i, i - 1));
      for (let i = P.length - 3; i > 0; i--) P[i][1] = Math.max(P[i][1], P[i + 1][1] - k * ds(i, i + 1));
    }
  }

  /* 5. Reservas: plazas, corredores bajo las vías (sin edificios: solo calle) */
  const HC = 16, hash = new Map();
  for (const e of aristas) {
    const M = ANCHO[e.clase] / 2 + 7, P = e.path, n = P.length - (e.cerrado ? 0 : 1);
    for (let i = 0; i < n; i++) { const p = P[i], q = P[(i + 1) % P.length];
      for (let gx = Math.floor((Math.min(p[0], q[0]) - M) / HC); gx <= Math.floor((Math.max(p[0], q[0]) + M) / HC); gx++) for (let gz = Math.floor((Math.min(p[2], q[2]) - M) / HC); gz <= Math.floor((Math.max(p[2], q[2]) + M) / HC); gz++) { const k = gx + "," + gz; if (!hash.has(k)) hash.set(k, []); hash.get(k).push([e, p, q]); } }
  }
  const bajoVia = (x, z, margen = MARGEN_VIA) => (hash.get(Math.floor(x / HC) + "," + Math.floor(z / HC)) || []).some(([e, p, q]) => { const [qx, qz] = closestOnSeg(x, z, p[0], p[2], q[0], q[2]); return Math.hypot(qx - x, qz - z) < ANCHO[e.clase] / 2 + margen; });
  const enPlaza = (x, z) => plazas.some(p => Math.hypot(x - p.x, z - p.z) < p.r);
  const limite = (x, z) => (enPlaza(x, z) || bajoVia(x, z)) ? 0 : Infinity;
  const reservado = (x, z) => limite(x, z) === 0;

  /* 6. Manzanas: grilla única por isla; libres = no tocan plazas ni corredores */
  const manzanas = [];
  for (const I of islas) {
    const interior = I.forma(0.9, 64), w = CELL - CALLE;
    const xs = interior.map(p => p[0]), zs = interior.map(p => p[1]);
    for (let gx = Math.floor(Math.min(...xs) / CELL); gx * CELL < Math.max(...xs); gx++) for (let gz = Math.floor(Math.min(...zs) / CELL); gz * CELL < Math.max(...zs); gz++) {
      const x0 = gx * CELL + CALLE / 2, z0 = gz * CELL + CALLE / 2, cx = x0 + w / 2, cz = z0 + w / 2;
      if (![[x0, z0], [x0 + w, z0], [x0, z0 + w], [x0 + w, z0 + w]].every(([a, c]) => inPoly(a, c, interior))) continue;
      let libre = true;
      for (const fa of [0, 0.5, 1]) for (const fc of [0, 0.5, 1]) if (reservado(x0 - 0.6 + fa * (w + 1.2), z0 - 0.6 + fc * (w + 1.2))) libre = false;
      if (!libre) continue;
      manzanas.push({ gx, gz, x: cx, z: cz, w, d: w, isla: I, usada: false, dCentro: Math.hypot(cx - I.centro[0], cz - I.centro[1]) / I.radio });
    }
  }

  /* 7. Documentos: una manzana por documento, agrupados por tipo alrededor de su núcleo (o del centro de la isla).
        Primero se respetan los lugares recordados; después, cada documento nuevo toma la manzana libre más cercana al
        ancla de su grupo. Agregar o quitar un documento no mueve a los demás. */
  const lotes = [], porClave = new Map(manzanas.map(m => [m.gx + "," + m.gz, m]));
  const pendientes = [];
  const anclas = [];
  const grupoAncla = (gid, ax, az, cx, cz, dmin) => { for (const did of modelo.get(gid).hijos) pendientes.push({ did, gid, ax, az, cx, cz, dmin }); anclas.push({ gid, ax, az }); };
  for (const h of hubs) {
    const gr = modelo.get(h.id).hijos, n = gr.length, paso = Math.min(0.75, 2.6 / Math.max(1, n));
    gr.forEach((gid, k) => {
      const a = h.ang + (k - (n - 1) / 2) * paso, docs = modelo.get(gid).hijos.length, r = R_PLAZA_HIJO + 12 + 5 * Math.sqrt(docs);
      grupoAncla(gid, h.x + Math.cos(a) * r, h.z + Math.sin(a) * r, h.x, h.z, R_PLAZA_HIJO + 2);
    });
  }
  for (const I of islas) {
    const n = I.gruposSueltos.length; if (!n) continue;
    const ocupados = hubs.filter(h => h.isla === I).map(h => h.ang);
    I.gruposSueltos.forEach((gid, k) => {
      const a = ocupados.length ? mayorHueco(ocupados.concat(anclas.filter(x => modelo.get(x.gid).isla === I.id).map(x => Math.atan2(x.az - I.centro[1], x.ax - I.centro[0])))) : (k / n) * Math.PI * 2 + 0.4;
      const docs = modelo.get(gid).hijos.length, r = I.plaza.r + 14 + 5 * Math.sqrt(docs);
      grupoAncla(gid, I.centro[0] + Math.cos(a) * r, I.centro[1] + Math.sin(a) * r, I.centro[0], I.centro[1], I.plaza.r + 2);
    });
  }
  const tomar = (q) => {
    const m0 = memoria.lotes[q.did] && porClave.get(memoria.lotes[q.did]);
    if (m0 && !m0.usada && m0.isla.id === modelo.get(q.did).isla) { m0.usada = true; return m0; }
    return null;
  };
  const sinLugar = [];
  for (const q of pendientes) { const m = tomar(q); if (m) lotes.push({ nodo: q.did, m }); else sinLugar.push(q); }
  for (const q of sinLugar) {
    const I = isla[modelo.get(q.did).isla]; let mejor = null, md = Infinity;
    for (const m of manzanas) { if (m.isla !== I || m.usada) continue; const dc = Math.hypot(m.x - q.cx, m.z - q.cz); if (dc < q.dmin) continue; const d = Math.hypot(m.x - q.ax, m.z - q.az); if (d < md) { md = d; mejor = m; } }
    if (!mejor) continue;
    mejor.usada = true; lotes.push({ nodo: q.did, m: mejor }); memoria.lotes[q.did] = mejor.gx + "," + mejor.gz;
  }
  // la memoria olvida los documentos que ya no existen
  for (const k of Object.keys(memoria.lotes)) if (!modelo.get(k)) delete memoria.lotes[k];
  const sinManzana = pendientes.filter(q => !lotes.some(l => l.nodo === q.did)).map(q => q.did);

  /* 8. Calles a nivel: grilla recortada por la avenida costera y las plazas */
  const calles = [];
  for (const I of islas) {
    const costera = I.forma(0.93, 64); I.costera = costera;
    const holes = plazas.filter(p => inPoly(p.x, p.z, I.costa)).map(p => [p.x - p.r * 0.72, p.x + p.r * 0.72, p.z - p.r * 0.72, p.z + p.r * 0.72]);
    const xs = costera.map(p => p[0]), zs = costera.map(p => p[1]);
    for (let k = Math.ceil(Math.min(...xs) / CELL); k * CELL <= Math.max(...xs); k++) tramos(costera, true, k * CELL).forEach(iv => cortar(iv, holes.filter(r => k * CELL > r[0] && k * CELL < r[1]).map(r => [r[2], r[3]])).forEach(([a, b]) => calles.push([[k * CELL, I.elev, a], [k * CELL, I.elev, b]])));
    for (let k = Math.ceil(Math.min(...zs) / CELL); k * CELL <= Math.max(...zs); k++) tramos(costera, false, k * CELL).forEach(iv => cortar(iv, holes.filter(r => k * CELL > r[2] && k * CELL < r[3]).map(r => [r[0], r[1]])).forEach(([a, b]) => calles.push([[a, I.elev, k * CELL], [b, I.elev, k * CELL]])));
  }

  const sop = soportes(aristas, suelo, islas, hubs);
  const caja = islas.reduce((c, I) => [Math.min(c[0], I.centro[0] - I.radio * 1.2), Math.min(c[1], I.centro[1] - I.radio * 1.2), Math.max(c[2], I.centro[0] + I.radio * 1.2), Math.max(c[3], I.centro[1] + I.radio * 1.2)], [Infinity, Infinity, -Infinity, -Infinity]);
  return { islas, isla, hubs, plazas, aristas, manzanas, lotes, sinManzana, calles, suelo, limite, reservado, bajoVia, caja, memoria, ...sop };
}


/* ---------- Soportes de las vías (lógica pura: el render los dibuja y la validación los controla) ----------
   pilares  · sobre tierra: fuste único cada ~16 unidades con capitel; sobre el agua: pila doble cada ~44 (troncal) o ~30
   marcos   · troncales sobre el agua: anillo hexagonal que abraza el tablero (megaestructura, sin pilonos ni cables)
   costillas· secundarias y de servicio: arcos cada 6 unidades que forman un tubo abierto sobre el tablero */
export const VIGA = 2.4;
function soportes(aristas, suelo, islas, hubs) {
  const pilares = [], marcos = [], costillas = [], carteles = [];
  const FORMA_PILAR = { anillo: "cil", avenida: "t", troncal: "cuchilla", secundaria: "t", servicio: "t" };
  const enIsla = (x, z) => islas.some(I => inPoly(x, z, I.paseo));
  const junto = (x, z, m) => hubs.some(h => Math.abs(x - h.x) < PODIO_HIJO / 2 + m && Math.abs(z - h.z) < PODIO_HIJO / 2 + m) || islas.some(I => Math.abs(x - I.centro[0]) < PODIO_FOCO / 2 + m && Math.abs(z - I.centro[1]) < PODIO_FOCO / 2 + m);
  for (const e of aristas) {
    const P = e.path, w = ANCHO[e.clase], n = P.length;
    const s = [0]; for (let i = 1; i < n; i++) s.push(s[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]));
    const L = s[n - 1], tang = (i) => { const a = P[Math.max(0, i - 1)], b = P[Math.min(n - 1, i + 1)], l = Math.hypot(b[0] - a[0], b[2] - a[2]) || 1; return [(b[0] - a[0]) / l, (b[2] - a[2]) / l]; };
    let proxTierra = 8, proxAgua = 20, proxCostilla = 10;
    for (let i = 0; i < n; i++) {
      const p = P[i], [tx, tz] = tang(i), ry = -Math.atan2(tz, tx), agua = !enIsla(p[0], p[2]);
      const cerca = !e.cerrado && (s[i] < 6 || L - s[i] < 6);
      if (!agua && s[i] >= proxTierra && !cerca && !junto(p[0], p[2], 3.5)) {
        proxTierra = s[i] + (e.clase === "anillo" ? 14 : 16);
        const g = suelo(p[0], p[2]), alto = p[1] - VIGA - g;
        if (alto > 2.5) {
          const forma = FORMA_PILAR[e.clase], a = e.clase === "troncal" || e.clase === "anillo" ? 2.6 : 1.8;
          pilares.push({ p: [p[0], g + alto / 2, p[2]], s: forma === "cuchilla" ? [5.5, alto, 1.4] : [a, alto, a], ry, arista: e.id, forma });
          if (forma !== "cil") pilares.push({ p: [p[0], p[1] - VIGA - 0.5, p[2]], s: [1.8, 1, w * 0.6], ry, arista: e.id, capitel: true });
        }
      }
      if (agua && s[i] >= proxAgua && !cerca) {
        const paso = e.clase === "troncal" ? 44 : 30; proxAgua = s[i] + paso;
        const lx = -tz, lz = tx, sep = e.clase === "troncal" ? w / 2 + 2.2 : 0, base = -0.4;
        if (e.clase === "troncal") {
          const R = w / 2 + 3.4, yc = p[1] + 1.2, fondo = yc - R * Math.cos(Math.PI / 6);
          marcos.push({ c: [p[0], yc, p[2]], t: [tx, 0, tz], l: [lx, 0, lz], r: R, arista: e.id });
          [-1, 1].forEach(k => pilares.push({ p: [p[0] + lx * k * sep, (base + fondo) / 2, p[2] + lz * k * sep], s: [5.5, fondo - base, 1.4], ry, arista: e.id, pila: true }));
        } else {
          const alto = p[1] - VIGA - base;
          pilares.push({ p: [p[0], base + alto / 2, p[2]], s: [2.2, alto, 2.2], ry, arista: e.id, pila: true });
          pilares.push({ p: [p[0], p[1] - VIGA - 0.5, p[2]], s: [2.2, 1, w * 0.7], ry, arista: e.id, capitel: true });
        }
      }
      if ((e.clase === "secundaria" || e.clase === "servicio") && s[i] >= proxCostilla && s[i] > 10 && L - s[i] > 10) {
        proxCostilla = s[i] + 6;
        costillas.push({ c: [p[0], p[1] + 1, p[2]], t: [tx, 0, tz], l: [-tz, 0, tx], r: w / 2 + 0.8, arista: e.id });
      }
    }
  }
  /* Intercambiadores avenida–anillo: ensanche del tablero en la unión (losa sobre tres columnas) y pórtico con el
     nombre del núcleo al que lleva la avenida. El recorrido de las vías no cambia. */
  for (const e of aristas.filter(a => a.clase === "avenida")) {
    const P = e.path, w = ANCHO.avenida; let s = 0, i6 = 0, i12 = 0;
    for (let i = 1; i < P.length; i++) { s += Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]); if (!i6 && s >= 6) i6 = i; if (!i12 && s >= 13) { i12 = i; break; } }
    if (!i6 || !i12) continue;
    const a = P[i6], tx0 = P[i6 + 1][0] - P[i6 - 1][0], tz0 = P[i6 + 1][2] - P[i6 - 1][2], L = Math.hypot(tx0, tz0) || 1, tx = tx0 / L, tz = tz0 / L, lx = -tz, lz = tx, ry = -Math.atan2(tz, tx);
    const g = suelo(a[0], a[2]), yLosa = a[1] - 0.8;
    pilares.push({ p: [a[0], yLosa, a[2]], s: [14, 1.5, w + 6], ry, arista: e.id, losa: true });
    for (const k of [-1, 0, 1]) { const x = a[0] + lx * k * (w / 2 + 1.6), z = a[2] + lz * k * (w / 2 + 1.6), alto = yLosa - 0.75 - g; if (alto > 2) pilares.push({ p: [x, g + alto / 2, z], s: [1.6, alto, 1.6], ry, arista: e.id, forma: "cil" }); }
    const b = P[i12], alto = 8.5;
    for (const k of [-1, 1]) pilares.push({ p: [b[0] + lx * k * (w / 2 + 0.7), b[1] + alto / 2, b[2] + lz * k * (w / 2 + 0.7)], s: [0.7, alto, 0.7], ry, arista: e.id, portico: true });
    pilares.push({ p: [b[0], b[1] + alto, b[2]], s: [1.1, 1.1, w + 2.4], ry, arista: e.id, portico: true });
    carteles.push({ c: [b[0] - tx * 0.6, b[1] + alto - 2.2, b[2] - tz * 0.6], w: w - 0.4, h: 2.6, normal: [-tx, -tz], texto: e.nombre.replace(/^Avenida a /, ""), arista: e.id });
  }
  return { pilares, marcos, costillas, carteles };
}

/* ---------- Auxiliares ---------- */
function angDist(a, b) { let d = Math.abs(a - b) % (Math.PI * 2); return d > Math.PI ? Math.PI * 2 - d : d; }
const plural = (s) => ({ "área": "áreas", materia: "materias", proyecto: "proyectos", componente: "componentes", "base curricular": "bases curriculares" }[s] || s + "s");
function hashTexto(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function norm2(x, z) { const L = Math.hypot(x, z) || 1; return [x / L, z / L]; }
// centro del hueco angular más grande entre los ángulos dados
function mayorHueco(angs) {
  const a = angs.map(x => ((x % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)).sort((p, q) => p - q);
  if (!a.length) return 0; let mejor = 0, gap = -1;
  for (let i = 0; i < a.length; i++) { const b = i + 1 < a.length ? a[i + 1] : a[0] + 2 * Math.PI, g = b - a[i]; if (g > gap) { gap = g; mejor = a[i] + g / 2; } }
  return mejor;
}
/* Ángulos de los núcleos de una isla: los recordados se respetan; sin memoria, reparto uniforme lejos de las vías;
   un núcleo nuevo ocupa el hueco más grande. Escribe la memoria. */
function asignarAngulos(ids, mem, rumbos) {
  const conocidos = ids.filter(id => typeof mem[id] === "number");
  if (!conocidos.length) {
    const n = ids.length; let mejor = 0, mejorD = -1;
    for (let s = 0; s < 72; s++) { const fase = s / 72 * (Math.PI * 2 / Math.max(1, n)); const d = Math.min(Infinity, ...Array.from({ length: n }, (_, k) => fase + k * Math.PI * 2 / n).flatMap(a => rumbos.map(b => angDist(a, b)))); if (d > mejorD + 1e-6) { mejorD = d; mejor = fase; } }
    ids.forEach((id, k) => { mem[id] = mejor + k * Math.PI * 2 / n; });
  } else {
    const usados = conocidos.map(id => mem[id]).concat(rumbos);
    for (const id of ids) if (typeof mem[id] !== "number") { mem[id] = mayorHueco(usados); usados.push(mem[id]); }
  }
  return ids.map(id => mem[id]);
}
function perfil(path, y0, y1, a, b) {
  const s = [0]; for (let i = 1; i < path.length; i++) s.push(s[i - 1] + Math.hypot(path[i][0] - path[i - 1][0], path[i][2] - path[i - 1][2]));
  const L = s[s.length - 1]; return path.map((p, i) => [p[0], y0 + (y1 - y0) * smooth((s[i] / L - a) / (b - a)), p[2]]);
}
export function masCercano(e, x, z) {
  let best = { d: Infinity, y: 0 }; const P = e.path, n = P.length - (e.cerrado ? 0 : 1);
  for (let i = 0; i < n; i++) { const a = P[i], b = P[(i + 1) % P.length]; const [qx, qz, t] = closestOnSeg(x, z, a[0], a[2], b[0], b[2]); const d = Math.hypot(qx - x, qz - z); if (d < best.d) best = { d, y: lerp(a[1], b[1], t) }; }
  return best;
}
function crearIsla(r, rnd) {
  const semilla = r.semillaForma ?? Math.floor(rnd() * 1e9);   // con semillaForma, la forma no depende del orden de creación
  const g = mulberry32(semilla), ph = [g() * 6.283, g() * 6.283, g() * 6.283];
  const k = (a) => 1 + r.rugosidad * (0.55 * Math.sin(2 * a + ph[0]) + 0.3 * Math.sin(3 * a + ph[1]) + 0.15 * Math.sin(5 * a + ph[2]));
  const forma = (escala, n) => Array.from({ length: n }, (_, i) => { const a = i / n * Math.PI * 2; return [r.centro[0] + Math.cos(a) * r.radio * k(a) * escala, r.centro[1] + Math.sin(a) * r.radio * k(a) * escala]; });
  return { id: r.id, nombre: r.nombre, centro: r.centro, radio: r.radio, elev: r.elevacion, datos: r.datos, forma, costa: forma(1, 72), paseo: forma(1.05, 72), src: r, semilla };
}
function tramos(poly, vertical, c) {
  const v = [];
  for (let i = 0; i < poly.length; i++) {
    const [x1, z1] = poly[i], [x2, z2] = poly[(i + 1) % poly.length];
    const a1 = vertical ? x1 : z1, a2 = vertical ? x2 : z2, b1 = vertical ? z1 : x1, b2 = vertical ? z2 : x2;
    if ((a1 <= c && a2 > c) || (a2 <= c && a1 > c)) v.push(b1 + (c - a1) * (b2 - b1) / (a2 - a1));
  }
  v.sort((p, q) => p - q);
  const out = []; for (let i = 0; i + 1 < v.length; i += 2) out.push([v[i], v[i + 1]]); return out;
}
function cortar(iv, holes) { return holes.reduce((acc, [h0, h1]) => acc.flatMap(([a, b]) => (h1 <= a || h0 >= b) ? [[a, b]] : [[a, h0], [h1, b]].filter(([p, q]) => q - p > 2)), [iv]); }

/* Cruces (de V2): si dos vías se cruzan en planta con menos de SEPARACION de altura, la de menor jerarquía
   pasa por encima con una transición larga. Se repite hasta que no queden. */
function resolverCruces(aristas) {
  for (let iter = 0; iter < 5; iter++) {
    let cambios = 0;
    for (let i = 0; i < aristas.length; i++) for (let j = i + 1; j < aristas.length; j++) {
      const A = aristas[i], B = aristas[j];
      for (const [ia, ib] of crucesEntre(A, B)) {
        if (cruceEnEmpalme(A, B, ia, ib)) continue;
        const ha = A.path[ia][1], hb = B.path[ib][1];
        if (Math.abs(ha - hb) >= SEPARACION) continue;
        // sube la de menor jerarquía; si el cruce queda cerca de su extremo (no tendría lugar para subir), sube la otra
        let subeA = PRIORIDAD[A.clase] <= PRIORIDAD[B.clase];
        const lejos = (E, k) => { if (E.cerrado) return Infinity; let s = 0, u = 0; for (let i = 1; i <= k; i++) s += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); for (let i = k + 1; i < E.path.length; i++) u += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); return Math.min(s, u); };
        const la = lejos(A, ia), lb = lejos(B, ib);
        if (subeA && la < 110 && lb > la) subeA = false; else if (!subeA && lb < 110 && la > lb) subeA = true;
        const [mover, k, ho] = subeA ? [A, ia, hb] : [B, ib, ha];
        const delta = ho + SEPARACION + 0.5 - mover.path[k][1];
        let acc = 0; const s0 = []; mover.path.forEach((p, n) => { if (n) acc += Math.hypot(p[0] - mover.path[n - 1][0], p[2] - mover.path[n - 1][2]); s0.push(acc); });
        const sig = mover.clase === "avenida" ? 40 : 80;   // las vías largas entre islas suben con una transición más larga
        mover.path.forEach((p, n) => { const d = Math.abs(s0[n] - s0[k]); p[1] += delta * Math.exp(-(d * d) / (2 * sig * sig)); });
        cambios++;
      }
    }
    if (!cambios) break;
  }
}
export function cruceEnEmpalme(A, B, ia, ib) {
  const comparten = A.desde === B.desde || A.desde === B.hasta || A.hasta === B.desde || A.hasta === B.hasta || A.nodo === B.desde || B.nodo === A.desde;
  if (!comparten) return false;
  const dExt = (E, k) => { if (E.cerrado) return Infinity; let s = 0; for (let i = 1; i <= k; i++) s += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); let t = 0; for (let i = k + 1; i < E.path.length; i++) t += Math.hypot(E.path[i][0] - E.path[i - 1][0], E.path[i][2] - E.path[i - 1][2]); return Math.min(s, t); };
  return dExt(A, ia) < CERCA_EMPALME || dExt(B, ib) < CERCA_EMPALME;
}
export function crucesEntre(A, B) {
  const out = [], na = A.path.length - (A.cerrado ? 0 : 1), nb = B.path.length - (B.cerrado ? 0 : 1);
  for (let i = 0; i < na; i++) for (let j = 0; j < nb; j++) {
    const p = A.path[i], q = A.path[(i + 1) % A.path.length], r = B.path[j], s = B.path[(j + 1) % B.path.length];
    if (Math.max(p[0], q[0]) < Math.min(r[0], s[0]) || Math.max(r[0], s[0]) < Math.min(p[0], q[0]) || Math.max(p[2], q[2]) < Math.min(r[2], s[2]) || Math.max(r[2], s[2]) < Math.min(p[2], q[2])) continue;
    const hit = segIntersect(p, q, r, s);
    if (hit) out.push([hit[0] < 0.5 ? i : (i + 1) % A.path.length, hit[1] < 0.5 ? j : (j + 1) % B.path.length]);
  }
  return out;
}
