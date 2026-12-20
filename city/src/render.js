/* Representación V3 con three.js. Solo dibuja lo que modelo, urbanismo, arquitectura y tráfico ya decidieron.
   Presupuesto: edificios en 3 InstancedMesh + pantallas; rótulos con textura propia (pocos); una malla por vía;
   pilares, marcos y costillas instanciados; vehículos en 5 InstancedMesh. Sin sombras en tiempo real ni postproceso.
   Fachadas: el patrón de ventanas se promedia cuando una ventana ocupa menos de ~3 píxeles (sin ruido a distancia). */
import * as THREE from "three";
import { ANCHO } from "./urbanismo.js";
import { estadoEn, estadoAmbiental, ESCALA_VEHICULO } from "./trafico.js";

const COLOR = { fondo: 0x1b1c1d, agua: 0x151617, isla: 0x27282a, paseo: 0x202122, via: 0x323335, luz: 0xe4e4e4 };
const MAT_COLOR = [0x3b3c3e, 0x2b2d30, 0x46494d, 0x8c8c8c]; // hormigón, metal, vidrio, claro
export const NIVEL_RESALTE = { sel: 2.1, padre: 1.65, hijo: 1.45, rel: 1.32 };

export function crearEscena(host, urb, edificios, trafico, opciones = {}) {
  const renderer = opciones.renderer || new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.domElement.className = "gl";
  host.prepend(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(COLOR.fondo);
  scene.fog = new THREE.Fog(COLOR.fondo, 1300, 3600);
  const camera = new THREE.PerspectiveCamera(34, 1, 2, 9000);
  scene.add(new THREE.HemisphereLight(0xd9dbdd, 0x151515, 0.9));
  const sol = new THREE.DirectionalLight(0xffffff, 1.15); sol.position.set(-260, 420, 180); scene.add(sol);
  const agua = new THREE.Mesh(new THREE.PlaneGeometry(12000, 12000), new THREE.MeshLambertMaterial({ color: COLOR.agua }));
  agua.rotation.x = -Math.PI / 2; agua.position.y = -0.4; scene.add(agua);

  construirIslas(scene, urb);
  const vias = construirVias(scene, urb);
  const ed = construirEdificios(scene, edificios);
  const vh = construirVehiculos(scene, trafico, opciones.ambiental || []);

  const lineas = new THREE.Group(); scene.add(lineas);
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), v3 = new THREE.Vector3();
  const vista = { target: [0, 0, 0], r: 600, theta: 0, phi: 0.9, ox: 0.5, w: 1, h: 1 };
  const ojo = [0, 0, 0];
  let ratioMax = 1.5;

  function aplicarCamara() {
    const { target: t, r, theta, phi } = vista;
    ojo[0] = t[0] + r * Math.sin(phi) * Math.sin(theta); ojo[1] = t[1] + r * Math.cos(phi); ojo[2] = t[2] + r * Math.sin(phi) * Math.cos(theta);
    // colisión: la cámara nunca queda dentro de un edificio ni bajo el suelo
    if (opciones.alturaMinima) ojo[1] = Math.max(ojo[1], opciones.alturaMinima(ojo[0], ojo[2]));
    camera.position.set(ojo[0], ojo[1], ojo[2]);
    camera.lookAt(t[0], t[1], t[2]);
    camera.setViewOffset(vista.w, vista.h, -(vista.ox - 0.5) * vista.w, 0, vista.w, vista.h);
    camera.updateMatrixWorld();
  }
  function rayo(x, y) { ndc.set(x / vista.w * 2 - 1, -(y / vista.h) * 2 + 1); ray.setFromCamera(ndc, camera); return ray; }

  return {
    renderer, scene, camera, vista, ojo,
    resize(w, h) { vista.w = w; vista.h = h; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); },
    calidad(alta) { renderer.setPixelRatio(alta ? Math.min(devicePixelRatio || 1, ratioMax) : 0.75); renderer.setSize(vista.w, vista.h, false); },
    calidadMaxima(r) { ratioMax = r; this.calidad(true); },
    traficoAmbiental(v) { vh.ambiental(v); },
    dibujar(t) { aplicarCamara(); vh.actualizar(t, ojo); renderer.render(scene, camera); },
    proyectar(p) { v3.set(p[0], p[1], p[2]).project(camera); if (v3.z > 1) return null; return [(v3.x + 1) / 2 * vista.w, (1 - v3.y) / 2 * vista.h]; },
    distancia(p) { return Math.hypot(p[0] - ojo[0], p[1] - ojo[1], p[2] - ojo[2]); },
    // punto del plano horizontal y = altura bajo el cursor (para acercar hacia el cursor)
    puntoEnPlano(x, y, altura) { const r = rayo(x, y), d = r.ray.direction, o = r.ray.origin; if (Math.abs(d.y) < 1e-4) return null; const k = (altura - o.y) / d.y; return k > 0 ? [o.x + d.x * k, altura, o.z + d.z * k] : null; },
    tocar(x, y) {
      rayo(x, y);
      const hits = ray.intersectObjects([...vh.mallas, ...ed.mallas, ...ed.rotulos, ...vias.mallas], false);
      for (const h of hits) {
        const u = h.object.userData;
        if (u.vehiculos) return { tipo: "vehiculo", v: trafico[h.instanceId] };
        if (u.edificio !== undefined) return { tipo: "edificio", e: edificios[u.edificio] };
        if (u.dueno) { const k = u.dueno[h.instanceId]; if (k >= 0) { const e = edificios[k]; return { tipo: e.ambiental ? "ambiental" : "edificio", e }; } }
        if (u.rangos) { const r = u.rangos.find(([a, b]) => h.faceIndex >= a && h.faceIndex < b); if (r) return { tipo: "via", a: r[2] }; }
      }
      return null;
    },
    /* niveles: Map(id de edificio → "sel" | "padre" | "hijo" | "rel"); vacío = sin selección (nada se atenúa) */
    resaltar(niveles, vias_, vehiculos_) { ed.resaltar(niveles); vias.resaltar(vias_ || new Map()); vh.resaltar(vehiculos_ || new Set(), niveles.size > 0); },
    rutas(segs, opc = {}) {
      lineas.clear(); if (!segs || !segs.length) return;
      const pos = []; segs.forEach(([a, b]) => pos.push(...a, ...b));
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      const m = opc.punteada ? new THREE.LineDashedMaterial({ color: 0xffffff, dashSize: 4, gapSize: 3, transparent: true, opacity: opc.opacidad ?? 0.9 }) : new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: opc.opacidad ?? 0.95 });
      const l = new THREE.LineSegments(g, m); if (opc.punteada) l.computeLineDistances(); lineas.add(l);
    },
    /* libera la GPU al cerrar la vista o al regenerar la ciudad (si no, Obsidian acumula memoria) */
    destruir() {
      scene.traverse(o => {
        if (o.geometry) o.geometry.dispose();
        const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : [];
        ms.forEach(m => { if (m.map) m.map.dispose(); m.dispose(); });
      });
      renderer.dispose(); renderer.forceContextLoss?.(); renderer.domElement.remove();
    },
    estadisticas() { return { llamadas: renderer.info.render.calls, triangulos: renderer.info.render.triangles, instancias: ed.total, rotulos: ed.rotulos.length }; }
  };
}

