/* Adapter: snapshot of a vault → the logical organization that src/model.js consumes.
   Plain JavaScript, without Obsidian or three.js: used by the plugin (snapshot built with Obsidian's API), by the preview
   tool (snapshot built by tools/snapshot.py) and by the tests.

   Snapshot (its keys are Spanish; every producer and reader of snapshots shares them) = {
     boveda: vault name, generada: ISO date,
     archivos: [{ ruta, tam, mtime, props, enlaces: [resolved target path] }]   vault-relative paths, size in bytes
   }

   Rules: islands, towers and states come from the folder structure; note properties only add what the structure
   does not say (a `type` property, a project `status`). Nothing is written anywhere. Identifiers are vault paths.
   Hidden files and folders (starting with ".") are ignored. The profile (src/profile.js) decides how things are drawn. */

const DOC_EXTS = new Set(["md"]), SOURCE_EXTS = new Set(["pdf", "pptx", "ppt", "docx", "doc", "odt", "odp", "epub"]), DATA_EXTS = new Set(["json", "base", "canvas", "csv"]);
const RULES_FILES = new Set(["AGENTS.md", "CLAUDE.md", "GEMINI.md"]), STATUS_FILES = new Set(["ESTADO.md", "STATE.md", "STATUS.md"]);
const INDEX_NOTES = ["Home.md", "README.md", "Index.md", "index.md"];
const NOTE_STATE = { activo: "en-uso", active: "en-uso", "in-progress": "en-uso", pausado: "pausado", paused: "pausado", "on-hold": "pausado",
  terminado: "terminado", done: "terminado", finished: "terminado", completed: "terminado", archivado: "archivo", archived: "archivo", inactive: "inactiva", inactiva: "inactiva" };
const FOCUS_STYLES = ["mercado", "corporativo", "industrial"], FOCUS_EMBLEMS = ["indice", "gemelas", "megagrua"];
const SHAPES = ["fabrica", "hangar", "antena", "control", "registro", "deposito"];

export const ext = (path) => { const b = path.split("/").pop(), i = b.lastIndexOf("."); return i > 0 ? b.slice(i + 1).toLowerCase() : ""; };
export const base = (path) => { const b = path.split("/").pop(), i = b.lastIndexOf("."); return i > 0 ? b.slice(0, i) : b; };
const isIndexNote = (path) => INDEX_NOTES.includes(path.split("/").pop());
const hashText = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; };
const idFor = (folder) => "c-" + (folder.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || hashText(folder).toString(36));

