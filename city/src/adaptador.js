/* Adapter: snapshot of a vault → the logical organization that src/modelo.js consumes.
   Plain JavaScript, without Obsidian or three.js: used by the plugin (snapshot built with Obsidian's API), by the preview
   tool (snapshot built by tools/snapshot.py) and by the tests.

   Snapshot = {
     boveda: vault name, generada: ISO date,
     archivos: [{ ruta, tam, mtime, props, enlaces: [resolved target path] }]   vault-relative paths
   }

   Rules: islands, towers (nuclei) and states come from the folder structure; note properties only add what the structure
   does not say (a `type` property, a project `status`). Nothing is written anywhere. Identifiers are vault paths.
   Hidden files and folders (starting with ".") are ignored. The profile (src/perfil.js) decides how things are drawn. */

const EXT_DOC = new Set(["md"]), EXT_FUENTE = new Set(["pdf", "pptx", "ppt", "docx", "doc", "odt", "odp", "epub"]), EXT_DATOS = new Set(["json", "base", "canvas", "csv"]);
const ARCHIVOS_REGLAS = new Set(["AGENTS.md", "CLAUDE.md", "GEMINI.md"]), ARCHIVOS_ESTADO = new Set(["ESTADO.md", "STATE.md", "STATUS.md"]);
const PORTADAS = ["Home.md", "README.md", "Index.md", "index.md"];
const ESTADO_NOTA = { activo: "en-uso", active: "en-uso", "in-progress": "en-uso", pausado: "pausado", paused: "pausado", "on-hold": "pausado",
  terminado: "terminado", done: "terminado", finished: "terminado", completed: "terminado", archivado: "archivo", archived: "archivo", inactive: "inactiva", inactiva: "inactiva" };
const ESTILOS_FOCO = ["mercado", "corporativo", "industrial"], EMBLEMAS_FOCO = ["indice", "gemelas", "megagrua"];
const FORMAS = ["fabrica", "hangar", "antena", "control", "registro", "deposito"];

export const ext = (ruta) => { const b = ruta.split("/").pop(), i = b.lastIndexOf("."); return i > 0 ? b.slice(i + 1).toLowerCase() : ""; };
export const base = (ruta) => { const b = ruta.split("/").pop(), i = b.lastIndexOf("."); return i > 0 ? b.slice(0, i) : b; };
const esPortada = (ruta) => PORTADAS.includes(ruta.split("/").pop());
const hashTexto = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; };
const idDe = (carpeta) => "c-" + (carpeta.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || hashTexto(carpeta).toString(36));

