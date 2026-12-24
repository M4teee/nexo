/* Interaction V2.0: connects the interface with the model and the scene. Embeddable: everything is looked up inside `root`,
   the keyboard only responds while Nexo has focus, and destroy() removes listeners, intervals and frames (needed inside Obsidian).
   It knows nothing about three.js or Obsidian: it uses the API of render.js and a `hostApi` with:
     openNode(node, { newTab })      opens the real document (plugin: workspace; page: obsidian://)
     reveal(node)                    shows it in the file explorer (optional)
     settings: { read(), save(obj) } the keys and values of these settings are saved by the host: they stay in Spanish
     update()                        forces a new read of the vault (optional)
     state                           sync text (optional) */
import { createCamera } from "./camera.js";
import { STATE_NAME, SHAPE_NAME, RESOURCE_SHAPE } from "./architecture.js";
import { CELL } from "./layout.js";
import { t, childTypeLabel, resourceText } from "./i18n.js";

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const reduce = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
const TOOL_STATUS = { get ok() { return t("statusActive"); }, get bad() { return t("statusInactive"); }, get off() { return t("statusNotInstalled"); } };
const KIND = { get foco() { return t("classFocus"); }, get soporte() { return t("classSupport"); }, get taller() { return t("classWorkshop"); } };
const ROAD_LEVEL = {
  get troncal() { return t("roadTrunk"); },
  get secundaria() { return t("roadSecondary"); },
  get servicio() { return t("roadService"); },
  get anillo() { return t("roadRing"); },
  get avenida() { return t("roadAvenue"); }
};
const cap = (s) => s ? s[0].toUpperCase() + s.slice(1) : "";
const shorten = (s, n = 30) => s.length > n ? s.slice(0, n - 1) + "…" : s;
const kb = (b) => b >= 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB";