export function adapt(snap, C) {
  const warnings = [];
  const all = (snap.archivos || []).filter(a => a && typeof a.ruta === "string" && a.ruta && !a.ruta.split("/").some(p => p.startsWith(".") || p === ""));
  const props = (a) => (a.props && typeof a.props === "object") ? a.props : {};
  const typeByExt = (r) => SOURCE_EXTS.has(ext(r)) ? "fuente" : DATA_EXTS.has(ext(r)) ? "datos" : DOC_EXTS.has(ext(r)) ? "nota" : null;
  const alias = new Map();
  for (const [k, R] of Object.entries(C.resources)) { alias.set(k, k); for (const a of R.alias || []) alias.set(a, k); }
  const typeOf = (a, fallback = null) => {
    if (ext(a.ruta) === "md") { const t = String(props(a).type || props(a).tipo || "").toLowerCase(); if (alias.has(t)) return alias.get(t); }
    const t = typeByExt(a.ruta);
    return t === "nota" && fallback ? fallback : t;
  };
  const doc = (a) => ({ id: a.ruta, path: a.ruta, name: base(a.ruta), ext: ext(a.ruta), size: a.tam || 0, mtime: a.mtime || 0, props: props(a), state: props(a).estado || props(a).status || null });
  const groupIn = (cont, key, resource, name) => {
    const id = "g:" + (cont.folder || cont.id) + "#" + key;
    let G = cont.groups.find(g => g.id === id);
    if (!G) { G = { id, key, resource, name, documents: [] }; cont.groups.push(G); }
    return G;
  };
  const resourceName = (t) => (C.resources[t] || C.resources.nota).name;

  // ---------- Workshop: the first configured folder that exists ----------
  const topFolders = new Set(all.filter(a => a.ruta.includes("/")).map(a => a.ruta.split("/")[0]));
  const candidates = [].concat(C.workshop.folder || []);
  const workshopFolder = candidates.find(c => all.some(a => a.ruta.startsWith(c + "/"))) || null;
  const inWorkshop = (r) => workshopFolder && r.startsWith(workshopFolder + "/");

  // ---------- Islands: one per top-level folder ----------
  const islands = new Map(), byFolder = new Map();
  const hasSubfolders = (folder) => all.some(a => a.ruta.startsWith(folder + "/") && a.ruta.split("/").length >= 3 && !isIgnorable(a.ruta));
  const makeIsland = (folder, def) => {
    let id = def.id; while (islands.has(id)) id += "-";
    const I = { children: "ninguno", level: 1, ...def, id, folder: folder + "/", path: null, files: {}, towers: [], groups: [], resources: [] };
    islands.set(id, I); byFolder.set(folder, id); return I;
  };
  const workshopIsTopLevel = workshopFolder && !workshopFolder.includes("/");
  for (const folder of [...topFolders].sort()) {
    if (workshopIsTopLevel && folder === workshopFolder) continue;
    const def = C.islands[folder];
    if (def?.hidden) continue;
    if (def) { makeIsland(folder, def); continue; }
    // a folder the profile does not know: a focus island if it has subfolders, a support island otherwise
    const h = hashText(folder), isFocus = hasSubfolders(folder);
    makeIsland(folder, isFocus
      ? { id: idFor(folder), name: cleanName(folder), kind: "foco", style: FOCUS_STYLES[h % 3], emblem: FOCUS_EMBLEMS[h % 3], childType: "carpeta", children: "carpetas", hubAt: "hijo", state: "en-uso", description: "Top-level folder; each subfolder is a tower." }
      : { id: idFor(folder), name: cleanName(folder), kind: "soporte", style: "archivo", emblem: "archivo-central", state: "en-uso", description: "Top-level folder." });
  }
  const rootFiles = all.filter(a => !a.ruta.includes("/"));
  let rootIsland = [...islands.values()].find(I => I.holdsRoot) || null;
  if (!rootIsland && rootFiles.length) rootIsland = makeIsland("", { ...C.root, holdsRoot: true }), rootIsland.folder = "";

  // towers are created on demand
  const towers = new Map();
  const towerIn = (I, folder, def) => {
    const id = "n:" + folder;
    if (!towers.has(id)) { const N = { id, folder, path: null, files: {}, groups: [], props: {}, island: I.id, state: "en-uso", ...def }; towers.set(id, N); I.towers.push(N); }
    return towers.get(id);
  };

  for (const a of all) {
    const r = a.ruta, parts = r.split("/"), e = ext(r);
    if (!DOC_EXTS.has(e) && !SOURCE_EXTS.has(e) && !DATA_EXTS.has(e)) continue;   // images and other attachments are not buildings
    if (inWorkshop(r)) continue;
    if (parts.length === 1) {
      if (!rootIsland) continue;
      if (isIndexNote(r) && !rootIsland.path) { rootIsland.path = r; rootIsland.files.indexNote = r; continue; }
      if (RULES_FILES.has(r) && !rootIsland.files.rules) { rootIsland.files.rules = r; continue; }
      groupIn(rootIsland, "raiz", "documento", "Files at the root").documents.push(doc(a)); continue;
    }
    const id = byFolder.get(parts[0]); if (!id) continue;    // hidden island
    const I = islands.get(id), rest = parts.slice(1), name = rest[rest.length - 1];
    if (rest.length === 1 && (isIndexNote(r) || name === parts[0] + ".md") && !I.path) { I.path = r; I.files.indexNote = r; continue; }
    if (rest.length === 1 && RULES_FILES.has(name)) { I.files.rules = r; continue; }
    if (rest.length === 1 && STATUS_FILES.has(name)) { I.files.state = r; continue; }

    // a tower: a subfolder at depth «level», or a note at the top of the island when children are notes
    const level = I.level || 1;
    const asFolder = (I.children === "carpetas" || I.children === "ambos") && rest.length > level;
    const asNote = (I.children === "notas" || I.children === "ambos") && rest.length === 1 && e === "md";
    if (asFolder) {
      const folder = parts.slice(0, 1 + level).join("/"), sub = parts.slice(1 + level);
      const N = towerIn(I, folder, { name: cleanName(parts[level]), childType: I.childType || "carpeta" });
      const leafName = sub[sub.length - 1];
      if (sub.length === 1 && (isIndexNote(r) || leafName === parts[level] + ".md") && !N.path) { N.path = r; N.files.indexNote = r; N.props = props(a); N.state = stateOf(a, N.state); continue; }
      if (sub.length === 1 && RULES_FILES.has(leafName)) { N.files.rules = r; continue; }
      if (sub.length === 1 && STATUS_FILES.has(leafName)) { N.files.state = r; continue; }
      const t = typeOf(a, I.resource) || "nota";
      if (sub.length > 1) { const sec = sub[0]; groupIn(N, sec + "#" + t, t, `${cleanName(sec)} · ${resourceName(t)}`).documents.push(doc(a)); }
      else groupIn(N, t, t, resourceName(t)).documents.push(doc(a));
      continue;
    }
    if (asNote) {
      towerIn(I, r, { name: base(r), childType: I.childType || "nota", path: r, files: { indexNote: r }, props: props(a), state: stateOf(a, "sin-revisar") });
      continue;
    }
    // support islands and anything else: grouped by subfolder (archive) or by type
    const t = typeOf(a, I.resource) || "nota";
    if (I.resource === "archivado") { const key = rest.length > 1 ? rest[0] : "archivo"; groupIn(I, key, "archivado", `${resourceName("archivado")} · ${cleanName(key)}`).documents.push(doc(a)); }
    else if (rest.length > 1 && I.children === "ninguno") groupIn(I, rest[0] + "#" + t, t, `${cleanName(rest[0])} · ${resourceName(t)}`).documents.push(doc(a));
    else groupIn(I, t, t, resourceName(t)).documents.push(doc(a));
  }

  // ---------- Workshop: one component per subfolder of the workshop folder, plus its documents ----------
  const workshop = { ...C.workshop, folder: workshopFolder ? workshopFolder + "/" : "(none)", path: null, files: {}, towers: [], groups: [], resources: [], available: !!workshopFolder };
  let hangar = null;
  const skills = [];
  if (workshopFolder) {
    const workshopFiles = all.filter(a => a.ruta.startsWith(workshopFolder + "/")).map(a => ({ a, sub: a.ruta.slice(workshopFolder.length + 1).split("/") }));
    const components = [...new Set(workshopFiles.filter(x => x.sub.length > 1).map(x => x.sub[0]))].sort();
    components.forEach((name, k) => {
      const path = workshopFolder + "/" + name, f = C.workshopShapes[name.toLowerCase()] || {};
      const N = { id: "n:" + path, folder: path, name: cleanName(name).toLowerCase(), childType: "componente", state: "en-uso", external: path, groups: [], files: {}, props: {}, island: C.workshop.id,
        shape: f.shape || SHAPES[hashText(name) % SHAPES.length], description: f.description || "Workshop component." };
      for (const { a, sub } of workshopFiles) {
        if (sub[0] !== name || sub.length < 2) continue;
        const e = ext(a.ruta); if (!DOC_EXTS.has(e) && !SOURCE_EXTS.has(e) && !DATA_EXTS.has(e)) continue;
        if (sub.length === 2 && isIndexNote(a.ruta) && !N.path) { N.path = a.ruta; N.files.indexNote = a.ruta; }
        const t = name.toLowerCase() === "templates" && e === "md" ? "plantilla" : (typeOf(a, "taller") || "taller");
        groupIn(N, t, t, `${resourceName(t)} · ${N.name}`).documents.push(doc(a));
      }
      workshop.towers.push(N);
    });
    const docs = workshopFiles.filter(x => x.sub.length === 1 && DOC_EXTS.has(ext(x.a.ruta)));
    if (docs.length) {
      const f = C.workshopShapes.documentos || {};
      const N = { id: "n:" + workshopFolder + "#documentos", folder: workshopFolder, name: f.name || "documents", childType: "componente", state: "en-uso", groups: [], files: {}, props: {}, island: C.workshop.id, shape: f.shape || "registro", description: f.description || "" };
      N.groups.push({ id: "g:" + workshopFolder + "#docs", key: "docs", resource: "taller", name: resourceName("taller"), documents: docs.map(x => doc(x.a)) });
      workshop.towers.push(N);
      const indexNote = docs.find(x => isIndexNote(x.a.ruta)) || docs[0];
      workshop.path = indexNote.a.ruta; workshop.files = { indexNote: indexNote.a.ruta };
    }
    // skills: <skills folder>/<name>/SKILL.md, with name and description from the frontmatter
    const skillsFolder = C.workshop.skills || (components.find(c => c.toLowerCase() === "skills") ? workshopFolder + "/" + components.find(c => c.toLowerCase() === "skills") : null);
    if (skillsFolder) {
      for (const a of all) {
        const p = a.ruta.split("/");
        if (!a.ruta.startsWith(skillsFolder + "/") || p.length !== skillsFolder.split("/").length + 2 || p[p.length - 1] !== "SKILL.md") continue;
        skills.push({ name: String(props(a).name || p[p.length - 2]), description: String(props(a).description || ""), path: a.ruta });
      }
      const h = workshop.towers.find(N => N.folder === skillsFolder);
      if (h) { h.shape = "hangar"; hangar = h.id; }
    }
  } else warnings.push("No workshop folder found (" + candidates.join(", ") + "): the workshop island is empty.");

  // stable order: by id
  const sortById = (list) => list.sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  const islandList = [...islands.values()];
  for (const I of [...islandList, workshop]) {
    I.children = sortById(I.towers); delete I.towers;
    sortById(I.groups); I.groups.forEach(g => sortById(g.documents));
    I.children.forEach(N => { sortById(N.groups); N.groups.forEach(g => sortById(g.documents)); });
    I.resources = [...new Set([...I.groups, ...I.children.flatMap(N => N.groups)].map(g => g.resource))];
  }

  // Explicit links between documents (Obsidian's resolved links). Index notes (Home, README) are navigation: their links
  // are not counted as relations between islands (they are shown in the note's panel).
  const exists = new Set(all.map(a => a.ruta));
  const islandOfPath = (r) => inWorkshop(r) ? "taller" : r.includes("/") ? (byFolder.get(r.split("/")[0]) || null) : (rootIsland?.id || null);
  const links = [];
  for (const a of all) for (const dst of a.enlaces || []) if (dst !== a.ruta && exists.has(dst)) links.push({ from: a.ruta, to: dst });
  const pairs = new Map();
  for (const l of links) {
    if (isIndexNote(l.from)) continue;
    const x = islandOfPath(l.from), y = islandOfPath(l.to); if (!x || !y || x === y || x === "taller" || y === "taller") continue;
    const k = [x, y].sort().join("|"); if (!pairs.has(k)) pairs.set(k, { count: 0, examples: [] });
    const p = pairs.get(k); p.count++; if (p.examples.length < 6) p.examples.push([l.from, l.to]);
  }
  const isService = (I) => I.kind !== "foco" && ["infraestructura", "apagado"].includes(I.style);
  const relations = [...pairs.entries()].sort((a, b) => b[1].count - a[1].count || (a[0] < b[0] ? -1 : 1)).map(([k, p]) => {
    const [x, y] = k.split("|"), A = islands.get(x), B = islands.get(y);
    const level = A.kind === "foco" && B.kind === "foco" ? "troncal" : (isService(A) || isService(B)) ? "servicio" : "secundaria";
    return { id: k.replace("|", "-"), from: x, to: y, level, name: `${A.name} ↔ ${B.name}`, field: "internal links", count: p.count, examples: p.examples,
      detail: `${p.count} explicit link${p.count === 1 ? "" : "s"} between notes of the two islands (index notes not counted).`, doc: "Internal links of the vault" };
  });

  // Vehicles: the vault's agent skills. What each one works on comes from the profile, or from the islands its description names.
  const prompts = skills.sort((a, b) => a.name < b.name ? -1 : 1).map(s => {
    const m = C.skills[s.name];
    const visits = m ? m.visits : islandList.filter(I => new RegExp("\\b" + escapeRegex(I.name.toLowerCase()) + "\\b").test(s.description.toLowerCase())).map(I => I.id);
    return { id: s.name, type: "skill", path: s.path, description: s.description, visits, task: m ? m.task : null, documented: !!m };
  });

  return {
    seed: C.seed, vault: snap.boveda || "Vault", date: (snap.generada || "").slice(0, 10), resources: C.resources,
    focusIslands: islandList.filter(I => I.kind === "foco"), supportIslands: islandList.filter(I => I.kind !== "foco"), workshop, hangar,
    relations, prompts, agents: C.tools || [], models: {}, links, warnings,
    layout: C.layout, count: { files: all.length, links: links.length }
  };

  function isIgnorable(r) { return inWorkshop(r); }
}

