/* Nexo Degree · the interactive degree graph.
   A page served by `nexo degree open`, or hosted inside Obsidian by the Nexo plugin (window.NEXO_HOST). It shows what the server computes (`nexo degree status`) and sends every change
   to `/api/change`, which runs the same validation and journaled writes as the command line: this file holds no
   academic rules of its own beyond marking which requirement items are already met. No framework, no network access
   beyond its own server. */
"use strict";

(() => {
  // ---------------------------------------------------------------- i18n
  const STR = {
    en: {
      graph: "GRAPH", list: "LIST", roadmap: "ROADMAP", history: "HISTORY", search: "Search subjects", filter: "Show",
      all: "All", "s-passed": "Passed", "s-course-approved": "Final pending", "s-in-progress": "In progress",
      "s-available": "Available", "s-locked": "Locked", "s-failed": "To retake", planned: "Planned",
      finalOpen: "Final open", connections: "Connections", allLinks: "Show every connection", progress: "Progress",
      subjects: "subjects", credits: "Credits", passedOf: "passed of", conditions: "Conditions", groups: "Groups",
      enrollReq: "Enrollment requirement", finalReq: "Final-exam requirement", year: "YEAR", noYear: "NO OFFICIAL YEAR", entry: "ENTRY COURSES", entryOpt: "Entry (before year 1)", term: "TERM", status: "Status", course: "Course",
      final: "Final", grade: "Grade", attempts: "Attempts", enroll: "Enroll", plan: "Plan", officialYear: "Official year",
      requirements: "Requirements", toEnroll: "To enroll", toFinal: "To take the final", none: "None", remaining: "What remains",
      unlocks: "Unlocks", historyT: "History", noHistory: "No records yet.", note: "Note", actions: "Record",
      recCourse: "Course result", recFinal: "Final exam", recEquiv: "Equivalence", planIt: "Plan", amend: "Correct",
      void: "Void", oneOf: "ONE OF", met: "met", pending: "pending", courseApproved: "course approved", passedL: "passed",
      creditsReq: "credits", conditionL: "Condition", yearComplete: "Year {y} complete", entryComplete: "Entry courses complete", countReq: "{n} subjects",
      open: "open", locked: "locked", notRequired: "not required", fit: "Fit", zoomIn: "Zoom in", zoomOut: "Zoom out",
      theme: "Theme", reload: "Reload", outcome: "Outcome", period: "Period", date: "Date", source: "Where (institution, degree)",
      free: "Free exam (without the course)", exception: "Exception: explain why this is correct", reason: "Reason (kept with the record)",
      save: "Save", saveAnyway: "Save anyway", saveException: "Record as exception", cancel: "Cancel", check: "Check",
      planning: "Planning", periodHint: "e.g. 2027-1", deferred: "Deferred", notPlanned: "Not planned", planNote: "Personal note",
      saved: "Saved", unplanned: "Available, not planned", noPeriod: "Planned, no period", taken: "Taken", newPeriod: "New period",
      dropHere: "Drop subjects here", conflicts: "PLANNING", warnings: "TO CHECK", outside: "Outside the plan",
      voided: "voided", revised: "corrected", excepted: "exception", freeExam: "free exam", noData: "Your degree roadmap is empty",
      noDataText: "Ask your agent to import your official degree plan (\"import my degree plan\"). Once you review and confirm it, it appears here.",
      error: "Could not load", hintPan: "drag to move", hintZoom: "ctrl + wheel to zoom", hintKeys: "/ search · esc clear",
      graphTip: "Select a subject to see its prerequisite chain and what it unlocks.", how: "Passed by",
      "how-final": "final exam", "how-promotion": "promotion", "how-equivalence": "equivalence", "how-course": "course (no final)",
      "c-none": "not taken", "c-in-progress": "in progress", "c-passed": "approved", "c-promoted": "promoted", "c-failed": "failed",
      "c-equivalence": "equivalence", "c-not-taken": "not taken (free exam)",
      "f-pending": "pending", "f-passed": "passed", "f-failed": "failed", "f-not-required": "not required",
      "o-in-progress": "in progress", "o-passed": "passed", "o-promoted": "promoted", "o-failed": "failed", "o-withdrawn": "withdrawn",
      "o-absent": "absent", "o-course": "course only",
      "k-course": "Course", "k-final": "Final", "k-equivalence": "Equivalence", subject: "Subject", kind: "Kind",
      complete: "Degree complete", inProgressN: "in progress", availableN: "can enroll", finalN: "finals open",
      outsideNote: "Records that do not belong to a subject of the active plan.", menu: "Panel",
      conflictConfirm: "Your data changed elsewhere. Reloaded; try again.",
      editPlan: "Edit plan", editing: "EDITING THE PLAN", editingNote: "Changes stay in a draft until you apply them; your history is not touched.",
      apply: "Apply changes", confirmPlan: "Confirm plan", discard: "Discard changes", exitEdit: "Done", issuesN: "to fix",
      addSubject: "Add subject", editSubject: "Edit subject", removeSubject: "Delete", code: "Code", name: "Name", hours: "Hours",
      kindL: "Type", "kd-mandatory": "Mandatory", "kd-elective": "Elective", "kd-optional": "Optional", group: "Elective group",
      promotionL: "Can be promoted", finalExamL: "Has a final exam", freeExamL: "Can be taken free", yes: "Yes", no: "No", unknown: "Unknown",
      notesL: "Notes", newPlan: "Create your degree plan", newPlanText: "Enter your degree, then add its subjects and requirements in the graph. You can also ask your agent to import the official plan.",
      degreeL: "Degree", institutionL: "Institution", versionL: "Plan (year or version)", yearsL: "Years", create: "Create",
      requiresWhat: "{a} requires {b}", forWhat: "Needed to", levelL: "With", addReq: "Add", complexReq: "Has options or counts: ask your agent to change it.",
      dragLink: "drag ◆ onto another subject to connect", applyTitle: "Apply the plan changes", confirmTitle: "Confirm the plan",
      applyText: "The plan is confirmed and becomes the one you follow; your history moves to it and nothing is erased. Later changes are made the same way.",
      cannotApply: "Fix these first:", removeTitle: "Delete subject", removeText: "It is removed from this draft together with the requirements that name it.",
      discardText: "The draft goes back to the plan you follow.", draftBroken: "This draft has errors the editor cannot fix; ask your agent to correct it.",
      planData: "Plan data", editData: "Edit", requiredBy: "Required by", close: "Close",
      quickRecord: "double-click to record", subjectsN: "subjects", reviewItems: "TO REVIEW AGAINST THE SOURCE",
      "rv-ambiguity": "Ambiguity", "rv-missing": "Missing", "rv-assumption": "Assumption", "rv-note": "Note", sourceL: "Source", rules: "Rules",
      sections: "Sections", "one-passed": "Passed", "one-course-approved": "Final pending", "one-in-progress": "In progress",
      "one-available": "Available", "one-locked": "Locked", "one-failed": "To retake",
      everyTitle: "Every subject", keep: "Leave as is", everyText: "Sets these rules on every subject of the draft at once; leave as is what you don't want to change. You can still change a single subject afterwards.",
      transcriptT: "Already studying?", transcriptText: "Give your agent your transcript (the PDF from your university's system) and ask it to \"fill my history from my transcript\": it reads every grade and date, shows you the list, and records it once you approve.",
    },
    es: {
      graph: "GRAFO", list: "LISTA", roadmap: "RECORRIDO", history: "HISTORIAL", search: "Buscar materias", filter: "Mostrar",
      all: "Todas", "s-passed": "Aprobadas", "s-course-approved": "Final pendiente", "s-in-progress": "Cursando",
      "s-available": "Disponibles", "s-locked": "Bloqueadas", "s-failed": "A recursar", planned: "Planificadas",
      finalOpen: "Final habilitado", connections: "Conexiones", allLinks: "Mostrar todas las conexiones", progress: "Progreso",
      subjects: "materias", credits: "Créditos", passedOf: "aprobadas de", conditions: "Condiciones", groups: "Grupos",
      enrollReq: "Correlativa para cursar", finalReq: "Correlativa para rendir", year: "AÑO", noYear: "SIN AÑO OFICIAL", entry: "INGRESO", entryOpt: "Ingreso (antes del año 1)", term: "CUATRIMESTRE", status: "Estado", course: "Cursada",
      final: "Final", grade: "Nota", attempts: "Intentos", enroll: "Cursar", plan: "Plan", officialYear: "Año oficial",
      requirements: "Correlativas", toEnroll: "Para cursar", toFinal: "Para rendir el final", none: "Ninguna", remaining: "Qué falta",
      unlocks: "Habilita", historyT: "Historial", noHistory: "Sin registros todavía.", note: "Nota", actions: "Registrar",
      recCourse: "Resultado de cursada", recFinal: "Examen final", recEquiv: "Equivalencia", planIt: "Planificar", amend: "Corregir",
      void: "Anular", oneOf: "UNA DE", met: "cumplida", pending: "pendiente", courseApproved: "cursada aprobada", passedL: "aprobada",
      creditsReq: "créditos", conditionL: "Condición", yearComplete: "Año {y} completo", entryComplete: "Ingreso completo", countReq: "{n} materias",
      open: "habilitada", locked: "bloqueada", notRequired: "no corresponde", fit: "Encuadrar", zoomIn: "Acercar", zoomOut: "Alejar",
      theme: "Tema", reload: "Recargar", outcome: "Resultado", period: "Período", date: "Fecha", source: "Dónde (institución, carrera)",
      free: "Examen libre (sin la cursada)", exception: "Excepción: explicá por qué es correcto", reason: "Motivo (queda registrado)",
      save: "Guardar", saveAnyway: "Guardar igual", saveException: "Registrar como excepción", cancel: "Cancelar", check: "Verificar",
      planning: "Planificación", periodHint: "p. ej. 2027-1", deferred: "Postergada", notPlanned: "Sin planificar", planNote: "Nota personal",
      saved: "Guardado", unplanned: "Disponibles sin planificar", noPeriod: "Planificadas sin período", taken: "Cursadas", newPeriod: "Nuevo período",
      dropHere: "Soltá materias acá", conflicts: "PLANIFICACIÓN", warnings: "PARA REVISAR", outside: "Fuera del plan",
      voided: "anulado", revised: "corregido", excepted: "excepción", freeExam: "libre", noData: "Tu recorrido académico está vacío",
      noDataText: "Pedile a tu agente que importe tu plan de estudios oficial (\"importá mi plan de estudios\"). Cuando lo revises y confirmes, aparece acá.",
      error: "No se pudo cargar", hintPan: "arrastrá para mover", hintZoom: "ctrl + rueda para zoom", hintKeys: "/ buscar · esc limpiar",
      graphTip: "Elegí una materia para ver su cadena de correlativas y qué habilita.", how: "Aprobada por",
      "how-final": "examen final", "how-promotion": "promoción", "how-equivalence": "equivalencia", "how-course": "cursada (sin final)",
      "c-none": "no cursada", "c-in-progress": "cursando", "c-passed": "aprobada", "c-promoted": "promocionada", "c-failed": "desaprobada",
      "c-equivalence": "equivalencia", "c-not-taken": "no cursada (libre)",
      "f-pending": "pendiente", "f-passed": "aprobado", "f-failed": "desaprobado", "f-not-required": "no corresponde",
      "o-in-progress": "cursando", "o-passed": "aprobado", "o-promoted": "promocionada", "o-failed": "desaprobado", "o-withdrawn": "abandonada",
      "o-absent": "ausente", "o-course": "solo cursada",
      "k-course": "Cursada", "k-final": "Final", "k-equivalence": "Equivalencia", subject: "Materia", kind: "Tipo",
      complete: "Carrera completa", inProgressN: "cursando", availableN: "para cursar", finalN: "finales habilitados",
      outsideNote: "Registros que no corresponden a una materia del plan activo.", menu: "Panel",
      conflictConfirm: "Tus datos cambiaron en otro lado. Se recargaron; probá de nuevo.",
      editPlan: "Editar plan", editing: "EDITANDO EL PLAN", editingNote: "Los cambios quedan en un borrador hasta que los apliques; tu historial no se toca.",
      apply: "Aplicar cambios", confirmPlan: "Confirmar plan", discard: "Descartar cambios", exitEdit: "Listo", issuesN: "para corregir",
      addSubject: "Agregar materia", editSubject: "Editar materia", removeSubject: "Eliminar", code: "Código", name: "Nombre", hours: "Horas",
      kindL: "Tipo", "kd-mandatory": "Obligatoria", "kd-elective": "Electiva", "kd-optional": "Optativa", group: "Grupo de electivas",
      promotionL: "Promocionable", finalExamL: "Tiene final", freeExamL: "Se puede rendir libre", yes: "Sí", no: "No", unknown: "No se sabe",
      notesL: "Notas", newPlan: "Creá tu plan de carrera", newPlanText: "Cargá tu carrera y después agregá sus materias y correlativas en el grafo. También podés pedirle a tu agente que importe el plan oficial.",
      degreeL: "Carrera", institutionL: "Institución", versionL: "Plan (año o versión)", yearsL: "Años", create: "Crear",
      requiresWhat: "{a} requiere {b}", forWhat: "Hace falta para", levelL: "Con", addReq: "Agregar", complexReq: "Tiene opciones o cantidades: pedile a tu agente que la cambie.",
      dragLink: "arrastrá ◆ hasta otra materia para conectarlas", applyTitle: "Aplicar los cambios del plan", confirmTitle: "Confirmar el plan",
      applyText: "El plan se confirma y pasa a ser el que seguís; tu historial pasa a él y no se borra nada. Los cambios posteriores se hacen igual.",
      cannotApply: "Primero corregí esto:", removeTitle: "Eliminar materia", removeText: "Se quita de este borrador junto con las correlativas que la nombran.",
      discardText: "El borrador vuelve a ser igual al plan que seguís.", draftBroken: "Este borrador tiene errores que el editor no puede corregir; pedile a tu agente que lo arregle.",
      planData: "Datos del plan", editData: "Editar", requiredBy: "La piden", close: "Cerrar",
      quickRecord: "doble clic para registrar", subjectsN: "materias", reviewItems: "PARA REVISAR CONTRA LA FUENTE",
      "rv-ambiguity": "Ambigüedad", "rv-missing": "Falta", "rv-assumption": "Supuesto", "rv-note": "Nota", sourceL: "Fuente", rules: "Reglas",
      sections: "Secciones", "one-passed": "Aprobada", "one-course-approved": "Final pendiente", "one-in-progress": "Cursando",
      "one-available": "Disponible", "one-locked": "Bloqueada", "one-failed": "A recursar",
      everyTitle: "Todas las materias", keep: "Dejar como está", everyText: "Aplica estas reglas a todas las materias del borrador de una vez; dejá como está lo que no quieras cambiar. Después podés cambiar una materia sola igual.",
      transcriptT: "¿Ya estás cursando?", transcriptText: "Pasale a tu agente tu analítico (el PDF del sistema de tu facultad) y pedile \"completá mi historial con mi analítico\": lee cada nota y fecha, te muestra la lista y la registra cuando la aprobás.",
    },
  };
  // Inside Obsidian the Nexo plugin hosts this page: it answers the API through the nexo command line instead of a
  // local server, and passes Obsidian's language and theme. In a browser there is no host.
  const HOST = window.NEXO_HOST || null;
  const LANG = ((HOST && HOST.lang) || navigator.language || "en").toLowerCase().startsWith("es") ? "es" : "en";
  const t = (key, vars) => {
    let s = (STR[LANG][key] ?? STR.en[key] ?? key);
    for (const [k, v] of Object.entries(vars || {})) s = s.replace("{" + k + "}", v);
    return s;
  };
  document.documentElement.lang = LANG;
  // official year: 0 holds the entry courses (shown first), null the subjects without an official year (shown last)
  const yearOrder = (y) => (y == null ? 99 : y);
  const yearOf = (x) => (x.year == null ? null : x.year);
  const yearLabel = (y) => (y == null ? t("noYear") : y === 0 ? t("entry") : `${t("year")} ${y}`);

  // ---------------------------------------------------------------- dom helpers
  const NS = "http://www.w3.org/2000/svg";
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "style") el.style.cssText = v;   // CSSOM, allowed by the page's style-src 'self' policy
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "dataset") Object.assign(el.dataset, v);
      else if (v === true) el.setAttribute(k, "");
      else el.setAttribute(k, v);
    }
    for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
    return el;
  }
  function s(tag, attrs) {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null) { if (k === "style") el.style.cssText = v; else el.setAttribute(k, v); }
    return el;
  }
  const ICONS = {
    plus: "M12 5v14M5 12h14", minus: "M5 12h14", fit: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
    x: "M6 6l12 12M18 6L6 18", sun: "M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6L4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8",
    reload: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7", search: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M20 20l-4-4",
    menu: "M4 7h16M4 12h16M4 17h16", edit: "M4 20h4L19 9l-4-4L4 16zM14 6l4 4", check: "M5 12l5 5L20 7", lock: "M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5z",
  };
  function icon(name) {
    const svg = s("svg", { viewBox: "0 0 24 24", class: "i", "aria-hidden": "true" });
    svg.append(s("path", { d: ICONS[name] }));
    return svg;
  }
  // City's rail icons (20 × 20) and top-bar icons (14 × 14)
  const RAIL = {
    panel: "M3.5 16.5h13M6 13.5V10M10 13.5V5.5M14 13.5V8",
    search: "M9 3.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11M13 13l4 4",
    edit: "M4 16h3.5L16 7.5 12.5 4 4 12.5zM11 5.5l3.5 3.5",
    theme: "M10 2.5v1.5M10 16v1.5M2.5 10H4M16 10h1.5M4.7 4.7l1 1M14.3 14.3l1 1M4.7 15.3l1-1M14.3 5.7l1-1M10 6.5a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7",
  };
  function railIcon(name) {
    const svg = s("svg", { viewBox: "0 0 20 20", "aria-hidden": "true" });
    svg.append(s("path", { d: RAIL[name] }));
    return svg;
  }
  const META = {
    pin: "M7 13s4.5-4.2 4.5-7.3a4.5 4.5 0 0 0-9 0C2.5 8.8 7 13 7 13zM7 4.3a1.5 1.5 0 1 0 0 3a1.5 1.5 0 1 0 0-3",
    reload: "M12 7a5 5 0 1 1-1.5-3.6M12 2v3h-3", check: "M7 1.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11M4.5 7l1.8 1.8L9.7 5.4",
    minus: "M2 5h6", menu: "M2 3.5h10M2 7h10M2 10.5h10", fit: "M1 5V1h4M9 1h4v4M13 9v4H9M5 13H1V9",
    links: "M1 10c3-5 9-5 12 0M1 6c3-3 9-3 12 0",
  };
  function metaIcon(name) {
    const svg = s("svg", { viewBox: name === "minus" ? "0 0 10 10" : "0 0 14 14", "aria-hidden": "true" });
    svg.append(s("path", { d: META[name], "stroke-dasharray": name === "links" ? "2 2" : null }));
    return svg;
  }
  const MARK = [[10, 1, 4, 12, 3], [5, 6, 4, 7, 8], [15, 6, 4, 17, 8], [0, 11, 4, 2, 13], [10, 11, 4, 12, 13], [20, 11, 4, 22, 13], [5, 16, 4, 7, 18], [15, 16, 4, 17, 18], [10, 21, 3, 11.5, 22.5]];
  function mark() {
    const svg = s("svg", { viewBox: "0 0 24 24", class: "mark", "aria-hidden": "true" });
    for (const [x, y, w, cx, cy] of MARK) svg.append(s("rect", { x, y, width: w, height: w, transform: `rotate(45 ${cx} ${cy})` }));
    return svg;
  }
  const naturalKey = (text) => String(text || "").split(/(\d+)/).filter(Boolean).map((p) => (/^\d+$/.test(p) ? p.padStart(8, "0") : p.toLowerCase())).join("");
  const byNatural = (a, b) => (naturalKey(a) < naturalKey(b) ? -1 : naturalKey(a) > naturalKey(b) ? 1 : 0);
  const fold = (text) => String(text || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  // ---------------------------------------------------------------- state
  const token = (() => {
    const m = /token=([^&]+)/.exec(location.hash);
    if (m) { sessionStorage.setItem("nexo-degree-token", m[1]); history.replaceState(null, "", location.pathname); }
    return sessionStorage.getItem("nexo-degree-token") || "";
  })();
  const st = {
    data: null, view: localStorage.getItem("nexo-degree-view") || "graph", filter: "all", query: "", selected: null, hover: null,
    showAll: localStorage.getItem("nexo-degree-all") === "1", zoom: 1, panX: 40, panY: 30, fitted: false, extraPeriods: [],
    edit: sessionStorage.getItem("nexo-degree-edit") === "1", real: null,
    side: window.innerWidth > 860 && localStorage.getItem("nexo-degree-side") !== "0",
  };
  function setEdit(on) { st.edit = on; sessionStorage.setItem("nexo-degree-edit", on ? "1" : "0"); }
  const theme = (HOST && HOST.theme) || localStorage.getItem("nexo-degree-theme") || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
  document.documentElement.dataset.theme = theme;

  async function api(path, body) {
    if (HOST) return HOST.api(path, body || null);
    const opts = { headers: { "X-Nexo-Token": token } };
    if (body) Object.assign(opts, { method: "POST", body: JSON.stringify(body), headers: { "X-Nexo-Token": token, "Content-Type": "application/json" } });
    const res = await fetch(path, opts);
    return res.json();
  }
  async function load(keepView) {
    try {
      const data = await api("/api/state");
      if (data.ok === false && data.error) throw new Error(data.error);
      st.real = data;
      if (!data.active_plan && data.draft) setEdit(true);
      if (st.edit && !data.draft) setEdit(false);
      st.data = st.edit ? editingData(data) : data;
      if (st.selected && !(st.data.subjects || {})[st.selected]) st.selected = null;
      render(keepView);
    } catch (err) {
      document.getElementById("loading").textContent = `${t("error")}: ${err.message}`;
    }
  }

  // the editor shows the draft (with the history previewed under it) instead of the plan you follow
  function editingData(real) {
    const dr = real.draft;
    const states = { passed: 0, "course-approved": 0, "in-progress": 0, failed: 0, available: 0, locked: 0 };
    const summary = dr.summary || { mandatory: 0, mandatory_passed: 0, credits: 0, credits_total: 0, states, years: {}, groups: [],
      conditions: [], enroll_open: [], final_open: [], in_progress: [], complete: false };
    return Object.assign({}, real, { plan: dr.plan, subjects: dr.subjects || {}, summary, outside: dr.outside || [], resolved: dr.resolved || {},
      warnings: [...(dr.issues || []), ...(dr.warnings || [])], editing: dr });
  }
  const planApi = (op, yes) => api("/api/plan", { op, yes, expected: D().editing ? D().editing.revision : undefined });

  // derived lookups
  const D = () => st.data;
  const subjectsOf = () => (D().plan ? D().plan.subjects : []);
  const byId = () => { const m = {}; for (const x of subjectsOf()) m[x.id] = x; return m; };
  const status = (id) => D().subjects[id];
  function refsOf(req, out = []) {
    if (!req) return out;
    if (req.all || req.any) for (const r of req.all || req.any) refsOf(r, out);
    else if (req.subject) out.push([req.subject, req.level]);
    else if (req.count && req.from) for (const id of req.from) out.push([id, req.level]);
    return out;
  }
  function matches(id) {
    const x = byId()[id], stt = status(id);
    if (st.query) {
      const q = fold(st.query);
      if (!fold(`${x.id} ${x.code || ""} ${x.name}`).includes(q)) return false;
    }
    if (st.filter === "all") return true;
    if (st.filter === "planned") return stt.planning === "planned";
    if (st.filter === "final-open") return stt.final.open;
    return stt.state === st.filter;
  }
  function chains(id) {
    const subj = byId(), up = new Set(), down = new Set(), dependents = {};
    for (const x of subjectsOf()) for (const which of ["enroll", "final"]) for (const [ref] of refsOf(x.requires[which])) (dependents[ref] ||= []).push(x.id);
    const walkUp = (n) => { for (const which of ["enroll", "final"]) for (const [ref] of refsOf(subj[n].requires[which])) if (subj[ref] && !up.has(ref)) { up.add(ref); walkUp(ref); } };
    const walkDown = (n) => { for (const d of dependents[n] || []) if (!down.has(d)) { down.add(d); walkDown(d); } };
    if (id && subj[id]) { walkUp(id); walkDown(id); }
    return { up, down };
  }

  // ---------------------------------------------------------------- shell
  // the same floating layout as Nexo City: rail, top bar, segmented filter, board, left panel, contextual panel
  const app = document.getElementById("app");
  let els = {};
  const narrow = () => window.innerWidth <= 860;
  function railButton(name, label, onclick, pressed) {
    return h("button", { class: "ic" + (pressed ? " brk" : ""), "aria-label": label, "aria-pressed": pressed == null ? null : String(!!pressed), onclick },
      railIcon(name), h("span", { class: "tip" }, label));
  }
  function shell() {
    app.replaceChildren();
    app.classList.toggle("side-open", st.side);
    const s0 = D().summary;
    const rail = h("nav", { class: "rail brk", "aria-label": t("sections") },
      h("hr"),
      railButton("panel", t("progress"), () => toggleSide(), st.side),
      h("hr", { class: "s" }),
      railButton("search", t("search"), () => { toggleSide(true); els.search && els.search.focus(); }),
      h("hr", { class: "s" }),
      st.edit ? railButton("edit", t("exitEdit"), () => { setEdit(false); load(true); }, true) : railButton("edit", t("editPlan"), enterEdit),
      h("div", { class: "grow" }), h("hr"),
      railButton("theme", t("theme"), toggleTheme));
    const tabs = ["graph", "list", "roadmap", "history"].map((v) => h("button", { "aria-current": st.view === v ? "page" : null, onclick: () => setView(v) }, t(v)));
    const plan = D().plan;
    const refresh = h("button", { class: "actualizar", title: t("reload"), "aria-label": t("reload"), onclick: async () => { refresh.classList.add("girando"); await load(true); } }, metaIcon("reload"));
    const top = h("header", { class: "top brk" },
      h("div", { class: "brand" }, mark(), "Nexo"),
      h("nav", { class: "nav" }, tabs),
      h("div", { class: "meta" },
        h("span", { class: "loc", title: `${plan.degree} · ${plan.institution}` }, metaIcon("pin"), h("span", null, `${plan.degree} · ${plan.version || plan.id}`)),
        refresh,
        h("span", { title: t("progress") }, metaIcon("check"), h("span", null, `${s0.mandatory_passed}/${s0.mandatory}`)),
        h("button", { class: "actualizar menu", title: t("menu"), "aria-label": t("menu"), onclick: () => toggleSide() }, metaIcon("menu"))));
    els.stage = h("main", { class: "stage" });
    els.side = h("aside", { class: "side", hidden: !st.side });
    els.pin = h("section", { class: "pin brk", hidden: true, "aria-live": "polite" });
    app.append(els.stage, rail, top, st.edit ? editBar() : filterBar(), els.side, els.pin);
  }
  function filterBar() {
    const s0 = D().summary, counts = s0.states;
    const plannedN = Object.values(D().subjects).filter((x) => x.planning === "planned").length;
    const opts = [["all", subjectsOf().length], ["available", counts.available], ["in-progress", counts["in-progress"]], ["course-approved", counts["course-approved"]],
      ["final-open", s0.final_open.length], ["passed", counts.passed], ["failed", counts.failed], ["locked", counts.locked], ["planned", plannedN]];
    const label = (k) => (k === "all" || k === "planned" ? t(k) : k === "final-open" ? t("finalOpen") : t("s-" + k));
    return h("div", { class: "scale", role: "group", "aria-label": t("filter") }, opts.map(([key, n]) =>
      h("button", { "aria-pressed": String(st.filter === key), onclick: () => { st.filter = key; render(); } }, label(key), h("span", { class: "n" }, n))));
  }
  function editBar() {
    const dr = D().editing, issues = dr.issues || [];
    return h("div", { class: "editbar brk" }, h("b", null, t("editing")), h("span", { class: "note" }, t("editingNote")),
      issues.length ? h("button", { class: "mini warnbtn", onclick: () => select(null) }, `${issues.length} ${t("issuesN")}`) : null,
      dr.plan.supersedes ? h("button", { class: "act", onclick: discardDraft }, t("discard")) : null,
      D().active_plan ? h("button", { class: "act", onclick: () => { setEdit(false); load(true); } }, t("exitEdit")) : null,
      h("button", { class: "act primary", onclick: applyDraft }, D().active_plan ? t("apply") : t("confirmPlan")));
  }
  function toggleSide(force) {
    st.side = force ?? !st.side;
    if (!narrow()) localStorage.setItem("nexo-degree-side", st.side ? "1" : "0");
    render();
  }
  function welcome() {
    app.classList.add("solo");
    const f = h("form", { class: "welcome brk", onsubmit: async (e) => {
      e.preventDefault();
      const op = { action: "create", degree: f.degree.value.trim(), institution: f.institution.value.trim(), version: f.version.value.trim(),
        duration_years: f.years.value ? +f.years.value : null };
      const res = await api("/api/plan", { op, yes: true });
      if (res.ok === false) return toast(res.error || "", true);
      setEdit(true); st.fitted = false; load(true);
    } },
      h("div", { class: "brand" }, mark(), "Nexo"), h("h1", null, t("newPlan")), h("p", null, t("newPlanText")),
      field(t("degreeL"), h("input", { name: "degree", required: true, autocomplete: "off" })),
      field(t("institutionL"), h("input", { name: "institution", autocomplete: "off" })),
      h("div", { class: "two" }, field(t("versionL"), h("input", { name: "version", placeholder: "2024", autocomplete: "off" })),
        field(t("yearsL"), h("input", { name: "years", type: "number", min: "1", max: "15", value: "5" }))),
      h("div", { class: "acciones" }, h("button", { class: "act primary", type: "submit" }, t("create"))));
    app.replaceChildren(f);
    f.degree.focus();
  }
  async function enterEdit() {
    if (!st.real.draft) {
      const res = await api("/api/plan", { op: { action: "revise" }, yes: true });
      if (res.ok === false) return toast(res.error || "", true);
    }
    setEdit(true); load(true);
  }
  function toggleTheme() {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next; localStorage.setItem("nexo-degree-theme", next);
  }
  function setView(v) { st.view = v; localStorage.setItem("nexo-degree-view", v); render(true); }

  function render() {
    document.getElementById("loading").hidden = true;
    app.hidden = false;
    app.className = "app";
    if (!D().plan && D().active_plan) {
      app.classList.add("solo");
      app.replaceChildren(h("div", { class: "welcome brk" }, h("h1", null, t("error")), h("div", { class: "msgs" }, (D().errors || []).slice(0, 8).map((m) => h("div", { class: "msg err" }, m)))));
      return;
    }
    if (!D().plan) return welcome();
    if (st.edit && !D().editing.editable) {
      app.classList.add("solo");
      app.replaceChildren(h("div", { class: "welcome brk" }, h("h1", null, t("editing")), h("p", null, t("draftBroken")),
        h("div", { class: "msgs" }, (D().editing.issues || []).slice(0, 8).map((m) => h("div", { class: "msg err" }, m))),
        D().active_plan ? h("div", { class: "acciones" }, h("button", { class: "act", onclick: () => { setEdit(false); load(true); } }, t("exitEdit"))) : null));
      return;
    }
    shell();
    renderSide();
    renderDetail();
    renderStage();
  }

  // ---------------------------------------------------------------- left panel (City's unit card and progress bars)
  function renderSide() {
    const s0 = D().summary, side = els.side;
    side.replaceChildren();
    if (!st.side) return;
    const input = h("input", { type: "search", placeholder: t("search"), value: st.query, "aria-label": t("search"),
      oninput: (e) => { st.query = e.target.value; refreshFilter(); },
      onkeydown: (e) => { if (e.key === "Enter") { const first = subjectsOf().find((x) => matches(x.id)); if (first) select(first.id, true); } if (e.key === "Escape") { e.target.value = ""; st.query = ""; refreshFilter(); } } });
    els.search = input;
    const plan = D().plan;
    const years = Object.entries(s0.years).filter(([y]) => y !== "none").sort((a, b) => a[0] - b[0]);
    side.append(h("div", { class: "card brk" },
      h("button", { class: "hide", title: t("close"), "aria-label": t("close"), onclick: () => toggleSide(false) }, metaIcon("minus")),
      h("div", { class: "search" }, icon("search"), input, h("kbd", null, "/")),
      h("div", { class: "idrow" }, h("span", { class: "chip" }, h("span", { class: "dot" + (s0.complete ? " ok" : st.edit ? " amber" : "") }), plan.version || plan.id), h("b", { title: plan.degree }, plan.degree)),
      h("div", { class: "rows" },
        s0.credits_total ? h("div", null, h("span", { class: "k" }, plan.credit_unit === "credits" ? t("credits") : plan.credit_unit), h("span", { class: "v" }, `${+s0.credits.toFixed(1)} / ${+s0.credits_total.toFixed(1)}`)) : null,
        h("div", null, h("span", { class: "k" }, t("inProgressN")), h("span", { class: "v" }, s0.in_progress.length)),
        h("div", null, h("span", { class: "k" }, t("availableN")), h("span", { class: "v" }, s0.enroll_open.length)),
        h("div", null, h("span", { class: "k" }, t("finalN")), h("span", { class: "v" + (s0.final_open.length ? " amber" : "") }, s0.final_open.length)),
        years.map(([y, v]) => h("div", null, h("span", { class: "k" }, yearLabel(+y).toLowerCase()), h("span", { class: "v" + (v.passed === v.total ? " ok" : "") }, h("span", { class: "ticks" }, Array.from({ length: v.total }, (_, i) => h("i", { class: i < v.passed ? "" : "off" }))), `${v.passed}/${v.total}`))))));
    const pct = s0.mandatory ? s0.mandatory_passed / s0.mandatory : 0, N = 20, on = Math.round(pct * N);
    side.append(h("div", { class: "prog brk" },
      h("div", { class: "bars" }, h("div", { class: "t" }, Array.from({ length: N }, (_, i) => h("i", { class: i < on ? (i === on - 1 ? "cur" : "") : "off" }))), h("b", null, `${Math.round(pct * 100)}%`)),
      h("p", null, s0.complete ? t("complete") : `${s0.mandatory_passed} ${t("passedOf")} ${s0.mandatory}`)));
    if (s0.groups.length || s0.conditions.length) side.append(h("div", { class: "card brk" },
      s0.groups.length ? h("div", { class: "h3" }, t("groups")) : null,
      s0.groups.length ? h("div", { class: "rows" }, s0.groups.map((g) => h("div", null, h("span", { class: "k" }, g.name),
        h("span", { class: "v" + (g.ok ? " ok" : "") }, `${g.passed}${g.min_subjects != null ? "/" + g.min_subjects : ""}${g.min_credits != null ? ` · ${g.credits}/${g.min_credits}` : ""}`)))) : null,
      s0.conditions.length ? h("div", { class: "h3", style: s0.groups.length ? "margin-top:12px" : null }, t("conditions")) : null,
      s0.conditions.length ? h("div", { class: "rows" }, s0.conditions.map((c) => h("div", null, h("span", { class: "k" }, c.text),
        h("button", { class: "v" + (c.met ? " ok" : " amber"), onclick: () => toggleCondition(c) }, c.met ? t("met") : t("pending"))))) : null));
    const warnings = st.edit ? [] : (D().warnings || []).filter((w) => !/ is planned/.test(w));
    if (warnings.length) side.append(h("div", { class: "card brk" }, h("div", { class: "h3" }, t("warnings")),
      h("div", { class: "req" }, warnings.map((w) => h("div", { class: "r" }, h("span", { class: "dot amber" }), h("span", null, w))))));
    if (!D().progress.events.length && !st.edit) side.append(h("div", { class: "card brk" }, h("div", { class: "h3" }, t("transcriptT")), h("p", { class: "ftext" }, t("transcriptText"))));
  }
  function refreshFilter() {
    if (st.view === "graph") {
      for (const node of els.stage.querySelectorAll(".node")) node.classList.toggle("out", !matches(node.dataset.id));
    } else renderStage();
  }

  // ---------------------------------------------------------------- stage
  function renderStage() {
    const stage = els.stage;
    stage.replaceChildren();
    if (st.view === "graph") renderGraph(stage);
    else if (st.view === "list") renderList(stage);
    else if (st.view === "roadmap") renderRoadmap(stage);
    else renderHistory(stage);
  }
  // ---- graph
  const NODE_W = 212, NODE_H = 82, COL_GAP = 116, ROW_GAP = 14, HEAD = 46, TERM_GAP = 24;
  let layout = null;
  function computeLayout() {
    const subj = subjectsOf();
    const yearSet = new Set(subj.map(yearOf));
    if (st.edit) { const n = D().plan.duration_years || Math.max(1, ...subj.map((x) => x.year || 0)); for (let y = 1; y <= n; y++) yearSet.add(y); }
    const years = [...yearSet].sort((a, b) => yearOrder(a) - yearOrder(b));
    const cols = years.map((y) => subj.filter((x) => yearOf(x) === y));
    const order = {};
    cols.forEach((c) => c.forEach((x, i) => { order[x.id] = i; }));
    const colOf = {}; cols.forEach((c, i) => c.forEach((x) => { colOf[x.id] = i; }));
    const prereq = {}, dependents = {};
    for (const x of subj) {
      prereq[x.id] = [...new Set([...refsOf(x.requires.enroll), ...refsOf(x.requires.final)].map(([r]) => r))].filter((r) => r in colOf);
      for (const r of prereq[x.id]) (dependents[r] ||= []).push(x.id);
    }
    const sortCol = (c, ref) => {
      const key = (x) => { const ns = ref(x.id).filter((r) => colOf[r] !== colOf[x.id]); return ns.length ? ns.reduce((a, r) => a + order[r], 0) / ns.length : order[x.id]; };
      const keyed = c.map((x) => [x, x.term || 0, key(x)]);
      keyed.sort((a, b) => a[1] - b[1] || a[2] - b[2]);
      keyed.forEach(([x], i) => { order[x.id] = i; c[i] = x; });
    };
    for (let pass = 0; pass < 4; pass++) {
      for (let i = 1; i < cols.length; i++) sortCol(cols[i], (id) => prereq[id]);
      for (let i = cols.length - 2; i >= 0; i--) sortCol(cols[i], (id) => dependents[id] || []);
    }
    const pos = {}, heads = [], terms = [];
    let height = 0;
    cols.forEach((c, i) => {
      const x = i * (NODE_W + COL_GAP);
      let y = HEAD, lastTerm = null;
      const hasTerms = c.some((s0) => s0.term);
      c.forEach((sub) => {
        if (hasTerms && sub.term !== lastTerm) { if (lastTerm !== null) y += TERM_GAP - ROW_GAP; terms.push({ x, y, term: sub.term }); y += 16; lastTerm = sub.term; }
        pos[sub.id] = { x, y, col: i }; y += NODE_H + ROW_GAP;
      });
      heads.push({ x, year: years[i], ids: c.map((s0) => s0.id), bottom: y });
      height = Math.max(height, y + (st.edit ? 52 : 0));
    });
    return { pos, heads, terms, width: cols.length * (NODE_W + COL_GAP) - COL_GAP, height };
  }
  function renderGraph(stage) {
    layout = computeLayout();
    const view = h("div", { class: "view graph", tabindex: "0", "aria-label": t("graph") });
    const board = h("div", { class: "board", style: `width:${layout.width}px;height:${layout.height}px` });
    const svg = s("svg", { class: "edges", width: layout.width, height: layout.height });
    board.append(svg);
    for (const hd of layout.heads) {
      const passed = hd.ids.filter((id) => status(id).state === "passed").length;
      const ticks = h("span", { class: "ticks" }, hd.ids.map((id) => h("i", { class: status(id).state === "passed" ? "" : "off" })));
      board.append(h("div", { class: "colhead", style: `left:${hd.x}px;width:${NODE_W}px` }, h("b", null, yearLabel(hd.year)), ticks, `${passed}/${hd.ids.length}`));
    }
    for (const tm of layout.terms) if (tm.term) board.append(h("div", { class: "termlbl", style: `left:${tm.x}px;top:${tm.y}px` }, `${t("term")} ${tm.term}`));
    if (st.edit) for (const hd of layout.heads) board.append(h("button", { class: "ghost", style: `left:${hd.x}px;top:${hd.bottom}px`, onclick: () => subjectForm(null, hd.year) }, icon("plus"), t("addSubject")));
    for (const sub of subjectsOf()) board.append(nodeEl(sub, layout.pos[sub.id]));
    view.append(board);
    view.append(h("div", { class: "zoom" },
      h("div", { class: "pair" }, h("button", { title: t("zoomIn"), "aria-label": t("zoomIn"), onclick: () => zoomBy(1.2) }, "+"),
        h("button", { title: t("zoomOut"), "aria-label": t("zoomOut"), onclick: () => zoomBy(1 / 1.2) }, "−")),
      h("button", { title: t("fit"), "aria-label": t("fit"), onclick: () => fit() }, metaIcon("fit")),
      h("button", { title: t("allLinks"), "aria-label": t("allLinks"), "aria-pressed": String(st.showAll), onclick: (e) => {
        st.showAll = !st.showAll; localStorage.setItem("nexo-degree-all", st.showAll ? "1" : "0"); e.currentTarget.setAttribute("aria-pressed", String(st.showAll)); drawEdges(); } }, metaIcon("links"))));
    view.append(h("p", { class: "sample" }, [t("hintPan"), t("hintZoom"), st.edit ? t("dragLink") : t("quickRecord"), t("hintKeys")].join(" · ")));
    stage.append(view);
    els.view = view; els.board = board; els.svg = svg;
    bindPanZoom(view);
    if (!st.fitted) { fit(true); st.fitted = true; } else applyTransform();
    drawEdges();
    highlight();
  }
  // a subject's state, on the subject itself: the only place the app uses colour
  function stateChip(stt) {
    return h("span", { class: `chip s-${stt.state}` }, h("span", { class: "dot" }), stt.final.open && stt.state === "course-approved" ? t("finalOpen") : t("one-" + stt.state));
  }
  function nodeEl(sub, p) {
    const stt = status(sub.id);
    const conflict = (D().warnings || []).some((w) => w.startsWith(sub.id + " is planned"));
    const planTag = stt.planning ? h("span", { class: "pl" + (stt.planning === "deferred" ? " def" : "") + (conflict ? " warn" : ""), title: conflict ? D().warnings.find((w) => w.startsWith(sub.id + " is planned")) : null },
      stt.planning === "deferred" ? t("deferred") : (stt.period || t("planned"))) : null;
    const grade = stt.academic.grade != null ? `${t("grade")} ${stt.academic.grade}` : null;
    const attempts = stt.academic.attempts.final_failed + stt.academic.attempts.course_failed;
    const el = h("button", { class: `node brk s-${stt.state}${matches(sub.id) ? "" : " out"}`, style: `left:${p.x}px;top:${p.y}px`, dataset: { id: sub.id },
      "aria-label": `${sub.name}: ${t("s-" + stt.state)}`,
      onclick: (e) => { e.stopPropagation(); select(st.selected === sub.id ? null : sub.id); },
      ondblclick: (e) => { e.stopPropagation(); if (st.edit) return subjectForm(sub); if (stt.state !== "passed") recordForm(sub, stt.academic.course_approved && sub.final_exam !== false && !stt.academic.in_progress ? "final" : "course"); },
      onmouseenter: () => { st.hover = sub.id; if (!st.selected) { highlight(); drawEdges(); } },
      onmouseleave: () => { st.hover = null; if (!st.selected) { highlight(); drawEdges(); } } },
      h("span", { class: "hd" }, h("span", { class: "code" }, sub.code || sub.id), stateChip(stt)),
      h("span", { class: "nm" }, sub.name),
      h("span", { class: "ft" }, sub.credits != null ? h("span", null, `${sub.credits} cr`) : null, grade ? h("span", null, grade) : null,
        attempts ? h("span", { class: "bad" }, `×${attempts}`) : null, planTag),
      st.edit ? h("span", { class: "port", title: t("dragLink"), onpointerdown: startLink(sub.id), onclick: (e) => e.stopPropagation() }) : null);
    return el;
  }
  function startLink(from) {
    return (e) => {
      e.stopPropagation(); e.preventDefault();
      const a = layout.pos[from], x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2;
      const tmp = s("path", { class: "linking", d: `M${x1} ${y1}` });
      els.svg.append(tmp);
      let target = null;
      const clear = () => els.board.querySelectorAll(".node.hit").forEach((n) => n.classList.remove("hit"));
      const move = (ev) => {
        const r = els.view.getBoundingClientRect(), x2 = (ev.clientX - r.left - st.panX) / st.zoom, y2 = (ev.clientY - r.top - st.panY) / st.zoom;
        tmp.setAttribute("d", `M${x1} ${y1} C${x1 + 60} ${y1} ${x2 - 60} ${y2} ${x2} ${y2}`);
        const node = (document.elementFromPoint(ev.clientX, ev.clientY) || document.body).closest(".node");
        const id = node && node.dataset.id !== from ? node.dataset.id : null;
        if (id !== target) { clear(); target = id; if (id) node.classList.add("hit"); }
      };
      const up = () => {
        window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
        tmp.remove(); clear();
        if (target) linkForm(target, from);
      };
      window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
    };
  }
  function focusId() { return st.selected || st.hover; }
  function highlight() {
    if (!els.board) return;
    const id = focusId(), { up, down } = chains(id);
    els.board.classList.toggle("dim", !!id);
    for (const node of els.board.querySelectorAll(".node")) {
      const nid = node.dataset.id;
      node.classList.toggle("sel", nid === st.selected);
      node.classList.toggle("up", up.has(nid));
      node.classList.toggle("down", down.has(nid) && !up.has(nid));
    }
  }
  function drawEdges() {
    if (!els.svg || !layout) return;
    const svg = els.svg; svg.replaceChildren();
    const id = focusId(), { up, down } = chains(id), subj = byId();
    for (const x of subjectsOf()) {
      for (const which of ["enroll", "final"]) {
        for (const [ref, level] of refsOf(x.requires[which])) {
          if (!subj[ref]) continue;
          const isUp = up.has(ref) && (x.id === id || up.has(x.id));
          const isDown = (ref === id || down.has(ref)) && down.has(x.id);
          if (!st.showAll && !isUp && !isDown) continue;
          const a = layout.pos[ref], b = layout.pos[x.id];
          let d;
          if (a.col < b.col) {
            const x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2, x2 = b.x, y2 = b.y + NODE_H / 2, dx = Math.max(40, (x2 - x1) / 2);
            d = `M${x1} ${y1} C${x1 + dx} ${y1} ${x2 - dx} ${y2} ${x2} ${y2}`;
          } else {
            const x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2, x2 = b.x + NODE_W, y2 = b.y + NODE_H / 2, bulge = 46 + Math.abs(y2 - y1) * 0.08;
            d = `M${x1} ${y1} C${x1 + bulge} ${y1} ${Math.max(x1, x2) + bulge} ${y2} ${x2} ${y2}`;
          }
          const met = level === "course" ? status(ref).academic.course_approved : status(ref).state === "passed";
          const cls = [which === "final" ? "final" : "", isUp ? "up" : isDown ? "down" : "", !isUp && !isDown && met ? "met" : ""].join(" ").trim();
          const path = s("path", { d, class: cls });
          const title = s("title"); title.textContent = `${ref} → ${x.id} · ${which === "final" ? t("finalReq") : t("enrollReq")} (${level === "course" ? t("courseApproved") : t("passedL")})`;
          path.append(title);
          svg.append(path);
          const end = a.col < b.col ? [b.x, b.y + NODE_H / 2] : [b.x + NODE_W, b.y + NODE_H / 2];
          svg.append(s("circle", { cx: end[0], cy: end[1], r: 2.6, class: isUp ? "up" : isDown ? "down" : "" }));
        }
      }
    }
  }
  function applyTransform() {
    if (!els.board) return;
    els.board.style.transform = `translate(${st.panX}px, ${st.panY}px) scale(${st.zoom})`;
  }
  // the free area of the board: below the floating bars, right of the left panel, left of the contextual panel
  function freeArea() {
    const w = els.view.clientWidth || 800, hgt = els.view.clientHeight || 600;
    const stage = els.stage.getBoundingClientRect(), bar = app.querySelector(".scale, .editbar");
    const top = bar ? bar.getBoundingClientRect().bottom - stage.top + 18 : 90;
    const left = st.side && !narrow() ? els.side.getBoundingClientRect().right - stage.left + 24 : 24;
    const right = !els.pin.hidden && !narrow() ? stage.right - els.pin.getBoundingClientRect().left + 16 : 60;
    return { left, top, w: Math.max(200, w - left - right), h: Math.max(160, hgt - top - 40) };
  }
  function fit(readable) {
    // the first view fits the height and keeps cards readable (pan sideways); the Fit button shows everything
    if (!els.view || !layout) return;
    const a = freeArea();
    const all = Math.min(a.w / layout.width, a.h / layout.height);
    st.zoom = readable ? Math.max(0.7, Math.min(1, a.h / layout.height, Math.max(all, 0.7))) : Math.max(0.2, Math.min(1.1, all));
    st.panX = a.left + Math.max(0, (a.w - layout.width * st.zoom) / 2); st.panY = a.top;
    applyTransform();
  }
  function zoomBy(f, cx, cy) {
    const w = els.view.clientWidth, hgt = els.view.clientHeight;
    cx = cx ?? w / 2; cy = cy ?? hgt / 2;
    const z = Math.max(0.2, Math.min(2.5, st.zoom * f));
    st.panX = cx - (cx - st.panX) * (z / st.zoom); st.panY = cy - (cy - st.panY) * (z / st.zoom); st.zoom = z;
    applyTransform();
  }
  function centerOn(id) {
    if (!layout || !layout.pos[id] || !els.view) return;
    const p = layout.pos[id], a = freeArea();
    st.panX = a.left + a.w / 2 - (p.x + NODE_W / 2) * st.zoom; st.panY = a.top + a.h / 2 - (p.y + NODE_H / 2) * st.zoom;
    applyTransform();
  }
  function bindPanZoom(view) {
    let drag = null;
    view.addEventListener("pointerdown", (e) => {
      if (e.target.closest(".node, .zoom, .ghost")) return;
      drag = { x: e.clientX, y: e.clientY, px: st.panX, py: st.panY, moved: false };
      view.setPointerCapture(e.pointerId); view.classList.add("drag");
    });
    view.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      st.panX = drag.px + dx; st.panY = drag.py + dy; applyTransform();
    });
    const end = () => { if (drag && !drag.moved && st.selected) select(null); drag = null; view.classList.remove("drag"); };
    view.addEventListener("pointerup", end); view.addEventListener("pointercancel", () => { drag = null; view.classList.remove("drag"); });
    view.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = view.getBoundingClientRect();
      if (e.ctrlKey || e.metaKey) zoomBy(Math.exp(-e.deltaY * 0.0022), e.clientX - r.left, e.clientY - r.top);
      else { st.panX -= e.deltaX; st.panY -= e.deltaY; applyTransform(); }
    }, { passive: false });
  }

  // ---- list
  function renderList(stage) {
    const wrap = h("div", { class: "view scroll" });
    const subj = subjectsOf();
    const years = [...new Set(subj.map(yearOf))].sort((a, b) => yearOrder(a) - yearOrder(b));
    let shown = 0;
    for (const y of years) {
      const rows = subj.filter((x) => yearOf(x) === y && matches(x.id));
      if (!rows.length) continue;
      shown += rows.length;
      const all = subj.filter((x) => yearOf(x) === y);
      wrap.append(h("div", { class: "yearhd" }, yearLabel(y), h("span", null, `${all.filter((x) => status(x.id).state === "passed").length}/${all.length}`)));
      wrap.append(h("table", { class: "tbl brk" },
        h("thead", null, h("tr", null, ["", t("subject"), t("credits"), t("status"), t("enroll"), t("final"), t("grade"), t("attempts"), t("plan")].map((c) => h("th", null, c)))),
        h("tbody", null, rows.map((x) => {
          const stt = status(x.id), a = stt.academic;
          const enroll = a.course_approved || stt.state === "in-progress" ? h("span", { class: "muted" }, "—") : stt.enroll.ok ? h("span", { class: "ok" }, t("open")) : h("span", { class: "muted" }, t("locked"));
          const fin = !stt.final.needed ? h("span", { class: "muted" }, a.final === "passed" ? t("f-passed") : "—") : stt.final.ok ? h("span", { class: "amber" }, t("open")) : h("span", { class: "muted" }, t("locked"));
          return h("tr", { class: st.selected === x.id ? "sel" : "", onclick: () => select(x.id) },
            h("td", { class: "muted" }, x.code || x.id), h("td", { class: "nm" }, x.name), h("td", { class: "muted" }, x.credits ?? "—"), h("td", null, stateChip(stt)),
            h("td", null, enroll), h("td", null, fin), h("td", null, a.grade ?? "—"),
            h("td", { class: a.attempts.course_failed + a.attempts.final_failed ? "bad" : "muted" }, `${a.attempts.course}/${a.attempts.final}`),
            h("td", { class: "muted" }, stt.planning ? (stt.planning === "deferred" ? t("deferred") : stt.period || t("planned")) : ""));
        }))));
    }
    if (!shown) wrap.append(h("div", { class: "empty" }, "—"));
    stage.append(wrap);
  }

  // ---- roadmap
  function renderRoadmap(stage) {
    const wrap = h("div", { class: "view scroll" });
    const conflicts = (D().warnings || []).filter((w) => / is planned/.test(w));
    if (conflicts.length) wrap.append(h("div", { class: "notice brk" }, h("b", null, t("conflicts")), conflicts.map((c) => h("div", null, c))));
    const subj = subjectsOf(), events = D().progress.events.filter((e) => !e.void);
    const periods = new Set(st.extraPeriods);
    for (const x of subj) { const p = status(x.id).period; if (p) periods.add(p); }
    for (const e of events) if (e.period) periods.add(e.period);
    const lanes = h("div", { class: "lanes" });
    const ticket = (x, opts = {}) => {
      const stt = status(x.id);
      const el = h("button", { class: `ticket brk s-${stt.state}${opts.hist ? " hist" : ""}${st.selected === x.id ? " sel" : ""}`, draggable: opts.hist ? null : "true",
        onclick: () => select(x.id),
        ondragstart: (e) => { e.dataTransfer.setData("text/plain", x.id); e.dataTransfer.effectAllowed = "move"; } },
        h("span", { class: "nm" }, x.name),
        h("span", { class: "mt" }, h("span", null, x.code || x.id), h("span", { title: t("officialYear") }, yearLabel(yearOf(x))),
          opts.warn ? h("span", { class: "warn" }, "!") : null,
          opts.outcome ? h("span", { class: "chip" }, opts.outcome) : stateChip(stt)));
      return el;
    };
    const lane = (title, sub, items, dropPeriod, muted) => {
      const el = h("section", { class: "lane brk" + (muted ? " muted" : "") }, h("h3", null, title, h("span", null, sub)), items.length ? items : h("div", { class: "empty" }, t("dropHere")));
      if (dropPeriod !== undefined) {
        el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("over"); });
        el.addEventListener("dragleave", () => el.classList.remove("over"));
        el.addEventListener("drop", (e) => {
          e.preventDefault(); el.classList.remove("over");
          const id = e.dataTransfer.getData("text/plain");
          if (!id) return;
          if (dropPeriod === null) submit({ action: "schedule", subject: id, planning: null }, t("saved"));
          else if (dropPeriod === "deferred") submit({ action: "schedule", subject: id, planning: "deferred", period: "" }, t("saved"));
          else submit({ action: "schedule", subject: id, planning: "planned", period: dropPeriod }, t("saved"));
        });
      }
      return el;
    };
    const avail = subj.filter((x) => { const stt = status(x.id); return !stt.planning && (stt.state === "available" || stt.state === "failed") && matches(x.id); });
    lanes.append(lane(t("unplanned"), String(avail.length), avail.map((x) => ticket(x)), null, true));
    for (const p of [...periods].sort(byNatural)) {
      const taken = [];
      for (const e of events) if (e.period === p && e.kind === "course") { const x = byId()[e.subject]; if (x && matches(x.id)) taken.push(ticket(x, { hist: true, outcome: t("o-" + e.outcome) })); }
      const planned = subj.filter((x) => status(x.id).planning === "planned" && status(x.id).period === p && matches(x.id))
        .map((x) => ticket(x, { warn: conflicts.some((c) => c.startsWith(x.id + " ")) }));
      lanes.append(lane(p, `${taken.length ? taken.length + " " + t("taken").toLowerCase() : ""}${taken.length && planned.length ? " · " : ""}${planned.length ? planned.length + " " + t("planned").toLowerCase() : ""}`, [...taken, ...planned], p));
    }
    const noPeriod = subj.filter((x) => status(x.id).planning === "planned" && !status(x.id).period && matches(x.id));
    lanes.append(lane(t("noPeriod"), String(noPeriod.length), noPeriod.map((x) => ticket(x)), "", true));
    const deferred = subj.filter((x) => status(x.id).planning === "deferred" && matches(x.id));
    lanes.append(lane(t("deferred"), String(deferred.length), deferred.map((x) => ticket(x)), "deferred", true));
    const add = h("section", { class: "lane brk muted" }, h("h3", null, t("newPeriod")),
      h("div", { class: "fld" }, h("input", { placeholder: t("periodHint"), onkeydown: (e) => { if (e.key === "Enter" && e.target.value.trim()) { st.extraPeriods.push(e.target.value.trim()); renderStage(); } } })));
    lanes.append(add);
    wrap.append(lanes);
    stage.append(wrap);
  }

  // ---- history
  function renderHistory(stage) {
    const wrap = h("div", { class: "view scroll" });
    const names = {}; for (const x of subjectsOf()) names[x.id] = x.name; for (const x of D().progress.extra) names[x.id] = x.name;
    const evs = [...D().progress.events].filter((e) => !st.query || fold(`${e.subject} ${names[e.subject] || ""}`).includes(fold(st.query)))
      .sort((a, b) => byNatural(b.date || b.period || "", a.date || a.period || "") || (a.id < b.id ? 1 : -1));
    wrap.append(h("table", { class: "tbl brk" },
      h("thead", null, h("tr", null, [t("date"), t("subject"), t("kind"), t("outcome"), t("grade"), t("note"), ""].map((c) => h("th", null, c)))),
      h("tbody", null, evs.length ? evs.map((e) => h("tr", { class: e.void ? "void" : "", onclick: () => byId()[e.subject] && select(e.subject) },
        h("td", { class: "muted" }, e.date || e.period || "—"), h("td", { class: "nm" }, `${names[e.subject] || e.subject}`),
        h("td", null, t("k-" + e.kind)), h("td", { class: outcomeClass(e) }, t("o-" + e.outcome)), h("td", null, e.grade ?? "—"),
        h("td", { class: "muted" }, [e.free ? t("freeExam") : null, e.exception ? `${t("excepted")}: ${e.exception}` : null, e.revisions && e.revisions.length ? t("revised") : null, e.void ? `${t("voided")}: ${e.void.reason}` : null, e.note].filter(Boolean).join(" · ")),
        h("td", null, e.void ? null : h("span", { class: "acts" },
          h("button", { class: "mini", onclick: (ev) => { ev.stopPropagation(); eventForm(e); } }, t("amend")),
          h("button", { class: "mini", onclick: (ev) => { ev.stopPropagation(); voidForm(e); } }, t("void")))))) : h("tr", null, h("td", { colspan: "7", class: "muted" }, t("noHistory"))))));
    if (D().outside && D().outside.length) wrap.append(h("div", { class: "yearhd", style: "margin-top:26px" }, t("outside"), h("span", null, t("outsideNote"))));
    stage.append(wrap);
  }
  const outcomeClass = (e) => (["passed", "promoted", "course"].includes(e.outcome) ? "ok" : ["failed", "withdrawn"].includes(e.outcome) ? "bad" : e.outcome === "in-progress" ? "" : "muted");

  // ---------------------------------------------------------------- detail
  function select(id, center) {
    st.selected = id;
    if (narrow() && st.side && id) { st.side = false; els.side.hidden = true; app.classList.remove("side-open"); }
    renderDetail();
    if (st.view === "graph") { highlight(); drawEdges(); if (center && id) centerOn(id); }
    else if (st.view === "list" || st.view === "roadmap") renderStage();
  }
  function reqTree(req) {
    if (!req) return h("div", { class: "none" }, t("none"));
    if (req.all) return h("div", { class: "req" }, req.all.map(reqTree));
    if (req.any) return h("div", { class: "grp" }, h("div", { class: "any" }, t("oneOf")), req.any.map(reqTree));
    const subj = byId(), s0 = D().summary;
    let ok = false, text, level = "";
    if (req.subject) {
      const stt = status(req.subject);
      ok = req.level === "course" ? stt.academic.course_approved : stt.state === "passed";
      text = h("span", { class: "tx lnk", onclick: () => select(req.subject, true) }, subj[req.subject] ? subj[req.subject].name : req.subject);
      level = req.level === "course" ? t("courseApproved") : t("passedL");
    } else if (req.credits) {
      ok = s0.credits >= req.credits; text = h("span", { class: "tx" }, `${req.credits} ${t("creditsReq")}`); level = `${+s0.credits.toFixed(1)}`;
    } else if (req.condition) {
      const c = s0.conditions.find((x) => x.id === req.condition) || { text: req.condition, met: false };
      ok = c.met; text = h("span", { class: "tx lnk", onclick: () => toggleCondition(c) }, `${t("conditionL")}: ${c.text}`); level = ok ? t("met") : t("pending");
    } else if (req.year != null) {
      const ids = subjectsOf().filter((x) => x.year === req.year && x.kind === "mandatory").map((x) => x.id);
      ok = ids.every((id) => (req.level === "course" ? status(id).academic.course_approved : status(id).state === "passed"));
      text = h("span", { class: "tx" }, req.year === 0 ? t("entryComplete") : t("yearComplete", { y: req.year })); level = req.level === "course" ? t("courseApproved") : t("passedL");
    } else if (req.count) {
      const pool = req.from || subjectsOf().map((x) => x.id);
      const n = pool.filter((id) => status(id) && (req.level === "course" ? status(id).academic.course_approved : status(id).state === "passed")).length;
      ok = n >= req.count; text = h("span", { class: "tx", title: (req.from || []).map((id) => (subj[id] || {}).name || id).join(", ") }, t("countReq", { n: req.count })); level = `${n}/${req.count}`;
    }
    return h("div", { class: "r" }, h("span", { class: "dot " + (ok ? "ok" : "") }), text, h("span", { class: "lv" }, level));
  }
  function pinHead(tipo, name, closable) {
    return h("div", { class: "pin-hd" }, h("div", null, h("span", { class: "pin-tipo" }, tipo), h("b", null, name)),
      closable ? h("button", { class: "x", title: t("close"), "aria-label": t("close"), onclick: () => select(null) }, icon("x")) : null);
  }
  const sect = (title, ...kids) => h("section", null, h("h3", null, title), ...kids);
  function renderDetail() {
    const box = els.pin;
    box.replaceChildren();
    if (st.edit) return renderEditDetail(box);
    box.hidden = !st.selected;
    app.classList.toggle("pin-open", !!st.selected);
    if (!st.selected) return;
    const x = byId()[st.selected], stt = status(x.id), a = stt.academic;
    const meta = [x.code && x.code !== x.id ? x.code : x.id, yearLabel(yearOf(x)).toLowerCase(), x.term ? `${t("term").toLowerCase()} ${x.term}` : null, x.credits != null ? `${x.credits} ${t("creditsReq")}` : null, x.hours != null ? `${x.hours} h` : null, x.kind !== "mandatory" ? t("kd-" + x.kind).toLowerCase() : null].filter(Boolean).join(" · ");
    const body = h("div", { class: "pin-body" },
      h("div", { class: "rows" },
        h("div", null, h("span", { class: "k" }, t("course")), h("span", { class: "v" + (a.course === "failed" ? " bad" : ["passed", "promoted", "equivalence"].includes(a.course) ? " ok" : "") }, t("c-" + a.course))),
        h("div", null, h("span", { class: "k" }, t("final")), h("span", { class: "v" + (a.final === "passed" ? " ok" : a.final === "failed" ? " bad" : stt.final.open ? " amber" : "") }, t("f-" + a.final) + (stt.final.needed && !stt.final.ok ? ` · ${t("locked")}` : ""))),
        a.how ? h("div", null, h("span", { class: "k" }, t("how")), h("span", { class: "v ok" }, t("how-" + a.how))) : null,
        h("div", null, h("span", { class: "k" }, t("grade")), h("span", { class: "v" }, a.grade ?? "—")),
        h("div", null, h("span", { class: "k" }, t("attempts")), h("span", { class: "v" + (a.attempts.course_failed + a.attempts.final_failed ? " bad" : "") }, `${t("course").toLowerCase()} ${a.attempts.course} · ${t("final").toLowerCase()} ${a.attempts.final}`)),
        h("div", null, h("span", { class: "k" }, t("planning")), h("span", { class: "v" }, stt.planning ? (stt.planning === "deferred" ? t("deferred") : `${t("planned")}${stt.period ? " · " + stt.period : ""}`) : t("notPlanned")))),
      h("div", { class: "acciones" }, actionButtons(x, stt)),
      sect(t("toEnroll"), h("div", { class: "req" }, reqTree(x.requires.enroll))),
      sect(t("toFinal"), x.final_exam === false ? h("div", { class: "none" }, t("notRequired")) : h("div", { class: "req" }, reqTree(x.requires.final))));
    if (stt.remaining.length) body.append(sect(t("remaining"), h("ol", { class: "steps" }, stt.remaining.map((r) => h("li", null, r)))));
    if (stt.unlocks.length) {
      const merged = new Map();
      for (const u of stt.unlocks) { const m = merged.get(u.id) || []; m.push(u); merged.set(u.id, m); }
      body.append(sect(t("unlocks"), h("div", { class: "lks" }, [...merged].map(([id, us]) =>
        h("button", { class: "lk", onclick: () => select(id, true), title: us.map((u) => `${u.for === "final" ? t("finalReq") : t("enrollReq")} · ${u.level === "course" ? t("courseApproved") : t("passedL")}`).join("\n") },
          (byId()[id] || {}).name || id, h("i", null, us.map((u) => (u.for === "final" ? t("final") : t("enroll")).toUpperCase()).join(" · ")))))));
    }
    const hist = D().progress.events.filter((e) => resolvesTo(e) === x.id);
    body.append(sect(t("historyT"), hist.length ? h("div", null, hist.map(eventRow)) : h("div", { class: "none" }, t("noHistory"))));
    if (stt.note || x.notes) body.append(sect(t("note"), x.notes ? h("p", null, x.notes) : null, stt.note ? h("p", null, stt.note) : null));
    box.append(pinHead(h("span", { class: `chip s-${stt.state}` }, h("span", { class: "dot" }), stt.final.open && stt.state === "course-approved" ? t("finalOpen") : t("s-" + stt.state)), x.name, true),
      h("div", { class: "pin-body", style: "padding-bottom:0" }, h("div", { class: "ruta", style: "margin-top:8px" }, meta)), body);
  }
  function resolvesTo(e) {
    // the subject an event counts for, as the server resolved it through the plan migrations
    return (D().resolved || {})[e.id] ?? null;
  }

  // ---- the plan editor's panel
  function renderEditDetail(box) {
    box.hidden = false;
    app.classList.add("pin-open");
    const plan = D().plan;
    if (!st.selected) {
      const body = h("div", { class: "pin-body" },
        h("div", { class: "ruta", style: "margin-top:8px" }, [plan.institution, plan.version, plan.duration_years ? `${plan.duration_years} ${t("yearsL").toLowerCase()}` : null, `${plan.subjects.length} ${t("subjectsN")}`].filter(Boolean).join(" · ")),
        h("div", { class: "acciones" }, h("button", { class: "act primary", onclick: () => subjectForm(null, 1) }, icon("plus"), t("addSubject")),
          h("button", { class: "act", onclick: metaForm }, icon("edit"), t("editData")), h("button", { class: "act", onclick: everyForm }, t("everyTitle"))));
      const issues = D().editing.issues || [], warns = D().editing.warnings || [];
      if (issues.length) body.append(sect(t("cannotApply").replace(":", ""), h("div", { class: "req" }, issues.map((w) => h("div", { class: "r" }, h("span", { class: "dot bad" }), h("span", null, w))))));
      if (warns.length) body.append(sect(t("warnings"), h("div", { class: "req" }, warns.map((w) => h("div", { class: "r" }, h("span", { class: "dot amber" }), h("span", null, w))))));
      if (plan.review.length) body.append(sect(t("reviewItems"), h("div", { class: "notes" }, plan.review.map((r) =>
        h("div", { class: "rv" }, h("b", null, t("rv-" + r.kind)), r.subject && byId()[r.subject] ? h("span", { class: "lnk", onclick: () => select(r.subject, true) }, r.subject) : null, h("span", null, r.text))))));
      if (plan.rules.length) body.append(sect(t("rules"), h("div", { class: "notes" }, plan.rules.map((r) => h("div", { class: "rv" }, h("span", null, r.text))))));
      body.append(h("p", { class: "ruta", style: "margin-top:14px" }, t("dragLink")));
      box.append(pinHead(h("span", { class: "chip" }, h("span", { class: "dot amber" }), t("planData")), plan.degree, false), body);
      return;
    }
    const x = byId()[st.selected];
    const meta = [x.code || x.id, yearLabel(yearOf(x)).toLowerCase(), x.term ? `${t("term").toLowerCase()} ${x.term}` : null, x.credits != null ? `${x.credits} ${t("creditsReq")}` : null, t("kd-" + x.kind).toLowerCase()].filter(Boolean).join(" · ");
    const body = h("div", { class: "pin-body" },
      h("div", { class: "ruta", style: "margin-top:8px" }, meta),
      h("div", { class: "acciones" }, h("button", { class: "act primary", onclick: () => subjectForm(x) }, icon("edit"), t("editSubject")),
        h("button", { class: "act danger", onclick: () => removeForm(x) }, t("removeSubject"))),
      sect(t("toEnroll"), reqEditor(x, "enroll")), sect(t("toFinal"), reqEditor(x, "final")));
    if (x.notes || x.source) body.append(sect(t("notesL"), h("div", { class: "notes" },
      x.notes ? h("div", { class: "rv" }, h("span", null, x.notes)) : null, x.source ? h("div", { class: "rv" }, h("b", null, t("sourceL")), h("span", null, x.source)) : null)));
    const reviews = D().plan.review.filter((r) => r.subject === x.id);
    if (reviews.length) body.append(sect(t("reviewItems"), h("div", { class: "notes" }, reviews.map((r) => h("div", { class: "rv" }, h("b", null, t("rv-" + r.kind)), h("span", null, r.text))))));
    const by = subjectsOf().filter((o) => ["enroll", "final"].some((w) => refsOf(o.requires[w]).some(([r]) => r === x.id)));
    if (by.length) body.append(sect(t("requiredBy"), h("div", { class: "lks" }, by.map((o) => h("button", { class: "lk", onclick: () => select(o.id, true) }, o.name)))));
    box.append(pinHead(h("span", { class: "chip" }, h("span", { class: "dot amber" }), t("editing")), x.name, true), body);
  }
  function reqEditor(x, which) {
    const req = x.requires[which], items = req ? (req.all ? req.all : [req]) : [];
    const subj = byId(), wrap = h("div", { class: "req reqed" });
    if (!items.length) wrap.append(h("div", { class: "none" }, t("none")));
    for (const item of items) {
      if (item.subject) {
        wrap.append(h("div", { class: "r" }, h("span", { class: "tx lnk", onclick: () => select(item.subject, true) }, (subj[item.subject] || {}).name || item.subject),
          h("span", { class: "lv" }, item.level === "course" ? t("courseApproved") : t("passedL")),
          h("button", { class: "mini", title: t("removeSubject"), onclick: () => submitPlan({ action: "unlink", plan: D().plan.id, subject: x.id, requires: item.subject, which, level: item.level }) }, "×")));
      } else wrap.append(h("div", { class: "cx" }, reqTree(item), h("div", { class: "none" }, t("complexReq"))));
    }
    const others = subjectsOf().filter((o) => o.id !== x.id).sort((a, b) => yearOrder(yearOf(a)) - yearOrder(yearOf(b)) || byNatural(a.name, b.name));
    if (others.length) {
      const pick = h("select", null, others.map((o) => h("option", { value: o.id }, `${o.year != null ? o.year + " · " : ""}${o.name}`)));
      const level = select_("level", [["course", t("courseApproved")], ["passed", t("passedL")]], which === "final" ? "passed" : "course");
      wrap.append(h("div", { class: "addreq" }, pick, level, h("button", { class: "act", onclick: () => submitPlan({ action: "link", plan: D().plan.id, subject: x.id, requires: pick.value, which, level: level.value }) }, icon("plus"), t("addReq"))));
    }
    return wrap;
  }
  function eventRow(e) {
    const flags = [e.free ? t("freeExam") : null, e.exception ? `${t("excepted")}: ${e.exception}` : null, e.revisions && e.revisions.length ? `${t("revised")} (${e.revisions.length})` : null, e.void ? `${t("voided")}: ${e.void.reason}` : null, e.source || null, e.note || null].filter(Boolean);
    const dotClass = e.void ? "" : outcomeClass(e) === "ok" ? "ok" : outcomeClass(e) === "bad" ? "bad" : e.outcome === "in-progress" ? "" : "";
    return h("div", { class: "ev" + (e.void ? " void" : "") }, h("span", { class: "dot " + dotClass }),
      h("div", null, h("div", { class: "what" }, h("b", null, t("k-" + e.kind)), ` · ${t("o-" + e.outcome)}${e.grade != null ? " · " + e.grade : ""}`),
        h("div", { class: "when" }, [e.date, e.period].filter(Boolean).join(" · ") || "—"), flags.length ? h("div", { class: "extra" }, flags.join(" · ")) : null),
      e.void ? h("span") : h("div", { class: "acts" }, h("button", { class: "mini", onclick: () => eventForm(e) }, t("amend")), h("button", { class: "mini", onclick: () => voidForm(e) }, t("void"))));
  }
  function actionButtons(x, stt) {
    const a = stt.academic, out = [];
    if (!a.passed) {
      if (!a.course_approved || a.in_progress) out.push(h("button", { class: "act" + (stt.enroll.open || a.in_progress ? " primary" : ""), onclick: () => recordForm(x, "course") }, t("recCourse")));
      if (x.final_exam !== false && (a.course_approved || x.free_exam)) out.push(h("button", { class: "act" + (stt.final.open ? " primary" : ""), onclick: () => recordForm(x, "final") }, t("recFinal")));
      out.push(h("button", { class: "act", onclick: () => recordForm(x, "equivalence") }, t("recEquiv")));
      out.push(h("button", { class: "act", onclick: () => planForm(x, stt) }, t("planIt")));
    } else {
      out.push(h("button", { class: "act", onclick: () => recordForm(x, a.how === "promotion" ? "course" : "final") }, t("actions")));
    }
    return out;
  }

  // ---------------------------------------------------------------- forms
  const dialog = document.getElementById("dialog");
  function field(label, input) { return h("label", { class: "fld" }, h("span", null, label), input); }
  function openForm(title, sub, fields, build, opts = {}) {
    const endpoint = opts.endpoint || "/api/change";
    const expected = () => (endpoint === "/api/plan" ? (D().editing ? D().editing.revision : undefined) : D().revision);
    const msgs = h("div", { class: "msgs" });
    const exception = h("textarea", { name: "exception" });
    const excField = field(t("exception"), exception); excField.hidden = true;
    let stage = 0; // 0 = check, 1 = warnings shown, 2 = errors shown (needs exception)
    const saveBtn = h("button", { class: "act primary" + (opts.danger ? " danger" : ""), type: "submit" }, opts.saveLabel || t("save"));
    const form = h("form", { class: "form brk", method: "dialog", onsubmit: async (e) => {
      e.preventDefault();
      const op = build(form);
      if (!op) return;
      if (stage === 2) {
        if (!exception.value.trim()) { exception.focus(); return; }
        op.exception = exception.value.trim();
      }
      saveBtn.disabled = true;
      try {
        if (stage === 0 && !opts.direct) {
          const pre = await api(endpoint, { op, yes: false, expected: expected() });
          if (pre.ok === false && pre.error) return showMsgs([{ err: pre.error }]);
          const list = [...(pre.errors || []).map((m) => ({ err: m })), ...(pre.warnings || []).map((m) => ({ warn: m }))];
          if (pre.errors && pre.errors.length) { stage = 2; excField.hidden = false; saveBtn.textContent = t("saveException"); return showMsgs(list); }
          if (list.length) { stage = 1; saveBtn.textContent = t("saveAnyway"); return showMsgs(list); }
        }
        const res = await api(endpoint, { op, yes: true, expected: expected() });
        if (res.ok === false) {
          if (/changed since it was read/.test(res.error || "")) { toast(t("conflictConfirm"), true); dialog.close(); return load(true); }
          return showMsgs([...(res.errors || res.issues || []).map((m) => ({ err: m })), ...(res.error ? [{ err: res.error }] : [])]);
        }
        dialog.close(); toast(res.report ? `${t("saved")} · ${res.report}` : t("saved"));
        if (opts.after) opts.after(res);
        await load(true);
      } finally { saveBtn.disabled = false; }
    } },
      h("h2", null, title), sub ? h("div", { class: "sub" }, sub) : null, opts.text ? h("p", { class: "ftext" }, opts.text) : null, fields, excField, msgs,
      h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: () => dialog.close() }, t("cancel")), saveBtn));
    form.addEventListener("input", () => { if (stage === 1) { stage = 0; saveBtn.textContent = t("save"); msgs.replaceChildren(); } });
    function showMsgs(list) { msgs.replaceChildren(...list.map((m) => h("div", { class: "msg " + (m.err ? "err" : "warn") }, m.err || m.warn))); }
    dialog.replaceChildren(form);
    dialog.showModal();
    const first = form.querySelector("select, input, textarea"); if (first) first.focus();
  }
  const today = () => new Date().toISOString().slice(0, 10);
  function select_(name, options, value) { return h("select", { name }, options.map(([v, l]) => h("option", { value: v, selected: v === value ? true : null }, l))); }
  function periodsKnown() {
    const p = new Set(); for (const e of D().progress.events) if (e.period) p.add(e.period);
    for (const x of Object.values(D().subjects)) if (x.period) p.add(x.period);
    return h("datalist", { id: "periods" }, [...p].sort(byNatural).map((v) => h("option", { value: v })));
  }
  function outcomeOptions(kind) {
    return { course: ["in-progress", "passed", "promoted", "failed", "withdrawn"], final: ["passed", "failed", "absent"], equivalence: ["passed", "course"] }[kind].map((o) => [o, t("o-" + o)]);
  }
  function recordForm(x, kind) {
    const stt = status(x.id);
    const defaultOutcome = kind === "course" ? (stt.academic.in_progress ? "passed" : "in-progress") : "passed";
    const inProgress = kind === "course" && stt.academic.in_progress ? D().progress.events.find((e) => !e.void && e.kind === "course" && e.outcome === "in-progress" && resolvesTo(e) === x.id) : null;
    if (inProgress) return eventForm(inProgress, "passed");
    const fields = [
      field(t("outcome"), select_("outcome", outcomeOptions(kind), defaultOutcome)),
      h("div", { class: "two" }, field(t("grade"), h("input", { name: "grade", inputmode: "decimal" })), field(t("date"), h("input", { name: "date", type: "date", max: kind === "course" ? null : today() }))),
      field(t("period"), h("input", { name: "period", list: "periods", placeholder: t("periodHint") })), periodsKnown(),
      kind === "final" ? h("label", { class: "switch" }, h("input", { type: "checkbox", name: "free", checked: !stt.academic.course_approved ? true : null }), t("free")) : null,
      kind === "equivalence" ? field(t("source"), h("input", { name: "source" })) : null,
      field(t("note"), h("textarea", { name: "note" }))];
    openForm(`${t("k-" + kind)} · ${x.name}`, x.code || x.id, fields, (f) => ({
      action: "record", subject: x.id, kind, outcome: f.outcome.value, grade: f.grade.value || null, date: f.date.value || null,
      period: f.period.value.trim() || null, free: kind === "final" ? f.free.checked : false, source: f.source ? f.source.value.trim() || null : null, note: f.note.value.trim() || null }));
  }
  function eventForm(e, outcome) {
    const fields = [
      field(t("outcome"), select_("outcome", outcomeOptions(e.kind), outcome || e.outcome)),
      h("div", { class: "two" }, field(t("grade"), h("input", { name: "grade", value: e.grade ?? "" })), field(t("date"), h("input", { name: "date", type: "date", value: e.date || "" }))),
      field(t("period"), h("input", { name: "period", list: "periods", value: e.period || "", placeholder: t("periodHint") })), periodsKnown(),
      e.kind === "final" ? h("label", { class: "switch" }, h("input", { type: "checkbox", name: "free", checked: e.free ? true : null }), t("free")) : null,
      e.kind === "equivalence" ? field(t("source"), h("input", { name: "source", value: e.source || "" })) : null,
      field(t("note"), h("textarea", { name: "note" }, e.note || "")),
      field(t("reason"), h("input", { name: "reason", required: true }))];
    const names = byId();
    openForm(`${t("amend")} · ${t("k-" + e.kind)}`, `${(names[e.subject] || {}).name || e.subject} · ${e.id}`, fields, (f) => {
      const op = { action: "amend", event: e.id, reason: f.reason.value.trim() };
      const val = (v) => (v === "" ? "" : v);
      if (f.outcome.value !== e.outcome) op.outcome = f.outcome.value;
      if (String(e.grade ?? "") !== f.grade.value) op.grade = val(f.grade.value);
      if ((e.date || "") !== f.date.value) op.date = val(f.date.value);
      if ((e.period || "") !== f.period.value.trim()) op.period = val(f.period.value.trim());
      if ((e.note || "") !== f.note.value.trim()) op.note = f.note.value.trim();
      if (f.free && f.free.checked !== !!e.free) op.free = f.free.checked;
      if (f.source && (e.source || "") !== f.source.value.trim()) op.source = f.source.value.trim();
      return op;
    });
  }
  function voidForm(e) {
    const names = byId();
    openForm(`${t("void")} · ${t("k-" + e.kind)} ${t("o-" + e.outcome)}`, `${(names[e.subject] || {}).name || e.subject} · ${e.id}`,
      [field(t("reason"), h("input", { name: "reason", required: true }))], (f) => ({ action: "void", event: e.id, reason: f.reason.value.trim() }));
  }
  function planForm(x, stt) {
    const fields = [field(t("planning"), select_("planning", [["planned", t("planned")], ["deferred", t("deferred")], ["", t("notPlanned")]], stt.planning || "planned")),
      field(t("period"), h("input", { name: "period", list: "periods", value: stt.period || "", placeholder: t("periodHint") })), periodsKnown(),
      field(t("planNote"), h("textarea", { name: "note" }, stt.note || ""))];
    openForm(`${t("planIt")} · ${x.name}`, x.code || x.id, fields, (f) => ({ action: "schedule", subject: x.id, planning: f.planning.value || null, period: f.period.value.trim(), note: f.note.value.trim() }));
  }
  function toggleCondition(c) {
    openForm(`${t("conditionL")}`, c.text, [field(t("status"), select_("met", [["true", t("met")], ["false", t("pending")]], c.met ? "false" : "true")),
      field(t("date"), h("input", { name: "date", type: "date" })), field(t("note"), h("input", { name: "note" }))],
    (f) => ({ action: "condition", condition: c.id, met: f.met.value === "true", date: f.date.value || null, note: f.note.value.trim() || null }));
  }
  // ---- plan editor forms
  const flagValue = (v) => (v === true ? "yes" : v === false ? "no" : "");
  const flagOf = (v) => (v === "yes" ? true : v === "no" ? false : null);
  const numOf = (v) => (String(v).trim() === "" ? null : Number(String(v).replace(",", ".")));
  function newId(text) {
    const base = fold(text).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48).toUpperCase() || "S";
    let id = base, n = 2; const used = byId();
    while (used[id]) id = `${base}-${n++}`;
    return id;
  }
  function subjectForm(x, year) {
    const plan = D().plan, isNew = !x;
    x = x || { year: year ?? null, kind: "mandatory" };
    const maxYear = Math.max(plan.duration_years || 0, ...subjectsOf().map((o) => o.year || 0), 1) + 1;
    const tri = (name, value) => select_(name, [["yes", t("yes")], ["no", t("no")], ["", t("unknown")]], flagValue(value));
    const fields = [
      h("div", { class: "two" }, field(t("code"), h("input", { name: "code", value: x.code || (isNew ? "" : x.id), disabled: isNew ? null : true, autocomplete: "off" })),
        field(t("year"), select_("year", [["", t("noYear")], ["0", t("entryOpt")], ...Array.from({ length: maxYear }, (_, i) => [String(i + 1), String(i + 1)])], x.year != null ? String(x.year) : ""))),
      field(t("name"), h("input", { name: "name", value: x.name || "", required: true, autocomplete: "off" })),
      h("div", { class: "two" }, field(t("term"), select_("term", [["", "—"], ...Array.from({ length: plan.terms_per_year || 2 }, (_, i) => [String(i + 1), String(i + 1)])], x.term ? String(x.term) : "")),
        field(t("credits"), h("input", { name: "credits", inputmode: "decimal", value: x.credits ?? "" }))),
      h("div", { class: "two" }, field(t("kindL"), select_("kind", ["mandatory", "elective", "optional"].map((k) => [k, t("kd-" + k)]), x.kind)),
        field(t("group"), h("input", { name: "group", list: "groups", value: x.group || "", autocomplete: "off" }))),
      h("datalist", { id: "groups" }, plan.groups.map((g) => h("option", { value: g.id }, g.name))),
      h("div", { class: "three" }, field(t("finalExamL"), tri("final_exam", x.final_exam)), field(t("promotionL"), tri("promotion", x.promotion)), field(t("freeExamL"), tri("free_exam", x.free_exam))),
      field(t("notesL"), h("textarea", { name: "notes" }, x.notes || ""))];
    openForm(isNew ? t("addSubject") : t("editSubject"), isNew ? (year != null ? yearLabel(year) : null) : x.id, fields, (f) => {
      const subject = { name: f.name.value.trim(), year: f.year.value ? +f.year.value : null, term: f.term.value ? +f.term.value : null,
        credits: numOf(f.credits.value), kind: f.kind.value, group: f.group.value.trim() || null, final_exam: flagOf(f.final_exam.value),
        promotion: flagOf(f.promotion.value), free_exam: flagOf(f.free_exam.value), notes: f.notes.value.trim() };
      if (!subject.name) return null;
      if (isNew) { const code = f.code.value.trim(); subject.id = newId(code || subject.name); subject.code = code; } else subject.id = x.id;
      return { action: "subject", plan: plan.id, subject, new: isNew };
    }, { endpoint: "/api/plan", after: (res) => { if (isNew && res.subject) st.selected = res.subject.id; } });
  }
  // the same academic rule for every subject at once ("in engineering every subject can be promoted")
  function everyForm() {
    const keep = (name) => select_(name, [["", t("keep")], ["yes", t("yes")], ["no", t("no")], ["unknown", t("unknown")]], name === "promotion" ? "yes" : "");
    openForm(t("everyTitle"), `${subjectsOf().length} ${t("subjectsN")}`, [
      h("div", { class: "three" }, field(t("promotionL"), keep("promotion")), field(t("finalExamL"), keep("final_exam")), field(t("freeExamL"), keep("free_exam")))],
    (f) => {
      const op = { action: "every", plan: D().plan.id };
      for (const k of ["promotion", "final_exam", "free_exam"]) if (f[k].value) op[k] = f[k].value === "unknown" ? null : f[k].value === "yes";
      return Object.keys(op).length > 2 ? op : null;
    }, { endpoint: "/api/plan", text: t("everyText") });
  }
  function linkForm(sid, ref) {
    const subj = byId();
    openForm(t("requiresWhat", { a: subj[sid].name, b: subj[ref].name }), null, [
      field(t("forWhat"), select_("which", [["enroll", t("toEnroll")], ["final", t("toFinal")]], "enroll")),
      field(t("levelL"), select_("level", [["course", t("courseApproved")], ["passed", t("passedL")]], "course"))],
    (f) => ({ action: "link", plan: D().plan.id, subject: sid, requires: ref, which: f.which.value, level: f.level.value }),
    { endpoint: "/api/plan" });
  }
  function removeForm(x) {
    openForm(t("removeTitle"), x.name, [], () => ({ action: "remove", plan: D().plan.id, subject: x.id }),
      { endpoint: "/api/plan", text: t("removeText"), saveLabel: t("removeSubject"), danger: true, after: () => { st.selected = null; } });
  }
  function metaForm() {
    const plan = D().plan;
    openForm(t("planData"), plan.id, [
      field(t("degreeL"), h("input", { name: "degree", value: plan.degree, required: true })),
      field(t("institutionL"), h("input", { name: "institution", value: plan.institution || "" })),
      h("div", { class: "two" }, field(t("versionL"), h("input", { name: "version", value: plan.version || "" })),
        field(t("yearsL"), h("input", { name: "years", type: "number", min: "1", max: "15", value: plan.duration_years || "" })))],
    (f) => ({ action: "meta", plan: plan.id, degree: f.degree.value.trim(), institution: f.institution.value.trim(), version: f.version.value.trim(),
      duration_years: f.years.value ? +f.years.value : "" }), { endpoint: "/api/plan" });
  }
  function applyDraft() {
    const dr = D().editing, issues = dr.issues || [];
    const title = D().active_plan ? t("applyTitle") : t("confirmTitle");
    if (issues.length) {
      dialog.replaceChildren(h("div", { class: "form brk" }, h("h2", null, title), h("p", { class: "ftext" }, t("cannotApply")),
        h("div", { class: "msgs" }, issues.map((m) => h("div", { class: "msg err" }, m))),
        h("div", { class: "acciones" }, h("button", { class: "act", onclick: () => dialog.close() }, t("close")))));
      return dialog.showModal();
    }
    openForm(title, `${dr.plan.degree} · ${dr.plan.version || dr.plan.id}`, [], () => ({ action: "apply", plan: dr.plan.id }),
      { endpoint: "/api/plan", text: t("applyText"), saveLabel: D().active_plan ? t("apply") : t("confirmPlan"), after: () => { setEdit(false); st.selected = null; } });
  }
  function discardDraft() {
    openForm(t("discard"), D().plan.id, [], () => ({ action: "reset", plan: D().plan.id }),
      { endpoint: "/api/plan", text: t("discardText"), saveLabel: t("discard"), danger: true, after: () => { st.selected = null; } });
  }
  async function submitPlan(op) {
    const res = await planApi(op, true);
    if (res.ok === false) { toast(res.error || "", true); if (/changed since/.test(res.error || "")) load(true); return; }
    toast(res.warnings && res.warnings.length ? res.warnings[0] : t("saved"));
    await load(true);
  }
  async function submit(op, message) {
    const res = await api("/api/change", { op, yes: true, expected: D().revision });
    if (res.ok === false) { toast(res.error || (res.errors || []).join("; "), true); if (/changed since/.test(res.error || "")) load(true); return; }
    if (res.warnings && res.warnings.length) toast(res.warnings[0]); else toast(message);
    await load(true);
  }
  let toastTimer = 0;
  function toast(text, bad) {
    document.querySelectorAll(".toast").forEach((n) => n.remove());
    const el = h("div", { class: "toast" + (bad ? " bad" : ""), role: "status" }, text);
    document.body.append(el); clearTimeout(toastTimer); toastTimer = setTimeout(() => el.remove(), bad ? 6000 : 2600);
  }

  // ---------------------------------------------------------------- keys and lifecycle
  document.addEventListener("keydown", (e) => {
    if (dialog.open) return;
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
    if (e.key === "/" && !typing) { e.preventDefault(); if (!st.side) toggleSide(true); els.search && els.search.focus(); }
    else if (e.key === "Escape" && !typing) select(null);
    else if (!typing && st.view === "graph" && (e.key === "+" || e.key === "=")) zoomBy(1.2);
    else if (!typing && st.view === "graph" && e.key === "-") zoomBy(1 / 1.2);
    else if (!typing && st.view === "graph" && e.key === "f") fit();
  });
  window.addEventListener("focus", () => { if (st.data && !dialog.open) load(true); });
  let resizeTimer = 0;
  window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (st.view === "graph" && els.view) applyTransform(); }, 120); });
  // the host reloads the page's data when the plan or the history change on disk (an agent recorded something)
  if (HOST) HOST.reload = () => { if (st.data && !dialog.open) load(true); };
  load();
})();
