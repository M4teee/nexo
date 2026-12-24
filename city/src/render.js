/* Representation V3 with three.js. It only draws what model, layout, architecture and traffic already decided.
   Budget: buildings in 3 InstancedMesh + light panels; signs with their own texture (few); one mesh for all road decks;
   pillars, frames and ribs instanced; vehicles in 5 InstancedMesh. No real-time shadows or post-processing.
   Facades: the window pattern is averaged when a window covers less than ~3 pixels (no noise at a distance). */
import * as THREE from "three";
import { signAt } from "./architecture.js";
import { ROAD_WIDTH } from "./layout.js";
import { stateAt, ambientStateAt, VEHICLE_SCALE } from "./traffic.js";

const COLOR = { background: 0x1b1c1d, water: 0x151617, island: 0x27282a, promenade: 0x202122, via: 0x323335, light: 0xe4e4e4 };
const MAT_COLOR = [0x3b3c3e, 0x2b2d30, 0x46494d, 0x8c8c8c]; // concrete, metal, glass, pale
export const HIGHLIGHT_LEVEL = { sel: 2.1, padre: 1.65, hijo: 1.45, rel: 1.32 };

export function createScene(host, plan, buildings, traffic, options = {}) {
  const renderer = options.renderer || new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.domElement.className = "gl";
  host.prepend(renderer.domElement);

  const scene = emptyScene();
  const camera = new THREE.PerspectiveCamera(34, 1, 2, 9000);

  buildIslands(scene, plan);
  const roads = buildRoads(scene, plan);
  const bld = buildBuildings(scene, buildings);
  const veh = buildVehicles(scene, traffic, options.ambient || []);

  const lines = new THREE.Group(); scene.add(lines);
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), v3 = new THREE.Vector3();
  const view = { target: [0, 0, 0], r: 600, theta: 0, phi: 0.9, ox: 0.5, w: 1, h: 1 };
  const eye = [0, 0, 0];
  let ratioMax = 1.5;

  function applyCamera() {
    const { target: t, r, theta, phi } = view;
    eye[0] = t[0] + r * Math.sin(phi) * Math.sin(theta); eye[1] = t[1] + r * Math.cos(phi); eye[2] = t[2] + r * Math.sin(phi) * Math.cos(theta);
    // collision: the camera is never inside a building or below the ground
    if (options.minHeight) eye[1] = Math.max(eye[1], options.minHeight(eye[0], eye[2]));
    camera.position.set(eye[0], eye[1], eye[2]);
    camera.lookAt(t[0], t[1], t[2]);
    camera.setViewOffset(view.w, view.h, -(view.ox - 0.5) * view.w, 0, view.w, view.h);
    camera.updateMatrixWorld();
  }
  function castRay(x, y) { ndc.set(x / view.w * 2 - 1, -(y / view.h) * 2 + 1); ray.setFromCamera(ndc, camera); return ray; }

  return {
    renderer, scene, camera, view, eye,
    resize(w, h) { view.w = w; view.h = h; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); },
    setQuality(high) { renderer.setPixelRatio(high ? Math.min(devicePixelRatio || 1, ratioMax) : 0.75); renderer.setSize(view.w, view.h, false); },
    setMaxQuality(r) { ratioMax = r; this.setQuality(true); },
    setAmbientTraffic(v) { veh.ambient(v); },
    draw(t) { applyCamera(); veh.update(t, eye); renderer.render(scene, camera); },
    projectPoint(p) { v3.set(p[0], p[1], p[2]).project(camera); if (v3.z > 1) return null; return [(v3.x + 1) / 2 * view.w, (1 - v3.y) / 2 * view.h]; },
    distance(p) { return Math.hypot(p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]); },
    // point of the horizontal plane y = planeY under the cursor (to zoom towards the cursor)
    pointOnPlane(x, y, planeY) { const r = castRay(x, y), d = r.ray.direction, o = r.ray.origin; if (Math.abs(d.y) < 1e-4) return null; const k = (planeY - o.y) / d.y; return k > 0 ? [o.x + d.x * k, planeY, o.z + d.z * k] : null; },
    pickAt(x, y) {
      castRay(x, y);
      const hits = ray.intersectObjects([...veh.meshes, ...bld.meshes, ...bld.labels, ...roads.meshes], false);
      for (const h of hits) {
        const u = h.object.userData;
        if (u.vehicles) return { type: "vehiculo", v: traffic[h.instanceId] };
        if (u.building !== undefined) return { type: "edificio", e: buildings[u.building] };
        if (u.owner) { const k = u.owner[h.instanceId]; if (k >= 0) { const e = buildings[k]; return { type: e.ambient ? "ambiental" : "edificio", e }; } }
        if (u.ranges) { const r = u.ranges.find(([a, b]) => h.faceIndex >= a && h.faceIndex < b); if (r) return { type: "via", road: r[2] }; }
      }
      return null;
    },
    /* levels: Map(building id → "sel" | "padre" (parent) | "hijo" (child) | "rel"); empty = no selection (nothing is dimmed) */
    highlight(levels, roadLevels_, vehicles_) { bld.highlight(levels); roads.highlight(roadLevels_ || new Map()); veh.highlight(vehicles_ || new Set(), levels.size > 0); },
    setRoutes(segs, opts = {}) {
      lines.clear(); if (!segs || !segs.length) return;
      const pos = []; segs.forEach(([a, b]) => pos.push(...a, ...b));
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      const m = opts.dashed ? new THREE.LineDashedMaterial({ color: 0xffffff, dashSize: 4, gapSize: 3, transparent: true, opacity: opts.opacity ?? 0.9 }) : new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: opts.opacity ?? 0.95 });
      const l = new THREE.LineSegments(g, m); if (opts.dashed) l.computeLineDistances(); lines.add(l);
    },
    /* frees the GPU when the view closes or the city is regenerated (otherwise Obsidian accumulates memory) */
    destroy() {
      disposeScene(scene);
      renderer.dispose(); renderer.forceContextLoss?.(); renderer.domElement.remove();
    },
    stats() { return { calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, instances: bld.total, labels: bld.labels.length }; }
  };
}

