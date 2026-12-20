/* Interacción V2.0: conecta la interfaz con el modelo y la escena. Embebible: todo se busca dentro de `raiz`, el teclado
   solo responde con Nexo enfocado, y destruir() quita escuchas, intervalos y cuadros (necesario dentro de Obsidian).
   No conoce three.js ni Obsidian: usa la API de render.js y un `anfitrion` con:
     abrir(nodo, { nuevaPestaña })   abre el documento real (plugin: workspace; página: obsidian://)
     revelar(nodo)                   lo muestra en el explorador de archivos (opcional)
     ajustes: { leer(), guardar(obj) }
     actualizar()                    fuerza una relectura de la bóveda (opcional)
     estado                          texto de sincronización (opcional) */
import { crearCamara } from "./camara.js";
import { NOMBRE_ESTADO, NOMBRE_FORMA, FORMA_RECURSO } from "./arquitectura.js";
import { CELL } from "./urbanismo.js";
import { t, tipoHijo, recursoTexto } from "./i18n.js";

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const reduce = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
const EST = { get ok() { return t("statusActive"); }, get bad() { return t("statusInactive"); }, get off() { return t("statusNotInstalled"); } };
const CLASE = { get foco() { return t("classFocus"); }, get soporte() { return t("classSupport"); }, get taller() { return t("classWorkshop"); } };
const NIVEL_VIA = {
  get troncal() { return t("roadTrunk"); },
  get secundaria() { return t("roadSecondary"); },
  get servicio() { return t("roadService"); },
  get anillo() { return t("roadRing"); },
  get avenida() { return t("roadAvenue"); }
};
const cap = (s) => s ? s[0].toUpperCase() + s.slice(1) : "";
const corto = (s, n = 30) => s.length > n ? s.slice(0, n - 1) + "…" : s;
const kb = (b) => b >= 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB";