export function adaptar(inst, C) {
  const avisos = [];
  const todos = (inst.archivos || []).filter(a => a && typeof a.ruta === "string" && a.ruta && !a.ruta.split("/").some(p => p.startsWith(".") || p === ""));
  const props = (a) => (a.props && typeof a.props === "object") ? a.props : {};
  const tipoPorExt = (r) => EXT_FUENTE.has(ext(r)) ? "fuente" : EXT_DATOS.has(ext(r)) ? "datos" : EXT_DOC.has(ext(r)) ? "nota" : null;
  const alias = new Map();
  for (const [k, R] of Object.entries(C.recursos)) { alias.set(k, k); for (const a of R.alias || []) alias.set(a, k); }
  const tipoDe = (a, porDefecto = null) => {
    if (ext(a.ruta) === "md") { const t = String(props(a).type || props(a).tipo || "").toLowerCase(); if (alias.has(t)) return alias.get(t); }
    const t = tipoPorExt(a.ruta);
    return t === "nota" && porDefecto ? porDefecto : t;
  };
  const doc = (a) => ({ id: a.ruta, ruta: a.ruta, nombre: base(a.ruta), ext: ext(a.ruta), tam: a.tam || 0, mtime: a.mtime || 0, props: props(a), estado: props(a).estado || props(a).status || null });
  const grupo = (cont, clave, recurso, nombre) => {
    const id = "g:" + (cont.carpeta || cont.id) + "#" + clave;
    let G = cont.grupos.find(g => g.id === id);
    if (!G) { G = { id, clave, recurso, nombre, documentos: [] }; cont.grupos.push(G); }
    return G;
  };
  const nombreRecurso = (t) => (C.recursos[t] || C.recursos.nota).nombre;

  // ---------- Workshop: the first configured folder that exists ----------
  const primeros = new Set(todos.filter(a => a.ruta.includes("/")).map(a => a.ruta.split("/")[0]));
  const candidatos = [].concat(C.taller.carpeta || []);
  const carpetaTaller = candidatos.find(c => todos.some(a => a.ruta.startsWith(c + "/"))) || null;
  const delTaller = (r) => carpetaTaller && r.startsWith(carpetaTaller + "/");

  // ---------- Islands: one per top-level folder ----------
  const islas = new Map(), porCarpeta = new Map();
  const conSubcarpetas = (carpeta) => todos.some(a => a.ruta.startsWith(carpeta + "/") && a.ruta.split("/").length >= 3 && !esIgnorable(a.ruta));
  const crearIsla = (carpeta, def) => {
    let id = def.id; while (islas.has(id)) id += "-";
    const I = { hijos: "ninguno", nivel: 1, ...def, id, carpeta: carpeta + "/", ruta: null, archivos: {}, nucleos: [], grupos: [], recursos: [] };
    islas.set(id, I); porCarpeta.set(carpeta, id); return I;
  };
  const tallerEsIslaRaiz = carpetaTaller && !carpetaTaller.includes("/");
  for (const carpeta of [...primeros].sort()) {
    if (tallerEsIslaRaiz && carpeta === carpetaTaller) continue;
    const def = C.islas[carpeta];
    if (def?.oculta) continue;
    if (def) { crearIsla(carpeta, def); continue; }
    // a folder the profile does not know: a focus island if it has subfolders, a support island otherwise
    const h = hashTexto(carpeta), foco = conSubcarpetas(carpeta);
    crearIsla(carpeta, foco
      ? { id: idDe(carpeta), nombre: limpiarNombre(carpeta), clase: "foco", estilo: ESTILOS_FOCO[h % 3], emblema: EMBLEMAS_FOCO[h % 3], tipoHijo: "carpeta", hijos: "carpetas", nucleoEn: "hijo", estado: "en-uso", descripcion: "Top-level folder; each subfolder is a tower." }
      : { id: idDe(carpeta), nombre: limpiarNombre(carpeta), clase: "soporte", estilo: "archivo", emblema: "archivo-central", estado: "en-uso", descripcion: "Top-level folder." });
  }
  const raices = todos.filter(a => !a.ruta.includes("/"));
  let islaRaiz = [...islas.values()].find(I => I.conRaiz) || null;
  if (!islaRaiz && raices.length) islaRaiz = crearIsla("", { ...C.raiz, conRaiz: true }), islaRaiz.carpeta = "";

  // towers (nuclei) are created on demand
  const nucleos = new Map();
  const nucleo = (I, carpeta, def) => {
    const id = "n:" + carpeta;
    if (!nucleos.has(id)) { const N = { id, carpeta, ruta: null, archivos: {}, grupos: [], props: {}, isla: I.id, estado: "en-uso", ...def }; nucleos.set(id, N); I.nucleos.push(N); }
    return nucleos.get(id);
  };

  for (const a of todos) {
    const r = a.ruta, partes = r.split("/"), e = ext(r);
    if (!EXT_DOC.has(e) && !EXT_FUENTE.has(e) && !EXT_DATOS.has(e)) continue;   // images and other attachments are not buildings
    if (delTaller(r)) continue;
    if (partes.length === 1) {
      if (!islaRaiz) continue;
      if (esPortada(r) && !islaRaiz.ruta) { islaRaiz.ruta = r; islaRaiz.archivos.portada = r; continue; }
      if (ARCHIVOS_REGLAS.has(r) && !islaRaiz.archivos.reglas) { islaRaiz.archivos.reglas = r; continue; }
      grupo(islaRaiz, "raiz", "documento", "Files at the root").documentos.push(doc(a)); continue;
    }
    const id = porCarpeta.get(partes[0]); if (!id) continue;    // hidden island
    const I = islas.get(id), resto = partes.slice(1), nombre = resto[resto.length - 1];
    if (resto.length === 1 && (esPortada(r) || nombre === partes[0] + ".md") && !I.ruta) { I.ruta = r; I.archivos.portada = r; continue; }
    if (resto.length === 1 && ARCHIVOS_REGLAS.has(nombre)) { I.archivos.reglas = r; continue; }
    if (resto.length === 1 && ARCHIVOS_ESTADO.has(nombre)) { I.archivos.estado = r; continue; }

    // a tower: a subfolder at depth «nivel», or a note at the top of the island when children are notes
    const nivel = I.nivel || 1;
    const comoCarpeta = (I.hijos === "carpetas" || I.hijos === "ambos") && resto.length > nivel;
    const comoNota = (I.hijos === "notas" || I.hijos === "ambos") && resto.length === 1 && e === "md";
    if (comoCarpeta) {
      const carpeta = partes.slice(0, 1 + nivel).join("/"), sub = partes.slice(1 + nivel);
      const N = nucleo(I, carpeta, { nombre: limpiarNombre(partes[nivel]), tipoHijo: I.tipoHijo || "carpeta" });
      const hoja = sub[sub.length - 1];
      if (sub.length === 1 && (esPortada(r) || hoja === partes[nivel] + ".md") && !N.ruta) { N.ruta = r; N.archivos.portada = r; N.props = props(a); N.estado = estadoDe(a, N.estado); continue; }
      if (sub.length === 1 && ARCHIVOS_REGLAS.has(hoja)) { N.archivos.reglas = r; continue; }
      if (sub.length === 1 && ARCHIVOS_ESTADO.has(hoja)) { N.archivos.estado = r; continue; }
      const t = tipoDe(a, I.recurso) || "nota";
      if (sub.length > 1) { const sec = sub[0]; grupo(N, sec + "#" + t, t, `${limpiarNombre(sec)} · ${nombreRecurso(t)}`).documentos.push(doc(a)); }
      else grupo(N, t, t, nombreRecurso(t)).documentos.push(doc(a));
      continue;
    }
    if (comoNota) {
      nucleo(I, r, { nombre: base(r), tipoHijo: I.tipoHijo || "nota", ruta: r, archivos: { portada: r }, props: props(a), estado: estadoDe(a, "sin-revisar") });
      continue;
    }
    // support islands and anything else: grouped by subfolder (archive) or by type
    const t = tipoDe(a, I.recurso) || "nota";
    if (I.recurso === "archivado") { const clave = resto.length > 1 ? resto[0] : "archivo"; grupo(I, clave, "archivado", `${nombreRecurso("archivado")} · ${limpiarNombre(clave)}`).documentos.push(doc(a)); }
    else if (resto.length > 1 && I.hijos === "ninguno") grupo(I, resto[0] + "#" + t, t, `${limpiarNombre(resto[0])} · ${nombreRecurso(t)}`).documentos.push(doc(a));
    else grupo(I, t, t, nombreRecurso(t)).documentos.push(doc(a));
  }

  // ---------- Workshop: one component per subfolder of the workshop folder, plus its documents ----------
  const taller = { ...C.taller, carpeta: carpetaTaller ? carpetaTaller + "/" : "(none)", ruta: null, archivos: {}, nucleos: [], grupos: [], recursos: [], disponible: !!carpetaTaller };
  let hangar = null;
  const skills = [];
  if (carpetaTaller) {
    const enTaller = todos.filter(a => a.ruta.startsWith(carpetaTaller + "/")).map(a => ({ a, sub: a.ruta.slice(carpetaTaller.length + 1).split("/") }));
    const comps = [...new Set(enTaller.filter(x => x.sub.length > 1).map(x => x.sub[0]))].sort();
    comps.forEach((nombre, k) => {
      const ruta = carpetaTaller + "/" + nombre, f = C.taller_formas[nombre.toLowerCase()] || {};
      const N = { id: "n:" + ruta, carpeta: ruta, nombre: limpiarNombre(nombre).toLowerCase(), tipoHijo: "componente", estado: "en-uso", externo: ruta, grupos: [], archivos: {}, props: {}, isla: C.taller.id,
        forma: f.forma || FORMAS[hashTexto(nombre) % FORMAS.length], descripcion: f.descripcion || "Workshop component." };
      for (const { a, sub } of enTaller) {
        if (sub[0] !== nombre || sub.length < 2) continue;
        const e = ext(a.ruta); if (!EXT_DOC.has(e) && !EXT_FUENTE.has(e) && !EXT_DATOS.has(e)) continue;
        if (sub.length === 2 && esPortada(a.ruta) && !N.ruta) { N.ruta = a.ruta; N.archivos.portada = a.ruta; }
        const t = nombre.toLowerCase() === "templates" && e === "md" ? "plantilla" : (tipoDe(a, "taller") || "taller");
        grupo(N, t, t, `${nombreRecurso(t)} · ${N.nombre}`).documentos.push(doc(a));
      }
      taller.nucleos.push(N);
    });
    const docs = enTaller.filter(x => x.sub.length === 1 && EXT_DOC.has(ext(x.a.ruta)));
    if (docs.length) {
      const f = C.taller_formas.documentos || {};
      const N = { id: "n:" + carpetaTaller + "#documentos", carpeta: carpetaTaller, nombre: f.nombre || "documents", tipoHijo: "componente", estado: "en-uso", grupos: [], archivos: {}, props: {}, isla: C.taller.id, forma: f.forma || "registro", descripcion: f.descripcion || "" };
      N.grupos.push({ id: "g:" + carpetaTaller + "#docs", clave: "docs", recurso: "taller", nombre: nombreRecurso("taller"), documentos: docs.map(x => doc(x.a)) });
      taller.nucleos.push(N);
      const portada = docs.find(x => esPortada(x.a.ruta)) || docs[0];
      taller.ruta = portada.a.ruta; taller.archivos = { portada: portada.a.ruta };
    }
    // skills: <skills folder>/<name>/SKILL.md, with name and description from the frontmatter
    const carpetaSkills = C.taller.skills || (comps.find(c => c.toLowerCase() === "skills") ? carpetaTaller + "/" + comps.find(c => c.toLowerCase() === "skills") : null);
    if (carpetaSkills) {
      for (const a of todos) {
        const p = a.ruta.split("/");
        if (!a.ruta.startsWith(carpetaSkills + "/") || p.length !== carpetaSkills.split("/").length + 2 || p[p.length - 1] !== "SKILL.md") continue;
        skills.push({ nombre: String(props(a).name || p[p.length - 2]), descripcion: String(props(a).description || ""), ruta: a.ruta });
      }
      const h = taller.nucleos.find(N => N.carpeta === carpetaSkills);
      if (h) { h.forma = "hangar"; hangar = h.id; }
    }
  } else avisos.push("No workshop folder found (" + candidatos.join(", ") + "): the workshop island is empty.");

  // stable order: by id
  const ordenar = (lista) => lista.sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  const todasIslas = [...islas.values()];
  for (const I of [...todasIslas, taller]) {
    I.hijos = ordenar(I.nucleos); delete I.nucleos;
    ordenar(I.grupos); I.grupos.forEach(g => ordenar(g.documentos));
    I.hijos.forEach(N => { ordenar(N.grupos); N.grupos.forEach(g => ordenar(g.documentos)); });
    I.recursos = [...new Set([...I.grupos, ...I.hijos.flatMap(N => N.grupos)].map(g => g.recurso))];
  }

  // Explicit links between documents (Obsidian's resolved links). Index notes (Home, README) are navigation: their links
  // are not counted as relations between islands (they are shown in the note's panel).
  const existe = new Set(todos.map(a => a.ruta));
  const islaDeRuta = (r) => delTaller(r) ? "taller" : r.includes("/") ? (porCarpeta.get(r.split("/")[0]) || null) : (islaRaiz?.id || null);
  const enlaces = [];
  for (const a of todos) for (const dst of a.enlaces || []) if (dst !== a.ruta && existe.has(dst)) enlaces.push({ de: a.ruta, a: dst });
  const pares = new Map();
  for (const l of enlaces) {
    if (esPortada(l.de)) continue;
    const x = islaDeRuta(l.de), y = islaDeRuta(l.a); if (!x || !y || x === y || x === "taller" || y === "taller") continue;
    const k = [x, y].sort().join("|"); if (!pares.has(k)) pares.set(k, { conteo: 0, ejemplos: [] });
    const p = pares.get(k); p.conteo++; if (p.ejemplos.length < 6) p.ejemplos.push([l.de, l.a]);
  }
  const servicio = (I) => I.clase !== "foco" && ["infraestructura", "apagado"].includes(I.estilo);
  const relaciones = [...pares.entries()].sort((a, b) => b[1].conteo - a[1].conteo || (a[0] < b[0] ? -1 : 1)).map(([k, p]) => {
    const [x, y] = k.split("|"), A = islas.get(x), B = islas.get(y);
    const nivel = A.clase === "foco" && B.clase === "foco" ? "troncal" : (servicio(A) || servicio(B)) ? "servicio" : "secundaria";
    return { id: k.replace("|", "-"), de: x, a: y, nivel, nombre: `${A.nombre} ↔ ${B.nombre}`, campo: "internal links", conteo: p.conteo, ejemplos: p.ejemplos,
      detalle: `${p.conteo} explicit link${p.conteo === 1 ? "" : "s"} between notes of the two islands (index notes not counted).`, doc: "Internal links of the vault" };
  });

  // Vehicles: the vault's agent skills. What each one works on comes from the profile, or from the islands its description names.
  const prompts = skills.sort((a, b) => a.nombre < b.nombre ? -1 : 1).map(s => {
    const m = C.skills[s.nombre];
    const recorre = m ? m.recorre : todasIslas.filter(I => new RegExp("\\b" + escapar(I.nombre.toLowerCase()) + "\\b").test(s.descripcion.toLowerCase())).map(I => I.id);
    return { id: s.nombre, tipo: "skill", ruta: s.ruta, descripcion: s.descripcion, recorre, tarea: m ? m.tarea : null, documentado: !!m };
  });

  return {
    semilla: C.semilla, boveda: inst.boveda || "Vault", fecha: (inst.generada || "").slice(0, 10), recursos: C.recursos,
    focos: todasIslas.filter(I => I.clase === "foco"), soporte: todasIslas.filter(I => I.clase !== "foco"), taller, hangar,
    relaciones, prompts, agentes: C.herramientas || [], modelos: {}, enlaces, avisos,
    disposicion: C.disposicion, conteo: { archivos: todos.length, enlaces: enlaces.length }
  };

  function esIgnorable(r) { return delTaller(r); }
}