/* ---------- Islas: zócalo, paseo costero, muro, avenida costera, plazas y calles ---------- */
function construirIslas(scene, urb) {
  const mIsla = new THREE.MeshLambertMaterial({ color: COLOR.isla }), mPaseo = new THREE.MeshLambertMaterial({ color: COLOR.paseo });
  const lCosta = new THREE.LineBasicMaterial({ color: 0xc4c4c4 }), lCalle = new THREE.LineBasicMaterial({ color: 0x77797b }), lBorde = new THREE.LineBasicMaterial({ color: 0xa9a9a9 });
  for (const I of urb.islas) {
    const zocalo = extruirPlanta(I.costa, I.elev + 1.5); zocalo.translate(0, -1.5, 0); scene.add(new THREE.Mesh(zocalo, mIsla));
    const paseo = extruirPlanta(I.paseo, I.elev * 0.45 + 1.5); paseo.translate(0, -1.5, 0); scene.add(new THREE.Mesh(paseo, mPaseo));
    scene.add(linea(I.costa.map(([x, z]) => [x, I.elev + 0.06, z]), lCosta, true));
    scene.add(linea(I.paseo.map(([x, z]) => [x, I.elev * 0.45 + 0.06, z]), lBorde, true));
    const cost = I.costera.map(([x, z]) => [x, I.elev + 0.05, z]);
    scene.add(new THREE.Mesh(cinta(cost, 5, true), new THREE.MeshLambertMaterial({ color: 0x343537, side: THREE.DoubleSide })));
  }
  // plazas: anillo claro a nivel de suelo alrededor de cada torre con significado
  for (const p of urb.plazas) { const I = urb.islas.find(i => Math.hypot(i.centro[0] - p.x, i.centro[1] - p.z) < i.radio * 1.1); const y = (I ? I.elev : 0) + 0.08; scene.add(linea(Array.from({ length: 48 }, (_, i) => { const a = i / 48 * Math.PI * 2; return [p.x + Math.cos(a) * (p.r - 2), y, p.z + Math.sin(a) * (p.r - 2)]; }), lBorde, true)); }
  const pos = []; urb.calles.forEach(([a, b]) => pos.push(a[0], a[1] + 0.07, a[2], b[0], b[1] + 0.07, b[2]));
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  scene.add(new THREE.LineSegments(g, lCalle));
}