export function iniciarInteraccion({ raiz, C, escena, anfitrion = {}, previo = null }) {
  const { modelo, urb, edificios, trafico, tiempos } = C, org = modelo.org;
  const $ = (s) => raiz.querySelector(s), $$ = (s) => raiz.querySelectorAll(s);
  const limpieza = [], intervalos = [];
  const on = (el, ev, fn, opt) => { el.addEventListener(ev, fn, opt); limpieza.push(() => el.removeEventListener(ev, fn, opt)); };
  let vivo = true;
  const mapEl = $("#map");
  const porNodo = new Map(); edificios.forEach(e => { if (e.nodo && !porNodo.has(e.nodo)) porNodo.set(e.nodo, e); });
  const vehiculo = new Map(trafico.map(v => [v.id, v]));
  const vista = escena ? escena.vista : { target: [0, 0, 0], r: 1000, theta: 0, phi: 0.9, ox: 0.5, w: 1, h: 1 };
  const CAJA = [urb.caja[0], 0, urb.caja[1], urb.caja[2], 200, urb.caja[3]];
  const cam = crearCamara(vista, urb.caja);
  const HOME = () => cam.encuadrar(CAJA, { phi: 0.86, theta: -0.16, y: 30, margen: 0.78 });
  if (previo?.vista) { Object.assign(vista, JSON.parse(JSON.stringify(previo.vista))); Object.assign(cam.goal, JSON.parse(JSON.stringify(previo.goal || previo.vista))); cam.modo = previo.modo || "libre"; }
  else { HOME(); cam.actualizar(true); }

  let sel = org.agentes[0], limpia = false, tarjeta = "cerrada", showAreas = true, showLanes = false, elegido = null, mover = true, arrastrando = false;

  /* ---------- Ajustes (los guarda el anfitrión: data.json del plugin o el navegador) ---------- */
  const AJ_DEF = { calidad: "alta", etiquetas: "todas", trafico: true, movimiento: reduce ? "inmediato" : "suave", abrirEn: "pestaña" };
  const ajustes = { ...AJ_DEF, ...(anfitrion.ajustes?.leer?.() || {}) };
  const guardarAjustes = () => anfitrion.ajustes?.guardar?.({ ...ajustes });
  const inmediato = () => ajustes.movimiento === "inmediato";
  function aplicarAjustes() {
    escena?.calidadMaxima?.(ajustes.calidad === "alta" ? 1.5 : 1);
    escena?.traficoAmbiental?.(ajustes.trafico);
    showAreas = ajustes.etiquetas !== "ninguna"; $("#areas").setAttribute("aria-pressed", showAreas);
  }

  /* ---------- Etiquetas adaptativas ----------
     Prioridad: elegido (0) > isla (1) > núcleo (2) > documento (3). Se ubican de mayor a menor prioridad; se descarta la
     que choca con una ya ubicada o con la silueta del edificio elegido. Los núcleos aparecen al acercarse o si su isla
     está elegida; los documentos, muy cerca o si su grupo o su núcleo está elegido. */
  const rotulos = [];
  const rot = (texto, clase, p, prio, nodo, dmax) => { const el = Object.assign(document.createElement("div"), { className: "area-lb " + clase, textContent: texto }); el.style.opacity = 0; $("#overlay").appendChild(el); rotulos.push({ el, p, prio, nodo, dmax, w: 0, h: 0, on: false }); };
  urb.islas.forEach(I => rot(I.nombre.toUpperCase(), "isla-lb", [I.centro[0], I.elev + 1, I.centro[1] + I.radio * 0.82], 1, I.id, Infinity));
  urb.hubs.forEach(h => { const e = porNodo.get(h.id); if (e) rot(modelo.get(h.id).nombre, "hito-lb", [e.x, e.top + 6, e.z], 2, h.id, 1600); });
  for (const e of edificios) if (e.tipo === "recurso" && modelo.get(e.nodo)?.tipo === "documento") rot(corto(modelo.get(e.nodo).nombre), "doc-lb", [e.x, e.top + 3, e.z], 3, e.nodo, 340);
  let ultimoReparto = 0;
  function repartirEtiquetas() {
    const s = elegido && modelo.get(elegido), selIsla = s?.isla, selNodo = elegido;
    const ocupado = [], choca = (r) => ocupado.some(o => r[0] < o[2] && r[2] > o[0] && r[1] < o[3] && r[3] > o[1]);
    const eSel = selNodo && porNodo.get(selNodo);
    if (eSel) { const pts = [[eSel.x - eSel.hw, eSel.base, eSel.z - eSel.hd], [eSel.x + eSel.hw, eSel.top, eSel.z + eSel.hd], [eSel.x - eSel.hw, eSel.top, eSel.z + eSel.hd], [eSel.x + eSel.hw, eSel.base, eSel.z - eSel.hd]].map(p => escena.proyectar(p)).filter(Boolean); if (pts.length) ocupado.push([Math.min(...pts.map(p => p[0])), Math.min(...pts.map(p => p[1])), Math.max(...pts.map(p => p[0])), Math.max(...pts.map(p => p[1]))]); }
    const anc = new Set(selNodo ? [selNodo, ...modelo.ancestros(selNodo)] : []);
    const cands = rotulos.map(l => {
      const n = modelo.get(l.nodo), esSel = l.nodo === selNodo, d = escena.distancia(l.p);
      let quiere = esSel;
      if (!quiere && ajustes.etiquetas !== "ninguna") {
        if (l.prio === 1) quiere = true;
        else if (l.prio === 2) quiere = d < l.dmax || n.isla === selIsla;
        else quiere = ajustes.etiquetas === "todas" && (d < l.dmax || anc.has(n.padre) || modelo.ancestros(l.nodo).some(a => a === selNodo));
      }
      return { l, prio: esSel ? 0 : l.prio, d, quiere };
    }).filter(c => c.quiere).sort((a, b) => a.prio - b.prio || a.d - b.d);
    const visibles = new Set();
    for (const c of cands) {
      const p = escena.proyectar(c.l.p); if (!p || p[0] < -40 || p[1] < -20 || p[0] > vista.w + 40 || p[1] > vista.h + 20) continue;
      if (!c.l.w) { c.l.w = c.l.el.offsetWidth || 80; c.l.h = c.l.el.offsetHeight || 14; }
      const r = [p[0] - c.l.w / 2 - 4, p[1] - c.l.h / 2 - 3, p[0] + c.l.w / 2 + 4, p[1] + c.l.h / 2 + 3];
      if (c.prio > 0 && choca(r)) continue;
      ocupado.push(r); visibles.add(c.l);
    }
    rotulos.forEach(l => { l.on = visibles.has(l); l.el.style.opacity = l.on ? 1 : 0; l.el.classList.toggle("sel-lb", l.nodo === selNodo); });
  }

  /* ---------- Tool markers (optional, from the profile), over the workshop's agents component or its first component ---------- */
  const markers = {};
  const anclaHerramientas = () => { const T = org.taller.hijos; return (T.find(N => N.forma === "antena") || T.find(N => N.id === org.hangar) || T[0])?.id || null; };
  org.agentes.forEach((a, i) => {
    const e = porNodo.get(anclaHerramientas()); if (!e) return;
    const btn = document.createElement("button"); btn.className = "marker"; btn.setAttribute("aria-label", a.nombre);
    btn.innerHTML = `<span class="lb">${a.id}</span><span class="sq"></span>`; on(btn, "click", () => seleccionarAgente(a));
    $("#overlay").appendChild(btn); markers[a.id] = { el: btn, p: [e.x + (i % 4 - 1.5) * 10, e.top + 6 + (i % 2) * 8, e.z], e };
  });

  function cardVisible() { return !limpia && tarjeta === "abierta" && getComputedStyle($("#unit")).position === "absolute"; }
  function overlays() {
    if (!escena) return;
    for (const [id, m] of Object.entries(markers)) {
      const s = escena.proyectar(m.p); m.el.hidden = !s || limpia; if (s) { m.el.style.left = s[0] + "px"; m.el.style.top = s[1] + "px"; }
      const activo = tarjeta !== "cerrada" && !!sel && id === sel.id; m.el.setAttribute("aria-pressed", activo);
      m.el.classList.toggle("sin-lb", !activo && escena.distancia(m.p) > 700);
    }
    const ahora = performance.now(); if (ahora - ultimoReparto > 100) { ultimoReparto = ahora; repartirEtiquetas(); }
    rotulos.forEach(l => { const s = l.on && showAreas ? escena.proyectar(l.p) : null; if (!s) { l.el.style.opacity = 0; return; } l.el.style.opacity = 1; l.el.style.left = s[0] + "px"; l.el.style.top = s[1] + "px"; });
    const m = (sel && markers[sel.id]); let svg = "";
    if (m && !m.el.hidden && cardVisible()) {
      const mr = mapEl.getBoundingClientRect(), cr = $("#unit .card").getBoundingClientRect(), s = escena.proyectar(m.p);
      if (s) svg = `<line class="leader" x1="${cr.right - mr.left}" y1="${cr.top - mr.top + 150}" x2="${s[0] - 8}" y2="${s[1]}"/>`;
    }
    $("#lines").innerHTML = svg;
  }

  /* ---------- Bucle: suavizado de cámara, teclado y dibujo (30 cuadros por segundo si está quieta) ---------- */
  const teclas = new Set();
  let ultimo = 0, previoT = performance.now(), medidas = [];
  function frame(t) {
    if (!vivo) return;
    const dt = Math.min(0.05, (t - previoT) / 1000); previoT = t;
    if (teclas.size) {
      const k = (a, b) => (teclas.has(a) || teclas.has(b) ? 1 : 0);
      const ad = k("w", "arrowup") - k("s", "arrowdown"), de = k("d", "arrowright") - k("a", "arrowleft"), ar = k("r", "pageup") - k("f", "pagedown");
      if (ad || de || ar) { cam.mover(ad, de, ar, dt); pasarALibre(); }
      if (teclas.has("q")) cam.girar(1.3 * dt); if (teclas.has("e")) cam.girar(-1.3 * dt);
      if (teclas.has("z")) cam.inclinar(-0.9 * dt); if (teclas.has("x")) cam.inclinar(0.9 * dt);
      if (teclas.has("+") || teclas.has("=")) cam.acercar(1 - 1.4 * dt); if (teclas.has("-")) cam.acercar(1 + 1.4 * dt);
    }
    let mv = cam.actualizar(inmediato());
    const ox = cardVisible() ? 0.62 : 0.5; if (Math.abs(ox - vista.ox) > 0.001) { vista.ox += (ox - vista.ox) * (inmediato() ? 1 : 0.16); mv = true; } else vista.ox = ox;
    if (mv !== mover) { mover = mv; escena && escena.calidad(!mv && !arrastrando); }
    const visible = raiz.isConnected && mapEl.clientWidth > 0 && !document.hidden;
    if (escena && visible && (mv || arrastrando || t - ultimo > 33)) {
      const t0 = performance.now(); escena.dibujar(inmediato() ? 0 : t); medidas.push(performance.now() - t0); if (medidas.length > 60) medidas.shift();
      overlays(); ultimo = t;
    }
    requestAnimationFrame(frame);
  }
  const msCuadro = () => medidas.reduce((a, b) => a + b, 0) / Math.max(1, medidas.length);
  function resize() { if (escena && mapEl.clientWidth) escena.resize(mapEl.clientWidth, mapEl.clientHeight); }
  const ro = new ResizeObserver(resize); ro.observe(mapEl); limpieza.push(() => ro.disconnect());

  /* ---------- Modos de cámara ---------- */
  function setModo(m) { cam.modo = m; $$("#scale button").forEach(b => b.setAttribute("aria-pressed", b.dataset.z === m)); }
  function pasarALibre() { if (cam.modo === "general") setModo("libre"); }
  on($("#scale"), "click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.z === "general") { HOME(); setModo("general"); }
    else if (b.dataset.z === "libre") setModo("libre");
    else { if (!elegido) seleccionarNodo(urb.islas[0].id); enfocar(elegido); setModo("foco"); }
  });
  function cajaDe(id) {
    const n = modelo.get(id); if (!n) return null;
    let pts = [];
    const caja = (e) => [[e.x - e.hw, e.base, e.z - e.hd], [e.x + e.hw, e.top, e.z + e.hd]];
    if (n.tipo === "isla") { const I = urb.isla[id]; if (I) pts = [[I.centro[0] - I.radio, I.elev, I.centro[1] - I.radio], [I.centro[0] + I.radio, (porNodo.get(id)?.top || 120) * 0.7, I.centro[1] + I.radio]]; }
    else if (n.tipo === "prompt") { const v = vehiculo.get(id); if (v) pts = v.pts; }
    else if (n.tipo === "relacion") { const a = urb.aristas.find(e => e.id === id); if (a) pts = a.path; }
    else [id, ...modelo.descendientes(id)].forEach(k => { const e = porNodo.get(k); if (e) pts.push(...caja(e)); });
    if (!pts.length) return null;
    const lo = [0, 1, 2].map(i => Math.min(...pts.map(p => p[i]))), hi = [0, 1, 2].map(i => Math.max(...pts.map(p => p[i])));
    return [lo[0], lo[1], lo[2], hi[0], hi[1], hi[2]];
  }
  function enfocar(id) {
    const c = id && cajaDe(id); if (!c) return; const n = modelo.get(id);
    const margen = n.tipo === "isla" ? 0.85 : n.tipo === "prompt" || n.tipo === "relacion" ? 0.9 : n.tipo === "documento" ? 2.6 : 1.25;
    cam.encuadrar(c, { phi: Math.min(vista.phi, 1.05), margen }); setModo("foco");
  }

  /* ---------- Puntero: girar, desplazar (botón derecho o Mayús), pellizco táctil, rueda hacia el cursor ---------- */
  const lienzo = mapEl.querySelector("canvas.gl") || mapEl, punteros = new Map();
  let drag = null, ultHover = 0, pinch = null;
  const local = (e) => { const r = mapEl.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  on(lienzo, "contextmenu", (e) => e.preventDefault());
  on(lienzo, "pointerdown", (e) => {
    raiz.focus({ preventScroll: true });
    punteros.set(e.pointerId, [e.clientX, e.clientY]); lienzo.setPointerCapture?.(e.pointerId); $("#hint").hidden = true;
    if (punteros.size === 2) { const [a, b] = [...punteros.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), m: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] }; drag = null; return; }
    const pan = e.button === 2 || e.shiftKey || e.ctrlKey || e.metaKey;
    drag = { x: e.clientX, y: e.clientY, pan, moved: false }; arrastrando = true; mapEl.classList.add("drag");
  });
  on(lienzo, "pointermove", (e) => {
    if (punteros.has(e.pointerId)) punteros.set(e.pointerId, [e.clientX, e.clientY]);
    if (pinch && punteros.size === 2) {
      const [a, b] = [...punteros.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      cam.acercar(pinch.d / Math.max(1, d)); cam.desplazar(m[0] - pinch.m[0], m[1] - pinch.m[1], mapEl.clientHeight); pinch = { d, m }; pasarALibre(); return;
    }
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.hypot(dx, dy) > 4) drag.moved = true;
      if (drag.pan) { cam.desplazar(dx, dy, mapEl.clientHeight); if (cam.modo !== "libre") setModo("libre"); } else { cam.orbitar(dx, dy); pasarALibre(); }
      drag.x = e.clientX; drag.y = e.clientY; return;
    }
    if (!escena || e.pointerType === "touch" || performance.now() - ultHover < 70) return; ultHover = performance.now();
    const [x, y] = local(e), hit = escena.tocar(x, y), h = $("#hint");
    if (hit) { const d = describir(hit); h.innerHTML = `<b>${esc(d.t)}</b><span>${esc(d.s)}</span>`; h.style.left = x + "px"; h.style.top = y + "px"; h.hidden = false; } else h.hidden = true;
  });
  const soltar = (e) => {
    punteros.delete(e.pointerId); if (punteros.size < 2) pinch = null;
    if (drag && !drag.moved && escena && e.type === "pointerup") { const [x, y] = local(e); elegir(escena.tocar(x, y)); }
    drag = null; arrastrando = false; mapEl.classList.remove("drag"); escena && escena.calidad(true);
  };
  on(lienzo, "pointerup", soltar); on(lienzo, "pointercancel", soltar);
  on(lienzo, "pointerleave", () => { $("#hint").hidden = true; });
  on(lienzo, "dblclick", (e) => { if (!escena) return; const [x, y] = local(e), id = nodoDe(escena.tocar(x, y)); if (id) { seleccionarNodo(id); enfocar(id); } });
  on(lienzo, "wheel", (e) => {
    e.preventDefault();
    const [x, y] = local(e), f = Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * (e.ctrlKey ? 0.01 : 0.0022));
    cam.acercar(f, escena ? escena.puntoEnPlano(x, y, cam.goal.target[1]) : null); pasarALibre();
  }, { passive: false });
  on($("#zin"), "click", () => cam.acercar(1 / 1.3)); on($("#zout"), "click", () => cam.acercar(1.3));
  on($("#areas"), "click", (e) => { showAreas = !showAreas; e.currentTarget.setAttribute("aria-pressed", showAreas); });
  on($("#leg"), "click", (e) => { const l = $("#legend"), v = l.hidden; l.hidden = !v; e.currentTarget.setAttribute("aria-pressed", v); });
  on($("#lanes"), "click", (e) => { showLanes = !showLanes; e.currentTarget.setAttribute("aria-pressed", showLanes); pintarRutas(); });
  on($("#hide-all"), "click", () => vistaLimpia());
  on($("#home"), "click", () => { HOME(); setModo("general"); });
  on($("#actualizar"), "click", () => anfitrion.actualizar?.());
  // teclado: solo con Nexo enfocado (dentro de Obsidian no interfiere con el editor)
  on(raiz, "keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || /input|textarea|select/i.test(e.target.tagName)) return;
    const k = e.key.toLowerCase();
    if (k === "escape") { if (!$("#seccion").hidden) abrirSeccion("mapa"); else elegir(null); e.stopPropagation(); return; }
    if (e.key === "?") { abrirSeccion("ayuda"); return; }
    if (k === "enter" && elegido) { abrir(elegido, e.shiftKey); return; }
    if (k === "h") { vistaLimpia(); return; }
    if (k === "0" || k === "home") { HOME(); setModo("general"); return; }
    if (k === "c" && elegido) { enfocar(elegido); return; }
    if (k === "backspace" && elegido && modelo.get(elegido)?.padre) { const p = modelo.get(elegido).padre; seleccionarNodo(p); enfocar(p); e.preventDefault(); return; }
    if (["w", "a", "s", "d", "q", "e", "r", "f", "z", "x", "+", "=", "-", "arrowup", "arrowdown", "arrowleft", "arrowright", "pageup", "pagedown"].includes(k)) { teclas.add(k); e.preventDefault(); e.stopPropagation(); }
  });
  on(raiz, "keyup", (e) => teclas.delete(e.key.toLowerCase()));
  on(raiz, "blur", () => teclas.clear());
  on(window, "blur", () => teclas.clear());

  /* ---------- Vista limpia y paneles ---------- */
  function vistaLimpia(force) { limpia = typeof force === "boolean" ? force : !limpia; $("#app").classList.toggle("limpia", limpia); $("#hide-all").setAttribute("aria-pressed", limpia); }
  function setTarjeta(estado) {
    tarjeta = estado;
    $("#unit").hidden = estado !== "abierta"; $("#show").hidden = estado !== "minimizada"; $("#show-id").textContent = sel ? sel.id : "";
    $$(".ucard[data-agente]").forEach(c => c.setAttribute("aria-pressed", estado !== "cerrada" && !!sel && c.dataset.agente === sel.id));
    if (estado === "cerrada") $("#lines").innerHTML = "";
  }
  on($("#hide"), "click", () => setTarjeta("minimizada")); on($("#cerrar"), "click", () => setTarjeta("cerrada")); on($("#show"), "click", () => setTarjeta("abierta"));
  on($("#details"), "click", () => { const id = anclaHerramientas(); if (id && modelo.get(id)) { seleccionarNodo(id); enfocar(id); } });
  function setDock(abierto) { $(".dock").classList.toggle("min", !abierto); const b = $("#dock-min"); b.setAttribute("aria-expanded", abierto); b.setAttribute("aria-label", abierto ? t("dockHide") : t("dockShow")); if (abierto) requestAnimationFrame(barra); }
  on($("#dock-min"), "click", () => setDock($(".dock").classList.contains("min")));

  /* ---------- Descripciones y selección ---------- */
  function nodoDe(hit) {
    if (!hit) return null;
    if (hit.tipo === "edificio") return hit.e.nodo;
    if (hit.tipo === "vehiculo") return hit.v.id;
    if (hit.tipo === "via") return modelo.get(hit.a.nodo) ? hit.a.nodo : null;
    return null;
  }
  const carpetaDe = (r) => r.split("/").slice(0, -1).join("/") || t("rootFolder");
  function describir(hit) {
    if (hit.tipo === "ambiental") return { t: t("ambientFill"), s: t("ambientFillDesc", { island: modelo.get(hit.e.isla)?.nombre || t("theIsland") }) };
    if (hit.tipo === "via" && !modelo.get(hit.a.nodo)) return { t: hit.a.nombre, s: `${NIVEL_VIA[hit.a.clase] || ""} · ${hit.a.detalle || ""}` };
    const n = modelo.get(nodoDe(hit)); if (!n) return { t: "—", s: "" };
    if (n.tipo === "isla") return { t: n.nombre, s: `${CLASE[n.clase]} · ${n.datos.carpeta}` };
    if (n.tipo === "nucleo") return { t: n.nombre, s: `${cap(tipoHijo(n.datos.tipoHijo, 1))} · ${NOMBRE_ESTADO[n.datos.estado] || n.datos.estado}` };
    if (n.tipo === "documento") return { t: n.nombre, s: `${cap(recursoTexto(n.recurso, "singular", modelo.org.recursos[n.recurso]?.singular || t("resDoc1")))} · ${carpetaDe(n.id)}` };
    if (n.tipo === "prompt") return { t: t("skillHover", { name: n.nombre }), s: corto(n.datos.descripcion, 140) };
    if (n.tipo === "relacion") return { t: n.nombre, s: n.datos.detalle };
    return { t: n.nombre, s: "" };
  }
  function elegir(hit) {
    const id = nodoDe(hit);
    if (!id) { elegido = null; $("#pin").hidden = true; escena && escena.resaltar(new Map()); pintarRutas(); vistaNodo.mostrar((sel && markers[sel.id])?.e || null, edificios); ultimoReparto = 0; return; }
    seleccionarNodo(id);
  }
  function seleccionarNodo(id, opciones = {}) {
    const n = modelo.get(id); if (!n) return;
    elegido = id;
    const niveles = new Map(), vias = new Map(), vhs = new Set();
    const marcar = (nid, nivel) => { const e = porNodo.get(nid); if (e && !niveles.has(e.id)) niveles.set(e.id, nivel); };
    const marcarVia = (aid, nivel) => { if (!vias.has(aid)) vias.set(aid, nivel); };
    marcar(id, "sel");
    modelo.ancestros(id).forEach(a => marcar(a, "padre"));
    modelo.descendientes(id).forEach(h => marcar(h, "hijo"));
    modelo.relacionados(id).forEach(r => { const m = modelo.get(r); if (m?.tipo === "prompt") vhs.add(r); else marcar(r, "rel"); });
    if (n.tipo === "prompt") vhs.add(id);
    const nucleoDe = (k) => [k, ...modelo.ancestros(k)].find(a => modelo.get(a)?.tipo === "nucleo");
    if (n.tipo === "isla") { marcarVia(`anillo:${id}`, "sel"); n.hijos.forEach(h => marcarVia(`avenida:${h}`, "hijo")); modelo.relacionesDe(id).forEach(r => marcarVia(r, "rel")); }
    else if (nucleoDe(id)) { const k = nucleoDe(id); marcarVia(`avenida:${k}`, k === id ? "sel" : "padre"); marcarVia(`anillo:${n.isla}`, "padre"); }
    if (n.tipo === "relacion") { marcarVia(id, "sel"); marcar(n.datos.de, "rel"); marcar(n.datos.a, "rel"); }
    escena && escena.resaltar(niveles, vias, vhs);
    if (!opciones.sinPanel) mostrarPanel(n);
    ultimoReparto = 0;
    pintarRutas();
    vistaNodo.mostrar(porNodo.get(id) || null, edificios);
  }
  function abrir(id, nuevaPestaña = false) {
    const n = modelo.get(id); if (!n || !anfitrion.abrir) return;
    anfitrion.abrir(n, { nuevaPestaña: nuevaPestaña || ajustes.abrirEn === "pestaña" });
  }
  const abrible = (n) => n && (n.tipo === "documento" || ((n.tipo === "isla" || n.tipo === "nucleo") && (n.datos.ruta || n.datos.externo)));

  /* ---------- Panel contextual: distinto según el tipo ---------- */
  const lk = (id, texto) => { const n = modelo.get(id); return n ? `<button class="lk" data-nodo="${esc(id)}" title="${esc(n.tipo === "documento" ? n.id : n.nombre)}">${esc(corto(texto ?? n.nombre, 34))}</button>` : ""; };
  const sec = (titulo, cuerpo) => cuerpo ? `<section><h3>${esc(titulo)}</h3>${cuerpo}</section>` : "";
  const lista = (ids, max = 40) => ids.length ? `<div class="lks">${ids.slice(0, max).map(i => lk(i)).join("")}${ids.length > max ? `<span class="nota">${esc(t("andMore", { n: ids.length - max }))}</span>` : ""}</div>` : "";
  const limpio = (v) => String(v).replace(/\[\[([^\]|]+)(\|[^\]]+)?\]\]/g, (m, a, b) => b ? b.slice(1) : a.split("/").pop());
  const kv = (pares) => `<dl>${pares.filter(([, v]) => v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && !v.length)).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(Array.isArray(v) ? v.map(limpio).join(", ") : limpio(v))}</dd>`).join("")}</dl>`;
  const promptsDe = (id) => modelo.prompts().filter(p => modelo.tocaA(p, id)).map(p => p.id);
  const contar = (id) => modelo.descendientes(id).filter(k => modelo.get(k)?.tipo === "documento").length;
  function mostrarPanel(n) {
    let tipo = "", cuerpo = "", ruta = "";
    const d = n.datos;
    if (n.tipo === "isla") {
      tipo = `${CLASE[n.clase]}`; ruta = d.ruta || d.carpeta;
      const nucleos = n.hijos.filter(h => modelo.get(h).tipo === "nucleo"), grupos = n.hijos.filter(h => modelo.get(h).tipo === "recurso");
      cuerpo = (d.descripcion ? `<p>${esc(d.descripcion)}</p>` : "")
        + kv([[t("fieldFolder"), d.carpeta], [t("fieldDocuments"), contar(n.id)], [d.archivos?.reglas?.split("/").pop() || "AGENTS.md", d.archivos?.reglas], [d.archivos?.estado?.split("/").pop() || t("fieldStatus"), d.archivos?.estado]])
        + sec(`${cap(tipoHijo(d.tipoHijo, nucleos.length))} (${nucleos.length})`, lista(nucleos))
        + sec(t("secGroups"), lista(grupos))
        + sec(t("secRelations"), lista(modelo.relacionesDe(n.id)))
        + sec(t("secSkills"), lista(promptsDe(n.id)))
        + (d.doc ? `<p class="doc">${esc(t("ruleLabel", { rule: d.doc }))}</p>` : "");
    } else if (n.tipo === "nucleo") {
      tipo = `${cap(tipoHijo(d.tipoHijo, 1))} · ${NOMBRE_ESTADO[d.estado] || d.estado}`; ruta = d.ruta || d.carpeta;
      const e = modelo.enlacesDe(n.id);
      cuerpo = (d.descripcion ? `<p>${esc(d.descripcion)}</p>` : "")
        + kv([[t("fieldDocuments"), contar(n.id)], [d.archivos?.reglas?.split("/").pop() || "AGENTS.md", d.archivos?.reglas], ...Object.entries(d.props || {}).filter(([k]) => !["aliases"].includes(k)).map(([k, v]) => [k, v])])
        + sec(t("secBelongsTo"), lista([n.padre]))
        + sec(t("secGroups"), lista(n.hijos))
        + sec(t("secLinksTo"), lista(e.salen)) + sec(t("secLinkedBy"), lista(e.entran))
        + sec(t("secSkills"), lista(promptsDe(n.id)));
    } else if (n.tipo === "recurso") {
      const rNombre = recursoTexto(n.recurso, "nombre", d.nombre), rDesc = recursoTexto(n.recurso, "descripcion", d.descripcion);
      tipo = t("groupType", { name: rNombre });
      cuerpo = (rDesc ? `<p>${esc(rDesc)}</p>` : "")
        + kv([[t("fieldLivesIn"), d.vive], [t("fieldCreatedWith"), d.crear], [t("fieldDrawnAs"), NOMBRE_FORMA[FORMA_RECURSO[n.recurso]]]])
        + sec(t("secBelongsTo"), lista([n.padre]))
        + sec(t("secDocumentsCount", { n: n.hijos.length }), lista(n.hijos, 60))
        + sec(t("secSkillsUsing"), lista(promptsDe(n.id)))
        + (d.doc ? `<p class="doc">${esc(t("ruleLabel", { rule: d.doc }))}</p>` : "");
    } else if (n.tipo === "documento") {
      const R = org.recursos[n.recurso] || {}, e = modelo.enlacesDe(n.id);
      tipo = `${cap(recursoTexto(n.recurso, "singular", R.singular || t("resDoc1")))}`; ruta = d.ruta || n.id;
      cuerpo = kv([[t("fieldSize"), kb(d.tam || 0)], ...Object.entries(d.props || {}).map(([k, v]) => [k, v])])
        + sec(t("secBelongsTo"), lista([n.padre, modelo.get(n.padre)?.padre].filter(Boolean)))
        + sec(t("secLinksToCount", { n: e.salen.length }), lista(e.salen)) + sec(t("secLinkedByCount", { n: e.entran.length }), lista(e.entran))
        + sec(t("secSkillsType"), lista(promptsDe(n.id)));
    } else if (n.tipo === "relacion") {
      tipo = t("relationType", { level: NIVEL_VIA[d.nivel] || d.nivel });
      cuerpo = `<p>${esc(d.detalle)}</p>` + sec(t("secConnects"), lista([d.de, d.a]))
        + sec(t("secExamples"), `<div class="lks">${d.ejemplos.map(([a, b]) => `${lk(a)}<span class="nota">→</span>${lk(b)}`).join("<br>")}</div>`);
    } else if (n.tipo === "prompt") {
      const herr = org.agentes.filter(a => a.skills > 0).map(a => a.nombre);
      tipo = t("skillType"); ruta = d.ruta || "";
      cuerpo = `<p>${esc(d.descripcion)}</p>`
        + kv([[t("fieldTask"), d.tarea], [t("fieldModel"), d.modelo], [t("fieldLinkedIn"), herr.join(", ")], [t("fieldRoute"), d.documentado ? t("routeProfile") : t("routeInferred")]])
        + sec(t("secVisits"), lista(d.destinos));
    }
    const acciones = abrible(n) ? `<div class="acciones"><button data-acc="abrir" title="${esc(t("openActionTitle"))}">${esc(t("openInObsidian"))}</button>${anfitrion.revelar && n.tipo !== "isla" && !d.externo ? `<button class="sec" data-acc="revelar">${esc(t("revealInExplorer"))}</button>` : ""}</div>` : "";
    const pin = $("#pin");
    pin.innerHTML = `<div class="pin-hd"><div><span class="pin-tipo">${esc(tipo)}</span><b>${esc(n.nombre)}</b>${ruta ? `<span class="ruta">${esc(ruta)}</span>` : ""}</div><button id="pin-c" aria-label="${esc(t("frameAria"))}" title="${esc(t("frameTitle"))}"><svg viewBox="0 0 12 12"><path d="M1 4V1h3M8 1h3v3M11 8v3H8M4 11H1V8"/></svg></button><button id="pin-m" aria-label="${esc(t("minimizePanel"))}" aria-expanded="true">–</button><button id="pin-x" aria-label="${esc(t("clearSelection"))}">×</button></div><div class="pin-body">${acciones}${cuerpo}</div>`;
    pin.hidden = false; pin.classList.remove("min");
    $("#pin-x").onclick = () => elegir(null);
    $("#pin-c").onclick = () => enfocar(elegido);
    $("#pin-m").onclick = (e) => { const min = !pin.classList.contains("min"); pin.classList.toggle("min", min); e.currentTarget.setAttribute("aria-expanded", !min); };
  }
  on($("#pin"), "click", (e) => {
    const a = e.target.closest("[data-acc]");
    if (a) { if (a.dataset.acc === "abrir") abrir(elegido, e.shiftKey); if (a.dataset.acc === "revelar") anfitrion.revelar?.(modelo.get(elegido)); return; }
    const b = e.target.closest("[data-nodo]"); if (b) { seleccionarNodo(b.dataset.nodo); enfocar(b.dataset.nodo); }
  });

  /* ---------- Rutas dibujadas: enlaces explícitos y caminos de contención ---------- */
  const lazo = (v) => v.pts.map((p, i) => [p, v.pts[(i + 1) % v.pts.length]]);
  function rutaCalles(a, b) {
    const g = (v) => Math.round(v / CELL) * CELL, y = Math.max(a.base, b.base) + 0.35;
    const P = [[a.x, y, a.z], [g(a.x), y, a.z], [g(a.x), y, g(b.z)], [g(b.x), y, g(b.z)], [g(b.x), y, b.z], [b.x, y, b.z]];
    return P.slice(0, -1).map((p, i) => [p, P[i + 1]]);
  }
  const arco = (a, b) => { const h = Math.max(a.top, b.top) + 12 + Math.hypot(a.x - b.x, a.z - b.z) * 0.12, P = []; for (let i = 0; i <= 16; i++) { const t = i / 16; P.push([a.x + (b.x - a.x) * t, a.top + (b.top - a.top) * t + Math.sin(Math.PI * t) * (h - Math.max(a.top, b.top)), a.z + (b.z - a.z) * t]); } return P.slice(0, -1).map((p, i) => [p, P[i + 1]]); };
  function pintarRutas() {
    if (!escena) return;
    const n = elegido && modelo.get(elegido);
    if (n && n.tipo === "prompt" && vehiculo.get(n.id)) { escena.rutas(lazo(vehiculo.get(n.id)), { punteada: true }); return; }
    if (n && (n.tipo === "documento" || n.tipo === "nucleo")) {
      const a = porNodo.get(n.id), segs = [];
      if (a) {
        const e = modelo.enlacesDe(n.id);
        [...e.salen, ...e.entran].map(k => porNodo.get(k)).filter(Boolean).forEach(b => segs.push(...arco(a, b)));
        const nuc = modelo.ancestros(n.id).find(k => modelo.get(k)?.tipo === "nucleo"), c = nuc && porNodo.get(nuc);
        if (c && n.tipo === "documento") segs.push(...rutaCalles(a, c));
      }
      escena.rutas(segs); return;
    }
    if (n && n.tipo === "recurso") { const nuc = modelo.ancestros(n.id).find(k => modelo.get(k)?.tipo === "nucleo" || modelo.get(k)?.tipo === "isla"), c = porNodo.get(nuc); escena.rutas(c ? n.hijos.map(h => porNodo.get(h)).filter(Boolean).flatMap(b => rutaCalles(c, b)) : []); return; }
    if (showLanes) { escena.rutas(trafico.flatMap(lazo), { punteada: true, opacidad: 0.35 }); return; }
    escena.rutas([]);
  }

  /* ---------- Tarjeta de herramienta ---------- */
  const vistaNodo = crearVistaNodo($("#view"), $("#vlabel"), () => tarjeta !== "abierta" || limpia, (e) => e ? (modelo.get(e.nodo)?.nombre || e.forma) : "", () => vivo, on);
  function seleccionarAgente(a, abrirTarjeta = true) {
    sel = a; if (abrirTarjeta) setTarjeta("abierta");
    $("#u-chip").innerHTML = `<span class="dot ${a.estado}"></span>${EST[a.estado]}`; $("#u-id").textContent = a.id; $("#show-id").textContent = a.id;
    const total = org.prompts.length || 8, onn = a.skills;
    $("#u-cuota").innerHTML = a.skills ? `${esc(t("ofTotal", { n: onn, total }))} <span class="ticks">${Array.from({ length: total }, (_, i) => `<i class="${i < onn ? "" : "off"}"></i>`).join("")}</span>` : "—";
    $("#u-ses").textContent = a.instrucciones; $("#u-ctx").className = "v"; $("#u-ctx").textContent = a.nombre;
    $("#p-txt").textContent = a.detalleSkills.toUpperCase();
    const pr = a.skills ? Math.round(onn / total * 100) : 0, barras = Math.round(pr / 100 * 34);
    $("#p-bars").innerHTML = Array.from({ length: 34 }, (_, i) => `<i class="${i < barras ? "" : "off"}"></i>`).join(""); $("#p-val").textContent = a.skills ? pr + "%" : "—";
    $$(".ucard[data-agente]").forEach(c => c.setAttribute("aria-pressed", tarjeta !== "cerrada" && c.dataset.agente === a.id));
    if (!elegido) vistaNodo.mostrar(markers[a.id]?.e || null, edificios);
  }

  /* ---------- Panel inferior ---------- */
  const flecha = `<svg viewBox="0 0 10 10"><path d="M2 8l6-6M3.5 2H8v4.5"/></svg>`;
  function pestaña(nombre) {
    const u = $("#units");
    if (nombre === "herramientas") u.innerHTML = org.agentes.map(a => `<button class="ucard brk" data-agente="${a.id}" aria-pressed="${tarjeta !== "cerrada" && a.id === sel.id}" title="${esc(t("openToolCard", { name: a.nombre }))}"><span class="chip"><span class="dot ${a.estado}"></span>${esc(a.skills ? t("chipSkills", { n: a.skills }) : a.estado === "off" ? t("statusNotInstalled") : t("statusActive"))}</span><b>${a.id}</b><span class="go">${flecha}</span></button>`).join("");
    if (nombre === "focos") u.innerHTML = modelo.todasLasIslas.map(I => `<button class="ucard brk" data-nodo="${I.id}"><span class="chip"><span class="dot ${I.clase === "foco" ? "ok" : "off"}"></span>${esc(t("chipDocs", { n: contar(I.id) }))}</span><b>${esc(I.nombre.toUpperCase())}</b><span class="go">${flecha}</span></button>`).join("");
    if (nombre === "prompts") u.innerHTML = modelo.prompts().map(p => `<button class="ucard brk" data-nodo="${p.id}"><span class="chip"><span class="dot ${vehiculo.has(p.id) ? "ok" : "off"}"></span>${esc((p.datos.tarea || (vehiculo.has(p.id) ? t("skillFlying") : t("skillIdle"))).toUpperCase())}</span><b>${esc(p.nombre.toUpperCase())}</b><span class="go">${flecha}</span></button>`).join("");
    if (nombre === "estadisticas") {
      const st = escena ? escena.estadisticas() : {}, cuenta = (t0) => [...modelo.nodos.values()].filter(n => n.tipo === t0).length;
      const filas = [[t("statFiles"), org.conteo.archivos], [t("statDocs"), cuenta("documento")], [t("statLinks"), org.conteo.enlaces], [t("statTowers"), cuenta("nucleo")], [t("statIslands"), urb.islas.length], [t("statRoads"), urb.aristas.length], [t("statVehicles"), trafico.length], [t("statBuildings"), `${edificios.length}`], [t("statDrawCalls"), st.llamadas ?? "—"], [t("statGeneration"), `${tiempos.generacionMs} ms`], [t("statFrame"), `${msCuadro().toFixed(1)} ms`]];
      u.innerHTML = filas.map(([k, v]) => `<div class="ucard brk stat"><span class="chip">${esc(k.toUpperCase())}</span><b>${esc(v)}</b></div>`).join("");
    }
    u.querySelectorAll("[data-agente]").forEach(c => c.onclick = () => seleccionarAgente(org.agentes.find(a => a.id === c.dataset.agente)));
    u.querySelectorAll("[data-nodo]").forEach(c => c.onclick = () => { seleccionarNodo(c.dataset.nodo); enfocar(c.dataset.nodo); });
    u.scrollLeft = 0; barra();
  }
  function abrirPestaña(nombre) { $$("#dtabs button[data-tab]").forEach(x => x.setAttribute("aria-selected", x.dataset.tab === nombre)); setDock(true); pestaña(nombre); }
  on($("#dtabs"), "click", (e) => { const b = e.target.closest("button[data-tab]"); if (b) abrirPestaña(b.dataset.tab); });
  function barra() { const u = $("#units"), t = $("#thumb"); if (!u || !t) return; t.style.width = Math.min(100, u.clientWidth / Math.max(u.scrollWidth, 1) * 100) + "%"; t.style.left = (u.scrollLeft / Math.max(u.scrollWidth, 1) * 100) + "%"; }
  on($("#units"), "scroll", barra);
  on($("#sl"), "click", () => { $("#units").scrollLeft -= 220; }); on($("#sr"), "click", () => { $("#units").scrollLeft += 220; });

  /* ---------- Secciones: Mapa, Resumen, Ajustes, Ayuda (barra superior y riel) ---------- */
  function marcarSeccion(s) { $$("#nav button[data-sec], .rail .ic[data-sec]").forEach(b => { const v = b.dataset.sec === s; if (v) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); if (b.classList.contains("ic")) b.classList.toggle("brk", v); }); }
  function abrirSeccion(s) {
    const box = $("#seccion");
    if (s === "focos") { abrirPestaña("focos"); s = "mapa"; }
    marcarSeccion(s);
    if (s === "mapa") { box.hidden = true; return; }
    const cerrar = `<button id="sec-x" aria-label="${esc(t("backToMap"))}">×</button>`;
    if (s === "resumen") {
      const filas = modelo.todasLasIslas.map(I => { const n = modelo.get(I.id), nuc = n.hijos.filter(h => modelo.get(h).tipo === "nucleo").length; return `<tr><td><button class="lk" data-nodo="${I.id}">${esc(I.nombre)}</button></td><td>${esc(CLASE[I.clase])}</td><td>${esc(I.carpeta)}</td><td>${nuc ? `${nuc} ${esc(tipoHijo(I.tipoHijo, nuc))}` : "—"}</td><td>${contar(I.id)}</td></tr>`; }).join("");
      const av = org.avisos.length ? `<p class="avisos">${org.avisos.map(esc).join("<br>")}</p>` : "";
      box.innerHTML = `<header><h2>${esc(t("overviewTitle", { vault: org.boveda }))}</h2>${cerrar}</header><p>${esc(t("overviewSummary", { status: anfitrion.estado || org.fecha, files: org.conteo.archivos, links: org.conteo.enlaces, relations: org.relaciones.length, skills: org.prompts.length }))}</p>${av}<table><thead><tr><th>${esc(t("colIsland"))}</th><th>${esc(t("colKind"))}</th><th>${esc(t("colFolder"))}</th><th>${esc(t("colTowers"))}</th><th>${esc(t("colDocuments"))}</th></tr></thead><tbody>${filas}</tbody></table>`;
    }
    if (s === "ajustes") {
      const op = (k, titulo, opciones) => `<div class="op"><span>${esc(titulo)}</span><span class="seg" data-aj="${k}">${opciones.map(([v, l]) => `<button data-v="${v}" aria-pressed="${String(ajustes[k]) === String(v)}">${esc(l)}</button>`).join("")}</span></div>`;
      box.innerHTML = `<header><h2>${esc(t("settings"))}</h2>${cerrar}</header><p>${anfitrion.ajustes?.donde ? esc(anfitrion.ajustes.donde) : esc(t("settingsSavedBrowser"))}</p>`
        + op("calidad", t("optQuality"), [["alta", t("optQualityHigh")], ["ahorro", t("optQualityLow")]])
        + op("etiquetas", t("optLabels"), [["todas", t("optLabelsAll")], ["principales", t("optLabelsMain")], ["ninguna", t("optLabelsNone")]])
        + op("trafico", t("optTraffic"), [[true, t("optVisible")], [false, t("optHidden")]])
        + op("movimiento", t("optMotion"), [["suave", t("optSmooth")], ["inmediato", t("optInstant")]])
        + op("abrirEn", t("optOpenIn"), [["pestaña", t("optNewTab")], ["actual", t("optCurrentTab")]]);
      box.querySelectorAll(".seg button").forEach(b => b.onclick = () => { const k = b.parentElement.dataset.aj, v = b.dataset.v; ajustes[k] = v === "true" ? true : v === "false" ? false : v; guardarAjustes(); aplicarAjustes(); abrirSeccion("ajustes"); });
    }
    if (s === "ayuda") {
      box.innerHTML = `<header><h2>${esc(t("helpControls"))}</h2>${cerrar}</header>
        <p>${esc(t("helpIntro"))}</p>
        <table><tbody>
        <tr><td>${esc(t("helpOpen"))}</td><td><kbd>Enter</kbd> · <kbd>${esc(t("keyShift"))}</kbd>+<kbd>Enter</kbd> ${esc(t("helpInNewTab"))}</td></tr>
        <tr><td>${esc(t("helpParent"))}</td><td><kbd>⌫</kbd></td></tr>
        <tr><td>${esc(t("helpOrbit"))}</td><td>${esc(t("helpDrag"))} · <kbd>Q</kbd> <kbd>E</kbd> · <kbd>Z</kbd> <kbd>X</kbd></td></tr>
        <tr><td>${esc(t("helpPan"))}</td><td>${esc(t("helpRightClickOr"))} <kbd>${esc(t("keyShift"))}</kbd> + ${esc(t("helpDragLower"))} · <kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd></td></tr>
        <tr><td>${esc(t("helpElevate"))}</td><td><kbd>R</kbd> <kbd>F</kbd></td></tr>
        <tr><td>${esc(t("helpZoom"))}</td><td>${esc(t("helpWheelPinch"))} · <kbd>+</kbd> <kbd>−</kbd></td></tr>
        <tr><td>${esc(t("helpFocus"))}</td><td>${esc(t("helpDoubleClick"))} · <kbd>C</kbd></td></tr>
        <tr><td>${esc(t("helpOverview"))}</td><td><kbd>0</kbd> · ${esc(t("helpFrameButton"))}</td></tr>
        <tr><td>${esc(t("helpClean"))}</td><td><kbd>H</kbd></td></tr>
        <tr><td>${esc(t("helpClear"))}</td><td><kbd>Esc</kbd></td></tr>
        </tbody></table>
        <p style="margin-top:10px">${esc(t("helpKeyboardNote"))} <button class="lk" id="ver-leyenda">${esc(t("openLegend"))}</button></p>`;
      $("#ver-leyenda").onclick = () => { $("#legend").hidden = false; $("#leg").setAttribute("aria-pressed", true); abrirSeccion("mapa"); };
    }
    box.hidden = false;
    $("#sec-x").onclick = () => abrirSeccion("mapa");
    box.querySelectorAll("[data-nodo]").forEach(b => b.onclick = () => { abrirSeccion("mapa"); seleccionarNodo(b.dataset.nodo); enfocar(b.dataset.nodo); });
  }
  $$("#nav button[data-sec], .rail .ic[data-sec]").forEach(b => on(b, "click", () => abrirSeccion(b.dataset.sec)));

  const reloj = () => { const r = $("#reloj"); if (r) r.textContent = new Date().toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false }); };
  reloj(); intervalos.push(setInterval(reloj, 30000));
  const estadoSinc = (texto, aviso = false) => { $("#sinc-t").textContent = texto; $("#sinc").classList.toggle("aviso", aviso); };
  estadoSinc(anfitrion.estado || t("syncStatusFallback", { vault: org.boveda.toUpperCase(), n: org.conteo.archivos }), org.avisos.length > 0);
  if (org.avisos.length) $("#sinc").title = org.avisos.join("\n");

  if (!org.agentes.length) { const b = $('#dtabs button[data-tab="herramientas"]'); if (b) b.hidden = true; $$("#dtabs button[data-tab]").forEach(x => x.setAttribute("aria-selected", x.dataset.tab === "focos")); }
  pestaña(org.agentes.length ? "herramientas" : "focos"); resize(); if (sel) seleccionarAgente(sel, false); setTarjeta(sel ? (previo?.tarjeta && previo.tarjeta !== "cerrada" ? previo.tarjeta : "cerrada") : "cerrada"); aplicarAjustes();
  if (previo?.dock) setDock(true);
  if (previo?.elegido && modelo.get(previo.elegido)) seleccionarNodo(previo.elegido);
  requestAnimationFrame(frame);

  return {
    elegir, seleccionarNodo, enfocar, setModo, cam, vista, vistaLimpia, HOME, porNodo, setTarjeta, abrirSeccion, abrirPestaña, ajustes, estadoSinc,
    get tarjeta() { return tarjeta; }, get elegido() { return elegido; },
    cuadroMs: () => Math.round(msCuadro() * 10) / 10,
    /* la nota activa de Obsidian: se resalta su edificio sin mover la cámara */
    seguir(ruta) { const id = modelo.nodoDeRuta(ruta); if (id && id !== elegido) seleccionarNodo(id, { sinPanel: $("#pin").hidden }); },
    estado() { return { vista: JSON.parse(JSON.stringify(vista)), goal: JSON.parse(JSON.stringify(cam.goal)), modo: cam.modo, elegido, tarjeta, dock: !$(".dock").classList.contains("min") }; },
    destruir() { vivo = false; limpieza.forEach(f => f()); intervalos.forEach(clearInterval); vistaNodo.destruir(); }
  };
}

/* Vista del nodo: el edificio elegido en alambre, en Canvas 2D (no necesita WebGL) */
function crearVistaNodo(host, etiquetaEl, oculta, etiqueta, vivo, on) {
  const c2 = document.createElement("canvas"), g = c2.getContext("2d"); host.prepend(c2);
  let foco = null, cerca = [], ang = -0.6, last = 0, w = 1, h = 1, activo = true;
  function size() { const dpr = Math.min(devicePixelRatio || 1, 2); w = host.clientWidth; h = host.clientHeight; if (!w) return; c2.width = w * dpr; c2.height = h * dpr; c2.style.width = w + "px"; c2.style.height = h + "px"; g.setTransform(dpr, 0, 0, dpr, 0, 0); draw(); }
  function proy(p, cx, cy, cz, R) {
    const ca = Math.cos(ang), sa = Math.sin(ang), x = p[0] - cx, z = p[2] - cz, y = p[1] - cy;
    const rx = x * ca - z * sa, rz = x * sa + z * ca, phi = 0.42, ry = y * Math.cos(phi) - rz * Math.sin(phi), dz = rz * Math.cos(phi) + y * Math.sin(phi) + R;
    const f = (h / 2) / Math.tan(15 * Math.PI / 180); return dz < 1 ? null : [w / 2 + rx * f / dz, h / 2 - ry * f / dz];
  }
  function aristas(p) {
    const c = Math.cos(p.ry), s = Math.sin(p.ry), [hw, hh, hd] = [p.s[0] / 2, p.s[1] / 2, p.s[2] / 2];
    const v = [[-1, -1, -1], [1, -1, -1], [1, -1, 1], [-1, -1, 1], [-1, 1, -1], [1, 1, -1], [1, 1, 1], [-1, 1, 1]].map(([a, b, d]) => [p.c[0] + a * hw * c + d * hd * s, p.c[1] + b * hh, p.c[2] - a * hw * s + d * hd * c]);
    return [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]].map(([i, j]) => [v[i], v[j]]);
  }
  function draw() {
    g.fillStyle = "#050505"; g.fillRect(0, 0, w, h);
    if (!foco) { g.fillStyle = "#6f6f6f"; g.font = "10px ui-monospace, monospace"; g.textAlign = "center"; g.fillText(t("noLocationAssigned"), w / 2, h / 2 + 3); return; }
    const alto = Math.min(foco.h, 190), cx = foco.x, cy = foco.base + alto * 0.45, cz = foco.z, R = Math.max(80, alto * 2.3);
    const linea = (a, b) => { const p = proy(a, cx, cy, cz, R), q = proy(b, cx, cy, cz, R); if (p && q) { g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); } };
    g.strokeStyle = "rgba(255,255,255,.1)"; g.lineWidth = 0.6; g.beginPath();
    for (let i = -4; i <= 4; i++) { linea([cx + i * 12, foco.base, cz - 48], [cx + i * 12, foco.base, cz + 48]); linea([cx - 48, foco.base, cz + i * 12], [cx + 48, foco.base, cz + i * 12]); } g.stroke();
    g.strokeStyle = "rgba(240,240,240,.22)"; g.lineWidth = 0.7; g.beginPath(); cerca.forEach(e => e.partes.forEach(p => aristas(p).forEach(([a, b]) => linea(a, b)))); g.stroke();
    g.strokeStyle = "rgba(245,245,245,.95)"; g.lineWidth = 1; g.beginPath(); foco.partes.forEach(p => aristas(p).forEach(([a, b]) => linea(a, b))); g.stroke();
  }
  function loop(t) { if (!activo || !vivo()) return; if (!document.hidden && foco && !oculta() && !reduce && t - last > 40) { ang = -0.6 + t * 0.00018; draw(); last = t; } requestAnimationFrame(loop); }
  const ro = new ResizeObserver(size); ro.observe(host); size(); requestAnimationFrame(loop);
  return { mostrar(e, todos) { foco = e; cerca = e ? todos.filter(o => o !== e && Math.hypot(o.x - e.x, o.z - e.z) < 40) : []; etiquetaEl.textContent = etiqueta(e); draw(); }, destruir() { activo = false; ro.disconnect(); } };
}
