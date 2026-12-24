/* Nexo Calendar · the study calendar.
   A page served by `nexo calendar open`, or hosted inside Obsidian by the Nexo plugin (window.NEXO_HOST). It shows
   what the server computes and sends every change to /api/change, /api/plan: the server runs the same validation and
   journaled writes as the command line. This file holds no scheduling rules; it only draws entries, filters them on
   the client (filters never modify data) and forwards the user's edits. No framework, no network access beyond its
   own server. */
"use strict";

(() => {
  // ---------------------------------------------------------------- i18n
  const STR = {
    en: {
      month: "Month", week: "Week", agenda: "Agenda", upcoming: "Upcoming", history: "History", today: "Today", prev: "Previous", next: "Next",
      plan: "Plan", filters: "Filters", theme: "Theme", reload: "Reload", close: "Close", detail: "Details", search: "Search", searchPh: "Search entries", add: "Add session", panel: "Panel",
      notSetUp: "No study calendar yet", notSetUpText: "Ask your agent: \"set up my study calendar\". It creates the calendar, adds your subjects, classes and exams, and plans your study time. It shows up here once it exists.",
      noSubjects: "No subjects yet", noSubjectsText: "Ask your agent to add your subjects, classes, exams and content (\"add my subjects to the study calendar\").",
      noPlan: "No plan yet", noPlanText: "Your subjects are in, but there is no study plan. Generate a preview and accept it when it looks right.", generate: "Generate preview",
      time: "Time", studyNow: "Study this now", study: "Study", noTime: "No time counted yet", noTimeText: "Start the study timer, or tell your agent how long you studied. It is counted by subject here.", noSubject: "Without a subject",
      pomodoro1: "1 pomodoro", pomodorosN: "{n} pomodoros", thisWeek: "This week", ofPlanned: "{a} of {b} planned pomodoros", allTime: "Total", streak: "In a row", dayN: "{n} day", daysN: "{n} days", lastDays: "Last {n} days", nextUp: "Next", behindN: "{n} behind",
      colWeek: "This week", colLeft: "Pomodoros left", colNextDate: "Next date", timeReplan: "What you studied is not what was planned. A new plan spreads what is left over the days before each date.",
      nothing: "Nothing in this range", nothingText: "No entries match here. Check the filters or move to another period.", moreN: "+{n} more", allDay: "All day", noRes: "Could not load",
      replan: "Replan suggested", reviewPlan: "Review plan", viewing: "Viewing version {n} (read-only)", viewingText: "Not your current plan. Nothing here can be changed.", backCurrent: "Back to current",
      subjects: "Subjects", allSubjects: "All", autoOnly: "Auto-planned only", types: "Type", statuses: "Status", highPri: "High priority only (4-5)", clear: "Clear filters", legend: "Legend",
      "g-classes": "Classes", "g-exams": "Exams", "g-finals": "Finals only", "g-study": "Study", "g-theory": "Theory", "g-practice": "Practice", "g-reviews": "Reviews / prep", "g-deadlines": "Deadlines", "g-events": "Events",
      "f-completed": "Completed", "f-pending": "Pending", "f-missed": "Missed", "f-partial": "Partial",
      lgFixed: "Fixed commitment", lgFlex: "Study session", lgFinal: "Final exam",
      "s-planned": "Planned", "s-in-progress": "In progress", "s-completed": "Completed", "s-partial": "Partial", "s-missed": "Missed", "s-cancelled": "Cancelled", "s-deferred": "Deferred", "s-overdue": "Overdue", "s-rescheduled": "Rescheduled", "s-past": "Past",
      "ty-class": "Class", "ty-exam": "Exam", "ty-final": "Final exam", "ty-deadline": "Deadline", "ty-personal": "Personal", "ty-milestone": "Milestone", "ty-other": "Event",
      "ty-theory": "Theory", "ty-reading": "Reading", "ty-practice": "Practice", "ty-exercises": "Exercises", "ty-assignment": "Assignment", "ty-project": "Project", "ty-custom": "Study", "ty-review": "Review", "ty-exam-prep": "Exam prep",
      subject: "Subject", unit: "Unit", type: "Type", dateL: "Date", timeL: "Time", minutes: "Minutes", planned: "Planned", deadline: "Deadline", exam: "Related exam", priority: "Priority", status: "Status", locked: "Locked", version: "Version", location: "Location", kind: "Kind", covers: "Covers", topics: "Topics", source: "Source",
      yes: "Yes", no: "No", moved: "Moved from", catchUp: "Catch-up", manual: "Added by you", optional: "Optional", why: "Why here", record: "Record", fixedNote: "A fixed commitment: it comes from your classes, exams or events and cannot be changed here.",
      understanding: "Understanding", note: "Note", remaining: "Remaining", until: "Until",
      doneL: "Done", partialL: "Partial", missedL: "Missed", cancelL: "Cancel", deferL: "Defer", moveL: "Move", lockL: "Lock", unlockL: "Unlock", explainL: "Explain", apply: "Apply", cancelBtn: "Cancel",
      recordIt: "Record", minutesDone: "Minutes studied", understandingOpt: "Understanding (1-5)", optional2: "optional", minutesStudied: "Studied (min)", minutesLeft: "Left (min)", deferTo: "Defer until", moveTo: "New date", newStart: "Start", keepLocked: "A moved session becomes locked: the planner will not move it.",
      explain: "Explanation", estimate: "Estimate", credited: "Credited", left: "Left", doneItem: "Item done", edits: "Edits", records: "Log records", noneL: "None", given: "given", saved: "Saved", conflict: "Your calendar changed elsewhere. It was reloaded; try again.",
      daysLeft0: "today", daysLeft1: "tomorrow", daysLeftN: "in {n} days", pastN: "{n} d ago",
      planPanel: "Study plan", planSubjects: "Subjects", autoPlan: "Plan automatically", prioL: "Priority", weeklyL: "Weekly minutes", weeklyPh: "default", availability: "Weekly availability", availHint: "Time windows per day, e.g. 18:00-21:00, 22:00-23:00. Empty means no study that day.", saveAvail: "Save availability", availBad: "Cannot read \"{v}\": use HH:MM-HH:MM, separated by commas.",
      generation: "Generate", rebuild: "Rebuild everything", rebuildHint: "Re-plans all future sessions, including ones the planner would keep.", reasonL: "Reason (kept with the version)", previewH: "Preview", acceptH: "Accept plan", acceptConflicts: "Accept with conflicts", acceptConfirm: "I understand required work does not fit, accept anyway",
      sessionsN: "Sessions", minutesN: "Minutes", hoursN: "Hours", kept: "Kept", movedN: "Moved", newN: "New", removedN: "Removed", because: "Because", conflictsH: "Conflicts", warningsH: "Warnings", unchanged: "The active plan is already up to date.", accepted: "Plan version {n} accepted",
      minPerSubject: "Minutes per subject", progress: "Progress", itemsDone: "{d}/{n} items", currentPlan: "Active version {n}, from {d}", noActive: "No accepted plan",
      colVersion: "Version", colCreated: "Created", colFrom: "From", colWhy: "Reason", colEffect: "Effect", colBecause: "Because", colProblems: "Problems", viewV: "View", activeL: "Active", noHistory: "No plan versions yet.",
      addTitle: "Add a study session", itemL: "Content item (optional)", titleL: "Title", noItem: "None", create: "Add", mode: "Mode", conflictsN: "{n} conflicts", warningsN: "{n} warnings",
      keysHint: "t today · m week/month · w week · d agenda · / search · esc close",
    },
    es: {
      month: "Mes", week: "Semana", agenda: "Agenda", upcoming: "Próximos", history: "Historial", today: "Hoy", prev: "Anterior", next: "Siguiente",
      plan: "Plan", filters: "Filtros", theme: "Tema", reload: "Recargar", close: "Cerrar", detail: "Detalle", search: "Buscar", searchPh: "Buscar entradas", add: "Agregar sesión", panel: "Panel",
      notSetUp: "Todavía no hay calendario de estudio", notSetUpText: "Pedile a tu agente: \"configurá mi calendario de estudio\". Crea el calendario, carga tus materias, clases y exámenes, y planifica tu tiempo de estudio. Aparece acá cuando exista.",
      noSubjects: "Todavía no hay materias", noSubjectsText: "Pedile a tu agente que cargue tus materias, clases, exámenes y contenidos (\"agregá mis materias al calendario de estudio\").",
      noPlan: "Todavía no hay plan", noPlanText: "Las materias están cargadas, pero no hay un plan de estudio. Generá una vista previa y aceptala cuando te cierre.", generate: "Generar vista previa",
      time: "Tiempo", studyNow: "Estudiar esto ahora", study: "Estudiar", noTime: "Todavía no hay tiempo contado", noTimeText: "Usá el temporizador, o contale a tu agente cuánto estudiaste. Acá se cuenta por materia.", noSubject: "Sin materia",
      pomodoro1: "1 pomodoro", pomodorosN: "{n} pomodoros", thisWeek: "Esta semana", ofPlanned: "{a} de {b} pomodoros previstos", allTime: "Total", streak: "Seguidos", dayN: "{n} día", daysN: "{n} días", lastDays: "Últimos {n} días", nextUp: "Sigue", behindN: "{n} de atraso",
      colWeek: "Esta semana", colLeft: "Pomodoros que faltan", colNextDate: "Próxima fecha", timeReplan: "Lo que estudiaste no es lo previsto. Un plan nuevo reparte lo que falta en los días que quedan antes de cada fecha.",
      nothing: "No hay nada en este período", nothingText: "Ninguna entrada coincide. Revisá los filtros o pasá a otro período.", moreN: "+{n} más", allDay: "Todo el día", noRes: "No se pudo cargar",
      replan: "Se sugiere replanificar", reviewPlan: "Revisar plan", viewing: "Viendo la versión {n} (solo lectura)", viewingText: "No es tu plan actual. Acá no se puede cambiar nada.", backCurrent: "Volver al actual",
      subjects: "Materias", allSubjects: "Todas", autoOnly: "Solo planificadas automáticamente", types: "Tipo", statuses: "Estado", highPri: "Solo prioridad alta (4-5)", clear: "Limpiar filtros", legend: "Referencias",
      "g-classes": "Clases", "g-exams": "Exámenes", "g-finals": "Solo finales", "g-study": "Estudio", "g-theory": "Teoría", "g-practice": "Práctica", "g-reviews": "Repasos / preparación", "g-deadlines": "Entregas", "g-events": "Eventos",
      "f-completed": "Completadas", "f-pending": "Pendientes", "f-missed": "Perdidas", "f-partial": "Parciales",
      lgFixed: "Compromiso fijo", lgFlex: "Sesión de estudio", lgFinal: "Examen final",
      "s-planned": "Planificada", "s-in-progress": "En curso", "s-completed": "Completada", "s-partial": "Parcial", "s-missed": "Perdida", "s-cancelled": "Cancelada", "s-deferred": "Postergada", "s-overdue": "Atrasada", "s-rescheduled": "Reprogramada", "s-past": "Pasado",
      "ty-class": "Clase", "ty-exam": "Examen", "ty-final": "Examen final", "ty-deadline": "Entrega", "ty-personal": "Personal", "ty-milestone": "Hito", "ty-other": "Evento",
      "ty-theory": "Teoría", "ty-reading": "Lectura", "ty-practice": "Práctica", "ty-exercises": "Ejercicios", "ty-assignment": "Trabajo", "ty-project": "Proyecto", "ty-custom": "Estudio", "ty-review": "Repaso", "ty-exam-prep": "Preparación de examen",
      subject: "Materia", unit: "Unidad", type: "Tipo", dateL: "Fecha", timeL: "Horario", minutes: "Minutos", planned: "Planificados", deadline: "Entrega", exam: "Examen relacionado", priority: "Prioridad", status: "Estado", locked: "Fijada", version: "Versión", location: "Lugar", kind: "Clase de examen", covers: "Incluye", topics: "Temas", source: "Fuente",
      yes: "Sí", no: "No", moved: "Movida desde", catchUp: "Recuperación", manual: "Agregada por vos", optional: "Opcional", why: "Por qué acá", record: "Registro", fixedNote: "Es un compromiso fijo: viene de tus clases, exámenes o eventos y no se cambia desde acá.",
      understanding: "Comprensión", note: "Nota", remaining: "Falta", until: "Hasta",
      doneL: "Hecha", partialL: "Parcial", missedL: "Perdida", cancelL: "Cancelar", deferL: "Postergar", moveL: "Mover", lockL: "Fijar", unlockL: "Soltar", explainL: "Explicar", apply: "Aplicar", cancelBtn: "Cancelar",
      recordIt: "Registrar", minutesDone: "Minutos estudiados", understandingOpt: "Comprensión (1-5)", optional2: "opcional", minutesStudied: "Estudiado (min)", minutesLeft: "Falta (min)", deferTo: "Postergar hasta", moveTo: "Nueva fecha", newStart: "Inicio", keepLocked: "Una sesión movida queda fijada: el planificador no la mueve.",
      explain: "Explicación", estimate: "Estimado", credited: "Acreditado", left: "Falta", doneItem: "Contenido terminado", edits: "Ediciones", records: "Registros", noneL: "Ninguno", given: "dado", saved: "Guardado", conflict: "Tu calendario cambió en otro lado. Se recargó; probá de nuevo.",
      daysLeft0: "hoy", daysLeft1: "mañana", daysLeftN: "en {n} días", pastN: "hace {n} d",
      planPanel: "Plan de estudio", planSubjects: "Materias", autoPlan: "Planificar automáticamente", prioL: "Prioridad", weeklyL: "Minutos por semana", weeklyPh: "por defecto", availability: "Disponibilidad semanal", availHint: "Franjas por día, p. ej. 18:00-21:00, 22:00-23:00. Vacío significa que ese día no se estudia.", saveAvail: "Guardar disponibilidad", availBad: "No se entiende \"{v}\": usá HH:MM-HH:MM separadas por comas.",
      generation: "Generar", rebuild: "Rehacer todo", rebuildHint: "Vuelve a planificar todas las sesiones futuras, incluso las que el planificador mantendría.", reasonL: "Motivo (queda con la versión)", previewH: "Vista previa", acceptH: "Aceptar plan", acceptConflicts: "Aceptar con conflictos", acceptConfirm: "Entiendo que parte del trabajo obligatorio no entra, aceptar igual",
      sessionsN: "Sesiones", minutesN: "Minutos", hoursN: "Horas", kept: "Iguales", movedN: "Movidas", newN: "Nuevas", removedN: "Quitadas", because: "Porque", conflictsH: "Conflictos", warningsH: "Avisos", unchanged: "El plan activo ya está al día.", accepted: "Versión {n} del plan aceptada",
      minPerSubject: "Minutos por materia", progress: "Avance", itemsDone: "{d}/{n} contenidos", currentPlan: "Versión activa {n}, desde {d}", noActive: "Sin plan aceptado",
      colVersion: "Versión", colCreated: "Creada", colFrom: "Desde", colWhy: "Motivo", colEffect: "Efecto", colBecause: "Porque", colProblems: "Problemas", viewV: "Ver", activeL: "Activa", noHistory: "Todavía no hay versiones del plan.",
      addTitle: "Agregar una sesión de estudio", itemL: "Contenido (opcional)", titleL: "Título", noItem: "Ninguno", create: "Agregar", mode: "Modo", conflictsN: "{n} conflictos", warningsN: "{n} avisos",
      keysHint: "t hoy · m mes · w semana · d agenda · / buscar · esc cerrar",
    },
  };
  const { HOST, LANG, t, h, s, shape, mark, showDialog, fold, store, session, toggleTheme, railButton, railOf, hasPart, call } = nexoPage("calendar", STR);

  // ---------------------------------------------------------------- icons
  const ICONS = {
    plus: "M12 5v14M5 12h14", x: "M6 6l12 12M18 6L6 18", check: "M5 12l5 5L20 7", lock: "M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5z",
    half: "M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16M12 4v16", alert: "M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16M12 8v5M12 16v.5",
    pause: "M9 5v14M15 5v14", play: "M8 5l11 7-11 7z", arrow: "M5 12h14M13 6l6 6-6 6", left: "M15 5l-7 7 7 7", right: "M9 5l7 7-7 7",
  };
  const icon = (name) => shape(24, ICONS[name]);
  const RAIL = {
    filter: "M3.5 5h13l-5 6v5l-3-1.5V11z",
    plan: "M4 6h12M4 10h12M4 14h12M7 4v4M13 8v4M9 12v4",
  };
  const META = {
    reload: "M12 7a5 5 0 1 1-1.5-3.6M12 2v3h-3", menu: "M2 3.5h10M2 7h10M2 10.5h10", minus: "M2 5h6", plan: "M1.5 4h11M1.5 7h11M1.5 10h11M4 2.5v3M9 5.5v3M6 9.5v3",
  };
  const metaIcon = (name) => shape(name === "minus" ? 10 : 14, META[name]);

  const pad = (n) => String(n).padStart(2, "0");

  // ---------------------------------------------------------------- dates (local calendar days, noon to dodge DST)
  const parseDay = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d, 12); };
  const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const addDays = (iso, n) => { const d = parseDay(iso); d.setDate(d.getDate() + n); return isoDay(d); };
  const dow = (iso) => (parseDay(iso).getDay() + 6) % 7;            // Monday = 0
  const mondayOf = (iso) => addDays(iso, -dow(iso));
  const diffDays = (a, b) => Math.round((parseDay(b) - parseDay(a)) / 86400000);
  const monthStartOf = (iso) => iso.slice(0, 8) + "01";
  const addMonths = (iso, n) => { const d = parseDay(monthStartOf(iso)); d.setMonth(d.getMonth() + n); return isoDay(d); };
  const fmt = (iso, opts) => parseDay(iso).toLocaleDateString(LANG, opts);
  const dayLong = (iso) => fmt(iso, { weekday: "long", day: "numeric", month: "long" });
  const dayShort = (iso) => fmt(iso, { day: "numeric", month: "short" });
  const wdName = (i, style) => fmt(addDays("2024-01-01", i), { weekday: style || "short" });
  const toMin = (hhmm) => { const [a, b] = hhmm.split(":").map(Number); return a * 60 + b; };
  const toHHMM = (m) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
  const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

  // ---------------------------------------------------------------- state
  const VIEWS = ["month", "week", "agenda", "upcoming", "time", "history"];
  const prefs = (() => { try { return JSON.parse(store.get("nexo-calendar-prefs") || "{}") || {}; } catch (e) { return {}; } })();
  const wide = () => window.innerWidth >= 760;
  const st = {
    state: null, entries: [], revision: null, today: null, cursor: null,
    view: VIEWS.includes(prefs.view) ? prefs.view : (wide() ? "month" : "agenda"),
    lastCal: "month", version: null, side: wide() && window.innerWidth > 1000 && prefs.side !== false,
    flt: Object.assign({ subjects: [], auto: false, types: [], statuses: [], high: false }, prefs.flt || {}),
    query: "", pin: null, sel: null, act: null, explain: null, drag: null, focusPin: false,
    preview: null, previewBusy: false, full: false, reason: "", allowOk: false,
  };
  if (["month", "week", "agenda"].includes(st.view)) st.lastCal = st.view;
  function savePrefs() { store.set("nexo-calendar-prefs", JSON.stringify({ view: st.view, side: st.side, flt: st.flt })); }

  // ---------------------------------------------------------------- derived lookups
  const subjects = () => (st.state && st.state.subjects) || [];
  const subjectBy = (id) => subjects().find((x) => x.id === id) || null;
  const PALETTE = ["#4f7cff", "#e0832e", "#2fb59a", "#c05bd6", "#d8b32a", "#e0556b", "#5bb5e0", "#8fb84a"];
  function colorOf(id) {
    if (!id) return null;
    const sub = subjectBy(id);
    if (!sub) return PALETTE[0];
    if (sub.color) return sub.color;
    // the free colors in the order of the subjects: two subjects share one only when there are more than eight
    const chosen = subjects().map((x) => (x.color || "").toLowerCase());
    const free = PALETTE.filter((c) => !chosen.includes(c));
    const order = subjects().filter((x) => !x.color).indexOf(sub);
    return (free.length ? free : PALETTE)[order % (free.length || PALETTE.length)];
  }
  const FINAL_STATUS = ["completed", "partial", "missed", "cancelled", "deferred"];
  const selected = () => (st.sel ? st.entries.find((e) => e.id === st.sel) || null : null);
  const editable = (e) => !e.fixed && !st.version && !FINAL_STATUS.includes(e.status);
  const statusLabel = (x) => t("s-" + x);
  const typeLabel = (x) => t("ty-" + x);
  const subjName = (e) => e.subject_name || (subjectBy(e.subject) || {}).name || "";
  const range = (e) => (e.start ? (e.end ? `${e.start}–${e.end}` : e.start) : t("allDay"));

  // ---------------------------------------------------------------- filters (client side, never modify data)
  const GROUPS = {
    classes: ["class"], exams: ["exam", "final"], finals: ["final"], study: ["theory", "reading", "practice", "exercises", "assignment", "project", "custom", "review", "exam-prep"],
    theory: ["theory", "reading"], practice: ["practice", "exercises", "assignment", "project"], reviews: ["review", "exam-prep"], deadlines: ["deadline"], events: ["personal", "milestone", "other"],
  };
  const STATUS_GROUPS = { completed: ["completed"], pending: ["planned", "in-progress", "overdue"], missed: ["missed", "overdue"], partial: ["partial"] };
  const filtering = () => st.flt.subjects.length || st.flt.auto || st.flt.types.length || st.flt.statuses.length || st.flt.high || st.query;
  function passes(e) {
    const f = st.flt;
    if (f.subjects.length && !f.subjects.includes(e.subject)) return false;
    const sub = subjectBy(e.subject);
    if (f.auto && !(sub && sub.auto)) return false;
    if (f.high && !(sub && sub.priority >= 4)) return false;
    if (f.types.length && !f.types.some((g) => GROUPS[g].includes(e.type))) return false;
    if (f.statuses.length) {
      if (e.fixed) return false;
      if (!f.statuses.some((g) => STATUS_GROUPS[g].includes(e.status))) return false;
    }
    if (st.query) {
      const hay = fold([e.title, e.subject_name, e.unit, e.location, e.source, (e.topics || []).join(" "), typeLabel(e.type)].join(" "));
      if (!hay.includes(fold(st.query))) return false;
    }
    return true;
  }
  const visible = () => st.entries.filter(passes);
  function groupByDay(list) {
    const m = new Map();
    for (const e of list) { if (!m.has(e.date)) m.set(e.date, []); m.get(e.date).push(e); }
    return m;
  }

  // ---------------------------------------------------------------- loading
  const app = document.getElementById("app");
  const els = {};
  let seq = 0;
  function rangeFor() {
    const c = st.cursor;
    if (st.view === "month") { const a = mondayOf(monthStartOf(c)); return [a, addDays(a, 41)]; }
    if (st.view === "week") { const a = mondayOf(c); return [a, addDays(a, 6)]; }
    if (st.view === "agenda") return [c, addDays(c, 6)];
    if (st.view === "upcoming") return [st.today, addDays(st.today, 120)];
    return null;
  }
  async function fetchView() {
    const r = rangeFor();
    if (!r) return { ok: true, entries: [] };
    const op = { from: r[0], to: r[1] };
    if (st.version != null) op.version = st.version;
    return call("/api/view", { op });
  }
  async function loadAll() {
    const my = ++seq;
    const known = st.cursor && st.state && st.state.set_up;
    const [state, pre] = await Promise.all([call("/api/state"), known ? fetchView() : null]);
    if (my !== seq) return;
    if (state.ok === false) return fatal(state.error);
    st.state = state;
    st.today = state.today;
    if (!st.cursor) st.cursor = st.today;
    st.revision = state.revision;
    let v = { ok: true, entries: [] };
    if (state.set_up) v = pre || await fetchView();
    if (my !== seq) return;
    if (v.ok === false) toast(v.error || t("noRes"), "bad");
    st.entries = v.ok === false ? [] : v.entries;
    if (v.revision) st.revision = v.revision;
    if (st.sel && !selected()) { st.sel = null; if (st.pin === "entry") st.pin = null; }
    renderAll();
    if (st.view === "time" && state.set_up) loadTime();
  }
  async function loadTime() {
    const res = await call("/api/focus");
    if (res.ok === false) return void toast(res.error || t("noRes"), "bad");
    st.focus = res;
    if (st.view === "time") renderStage();
  }
  async function loadView() {
    const my = ++seq;
    const v = await fetchView();
    if (my !== seq) return;
    if (v.ok === false) { toast(v.error || t("noRes"), "bad"); return; }
    if (v.revision && st.revision && v.revision !== st.revision) return loadAll();
    st.entries = v.entries;
    if (st.sel && !selected()) { st.sel = null; if (st.pin === "entry") st.pin = null; }
    renderAll();
  }
  function fatal(msg) {
    const el = document.getElementById("loading");
    el.hidden = false;
    el.textContent = `${t("noRes")}: ${msg}`;
  }

  // ---------------------------------------------------------------- writes (the server validates everything)
  async function onError(msg) {
    if (/changed since it was read/.test(msg || "")) { await loadAll(); toast(t("conflict"), "bad"); }
    else toast(msg || t("noRes"), "bad");
  }
  async function write(op) {
    const res = await call("/api/change", { op, yes: true, expected: st.revision });
    if (res.ok === false) { await onError(res.error); return null; }
    st.preview = null; st.act = null; st.explain = null;
    await loadAll();
    toast(t("saved"), res.warnings && res.warnings.length ? "warn" : "", res.warnings);
    return res;
  }
  let toastTimer = null;
  function toast(msg, kind, list) {
    document.querySelectorAll(".toast").forEach((n) => n.remove());
    const items = (list || []).filter(Boolean);
    const el = h("div", { class: "toast brk" + (kind ? " " + kind : ""), role: kind === "bad" ? "alert" : "status" }, h("span", null, msg),
      items.length ? h("ul", null, items.map((w) => h("li", null, w))) : null);
    document.body.append(el);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.remove(), kind === "bad" || items.length ? 9000 : 2600);
  }

  // ---------------------------------------------------------------- shell
  function setView(v) {
    if (v === st.view) return;
    st.view = v; savePrefs();
    if (["month", "week", "agenda"].includes(v)) st.lastCal = v;
    if (v === "history" || v === "time") { st.pin = st.pin === "plan" ? "plan" : null; renderAll(); if (v === "time") loadTime(); return; }
    st.entries = []; renderAll();
    loadView();
  }
  const sideOn = () => st.side && st.view !== "time";   // the time studied is not filtered
  function toggleSide(force) { st.side = force ?? !st.side; savePrefs(); renderAll(); }
  function togglePlan(force) {
    const on = force ?? st.pin !== "plan";
    st.pin = on ? "plan" : null;
    renderAll();
  }
  function shiftCursor(dir) {
    if (st.view === "month") st.cursor = addMonths(st.cursor, dir);
    else if (st.view === "week" || st.view === "agenda") st.cursor = addDays(st.cursor, 7 * dir);
    else return;
    st.entries = []; renderAll(); loadView();
  }
  function goToday() {
    if (["upcoming", "time", "history"].includes(st.view)) return;
    st.cursor = st.today; st.entries = []; renderAll(); loadView();
  }
  function navLabel() {
    const c = st.cursor;
    if (st.view === "month") return fmt(c, { month: "long", year: "numeric" });
    if (st.view === "week" || st.view === "agenda") {
      const a = st.view === "week" ? mondayOf(c) : c, b = addDays(a, 6);
      return `${dayShort(a)} – ${dayShort(b)} ${b.slice(0, 4)}`;
    }
    return t(st.view);
  }

  function build() {
    app.replaceChildren();
    els.rail = h("nav", { class: "rail brk", "aria-label": t("panel") });
    els.top = h("header", { class: "top brk" });
    els.bar = h("div", { class: "scale", role: "group", "aria-label": t(st.view) });
    els.side = h("aside", { class: "side", "aria-label": t("filters") });
    els.stage = h("main", { class: "stage" });
    els.pin = h("section", { class: "pin brk", "aria-label": t("detail") });
    app.append(els.stage, els.rail, els.top, els.bar, els.side, els.pin);
  }
  function renderChrome() {
    const replan = st.state.replan && st.state.replan.suggested;
    els.rail.replaceChildren(
      ...railOf(st.view === "time" ? null : railButton(RAIL.filter, t("filters"), () => toggleSide(), st.side), railButton(RAIL.plan, t("plan"), () => togglePlan(), st.pin === "plan", replan)));
    const tabs = VIEWS.map((v) => h("button", { "aria-current": st.view === v ? "page" : null, onclick: () => setView(v) }, t(v)));
    const refresh = h("button", { class: "sq", title: t("reload"), "aria-label": t("reload"), onclick: async () => { refresh.classList.add("girando"); await loadAll(); } }, metaIcon("reload"));
    const status = st.state.plan ? `v${st.state.plan.id}` : "";
    els.top.replaceChildren(
      h("div", { class: "brand" }, mark(), "Nexo"),
      h("nav", { class: "nav", "aria-label": t("panel") }, tabs),
      h("div", { class: "meta" }, status ? h("span", { title: t("currentPlan", { n: st.state.plan.id, d: st.state.plan.from }) }, status) : null,
        refresh));
    const nav = st.view === "month" || st.view === "week" || st.view === "agenda";
    els.bar.replaceChildren(...[
      nav && h("button", { "aria-label": t("prev"), title: t("prev") + " (←)", onclick: () => shiftCursor(-1) }, icon("left")),
      h("span", { class: "lbl", "aria-live": "polite" }, navLabel()),
      nav && h("button", { "aria-label": t("next"), title: t("next") + " (→)", onclick: () => shiftCursor(1) }, icon("right")),
      nav && h("span", { class: "sep" }),
      nav && h("button", { "aria-label": t("today"), title: t("today") + " (t)", onclick: goToday }, t("today")),
      h("span", { class: "sep" }),
      h("button", { "aria-label": t("add"), title: t("add"), onclick: () => addDialog() }, icon("plus"), h("span", { class: "addl" }, t("add")))].filter(Boolean));
  }

  function renderAll() {
    document.getElementById("loading").hidden = true;
    app.hidden = false;
    if (!st.state.set_up) return welcome();
    if (!els.stage || !els.stage.isConnected) build();
    app.className = "app" + (sideOn() ? " side-open" : "") + (st.pin ? " pin-open" : "") + (st.pin === "plan" ? " pin-wide" : "");
    renderChrome();
    renderSide();
    renderPin();
    renderStage();
  }
  function welcome() {
    app.className = "app solo";
    app.replaceChildren(h("div", { class: "welcome brk" }, h("div", { class: "brand" }, mark(), "Nexo"), h("h1", null, t("notSetUp")), h("p", null, t("notSetUpText")),
      h("div", { class: "acciones" }, h("button", { class: "act", onclick: loadAll }, metaIcon("reload"), t("reload")))));
    els.stage = null;
  }

  // ---------------------------------------------------------------- side: filters
  function toggleIn(list, v) { const i = list.indexOf(v); if (i >= 0) list.splice(i, 1); else list.push(v); }
  function fchip(label, pressed, onclick, color) {
    const b = h("button", { class: "fchip", "aria-pressed": String(!!pressed), onclick }, color ? h("span", { class: "sw" }) : null, label);
    if (color) b.style.setProperty("--sc", color);
    return b;
  }
  function refilter() { savePrefs(); renderSide(); renderStage(); }
  function renderSide() {
    const side = els.side;
    side.hidden = !sideOn();
    if (!sideOn()) return;
    const f = st.flt;
    const input = h("input", { type: "search", placeholder: t("searchPh"), value: st.query, "aria-label": t("search"),
      oninput: (e) => { st.query = e.target.value; renderStage(); },
      onkeydown: (e) => { if (e.key === "Escape") { e.target.value = ""; st.query = ""; renderStage(); e.target.blur(); e.stopPropagation(); } } });
    els.search = input;
    const subs = subjects().filter((x) => !x.archived);
    const card = h("div", { class: "card brk" },
      h("button", { class: "hide", title: t("close"), "aria-label": t("close"), onclick: () => toggleSide(false) }, metaIcon("minus")),
      h("div", { class: "search" }, searchIcon(), input, h("kbd", null, "/")),
      h("div", { class: "h3" }, t("subjects")),
      h("div", { class: "chips" }, fchip(t("allSubjects"), !f.subjects.length, () => { f.subjects = []; refilter(); }),
        subs.map((x) => fchip(x.name, f.subjects.includes(x.id), () => { toggleIn(f.subjects, x.id); refilter(); }, colorOf(x.id)))),
      h("div", { class: "h3" }, t("types")),
      h("div", { class: "chips" }, Object.keys(GROUPS).map((g) => fchip(t("g-" + g), f.types.includes(g), () => { toggleIn(f.types, g); refilter(); }))),
      h("div", { class: "h3" }, t("statuses")),
      h("div", { class: "chips" }, Object.keys(STATUS_GROUPS).map((g) => fchip(t("f-" + g), f.statuses.includes(g), () => { toggleIn(f.statuses, g); refilter(); }))),
      h("div", { class: "h3" }, t("filters")),
      h("div", { class: "chips" },
        fchip(t("autoOnly"), f.auto, () => { f.auto = !f.auto; refilter(); }),
        fchip(t("highPri"), f.high, () => { f.high = !f.high; refilter(); })),
      filtering() ? h("div", { class: "acciones" }, h("button", { class: "act", onclick: () => { st.flt = { subjects: [], auto: false, types: [], statuses: [], high: false }; st.query = ""; refilter(); } }, t("clear"))) : null);
    const lg = h("div", { class: "card brk" }, h("div", { class: "h3" }, t("legend")),
      h("div", { class: "legend" },
        h("div", null, legendChip("class"), t("lgFixed")), h("div", null, legendChip("flex"), t("lgFlex")), h("div", null, legendChip("final"), t("lgFinal"))));
    side.replaceChildren(card, lg);
  }
  function searchIcon() {
    const svg = s("svg", { viewBox: "0 0 24 24", class: "i", "aria-hidden": "true" });
    svg.append(s("path", { d: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M20 20l-4-4" }));
    return svg;
  }
  function legendChip(kind) {
    const el = h("span", { class: "ev " + (kind === "flex" ? "flex" : "fixed t-" + kind) });
    el.style.setProperty("--sc", PALETTE[0]);
    return el;
  }

  // ---------------------------------------------------------------- entries
  function markers(e) {
    const out = [];
    const stIcon = { completed: "check", partial: "half", missed: "x", overdue: "alert", cancelled: "x", deferred: "pause", "in-progress": "play" }[e.status];
    if (stIcon) out.push(h("span", { class: "st", title: statusLabel(e.status) }, icon(stIcon)));
    if (e.locked) out.push(h("span", { class: "lk", title: t("locked") }, icon("lock")));
    if (e.moved_from || e.rescheduled || e.catch_up || e.status === "rescheduled") out.push(h("span", { class: "mv", title: e.moved_from ? `${t("moved")} ${e.moved_from}` : (e.catch_up ? t("catchUp") : statusLabel("rescheduled")) }, icon("arrow")));
    return h("span", { class: "mk" }, out);
  }
  function entryLabel(e) {
    return [range(e), subjName(e), e.title, e.fixed ? typeLabel(e.type) : "", e.status ? statusLabel(e.status) : ""].filter(Boolean).join(", ");
  }
  const dispTitle = (e) => (e.fixed && e.subject_name && ["class", "exam", "final"].includes(e.type) ? `${e.subject_name} · ${e.title}` : e.title);
  const cellTitle = (e) => (["class", "exam", "final"].includes(e.type) ? dispTitle(e) : e.title);
  function chip(e, mode) {
    const cls = ["ev", e.fixed ? "fixed" : "flex", "t-" + e.type, e.status ? "s-" + e.status : "", e.optional ? "optional" : "", st.sel === e.id ? "sel" : ""].filter(Boolean).join(" ");
    const dragOk = editable(e);
    const attrs = { class: cls, type: "button", "aria-label": entryLabel(e), title: `${range(e)} · ${dispTitle(e)}${e.status && !e.fixed ? " · " + statusLabel(e.status) : ""}`,
      onclick: (ev) => { ev.stopPropagation(); select(e.id); } };
    if (dragOk && mode !== "row") attrs.draggable = "true";
    const el = h("button", attrs);
    const c = colorOf(e.subject);
    if (c) el.style.setProperty("--sc", c);
    if (dragOk && mode !== "row") {
      el.addEventListener("dragstart", (ev) => {
        const r = el.getBoundingClientRect();
        st.drag = { id: e.id, offset: mode === "grid" ? Math.max(0, (ev.clientY - r.top) / HOUR * 60) : 0, minutes: e.minutes || 60 };
        ev.dataTransfer.setData("text/plain", e.id);
        ev.dataTransfer.effectAllowed = "move";
        setTimeout(() => el.classList.add("dragging"), 0);
      });
      el.addEventListener("dragend", () => { st.drag = null; el.classList.remove("dragging"); document.querySelectorAll(".over").forEach((n) => n.classList.remove("over")); document.querySelectorAll(".ghostdrop").forEach((n) => n.remove()); });
    }
    if (mode === "grid") {
      el.append(h("span", { class: "r1" }, h("span", { class: "tt" }, e.title), markers(e)),
        h("span", { class: "sub" }, [e.start, subjName(e), e.minutes ? `${e.minutes} min` : ""].filter(Boolean).join(" · ")));
    } else if (mode === "row") {
      const parts = [e.fixed ? typeLabel(e.type) : (e.unit || typeLabel(e.type)), subjName(e), e.minutes ? `${e.minutes} min` : "", e.location || ""];
      const seen = new Set([dispTitle(e), e.title]);
      const sb = parts.filter((x) => x && !seen.has(x) && !(dispTitle(e).includes(x) && x === subjName(e)));
      el.append(h("span", { class: "tt" }, dispTitle(e)), h("span", { class: "sb" }, sb.join(" · ")),
        ...(e.status && !e.fixed ? [h("span", { class: "sb" }, statusLabel(e.status))] : []), markers(e));
    } else {
      el.append(...(e.start && e.type !== "deadline" ? [h("span", { class: "tm" }, e.start)] : []), h("span", { class: "tt" }, cellTitle(e)), markers(e));
    }
    return el;
  }
  const isAllDay = (e) => !e.start || e.type === "deadline" || e.type === "milestone";

  // ---------------------------------------------------------------- stage
  function banners() {
    const out = [];
    const sd = st.state;
    if (st.version != null) {
      out.push(h("div", { class: "notice brk" }, h("b", null, t("viewing", { n: st.version })), h("span", { class: "tx" }, t("viewingText")),
        h("div", { class: "acciones" }, h("button", { class: "act primary", onclick: () => { st.version = null; st.entries = []; renderAll(); loadView(); } }, t("backCurrent")))));
      return out;
    }
    if (!sd.subjects.length) out.push(notice(t("noSubjects"), t("noSubjectsText")));
    else if (!sd.plan) out.push(notice(t("noPlan"), t("noPlanText"), h("button", { class: "act primary", onclick: () => { togglePlan(true); runPreview(); } }, t("generate"))));
    else if (sd.replan && sd.replan.suggested) {
      out.push(notice(t("replan"), (sd.replan.reasons || []).join(" · "), h("button", { class: "act primary", onclick: () => { togglePlan(true); runPreview(); } }, t("reviewPlan"))));
    }
    return out;
  }
  function notice(title, text, action) {
    return h("div", { class: "notice brk" }, h("b", null, title), h("span", { class: "tx" }, text), action ? h("div", { class: "acciones" }, action) : null);
  }
  function renderStage() {
    if (!els.stage) return;
    const stage = els.stage;
    const view = h("div", { class: "view" });
    view.append(...banners());
    if (st.view === "month") monthView(view);
    else if (st.view === "week") weekView(view);
    else if (st.view === "agenda") agendaView(view);
    else if (st.view === "upcoming") upcomingView(view);
    else if (st.view === "time") timeView(view);
    else historyView(view);
    stage.replaceChildren(view);
    if (st.view === "month") fitMonth();
    if (st.view === "week") scrollWeek();
    if (st.focusPin) { st.focusPin = false; const b = els.pin.querySelector("[data-focus]"); if (b) b.focus(); }
  }
  function emptyState(view) {
    view.append(h("div", { class: "empty" }, h("b", null, t("nothing")), t("nothingText")));
  }

  // ---- month
  const CHIP_H = 21;
  function monthView(view) {
    const first = mondayOf(monthStartOf(st.cursor));
    const by = groupByDay(visible());
    const wd = h("div", { class: "wd" }, Array.from({ length: 7 }, (_, i) => h("span", null, wdName(i))));
    const grid = h("div", { class: "grid" });
    const month = st.cursor.slice(0, 7);
    for (let i = 0; i < 42; i++) {
      const day = addDays(first, i), list = by.get(day) || [];
      const cell = h("div", { class: "cell" + (day.slice(0, 7) === month ? "" : " out") + (day === st.today ? " today" : ""), "data-day": day, "data-n": list.length,
        ondblclick: () => addDialog({ date: day }) },
        h("button", { class: "dn", "aria-label": dayLong(day), title: dayLong(day), onclick: () => { st.cursor = day; st.view = "agenda"; savePrefs(); st.entries = []; renderAll(); loadView(); } }, parseDay(day).getDate()));
      cell._list = list;
      dropTarget(cell, (ev) => ({ date: day }));
      grid.append(cell);
    }
    view.append(h("div", { class: "mo" }, wd, grid));
  }
  function fitMonth() {
    for (const cell of els.stage.querySelectorAll(".cell")) {
      const list = cell._list || [];
      const cap = Math.max(1, Math.floor((cell.clientHeight - 26) / CHIP_H));
      const narrow = els.stage.clientWidth <= 700;
      const room = narrow ? Math.max(1, Math.floor((cell.clientHeight - 22) / 10)) : cap;
      const shown = list.length <= room ? list.length : Math.max(room - 1, 1);
      for (const e of list.slice(0, shown)) cell.append(chip(e, "cell"));
      if (list.length > shown) cell.append(h("button", { class: "more", onclick: (ev) => { ev.stopPropagation(); st.cursor = cell.dataset.day; st.view = "agenda"; savePrefs(); st.entries = []; renderAll(); loadView(); } }, t("moreN", { n: list.length - shown })));
    }
  }

  // ---- week (time grid)
  const HOUR = 46;
  let wkRange = [7, 22];
  function weekView(view) {
    const first = mondayOf(st.cursor), days = Array.from({ length: 7 }, (_, i) => addDays(first, i));
    const list = visible(), by = groupByDay(list);
    let lo = 7 * 60, hi = 22 * 60;
    for (const e of list) if (!isAllDay(e)) { lo = Math.min(lo, toMin(e.start)); hi = Math.max(hi, e.end ? toMin(e.end) : toMin(e.start) + 60); }
    const h0 = Math.floor(lo / 60), h1 = Math.min(24, Math.ceil(hi / 60));
    wkRange = [h0, h1];
    const head = h("div", { class: "head" }, h("span"), days.map((d) => h("button", { class: "dh" + (d === st.today ? " today" : ""), title: dayLong(d),
      onclick: () => { st.cursor = d; st.view = "agenda"; savePrefs(); st.entries = []; renderAll(); loadView(); } }, wdName(dow(d)), h("b", null, parseDay(d).getDate()))));
    const allday = h("div", { class: "allday" }, h("span", { class: "gl" }, t("allDay")),
      days.map((d) => h("div", { class: "ad" }, (by.get(d) || []).filter(isAllDay).map((e) => chip(e, "cell")))));
    const hrs = h("div", { class: "hrs" });
    hrs.style.height = (h1 - h0) * HOUR + "px";
    for (let i = 1; i < h1 - h0; i++) { const lab = h("span", null, `${pad(h0 + i)}:00`); lab.style.top = i * HOUR + "px"; hrs.append(lab); }
    const tg = h("div", { class: "tg" }, hrs);
    tg.style.setProperty("--hour", HOUR + "px");
    for (const d of days) {
      const col = h("div", { class: "dc" + (d === st.today ? " today" : ""), "data-day": d });
      col.style.height = (h1 - h0) * HOUR + "px";
      layoutDay((by.get(d) || []).filter((e) => !isAllDay(e)), col, h0);
      if (d === st.today) {
        const now = new Date(), m = now.getHours() * 60 + now.getMinutes();
        if (m >= h0 * 60 && m <= h1 * 60) { const line = h("div", { class: "now" }); line.style.top = (m - h0 * 60) / 60 * HOUR + "px"; col.append(line); }
      }
      dropGrid(col, d, h0);
      tg.append(col);
    }
    const body = h("div", { class: "body" }, tg);
    view.append(h("div", { class: "wk" }, head, allday, body));
    requestAnimationFrame(() => { const w = body.offsetWidth - body.clientWidth; head.style.setProperty("--sbw", w + "px"); allday.style.setProperty("--sbw", w + "px"); });
  }
  function layoutDay(list, col, h0) {
    const items = list.map((e) => { const a = toMin(e.start), b = Math.max(e.end ? toMin(e.end) : a + 60, a + 15); return { e, a, b }; }).sort((x, y) => x.a - y.a || y.b - x.b);
    let cluster = [], end = -1;
    const flush = () => {
      const lanes = [];
      for (const it of cluster) {
        let lane = lanes.findIndex((last) => last <= it.a);
        if (lane < 0) { lane = lanes.length; lanes.push(0); }
        lanes[lane] = it.b; it.lane = lane;
      }
      for (const it of cluster) {
        const el = chip(it.e, "grid"), top = (it.a - h0 * 60) / 60 * HOUR, hh = Math.max((it.b - it.a) / 60 * HOUR - 1, 16);
        el.style.top = top + "px"; el.style.height = hh + "px";
        el.style.left = `calc(${it.lane / lanes.length * 100}% + 1px)`; el.style.width = `calc(${100 / lanes.length}% - 2px)`;
        if (hh < 34) el.classList.add("short");
        else if (hh > 56) el.classList.add("tall");
        col.append(el);
      }
      cluster = [];
    };
    for (const it of items) { if (cluster.length && it.a >= end) { flush(); end = -1; } cluster.push(it); end = Math.max(end, it.b); }
    if (cluster.length) flush();
  }
  function scrollWeek() {
    const body = els.stage.querySelector(".wk .body");
    if (!body) return;
    const first = els.stage.querySelector(".dc .ev");
    const now = new Date();
    const target = first ? parseFloat(first.style.top) - 20 : (now.getHours() - wkRange[0] - 1) * HOUR;
    const todayCol = els.stage.querySelector(".dc.today");
    const nowTop = todayCol && els.stage.querySelector(".now") ? parseFloat(els.stage.querySelector(".now").style.top) - 120 : null;
    body.scrollTop = Math.max(0, nowTop != null ? Math.min(target, nowTop) : target);
  }

  // ---- drag and drop (month: a day; week: a day and a 15 minute slot)
  function dropTarget(el, where) {
    el.addEventListener("dragover", (ev) => { if (!st.drag) return; ev.preventDefault(); ev.dataTransfer.dropEffect = "move"; el.classList.add("over"); });
    el.addEventListener("dragleave", (ev) => { if (!el.contains(ev.relatedTarget)) el.classList.remove("over"); });
    el.addEventListener("drop", (ev) => {
      if (!st.drag) return;
      ev.preventDefault(); el.classList.remove("over");
      const drag = st.drag, e = st.entries.find((x) => x.id === drag.id);
      st.drag = null;
      if (e) moveTo(e, where(ev, drag));
    });
  }
  function dropGrid(col, day, h0) {
    const slot = (ev, drag) => {
      const r = col.getBoundingClientRect();
      let m = h0 * 60 + (ev.clientY - r.top) / HOUR * 60 - drag.offset;
      m = Math.round(m / 15) * 15;
      return Math.max(0, Math.min(m, 24 * 60 - drag.minutes));
    };
    col.addEventListener("dragover", (ev) => {
      if (!st.drag) return;
      ev.preventDefault(); ev.dataTransfer.dropEffect = "move"; col.classList.add("over");
      let g = col.querySelector(".ghostdrop");
      if (!g) { g = h("div", { class: "ghostdrop" }); col.append(g); }
      const m = slot(ev, st.drag);
      g.style.top = (m - h0 * 60) / 60 * HOUR + "px"; g.style.height = Math.max(st.drag.minutes / 60 * HOUR, 16) + "px"; g.textContent = toHHMM(m);
    });
    col.addEventListener("dragleave", (ev) => { if (!col.contains(ev.relatedTarget)) { col.classList.remove("over"); const g = col.querySelector(".ghostdrop"); if (g) g.remove(); } });
    col.addEventListener("drop", (ev) => {
      if (!st.drag) return;
      ev.preventDefault(); col.classList.remove("over");
      const drag = st.drag, e = st.entries.find((x) => x.id === drag.id), m = slot(ev, drag);
      st.drag = null;
      const g = col.querySelector(".ghostdrop"); if (g) g.remove();
      if (e) moveTo(e, { date: day, start: toHHMM(m) });
    });
  }
  async function moveTo(e, where) {
    if (where.date === e.date && (!where.start || where.start === e.start)) return;
    const op = { action: "move", session: e.id, date: where.date };
    if (where.start) op.start = where.start;
    await write(op);
  }

  // ---- agenda
  function agendaView(view) {
    const a = st.cursor, by = groupByDay(visible());
    const list = h("div", { class: "list" });
    let any = false;
    for (let i = 0; i < 7; i++) {
      const day = addDays(a, i), es = by.get(day) || [];
      if (!es.length && day !== st.today) continue;
      any = any || es.length > 0;
      list.append(h("div", { class: "dayhd" + (day === st.today ? " today" : "") }, dayLong(day), h("span", null, day === st.today ? t("today") : "")));
      for (const e of es) list.append(h("div", { class: "arow" }, h("span", { class: "when" }, isAllDay(e) && !e.start ? t("allDay") : range(e)), chip(e, "row")));
    }
    if (!any) emptyState(list);
    view.append(list);
  }

  // ---- upcoming: exams, finals and deadlines
  function upcomingView(view) {
    const list = h("div", { class: "list" });
    const es = visible().filter((e) => ["exam", "final", "deadline"].includes(e.type) && e.status !== "past" && e.date >= st.today);
    if (!es.length) emptyState(list);
    for (const e of es) {
      const n = diffDays(st.today, e.date);
      const when = n === 0 ? t("daysLeft0") : n === 1 ? t("daysLeft1") : t("daysLeftN", { n });
      list.append(h("div", { class: "up" }, h("span", { class: "in" + (n <= 1 ? " now" : n <= 7 ? " soon" : "") }, when), chip(e, "row"), h("span", { class: "dt" }, `${dayShort(e.date)}${e.start ? " · " + e.start : ""}`)));
    }
    view.append(list);
  }

  // ---- the time studied with the timer
  const spoken = (m) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? " " + pad(m % 60) : ""}`);
  const startTimer = (target, label) => h("button", { class: "act", onclick: () => HOST.go("timer", target) }, icon("play"), t(label || "studyNow"));
  function timeView(view) {
    const f = st.focus;
    if (!f) return void view.append(h("div", { class: "empty" }, "…"));
    if (!f.total.minutes && !f.subjects.length) return void view.append(h("div", { class: "empty" }, h("b", null, t("noTime")), t("noTimeText")));
    const names = new Map([...f.subjects.map((x) => [x.id, x.name]), ...f.projects.map((x) => ["project:" + x.id, x.name]), ["", t("noSubject")]]);
    const tone = (id) => (names.has(id) && subjectBy(id) ? colorOf(id) : id ? "var(--text-2)" : "var(--off)");
    const planned = f.subjects.reduce((n, x) => n + x.planned_week, 0);
    const fact = (label, value, more) => h("div", null, h("span", { class: "k" }, label), h("b", null, value), h("small", null, more || "\u00a0"));
    const poms = (n) => (n === 1 ? t("pomodoro1") : t("pomodorosN", { n }));
    const facts = h("div", { class: "tfacts brk" }, fact(t("today"), spoken(f.today.minutes), poms(f.today.pomodoros)),
      fact(t("thisWeek"), spoken(f.week.minutes), planned ? t("ofPlanned", { a: f.week.pomodoros, b: planned }) : poms(f.week.pomodoros)),
      fact(t("allTime"), spoken(f.total.minutes), poms(f.total.pomodoros)), fact(t("streak"), t(f.streak === 1 ? "dayN" : "daysN", { n: f.streak })));
    // one bar per day, in the order of the subjects of the table below, which is also its legend
    const order = [...f.subjects.map((x) => x.id), ...f.projects.map((x) => "project:" + x.id), ""], most = Math.max(60, ...f.days.map((d) => d.minutes)), step = most > 360 ? 120 : most > 150 ? 60 : 30, top = Math.ceil(most / step) * step;
    const bars = f.days.map((d) => {
      const by = order.filter((id) => (d.by || {})[id]), said = `${dayLong(d.date)}: ${spoken(d.minutes)}${by.length ? " · " + by.map((id) => `${names.get(id)} ${spoken(d.by[id])}`).join(" · ") : ""}`;
      return h("div", { class: "tday" + (d.date === f.days[f.days.length - 1].date ? " now" : ""), tabindex: d.minutes ? "0" : null, role: "img", "aria-label": said },
        h("div", { class: "tbar", style: `height:${(d.minutes / top) * 100}%` }, by.map((id) => h("i", { style: `flex-grow:${d.by[id]};background:${tone(id)}` }))),
        h("span", { class: "tday-l" }, dow(d.date) === 0 || f.days.length < 15 ? dayShort(d.date) : ""),
        d.minutes ? h("div", { class: "ttip" }, h("b", null, `${dayShort(d.date)} · ${spoken(d.minutes)}`), by.map((id) => h("span", null, h("i", { style: `background:${tone(id)}` }), names.get(id), h("em", null, spoken(d.by[id]))))) : null);
    });
    const marks = Array.from({ length: top / step }, (_, n) => (n + 1) * step);
    const chart = h("section", { class: "tcard-l brk" }, h("div", { class: "h3" }, t("lastDays", { n: f.days.length })),
      h("div", { class: "tchart" }, marks.map((m) => h("div", { class: "tgrid", style: `bottom:calc(20px + (100% - 20px) * ${m / top})` }, h("span", null, spoken(m)))), h("div", { class: "tdays" }, bars)));
    const tr = (x, id, target) => {
      const need = x.planned_week || 0, got = x.week.pomodoros, n = Math.min(Math.max(need, got), 20), on = n ? Math.round((got / Math.max(need, got)) * n) : 0;
      return h("tr", null, h("td", null, h("span", { class: "tname" }, h("i", { style: `background:${tone(id)}` }), h("span", null, x.name, x.next ? h("small", null, `${t("nextUp")}: ${x.next.title}`) : null))),
        h("td", { class: "num" }, x.today.minutes ? spoken(x.today.minutes) : "—"),
        h("td", null, h("span", { class: "tweek" }, need || got ? h("span", null, need ? `${got}/${need}` : String(got)) : "—", h("span", { class: "tticks", "aria-hidden": "true" }, Array.from({ length: n }, (_, k) => h("i", { class: k < on ? "" : "off" }))), x.behind ? h("span", { class: "tlate" }, t("behindN", { n: x.behind })) : null)),
        h("td", { class: "num" }, x.left ? x.left : "—"),
        h("td", { class: "muted" }, x.next_date ? `${x.next_date.title} · ${x.next_date.days === 0 ? t("daysLeft0") : x.next_date.days === 1 ? t("daysLeft1") : t("daysLeftN", { n: x.next_date.days })}` : "—"),
        h("td", { class: "num" }, spoken(x.total.minutes)), hasPart("timer") ? h("td", null, startTimer(target, "study")) : null);
    };
    const subs = f.subjects.filter((x) => !x.archived || x.total.minutes), works = f.projects.filter((x) => x.total.minutes);
    const table = h("table", { class: "tbl brk ttable" }, h("thead", null, h("tr", null, ["subject", "today", "colWeek", "colLeft", "colNextDate", "allTime"].map((k) => h("th", null, t(k))), hasPart("timer") ? h("th") : null)),
      h("tbody", null, subs.map((x) => tr(x, x.id, Object.assign({ subject: x.id, label: x.next ? `${x.name} · ${x.next.title}` : x.name }, x.next ? (x.next.session ? { session: x.next.session } : { item: x.next.item }) : {}))),
        works.map((x) => tr(x, "project:" + x.id, { project: x.id, label: x.name }))));
    view.append(h("div", { class: "list time" }, facts, f.replan && f.replan.length ? notice(t("replan"), t("timeReplan"), h("button", { class: "act primary", onclick: () => { togglePlan(true); runPreview(); } }, t("reviewPlan"))) : null,
      chart, subs.length || works.length ? h("div", { class: "tscroll" }, table) : null));
  }

  // ---- history of plan versions
  function historyView(view) {
    const list = h("div", { class: "list" });
    const versions = (st.state.history || []).slice().reverse();
    if (!versions.length) { list.append(h("div", { class: "empty" }, h("b", null, t("history")), t("noHistory"))); view.append(list); return; }
    const rows = versions.map((v) => {
      const d = v.diff || {}, moved = Array.isArray(d.moved) ? d.moved.length : d.moved, added = Array.isArray(d.added) ? d.added.length : d.added, removed = Array.isArray(d.removed) ? d.removed.length : d.removed;
      const problems = [(v.conflicts || []).length ? t("conflictsN", { n: v.conflicts.length }) : "", (v.warnings || []).length ? t("warningsN", { n: v.warnings.length }) : ""].filter(Boolean);
      return h("tr", { class: v.id === st.state.active ? "cur" : "" },
        h("td", null, `#${v.id} `, v.id === st.state.active ? h("span", { class: "chip ok" }, t("activeL")) : null),
        h("td", { class: "muted" }, v.created), h("td", { class: "muted" }, v.from),
        h("td", null, v.reason || "—", h("div", { class: "muted" }, v.mode || "")),
        h("td", null, `${v.sessions} · ${Math.round((v.minutes || 0) / 60 * 10) / 10} h`, h("div", { class: "muted" }, `${t("kept")} ${d.kept ?? 0} · ${t("movedN")} ${moved ?? 0} · ${t("newN")} ${added ?? 0} · ${t("removedN")} ${removed ?? 0}`)),
        h("td", null, (v.because || []).length ? h("ul", null, v.because.map((b) => h("li", null, b))) : h("span", { class: "muted" }, "—")),
        h("td", { class: problems.length ? "bad" : "muted" }, problems.join(" · ") || "—"),
        h("td", null, h("button", { class: "act", onclick: () => { st.version = v.id; st.view = st.lastCal; st.entries = []; renderAll(); loadView(); } }, t("viewV"))));
    });
    list.append(h("table", { class: "tbl brk" }, h("thead", null, h("tr", null, ["colVersion", "colCreated", "colFrom", "colWhy", "colEffect", "colBecause", "colProblems", ""].map((k) => h("th", null, k ? t(k) : "")))), h("tbody", null, rows)));
    view.append(list);
  }

  // ---------------------------------------------------------------- panel
  function select(id) {
    st.sel = id; st.pin = "entry"; st.act = null; st.explain = null; st.focusPin = true;
    renderAll();
  }
  function closePin() { st.pin = null; st.sel = null; st.act = null; renderAll(); }
  function renderPin() {
    const pin = els.pin;
    pin.hidden = !st.pin;
    if (!st.pin) { pin.replaceChildren(); return; }
    if (st.pin === "plan") return planPanel(pin);
    const e = selected();
    if (!e) { pin.hidden = true; return; }
    inspector(pin, e);
  }
  const row = (k, v, cls) => (v == null || v === "" ? null : h("div", null, h("span", { class: "k" }, k), h("span", { class: "v" + (cls ? " " + cls : "") }, v)));
  const field = (label, control) => h("label", { class: "fld" }, h("span", null, label), control);
  function panelHead(kind, title, sc, close) {
    const sw = h("span", { class: "sw" });
    if (sc) sw.style.setProperty("--sc", sc);
    return h("div", { class: "pin-hd" }, h("div", null, h("div", { class: "pin-tipo" }, sc ? sw : null, kind), h("b", { tabindex: "-1", "data-focus": "1" }, title)),
      h("button", { class: "x", "aria-label": t("close"), title: t("close") + " (esc)", onclick: close }, icon("x")));
  }
  function inspector(pin, e) {
    const sub = subjectBy(e.subject), sc = colorOf(e.subject);
    const statusCls = { completed: "ok", partial: "amber", missed: "bad", overdue: "bad" }[e.status] || "";
    const body = h("div", { class: "pin-body" });
    const rec = e.record;
    body.append(h("div", { class: "rows" },
      row(t("subject"), subjName(e)), row(t("unit"), e.unit), row(t("type"), typeLabel(e.type)),
      row(t("dateL"), dayLong(e.date)), row(t("timeL"), e.start ? range(e) : ""),
      e.fixed ? row(t("location"), e.location) : row(t("planned"), e.minutes ? `${e.minutes} min` : ""),
      e.fixed && e.kind ? row(t("kind"), e.kind) : null,
      e.covers && e.covers.length ? row(t("covers"), e.covers.join(", ")) : null,
      !e.fixed ? row(t("deadline"), e.deadline ? e.deadline + (e.hard ? "" : ` (${t("optional").toLowerCase()})`) : "") : null,
      !e.fixed ? row(t("exam"), e.exam) : null,
      sub ? row(t("priority"), `${sub.priority} / 5`) : null,
      e.status ? row(t("status"), statusLabel(e.status), statusCls) : null,
      !e.fixed ? row(t("locked"), e.locked ? t("yes") : t("no")) : null,
      e.version ? row(t("version"), `#${e.version}`) : null,
      e.optional ? row(t("optional"), t("yes")) : null,
      e.manual ? row(t("manual"), t("yes")) : null,
      e.moved_from ? row(t("moved"), e.moved_from) : null,
      e.catch_up ? row(t("catchUp"), t("yes")) : null,
      e.source ? row(t("source"), e.source) : null,
      e.topics && e.topics.length ? row(t("topics"), e.topics.join(", ")) : null));
    if (e.fixed) body.append(h("section", null, h("p", null, t("fixedNote"))));
    if (e.why && e.why.length) body.append(h("section", null, h("div", { class: "h3" }, t("why")), h("ul", { class: "bul" }, e.why.map((w) => h("li", null, w)))));
    if (rec) body.append(h("section", null, h("div", { class: "h3" }, t("record")), h("div", { class: "rows" },
      row(t("status"), statusLabel(rec.status), statusCls), row(t("dateL"), rec.date), row(t("minutes"), rec.minutes != null ? `${rec.minutes} / ${rec.planned ?? "?"}` : ""),
      row(t("remaining"), rec.remaining != null ? `${rec.remaining} min` : ""), row(t("understanding"), rec.understanding != null ? `${rec.understanding} / 5` : ""),
      row(t("until"), rec.until), row(t("note"), rec.note))));
    if (editable(e)) body.append(actionsFor(e));
    if (!e.fixed && !st.version) body.append(explainSection(e));
    pin.replaceChildren(panelHead(e.fixed ? typeLabel(e.type) : `${typeLabel(e.type)}`, e.title, sc, closePin), body);
  }
  function actionsFor(e) {
    const sec = h("section", null, h("div", { class: "h3" }, t("recordIt")));
    const minutes = h("input", { type: "number", min: "1", max: "1440", placeholder: e.minutes ? String(e.minutes) : "", "aria-label": t("minutesDone") });
    const und = h("select", { "aria-label": t("understandingOpt") }, h("option", { value: "" }, "—"), [1, 2, 3, 4, 5].map((n) => h("option", { value: n }, n)));
    sec.append(h("div", { class: "two" }, field(`${t("minutesDone")} (${t("optional2")})`, minutes), field(`${t("understandingOpt")}`, und)));
    const toggle = (k) => () => {   // the panel is drawn again: the focus goes to what it opened, or back to its button
      st.act = st.act === k ? null : k;
      renderPin();
      const next = els.pin.querySelector(".inl input") || els.pin.querySelector(`[data-act="${k}"]`);
      if (next) next.focus();
    };
    const tog = (k, label) => h("button", { class: "act", "data-act": k, "aria-pressed": String(st.act === k), onclick: toggle(k) }, label);
    const num = (inp) => (inp.value === "" ? undefined : Number(inp.value));
    const recordOp = (status, extra) => Object.assign({ action: "log", session: e.id, status }, extra || {});
    if (hasPart("timer")) sec.append(h("div", { class: "acciones" }, startTimer({ session: e.id, subject: e.subject || undefined, label: `${subjName(e)} · ${e.title}` })));
    sec.append(h("div", { class: "acciones" },
      h("button", { class: "act primary", onclick: () => write(recordOp("completed", { minutes: num(minutes), understanding: num(und) })) }, icon("check"), t("doneL")),
      tog("partial", t("partialL")),
      h("button", { class: "act", onclick: () => write(recordOp("missed")) }, t("missedL")),
      h("button", { class: "act danger", onclick: () => write(recordOp("cancelled")) }, t("cancelL")),
      tog("defer", t("deferL")), tog("move", t("moveL")),
      h("button", { class: "act", onclick: () => write({ action: e.locked ? "unlock" : "lock", session: e.id }) }, icon("lock"), e.locked ? t("unlockL") : t("lockL"))));
    if (st.act === "partial") {
      const m = h("input", { type: "number", min: "1", value: minutes.value }), rem = h("input", { type: "number", min: "0" });
      sec.append(h("form", { class: "inl", onsubmit: (ev) => { ev.preventDefault(); write(recordOp("partial", { minutes: num(m), remaining: num(rem), understanding: num(und) })); } },
        h("div", { class: "two" }, field(t("minutesStudied"), m), field(t("minutesLeft"), rem)), h("div", { class: "acciones" }, h("button", { class: "act primary", type: "submit" }, t("apply")))));
    } else if (st.act === "defer") {
      const d = h("input", { type: "date", min: st.today, required: true });
      sec.append(h("form", { class: "inl", onsubmit: (ev) => { ev.preventDefault(); write(recordOp("deferred", { until: d.value })); } },
        field(t("deferTo"), d), h("div", { class: "acciones" }, h("button", { class: "act primary", type: "submit" }, t("apply")))));
    } else if (st.act === "move") {
      const d = h("input", { type: "date", value: e.date, required: true }), tm = h("input", { type: "time", value: e.start || "" }), mn = h("input", { type: "number", min: "5", max: "720", value: e.minutes || "" });
      sec.append(h("form", { class: "inl", onsubmit: (ev) => {
        ev.preventDefault();
        const op = { action: "move", session: e.id, date: d.value };
        if (tm.value) op.start = tm.value;
        if (mn.value && Number(mn.value) !== e.minutes) op.minutes = Number(mn.value);
        const target = d.value;
        write(op).then((res) => { if (res && rangeFor() && (target < rangeFor()[0] || target > rangeFor()[1])) { st.cursor = target; st.entries = []; renderAll(); loadView(); } });
      } },
        h("div", { class: "two" }, field(t("moveTo"), d), field(t("newStart"), tm)), field(`${t("minutes")}`, mn), h("p", null, t("keepLocked")),
        h("div", { class: "acciones" }, h("button", { class: "act primary", type: "submit" }, t("apply")))));
    }
    return sec;
  }
  function explainSection(e) {
    const sec = h("section", null);
    const x = st.explain && st.explain.id === e.id ? st.explain.data : null;
    if (!x) {
      sec.append(h("div", { class: "acciones" }, h("button", { class: "act", onclick: async () => {
        const res = await call("/api/explain", { op: { session: e.id } });
        if (res.ok === false) return toast(res.error, "bad");
        st.explain = { id: e.id, data: res }; renderPin();
      } }, t("explainL"))));
      return sec;
    }
    const p = x.progress || {};
    sec.append(h("div", { class: "h3" }, t("explain")), h("div", { class: "rows" },
      row(t("version"), x.version != null ? `#${x.version}${x.listed_in ? " (" + x.listed_in.join(", ") + ")" : ""}` : ""),
      row(t("estimate"), p.estimate != null ? `${p.estimate} min${p.estimate_source ? " · " + (p.estimate_source === "given" ? t("given") : p.estimate_source) : ""}` : ""),
      row(t("credited"), p.credited != null ? `${p.credited} min` : ""), row(t("left"), p.remaining != null ? `${p.remaining} min` : ""),
      row(t("doneItem"), p.done != null ? (p.done ? t("yes") : t("no")) : "")));
    if (x.edits && x.edits.length) sec.append(h("div", { class: "h3" }, t("edits")), h("ul", { class: "bul" }, x.edits.map((ed) => h("li", null, `${ed.date} · ${ed.action}${ed.previous ? " (" + [ed.previous.date, ed.previous.start].filter(Boolean).join(" ") + ")" : ""}`))));
    if (x.records && x.records.length) sec.append(h("div", { class: "h3" }, t("records")), h("ul", { class: "bul" }, x.records.map((r) => h("li", null, `${r.id} · ${statusLabel(r.status)}${r.minutes != null ? " · " + r.minutes + " min" : ""}${r.date ? " · " + r.date : ""}${r.note ? " · " + r.note : ""}`))));
    return sec;
  }

  // ---------------------------------------------------------------- plan panel
  function parseWindows(text) {
    const out = [];
    for (const part of text.split(/[,;]/).map((x) => x.trim()).filter(Boolean)) {
      const m = /^(\d{1,2}):(\d{2})\s*[-–—]\s*(\d{1,2}):(\d{2})$/.exec(part);
      if (!m) throw new Error(t("availBad", { v: part }));
      out.push([`${pad(+m[1])}:${m[2]}`, `${pad(+m[3])}:${m[4]}`]);
    }
    return out;
  }
  const windowsText = (ws) => (ws || []).map((w) => `${w[0]}-${w[1]}`).join(", ");
  function planPanel(pin) {
    const sd = st.state;
    const body = h("div", { class: "pin-body" });
    body.append(h("div", { class: "rows" }, row(t("plan"), sd.plan ? t("currentPlan", { n: sd.plan.id, d: sd.plan.from }) : t("noActive"))));
    if (sd.replan && sd.replan.suggested) body.append(h("section", null, h("div", { class: "msg warn" }, h("b", null, t("replan")), h("ul", null, (sd.replan.reasons || []).map((r) => h("li", null, r))))));
    // subjects: participation in automatic planning
    const subs = h("div", null);
    for (const x of subjects().filter((y) => !y.archived)) {
      const sw = h("input", { type: "checkbox", checked: !!x.auto, "aria-label": `${t("autoPlan")}: ${x.name}`, onchange: (ev) => write({ action: "subject", id: x.id, auto: ev.target.checked }) });
      const pr = h("select", { "aria-label": `${t("prioL")}: ${x.name}`, onchange: (ev) => write({ action: "subject", id: x.id, priority: Number(ev.target.value) }) }, [1, 2, 3, 4, 5].map((n) => h("option", { value: n, selected: n === x.priority }, n)));
      const wm = h("input", { type: "number", min: "0", step: "15", placeholder: t("weeklyPh"), value: x.weekly_minutes == null ? "" : x.weekly_minutes, "aria-label": `${t("weeklyL")}: ${x.name}`,
        onchange: (ev) => write({ action: "subject", id: x.id, weekly_minutes: ev.target.value === "" ? null : Number(ev.target.value) }) });
      const label = h("span", { class: "sw" });
      label.style.setProperty("--sc", colorOf(x.id));
      const box = h("div", { class: "subj" }, h("div", { class: "nm" }, label, h("span", { title: x.name }, x.name), h("label", { class: "switch", title: t("autoPlan") }, sw)),
        h("div", { class: "ctl" }, field(t("prioL"), pr), field(t("weeklyL"), wm)),
        typeof x.items === "number" && typeof x.done === "number" ? h("div", { class: "pr" }, [t("itemsDone", { d: x.done, n: x.items }), typeof x.remaining === "number" ? `${x.remaining} min` : ""].filter(Boolean).join(" · "),
          progressBar(x)) : null);
      subs.append(box);
    }
    body.append(h("section", null, h("div", { class: "h3" }, t("planSubjects")), subs));
    // weekly availability
    const inputs = {}, av = sd.availability || {};
    const avBox = h("form", { class: "avail", onsubmit: async (ev) => {
      ev.preventDefault();
      let week;
      try { week = Object.fromEntries(DAYS.map((d) => [d, parseWindows(inputs[d].value)])); } catch (err) { return toast(err.message, "bad"); }
      await write({ action: "availability", week });
    } }, DAYS.map((d, i) => h("label", null, wdName(i), inputs[d] = h("input", { type: "text", value: windowsText(av[d]), placeholder: "18:00-21:00", "aria-label": `${t("availability")}: ${wdName(i, "long")}` }))),
      h("p", null, t("availHint")), h("div", { class: "acciones" }, h("button", { class: "act", type: "submit" }, t("saveAvail"))));
    body.append(h("section", null, h("div", { class: "h3" }, t("availability")), avBox));
    // generation
    const full = h("input", { type: "checkbox", checked: st.full, onchange: (ev) => { st.full = ev.target.checked; } });
    const reason = h("input", { type: "text", value: st.reason, "aria-label": t("reasonL"), oninput: (ev) => { st.reason = ev.target.value; } });
    body.append(h("section", null, h("div", { class: "h3" }, t("generation")),
      h("label", { class: "check" }, full, h("span", null, h("b", null, t("rebuild")), h("br"), t("rebuildHint"))),
      h("div", { class: "acciones" }, h("button", { class: "act primary", disabled: st.previewBusy, onclick: runPreview }, t("generate"))),
      field(t("reasonL"), reason)));
    if (st.preview) body.append(previewSection(st.preview));
    pin.replaceChildren(panelHead(t("plan"), t("planPanel"), null, () => togglePlan(false)), body);
  }
  function progressBar(x) {
    const bar = h("div", { class: "bar" }, h("i"));
    const total = x.minutes || 0, done = total ? Math.max(0, Math.min(1, 1 - (x.remaining || 0) / total)) : 0;
    bar.firstChild.style.width = Math.round(done * 100) + "%";
    bar.style.setProperty("--sc", colorOf(x.id));
    return bar;
  }
  const planOp = (extra) => {
    const op = {};
    if (st.full) op.full = true;
    if (st.reason.trim()) op.reason = st.reason.trim();
    return Object.assign(op, extra || {});
  };
  async function runPreview() {
    st.previewBusy = true; st.preview = null; st.allowOk = false; renderPin();
    const res = await call("/api/plan", { op: planOp(), yes: false, expected: st.revision });
    st.previewBusy = false;
    if (res.ok === false) { await onError(res.error); return renderPin(); }
    st.preview = res;
    renderPin();
    const el = els.pin.querySelector(".pv"); if (el && el.scrollIntoView) el.scrollIntoView({ block: "nearest" });
  }
  function previewSection(p) {
    const sec = h("section", { class: "pv" }, h("div", { class: "h3" }, `${t("previewH")} · v${p.version} · ${p.mode || ""}`));
    const sum = p.summary || {}, d = p.diff || {};
    const count = (x) => (Array.isArray(x) ? x.length : x || 0);
    if (p.status === "unchanged") sec.append(h("div", { class: "msg ok" }, t("unchanged")));
    const conflicts = (p.conflicts || []);
    if (conflicts.length) {
      sec.append(h("div", { class: "msgs" }, h("div", { class: "h3" }, t("conflictsH")), conflicts.map((c) => h("div", { class: "msg err" }, h("b", null, c.type === "suggestion" ? (c.message || `${c.missing_minutes ?? ""} min`) : (c.message || c.type)),
        c.options && c.options.length ? h("ul", null, c.options.map((o) => h("li", null, o))) : null))));
    }
    sec.append(h("div", { class: "stats" }, stat(sum.sessions ?? 0, t("sessionsN")), stat(Math.round((sum.minutes || 0) / 6) / 10, t("hoursN")), stat(count(d.kept), t("kept")), stat(count(d.moved), t("movedN"))),
      h("div", { class: "stats" }, stat(count(d.added), t("newN")), stat(count(d.removed), t("removedN")), stat((p.warnings || []).length, t("warningsH")), stat(conflicts.length, t("conflictsH"))));
    if (sum.subjects && Object.keys(sum.subjects).length) {
      const max = Math.max(...Object.values(sum.subjects));
      sec.append(h("div", { class: "h3" }, t("minPerSubject")), ...Object.entries(sum.subjects).map(([id, m]) => {
        const sub = subjectBy(id), bar = h("div", { class: "bar" }, h("i"));
        bar.firstChild.style.width = Math.round(m / max * 100) + "%"; bar.style.setProperty("--sc", colorOf(id));
        return h("div", { class: "pr" }, `${sub ? sub.name : id} · ${m} min`, bar);
      }));
    }
    if ((p.because || []).length) sec.append(h("div", { class: "h3" }, t("because")), h("ul", { class: "bul" }, p.because.map((b) => h("li", null, b))));
    if (Array.isArray(d.moved) && d.moved.length) sec.append(h("div", { class: "h3" }, t("movedN")), h("div", { class: "mv-list" },
      d.moved.slice(0, 8).map((m) => h("div", null, `${m.id}: ${m.from} → ${m.to}`)), d.moved.length > 8 ? h("div", null, `+${d.moved.length - 8}`) : null));
    if ((p.warnings || []).length) sec.append(h("div", { class: "msgs" }, h("div", { class: "h3" }, t("warningsH")), p.warnings.map((w) => h("div", { class: "msg warn" }, w))));
    if (p.status !== "unchanged") {
      const feasible = p.feasible !== false;
      const ok = h("input", { type: "checkbox", checked: st.allowOk, onchange: (ev) => { st.allowOk = ev.target.checked; accept.disabled = !(feasible || st.allowOk); } });
      const accept = h("button", { class: "act primary", disabled: !(feasible || st.allowOk), onclick: acceptPlan }, feasible ? t("acceptH") : t("acceptConflicts"));
      if (!feasible) sec.append(h("label", { class: "check" }, ok, h("span", null, t("acceptConfirm"))));
      sec.append(h("div", { class: "acciones" }, accept));
    }
    return sec;
  }
  const stat = (n, label) => h("div", null, h("b", null, n), h("span", null, label));
  async function acceptPlan() {
    const feasible = st.preview && st.preview.feasible !== false;
    const op = planOp(feasible ? {} : { allow_conflicts: true });
    const res = await call("/api/plan", { op, yes: true, expected: st.revision });
    if (res.ok === false || res.status === "conflicts") { await onError(res.error || res.next || t("noRes")); return; }
    st.preview = null; st.full = false; st.reason = ""; st.allowOk = false;
    await loadAll();
    toast(t("accepted", { n: res.version }), res.warnings && res.warnings.length ? "warn" : "", res.warnings);
  }

  // ---------------------------------------------------------------- add session dialog
  const dialog = document.getElementById("dialog");
  function addDialog(preset) {
    if (!st.state || !st.state.set_up) return;
    const subs = subjects().filter((x) => !x.archived);
    if (!subs.length) return toast(t("noSubjectsText"), "warn");
    const p = Object.assign({ date: st.view === "month" || st.view === "week" || st.view === "agenda" ? (st.cursor < st.today ? st.today : st.cursor) : st.today }, preset || {});
    const sub = h("select", { name: "subject", onchange: fillItems }, subs.map((x) => h("option", { value: x.id }, x.name)));
    const item = h("select", { name: "item" });
    const date = h("input", { type: "date", value: p.date, required: true }), start = h("input", { type: "time", value: "18:00", required: true });
    const mins = h("input", { type: "number", min: "5", max: "720", value: "60", required: true }), title = h("input", { type: "text", maxlength: "200" });
    function fillItems() {
      item.replaceChildren(h("option", { value: "" }, t("noItem")), ...(st.state.items || []).filter((i) => i.subject === sub.value && !i.archived).map((i) => h("option", { value: i.id }, i.title)));
    }
    fillItems();
    const msg = h("div", { class: "msgs", role: "alert" });
    const close = () => dialog.close();
    const form = h("form", { class: "form brk", onsubmit: async (ev) => {
      ev.preventDefault();
      const op = { action: "add", subject: sub.value, date: date.value, start: start.value, minutes: Number(mins.value) };
      if (item.value) op.item = item.value;
      if (title.value.trim()) op.title = title.value.trim();
      const res = await call("/api/change", { op, yes: true, expected: st.revision });
      if (res.ok === false) {
        if (/changed since it was read/.test(res.error || "")) { close(); return onError(res.error); }
        return msg.replaceChildren(h("div", { class: "msg err" }, res.error));
      }
      close(); st.preview = null;
      await loadAll();
      toast(t("saved"), res.warnings && res.warnings.length ? "warn" : "", res.warnings);
    } },
      h("h2", null, t("addTitle")), field(t("subject"), sub), field(t("itemL"), item), field(t("titleL"), title),
      h("div", { class: "two" }, field(t("dateL"), date), field(t("newStart"), start)), field(t("minutes"), mins), msg,
      h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: close }, t("cancelBtn")), h("button", { class: "act primary", type: "submit" }, t("create"))));
    showDialog(dialog, form);
    sub.focus();
  }
  dialog.addEventListener("close", () => { if (!dialog.open) dialog.replaceChildren(); });  // the event may come after another form opened

  // ---------------------------------------------------------------- keyboard
  document.addEventListener("keydown", (ev) => {
    const tag = (ev.target && ev.target.tagName) || "";
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(tag);
    if (ev.key === "Escape") {
      if (dialog.open) return;
      if (typing && ev.target.type !== "search") { ev.target.blur(); return; }
      if (st.pin) { closePin(); ev.preventDefault(); }
      return;
    }
    if (typing || ev.ctrlKey || ev.metaKey || ev.altKey || dialog.open || !st.state || !st.state.set_up) return;
    const k = ev.key.toLowerCase();
    if (k === "/" && st.view !== "time") { ev.preventDefault(); if (!st.side) toggleSide(true); if (els.search) els.search.focus(); }
    else if (k === "t") goToday();
    else if (k === "m") setView("month");
    else if (k === "w") setView("week");
    else if (k === "d") setView("agenda");
    else if (ev.key === "ArrowLeft") { shiftCursor(-1); ev.preventDefault(); }
    else if (ev.key === "ArrowRight") { shiftCursor(1); ev.preventDefault(); }
  });
  let resizeTimer = null;
  window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (st.state && st.state.set_up && els.stage) renderStage(); }, 150); });

  // ---------------------------------------------------------------- start
  /* The timer asks for a view: once when the page opens, or while it is open */
  const wanted = session.get("nexo-calendar-go");
  if (VIEWS.includes(wanted)) { st.view = wanted; session.set("nexo-calendar-go", ""); }
  if (HOST) {
    HOST.reload = () => loadAll();
    HOST.told = (key, value) => { if (key === "nexo-calendar-go" && VIEWS.includes(value)) { session.set(key, ""); if (st.state && st.state.set_up) setView(value); } };
  }
  loadAll();
})();