function stateOf(a, fallback) {
  const p = a.props || {}, v = String(p.status || p.estado || "").toLowerCase();
  return NOTE_STATE[v] || fallback;
}
const cleanName = (s) => String(s).replace(/^\d{1,3}[-_. ]+/, "").replace(/[-_]+/g, " ").trim() || String(s);
const escapeRegex = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/* Structural signature: when it does not change, the city is not rebuilt (editing a note moves nothing).
   Includes paths, groups, states, links and sizes by bands (a building's height depends on its band). */
export function signature(org) {
  const parts = [];
  for (const I of [...org.focusIslands, ...org.supportIslands, org.workshop]) {
    parts.push(I.id + ":" + (I.path || ""));
    for (const N of I.children) parts.push(N.id + ":" + N.state);
    for (const G of [...I.groups, ...I.children.flatMap(N => N.groups)]) for (const d of G.documents) parts.push(d.id + ":" + sizeBand(d.size) + ":" + (d.state || ""));
  }
  parts.push(org.relations.map(r => r.id + r.level).join(","), org.links.length, org.prompts.map(p => p.id + ":" + p.visits.join("+")).join(","));
  let h = 2166136261; const s = parts.join("\n"); for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0).toString(36);
}
export const sizeBand = (size) => Math.min(8, Math.floor(Math.log2(1 + (size || 0) / 4000)));