/* The air of the city: its background, fog, lights and water */
export function emptyScene() {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(COLOR.background);
  scene.fog = new THREE.Fog(COLOR.background, 1300, 3600);
  scene.add(new THREE.HemisphereLight(0xd9dbdd, 0x151515, 0.9));
  const sun = new THREE.DirectionalLight(0xffffff, 1.15); sun.position.set(-260, 420, 180); scene.add(sun);
  const water = new THREE.Mesh(new THREE.PlaneGeometry(12000, 12000), new THREE.MeshLambertMaterial({ color: COLOR.water }));
  water.rotation.x = -Math.PI / 2; water.position.y = -0.4; scene.add(water);
  return scene;
}
export function disposeScene(scene) {
  scene.traverse(o => {
    if (o.geometry) o.geometry.dispose();
    const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : [];
    ms.forEach(m => { if (m.map) m.map.dispose(); m.dispose(); });
  });
}

/* ---------- Islands: plinth, waterfront promenade, wall, coast road, plazas and streets ---------- */
export function buildIslands(scene, plan) {
  const islandMat = new THREE.MeshLambertMaterial({ color: COLOR.island }), promenadeMat = new THREE.MeshLambertMaterial({ color: COLOR.promenade });
  const coastLine = new THREE.LineBasicMaterial({ color: 0xc4c4c4 }), streetLine = new THREE.LineBasicMaterial({ color: 0x77797b }), edgeLine = new THREE.LineBasicMaterial({ color: 0xa9a9a9 });
  for (const I of plan.islands) {
    const plinth = extrudePlan(I.coast, I.elev + 1.5); plinth.translate(0, -1.5, 0); scene.add(new THREE.Mesh(plinth, islandMat));
    const promenade = extrudePlan(I.promenade, I.elev * 0.45 + 1.5); promenade.translate(0, -1.5, 0); scene.add(new THREE.Mesh(promenade, promenadeMat));
    scene.add(line(I.coast.map(([x, z]) => [x, I.elev + 0.06, z]), coastLine, true));
    scene.add(line(I.promenade.map(([x, z]) => [x, I.elev * 0.45 + 0.06, z]), edgeLine, true));
    const strips = I.coastRoad.map(([x, z]) => [x, I.elev + 0.05, z]);
    scene.add(new THREE.Mesh(ribbon(strips, 5, true), new THREE.MeshLambertMaterial({ color: 0x343537, side: THREE.DoubleSide })));
  }
  // plazas: pale ring at ground level around each tower with meaning
  for (const p of plan.plazas) { const I = plan.islands.find(i => Math.hypot(i.center[0] - p.x, i.center[1] - p.z) < i.radius * 1.1); const y = (I ? I.elev : 0) + 0.08; scene.add(line(Array.from({ length: 48 }, (_, i) => { const a = i / 48 * Math.PI * 2; return [p.x + Math.cos(a) * (p.r - 2), y, p.z + Math.sin(a) * (p.r - 2)]; }), edgeLine, true)); }
  const pos = []; plan.streets.forEach(([a, b]) => pos.push(a[0], a[1] + 0.07, a[2], b[0], b[1] + 0.07, b[2]));
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  scene.add(new THREE.LineSegments(g, streetLine));
}