export function startInteraction({ root, C, scene, hostApi = {}, previous = null }) {
  const { model, plan, buildings, traffic, timings } = C, org = model.org;
  const $ = (s) => root.querySelector(s), $$ = (s) => root.querySelectorAll(s);
  const cleanup = [], intervals = [];
  const on = (el, ev, fn, opt) => { el.addEventListener(ev, fn, opt); cleanup.push(() => el.removeEventListener(ev, fn, opt)); };
  let alive = true;
  const mapEl = $("#map");
  const byNode = new Map(); buildings.forEach(e => { if (e.node && !byNode.has(e.node)) byNode.set(e.node, e); });
  const vehicleById = new Map(traffic.map(v => [v.id, v]));
  const view = scene ? scene.view : { target: [0, 0, 0], r: 1000, theta: 0, phi: 0.9, ox: 0.5, w: 1, h: 1 };
  const CITY_BOX = [plan.bounds[0], 0, plan.bounds[1], plan.bounds[2], 200, plan.bounds[3]];
  const cam = createCamera(view, plan.bounds);
  const HOME = () => cam.frameBox(CITY_BOX, { phi: 0.86, theta: -0.16, y: 30, margin: 0.78 });
  if (previous?.view) { Object.assign(view, JSON.parse(JSON.stringify(previous.view))); Object.assign(cam.goal, JSON.parse(JSON.stringify(previous.goal || previous.view))); cam.mode = previous.mode || "libre"; }
  else { HOME(); cam.update(true); }

  let sel = org.agents[0], clean = false, card = "cerrada", showAreas = true, showLanes = false, selectedId = null, moving = true, dragging = false;

  /* ---------- Settings (saved by the host: the plugin's data.json or the browser) ---------- */
  const SETTINGS_DEFAULTS = { calidad: "alta", etiquetas: "todas", trafico: true, movimiento: reduce ? "inmediato" : "suave", abrirEn: "pestaña" };
  const settings = { ...SETTINGS_DEFAULTS, ...(hostApi.settings?.read?.() || {}) };
  const saveSettings = () => hostApi.settings?.save?.({ ...settings });
  const instant = () => settings.movimiento === "inmediato";
  function applySettings() {
    scene?.setMaxQuality?.(settings.calidad === "alta" ? 1.5 : 1);
    scene?.setAmbientTraffic?.(settings.trafico);
    showAreas = settings.etiquetas !== "ninguna"; $("#areas").setAttribute("aria-pressed", showAreas);
  }

  /* ---------- Adaptive labels ----------
     Priority: selected (0) > island (1) > tower (2) > document (3). They are placed from highest to lowest priority; one that
     collides with a placed label or with the silhouette of the selected building is dropped. Towers appear when the camera is
     near or their island is selected; documents, when it is very near or their group or tower is selected. */
  const labels = [];
  const addLabel = (text, kind, p, prio, node, dmax) => { const el = Object.assign(document.createElement("div"), { className: "area-lb " + kind, textContent: text }); el.style.opacity = 0; $("#overlay").appendChild(el); labels.push({ el, p, prio, node, dmax, w: 0, h: 0, on: false }); };
  plan.islands.forEach(I => addLabel(I.name.toUpperCase(), "isla-lb", [I.center[0], I.elev + 1, I.center[1] + I.radius * 0.82], 1, I.id, Infinity));
  plan.hubs.forEach(h => { const e = byNode.get(h.id); if (e) addLabel(model.get(h.id).name, "hito-lb", [e.x, e.top + 6, e.z], 2, h.id, 1600); });
  for (const e of buildings) if (e.type === "recurso" && model.get(e.node)?.type === "documento") addLabel(shorten(model.get(e.node).name), "doc-lb", [e.x, e.top + 3, e.z], 3, e.node, 340);
  let lastPlacement = 0;
  function placeLabels() {
    const s = selectedId && model.get(selectedId), selIsland = s?.island, selNode = selectedId;
    const occupied = [], collides = (r) => occupied.some(o => r[0] < o[2] && r[2] > o[0] && r[1] < o[3] && r[3] > o[1]);
    const selBuilding = selNode && byNode.get(selNode);
    if (selBuilding) { const pts = [[selBuilding.x - selBuilding.hw, selBuilding.base, selBuilding.z - selBuilding.hd], [selBuilding.x + selBuilding.hw, selBuilding.top, selBuilding.z + selBuilding.hd], [selBuilding.x - selBuilding.hw, selBuilding.top, selBuilding.z + selBuilding.hd], [selBuilding.x + selBuilding.hw, selBuilding.base, selBuilding.z - selBuilding.hd]].map(p => scene.projectPoint(p)).filter(Boolean); if (pts.length) occupied.push([Math.min(...pts.map(p => p[0])), Math.min(...pts.map(p => p[1])), Math.max(...pts.map(p => p[0])), Math.max(...pts.map(p => p[1]))]); }
    const anc = new Set(selNode ? [selNode, ...model.ancestors(selNode)] : []);
    const cands = labels.map(l => {
      const n = model.get(l.node), isSelected = l.node === selNode, d = scene.distance(l.p);
      let wanted = isSelected;
      if (!wanted && settings.etiquetas !== "ninguna") {
        if (l.prio === 1) wanted = true;
        else if (l.prio === 2) wanted = d < l.dmax || n.island === selIsland;
        else wanted = settings.etiquetas === "todas" && (d < l.dmax || anc.has(n.parent) || model.ancestors(l.node).some(a => a === selNode));
      }
      return { l, prio: isSelected ? 0 : l.prio, d, wanted };
    }).filter(c => c.wanted).sort((a, b) => a.prio - b.prio || a.d - b.d);
    const shown = new Set();
    for (const c of cands) {
      const p = scene.projectPoint(c.l.p); if (!p || p[0] < -40 || p[1] < -20 || p[0] > view.w + 40 || p[1] > view.h + 20) continue;
      if (!c.l.w) { c.l.w = c.l.el.offsetWidth || 80; c.l.h = c.l.el.offsetHeight || 14; }
      const r = [p[0] - c.l.w / 2 - 4, p[1] - c.l.h / 2 - 3, p[0] + c.l.w / 2 + 4, p[1] + c.l.h / 2 + 3];
      if (c.prio > 0 && collides(r)) continue;
      occupied.push(r); shown.add(c.l);
    }
    labels.forEach(l => { l.on = shown.has(l); l.el.style.opacity = l.on ? 1 : 0; l.el.classList.toggle("sel-lb", l.node === selNode); });
  }

  /* ---------- Tool markers (optional, from the profile), over the workshop's agents component or its first component ---------- */
  const markers = {};
  const toolsAnchor = () => { const T = org.workshop.children; return (T.find(N => N.shape === "antena") || T.find(N => N.id === org.hangar) || T[0])?.id || null; };
  org.agents.forEach((a, i) => {
    const e = byNode.get(toolsAnchor()); if (!e) return;
    const btn = document.createElement("button"); btn.className = "marker"; btn.setAttribute("aria-label", a.name);
    btn.innerHTML = `<span class="lb">${esc(a.id)}</span><span class="sq"></span>`; on(btn, "click", () => selectAgent(a));
    $("#overlay").appendChild(btn); markers[a.id] = { el: btn, p: [e.x + (i % 4 - 1.5) * 10, e.top + 6 + (i % 2) * 8, e.z], e };
  });

  function cardVisible() { return !clean && card === "abierta" && getComputedStyle($("#unit")).position === "absolute"; }
  function overlays() {
    if (!scene) return;
    for (const [id, m] of Object.entries(markers)) {
      const s = scene.projectPoint(m.p); m.el.hidden = !s || clean; if (s) { m.el.style.left = s[0] + "px"; m.el.style.top = s[1] + "px"; }
      const active = card !== "cerrada" && !!sel && id === sel.id; m.el.setAttribute("aria-pressed", active);
      m.el.classList.toggle("sin-lb", !active && scene.distance(m.p) > 700);
    }
    const now = performance.now(); if (now - lastPlacement > 100) { lastPlacement = now; placeLabels(); }
    labels.forEach(l => { const s = l.on && showAreas ? scene.projectPoint(l.p) : null; if (!s) { l.el.style.opacity = 0; return; } l.el.style.opacity = 1; l.el.style.left = s[0] + "px"; l.el.style.top = s[1] + "px"; });
    const m = (sel && markers[sel.id]); let svg = "";
    if (m && !m.el.hidden && cardVisible()) {
      const mr = mapEl.getBoundingClientRect(), cr = $("#unit .card").getBoundingClientRect(), s = scene.projectPoint(m.p);
      if (s) svg = `<line class="leader" x1="${cr.right - mr.left}" y1="${cr.top - mr.top + 150}" x2="${s[0] - 8}" y2="${s[1]}"/>`;
    }
    $("#lines").innerHTML = svg;
  }

  /* ---------- Loop: camera smoothing, keyboard and drawing (30 frames per second when still) ---------- */
  const keys = new Set();
  let lastDraw = 0, previousT = performance.now(), frameTimes = [];
  function frame(t) {
    if (!alive) return;
    const dt = Math.min(0.05, (t - previousT) / 1000); previousT = t;
    if (keys.size) {
      const k = (a, b) => (keys.has(a) || keys.has(b) ? 1 : 0);
      const forward = k("w", "arrowup") - k("s", "arrowdown"), right = k("d", "arrowright") - k("a", "arrowleft"), up = k("r", "pageup") - k("f", "pagedown");
      if (forward || right || up) { cam.move(forward, right, up, dt); switchToFree(); }
      if (keys.has("q")) cam.turn(1.3 * dt); if (keys.has("e")) cam.turn(-1.3 * dt);
      if (keys.has("z")) cam.tilt(-0.9 * dt); if (keys.has("x")) cam.tilt(0.9 * dt);
      if (keys.has("+") || keys.has("=")) cam.zoomBy(1 - 1.4 * dt); if (keys.has("-")) cam.zoomBy(1 + 1.4 * dt);
    }
    let mv = cam.update(instant());
    const ox = cardVisible() ? 0.62 : 0.5; if (Math.abs(ox - view.ox) > 0.001) { view.ox += (ox - view.ox) * (instant() ? 1 : 0.16); mv = true; } else view.ox = ox;
    if (mv !== moving) { moving = mv; scene && scene.setQuality(!mv && !dragging); }
    const visible = root.isConnected && mapEl.clientWidth > 0 && !document.hidden;
    if (scene && visible && (mv || dragging || t - lastDraw > 33)) {
      const t0 = performance.now(); scene.draw(instant() ? 0 : t); frameTimes.push(performance.now() - t0); if (frameTimes.length > 60) frameTimes.shift();
      overlays(); lastDraw = t;
    }
    requestAnimationFrame(frame);
  }
  const meanFrameMs = () => frameTimes.reduce((a, b) => a + b, 0) / Math.max(1, frameTimes.length);
  function resize() { if (scene && mapEl.clientWidth) scene.resize(mapEl.clientWidth, mapEl.clientHeight); }
  const ro = new ResizeObserver(resize); ro.observe(mapEl); cleanup.push(() => ro.disconnect());

  /* ---------- Camera modes ---------- */
  function setMode(m) { cam.mode = m; $$("#scale button").forEach(b => b.setAttribute("aria-pressed", b.dataset.z === m)); }
  function switchToFree() { if (cam.mode === "general") setMode("libre"); }
  on($("#scale"), "click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.z === "general") { HOME(); setMode("general"); }
    else if (b.dataset.z === "libre") setMode("libre");
    else { if (!selectedId) selectNode(plan.islands[0].id); focusOn(selectedId); setMode("foco"); }
  });
  function boxOf(id) {
    const n = model.get(id); if (!n) return null;
    let pts = [];
    const bounds = (e) => [[e.x - e.hw, e.base, e.z - e.hd], [e.x + e.hw, e.top, e.z + e.hd]];
    if (n.type === "isla") { const I = plan.island[id]; if (I) pts = [[I.center[0] - I.radius, I.elev, I.center[1] - I.radius], [I.center[0] + I.radius, (byNode.get(id)?.top || 120) * 0.7, I.center[1] + I.radius]]; }
    else if (n.type === "prompt") { const v = vehicleById.get(id); if (v) pts = v.pts; }
    else if (n.type === "relacion") { const a = plan.roads.find(e => e.id === id); if (a) pts = a.path; }
    else [id, ...model.descendants(id)].forEach(k => { const e = byNode.get(k); if (e) pts.push(...bounds(e)); });
    if (!pts.length) return null;
    const lo = [0, 1, 2].map(i => Math.min(...pts.map(p => p[i]))), hi = [0, 1, 2].map(i => Math.max(...pts.map(p => p[i])));
    return [lo[0], lo[1], lo[2], hi[0], hi[1], hi[2]];
  }
  function focusOn(id) {
    const c = id && boxOf(id); if (!c) return; const n = model.get(id);
    const margin = n.type === "isla" ? 0.85 : n.type === "prompt" || n.type === "relacion" ? 0.9 : n.type === "documento" ? 2.6 : 1.25;
    cam.frameBox(c, { phi: Math.min(view.phi, 1.05), margin }); setMode("foco");
  }

  /* ---------- Pointer: orbit, pan (right button or Shift), touch pinch, wheel towards the cursor ---------- */
  const canvas = mapEl.querySelector("canvas.gl") || mapEl, pointers = new Map();
  let drag = null, lastHover = 0, pinch = null;
  const local = (e) => { const r = mapEl.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  on(canvas, "contextmenu", (e) => e.preventDefault());
  on(canvas, "pointerdown", (e) => {
    root.focus({ preventScroll: true });
    pointers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture?.(e.pointerId); $("#hint").hidden = true;
    if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), m: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] }; drag = null; return; }
    const pan = e.button === 2 || e.shiftKey || e.ctrlKey || e.metaKey;
    drag = { x: e.clientX, y: e.clientY, pan, moved: false }; dragging = true; mapEl.classList.add("drag");
  });
  on(canvas, "pointermove", (e) => {
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, [e.clientX, e.clientY]);
    if (pinch && pointers.size === 2) {
      const [a, b] = [...pointers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      cam.zoomBy(pinch.d / Math.max(1, d)); cam.panBy(m[0] - pinch.m[0], m[1] - pinch.m[1], mapEl.clientHeight); pinch = { d, m }; switchToFree(); return;
    }
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.hypot(dx, dy) > 4) drag.moved = true;
      if (drag.pan) { cam.panBy(dx, dy, mapEl.clientHeight); if (cam.mode !== "libre") setMode("libre"); } else { cam.orbit(dx, dy); switchToFree(); }
      drag.x = e.clientX; drag.y = e.clientY; return;
    }
    if (!scene || e.pointerType === "touch" || performance.now() - lastHover < 70) return; lastHover = performance.now();
    const [x, y] = local(e), hit = scene.pickAt(x, y), h = $("#hint");
    if (hit) { const d = describe(hit); h.innerHTML = `<b>${esc(d.t)}</b><span>${esc(d.s)}</span>`; h.style.left = x + "px"; h.style.top = y + "px"; h.hidden = false; } else h.hidden = true;
  });
  const release = (e) => {
    pointers.delete(e.pointerId); if (pointers.size < 2) pinch = null;
    if (drag && !drag.moved && scene && e.type === "pointerup") { const [x, y] = local(e); selectHit(scene.pickAt(x, y)); }
    drag = null; dragging = false; mapEl.classList.remove("drag"); scene && scene.setQuality(true);
  };
  on(canvas, "pointerup", release); on(canvas, "pointercancel", release);
  on(canvas, "pointerleave", () => { $("#hint").hidden = true; });
  on(canvas, "dblclick", (e) => { if (!scene) return; const [x, y] = local(e), id = nodeOf(scene.pickAt(x, y)); if (id) { selectNode(id); focusOn(id); } });
  on(canvas, "wheel", (e) => {
    e.preventDefault();
    const [x, y] = local(e), f = Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * (e.ctrlKey ? 0.01 : 0.0022));
    cam.zoomBy(f, scene ? scene.pointOnPlane(x, y, cam.goal.target[1]) : null); switchToFree();
  }, { passive: false });
  on($("#zin"), "click", () => cam.zoomBy(1 / 1.3)); on($("#zout"), "click", () => cam.zoomBy(1.3));
  on($("#areas"), "click", (e) => { showAreas = !showAreas; e.currentTarget.setAttribute("aria-pressed", showAreas); });
  on($("#leg"), "click", (e) => { const l = $("#legend"), v = l.hidden; l.hidden = !v; e.currentTarget.setAttribute("aria-pressed", v); });
  on($("#lanes"), "click", (e) => { showLanes = !showLanes; e.currentTarget.setAttribute("aria-pressed", showLanes); drawRoutes(); });
  on($("#hide-all"), "click", () => toggleCleanView());
  on($("#home"), "click", () => { HOME(); setMode("general"); });
  on($("#actualizar"), "click", () => hostApi.update?.());
  // keyboard: only while Nexo has focus (inside Obsidian it does not interfere with the editor)
  on(root, "keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || /input|textarea|select/i.test(e.target.tagName)) return;
    const k = e.key.toLowerCase();
    if (k === "escape") { if (!$("#seccion").hidden) openSection("mapa"); else selectHit(null); e.stopPropagation(); return; }
    if (e.key === "?") { openSection("ayuda"); return; }
    if (k === "enter" && selectedId) { openNode(selectedId, e.shiftKey); return; }
    if (k === "h") { toggleCleanView(); return; }
    if (k === "0" || k === "home") { HOME(); setMode("general"); return; }
    if (k === "c" && selectedId) { focusOn(selectedId); return; }
    if (k === "backspace" && selectedId && model.get(selectedId)?.parent) { const p = model.get(selectedId).parent; selectNode(p); focusOn(p); e.preventDefault(); return; }
    if (["w", "a", "s", "d", "q", "e", "r", "f", "z", "x", "+", "=", "-", "arrowup", "arrowdown", "arrowleft", "arrowright", "pageup", "pagedown"].includes(k)) { keys.add(k); e.preventDefault(); e.stopPropagation(); }
  });
  on(root, "keyup", (e) => keys.delete(e.key.toLowerCase()));
  on(root, "blur", () => keys.clear());
  on(window, "blur", () => keys.clear());

  /* ---------- Clean view and panels ---------- */
  function toggleCleanView(force) { clean = typeof force === "boolean" ? force : !clean; $("#app").classList.toggle("limpia", clean); $("#hide-all").setAttribute("aria-pressed", clean); }
  function setCard(state) {
    card = state;
    $("#unit").hidden = state !== "abierta"; $("#show").hidden = state !== "minimizada"; $("#show-id").textContent = sel ? sel.id : "";
    $$(".ucard[data-agente]").forEach(c => c.setAttribute("aria-pressed", state !== "cerrada" && !!sel && c.dataset.agente === sel.id));
    if (state === "cerrada") $("#lines").innerHTML = "";
  }
  on($("#hide"), "click", () => setCard("minimizada")); on($("#cerrar"), "click", () => setCard("cerrada")); on($("#show"), "click", () => setCard("abierta"));
  on($("#details"), "click", () => { const id = toolsAnchor(); if (id && model.get(id)) { selectNode(id); focusOn(id); } });
  function setDock(isOpen) { $(".dock").classList.toggle("min", !isOpen); const b = $("#dock-min"); b.setAttribute("aria-expanded", isOpen); b.setAttribute("aria-label", isOpen ? t("dockHide") : t("dockShow")); if (isOpen) requestAnimationFrame(updateScrollbar); }
  on($("#dock-min"), "click", () => setDock($(".dock").classList.contains("min")));

  /* ---------- Descriptions and selection ---------- */
  function nodeOf(hit) {
    if (!hit) return null;
    if (hit.type === "edificio") return hit.e.node;
    if (hit.type === "vehiculo") return hit.v.id;
    if (hit.type === "via") return model.get(hit.road.node) ? hit.road.node : null;
    return null;
  }
  const folderOf = (r) => r.split("/").slice(0, -1).join("/") || t("rootFolder");
  function describe(hit) {
    if (hit.type === "ambiental") return { t: t("ambientFill"), s: t("ambientFillDesc", { island: model.get(hit.e.island)?.name || t("theIsland") }) };
    if (hit.type === "via" && !model.get(hit.road.node)) return { t: hit.road.name, s: `${ROAD_LEVEL[hit.road.kind] || ""} · ${hit.road.detail || ""}` };
    const n = model.get(nodeOf(hit)); if (!n) return { t: "—", s: "" };
    if (n.type === "isla") return { t: n.name, s: `${KIND[n.kind]} · ${n.data.folder}` };
    if (n.type === "nucleo") return { t: n.name, s: `${cap(childTypeLabel(n.data.childType, 1))} · ${STATE_NAME[n.data.state] || n.data.state}` };
    if (n.type === "documento") return { t: n.name, s: `${cap(resourceText(n.resource, "singular", model.org.resources[n.resource]?.singular || t("resDoc1")))} · ${folderOf(n.id)}` };
    if (n.type === "prompt") return { t: t("skillHover", { name: n.name }), s: shorten(n.data.description, 140) };
    if (n.type === "relacion") return { t: n.name, s: n.data.detail };
    return { t: n.name, s: "" };
  }
  function selectHit(hit) {
    const id = nodeOf(hit);
    if (!id) { selectedId = null; $("#pin").hidden = true; scene && scene.highlight(new Map()); drawRoutes(); nodeView.show((sel && markers[sel.id])?.e || null, buildings); lastPlacement = 0; return; }
    selectNode(id);
  }
  function selectNode(id, options = {}) {
    const n = model.get(id); if (!n) return;
    selectedId = id;
    const levels = new Map(), roadLevels = new Map(), vhs = new Set();
    const mark = (nid, level) => { const e = byNode.get(nid); if (e && !levels.has(e.id)) levels.set(e.id, level); };
    const markRoad = (roadId, level) => { if (!roadLevels.has(roadId)) roadLevels.set(roadId, level); };
    mark(id, "sel");
    model.ancestors(id).forEach(a => mark(a, "padre"));
    model.descendants(id).forEach(h => mark(h, "hijo"));
    model.related(id).forEach(r => { const m = model.get(r); if (m?.type === "prompt") vhs.add(r); else mark(r, "rel"); });
    if (n.type === "prompt") vhs.add(id);
    const towerOf = (k) => [k, ...model.ancestors(k)].find(a => model.get(a)?.type === "nucleo");
    if (n.type === "isla") { markRoad(`anillo:${id}`, "sel"); n.children.forEach(h => markRoad(`avenida:${h}`, "hijo")); model.relationsOf(id).forEach(r => markRoad(r, "rel")); }
    else if (towerOf(id)) { const k = towerOf(id); markRoad(`avenida:${k}`, k === id ? "sel" : "padre"); markRoad(`anillo:${n.island}`, "padre"); }
    if (n.type === "relacion") { markRoad(id, "sel"); mark(n.data.from, "rel"); mark(n.data.to, "rel"); }
    scene && scene.highlight(levels, roadLevels, vhs);
    if (!options.noPanel) showPanel(n);
    lastPlacement = 0;
    drawRoutes();
    nodeView.show(byNode.get(id) || null, buildings);
  }
  function openNode(id, newTab = false) {
    const n = model.get(id); if (!n || !hostApi.openNode) return;
    hostApi.openNode(n, { newTab: newTab || settings.abrirEn === "pestaña" });
  }
  const canOpen = (n) => n && (n.type === "documento" || ((n.type === "isla" || n.type === "nucleo") && (n.data.path || n.data.external)));

  /* ---------- Context panel: different for each type ---------- */
  const lk = (id, text) => { const n = model.get(id); return n ? `<button class="lk" data-nodo="${esc(id)}" title="${esc(n.type === "documento" ? n.id : n.name)}">${esc(shorten(text ?? n.name, 34))}</button>` : ""; };
  const sec = (title, body) => body ? `<section><h3>${esc(title)}</h3>${body}</section>` : "";
  const list = (ids, max = 40) => ids.length ? `<div class="lks">${ids.slice(0, max).map(i => lk(i)).join("")}${ids.length > max ? `<span class="nota">${esc(t("andMore", { n: ids.length - max }))}</span>` : ""}</div>` : "";
  const plainText = (v) => String(v).replace(/\[\[([^\]|]+)(\|[^\]]+)?\]\]/g, (m, a, b) => b ? b.slice(1) : a.split("/").pop());
  const kv = (pairs) => `<dl>${pairs.filter(([, v]) => v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && !v.length)).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(Array.isArray(v) ? v.map(plainText).join(", ") : plainText(v))}</dd>`).join("")}</dl>`;
  const promptsOf = (id) => model.prompts().filter(p => model.touches(p, id)).map(p => p.id);
  const countDocs = (id) => model.descendants(id).filter(k => model.get(k)?.type === "documento").length;
  function showPanel(n) {
    let type = "", body = "", path = "";
    const d = n.data;
    if (n.type === "isla") {
      type = `${KIND[n.kind]}`; path = d.path || d.folder;
      const towers = n.children.filter(h => model.get(h).type === "nucleo"), groups = n.children.filter(h => model.get(h).type === "recurso");
      body = (d.description ? `<p>${esc(d.description)}</p>` : "")
        + kv([[t("fieldFolder"), d.folder], [t("fieldDocuments"), countDocs(n.id)], [d.files?.rules?.split("/").pop() || "AGENTS.md", d.files?.rules], [d.files?.state?.split("/").pop() || t("fieldStatus"), d.files?.state]])
        + sec(`${cap(childTypeLabel(d.childType, towers.length))} (${towers.length})`, list(towers))
        + sec(t("secGroups"), list(groups))
        + sec(t("secRelations"), list(model.relationsOf(n.id)))
        + sec(t("secSkills"), list(promptsOf(n.id)))
        + (d.doc ? `<p class="doc">${esc(t("ruleLabel", { rule: d.doc }))}</p>` : "");
    } else if (n.type === "nucleo") {
      type = `${cap(childTypeLabel(d.childType, 1))} · ${STATE_NAME[d.state] || d.state}`; path = d.path || d.folder;
      const e = model.linksOf(n.id);
      body = (d.description ? `<p>${esc(d.description)}</p>` : "")
        + kv([[t("fieldDocuments"), countDocs(n.id)], [d.files?.rules?.split("/").pop() || "AGENTS.md", d.files?.rules], ...Object.entries(d.props || {}).filter(([k]) => !["aliases"].includes(k)).map(([k, v]) => [k, v])])
        + sec(t("secBelongsTo"), list([n.parent]))
        + sec(t("secGroups"), list(n.children))
        + sec(t("secLinksTo"), list(e.outgoing)) + sec(t("secLinkedBy"), list(e.incoming))
        + sec(t("secSkills"), list(promptsOf(n.id)));
    } else if (n.type === "recurso") {
      const resName = resourceText(n.resource, "nombre", d.name), resDesc = resourceText(n.resource, "descripcion", d.description);
      type = t("groupType", { name: resName });
      body = (resDesc ? `<p>${esc(resDesc)}</p>` : "")
        + kv([[t("fieldLivesIn"), d.livesIn], [t("fieldCreatedWith"), d.createdWith], [t("fieldDrawnAs"), SHAPE_NAME[RESOURCE_SHAPE[n.resource]]]])
        + sec(t("secBelongsTo"), list([n.parent]))
        + sec(t("secDocumentsCount", { n: n.children.length }), list(n.children, 60))
        + sec(t("secSkillsUsing"), list(promptsOf(n.id)))
        + (d.doc ? `<p class="doc">${esc(t("ruleLabel", { rule: d.doc }))}</p>` : "");
    } else if (n.type === "documento") {
      const R = org.resources[n.resource] || {}, e = model.linksOf(n.id);
      type = `${cap(resourceText(n.resource, "singular", R.singular || t("resDoc1")))}`; path = d.path || n.id;
      body = kv([[t("fieldSize"), kb(d.size || 0)], ...Object.entries(d.props || {}).map(([k, v]) => [k, v])])
        + sec(t("secBelongsTo"), list([n.parent, model.get(n.parent)?.parent].filter(Boolean)))
        + sec(t("secLinksToCount", { n: e.outgoing.length }), list(e.outgoing)) + sec(t("secLinkedByCount", { n: e.incoming.length }), list(e.incoming))
        + sec(t("secSkillsType"), list(promptsOf(n.id)));
    } else if (n.type === "relacion") {
      type = t("relationType", { level: ROAD_LEVEL[d.level] || d.level });
      body = `<p>${esc(d.detail)}</p>` + sec(t("secConnects"), list([d.from, d.to]))
        + sec(t("secExamples"), `<div class="lks">${d.examples.map(([a, b]) => `${lk(a)}<span class="nota">→</span>${lk(b)}`).join("<br>")}</div>`);
    } else if (n.type === "prompt") {
      const toolNames = org.agents.filter(a => a.skills > 0).map(a => a.name);
      type = t("skillType"); path = d.path || "";
      body = `<p>${esc(d.description)}</p>`
        + kv([[t("fieldTask"), d.task], [t("fieldModel"), d.model], [t("fieldLinkedIn"), toolNames.join(", ")], [t("fieldRoute"), d.documented ? t("routeProfile") : t("routeInferred")]])
        + sec(t("secVisits"), list(d.stops));
    }
    const actions = canOpen(n) ? `<div class="acciones"><button data-acc="abrir" title="${esc(t("openActionTitle"))}">${esc(t("openInObsidian"))}</button>${hostApi.reveal && n.type !== "isla" && !d.external ? `<button class="sec" data-acc="revelar">${esc(t("revealInExplorer"))}</button>` : ""}</div>` : "";
    const pin = $("#pin");
    pin.innerHTML = `<div class="pin-hd"><div><span class="pin-tipo">${esc(type)}</span><b>${esc(n.name)}</b>${path ? `<span class="ruta">${esc(path)}</span>` : ""}</div><button id="pin-c" aria-label="${esc(t("frameAria"))}" title="${esc(t("frameTitle"))}"><svg viewBox="0 0 12 12"><path d="M1 4V1h3M8 1h3v3M11 8v3H8M4 11H1V8"/></svg></button><button id="pin-m" aria-label="${esc(t("minimizePanel"))}" aria-expanded="true">–</button><button id="pin-x" aria-label="${esc(t("clearSelection"))}">×</button></div><div class="pin-body">${actions}${body}</div>`;
    pin.hidden = false; pin.classList.remove("min");
    $("#pin-x").onclick = () => selectHit(null);
    $("#pin-c").onclick = () => focusOn(selectedId);
    $("#pin-m").onclick = (e) => { const min = !pin.classList.contains("min"); pin.classList.toggle("min", min); e.currentTarget.setAttribute("aria-expanded", !min); };
  }
  on($("#pin"), "click", (e) => {
    const a = e.target.closest("[data-acc]");
    if (a) { if (a.dataset.acc === "abrir") openNode(selectedId, e.shiftKey); if (a.dataset.acc === "revelar") hostApi.reveal?.(model.get(selectedId)); return; }
    const b = e.target.closest("[data-nodo]"); if (b) { selectNode(b.dataset.nodo); focusOn(b.dataset.nodo); }
  });

  /* ---------- Drawn routes: explicit links and containment paths ---------- */
  const flightLoop = (v) => v.pts.map((p, i) => [p, v.pts[(i + 1) % v.pts.length]]);
  function streetRoute(a, b) {
    const g = (v) => Math.round(v / CELL) * CELL, y = Math.max(a.base, b.base) + 0.35;
    const P = [[a.x, y, a.z], [g(a.x), y, a.z], [g(a.x), y, g(b.z)], [g(b.x), y, g(b.z)], [g(b.x), y, b.z], [b.x, y, b.z]];
    return P.slice(0, -1).map((p, i) => [p, P[i + 1]]);
  }
  const arc = (a, b) => { const h = Math.max(a.top, b.top) + 12 + Math.hypot(a.x - b.x, a.z - b.z) * 0.12, P = []; for (let i = 0; i <= 16; i++) { const t = i / 16; P.push([a.x + (b.x - a.x) * t, a.top + (b.top - a.top) * t + Math.sin(Math.PI * t) * (h - Math.max(a.top, b.top)), a.z + (b.z - a.z) * t]); } return P.slice(0, -1).map((p, i) => [p, P[i + 1]]); };
  function drawRoutes() {
    if (!scene) return;
    const n = selectedId && model.get(selectedId);
    if (n && n.type === "prompt" && vehicleById.get(n.id)) { scene.setRoutes(flightLoop(vehicleById.get(n.id)), { dashed: true }); return; }
    if (n && (n.type === "documento" || n.type === "nucleo")) {
      const a = byNode.get(n.id), segs = [];
      if (a) {
        const e = model.linksOf(n.id);
        [...e.outgoing, ...e.incoming].map(k => byNode.get(k)).filter(Boolean).forEach(b => segs.push(...arc(a, b)));
        const tower = model.ancestors(n.id).find(k => model.get(k)?.type === "nucleo"), c = tower && byNode.get(tower);
        if (c && n.type === "documento") segs.push(...streetRoute(a, c));
      }
      scene.setRoutes(segs); return;
    }
    if (n && n.type === "recurso") { const tower = model.ancestors(n.id).find(k => model.get(k)?.type === "nucleo" || model.get(k)?.type === "isla"), c = byNode.get(tower); scene.setRoutes(c ? n.children.map(h => byNode.get(h)).filter(Boolean).flatMap(b => streetRoute(c, b)) : []); return; }
    if (showLanes) { scene.setRoutes(traffic.flatMap(flightLoop), { dashed: true, opacity: 0.35 }); return; }
    scene.setRoutes([]);
  }

  /* ---------- Tool card ---------- */
  const nodeView = createNodeView($("#view"), $("#vlabel"), () => card !== "abierta" || clean, (e) => e ? (model.get(e.node)?.name || e.shape) : "", () => alive, on);
  function selectAgent(a, openCard = true) {
    sel = a; if (openCard) setCard("abierta");
    $("#u-chip").innerHTML = `<span class="dot ${esc(a.state)}"></span>${esc(TOOL_STATUS[a.state])}`; $("#u-id").textContent = a.id; $("#show-id").textContent = a.id;
    const total = org.prompts.length || 8, onn = a.skills;
    $("#u-cuota").innerHTML = a.skills ? `${esc(t("ofTotal", { n: onn, total }))} <span class="ticks">${Array.from({ length: total }, (_, i) => `<i class="${i < onn ? "" : "off"}"></i>`).join("")}</span>` : "—";
    $("#u-ses").textContent = a.instructions; $("#u-ctx").className = "v"; $("#u-ctx").textContent = a.name;
    $("#p-txt").textContent = a.skillDetails.toUpperCase();
    const pr = a.skills ? Math.round(onn / total * 100) : 0, bars = Math.round(pr / 100 * 34);
    $("#p-bars").innerHTML = Array.from({ length: 34 }, (_, i) => `<i class="${i < bars ? "" : "off"}"></i>`).join(""); $("#p-val").textContent = a.skills ? pr + "%" : "—";
    $$(".ucard[data-agente]").forEach(c => c.setAttribute("aria-pressed", card !== "cerrada" && c.dataset.agente === a.id));
    if (!selectedId) nodeView.show(markers[a.id]?.e || null, buildings);
  }

  /* ---------- Bottom panel ---------- */
  const arrow = `<svg viewBox="0 0 10 10"><path d="M2 8l6-6M3.5 2H8v4.5"/></svg>`;
  function renderTab(name) {
    const u = $("#units");
    if (name === "herramientas") u.innerHTML = org.agents.map(a => `<button class="ucard brk" data-agente="${esc(a.id)}" aria-pressed="${card !== "cerrada" && a.id === sel.id}" title="${esc(t("openToolCard", { name: a.name }))}"><span class="chip"><span class="dot ${esc(a.state)}"></span>${esc(a.skills ? t("chipSkills", { n: a.skills }) : a.state === "off" ? t("statusNotInstalled") : t("statusActive"))}</span><b>${esc(a.id)}</b><span class="go">${arrow}</span></button>`).join("");
    if (name === "focos") u.innerHTML = model.allIslands.map(I => `<button class="ucard brk" data-nodo="${esc(I.id)}"><span class="chip"><span class="dot ${I.kind === "foco" ? "ok" : "off"}"></span>${esc(t("chipDocs", { n: countDocs(I.id) }))}</span><b>${esc(I.name.toUpperCase())}</b><span class="go">${arrow}</span></button>`).join("");
    if (name === "prompts") u.innerHTML = model.prompts().map(p => `<button class="ucard brk" data-nodo="${esc(p.id)}"><span class="chip"><span class="dot ${vehicleById.has(p.id) ? "ok" : "off"}"></span>${esc((p.data.task || (vehicleById.has(p.id) ? t("skillFlying") : t("skillIdle"))).toUpperCase())}</span><b>${esc(p.name.toUpperCase())}</b><span class="go">${arrow}</span></button>`).join("");
    if (name === "estadisticas") {
      const st = scene ? scene.stats() : {}, countType = (t0) => [...model.nodes.values()].filter(n => n.type === t0).length;
      const rows = [[t("statFiles"), org.count.files], [t("statDocs"), countType("documento")], [t("statLinks"), org.count.links], [t("statTowers"), countType("nucleo")], [t("statIslands"), plan.islands.length], [t("statRoads"), plan.roads.length], [t("statVehicles"), traffic.length], [t("statBuildings"), `${buildings.length}`], [t("statDrawCalls"), st.calls ?? "—"], [t("statGeneration"), `${timings.generationMs} ms`], [t("statFrame"), `${meanFrameMs().toFixed(1)} ms`]];
      u.innerHTML = rows.map(([k, v]) => `<div class="ucard brk stat"><span class="chip">${esc(k.toUpperCase())}</span><b>${esc(v)}</b></div>`).join("");
    }
    u.querySelectorAll("[data-agente]").forEach(c => c.onclick = () => selectAgent(org.agents.find(a => a.id === c.dataset.agente)));
    u.querySelectorAll("[data-nodo]").forEach(c => c.onclick = () => { selectNode(c.dataset.nodo); focusOn(c.dataset.nodo); });
    u.scrollLeft = 0; updateScrollbar();
  }
  function openTab(name) { $$("#dtabs button[data-tab]").forEach(x => x.setAttribute("aria-selected", x.dataset.tab === name)); setDock(true); renderTab(name); }
  on($("#dtabs"), "click", (e) => { const b = e.target.closest("button[data-tab]"); if (b) openTab(b.dataset.tab); });
  function updateScrollbar() { const u = $("#units"), t = $("#thumb"); if (!u || !t) return; t.style.width = Math.min(100, u.clientWidth / Math.max(u.scrollWidth, 1) * 100) + "%"; t.style.left = (u.scrollLeft / Math.max(u.scrollWidth, 1) * 100) + "%"; }
  on($("#units"), "scroll", updateScrollbar);
  on($("#sl"), "click", () => { $("#units").scrollLeft -= 220; }); on($("#sr"), "click", () => { $("#units").scrollLeft += 220; });

  /* ---------- Sections: Map, Overview, Settings, Help (top bar and rail) ---------- */
  function markSection(s) { $$("#nav button[data-sec], .rail .ic[data-sec]").forEach(b => { const v = b.dataset.sec === s; if (b.classList.contains("ic")) { if (b.dataset.sec !== "mapa") b.setAttribute("aria-pressed", String(v)); } else if (v) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); }); }
  function openSection(s) {
    const box = $("#seccion");
    if (s === "focos") { openTab("focos"); s = "mapa"; }
    markSection(s);
    if (s === "mapa") { box.hidden = true; return; }
    const closeButton = `<button id="sec-x" aria-label="${esc(t("backToMap"))}">×</button>`;
    if (s === "resumen") {
      const rows = model.allIslands.map(I => { const n = model.get(I.id), tower = n.children.filter(h => model.get(h).type === "nucleo").length; return `<tr><td><button class="lk" data-nodo="${esc(I.id)}">${esc(I.name)}</button></td><td>${esc(KIND[I.kind])}</td><td>${esc(I.folder)}</td><td>${tower ? `${tower} ${esc(childTypeLabel(I.childType, tower))}` : "—"}</td><td>${countDocs(I.id)}</td></tr>`; }).join("");
      const warningsHtml = org.warnings.length ? `<p class="avisos">${org.warnings.map(esc).join("<br>")}</p>` : "";
      box.innerHTML = `<header><h2>${esc(t("overviewTitle", { vault: org.vault }))}</h2>${closeButton}</header><p>${esc(t("overviewSummary", { status: hostApi.state || org.date, files: org.count.files, links: org.count.links, relations: org.relations.length, skills: org.prompts.length }))}</p>${warningsHtml}<table><thead><tr><th>${esc(t("colIsland"))}</th><th>${esc(t("colKind"))}</th><th>${esc(t("colFolder"))}</th><th>${esc(t("colTowers"))}</th><th>${esc(t("colDocuments"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    }
    if (s === "ajustes") {
      const op = (k, title, options) => `<div class="op"><span>${esc(title)}</span><span class="seg" data-aj="${k}">${options.map(([v, l]) => `<button data-v="${v}" aria-pressed="${String(settings[k]) === String(v)}">${esc(l)}</button>`).join("")}</span></div>`;
      box.innerHTML = `<header><h2>${esc(t("settings"))}</h2>${closeButton}</header><p>${hostApi.settings?.savedIn ? esc(hostApi.settings.savedIn) : esc(t("settingsSavedBrowser"))}</p>`
        + op("calidad", t("optQuality"), [["alta", t("optQualityHigh")], ["ahorro", t("optQualityLow")]])
        + op("etiquetas", t("optLabels"), [["todas", t("optLabelsAll")], ["principales", t("optLabelsMain")], ["ninguna", t("optLabelsNone")]])
        + op("trafico", t("optTraffic"), [[true, t("optVisible")], [false, t("optHidden")]])
        + op("movimiento", t("optMotion"), [["suave", t("optSmooth")], ["inmediato", t("optInstant")]])
        + op("abrirEn", t("optOpenIn"), [["pestaña", t("optNewTab")], ["actual", t("optCurrentTab")]]);
      box.querySelectorAll(".seg button").forEach(b => b.onclick = () => { const k = b.parentElement.dataset.aj, v = b.dataset.v; settings[k] = v === "true" ? true : v === "false" ? false : v; saveSettings(); applySettings(); openSection("ajustes"); });
    }
    if (s === "ayuda") {
      box.innerHTML = `<header><h2>${esc(t("helpControls"))}</h2>${closeButton}</header>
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
      $("#ver-leyenda").onclick = () => { $("#legend").hidden = false; $("#leg").setAttribute("aria-pressed", true); openSection("mapa"); };
    }
    box.hidden = false;
    $("#sec-x").onclick = () => openSection("mapa");
    box.querySelectorAll("[data-nodo]").forEach(b => b.onclick = () => { openSection("mapa"); selectNode(b.dataset.nodo); focusOn(b.dataset.nodo); });
  }
  $$("#nav button[data-sec], .rail .ic[data-sec]").forEach(b => on(b, "click", () => openSection(b.dataset.sec)));
  $$(".rail .ic[data-part]").forEach(b => on(b, "click", () => hostApi.goTo?.(b.dataset.part)));

  const clock = () => { const r = $("#reloj"); if (r) r.textContent = new Date().toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false }); };
  clock(); intervals.push(setInterval(clock, 30000));
  const setSyncStatus = (text, warning = false) => { $("#sinc-t").textContent = text; $("#sinc").classList.toggle("aviso", warning); };
  setSyncStatus(hostApi.state || t("syncStatusFallback", { vault: org.vault.toUpperCase(), n: org.count.files }), org.warnings.length > 0);
  if (org.warnings.length) $("#sinc").title = org.warnings.join("\n");

  if (!org.agents.length) { const b = $('#dtabs button[data-tab="herramientas"]'); if (b) b.hidden = true; $$("#dtabs button[data-tab]").forEach(x => x.setAttribute("aria-selected", x.dataset.tab === "focos")); }
  renderTab(org.agents.length ? "herramientas" : "focos"); resize(); if (sel) selectAgent(sel, false); setCard(sel ? (previous?.card && previous.card !== "cerrada" ? previous.card : "cerrada") : "cerrada"); applySettings();
  if (previous?.dock) setDock(true);
  if (previous?.selectedId && model.get(previous.selectedId)) selectNode(previous.selectedId);
  requestAnimationFrame(frame);

  return {
    selectHit, selectNode, focusOn, setMode, cam, view, toggleCleanView, HOME, byNode, setCard, openSection, openTab, settings, setSyncStatus,
    get card() { return card; }, get selectedId() { return selectedId; },
    frameMs: () => Math.round(meanFrameMs() * 10) / 10,
    /* Obsidian's active note: highlights its building without moving the camera */
    follow(path) { const id = model.nodeOfPath(path); if (id && id !== selectedId) selectNode(id, { noPanel: $("#pin").hidden }); },
    state() { return { view: JSON.parse(JSON.stringify(view)), goal: JSON.parse(JSON.stringify(cam.goal)), mode: cam.mode, selectedId, card, dock: !$(".dock").classList.contains("min") }; },
    destroy() { alive = false; cleanup.forEach(f => f()); intervals.forEach(clearInterval); nodeView.destroy(); }
  };
}

/* Node view: the selected building as a wireframe, in Canvas 2D (needs no WebGL) */
function createNodeView(host, labelEl, isHidden, label, alive, on) {
  const c2 = document.createElement("canvas"), g = c2.getContext("2d"); host.prepend(c2);
  let focused = null, nearby = [], ang = -0.6, last = 0, w = 1, h = 1, active = true;
  function size() { const dpr = Math.min(devicePixelRatio || 1, 2); w = host.clientWidth; h = host.clientHeight; if (!w) return; c2.width = w * dpr; c2.height = h * dpr; c2.style.width = w + "px"; c2.style.height = h + "px"; g.setTransform(dpr, 0, 0, dpr, 0, 0); draw(); }
  function projectWire(p, cx, cy, cz, R) {
    const ca = Math.cos(ang), sa = Math.sin(ang), x = p[0] - cx, z = p[2] - cz, y = p[1] - cy;
    const rx = x * ca - z * sa, rz = x * sa + z * ca, phi = 0.42, ry = y * Math.cos(phi) - rz * Math.sin(phi), dz = rz * Math.cos(phi) + y * Math.sin(phi) + R;
    const f = (h / 2) / Math.tan(15 * Math.PI / 180); return dz < 1 ? null : [w / 2 + rx * f / dz, h / 2 - ry * f / dz];
  }
  function boxEdges(p) {
    const c = Math.cos(p.ry), s = Math.sin(p.ry), [hw, hh, hd] = [p.s[0] / 2, p.s[1] / 2, p.s[2] / 2];
    const v = [[-1, -1, -1], [1, -1, -1], [1, -1, 1], [-1, -1, 1], [-1, 1, -1], [1, 1, -1], [1, 1, 1], [-1, 1, 1]].map(([a, b, d]) => [p.c[0] + a * hw * c + d * hd * s, p.c[1] + b * hh, p.c[2] - a * hw * s + d * hd * c]);
    return [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]].map(([i, j]) => [v[i], v[j]]);
  }
  function draw() {
    g.fillStyle = "#050505"; g.fillRect(0, 0, w, h);
    if (!focused) { g.fillStyle = "#6f6f6f"; g.font = "10px ui-monospace, monospace"; g.textAlign = "center"; g.fillText(t("noLocationAssigned"), w / 2, h / 2 + 3); return; }
    const height = Math.min(focused.h, 190), cx = focused.x, cy = focused.base + height * 0.45, cz = focused.z, R = Math.max(80, height * 2.3);
    const line = (a, b) => { const p = projectWire(a, cx, cy, cz, R), q = projectWire(b, cx, cy, cz, R); if (p && q) { g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); } };
    g.strokeStyle = "rgba(255,255,255,.1)"; g.lineWidth = 0.6; g.beginPath();
    for (let i = -4; i <= 4; i++) { line([cx + i * 12, focused.base, cz - 48], [cx + i * 12, focused.base, cz + 48]); line([cx - 48, focused.base, cz + i * 12], [cx + 48, focused.base, cz + i * 12]); } g.stroke();
    g.strokeStyle = "rgba(240,240,240,.22)"; g.lineWidth = 0.7; g.beginPath(); nearby.forEach(e => e.parts.forEach(p => boxEdges(p).forEach(([a, b]) => line(a, b)))); g.stroke();
    g.strokeStyle = "rgba(245,245,245,.95)"; g.lineWidth = 1; g.beginPath(); focused.parts.forEach(p => boxEdges(p).forEach(([a, b]) => line(a, b))); g.stroke();
  }
  function loop(t) { if (!active || !alive()) return; if (!document.hidden && focused && !isHidden() && !reduce && t - last > 40) { ang = -0.6 + t * 0.00018; draw(); last = t; } requestAnimationFrame(loop); }
  const ro = new ResizeObserver(size); ro.observe(host); size(); requestAnimationFrame(loop);
  return { show(e, all) { focused = e; nearby = e ? all.filter(o => o !== e && Math.hypot(o.x - e.x, o.z - e.z) < 40) : []; labelEl.textContent = label(e); draw(); }, destroy() { active = false; ro.disconnect(); } };
}