function estadoDe(a, porDefecto) {
  const p = a.props || {}, v = String(p.status || p.estado || "").toLowerCase();
  return ESTADO_NOTA[v] || porDefecto;
}
const limpiarNombre = (s) => String(s).replace(/^\d{1,3}[-_. ]+/, "").replace(/[-_]+/g, " ").trim() || String(s);
const escapar = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/* Structural signature: when it does not change, the city is not rebuilt (editing a note moves nothing).
   Includes paths, groups, states, links and sizes by bands (a building's height depends on its band). */
export function firma(org) {
  const partes = [];
  for (const I of [...org.focos, ...org.soporte, org.taller]) {
    partes.push(I.id + ":" + (I.ruta || ""));
    for (const N of I.hijos) partes.push(N.id + ":" + N.estado);
    for (const G of [...I.grupos, ...I.hijos.flatMap(N => N.grupos)]) for (const d of G.documentos) partes.push(d.id + ":" + tramo(d.tam) + ":" + (d.estado || ""));
  }
  partes.push(org.relaciones.map(r => r.id + r.nivel).join(","), org.enlaces.length, org.prompts.map(p => p.id + ":" + p.recorre.join("+")).join(","));
  let h = 2166136261; const s = partes.join("\n"); for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0).toString(36);
}
export const tramo = (tam) => Math.min(8, Math.floor(Math.log2(1 + (tam || 0) / 4000)));