/* ---------- Roads: section per kind, own light per road (for highlighting), pillars, frames and ribs ---------- */
function crossSection(w, kind) {
  if (kind === "troncal") return [[-w / 2, 1.2], [-w / 2, -0.8], [-w * 0.3, -0.8], [-w * 0.22, -3.2], [w * 0.22, -3.2], [w * 0.3, -0.8], [w / 2, -0.8], [w / 2, 1.2], [w / 2 - 0.4, 1.2], [w / 2 - 0.4, 0.05], [0.25, 0.05], [0.25, 0.7], [-0.25, 0.7], [-0.25, 0.05], [-w / 2 + 0.4, 0.05], [-w / 2 + 0.4, 1.2]];
  if (kind === "secundaria" || kind === "servicio") return [[-w / 2, 0.6], [-w / 2, -0.5], [-w * 0.25, -1.6], [w * 0.25, -1.6], [w / 2, -0.5], [w / 2, 0.6], [w / 2 - 0.3, 0.6], [w / 2 - 0.3, 0.05], [-w / 2 + 0.3, 0.05], [-w / 2 + 0.3, 0.6]];
  const v = kind === "anillo" ? 2.6 : 1.8;
  return [[-w / 2, 1.0], [-w / 2, -0.7], [-w * 0.27, -0.7], [-w * 0.2, -v], [w * 0.2, -v], [w * 0.27, -0.7], [w / 2, -0.7], [w / 2, 1.0], [w / 2 - 0.35, 1.0], [w / 2 - 0.35, 0.05], [-w / 2 + 0.35, 0.05], [-w / 2 + 0.35, 1.0]];
}
/* Roads V4: decks of all the roads in ONE mesh (color per face: surface, sides and dark underside),
   lights in ONE mesh with color per vertex (highlighting rewrites the range of each road), lanes marked by
   rank (troncal 4, anillo 3, avenida 2), strip of light on the underside to read the levels from above. */
