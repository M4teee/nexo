/* Nexo Projects · the project workspace page.
   A page served by `nexo work open`, or hosted inside Obsidian by the Nexo plugin (window.NEXO_HOST). It shows how each
   project is going and asks the user only for what is theirs to decide: approve, move, tick, accept, close. Everything
   else (creating projects and tasks, writing prompts, running workflows) is done by the user's agent with `nexo work`,
   so it has no place here. The rules live in `work.py`: this file sends one change at a time to `/api/change` with the
   revision it read, and shows the answer. Plain JS, strict CSP, no innerHTML. */
"use strict";

(() => {
  // ---------------------------------------------------------------- i18n
  const STR = {
    en: {
      projects: "PROJECTS", tasks: "TASKS", docs: "DOCUMENTS", panel: "Panel", search: "Search", theme: "Light or dark",
      reload: "Refresh", close: "Close", sections: "Tools", cancel: "Cancel", confirm: "Confirm", saved: "Saved",
      noRes: "No response from Nexo", conflict: "The project changed meanwhile: it was reloaded, try again.",
      notSetUp: "No projects yet", notSetUpText: "Ask your agent, for example: “Set up the Nexo project workspace in my vault.”",
      noProjects: "No projects yet", askProject: "Ask your agent, for example: “Set up a project for this repository” or “Here is the assignment, set up the project.”",
      noTasks: "No tasks yet", askTasks: "Ask your agent: “Plan this project.”", noDocs: "No documents yet", noMatch: "Nothing matches.",
      searchTasks: "Search tasks", searchDocs: "Search documents", all: "All",
      "g-todo": "To do", "g-doing": "In progress", "g-review": "To review", "g-closed": "Done",
      stage: "Stage", target: "Due", requirements: "Requirements met", deliveries: "Deliveries", doneOf: "{a} of {b} tasks done",
      noDelivery: "No delivery", waitsYou: "Waiting for you", moving: "Your agent is on", delivery: "Delivery", task: "Task", workflow: "Your agent's work",
      toReview1: "1 task to review", toReviewN: "{n} tasks to review", overdue: "Overdue", kickoff: "{n} things to settle before starting",
      kickoffT: "Before starting", kickoffText: "Settle these with your agent.", stageAsks: "Asks for your approval: {s}",
      approve: "Approve", reject: "Reject", copy: "Copy", copied: "Copied", moveTo: "Move to…", moveNext: "Move to {s}", accept: "Mark as done",
      reopen: "Reopen", closeDelivery: "Close delivery", criteria: "Must meet", contents: "Must include", dependsOn: "Depends on", info: "Details",
      requirement: "Requirements", files: "Files", check: "Check", checks: "Checks", "vr-passed": "Checked by Nexo", "vr-waived": "Accepted by you", "vr-failed": "The checks failed", "vr-pending": "Not checked yet",
      waits: "waits for {x}", late: "overdue", why: "Why?", whyOptional: "Note (optional)", whyBlocked: "What blocks it?",
      acceptText: "Nexo has not checked this task. If you accept it anyway, that is what gets recorded.", acceptMarks: "These points will be ticked:", acceptReason: "Why do you accept it?",
      closeText: "The delivery is closed as you accept it.", gaps: "Missing in this prompt", acceptGaps: "Approve it with those gaps",
      doneBy: "Done in", links: "Related", replaced: "Replaced by", stages: "Stages", missing: "Missing for this stage", agentDoes: "Your agent moves the stages forward.",
      "f-req": "Requirements", "f-decision": "Decisions", "f-knowledge": "Notes", "f-risk": "Risks", "f-prompt": "Prompts",
      "ps-active": "Active", "ps-paused": "Paused", "ps-completed": "Completed", "ps-archived": "Archived",
      "sg-idea": "Idea", "sg-discovery": "Discovery", "sg-requirements": "Requirements", "sg-design": "Design", "sg-implementation": "Implementation",
      "sg-verification": "Verification", "sg-delivery": "Delivery", "sg-maintenance": "Maintenance", "sg-closed": "Closed",
      "st-backlog": "To do", "st-ready": "Ready", "st-in_progress": "In progress", "st-blocked": "Blocked", "st-in_review": "To review", "st-verification": "To check", "st-done": "Done", "st-cancelled": "Cancelled",
      "pr-urgent": "Urgent", "pr-high": "High priority", "ds-open": "Open", "ds-ready_to_close": "Ready to close", "ds-closed": "Closed",
      "as-draft": "Draft", "as-proposed": "To approve", "as-approved": "Approved", "as-superseded": "Replaced", "as-rejected": "Rejected", "as-generated": "To approve", "as-edited": "To approve", "as-executed": "Used",
      "cv-uncovered": "No task", "cv-planned": "Planned", "cv-implemented": "Implemented", "cv-accepted": "Met",
      "rs-running": "Running", "rs-waiting_approval": "To approve", "rs-waiting_input": "Waiting for you", "rs-paused": "Paused", "rs-failed": "Failed", "rs-cancelled": "Cancelled", "rs-completed": "Completed",
      "k-nfr": "non-functional requirement", "k-dod": "definition of done", "k-tech-debt": "technical debt", "k-api": "API",
    },
    es: {
      projects: "PROYECTOS", tasks: "TAREAS", docs: "DOCUMENTOS", panel: "Panel", search: "Buscar", theme: "Claro u oscuro",
      reload: "Actualizar", close: "Cerrar", sections: "Herramientas", cancel: "Cancelar", confirm: "Confirmar", saved: "Guardado",
      noRes: "Nexo no respondió", conflict: "El proyecto cambió mientras tanto: se recargó, probá de nuevo.",
      notSetUp: "Todavía no hay proyectos", notSetUpText: "Pedíselo a tu agente, por ejemplo: «Configurá los proyectos de Nexo en mi bóveda».",
      noProjects: "Todavía no hay proyectos", askProject: "Pedíselo a tu agente, por ejemplo: «Armá un proyecto para este repositorio» o «Acá está la consigna, armame el proyecto».",
      noTasks: "Todavía no hay tareas", askTasks: "Pedíselo a tu agente: «Planificá este proyecto».", noDocs: "Todavía no hay documentos", noMatch: "Nada coincide.",
      searchTasks: "Buscar tareas", searchDocs: "Buscar documentos", all: "Todas",
      "g-todo": "Por hacer", "g-doing": "En curso", "g-review": "Por revisar", "g-closed": "Hechas",
      stage: "Etapa", target: "Fecha", requirements: "Requisitos cumplidos", deliveries: "Entregas", doneOf: "{a} de {b} tareas hechas",
      noDelivery: "Sin entrega", waitsYou: "Te espera a vos", moving: "Tu agente está en", delivery: "Entrega", task: "Tarea", workflow: "Trabajo de tu agente",
      toReview1: "1 tarea por revisar", toReviewN: "{n} tareas por revisar", overdue: "Vencida", kickoff: "{n} cosas por definir antes de empezar",
      kickoffT: "Antes de empezar", kickoffText: "Definilas con tu agente.", stageAsks: "Pide tu aprobación: {s}",
      approve: "Aprobar", reject: "Rechazar", copy: "Copiar", copied: "Copiado", moveTo: "Mover a…", moveNext: "Pasar a {s}", accept: "Dar por hecha",
      reopen: "Reabrir", closeDelivery: "Cerrar entrega", criteria: "Tiene que cumplir", contents: "Tiene que incluir", dependsOn: "Depende de", info: "Detalles",
      requirement: "Requisitos", files: "Archivos", check: "Control", checks: "Controles", "vr-passed": "Comprobada por Nexo", "vr-waived": "Aceptada por vos", "vr-failed": "Los controles fallaron", "vr-pending": "Sin comprobar todavía",
      waits: "espera a {x}", late: "vencida", why: "¿Por qué?", whyOptional: "Nota (opcional)", whyBlocked: "¿Qué la bloquea?",
      acceptText: "Nexo no comprobó esta tarea. Si la aceptás igual, eso es lo que queda registrado.", acceptMarks: "Se van a tildar estos puntos:", acceptReason: "¿Por qué la aceptás?",
      closeText: "La entrega se cierra porque vos la aceptás.", gaps: "Le falta a este prompt", acceptGaps: "Aprobarlo con esos faltantes",
      doneBy: "Se hace en", links: "Relacionados", replaced: "Reemplazado por", stages: "Etapas", missing: "Falta para esta etapa", agentDoes: "Tu agente va pasando las etapas.",
      "f-req": "Requisitos", "f-decision": "Decisiones", "f-knowledge": "Notas", "f-risk": "Riesgos", "f-prompt": "Prompts",
      "ps-active": "Activo", "ps-paused": "En pausa", "ps-completed": "Completado", "ps-archived": "Archivado",
      "sg-idea": "Idea", "sg-discovery": "Exploración", "sg-requirements": "Requisitos", "sg-design": "Diseño", "sg-implementation": "Implementación",
      "sg-verification": "Verificación", "sg-delivery": "Entrega", "sg-maintenance": "Mantenimiento", "sg-closed": "Cerrado",
      "st-backlog": "Por hacer", "st-ready": "Lista", "st-in_progress": "En curso", "st-blocked": "Bloqueada", "st-in_review": "Por revisar", "st-verification": "Por comprobar", "st-done": "Hecha", "st-cancelled": "Cancelada",
      "pr-urgent": "Urgente", "pr-high": "Prioridad alta", "ds-open": "Abierta", "ds-ready_to_close": "Lista para cerrar", "ds-closed": "Cerrada",
      "as-draft": "Borrador", "as-proposed": "Por aprobar", "as-approved": "Aprobado", "as-superseded": "Reemplazado", "as-rejected": "Rechazado", "as-generated": "Por aprobar", "as-edited": "Por aprobar", "as-executed": "Usado",
      "cv-uncovered": "Sin tarea", "cv-planned": "Planificado", "cv-implemented": "Implementado", "cv-accepted": "Cumplido",
      "rs-running": "En curso", "rs-waiting_approval": "Por aprobar", "rs-waiting_input": "Te espera a vos", "rs-paused": "En pausa", "rs-failed": "Falló", "rs-cancelled": "Cancelado", "rs-completed": "Completado",
      "k-problem": "problema", "k-vision": "visión", "k-story": "historia de usuario", "k-requirement": "requisito", "k-nfr": "requisito no funcional", "k-use-case": "caso de uso",
      "k-constraint": "restricción", "k-assumption": "supuesto", "k-acceptance": "aceptación", "k-architecture": "arquitectura", "k-api": "API", "k-data-model": "modelo de datos", "k-security": "seguridad",
      "k-threat-model": "modelo de amenazas", "k-brief": "resumen del proyecto", "k-test-strategy": "cómo se prueba", "k-plan": "plan", "k-dod": "definición de terminado", "k-decision": "decisión",
      "k-overview": "panorama", "k-conventions": "convenciones", "k-environment": "entorno", "k-current-state": "estado actual", "k-limitation": "limitación", "k-open-question": "pregunta abierta",
      "k-tech-debt": "deuda técnica", "k-integration": "integración", "k-research": "investigación", "k-review": "revisión", "k-note": "nota", "k-changelog": "cambios", "k-risk": "riesgo",
      "ko-assignment": "Identificar la consigna", "ko-course-rules": "Anotar las reglas de la materia", "ko-brief": "Aprobar el resumen del proyecto", "ko-requirements": "Pasar cada ítem de la consigna a requisito",
      "ko-deliveries": "Definir qué lleva cada entrega", "ko-dod": "Aprobar la definición de terminado", "ko-test-strategy": "Aprobar cómo se prueba", "ko-repository": "Tener el código en su repositorio Git",
      "ko-questions": "Responder las preguntas que frenan", "ko-worker-commits": "Decidir si los workers hacen commits en su rama",
    },
  };

  const HOST = window.NEXO_HOST || null;
  const LANG = ((HOST && HOST.lang) || navigator.language || "en").toLowerCase().startsWith("es") ? "es" : "en";
  const t = (key, vars) => {
    let str = (STR[LANG] && STR[LANG][key]) ?? STR.en[key] ?? key;
    for (const [k, v] of Object.entries(vars || {})) str = str.split("{" + k + "}").join(String(v));
    return str;
  };
  document.documentElement.lang = LANG;

  // ---------------------------------------------------------------- storage (safe inside srcdoc iframe)
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* sandboxed */ } },
  };
  const session = {
    get(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { sessionStorage.setItem(k, v); } catch (e) { /* sandboxed */ } },
  };

  const token = (() => {
    const m = /token=([^&]+)/.exec(location.hash);
    if (m) {
      session.set("nexo-work-token", m[1]);
      history.replaceState(null, "", location.pathname);
      return m[1];
    }
    return session.get("nexo-work-token") || "";
  })();

  const initTheme = (HOST && HOST.theme) || session.get("nexo-work-theme") || store.get("nexo-work-theme")
    || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
  document.documentElement.dataset.theme = initTheme;

  function setTheme(next) {
    document.documentElement.dataset.theme = next;
    session.set("nexo-work-theme", next);
    if (!HOST) store.set("nexo-work-theme", next);
  }
  function toggleTheme() {
    setTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light");
  }

  // ---------------------------------------------------------------- DOM & SVG helpers (no innerHTML ever)
  const NS = ["http:", "", "www.w3.org", "2000", "svg"].join("/");
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "checked") el.checked = Boolean(v);
      else if (k === "selected") el.selected = Boolean(v);
      else if (k === "disabled") el.disabled = Boolean(v);
      else if (k === "value") el.value = String(v);
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else if (v === true) el.setAttribute(k, "");
      else el.setAttribute(k, String(v));
    }
    for (const kid of cleanKids(kids)) el.append(kid instanceof Node ? kid : String(kid));
    return el;
  }
  function cleanKids(kids) {
    return kids.flat(Infinity).filter((kid) => kid != null && kid !== false);
  }
  function add(el, ...kids) {
    for (const kid of cleanKids(kids)) el.append(kid instanceof Node ? kid : String(kid));
    return el;
  }
  function put(el, ...kids) {
    el.replaceChildren();
    return add(el, ...kids);
  }
  function s(tag, attrs) {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null) el.setAttribute(k, String(v));
    return el;
  }

  const ICONS = {
    x: "M6 6l12 12M18 6L6 18",
    minus: "M5 12h14",
    panel: "M4 20h16M7 16v-4M12 16V6M17 16V9",
    reload: "M20.5 12a8.5 8.5 0 1 1-2.6-6.1M20.5 3.4v5.2h-5.2",
    search: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M20 20l-4-4",
    theme: "M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4M12 7.5a4.5 4.5 0 1 0 0 9a4.5 4.5 0 1 0 0-9",
  };
  function icon(name) {
    const svg = s("svg", { viewBox: "0 0 24 24", class: "i", "aria-hidden": "true" });
    svg.append(s("path", { d: ICONS[name] }));
    return svg;
  }

  // the rail icons of Nexo City and the degree plan (20 × 20)
  const RAIL_PATHS = {
    panel: "M3.5 16.5h13M6 13.5V10M10 13.5V5.5M14 13.5V8",
    search: "M9 3.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11M13 13l4 4",
    theme: "M10 2.5v1.5M10 16v1.5M2.5 10H4M16 10h1.5M4.7 4.7l1 1M14.3 14.3l1 1M4.7 15.3l1-1M14.3 5.7l1-1M10 6.5a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7",
  };
  function railIcon(name) {
    const svg = s("svg", { viewBox: "0 0 20 20", "aria-hidden": "true" });
    svg.append(s("path", { d: RAIL_PATHS[name] }));
    return svg;
  }

  const MARK = [[10, 1, 4, 12, 3], [5, 6, 4, 7, 8], [15, 6, 4, 17, 8], [0, 11, 4, 2, 13], [10, 11, 4, 12, 13],
    [20, 11, 4, 22, 13], [5, 16, 4, 7, 18], [15, 16, 4, 17, 18], [10, 21, 3, 11.5, 22.5]];
  function mark() {
    const svg = s("svg", { viewBox: "0 0 24 24", class: "mark", "aria-hidden": "true" });
    for (const [x, y, w, cx, cy] of MARK) svg.append(s("rect", { x, y, width: w, height: w, transform: `rotate(45 ${cx} ${cy})` }));
    return svg;
  }

  const fold = (x) => String(x || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const numId = (id) => { const m = /-(\d+)$/.exec(String(id || "")); return m ? Number(m[1]) : 0; };

  // ---------------------------------------------------------------- API client
  async function api(path, body) {
    if (HOST) return HOST.api(path, body || null);
    const headers = { "X-Nexo-Token": token };
    const opts = { headers };
    if (body) {
      opts.method = "POST";
      opts.body = JSON.stringify(body);
      opts.headers = Object.assign({ "Content-Type": "application/json" }, headers);
    }
    const res = await fetch(path, opts);
    return res.json();
  }
  async function call(path, body) {
    try {
      return (await api(path, body)) || { ok: false, error: "Empty response" };
    } catch (err) {
      return { ok: false, error: String((err && err.message) || err) };
    }
  }

  // ---------------------------------------------------------------- state
  const VIEWS = ["projects", "tasks", "docs"];
  const GROUPS = { todo: ["backlog", "ready"], doing: ["blocked", "in_progress"], review: ["in_review", "verification"], closed: ["done", "cancelled"] };
  const ORDER = ["blocked", "in_progress", "in_review", "verification", "ready", "backlog", "done", "cancelled"];
  const NEXT = { backlog: "in_progress", ready: "in_progress", in_progress: "in_review", blocked: "in_progress", in_review: "done", verification: "done" };
  const FAMILIES = ["req", "decision", "knowledge", "risk", "prompt"];
  // a tone is a dot: ok settled, amber waits for the user, bad wrong, on moving now, none nothing to say
  const TASK_TONE = { done: "ok", in_progress: "on", blocked: "bad", in_review: "amber", verification: "amber" };
  const DOC_TONE = { approved: "ok", executed: "ok", proposed: "amber", generated: "amber", edited: "amber", rejected: "bad" };
  const COVER_TONE = { accepted: "ok", implemented: "on", planned: "", uncovered: "amber" };
  const RUN_TONE = { completed: "ok", running: "on", waiting_approval: "amber", waiting_input: "amber", failed: "bad" };
  const STAGE_TONE = { passed: "ok", active: "on", waiting_approval: "amber", failed: "bad" };
  const PROJECT_TONE = { completed: "ok", active: "on" };

  const kept = session.get("nexo-work-view");
  const st = {
    state: null, proj: null, pid: session.get("nexo-work-pid") || null,
    view: VIEWS.includes(kept) ? kept : "tasks",
    side: null,       // the left panel: open or closed by the user; until then, open when it fits
    group: "", family: "", query: "",
    pin: null,        // { type: "task" | "delivery" | "run" | "kickoff", id, data }
    doc: null,        // the open document: { id, data }
    open: {},         // folded parts that are open
  };
  const app = document.getElementById("app");
  const dialog = document.getElementById("dialog");
  const els = {};
  let seq = 0;

  const list = (key) => (st.proj && st.proj[key]) || [];
  const taskById = (id) => list("tasks").find((x) => x.id === id) || null;
  const liveTasks = () => list("tasks").filter((x) => !x.archived);
  const groupOf = (task) => Object.keys(GROUPS).find((g) => GROUPS[g].includes(task.status));
  const today = () => { const d = new Date(); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, "0")).join("-"); };
  const isLate = (task) => Boolean(task.due) && task.due < today() && groupOf(task) !== "closed";
  const fmtDay = (iso) => {
    if (!/^\d{4}-\d{2}-\d{2}/.test(String(iso || ""))) return null;
    const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
    return new Date(y, m - 1, d).toLocaleDateString(LANG, { day: "numeric", month: "short", year: "numeric" }).replace(/\./g, "");
  };
  const translated = (prefix, id, fallback) => (STR[LANG][prefix + id] ? t(prefix + id) : fallback);

  // ---------------------------------------------------------------- small pieces
  const dot = (tone) => h("span", { class: "dot" + (tone ? " " + tone : ""), "aria-hidden": "true" });
  const chip = (tone, label) => h("span", { class: "chip" }, dot(tone), label);
  const act = (label, onclick, primary) => h("button", { class: "act" + (primary ? " primary" : ""), type: "button", onclick }, label);
  const kv = (k, v) => (v == null || v === "" ? null : h("div", null, h("span", { class: "k" }, k), h("span", { class: "v" }, v)));
  const h3 = (label, extra) => h("div", { class: "h3" }, label, extra != null ? h("span", null, extra) : null);
  const empty = (title, text) => h("div", { class: "empty" }, h("b", null, title), text);
  const link = (label, title, onclick, tone) => h("button", { class: "tlink", type: "button", title, onclick }, tone != null ? dot(tone) : null, label);
  const fold1 = (key, label, ...kids) => h("details", { open: Boolean(st.open[key]), ontoggle: (ev) => { st.open[key] = ev.target.open; } }, h("summary", { class: "h3" }, label), kids);
  function ticks(done, total, max) {
    if (!total) return null;
    const n = Math.min(total, max || 12), on = Math.floor((done / total) * n);
    return h("span", { class: "ticks", "aria-hidden": "true" }, Array.from({ length: n }, (_, k) => h("i", { class: k < on ? null : "off" })));
  }
  function bars(done, total) {
    const n = 22, on = total ? Math.floor((done / total) * n) : 0;
    return h("div", { class: "bars" }, h("span", { class: "t", "aria-hidden": "true" }, Array.from({ length: n }, (_, k) => h("i", { class: k < on ? null : "off" }))),
      h("b", null, `${total ? Math.floor((done / total) * 100) : 0}%`));
  }
  // the little Markdown the documents use: headings, bullets, bold and code
  function inline(text) {
    return String(text).split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).map((x) => (/^\*\*.+\*\*$/.test(x) ? h("strong", null, x.slice(2, -2))
      : /^`.+`$/.test(x) ? h("code", null, x.slice(1, -1)) : x));
  }
  function prose(text) {
    const out = h("div", { class: "prose" });
    let para = [], ul = null, code = null;
    const flush = () => { if (para.length) out.append(h("p", null, inline(para.join("\n")))); para = []; ul = null; };
    for (const line of String(text || "—").split(/\r?\n/)) {
      if (/^\s*```/.test(line)) { if (code) { out.append(h("pre", null, code.join("\n"))); code = null; } else { flush(); code = []; } continue; }
      if (code) { code.push(line); continue; }
      const head = /^#{1,6}\s+(.+)$/.exec(line), item = /^\s*(?:[-*]|\d+[.)])\s+(.+)$/.exec(line);
      if (head) { flush(); out.append(h("h4", null, inline(head[1]))); }
      else if (item) { if (!ul) { flush(); ul = h("ul", null); out.append(ul); } ul.append(h("li", null, inline(item[1]))); }
      else if (!line.trim()) flush();
      else if (ul && /^\s/.test(line)) add(ul.lastChild, " ", inline(line.trim()));
      else { ul = null; para.push(line); }
    }
    if (code) out.append(h("pre", null, code.join("\n")));
    flush();
    return out;
  }

  let toastTimer = null;
  function toast(msg, bad) {
    document.querySelectorAll(".toast").forEach((n) => n.remove());
    const el = h("div", { class: "toast brk" + (bad ? " bad" : ""), role: bad ? "alert" : "status" }, msg);
    document.body.append(el);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.remove(), bad ? 8000 : 2200);
  }

  // ---------------------------------------------------------------- reading
  async function load() {
    const my = ++seq;
    const state = await call("/api/state");
    if (my !== seq) return;
    if (state.ok === false) {
      if (st.state) { renderAll(); return void toast(state.error || t("noRes"), true); }
      const el = document.getElementById("loading");
      el.textContent = `${t("noRes")}: ${state.error || ""}`;
      return;
    }
    st.state = state;
    const ids = (state.projects || []).filter((p) => !p.error).map((p) => p.id);
    if (!ids.includes(st.pid)) st.pid = ids.length === 1 ? ids[0] : null;
    if (!st.pid) { st.proj = null; st.pin = null; st.view = "projects"; return renderAll(); }
    const proj = await call("/api/project", { op: { project: st.pid } });
    if (my !== seq) return;
    if (proj.ok === false) { st.pid = null; st.proj = null; st.view = "projects"; renderAll(); return void toast(proj.error || t("noRes"), true); }
    st.proj = proj;
    if (st.pin && st.pin.type !== "kickoff") await readPin(st.pin.type, st.pin.id);
    if (st.view === "docs") await readDoc(st.doc && st.doc.id);
    if (my === seq) renderAll();
  }
  const read = (path, op) => call(path, { op: Object.assign({ project: st.pid }, op) });

  async function readPin(type, id) {
    if (type === "delivery") {
      const m = list("milestones").find((x) => x.id === id);
      st.pin = m ? { type, id, data: m } : null;
      return;
    }
    const res = await read("/api/get", { id });
    st.pin = res.ok === false ? null : { type, id, data: res };
  }
  async function openPin(type, id) {
    if (type === "kickoff") st.pin = { type, id: "kickoff" };
    else await readPin(type, id);
    renderAll();
    const b = els.pin && els.pin.querySelector("b[tabindex]");
    if (b) b.focus();
  }
  function closePin() { st.pin = null; renderAll(); }

  async function readDoc(id) {
    const all = docs(), rows = docRows();
    const row = all.find((x) => x.id === id) || rows[0];
    if (!row) { st.doc = null; return; }
    const res = row.family === "prompt" ? await read("/api/prompt", { id: row.id, version: row.version }) : await read("/api/get", { id: row.id });
    st.doc = { id: row.id, data: res };
  }
  async function openDoc(id) {
    const row = docs().find((x) => x.id === id);
    if (row && st.family && row.family !== st.family) st.family = "";
    if (st.view !== "docs") { st.view = "docs"; st.query = ""; st.pin = null; session.set("nexo-work-view", "docs"); }
    await readDoc(id);
    renderAll();
  }
  async function setView(v) {
    if (v !== "projects" && !st.pid) return;
    if (v !== st.view) { st.query = ""; st.pin = null; }
    st.view = v;
    session.set("nexo-work-view", v);
    if (v === "docs") await readDoc(st.doc && st.doc.id);
    renderAll();
  }
  async function pickProject(id) {
    if (id !== st.pid) Object.assign(st, { proj: null, doc: null, group: "", family: "" });
    Object.assign(st, { pid: id, pin: null, query: "", view: "tasks" });
    session.set("nexo-work-pid", id);
    session.set("nexo-work-view", "tasks");
    await load();
  }
  const sideOpen = () => st.view === "tasks" && (st.side == null ? innerWidth > 1120 : st.side);
  function toggleSide(on) { st.side = on === undefined ? !sideOpen() : on; renderAll(); }
  function goSearch() {
    if (st.view === "tasks") toggleSide(true);
    if (els.search && els.search.isConnected) els.search.focus();
  }

  // ---------------------------------------------------------------- changing: the server validates, this shows its answer
  async function send(ops) {
    const mine = ops.map((op) => Object.assign({}, op, { by: "user" }));
    const res = await call("/api/change", { op: mine.length === 1 ? mine[0] : mine, project: st.pid, expected: st.proj.revision, yes: true });
    if (res.ok === false) {
      const conflict = /changed since it was read/i.test(String(res.error || ""));
      if (conflict) await load();
      return conflict ? t("conflict") : (res.errors || []).join(" ") || res.error || t("noRes");
    }
    await load();
    toast(res.warnings && res.warnings.length ? res.warnings.join(" ") : t("saved"));
    return null;
  }
  async function change(...ops) {
    const error = await send(ops);
    if (error) { renderAll(); toast(error, true); }
  }
  // a decision worth a second look: what it does, a reason when one is needed, and one button
  function decide({ title, text, items, ask, required, checkbox, ok, build }) {
    const reason = ask ? h("textarea", { required: Boolean(required), rows: 2 }) : null;
    const box = checkbox ? h("input", { type: "checkbox", required: true }) : null;
    const error = h("div", { class: "msg err", role: "alert", hidden: true });
    const go = h("button", { class: "act primary", type: "submit" }, ok || t("confirm"));
    dialog.replaceChildren(h("form", {
      class: "form brk",
      onsubmit: async (ev) => {
        ev.preventDefault();
        if (go.disabled) return;
        go.disabled = true;
        const problem = await send(build(reason ? reason.value.trim() : ""));
        go.disabled = false;
        if (!problem) return dialog.close();
        error.hidden = false;
        error.textContent = problem;
      },
    }, h("h2", null, title), text ? h("p", null, text) : null,
    items && items.length ? h("ul", { class: "bul" }, items.map((x) => h("li", null, x))) : null,
    ask ? h("label", { class: "fld" }, h("span", null, ask), reason) : null,
    box ? h("label", { class: "check" }, box, checkbox) : null, error,
    h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: () => dialog.close() }, t("cancel")), go)));
    dialog.showModal();
    (reason || go).focus();
  }
  dialog.addEventListener("close", () => dialog.replaceChildren());

  function moveTask(task, to, detail) {
    const move = { action: "task.move", id: task.id, to };
    const title = `${task.title} · ${t("st-" + to)}`;
    if (to === "done") {
      const unmet = (task.acceptance || []).filter((c) => !c.met);
      const checked = ["passed", "waived"].includes((detail.verification || {}).state);
      if (checked && !unmet.length) return change(move);
      const ticksOps = unmet.map((c) => ({ action: "task.criteria", id: task.id, criterion: c.id, met: true }));
      return decide({
        title, text: [checked ? null : t("acceptText"), unmet.length ? t("acceptMarks") : null].filter(Boolean).join(" "), items: unmet.map((c) => c.text),
        ask: checked ? null : t("acceptReason"), required: true, ok: t("accept"),
        build: (reason) => [...ticksOps, ...(checked ? [] : [{ action: "task.waive", id: task.id, reason }]), move],
      });
    }
    const why = to === "blocked" ? t("whyBlocked") : ["done", "cancelled"].includes(task.status) ? t("why") : null;
    if (why || to === "cancelled") {
      return decide({ title, ask: why || t("whyOptional"), required: Boolean(why), build: (reason) => [reason ? Object.assign({ reason }, move) : move] });
    }
    return change(move);
  }
  function decideDoc(row, yes) {
    if (row.family === "prompt") {
      const gaps = (((st.doc || {}).data || {}).gaps || []).filter((g) => g.blocking);
      return decide({ title: `${t("approve")} · ${row.title}`, items: gaps.map((g) => g.text), checkbox: gaps.length ? t("acceptGaps") : null, ok: t("approve"),
        build: () => [Object.assign({ action: "prompt.approve", id: row.id, version: row.version }, gaps.length ? { accept_gaps: true } : {})] });
    }
    return decide({ title: `${t(yes ? "approve" : "reject")} · ${row.title}`, ask: yes ? null : t("why"), required: !yes, ok: t(yes ? "approve" : "reject"),
      build: (reason) => [Object.assign({ action: "artifact.status", id: row.id, to: yes ? "approved" : "rejected" }, reason ? { reason } : {})] });
  }
  function decideStage(run, stage, yes) {
    return decide({ title: `${t(yes ? "approve" : "reject")} · ${stage.name}`, text: stage.purpose, ask: yes ? null : t("why"), required: !yes, ok: t(yes ? "approve" : "reject"),
      build: (note) => [Object.assign({ action: yes ? "run.approve" : "run.reject", run: run.id, stage: stage.id }, note ? { note } : {})] });
  }

  // ---------------------------------------------------------------- frame: the same rail, top bar and filter as the degree plan
  function railButton(name, label, onclick, pressed) {
    return h("button", { class: "ic" + (pressed ? " brk" : ""), type: "button", "aria-label": label, "aria-pressed": pressed == null ? null : String(Boolean(pressed)), onclick },
      railIcon(name), h("span", { class: "tip" }, label));
  }
  function build() {
    els.rail = h("nav", { class: "rail brk", "aria-label": t("sections") });
    els.top = h("header", { class: "top brk" });
    els.bar = h("div", { class: "scale", role: "group" });
    els.side = h("aside", { class: "side", "aria-label": t("panel") });
    els.stage = h("main", { class: "stage" });
    els.pin = h("section", { class: "pin brk", "aria-live": "polite" });
    app.replaceChildren(els.stage, els.rail, els.top, els.bar, els.side, els.pin);
  }
  function renderFrame() {
    const inTasks = st.view === "tasks";
    put(els.rail, h("hr"),
      inTasks ? [railButton("panel", t("panel"), () => toggleSide(), sideOpen()), h("hr", { class: "s" })] : null,
      st.view !== "projects" ? railButton("search", t("search"), goSearch) : null,
      h("div", { class: "grow" }), h("hr"), railButton("theme", t("theme"), toggleTheme));
    const sq = (name, label, onclick, cls) => h("button", { class: "sq " + (cls || ""), type: "button", title: label, "aria-label": label, onclick }, icon(name));
    const refresh = sq("reload", t("reload"), () => { refresh.classList.add("girando"); load(); });
    const p = st.proj && st.proj.project;
    put(els.top, h("div", { class: "brand" }, mark(), "Nexo"),
      h("nav", { class: "nav" }, VIEWS.map((v) => h("button", { type: "button", disabled: v !== "projects" && !st.pid, "aria-current": st.view === v ? "page" : null, onclick: () => setView(v) }, t(v)))),
      h("div", { class: "meta" }, p && st.view !== "projects" ? h("span", { class: "loc", title: p.name }, p.name) : null,
        inTasks ? sq("panel", t("panel"), () => toggleSide(), "only-narrow") : null, sq("theme", t("theme"), toggleTheme, "only-narrow"), refresh));

    const seg = (label, n, on, onclick) => h("button", { type: "button", "aria-pressed": String(on), onclick }, label, h("span", { class: "n" }, String(n)));
    els.bar.hidden = st.view === "projects" || !(inTasks ? liveTasks() : docs()).length;
    if (inTasks) {
      const live = liveTasks();
      put(els.bar, seg(t("all"), live.length, !st.group, () => { st.group = ""; renderAll(); }),
        Object.keys(GROUPS).map((g) => seg(t("g-" + g), live.filter((x) => groupOf(x) === g).length, st.group === g, () => { st.group = g; renderAll(); })));
    } else if (st.view === "docs") {
      const all = docs();
      const pick = async (f) => { st.family = f; const rows = docRows(); if (!rows.some((x) => st.doc && x.id === st.doc.id)) await readDoc(null); renderAll(); };
      put(els.bar, seg(LANG === "es" ? "Todos" : t("all"), all.length, !st.family, () => pick("")),
        FAMILIES.map((f) => [f, all.filter((x) => x.family === f).length]).filter(([, n]) => n).map(([f, n]) => seg(t("f-" + f), n, st.family === f, () => pick(f))));
    }
  }
  function renderAll() {
    document.getElementById("loading").hidden = true;
    app.hidden = false;
    if (!st.state.set_up) {
      els.stage = null;
      app.className = "app solo";
      app.replaceChildren(h("div", { class: "welcome brk" }, h("div", { class: "brand" }, mark(), "Nexo"), h("h1", null, t("notSetUp")), h("p", null, t("notSetUpText")),
        h("div", { class: "acciones" }, act(t("reload"), load))));
      return;
    }
    if (!els.stage) build();
    const side = sideOpen();
    app.className = "app" + (side ? " side-open" : "") + (st.pin ? " pin-open" : "");
    renderFrame();
    els.side.hidden = !side;
    if (side) renderSide();
    renderStage();
    renderPin();
  }
  function renderStage() {
    const key = `${st.pid}/${st.view}/${st.group}/${st.family}`;
    const same = els.stage.dataset.key === key;
    const at = same ? [...els.stage.querySelectorAll("[data-keep]")].map((e) => [e.scrollTop, e.scrollLeft]) : [];
    const doc = els.stage.dataset.doc, now = (st.doc && st.doc.id) || "";
    const view = h("div", { class: "view v-" + st.view });
    ({ projects: projectsView, tasks: tasksView, docs: docsView })[st.view](view);
    els.stage.replaceChildren(view);
    els.stage.dataset.key = key;
    els.stage.dataset.doc = now;
    els.stage.querySelectorAll("[data-keep]").forEach((e, n) => { if (at[n] && !(e.dataset.keep === "doc" && doc !== now)) [e.scrollTop, e.scrollLeft] = at[n]; });
  }
  // typing in a search box redraws only what it filters, so the box keeps the focus
  function searchBox(label, redraw) {
    const input = h("input", { type: "search", value: st.query, placeholder: label, "aria-label": label, oninput: (ev) => { st.query = ev.target.value; redraw(); } });
    els.search = input;
    return h("div", { class: "search" }, icon("search"), input, h("kbd", null, "/"));
  }

  // ---------------------------------------------------------------- projects
  function projectsView(view) {
    const projects = st.state.projects || [];
    if (!projects.length) return view.append(empty(t("noProjects"), t("askProject")));
    view.append(h("div", { class: "scroll", "data-keep": "1" }, h("div", { class: "grid-cards" }, projects.map((p) => {
      if (p.error) return h("div", { class: "pcard brk" }, h("b", null, p.id), h("div", { class: "msg err" }, p.error));
      const counts = p.tasks || {};
      const total = Object.entries(counts).reduce((n, [k, v]) => n + (k === "cancelled" ? 0 : v), 0);
      return h("button", { class: "pcard brk" + (p.id === st.pid ? " sel" : ""), type: "button", onclick: () => pickProject(p.id) },
        h("span", { class: "hd" }, chip(PROJECT_TONE[p.status || "active"], t("ps-" + (p.status || "active"))), h("span", null, fmtDay(p.target))),
        h("b", null, p.name), bars(counts.done || 0, total));
    }))));
  }

  // ---------------------------------------------------------------- tasks: one column per delivery, one card per task
  function visibleTasks() {
    const q = fold(st.query);
    return liveTasks().filter((x) => (!st.group || groupOf(x) === st.group) && (!q || fold(`${x.id} ${x.title}`).includes(q)))
      .sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || numId(a.id) - numId(b.id));
  }
  function taskCard(x) {
    const open = groupOf(x) !== "closed";
    const waits = open && (x.waiting_for || []).length;
    return h("button", { class: `node brk s-${x.status}${waits ? " waits" : ""}${st.pin && st.pin.id === x.id ? " sel" : ""}`, type: "button", onclick: () => openPin("task", x.id) },
      h("span", { class: "hd" }, h("span", { class: "code" }, x.id), chip(TASK_TONE[x.status], t("st-" + x.status))),
      h("span", { class: "nm", title: x.title }, x.title),
      h("span", { class: "ft" }, open && ["urgent", "high"].includes(x.priority) ? h("span", null, t("pr-" + x.priority)) : null,
        waits ? h("span", null, t("waits", { x: x.waiting_for.join(", ") })) : null,
        open && x.due ? h("span", { class: isLate(x) ? "bad" : null }, isLate(x) ? `${fmtDay(x.due)} · ${t("late")}` : fmtDay(x.due)) : null));
  }
  const deliveryState = (m) => (m.status === "closed" ? "closed" : (m.progress || {}).state === "ready_to_close" ? "ready_to_close" : "open");
  function tasksView(view) {
    if (!liveTasks().length && !list("milestones").length) return view.append(empty(t("noTasks"), t("askTasks")));
    const rows = visibleTasks(), filtered = Boolean(st.group || st.query);
    const known = new Set(list("milestones").map((m) => m.id));
    const cols = list("milestones").map((m) => [m, rows.filter((x) => x.milestone === m.id)]);
    const loose = rows.filter((x) => !known.has(x.milestone));
    if (loose.length) cols.push([null, loose]);
    const shown = cols.filter(([, r]) => r.length || !filtered);
    if (!shown.length) return view.append(h("div", { class: "empty" }, t("noMatch")));
    view.append(h("div", { class: "scroll cols", "data-keep": "1" }, shown.map(([m, r]) => {
      const pr = (m && m.progress) || { done: 0, tasks: 0 };
      return h("section", { class: "col" },
        m ? h("button", { class: "colhead", type: "button", title: `${m.title} · ${t("ds-" + deliveryState(m))}`, onclick: () => openPin("delivery", m.id) },
          h("b", null, m.title), h("div", null, deliveryState(m) === "ready_to_close" ? dot("amber") : null, fmtDay(m.target), h("div", null, ticks(pr.done, pr.tasks), pr.tasks ? `${pr.done}/${pr.tasks}` : null)))
          : h("div", { class: "colhead" }, h("b", null, t("noDelivery")), h("div", null, h("div", null, String(r.length)))),
        h("div", { class: "cards" }, r.map(taskCard)));
    })));
  }

  // what waits for the user, in the order it blocks the work
  function waiting() {
    const out = [];
    const p = st.proj.project;
    for (const a of list("approvals")) {
      if (a.run) {
        const run = list("run_details").find((x) => x.id === a.run) || { stages: [] };
        out.push(["amber", t("stageAsks", { s: (run.stages.find((x) => x.id === a.stage) || {}).name || a.stage }), () => openPin("run", a.run)]);
      } else {
        const id = a.artifact || a.prompt;
        const row = docs().find((x) => x.id === id);
        out.push(["amber", `${t("approve")}: ${row ? row.title : id}`, () => openDoc(id)]);
      }
    }
    const ko = st.proj.kickoff || { ready: true };
    if (!ko.ready && (p.status || "active") === "active") out.push(["amber", t("kickoff", { n: ko.items.filter((x) => x.state === "missing").length }), () => openPin("kickoff")]);
    for (const x of liveTasks().filter(isLate)) out.push(["bad", `${t("overdue")}: ${x.title}`, () => openPin("task", x.id)]);
    const review = liveTasks().filter((x) => groupOf(x) === "review");
    if (review.length) out.push(["amber", review.length === 1 ? t("toReview1") : t("toReviewN", { n: review.length }), () => (review.length === 1 ? openPin("task", review[0].id) : (st.group = "review", renderAll()))]);
    return out;
  }
  function renderSide() {
    const d = st.proj, p = d.project, cov = d.coverage || { total: 0, counts: {} }, prog = d.progress || { done: 0, tasks: 0 };
    const milestones = list("milestones"), waits = waiting();
    const runs = list("run_details").filter((r) => !["cancelled", "completed", "waiting_approval"].includes(r.state));
    const row = ([tone, label, onclick]) => h("button", { class: "row", type: "button", onclick }, dot(tone), h("span", null, label));
    const typing = document.activeElement && document.activeElement === els.search ? els.search.selectionStart : null;
    put(els.side,
      h("div", { class: "card brk" }, searchBox(t("searchTasks"), renderStage),
        h("button", { class: "hide", type: "button", title: t("close"), "aria-label": t("close"), onclick: () => toggleSide(false) }, icon("minus")),
        h("div", { class: "proj" }, chip(PROJECT_TONE[p.status || "active"], t("ps-" + (p.status || "active"))), h("b", null, p.name)),
        h("div", { class: "rows" }, (p.status || "active") === "active" ? kv(t("stage"), t("sg-" + p.stage)) : null, kv(t("target"), fmtDay(p.target)),
          cov.total ? kv(t("requirements"), `${cov.counts.accepted || 0} / ${cov.total}`) : null,
          milestones.length ? kv(t("deliveries"), `${milestones.filter((m) => m.status === "closed").length} / ${milestones.length}`) : null)),
      h("div", { class: "card brk prog" }, bars(prog.done, prog.tasks), h("p", null, t("doneOf", { a: prog.done, b: prog.tasks }))),
      waits.length ? h("div", { class: "card brk" }, h3(t("waitsYou")), waits.slice(0, 8).map(row)) : null,
      runs.length ? h("div", { class: "card brk" }, h3(t("moving")), runs.map((r) => h("button", { class: "row", type: "button", onclick: () => openPin("run", r.id) },
        dot(RUN_TONE[r.state]), h("span", null, r.title, h("small", null, (r.stages.find((x) => x.id === r.stage) || {}).name)), ticks(r.progress[0], r.progress[1], 10)))) : null);
    if (typing != null) { els.search.focus(); els.search.setSelectionRange(typing, typing); }
  }

  // ---------------------------------------------------------------- contextual panel
  function renderPin() {
    const pin = st.pin;
    els.pin.hidden = !pin;
    if (!pin) return els.pin.replaceChildren();
    const same = els.pin.dataset.id === pin.id, old = els.pin.querySelector(".pin-body"), at = same && old ? old.scrollTop : 0;
    const { type, state, title, body } = { task: taskPin, delivery: deliveryPin, run: runPin, kickoff: kickoffPin }[pin.type](pin.data);
    const box = h("div", { class: "pin-body" }, body);
    els.pin.replaceChildren(h("div", { class: "pin-hd" }, h("div", null, h("div", { class: "pin-tipo" }, type, state), h("b", { tabindex: "-1" }, title)),
      h("button", { class: "x", type: "button", title: `${t("close")} (Esc)`, "aria-label": t("close"), onclick: closePin }, icon("x"))), box);
    els.pin.dataset.id = pin.id;
    box.scrollTop = at;
  }
  const tick = (label, on, onchange, disabled) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: on, disabled, onchange: (ev) => { ev.target.disabled = true; onchange(ev.target.checked); } }), h("span", null, label));

  function taskPin(det) {
    const x = det.item, open = !["done", "cancelled"].includes(x.status);
    const allowed = x.archived ? [] : det.transitions || [];
    const next = allowed.includes(NEXT[x.status]) ? NEXT[x.status] : null;
    const rest = allowed.filter((s1) => s1 !== next);
    const ver = det.verification || { state: "none" };
    const evidence = list("evidence").filter((e) => (e.tasks || []).includes(x.id));
    const criteria = x.acceptance || [], waits = det.waiting_for || [];
    const verKey = { passed: "passed", waived: "waived", failed: "failed" }[ver.state] || (["in_review", "verification"].includes(x.status) ? "pending" : null);
    return {
      type: x.id, state: chip(TASK_TONE[x.status], t("st-" + x.status)), title: x.title,
      body: [
        x.description ? prose(x.description) : null,
        allowed.length ? h("div", { class: "acciones" },
          next && !(next === "in_progress" && waits.length) ? act(next === "done" ? t("accept") : t("moveNext", { s: t("st-" + next).toLowerCase() }), () => moveTask(x, next, det), true) : null,
          open && rest.length ? h("select", { class: "move", "aria-label": t("moveTo"), onchange: (ev) => { const to = ev.target.value; ev.target.value = ""; if (to) moveTask(x, to, det); } },
            h("option", { value: "" }, t("moveTo")), rest.map((to) => h("option", { value: to }, t("st-" + to)))) : null,
          !open ? act(t("reopen"), () => moveTask(x, allowed[0], det)) : null) : null,
        criteria.length ? h("section", null, h3(t("criteria"), `${criteria.filter((c) => c.met).length}/${criteria.length}`),
          criteria.map((c) => tick(c.text, Boolean(c.met), (met) => change({ action: "task.criteria", id: x.id, criterion: c.id, met }), !open))) : null,
        verKey ? h("section", null, h3(t("check")), h("p", { class: "st" }, dot({ passed: "ok", failed: "bad", pending: "amber" }[verKey]), t("vr-" + verKey)),
          ver.reason ? h("p", { class: "muted" }, ver.reason) : null) : null,
        (x.depends_on || []).length ? h("section", null, h3(t("dependsOn")), h("div", { class: "chips" }, x.depends_on.map((id) => link(id, (taskById(id) || {}).title, () => openPin("task", id), waits.includes(id) ? "" : "ok")))) : null,
        (x.requirements || []).length ? h("section", null, h3(t("requirement")), h("div", { class: "chips" }, x.requirements.map((id) => link(id, (docs().find((y) => y.id === id) || {}).title, () => openDoc(id))))) : null,
        x.due || (x.paths || []).length || evidence.length ? fold1("info", t("info"), h("div", { class: "rows" }, kv(t("target"), fmtDay(x.due)), kv(t("files"), (x.paths || []).join("\n"))),
          evidence.length ? [h3(t("checks")), evidence.map((e) => h("p", { class: "st" }, dot(e.status === "passed" ? (e.source === "captured" ? "ok" : "") : e.status === "failed" ? "bad" : ""), e.name || e.summary || e.kind))] : null) : null,
      ],
    };
  }
  function deliveryPin(m) {
    const state = deliveryState(m), closed = state === "closed", pr = m.progress || { blocking: [], done: 0, tasks: 0 };
    const part = (label, key, flag) => {
      const rows = m[key] || [];
      return rows.length ? h("section", null, h3(label, `${rows.filter((x) => x[flag]).length}/${rows.length}`), rows.map((x) => tick(x.text, Boolean(x[flag]),
        (on) => change({ action: "milestone.update", id: m.id, [key === "criteria" ? "criterion" : "deliverable"]: x.id, [flag]: on }), closed))) : null;
    };
    const left = Math.max(0, pr.tasks - pr.done);
    return {
      type: t("delivery"), state: chip({ closed: "ok", ready_to_close: "amber" }[state], t("ds-" + state)), title: m.title,
      body: [
        h("div", { class: "rows" }, kv(t("target"), fmtDay(m.target)), pr.tasks ? kv(t("g-closed"), `${pr.done} / ${pr.tasks}`) : null),
        part(t("contents"), "deliverables", "done"), part(t("criteria"), "criteria", "met"),
        closed || !left ? h("div", { class: "acciones" }, closed
          ? act(t("reopen"), () => decide({ title: `${t("reopen")} · ${m.title}`, ask: t("why"), required: true, build: (reason) => [{ action: "milestone.update", id: m.id, reopen: true, reason }] }))
          : act(t("closeDelivery"), () => decide({ title: `${t("closeDelivery")} · ${m.title}`, text: t("closeText"), ok: t("closeDelivery"), build: () => [{ action: "milestone.update", id: m.id, close: true }] }), state === "ready_to_close")) : null,
      ],
    };
  }
  function runPin(det) {
    const run = det.item, row = list("run_details").find((x) => x.id === run.id) || { stages: [] };
    const stage = det.stage, gate = det.gate || {};
    return {
      type: t("workflow"), state: chip(RUN_TONE[run.state], t("rs-" + run.state)), title: run.title,
      body: [
        run.state === "waiting_approval" && stage ? h("div", { class: "acciones" }, act(t("approve"), () => decideStage(run, stage, true), true), act(t("reject"), () => decideStage(run, stage, false))) : null,
        h("section", null, h3(t("stages"), `${row.stages.filter((x) => x.state === "passed").length}/${row.stages.filter((x) => x.state !== "skipped").length}`),
          row.stages.filter((x) => x.state !== "skipped").map((x) => h("p", { class: "st" + (stage && x.id === stage.id ? " now" : "") }, dot(STAGE_TONE[x.state]), x.name))),
        (gate.missing || []).length ? h("section", null, h3(t("missing")), h("ul", { class: "bul" }, gate.missing.map((x) => h("li", null, x)))) : null,
        run.state === "running" ? h("p", { class: "muted" }, t("agentDoes")) : null,
      ],
    };
  }
  function kickoffPin() {
    const items = ((st.proj.kickoff || {}).items || []).filter((x) => x.required || x.state === "done");
    return { type: t("kickoffT"), state: null, title: t("kickoffText"), body: h("section", null, items.map((x) => h("p", { class: "st" + (x.state === "done" ? " muted" : "") },
      dot(x.state === "done" ? "ok" : "amber"), translated("ko-", x.id, x.title)))) };
  }

  // ---------------------------------------------------------------- documents: what was agreed, and the prompts
  function docs() {
    const kinds = (st.state && st.state.artifact_kinds) || {};
    const cover = Object.fromEntries((((st.proj || {}).coverage || {}).requirements || []).map((r) => [r.id, r]));
    const arts = list("artifacts").map((a) => ({ id: a.id, family: kinds[a.kind] === "spec" ? "req" : kinds[a.kind] || "knowledge", kind: translated("k-", a.kind, a.kind.replace(/-/g, " ")),
      title: a.title, status: a.status, cover: a.status === "approved" ? cover[a.id] : null, links: a.links || [], source: (a.meta || {}).source }));
    return arts.concat(list("prompts").map((p) => { const v = p.versions[p.versions.length - 1] || {}; return { id: p.id, family: "prompt", kind: "prompt", title: p.title, status: v.state, version: v.n, links: p.task ? [p.task] : [] }; }));
  }
  const docTone = (x) => (x.cover ? COVER_TONE[x.cover.state] : DOC_TONE[x.status]);
  const docLabel = (x) => (x.cover ? t("cv-" + x.cover.state) : t("as-" + x.status));
  function docRows() {
    const q = fold(st.query), rank = { amber: 0, bad: 1 };
    return docs().filter((x) => (!st.family || x.family === st.family) && (!q || fold(`${x.id} ${x.title} ${x.kind}`).includes(q)))
      .map((x, n) => [rank[docTone(x)] ?? 2, n, x]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((x) => x[2]);
  }
  function docsView(view) {
    if (!docs().length) return view.append(empty(t("noDocs")));
    const rows = h("div", { class: "in", "data-keep": "1" });
    const fill = () => {
      const found = docRows();
      put(rows, found.length ? found.map((x) => h("button", { class: "item" + (st.doc && st.doc.id === x.id ? " sel" : ""), type: "button", "aria-current": st.doc && st.doc.id === x.id ? "true" : null, onclick: () => openDoc(x.id) },
        dot(docTone(x)), h("span", null, x.title, h("small", null, `${x.id} · ${x.kind}`)))) : h("div", { class: "empty" }, t("noMatch")));
    };
    fill();
    view.append(h("div", { class: "split" }, h("div", { class: "docs brk" }, searchBox(t("searchDocs"), fill), rows), h("article", { class: "doc", "data-keep": "doc" }, docBody())));
  }
  function docBody() {
    const x = st.doc && docs().find((y) => y.id === st.doc.id);
    if (!x) return null;
    const data = st.doc.data || {};
    if (data.ok === false) return h("div", { class: "msg err" }, data.error);
    const text = x.family === "prompt" ? data.text : (data.item || {}).body;
    const canDecide = x.family === "prompt" ? ["draft", "generated", "edited"].includes(x.status) : ["draft", "proposed"].includes(x.status) && ["req", "decision"].includes(x.family);
    const related = x.links.map((id) => (taskById(id) ? link(id, taskById(id).title, () => openPin("task", id), TASK_TONE[taskById(id).status] || "") : link(id, (docs().find((y) => y.id === id) || {}).title, () => openDoc(id))));
    const by = x.cover ? x.cover.tasks : [];
    const copy = async () => {
      try { await navigator.clipboard.writeText(text || ""); toast(t("copied")); }
      catch (e) {
        const area = h("textarea", { class: "off" }, text || "");
        document.body.append(area); area.select();
        const ok = document.execCommand("copy"); area.remove();
        toast(ok ? t("copied") : String(e.message || e), !ok);
      }
    };
    return [
      h("header", null, h("div", { class: "pin-tipo" }, x.id, chip(docTone(x), docLabel(x)), x.kind), h("h2", null, x.title), x.source ? h("p", { class: "muted" }, x.source) : null),
      canDecide || x.family === "prompt" ? h("div", { class: "acciones" }, canDecide ? act(t("approve"), () => decideDoc(x, true), true) : null,
        canDecide && x.family !== "prompt" ? act(t("reject"), () => decideDoc(x, false)) : null, x.family === "prompt" ? act(t("copy"), copy) : null) : null,
      (data.gaps || []).length ? h("div", { class: "msg" }, h("b", null, t("gaps")), h("ul", { class: "bul" }, data.gaps.map((g) => h("li", null, g.text)))) : null,
      prose(text),
      by.length ? h("section", null, h3(t("doneBy")), h("div", { class: "chips" }, by.map((id) => link(id, (taskById(id) || {}).title, () => openPin("task", id), TASK_TONE[(taskById(id) || {}).status] || "")))) : null,
      related.length ? h("section", null, h3(t("links")), h("div", { class: "chips" }, related)) : null,
      (data.item || {}).superseded_by ? h("section", null, h3(t("replaced")), h("div", { class: "chips" }, link(data.item.superseded_by, null, () => openDoc(data.item.superseded_by)))) : null,
    ];
  }

  // ---------------------------------------------------------------- keyboard and boot
  document.addEventListener("keydown", (ev) => {
    if (dialog.open || !st.state || !st.state.set_up) return;
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(ev.target.tagName) && ev.target.type !== "checkbox";
    if (ev.key === "Escape") {
      if (typing && ev.target === els.search && st.query) { st.query = ""; renderAll(); }
      else if (typing) ev.target.blur();
      else if (st.pin) closePin();
    } else if (ev.key === "/" && !typing && !ev.ctrlKey && !ev.metaKey && !ev.altKey && st.view !== "projects") { ev.preventDefault(); goSearch(); }
  });
  matchMedia("(max-width: 1120px)").addEventListener("change", () => { if (st.side == null && st.state) renderAll(); });
  if (HOST) HOST.reload = load;
  load();
})();