/* ---------- Vías: sección por clase, luz propia por vía (para resaltar), pilares, marcos y costillas ---------- */
function seccion(w, clase) {
  if (clase === "troncal") return [[-w / 2, 1.2], [-w / 2, -0.8], [-w * 0.3, -0.8], [-w * 0.22, -3.2], [w * 0.22, -3.2], [w * 0.3, -0.8], [w / 2, -0.8], [w / 2, 1.2], [w / 2 - 0.4, 1.2], [w / 2 - 0.4, 0.05], [0.25, 0.05], [0.25, 0.7], [-0.25, 0.7], [-0.25, 0.05], [-w / 2 + 0.4, 0.05], [-w / 2 + 0.4, 1.2]];
  if (clase === "secundaria" || clase === "servicio") return [[-w / 2, 0.6], [-w / 2, -0.5], [-w * 0.25, -1.6], [w * 0.25, -1.6], [w / 2, -0.5], [w / 2, 0.6], [w / 2 - 0.3, 0.6], [w / 2 - 0.3, 0.05], [-w / 2 + 0.3, 0.05], [-w / 2 + 0.3, 0.6]];
  const v = clase === "anillo" ? 2.6 : 1.8;
  return [[-w / 2, 1.0], [-w / 2, -0.7], [-w * 0.27, -0.7], [-w * 0.2, -v], [w * 0.2, -v], [w * 0.27, -0.7], [w / 2, -0.7], [w / 2, 1.0], [w / 2 - 0.35, 1.0], [w / 2 - 0.35, 0.05], [-w / 2 + 0.35, 0.05], [-w / 2 + 0.35, 1.0]];
}
/* Vías V4: tableros de todas las vías en UNA malla (color por cara: superficie, laterales y cara inferior oscura),
   luces en UNA malla con color por vértice (el resaltado reescribe el rango de cada vía), carriles marcados según
   jerarquía (troncal 4, anillo 3, avenida 2), franja de luz en la cara inferior para leer los niveles desde arriba. */