const LANES = { troncal: 4, anillo: 3, avenida: 2, secundaria: 1, servicio: 1 };
function buildRoads(scene, plan) {
  const tab = { pos: [], col: [], idx: [] }, light = { pos: [], col: [], idx: [] }, ranges = [], lights = new Map();
  const cTop = new THREE.Color(0x3a3b3e), cSide = new THREE.Color(0x2c2d30), cUnder = new THREE.Color(0x17181a);
  const append = (dst, g, color) => {
    const base = dst.pos.length / 3, a = g.attributes.position.array, n = g.attributes.normal?.array, ix = g.index.array;
    for (let k = 0; k < a.length; k += 3) {
      dst.pos.push(a[k], a[k + 1], a[k + 2]);
      const c = typeof color === "function" ? color(n ? n[k + 1] : 1) : color; dst.col.push(c.r, c.g, c.b);
    }
    for (const v of ix) dst.idx.push(base + v);
    return [base, dst.pos.length / 3];
  };
  for (const e of plan.roads) {
    const w = ROAD_WIDTH[e.kind], path = e.path, height = e.kind === "troncal" ? 1.25 : e.kind === "secundaria" || e.kind === "servicio" ? 0.65 : 1.05;
    const g = extrudeSection(path, crossSection(w, e.kind), e.closed);
    const t0 = tab.idx.length / 3; append(tab, g, (ny) => ny > 0.5 ? cTop : ny < -0.5 ? cUnder : cSide); ranges.push([t0, tab.idx.length / 3, e]);
    const geos = [ribbon(offsetPath(path, w / 2 - 0.2, height, e.closed), 0.16, e.closed), ribbon(offsetPath(path, -w / 2 + 0.2, height, e.closed), 0.16, e.closed)];
    const depth = e.kind === "troncal" ? -3.25 : e.kind === "anillo" ? -2.65 : e.kind === "avenida" ? -1.85 : -1.65;
    geos.push(ribbon(offsetPath(path, 0, depth, e.closed), e.kind === "troncal" ? 1.2 : 0.6, e.closed));   // lower strip
    const v0 = light.pos.length / 3; geos.forEach(gg => { gg.computeVertexNormals(); append(light, gg, new THREE.Color(COLOR.light)); }); lights.set(e.id, [v0, light.pos.length / 3]);
  }
  const makeMesh = (d, mat) => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(d.pos, 3)); g.setAttribute("color", new THREE.Float32BufferAttribute(d.col, 3)); g.setIndex(d.idx); g.computeVertexNormals(); return new THREE.Mesh(g, mat); };
  const deckMesh = makeMesh(tab, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })); deckMesh.userData.ranges = ranges; scene.add(deckMesh);
  const lightMesh = makeMesh(light, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide })); scene.add(lightMesh);
  // lanes: dashed lines between lanes, in a single mesh
  const laneMarks = [];
  for (const e of plan.roads) { const n = LANES[e.kind] || 1, w = ROAD_WIDTH[e.kind] - 1.2; for (let k = 1; k < n; k++) { const lat = -w / 2 + w * k / n; laneMarks.push(dashedRibbon(offsetPath(e.path, lat, 0.08, e.closed), 0.2, e.kind === "troncal" ? 4 : 3, 4)); } }
  if (laneMarks.length) { const pos = laneMarks.flatMap(g => [...g.attributes.position.array]); const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); scene.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x8a8a8a, side: THREE.DoubleSide }))); }
  // pillars by shape: box (T with capital, blade, slabs and gantries) and cylinder (ring and interchanges)
  const boxes = plan.pillars.filter(p => p.shape !== "cil"), cylinders = plan.pillars.filter(p => p.shape === "cil");
  scene.add(instances(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: 0x2e2f31 }), boxes.map(p => ({ p: p.p, s: p.s, ry: p.ry }))));
  scene.add(instances(new THREE.CylinderGeometry(0.5, 0.5, 1, 14), new THREE.MeshLambertMaterial({ color: 0x323336 }), cylinders.map(p => ({ p: p.p, s: p.s, ry: p.ry }))));
  // gantry signs (name of the tower each avenue leads to)
  plan.signs.forEach(c => { const m = new THREE.Mesh(new THREE.PlaneGeometry(c.w, c.h), new THREE.MeshBasicMaterial({ map: textTexture(c.text, false, 1, c.w / c.h), side: THREE.DoubleSide })); m.position.set(...c.c); m.rotation.y = Math.atan2(c.normal[0], c.normal[1]); scene.add(m); });
  // hexagonal frames (trunk road over the water) and ribs (secondary roads)
  const seg = (m, R, a0, a1, thickness, depth) => {
    const c = new THREE.Vector3(...m.c), l = new THREE.Vector3(...m.l), up = new THREE.Vector3(0, 1, 0), t = new THREE.Vector3(...m.t);
    const pa = c.clone().addScaledVector(l, Math.cos(a0) * R).addScaledVector(up, Math.sin(a0) * R), pb = c.clone().addScaledVector(l, Math.cos(a1) * R).addScaledVector(up, Math.sin(a1) * R);
    const dir = pb.clone().sub(pa), len = dir.length(); dir.normalize();
    const rad = new THREE.Vector3().crossVectors(t, dir).normalize();
    return { pos: pa.add(pb).multiplyScalar(0.5), axes: [dir.multiplyScalar(len + thickness * 0.6), rad.multiplyScalar(thickness), t.clone().multiplyScalar(depth)] };
  };
  const hex = [], hexLight = [], strips = [];
  for (const m of plan.frames) for (let k = 0; k < 6; k++) { const a0 = k * Math.PI / 3, a1 = a0 + Math.PI / 3; hex.push(seg(m, m.r, a0, a1, 1.3, 2.6)); hexLight.push(seg(m, m.r - 0.9, a0, a1, 0.22, 0.5)); }
  for (const m of plan.ribs) for (let k = 0; k < 5; k++) { const a0 = k * Math.PI / 5, a1 = a0 + Math.PI / 5; strips.push(seg(m, m.r, a0, a1, 0.45, 0.6)); }
  scene.add(instancesOnAxes(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: 0x4a4c50 }), hex));
  scene.add(instancesOnAxes(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ color: 0xdedede }), hexLight));
  scene.add(instancesOnAxes(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: 0x5c5e62 }), strips));
  const lightColors = lightMesh.geometry.attributes.color, base = new THREE.Color(COLOR.light), on = new THREE.Color(0xffffff), off = new THREE.Color(0x4a4a4a);
  return {
    meshes: [deckMesh],
    highlight(levels) {
      const active = levels.size > 0;
      for (const [id, [a, b]] of lights) { const c = levels.get(id) ? on : active ? off : base; for (let v = a; v < b; v++) lightColors.setXYZ(v, c.r, c.g, c.b); }
      lightColors.needsUpdate = true;
    }
  };
}
function laterals(path, closed) {
  return path.map((p, i) => {
    const a = path[closed ? (i - 1 + path.length) % path.length : Math.max(0, i - 1)], b = path[closed ? (i + 1) % path.length : Math.min(path.length - 1, i + 1)];
    let lx = -(b[2] - a[2]), lz = b[0] - a[0]; const L = Math.hypot(lx, lz) || 1; return [lx / L, lz / L];
  });
}
function extrudeSection(path, outline, closed) {
  const L = laterals(path, closed), pos = [], idx = [], n = path.length, m = outline.length;
  for (let k = 0; k < m; k++) {
    const [a1, b1] = outline[k], [a2, b2] = outline[(k + 1) % m], base = pos.length / 3;
    for (let i = 0; i < n; i++) { const p = path[i], [lx, lz] = L[i]; pos.push(p[0] + lx * a1, p[1] + b1, p[2] + lz * a1, p[0] + lx * a2, p[1] + b2, p[2] + lz * a2); }
    const segs = closed ? n : n - 1;
    for (let i = 0; i < segs; i++) { const j = (i + 1) % n, A = base + i * 2, B = base + j * 2; idx.push(A, B, A + 1, B, B + 1, A + 1); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
function offsetPath(path, lat, dy = 0, closed = false) { const L = laterals(path, closed); return path.map((p, i) => [p[0] + L[i][0] * lat, p[1] + dy, p[2] + L[i][1] * lat]); }
function ribbon(path, w, closed) { return extrudeSection(path, [[-w / 2, 0], [w / 2, 0]], closed); }
function dashedRibbon(path, w, span, gap) {
  const pos = [], L = laterals(path, false); let acc = 0, on = true, lim = span;
  for (let i = 0; i < path.length - 1; i++) {
    const p = path[i], q = path[i + 1], d = Math.hypot(q[0] - p[0], q[2] - p[2]); acc += d;
    if (acc > lim) { on = !on; lim += on ? span : gap; }
    if (!on) continue;
    const [lx, lz] = L[i], h = w / 2;
    pos.push(p[0] - lx * h, p[1], p[2] - lz * h, q[0] - lx * h, q[1], q[2] - lz * h, p[0] + lx * h, p[1], p[2] + lz * h, q[0] - lx * h, q[1], q[2] - lz * h, q[0] + lx * h, q[1], q[2] + lz * h, p[0] + lx * h, p[1], p[2] + lz * h);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); return g;
}
function extrudePlan(poly, height) {
  const s = new THREE.Shape(poly.map(([x, z]) => new THREE.Vector2(x, -z)));
  const g = new THREE.ExtrudeGeometry(s, { depth: height, bevelEnabled: false, curveSegments: 1 }); g.rotateX(-Math.PI / 2); return g;
}
function line(pts, mat, isClosed) { const g = new THREE.BufferGeometry().setFromPoints(pts.map(p => new THREE.Vector3(...p))); return isClosed ? new THREE.LineLoop(g, mat) : new THREE.Line(g, mat); }
function instances(geo, mat, list) {
  const m = new THREE.InstancedMesh(geo, mat, Math.max(1, list.length)), o = new THREE.Object3D();
  list.forEach((it, i) => { o.position.set(...it.p); o.rotation.set(0, it.ry || 0, 0); o.scale.set(...it.s); o.updateMatrix(); m.setMatrixAt(i, o.matrix); });
  m.count = list.length; m.instanceMatrix.needsUpdate = true; return m;
}
function instancesOnAxes(geo, mat, list) {
  const m = new THREE.InstancedMesh(geo, mat, Math.max(1, list.length)), M4 = new THREE.Matrix4();
  list.forEach((it, i) => { M4.makeBasis(...it.axes); M4.setPosition(it.pos); m.setMatrixAt(i, M4); });
  m.count = list.length; m.instanceMatrix.needsUpdate = true; return m;
}

/* ---------- Buildings: instances + facade shader with averaging at a distance ---------- */
function wedgeGeometry() {
  const A = [-0.5, -0.5, -0.5], B = [0.5, -0.5, -0.5], C = [0.5, -0.5, 0.5], D = [-0.5, -0.5, 0.5], E = [-0.5, 0.5, 0.5], F = [0.5, 0.5, 0.5];
  const tris = [A, B, C, A, C, D, D, C, F, D, F, E, A, F, B, A, E, F, A, D, E, B, F, C];
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(tris.flat(), 3)); g.computeVertexNormals(); return g;
}
function buildingMaterial() {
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
        /* Facade by the material of the part (V4):
           concrete (0) = large panels with small openings · metal (1) = vertical ribs, almost blind ·
           glass (2) = curtain wall lit in blocks of 4 floors · pale (3) = plain.
           At a distance (fwidth) the pattern is replaced by its average and by strips every 4 floors: no noise. */
        vec2 fv = abs(vNw.x) > 0.5 ? vec2(vWPos.z, vWPos.y) : vec2(vWPos.x, vWPos.y);
        vec2 panel = vMat < 0.5 ? vec2(5.6, 7.2) : (vMat < 1.5 ? vec2(0.9, 3.6) : vec2(1.8, 3.6));
        vec2 gv = fv / panel;
        vec2 fw = fwidth(gv);
        float farness = smoothstep(0.16, 0.42, max(fw.x, fw.y));
        if (vAct > 0.001 && abs(vNw.y) < 0.4 && vMat < 2.5) {
          vec2 cell = floor(gv), fr = fract(gv);
          float win = 0.0, coverage = 0.0, shade = 0.7;
          vec2 block = cell;
          if (vMat < 0.5) { win = step(0.3, fr.x) * step(fr.x, 0.7) * step(0.42, fr.y) * step(fr.y, 0.74); coverage = 0.4 * 0.32; shade = 0.55; }
          else if (vMat < 1.5) { float c = step(0.82, fr.x); diffuseColor.rgb *= mix(1.0, 0.72, c * (1.0 - farness)); win = step(0.985, fract(sin(dot(cell, vec2(3.1, 7.7)) + vSeed) * 917.3)) * step(0.3, fr.y) * step(fr.y, 0.7); coverage = 0.004; }
          else { win = step(0.05, fr.x) * step(0.1, fr.y) * step(fr.y, 0.94); coverage = 0.95 * 0.84; shade = 0.82; block = vec2(floor(cell.x / 3.0), floor(cell.y / 4.0)); }
          float h = fract(sin(dot(block + vec2(vSeed, vSeed * 1.7), vec2(12.9898, 78.233))) * 43758.5453);
          float on = step(h, vAct * 0.85);
          vec3 tint = mix(vec3(1.0, 0.95, 0.86), vec3(0.88, 0.92, 1.0), step(0.62, fract(h * 7.31)));
          float windowMask = mix(win, coverage, farness);
          float glow = mix(win * on, coverage * vAct * 0.85, farness);
          float band = farness * (1.0 - step(0.06, fract(fv.y / 14.4))) * (vMat > 1.5 ? 0.6 : 0.35);
          diffuseColor.rgb *= mix(1.0, shade, windowMask);
          totalEmissiveRadiance += tint * (glow * 0.6 + band * vAct * 0.5);
        }`);
  };
  return m;
}
export function buildBuildings(scene, buildings) {
  const geos = { box: new THREE.BoxGeometry(1, 1, 1), wedge: wedgeGeometry(), cyl: new THREE.CylinderGeometry(0.5, 0.5, 1, 12) };
  const mat = buildingMaterial(), groups = { box: [], wedge: [], cyl: [], pantalla: [] }, labels = [];
  buildings.forEach((e, k) => e.parts.forEach(p => { if (p.signType) labels.push({ p, k }); groups[p.g].push({ p, k }); }));
  const meshes = [], col = new THREE.Color(), o = new THREE.Object3D(), base = new Map();
  let total = 0;
  for (const g of ["box", "wedge", "cyl", "pantalla"]) {
    const list = groups[g]; if (!list.length) continue;
    const geo = (g === "pantalla" ? geos.box : geos[g]).clone();
    const act = new Float32Array(list.length), seed = new Float32Array(list.length), mats = new Float32Array(list.length);
    const m = new THREE.InstancedMesh(geo, g === "pantalla" ? new THREE.MeshBasicMaterial({ color: 0xffffff }) : mat, list.length);
    list.forEach(({ p, k }, i) => {
      const e = buildings[k];
      o.position.set(...p.c); o.rotation.set(p.rx, p.ry, p.rz); o.scale.set(...p.s); o.updateMatrix(); m.setMatrixAt(i, o.matrix);
      if (g === "pantalla") { const v = 0.2 + 0.72 * (p.light ?? 1); col.setRGB(v, v, v); }
      else { col.setHex(MAT_COLOR[p.m]); col.offsetHSL(0, 0, ((k * 37 + i) % 7 - 3) * 0.006); col.multiplyScalar((e.ambient ? 0.8 : 1) * (0.72 + 0.28 * (e.light ?? 1))); }
      m.setColorAt(i, col); act[i] = g === "pantalla" ? 0 : p.v; seed[i] = (k * 13.37 + i) % 97; mats[i] = p.m ?? 0;
    });
    geo.setAttribute("aAct", new THREE.InstancedBufferAttribute(act, 1)); geo.setAttribute("aSeed", new THREE.InstancedBufferAttribute(seed, 1)); geo.setAttribute("aMat", new THREE.InstancedBufferAttribute(mats, 1));
    m.userData.owner = list.map(x => x.k);
    base.set(m, m.instanceColor.array.slice());
    scene.add(m); meshes.push(m); total += list.length;
  }
  // signs with text (tower names and ESTADO.md screens): own texture, in front of the outer face
  const signMeshes = labels.map(({ p, k }) => {
    const vertical = p.signType === "vertical", width = Math.max(p.s[0], p.s[2]), height = p.s[1];
    const tex = textTexture(p.text, vertical, p.light ?? 1, width / height);
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width * 0.94, height * 0.96), new THREE.MeshBasicMaterial({ map: tex }));
    const [nx, nz] = p.normal || [0, 1];
    mesh.position.set(...signAt(p)); mesh.rotation.y = Math.atan2(nx, nz);
    mesh.userData.building = k; scene.add(mesh); return mesh;
  });
  return {
    meshes, labels: signMeshes, total,
    highlight(levels) {
      const active = levels.size > 0;
      for (const m of meshes) {
        const orig = base.get(m), arr = m.instanceColor.array, dim = m.material.isMeshBasicMaterial ? 0.45 : 0.5;
        m.userData.owner.forEach((k, i) => { const n = levels.get(k), f = n ? HIGHLIGHT_LEVEL[n] : active ? dim : 1; arr[i * 3] = Math.min(1, orig[i * 3] * f); arr[i * 3 + 1] = Math.min(1, orig[i * 3 + 1] * f); arr[i * 3 + 2] = Math.min(1, orig[i * 3 + 2] * f); });
        m.instanceColor.needsUpdate = true;
      }
      signMeshes.forEach(r => { const n = levels.get(r.userData.building); r.material.color.setScalar(n ? 1 : active ? 0.4 : 1); });
    }
  };
}
function textTexture(text, vertical, light, aspect) {
  const c = document.createElement("canvas"), W = vertical ? 512 : 1024, H = vertical ? Math.round(512 / Math.max(0.05, aspect)) : Math.round(1024 / aspect);
  c.width = vertical ? 128 : W; c.height = vertical ? Math.min(1024, H / 4) : Math.min(512, H);
  const g = c.getContext("2d"), v = Math.round(20 + 210 * light);
  g.fillStyle = "#0b0b0b"; g.fillRect(0, 0, c.width, c.height);
  g.strokeStyle = `rgb(${v},${v},${v})`; g.lineWidth = 4; g.strokeRect(6, 6, c.width - 12, c.height - 12);
  g.fillStyle = `rgb(${v},${v},${v})`; g.shadowColor = `rgba(255,255,255,${0.5 * light})`; g.shadowBlur = 14;
  g.textAlign = "center"; g.textBaseline = "middle";
  const txt = String(text).toUpperCase();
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

/* ---------- Vehicles: wedge hull with thrusters, at a readable scale, and a beacon that grows with distance ---------- */
function mergeGeometries(geos) {
  const pos = [], nor = [];
  for (let g of geos) { g = g.index ? g.toNonIndexed() : g; if (!g.attributes.normal) g.computeVertexNormals(); pos.push(...g.attributes.position.array); nor.push(...g.attributes.normal.array); }
  const out = new THREE.BufferGeometry(); out.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); out.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); return out;
}
/* Three models (V4): interceptor = wedge with two thrusters; carguero (freighter) = long hull with a container;
   utilitario (utility) = hull with four propulsion pods. Same cockpit and lights: they read as one family. */
function hull(model = "interceptor") {
  const s = new THREE.Shape([[3.4, 0], [2.2, 0.95], [-1.4, 1.25], [-2.9, 1.05], [-3.2, 0], [-2.9, -1.05], [-1.4, -1.25], [2.2, -0.95]].map(([x, z]) => new THREE.Vector2(x, z)));
  const g = new THREE.ExtrudeGeometry(s, { depth: 0.55, bevelEnabled: true, bevelThickness: 0.22, bevelSize: 0.2, bevelSegments: 2, curveSegments: 1 });
  g.rotateX(-Math.PI / 2); g.translate(0, -0.28, 0);
  const thruster = (z, x = -1.9) => { const c = new THREE.CylinderGeometry(0.34, 0.4, 1.9, 10); c.rotateZ(Math.PI / 2); c.translate(x, -0.05, z); return c; };
  if (model === "carguero") { g.scale(1.3, 1.1, 1); const cont = new THREE.BoxGeometry(3.6, 1.3, 1.9); cont.translate(-1.2, 0.85, 0); return mergeGeometries([g, thruster(1.15, -2.6), thruster(-1.15, -2.6), cont]); }
  if (model === "utilitario") { const pods = [[1.6, 1.45], [1.6, -1.45], [-1.8, 1.45], [-1.8, -1.45]].map(([x, z]) => { const c = new THREE.CylinderGeometry(0.5, 0.5, 0.5, 12); c.translate(x, -0.15, z); return c; }); return mergeGeometries([g, ...pods]); }
  return mergeGeometries([g, thruster(1.05), thruster(-1.05)]);
}
function cockpit() {
  const s = new THREE.Shape([[1.8, 0], [1.0, 0.62], [-0.7, 0.72], [-1.3, 0], [-0.7, -0.72], [1.0, -0.62]].map(([x, z]) => new THREE.Vector2(x, z)));
  const g = new THREE.ExtrudeGeometry(s, { depth: 0.28, bevelEnabled: true, bevelThickness: 0.14, bevelSize: 0.12, bevelSegments: 2, curveSegments: 1 });
  g.rotateX(-Math.PI / 2); g.translate(0.2, 0.42, 0); return g;
}
function lights() {
  const t = new THREE.BoxGeometry(0.14, 0.16, 1.9); t.translate(-3.18, 0.02, 0);
  const a = new THREE.BoxGeometry(0.2, 0.08, 1.2); a.translate(3.22, -0.05, 0);
  const p1 = new THREE.BoxGeometry(0.1, 0.2, 0.5); p1.translate(-2.86, -0.05, 1.05);
  const p2 = p1.clone(); p2.translate(0, 0, -2.1);
  return mergeGeometries([t, a, p1, p2]);
}
function buildVehicles(scene, traffic, ambient) {
  const n = Math.max(1, traffic.length), mk = (geo, mat, pick = true, amount = n) => { const m = new THREE.InstancedMesh(geo, mat, Math.max(1, amount)); m.count = pick ? traffic.length : amount; if (pick) m.userData.vehicles = true; m.frustumCulled = false; scene.add(m); return m; };
  const models = ["interceptor", "carguero", "utilitario"];
  const hullMeshes = Object.fromEntries(models.map(k => [k, mk(hull(k), new THREE.MeshLambertMaterial({ color: 0xffffff }))]));
  const cockpitMesh = mk(cockpit(), new THREE.MeshLambertMaterial({ color: 0x9ea4aa }));
  const lightMesh = mk(lights(), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  const beaconMesh = mk(new THREE.OctahedronGeometry(1.1, 0), new THREE.MeshBasicMaterial({ color: 0xffffff }), false, traffic.length);
  // ambient traffic: dark, no beacon or selection
  const ambientMesh = mk(hull("interceptor"), new THREE.MeshLambertMaterial({ color: 0x1f2022 }), false, ambient.length);
  const ambientLightMesh = mk(lights(), new THREE.MeshBasicMaterial({ color: 0x9a9a9a }), false, ambient.length);
  const col = new THREE.Color(), zero = new THREE.Matrix4().makeScale(0, 0, 0);
  const paint = (ids, active) => traffic.forEach((v, i) => models.forEach(k => hullMeshes[k].setColorAt(i, col.setHex(ids.has(v.id) ? 0xb8bcc2 : active ? 0x2a2b2d : 0x45484c))));
  paint(new Set(), false);
  const pads = [...new Set(traffic.flatMap(v => v.stops))].filter(e => e.pad && !e.floatingPad).map(e => e.pad);
  scene.add(instances(new THREE.CylinderGeometry(7, 7, 0.3, 28), new THREE.MeshLambertMaterial({ color: 0x6c6d70 }), pads.map(p => ({ p: [p[0], p[1] + 0.05, p[2]], s: [1, 1, 1] }))));
  scene.add(instances(new THREE.CylinderGeometry(4.2, 4.2, 0.34, 28), new THREE.MeshBasicMaterial({ color: 0xd0d0d0 }), pads.map(p => ({ p: [p[0], p[1] + 0.07, p[2]], s: [1, 1, 1] }))));
  const o = new THREE.Object3D(), K = VEHICLE_SCALE;
  let showAmbient = true;
  return {
    meshes: Object.values(hullMeshes).concat([cockpitMesh, lightMesh]),
    highlight(ids, active) { paint(ids, active); models.forEach(k => { if (hullMeshes[k].instanceColor) hullMeshes[k].instanceColor.needsUpdate = true; }); },
    ambient(v) { showAmbient = v; ambientMesh.visible = ambientLightMesh.visible = v; },
    update(t, eye) {
      traffic.forEach((v, i) => {
        const s = stateAt(v, t / 1000);
        o.position.set(...s.p); o.rotation.set(s.roll, s.heading, s.pitch, "YXZ"); o.scale.set(K, K, K); o.updateMatrix();
        models.forEach(k => hullMeshes[k].setMatrixAt(i, v.model === k ? o.matrix : zero));
        cockpitMesh.setMatrixAt(i, o.matrix); lightMesh.setMatrixAt(i, o.matrix);
        const d = Math.hypot(s.p[0] - eye[0], s.p[1] - eye[1], s.p[2] - eye[2]), b = Math.max(K, Math.min(K * 6, d / 120));
        o.position.set(s.p[0], s.p[1] + 2.4 * K, s.p[2]); o.rotation.set(0, 0, 0); o.scale.set(b, b, b); o.updateMatrix(); beaconMesh.setMatrixAt(i, o.matrix);
        v.pos = s.p;
      });
      if (showAmbient) ambient.forEach((a, i) => { const s = ambientStateAt(a, t / 1000); o.position.set(...s.p); o.rotation.set(0, s.heading, -0.05); o.scale.set(K * 0.85, K * 0.85, K * 0.85); o.updateMatrix(); ambientMesh.setMatrixAt(i, o.matrix); ambientLightMesh.setMatrixAt(i, o.matrix); });
      [...Object.values(hullMeshes), cockpitMesh, lightMesh, beaconMesh, ambientMesh, ambientLightMesh].forEach(m => { m.instanceMatrix.needsUpdate = true; m.boundingSphere = null; });
    }
  };
}