const CARRILES = { troncal: 4, anillo: 3, avenida: 2, secundaria: 1, servicio: 1 };
function construirVias(scene, urb) {
  const tab = { pos: [], col: [], idx: [] }, luz = { pos: [], col: [], idx: [] }, rangos = [], luces = new Map();
  const cSup = new THREE.Color(0x3a3b3e), cLat = new THREE.Color(0x2c2d30), cInf = new THREE.Color(0x17181a);
  const agregar = (dst, g, color) => {
    const base = dst.pos.length / 3, a = g.attributes.position.array, n = g.attributes.normal?.array, ix = g.index.array;
    for (let k = 0; k < a.length; k += 3) {
      dst.pos.push(a[k], a[k + 1], a[k + 2]);
      const c = typeof color === "function" ? color(n ? n[k + 1] : 1) : color; dst.col.push(c.r, c.g, c.b);
    }
    for (const v of ix) dst.idx.push(base + v);
    return [base, dst.pos.length / 3];
  };
  for (const e of urb.aristas) {
    const w = ANCHO[e.clase], path = e.path, alto = e.clase === "troncal" ? 1.25 : e.clase === "secundaria" || e.clase === "servicio" ? 0.65 : 1.05;
    const g = extruirSeccion(path, seccion(w, e.clase), e.cerrado);
    const t0 = tab.idx.length / 3; agregar(tab, g, (ny) => ny > 0.5 ? cSup : ny < -0.5 ? cInf : cLat); rangos.push([t0, tab.idx.length / 3, e]);
    const geos = [cinta(desplazar(path, w / 2 - 0.2, alto, e.cerrado), 0.16, e.cerrado), cinta(desplazar(path, -w / 2 + 0.2, alto, e.cerrado), 0.16, e.cerrado)];
    const prof = e.clase === "troncal" ? -3.25 : e.clase === "anillo" ? -2.65 : e.clase === "avenida" ? -1.85 : -1.65;
    geos.push(cinta(desplazar(path, 0, prof, e.cerrado), e.clase === "troncal" ? 1.2 : 0.6, e.cerrado));   // franja inferior
    const v0 = luz.pos.length / 3; geos.forEach(gg => { gg.computeVertexNormals(); agregar(luz, gg, new THREE.Color(COLOR.luz)); }); luces.set(e.id, [v0, luz.pos.length / 3]);
  }
  const malla = (d, mat) => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(d.pos, 3)); g.setAttribute("color", new THREE.Float32BufferAttribute(d.col, 3)); g.setIndex(d.idx); g.computeVertexNormals(); return new THREE.Mesh(g, mat); };
  const mTab = malla(tab, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })); mTab.userData.rangos = rangos; scene.add(mTab);
  const mLuz = malla(luz, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide })); scene.add(mLuz);
  // carriles: líneas discontinuas entre carriles, en una sola malla
  const marcas = [];
  for (const e of urb.aristas) { const n = CARRILES[e.clase] || 1, w = ANCHO[e.clase] - 1.2; for (let k = 1; k < n; k++) { const lat = -w / 2 + w * k / n; marcas.push(discontinua(desplazar(e.path, lat, 0.08, e.cerrado), 0.2, e.clase === "troncal" ? 4 : 3, 4)); } }
  if (marcas.length) { const pos = marcas.flatMap(g => [...g.attributes.position.array]); const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); scene.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x8a8a8a, side: THREE.DoubleSide }))); }
  // pilares por forma: caja (T con capitel, cuchilla, losas y pórticos) y cilindro (anillo e intercambiadores)
  const cajas = urb.pilares.filter(p => p.forma !== "cil"), cils = urb.pilares.filter(p => p.forma === "cil");
  scene.add(instancias(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: 0x2e2f31 }), cajas.map(p => ({ p: p.p, s: p.s, ry: p.ry }))));
  scene.add(instancias(new THREE.CylinderGeometry(0.5, 0.5, 1, 14), new THREE.MeshLambertMaterial({ color: 0x323336 }), cils.map(p => ({ p: p.p, s: p.s, ry: p.ry }))));
  // carteles de los pórticos (nombre del núcleo al que lleva cada avenida)
  urb.carteles.forEach(c => { const m = new THREE.Mesh(new THREE.PlaneGeometry(c.w, c.h), new THREE.MeshBasicMaterial({ map: texturaTexto(c.texto, false, 1, c.w / c.h), side: THREE.DoubleSide })); m.position.set(...c.c); m.rotation.y = Math.atan2(c.normal[0], c.normal[1]); scene.add(m); });
  // marcos hexagonales (troncal sobre el agua) y costillas (secundarias)
  const seg = (m, R, a0, a1, grosor, prof) => {
    const c = new THREE.Vector3(...m.c), l = new THREE.Vector3(...m.l), up = new THREE.Vector3(0, 1, 0), t = new THREE.Vector3(...m.t);
    const pa = c.clone().addScaledVector(l, Math.cos(a0) * R).addScaledVector(up, Math.sin(a0) * R), pb = c.clone().addScaledVector(l, Math.cos(a1) * R).addScaledVector(up, Math.sin(a1) * R);
    const dir = pb.clone().sub(pa), len = dir.length(); dir.normalize();
    const rad = new THREE.Vector3().crossVectors(t, dir).normalize();
    return { pos: pa.add(pb).multiplyScalar(0.5), ejes: [dir.multiplyScalar(len + grosor * 0.6), rad.multiplyScalar(grosor), t.clone().multiplyScalar(prof)] };
  };
  const hex = [], hexLuz = [], cost = [];
  for (const m of urb.marcos) for (let k = 0; k < 6; k++) { const a0 = k * Math.PI / 3, a1 = a0 + Math.PI / 3; hex.push(seg(m, m.r, a0, a1, 1.3, 2.6)); hexLuz.push(seg(m, m.r - 0.9, a0, a1, 0.22, 0.5)); }
  for (const m of urb.costillas) for (let k = 0; k < 5; k++) { const a0 = k * Math.PI / 5, a1 = a0 + Math.PI / 5; cost.push(seg(m, m.r, a0, a1, 0.45, 0.6)); }
  scene.add(instanciasEjes(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: 0x4a4c50 }), hex));
  scene.add(instanciasEjes(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ color: 0xdedede }), hexLuz));
  scene.add(instanciasEjes(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: 0x5c5e62 }), cost));
  const colLuz = mLuz.geometry.attributes.color, base = new THREE.Color(COLOR.luz), on = new THREE.Color(0xffffff), off = new THREE.Color(0x4a4a4a);
  return {
    mallas: [mTab],
    resaltar(niveles) {
      const activo = niveles.size > 0;
      for (const [id, [a, b]] of luces) { const c = niveles.get(id) ? on : activo ? off : base; for (let v = a; v < b; v++) colLuz.setXYZ(v, c.r, c.g, c.b); }
      colLuz.needsUpdate = true;
    }
  };
}
function marcos(path, cerrado) {
  return path.map((p, i) => {
    const a = path[cerrado ? (i - 1 + path.length) % path.length : Math.max(0, i - 1)], b = path[cerrado ? (i + 1) % path.length : Math.min(path.length - 1, i + 1)];
    let lx = -(b[2] - a[2]), lz = b[0] - a[0]; const L = Math.hypot(lx, lz) || 1; return [lx / L, lz / L];
  });
}
function extruirSeccion(path, perfil, cerrado) {
  const L = marcos(path, cerrado), pos = [], idx = [], n = path.length, m = perfil.length;
  for (let k = 0; k < m; k++) {
    const [a1, b1] = perfil[k], [a2, b2] = perfil[(k + 1) % m], base = pos.length / 3;
    for (let i = 0; i < n; i++) { const p = path[i], [lx, lz] = L[i]; pos.push(p[0] + lx * a1, p[1] + b1, p[2] + lz * a1, p[0] + lx * a2, p[1] + b2, p[2] + lz * a2); }
    const segs = cerrado ? n : n - 1;
    for (let i = 0; i < segs; i++) { const j = (i + 1) % n, A = base + i * 2, B = base + j * 2; idx.push(A, B, A + 1, B, B + 1, A + 1); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
function desplazar(path, lat, dy = 0, cerrado = false) { const L = marcos(path, cerrado); return path.map((p, i) => [p[0] + L[i][0] * lat, p[1] + dy, p[2] + L[i][1] * lat]); }
function cinta(path, w, cerrado) { return extruirSeccion(path, [[-w / 2, 0], [w / 2, 0]], cerrado); }
function discontinua(path, w, largo, hueco) {
  const pos = [], L = marcos(path, false); let acc = 0, on = true, lim = largo;
  for (let i = 0; i < path.length - 1; i++) {
    const p = path[i], q = path[i + 1], d = Math.hypot(q[0] - p[0], q[2] - p[2]); acc += d;
    if (acc > lim) { on = !on; lim += on ? largo : hueco; }
    if (!on) continue;
    const [lx, lz] = L[i], h = w / 2;
    pos.push(p[0] - lx * h, p[1], p[2] - lz * h, q[0] - lx * h, q[1], q[2] - lz * h, p[0] + lx * h, p[1], p[2] + lz * h, q[0] - lx * h, q[1], q[2] - lz * h, q[0] + lx * h, q[1], q[2] + lz * h, p[0] + lx * h, p[1], p[2] + lz * h);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); return g;
}
function extruirPlanta(poly, alto) {
  const s = new THREE.Shape(poly.map(([x, z]) => new THREE.Vector2(x, -z)));
  const g = new THREE.ExtrudeGeometry(s, { depth: alto, bevelEnabled: false, curveSegments: 1 }); g.rotateX(-Math.PI / 2); return g;
}
function linea(pts, mat, cerrada) { const g = new THREE.BufferGeometry().setFromPoints(pts.map(p => new THREE.Vector3(...p))); return cerrada ? new THREE.LineLoop(g, mat) : new THREE.Line(g, mat); }
function instancias(geo, mat, lista) {
  const m = new THREE.InstancedMesh(geo, mat, Math.max(1, lista.length)), o = new THREE.Object3D();
  lista.forEach((it, i) => { o.position.set(...it.p); o.rotation.set(0, it.ry || 0, 0); o.scale.set(...it.s); o.updateMatrix(); m.setMatrixAt(i, o.matrix); });
  m.count = lista.length; m.instanceMatrix.needsUpdate = true; return m;
}
function instanciasEjes(geo, mat, lista) {
  const m = new THREE.InstancedMesh(geo, mat, Math.max(1, lista.length)), M4 = new THREE.Matrix4();
  lista.forEach((it, i) => { M4.makeBasis(...it.ejes); M4.setPosition(it.pos); m.setMatrixAt(i, M4); });
  m.count = lista.length; m.instanceMatrix.needsUpdate = true; return m;
}

/* ---------- Edificios: instancias + shader de fachadas con promedio a distancia ---------- */
function geometriaCuna() {
  const A = [-0.5, -0.5, -0.5], B = [0.5, -0.5, -0.5], C = [0.5, -0.5, 0.5], D = [-0.5, -0.5, 0.5], E = [-0.5, 0.5, 0.5], F = [0.5, 0.5, 0.5];
  const tris = [A, B, C, A, C, D, D, C, F, D, F, E, A, F, B, A, E, F, A, D, E, B, F, C];
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(tris.flat(), 3)); g.computeVertexNormals(); return g;
}
function materialEdificio() {
  const m = new THREE.MeshLambertMaterial({ color: 0xffffff });
  m.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nattribute float aAct;\nattribute float aSeed;\nattribute float aMat;\nvarying float vAct;\nvarying float vSeed;\nvarying float vMat;\nvarying vec3 vWPos;\nvarying vec3 vNw;")
      .replace("#include <begin_vertex>", `#include <begin_vertex>
        vec4 wpN = vec4(transformed, 1.0);
        mat3 nm = mat3(modelMatrix);
        #ifdef USE_INSTANCING
          wpN = instanceMatrix * wpN; nm = nm * mat3(instanceMatrix);
        #endif
        vWPos = (modelMatrix * wpN).xyz; vNw = normalize(nm * objectNormal); vAct = aAct; vSeed = aSeed; vMat = aMat;`);
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying float vAct;\nvarying float vSeed;\nvarying float vMat;\nvarying vec3 vWPos;\nvarying vec3 vNw;")
      .replace("#include <color_fragment>", `#include <color_fragment>
        diffuseColor.rgb *= 0.55 + 0.45 * smoothstep(0.0, 60.0, vWPos.y);`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        /* Fachada según el material de la pieza (V4):
           hormigón (0) = paneles grandes con aberturas chicas · metal (1) = costillas verticales, casi ciego ·
           vidrio (2) = muro cortina encendido por bloques de 4 pisos · claro (3) = liso.
           A distancia (fwidth) el patrón se reemplaza por su promedio y por franjas cada 4 pisos: sin ruido. */
        vec2 fv = abs(vNw.x) > 0.5 ? vec2(vWPos.z, vWPos.y) : vec2(vWPos.x, vWPos.y);
        vec2 modulo = vMat < 0.5 ? vec2(5.6, 7.2) : (vMat < 1.5 ? vec2(0.9, 3.6) : vec2(1.8, 3.6));
        vec2 gv = fv / modulo;
        vec2 fw = fwidth(gv);
        float lejos = smoothstep(0.16, 0.42, max(fw.x, fw.y));
        if (vAct > 0.001 && abs(vNw.y) < 0.4 && vMat < 2.5) {
          vec2 cell = floor(gv), fr = fract(gv);
          float win = 0.0, cobertura = 0.0, sombra = 0.7;
          vec2 bloque = cell;
          if (vMat < 0.5) { win = step(0.3, fr.x) * step(fr.x, 0.7) * step(0.42, fr.y) * step(fr.y, 0.74); cobertura = 0.4 * 0.32; sombra = 0.55; }
          else if (vMat < 1.5) { float c = step(0.82, fr.x); diffuseColor.rgb *= mix(1.0, 0.72, c * (1.0 - lejos)); win = step(0.985, fract(sin(dot(cell, vec2(3.1, 7.7)) + vSeed) * 917.3)) * step(0.3, fr.y) * step(fr.y, 0.7); cobertura = 0.004; }
          else { win = step(0.05, fr.x) * step(0.1, fr.y) * step(fr.y, 0.94); cobertura = 0.95 * 0.84; sombra = 0.82; bloque = vec2(floor(cell.x / 3.0), floor(cell.y / 4.0)); }
          float h = fract(sin(dot(bloque + vec2(vSeed, vSeed * 1.7), vec2(12.9898, 78.233))) * 43758.5453);
          float on = step(h, vAct * 0.85);
          vec3 tono = mix(vec3(1.0, 0.95, 0.86), vec3(0.88, 0.92, 1.0), step(0.62, fract(h * 7.31)));
          float marco = mix(win, cobertura, lejos);
          float luz = mix(win * on, cobertura * vAct * 0.85, lejos);
          float banda = lejos * (1.0 - step(0.06, fract(fv.y / 14.4))) * (vMat > 1.5 ? 0.6 : 0.35);
          diffuseColor.rgb *= mix(1.0, sombra, marco);
          totalEmissiveRadiance += tono * (luz * 0.6 + banda * vAct * 0.5);
        }`);
  };
  return m;
}
function construirEdificios(scene, edificios) {
  const geos = { box: new THREE.BoxGeometry(1, 1, 1), wedge: geometriaCuna(), cyl: new THREE.CylinderGeometry(0.5, 0.5, 1, 12) };
  const mat = materialEdificio(), grupos = { box: [], wedge: [], cyl: [], pantalla: [] }, rotulos = [];
  edificios.forEach((e, k) => e.partes.forEach(p => { if (p.rotulo) rotulos.push({ p, k }); grupos[p.g].push({ p, k }); }));
  const mallas = [], col = new THREE.Color(), o = new THREE.Object3D(), base = new Map();
  let total = 0;
  for (const g of ["box", "wedge", "cyl", "pantalla"]) {
    const lista = grupos[g]; if (!lista.length) continue;
    const geo = (g === "pantalla" ? geos.box : geos[g]).clone();
    const act = new Float32Array(lista.length), seed = new Float32Array(lista.length), mats = new Float32Array(lista.length);
    const m = new THREE.InstancedMesh(geo, g === "pantalla" ? new THREE.MeshBasicMaterial({ color: 0xffffff }) : mat, lista.length);
    lista.forEach(({ p, k }, i) => {
      const e = edificios[k];
      o.position.set(...p.c); o.rotation.set(p.rx, p.ry, p.rz); o.scale.set(...p.s); o.updateMatrix(); m.setMatrixAt(i, o.matrix);
      if (g === "pantalla") { const v = 0.2 + 0.72 * (p.luz ?? 1); col.setRGB(v, v, v); }
      else { col.setHex(MAT_COLOR[p.m]); col.offsetHSL(0, 0, ((k * 37 + i) % 7 - 3) * 0.006); col.multiplyScalar((e.ambiental ? 0.8 : 1) * (0.72 + 0.28 * (e.luz ?? 1))); }
      m.setColorAt(i, col); act[i] = g === "pantalla" ? 0 : p.v; seed[i] = (k * 13.37 + i) % 97; mats[i] = p.m ?? 0;
    });
    geo.setAttribute("aAct", new THREE.InstancedBufferAttribute(act, 1)); geo.setAttribute("aSeed", new THREE.InstancedBufferAttribute(seed, 1)); geo.setAttribute("aMat", new THREE.InstancedBufferAttribute(mats, 1));
    m.userData.dueno = lista.map(x => x.k);
    base.set(m, m.instanceColor.array.slice());
    scene.add(m); mallas.push(m); total += lista.length;
  }
  // rótulos con texto (nombres de núcleos y pantallas de ESTADO.md): textura propia, frente a la cara exterior
  const mRot = rotulos.map(({ p, k }) => {
    const vertical = p.rotulo === "vertical", ancho = Math.max(p.s[0], p.s[2]), alto = p.s[1];
    const tex = texturaTexto(p.texto, vertical, p.luz ?? 1, ancho / alto);
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(ancho * 0.94, alto * 0.96), new THREE.MeshBasicMaterial({ map: tex }));
    const [nx, nz] = p.normal || [0, 1];
    mesh.position.set(p.c[0] + nx * 0.17, p.c[1], p.c[2] + nz * 0.17); mesh.rotation.y = Math.atan2(nx, nz);
    mesh.userData.edificio = k; scene.add(mesh); return mesh;
  });
  return {
    mallas, rotulos: mRot, total,
    resaltar(niveles) {
      const activo = niveles.size > 0;
      for (const m of mallas) {
        const orig = base.get(m), arr = m.instanceColor.array, dim = m.material.isMeshBasicMaterial ? 0.45 : 0.5;
        m.userData.dueno.forEach((k, i) => { const n = niveles.get(k), f = n ? NIVEL_RESALTE[n] : activo ? dim : 1; arr[i * 3] = Math.min(1, orig[i * 3] * f); arr[i * 3 + 1] = Math.min(1, orig[i * 3 + 1] * f); arr[i * 3 + 2] = Math.min(1, orig[i * 3 + 2] * f); });
        m.instanceColor.needsUpdate = true;
      }
      mRot.forEach(r => { const n = niveles.get(r.userData.edificio); r.material.color.setScalar(n ? 1 : activo ? 0.4 : 1); });
    }
  };
}
function texturaTexto(texto, vertical, luz, aspecto) {
  const c = document.createElement("canvas"), W = vertical ? 512 : 1024, H = vertical ? Math.round(512 / Math.max(0.05, aspecto)) : Math.round(1024 / aspecto);
  c.width = vertical ? 128 : W; c.height = vertical ? Math.min(1024, H / 4) : Math.min(512, H);
  const g = c.getContext("2d"), v = Math.round(20 + 210 * luz);
  g.fillStyle = "#0b0b0b"; g.fillRect(0, 0, c.width, c.height);
  g.strokeStyle = `rgb(${v},${v},${v})`; g.lineWidth = 4; g.strokeRect(6, 6, c.width - 12, c.height - 12);
  g.fillStyle = `rgb(${v},${v},${v})`; g.shadowColor = `rgba(255,255,255,${0.5 * luz})`; g.shadowBlur = 14;
  g.textAlign = "center"; g.textBaseline = "middle";
  const txt = String(texto).toUpperCase();
  if (vertical) {
    g.save(); g.translate(c.width / 2, c.height / 2); g.rotate(-Math.PI / 2);
    let fs = 74; g.font = `500 ${fs}px "IBM Plex Mono", ui-monospace, monospace`;
    while (g.measureText(txt).width > c.height - 50 && fs > 20) { fs -= 4; g.font = `500 ${fs}px "IBM Plex Mono", ui-monospace, monospace`; }
    g.fillText(txt, 0, 4); g.restore();
  } else {
    let fs = 64; g.font = `500 ${fs}px "IBM Plex Mono", ui-monospace, monospace`;
    while (g.measureText(txt).width > c.width - 80 && fs > 18) { fs -= 4; g.font = `500 ${fs}px "IBM Plex Mono", ui-monospace, monospace`; }
    g.fillText(txt, c.width / 2, c.height / 2);
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}

/* ---------- Vehículos: casco en cuña con propulsores, a escala legible, y baliza que crece con la distancia ---------- */
function unir(geos) {
  const pos = [], nor = [];
  for (let g of geos) { g = g.index ? g.toNonIndexed() : g; if (!g.attributes.normal) g.computeVertexNormals(); pos.push(...g.attributes.position.array); nor.push(...g.attributes.normal.array); }
  const out = new THREE.BufferGeometry(); out.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); out.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); return out;
}
/* Tres modelos (V4): interceptor = cuña con dos propulsores; carguero = casco largo con contenedor;
   utilitario = casco con cuatro góndolas de propulsión. Misma cabina y luces: se reconocen como familia. */
function casco(modelo = "interceptor") {
  const s = new THREE.Shape([[3.4, 0], [2.2, 0.95], [-1.4, 1.25], [-2.9, 1.05], [-3.2, 0], [-2.9, -1.05], [-1.4, -1.25], [2.2, -0.95]].map(([x, z]) => new THREE.Vector2(x, z)));
  const g = new THREE.ExtrudeGeometry(s, { depth: 0.55, bevelEnabled: true, bevelThickness: 0.22, bevelSize: 0.2, bevelSegments: 2, curveSegments: 1 });
  g.rotateX(-Math.PI / 2); g.translate(0, -0.28, 0);
  const tob = (z, x = -1.9) => { const c = new THREE.CylinderGeometry(0.34, 0.4, 1.9, 10); c.rotateZ(Math.PI / 2); c.translate(x, -0.05, z); return c; };
  if (modelo === "carguero") { g.scale(1.3, 1.1, 1); const cont = new THREE.BoxGeometry(3.6, 1.3, 1.9); cont.translate(-1.2, 0.85, 0); return unir([g, tob(1.15, -2.6), tob(-1.15, -2.6), cont]); }
  if (modelo === "utilitario") { const pods = [[1.6, 1.45], [1.6, -1.45], [-1.8, 1.45], [-1.8, -1.45]].map(([x, z]) => { const c = new THREE.CylinderGeometry(0.5, 0.5, 0.5, 12); c.translate(x, -0.15, z); return c; }); return unir([g, ...pods]); }
  return unir([g, tob(1.05), tob(-1.05)]);
}
function cabina() {
  const s = new THREE.Shape([[1.8, 0], [1.0, 0.62], [-0.7, 0.72], [-1.3, 0], [-0.7, -0.72], [1.0, -0.62]].map(([x, z]) => new THREE.Vector2(x, z)));
  const g = new THREE.ExtrudeGeometry(s, { depth: 0.28, bevelEnabled: true, bevelThickness: 0.14, bevelSize: 0.12, bevelSegments: 2, curveSegments: 1 });
  g.rotateX(-Math.PI / 2); g.translate(0.2, 0.42, 0); return g;
}
function luces() {
  const t = new THREE.BoxGeometry(0.14, 0.16, 1.9); t.translate(-3.18, 0.02, 0);
  const a = new THREE.BoxGeometry(0.2, 0.08, 1.2); a.translate(3.22, -0.05, 0);
  const p1 = new THREE.BoxGeometry(0.1, 0.2, 0.5); p1.translate(-2.86, -0.05, 1.05);
  const p2 = p1.clone(); p2.translate(0, 0, -2.1);
  return unir([t, a, p1, p2]);
}
function construirVehiculos(scene, trafico, ambiental) {
  const n = Math.max(1, trafico.length), mk = (geo, mat, pick = true, cuenta = n) => { const m = new THREE.InstancedMesh(geo, mat, Math.max(1, cuenta)); m.count = pick ? trafico.length : cuenta; if (pick) m.userData.vehiculos = true; m.frustumCulled = false; scene.add(m); return m; };
  const modelos = ["interceptor", "carguero", "utilitario"];
  const mCascos = Object.fromEntries(modelos.map(k => [k, mk(casco(k), new THREE.MeshLambertMaterial({ color: 0xffffff }))]));
  const mCabina = mk(cabina(), new THREE.MeshLambertMaterial({ color: 0x9ea4aa }));
  const mLuz = mk(luces(), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  const mBaliza = mk(new THREE.OctahedronGeometry(1.1, 0), new THREE.MeshBasicMaterial({ color: 0xffffff }), false, trafico.length);
  // tráfico ambiental: oscuro, sin baliza ni selección
  const mAmb = mk(casco("interceptor"), new THREE.MeshLambertMaterial({ color: 0x1f2022 }), false, ambiental.length);
  const mAmbLuz = mk(luces(), new THREE.MeshBasicMaterial({ color: 0x9a9a9a }), false, ambiental.length);
  const col = new THREE.Color(), cero = new THREE.Matrix4().makeScale(0, 0, 0);
  const pintar = (ids, activo) => trafico.forEach((v, i) => modelos.forEach(k => mCascos[k].setColorAt(i, col.setHex(ids.has(v.id) ? 0xb8bcc2 : activo ? 0x2a2b2d : 0x45484c))));
  pintar(new Set(), false);
  const pads = [...new Set(trafico.flatMap(v => v.destinos))].filter(e => e.pad && !e.padFlotante).map(e => e.pad);
  scene.add(instancias(new THREE.CylinderGeometry(7, 7, 0.3, 28), new THREE.MeshLambertMaterial({ color: 0x6c6d70 }), pads.map(p => ({ p: [p[0], p[1] + 0.05, p[2]], s: [1, 1, 1] }))));
  scene.add(instancias(new THREE.CylinderGeometry(4.2, 4.2, 0.34, 28), new THREE.MeshBasicMaterial({ color: 0xd0d0d0 }), pads.map(p => ({ p: [p[0], p[1] + 0.07, p[2]], s: [1, 1, 1] }))));
  const o = new THREE.Object3D(), K = ESCALA_VEHICULO;
  let verAmb = true;
  return {
    mallas: Object.values(mCascos).concat([mCabina, mLuz]),
    resaltar(ids, activo) { pintar(ids, activo); modelos.forEach(k => { if (mCascos[k].instanceColor) mCascos[k].instanceColor.needsUpdate = true; }); },
    ambiental(v) { verAmb = v; mAmb.visible = mAmbLuz.visible = v; },
    actualizar(t, ojo) {
      trafico.forEach((v, i) => {
        const s = estadoEn(v, t / 1000);
        o.position.set(...s.p); o.rotation.set(s.alabeo, s.rumbo, s.cabeceo, "YXZ"); o.scale.set(K, K, K); o.updateMatrix();
        modelos.forEach(k => mCascos[k].setMatrixAt(i, v.modelo === k ? o.matrix : cero));
        mCabina.setMatrixAt(i, o.matrix); mLuz.setMatrixAt(i, o.matrix);
        const d = Math.hypot(s.p[0] - ojo[0], s.p[1] - ojo[1], s.p[2] - ojo[2]), b = Math.max(K, Math.min(K * 6, d / 120));
        o.position.set(s.p[0], s.p[1] + 2.4 * K, s.p[2]); o.rotation.set(0, 0, 0); o.scale.set(b, b, b); o.updateMatrix(); mBaliza.setMatrixAt(i, o.matrix);
        v.pos = s.p;
      });
      if (verAmb) ambiental.forEach((a, i) => { const s = estadoAmbiental(a, t / 1000); o.position.set(...s.p); o.rotation.set(0, s.rumbo, -0.05); o.scale.set(K * 0.85, K * 0.85, K * 0.85); o.updateMatrix(); mAmb.setMatrixAt(i, o.matrix); mAmbLuz.setMatrixAt(i, o.matrix); });
      [...Object.values(mCascos), mCabina, mLuz, mBaliza, mAmb, mAmbLuz].forEach(m => { m.instanceMatrix.needsUpdate = true; m.boundingSphere = null; });
    }
  };
}
