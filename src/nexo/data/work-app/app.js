/* Nexo Projects · the project workspace.
   Served by `nexo work open` or hosted inside Obsidian (`window.NEXO_HOST`). Holds no domain rules: task transitions,
   stage gates, prompt composition, approvals and evidence rules live on the server (`work.py`, `workflows.py`,
   `prompts.py`). Every write previews first (`/api/change` without `yes`), displays warnings / `gate.missing` / errors,
   and applies only with `yes: true` and `expected: <revision>`. Plain JS, strict CSP, no innerHTML with API strings. */
"use strict";

(() => {
  // ---------------------------------------------------------------- i18n
  const STR = {
    en: {
      "tab-overview": "Overview", "tab-tasks": "Tasks", "tab-specs": "Specs", "tab-execution": "Execution",
      summary: "Summary", sessions: "Sessions", tools: "Tools", add: "Add", details: "Details", loading: "Loading…",
      needsYou: "Waiting for you", nothingWaits: "Nothing is waiting for you.", inMotion: "In motion", openBtn: "Open",
      checkedByNexo: "Checked by Nexo", acceptedByYou: "Accepted, not checked", sourcesH: "Course material",
      kickoffLeft: "Kickoff: {n} left to settle", toVerify: "Tasks to verify: {n}", toVerifySub: "Finished, but Nexo has not run their checks.",
      workflow1: "Workflow", "ms-closed": "closed", "ms-ready_to_close": "ready to close", "ms-open": "open",
      "ps-active": "Active", "ps-paused": "Paused", "ps-completed": "Completed", "ps-archived": "Archived",
      "sg-idea": "Idea", "sg-discovery": "Discovery", "sg-requirements": "Requirements", "sg-design": "Design",
      "sg-implementation": "Implementation", "sg-verification": "Verification", "sg-delivery": "Delivery",
      "sg-maintenance": "Maintenance", "sg-closed": "Closed",
      "col-planned": "Planned", "col-doing": "In progress", "col-review": "Review", "col-closed": "Closed",
      moveNext: "Move to", waivedBy: "Accepted by you without a check", missingChecks: "Still needs", parentL: "Part of",
      noSessions: "No sessions yet", noSessionsText: "A session links a conversation with your agent to what came out of it.",
      noPrompts: "No prompts yet", noPromptsText: "Ask your agent to prepare the implementation prompt of a task.",
      approvedV: "v{n} approved", unapproved: "not approved", showVersion: "Show",
      noRuns: "No workflows yet", noRunsText: "Ask your agent to start one when the kickoff is ready.",
      noWavesText: "The plan shows what can start, what is blocked and how the work splits.",
      moreActions: "More…", riskL: "Risk", sizeL: "Size", "lv-low": "low", "lv-medium": "medium", "lv-high": "high",
      "lv-small": "small", "lv-large": "large", nothingHere: "Nothing here.", anyStatus: "Any status",
      sourceL: "Source", likelihoodL: "Likelihood", impactL: "Impact", mitigationL: "Mitigation", supersededBy: "Superseded by",
      privateShort: "private", "by-all": "Everyone", "by-user": "You", "by-agent": "Agent", "by-nexo": "Nexo",
      brand: "Nexo",
      projects: "Projects", overview: "Overview", board: "Board", table: "Table", plan: "Plan",
      specs: "Specs", prompts: "Prompts", workflows: "Workflows", activity: "Activity",
      filters: "Filters", theme: "Theme", reload: "Reload", close: "Close", search: "Search",
      searchPh: "Search tasks", actSearchPh: "Search activity",
      specSearchPh: "Search", allProjects: "All projects", pickProject: "Select project",
      newProject: "New project", editProject: "Edit project", newTask: "New task", editTask: "Edit task",
      newMilestone: "New delivery", addArtifact: "Add artifact", editArtifact: "Edit artifact",
      genPrompt: "Generate prompt", startWorkflow: "Start workflow", startSession: "New session",
      contextPack: "Copy context", copy: "Copy", copied: "Copied to clipboard",
      notSetUp: "Project workspace not set up",
      notSetUpText: "This vault has no project workspace yet. Ask your agent: \"set up a project for this repository\" (or run nexo work init).",
      noProjects: "No projects yet",
      noProjectsText: "Ask your agent: \"set up a project for this repository\", or create one below.",
      noRes: "Could not load", saved: "Change applied",
      conflict: "The project changed since it was read. Reloaded latest data; please review and try again.",
      previewBtn: "Preview change", applyBtn: "Apply change", confirmApproveBtn: "Confirm approval",
      cancelBtn: "Cancel", previewPlanned: "Ready to apply (preview passed)",
      previewRefused: "Refused by server", gateUnmetTitle: "Stage gate not met",
      gateMissing: "Missing to complete stage", gateSatisfied: "Satisfied",
      warningsH: "Warnings", userApprovalBanner: "User approval required",
      userApprovalNote: "Only the user may perform this action. Clicking Confirm sends this decision with \"by\": \"user\".",
      badgeCaptured: "Captured by Nexo", badgeClaim: "Reported claim",
      // Task states & phases
      "st-backlog": "Backlog", "st-ready": "Ready", "st-in_progress": "In progress", "st-blocked": "Blocked",
      "st-in_review": "In review", "st-verification": "Verification", "st-done": "Done", "st-cancelled": "Cancelled",
      // Priorities & verification
      "pr-urgent": "Urgent", "pr-high": "High", "pr-medium": "Medium", "pr-low": "Low", "pr-none": "None",
      "vr-none": "unverified", "vr-pending": "to verify", "vr-passed": "verified", "vr-failed": "check failed", "vr-waived": "accepted by you",
      // Artifact families & states
      "fam-spec": "Requirements", "fam-decision": "Decisions",
      "fam-knowledge": "Knowledge", "fam-risk": "Risks",
      "ast-draft": "Draft", "ast-proposed": "Proposed", "ast-approved": "Approved",
      "ast-superseded": "Superseded", "ast-rejected": "Rejected",
      // Prompt & workflow states
      "pst-draft": "Draft", "pst-generated": "Generated", "pst-edited": "Edited",
      "pst-approved": "Approved", "pst-executed": "Executed", "pst-superseded": "Superseded",
      "rst-running": "Running", "rst-waiting_approval": "Waiting approval", "rst-waiting_input": "Waiting input",
      "rst-paused": "Paused", "rst-failed": "Failed", "rst-cancelled": "Cancelled", "rst-completed": "Completed",
      "sst-pending": "Pending", "sst-active": "Active", "sst-waiting_approval": "Waiting approval",
      "sst-passed": "Passed", "sst-failed": "Failed", "sst-skipped": "Skipped",
      // Overview & fields
      openTasks: "Open tasks", doneTasks: "Done",
      stage: "Stage", status: "Status", priority: "Priority", rigor: "Rigor",
      type: "Type", target: "Target date", start: "Start", repository: "Repository", stack: "Stack",
      purpose: "Purpose", description: "Description", objectives: "Objectives", instructions: "Instructions",
      milestonesH: "Deliveries", noMilestones: "No deliveries yet.", blockingReasons: "Blocking close",
      closeMilestone: "Close delivery", reopenMilestone: "Reopen", readyH: "Ready to start",
      blockedH: "Blocked", overdueH: "Overdue",
      // Board & Table
      moveTo: "Move to…", waitsFor: "waits for", showMore: "Show more ({n} remaining)",
      showArchived: "Show archived", archivedBadge: "Archived", groupBy: "Group by", noGroup: "No grouping",
      clearFilters: "Clear filters", allL: "All", noneL: "(none)", noTasksMatch: "No tasks match the current filters.",
      colId: "ID", colTitle: "Title", colStatus: "Status", colPriority: "Priority", colDue: "Due",
      colMilestone: "Delivery", colVerif: "Verification", colUpdated: "Updated",
      // Task panel
      taskPanel: "Task", kind: "Kind", role: "Role", assignee: "Assignee", milestone: "Delivery",
      due: "Due date", estimate: "Estimate", actual: "Actual", labels: "Labels", paths: "Owned paths",
      requirements: "Requirements", checks: "Required checks", linkedRun: "Workflow run", linkedPrompt: "Prompt",
      criteriaH: "Acceptance criteria", noCriteria: "No acceptance criteria defined.",
      depsH: "Dependencies", evidenceH: "Verification & evidence",
      addEvidence: "Record evidence", waiveBtn: "Waive verification",
      archiveBtn: "Archive", restoreBtn: "Restore", commentsH: "Comments",
      addCommentPh: "Write a comment…", addCommentBtn: "Add comment", historyH: "History",
      traceBtn: "Traceability", impactBtn: "Impact analysis", reasonL: "Reason", noteL: "Note (optional)",
      reasonReq: "Reason (required)",
      // Plan
      planScope: "Scope", wholeProject: "Whole project", criticalPathH: "Critical path",
      wavesH: "Parallel execution waves",
      parallelSafe: "Parallel-safe groups", noWaves: "No open tasks",
      kickoffH: "Kickoff", kickoffSub: "What you settle with your agent before anyone writes code.", kickoffReady: "ready",
      koMissing: "missing", koOptional: "optional",
      noRequirements: "No requirements yet.",
      "cov-uncovered": "no task", "cov-planned": "planned", "cov-implemented": "implemented", "cov-accepted": "accepted",
      course: "Course", "src-assignment": "Assignment", "src-rubric": "Rubric", "src-theory": "Theory",
      "src-practice": "Practice", "src-reference": "Reference",
      lanesH: "Work lanes", lanesSub: "How the open work splits into branches and agents under your orchestration profile. Nexo starts nothing.",
      laneLead: "Lead: your chat", laneNoBranch: "no branch", laneRound: "Round",
      // Specs
      bodyH: "Content", linksH: "Linked artifacts", revisionsH: "Revisions",
      proposeBtn: "Propose", approveBtn: "Approve", rejectBtn: "Reject", supersedeBtn: "Supersede",
      toDraftBtn: "Back to draft", supersededByL: "Superseded by (artifact ID)", privateL: "Private (exclude from default prompts)",
      // Prompts
      versionsH: "Versions", checkFreshBtn: "Check freshness", diffWithL: "Compare with", noDiff: "Text view",
      editVersionBtn: "Edit as new version", regenBtn: "New generated version", supersedeVerBtn: "Supersede",
      freshOk: "Fresh: prompt context matches current project state.",
      freshStale: "Stale context detected:", gapsH: "Gaps", blockingBadge: "Blocking",
      assumptionsH: "Assumptions", contextManifestH: "Context manifest", promptTextH: "Prompt text",
      acceptGapsL: "Accept unresolved blocking gaps (approve anyway)", intentL: "Intent / extra instructions",
      includeRepoL: "Inspect repository files",
      // Workflows
      contractH: "Current stage contract", gateH: "Stage gate",
      completeStageBtn: "Complete stage", failStageBtn: "Fail stage", reqInputBtn: "Request input",
      pauseBtn: "Pause", resumeBtn: "Resume", retryBtn: "Retry stage", rerunBtn: "Re-run stage…",
      skipStageBtn: "Skip stage", cancelRunBtn: "Cancel run", outputsL: "Link output artifacts to this stage",
      assignmentsH: "Worker assignments", addAssignBtn: "Add assignment", runLogH: "Run log",
      templateStagesH: "Template stages", needsL: "Needs", producesL: "Produces", evidenceReqL: "Evidence",
      approvalReqL: "User approval", forbiddenL: "Forbidden", onFailL: "On fail →",
      // Activity
      colBy: "By", colSummary: "Summary",
      noActivity: "No activity recorded yet.",
    },
    es: {
      "tab-overview": "Resumen", "tab-tasks": "Tareas", "tab-specs": "Especificación", "tab-execution": "Ejecución",
      summary: "General", sessions: "Sesiones", tools: "Herramientas", add: "Agregar", details: "Detalles", loading: "Cargando…",
      needsYou: "Te espera a vos", nothingWaits: "No hay nada esperándote.", inMotion: "En marcha", openBtn: "Abrir",
      checkedByNexo: "Comprobadas por Nexo", acceptedByYou: "Aceptadas sin comprobar", sourcesH: "Material de la materia",
      kickoffLeft: "Arranque: faltan definir {n}", toVerify: "Tareas por verificar: {n}", toVerifySub: "Terminadas, pero Nexo no corrió sus chequeos.",
      workflow1: "Flujo", "ms-closed": "cerrada", "ms-ready_to_close": "lista para cerrar", "ms-open": "abierta",
      "ps-active": "Activo", "ps-paused": "En pausa", "ps-completed": "Completado", "ps-archived": "Archivado",
      "sg-idea": "Idea", "sg-discovery": "Exploración", "sg-requirements": "Requisitos", "sg-design": "Diseño",
      "sg-implementation": "Implementación", "sg-verification": "Verificación", "sg-delivery": "Entrega",
      "sg-maintenance": "Mantenimiento", "sg-closed": "Cerrado",
      "col-planned": "Planificadas", "col-doing": "En curso", "col-review": "En revisión", "col-closed": "Cerradas",
      moveNext: "Pasar a", waivedBy: "Aceptada por vos sin comprobar", missingChecks: "Todavía necesita", parentL: "Parte de",
      noSessions: "Todavía no hay sesiones", noSessionsText: "Una sesión vincula una conversación con tu agente a lo que salió de ella.",
      noPrompts: "Todavía no hay prompts", noPromptsText: "Pedile a tu agente que prepare el prompt de implementación de una tarea.",
      approvedV: "v{n} aprobada", unapproved: "sin aprobar", showVersion: "Mostrar",
      noRuns: "Todavía no hay flujos", noRunsText: "Pedile a tu agente que inicie uno cuando el arranque esté listo.",
      noWavesText: "El plan muestra qué puede empezar, qué está bloqueado y cómo se reparte el trabajo.",
      moreActions: "Más…", riskL: "Riesgo", sizeL: "Tamaño", "lv-low": "bajo", "lv-medium": "medio", "lv-high": "alto",
      "lv-small": "chico", "lv-large": "grande", nothingHere: "No hay nada acá.", anyStatus: "Cualquier estado",
      sourceL: "Fuente", likelihoodL: "Probabilidad", impactL: "Impacto", mitigationL: "Mitigación", supersededBy: "Reemplazado por",
      privateShort: "privado", "by-all": "Todos", "by-user": "Vos", "by-agent": "Agente", "by-nexo": "Nexo",
      brand: "Nexo",
      projects: "Proyectos", overview: "Resumen", board: "Tablero", table: "Tabla", plan: "Plan",
      specs: "Especificación", prompts: "Prompts", workflows: "Flujos", activity: "Actividad",
      filters: "Filtros", theme: "Tema", reload: "Recargar", close: "Cerrar", search: "Buscar",
      searchPh: "Buscar tareas", actSearchPh: "Buscar en la actividad",
      specSearchPh: "Buscar", allProjects: "Todos los proyectos", pickProject: "Elegir proyecto",
      newProject: "Nuevo proyecto", editProject: "Editar proyecto", newTask: "Nueva tarea", editTask: "Editar tarea",
      newMilestone: "Nueva entrega", addArtifact: "Agregar artefacto", editArtifact: "Editar artefacto",
      genPrompt: "Generar prompt", startWorkflow: "Iniciar flujo", startSession: "Nueva sesión",
      contextPack: "Copiar contexto", copy: "Copiar", copied: "Copiado al portapapeles",
      notSetUp: "Espacio de proyectos no configurado",
      notSetUpText: "Esta bóveda todavía no tiene espacio de proyectos. Pedile a tu agente: \"configurá un proyecto para este repositorio\" (o ejecutá nexo work init).",
      noProjects: "Todavía no hay proyectos",
      noProjectsText: "Pedile a tu agente: \"configurá un proyecto para este repositorio\", o creá uno abajo.",
      noRes: "No se pudo cargar", saved: "Cambio aplicado",
      conflict: "El proyecto cambió desde que fue leído. Se recargaron los datos actuales; revisá e intentá de nuevo.",
      previewBtn: "Previsualizar", applyBtn: "Aplicar cambio", confirmApproveBtn: "Confirmar aprobación",
      cancelBtn: "Cancelar", previewPlanned: "Listo para aplicar (validación correcta)",
      previewRefused: "Rechazado por el servidor", gateUnmetTitle: "Compuerta de etapa no cumplida",
      gateMissing: "Falta para completar la etapa", gateSatisfied: "Cumplido",
      warningsH: "Avisos", userApprovalBanner: "Requiere aprobación del usuario",
      userApprovalNote: "Solo el usuario puede realizar esta acción. Confirmar envía la decisión con \"by\": \"user\".",
      badgeCaptured: "Capturada por Nexo", badgeClaim: "Declaración sin captura",
      "st-backlog": "Backlog", "st-ready": "Lista", "st-in_progress": "En curso", "st-blocked": "Bloqueada",
      "st-in_review": "En revisión", "st-verification": "Verificación", "st-done": "Hecha", "st-cancelled": "Cancelada",
      "pr-urgent": "Urgente", "pr-high": "Alta", "pr-medium": "Media", "pr-low": "Baja", "pr-none": "Sin prio",
      "vr-none": "sin verificar", "vr-pending": "por verificar", "vr-passed": "verificada", "vr-failed": "chequeo fallido", "vr-waived": "aceptada por vos",
      "fam-spec": "Requisitos", "fam-decision": "Decisiones",
      "fam-knowledge": "Conocimiento", "fam-risk": "Riesgos",
      "ast-draft": "Borrador", "ast-proposed": "Propuesto", "ast-approved": "Aprobado",
      "ast-superseded": "Reemplazado", "ast-rejected": "Rechazado",
      "pst-draft": "Borrador", "pst-generated": "Generado", "pst-edited": "Editado",
      "pst-approved": "Aprobado", "pst-executed": "Ejecutado", "pst-superseded": "Reemplazado",
      "rst-running": "En curso", "rst-waiting_approval": "Esperando aprobación", "rst-waiting_input": "Esperando datos",
      "rst-paused": "Pausado", "rst-failed": "Fallido", "rst-cancelled": "Cancelado", "rst-completed": "Completado",
      "sst-pending": "Pendiente", "sst-active": "Activa", "sst-waiting_approval": "Esp. aprobación",
      "sst-passed": "Aprobada", "sst-failed": "Fallida", "sst-skipped": "Omitida",
      openTasks: "Tareas abiertas", doneTasks: "Hechas",
      stage: "Etapa", status: "Estado", priority: "Prioridad", rigor: "Rigor",
      type: "Tipo", target: "Fecha objetivo", start: "Inicio", repository: "Repositorio", stack: "Stack",
      purpose: "Propósito", description: "Descripción", objectives: "Objetivos", instructions: "Instrucciones",
      milestonesH: "Entregas", noMilestones: "Todavía no hay entregas.", blockingReasons: "Impide cerrar",
      closeMilestone: "Cerrar entrega", reopenMilestone: "Reabrir", readyH: "Listas para empezar",
      blockedH: "Bloqueadas", overdueH: "Vencidas",
      moveTo: "Mover a…", waitsFor: "espera a", showMore: "Mostrar más ({n} restantes)",
      showArchived: "Mostrar archivadas", archivedBadge: "Archivada", groupBy: "Agrupar por", noGroup: "Sin agrupar",
      clearFilters: "Limpiar filtros", allL: "Todos", noneL: "(ninguno)", noTasksMatch: "Ninguna tarea coincide con los filtros.",
      colId: "ID", colTitle: "Título", colStatus: "Estado", colPriority: "Prioridad", colDue: "Vence",
      colMilestone: "Entrega", colVerif: "Verificación", colUpdated: "Actualizada",
      taskPanel: "Tarea", kind: "Clase", role: "Rol", assignee: "Asignado", milestone: "Entrega",
      due: "Fecha límite", estimate: "Estimación", actual: "Real", labels: "Etiquetas", paths: "Rutas propias",
      requirements: "Requisitos", checks: "Chequeos requeridos", linkedRun: "Flujo", linkedPrompt: "Prompt",
      criteriaH: "Criterios de aceptación", noCriteria: "Sin criterios de aceptación.",
      depsH: "Dependencias", evidenceH: "Verificación y evidencia",
      addEvidence: "Registrar evidencia", waiveBtn: "Eximir verificación",
      archiveBtn: "Archivar", restoreBtn: "Restaurar", commentsH: "Comentarios",
      addCommentPh: "Escribí un comentario…", addCommentBtn: "Comentar", historyH: "Historial",
      traceBtn: "Trazabilidad", impactBtn: "Impacto", reasonL: "Motivo", noteL: "Nota (opcional)",
      reasonReq: "Motivo (obligatorio)",
      planScope: "Alcance", wholeProject: "Todo el proyecto", criticalPathH: "Camino crítico",
      wavesH: "Olas de ejecución en paralelo",
      parallelSafe: "Grupos seguros en paralelo", noWaves: "No hay tareas abiertas",
      kickoffH: "Arranque", kickoffSub: "Lo que definís con tu agente antes de que alguien escriba código.", kickoffReady: "listo",
      "ko-assignment": "La consigna está identificada", "ko-course-rules": "Las reglas de la materia están registradas",
      "ko-brief": "El resumen del proyecto está aprobado", "ko-requirements": "Cada ítem de la consigna es un requisito aprobado",
      "ko-deliveries": "Las entregas tienen contenido", "ko-dod": "La definición de terminado está aprobada",
      "ko-test-strategy": "Cómo se prueba está aprobado", "ko-repository": "El código tiene su repositorio Git, fuera de la bóveda",
      "ko-questions": "No hay preguntas bloqueantes abiertas", "ko-worker-commits": "Está decidido si los workers pueden hacer commits en su rama",
      koMissing: "falta", koOptional: "opcional",
      noRequirements: "Todavía no hay requisitos.",
      "cov-uncovered": "sin tarea", "cov-planned": "planificado", "cov-implemented": "implementado", "cov-accepted": "aceptado",
      course: "Materia", "src-assignment": "Consigna", "src-rubric": "Rúbrica", "src-theory": "Teoría",
      "src-practice": "Práctica", "src-reference": "Referencia",
      lanesH: "Ramas de trabajo", lanesSub: "Cómo se reparte el trabajo abierto en ramas y agentes según tu perfil de orquestación. Nexo no inicia nada.",
      laneLead: "Principal: tu chat", laneNoBranch: "sin rama", laneRound: "Ronda",
      bodyH: "Contenido", linksH: "Artefactos vinculados", revisionsH: "Revisiones",
      proposeBtn: "Proponer", approveBtn: "Aprobar", rejectBtn: "Rechazar", supersedeBtn: "Reemplazar",
      toDraftBtn: "Volver a borrador", supersededByL: "Reemplazado por (ID de artefacto)", privateL: "Privado (excluir de prompts por defecto)",
      versionsH: "Versiones", checkFreshBtn: "Verificar vigencia", diffWithL: "Comparar con", noDiff: "Ver texto",
      editVersionBtn: "Editar como nueva versión", regenBtn: "Generar nueva versión", supersedeVerBtn: "Reemplazar",
      freshOk: "Vigente: el contexto del prompt coincide con el proyecto actual.",
      freshStale: "Contexto desactualizado:", gapsH: "Vacíos (gaps)", blockingBadge: "Bloqueante",
      assumptionsH: "Supuestos", contextManifestH: "Manifiesto de contexto", promptTextH: "Texto del prompt",
      acceptGapsL: "Aceptar vacíos bloqueantes sin resolver (aprobar igual)", intentL: "Intención / instrucciones extra",
      includeRepoL: "Inspeccionar archivos del repositorio",
      contractH: "Contrato de la etapa actual", gateH: "Compuerta de etapa",
      completeStageBtn: "Completar etapa", failStageBtn: "Fallar etapa", reqInputBtn: "Pedir datos",
      pauseBtn: "Pausar", resumeBtn: "Reanudar", retryBtn: "Reintentar etapa", rerunBtn: "Re-ejecutar etapa…",
      skipStageBtn: "Omitir etapa", cancelRunBtn: "Cancelar flujo", outputsL: "Vincular artefactos producidos a esta etapa",
      assignmentsH: "Asignaciones de trabajadores", addAssignBtn: "Agregar asignación", runLogH: "Registro del flujo",
      templateStagesH: "Etapas de la plantilla", needsL: "Requiere", producesL: "Produce", evidenceReqL: "Evidencia",
      approvalReqL: "Aprobación del usuario", forbiddenL: "Prohibido", onFailL: "Si falla →",
      colBy: "Por", colSummary: "Resumen",
      noActivity: "Todavía no hay actividad registrada.",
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
    plus: "M12 5v14M5 12h14",
    x: "M6 6l12 12M18 6L6 18",
    check: "M5 12l5 5L20 7",
    reload: "M20.5 12a8.5 8.5 0 1 1-2.6-6.1M20.5 3.4v5.2h-5.2",
    search: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M20 20l-4-4",
    filter: "M4 5h16l-6 7v6l-4-2v-4z",
    theme: "M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4M12 7.5a4.5 4.5 0 1 0 0 9a4.5 4.5 0 1 0 0-9",
    arrow: "M5 12h14M13 6l6 6-6 6",
    copy: "M9 9h10v11H9zM5 15H4V4h11v1",
  };
  function icon(name) {
    const svg = s("svg", { viewBox: "0 0 24 24", class: "i", "aria-hidden": "true" });
    svg.append(s("path", { d: ICONS[name] || ICONS.plus }));
    return svg;
  }

  const RAIL_PATHS = {
    context: "M7 3h9v11H7zM7 6H4v11h9v-3M9.5 6.5h4M9.5 9.5h4",
    projects: "M3 4h7v6H3zM12 4h5v6h-5zM3 12h5v5H3zM10 12h7v5h-7z",
    overview: "M3 4h14v12H3zM3 8h14M8 8v8",
    board: "M3 4h4v12H3zM8.5 4h4v9h-4zM14 4h3v11h-3z",
    table: "M3 4h14v12H3zM3 8h14M3 12h14M8 4v12",
    plan: "M3 5h8M3 10h11M3 15h9M13 3l4 2-4 2",
    specs: "M5 3h8l3 3v11H5zM13 3v3h3M7.5 9.5h6M7.5 13h6",
    prompts: "M3 4h14v12H3zM6 8l3 2.5L6 13M10.5 13H14",
    workflows: "M3 10h3.5l2-4 3 8 2-4H17",
    activity: "M3.5 10a6.5 6.5 0 1 0 2-4.6M3.5 3.5v3h3M10 6.5V10l2.5 1.5",
    filter: "M3.5 5h13l-5 6v5l-3-1.5V11z",
    theme: "M10 2.5v1.5M10 16v1.5M2.5 10H4M16 10h1.5M4.7 4.7l1 1M14.3 14.3l1 1M4.7 15.3l1-1M14.3 5.7l1-1M10 6.5a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7",
  };
  function railIcon(name) {
    const svg = s("svg", { viewBox: "0 0 20 20", "aria-hidden": "true" });
    svg.append(s("path", { d: RAIL_PATHS[name] || RAIL_PATHS.projects }));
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
  const splitList = (txt) => String(txt || "").split(/[\n,]+/).map((x) => x.trim()).filter(Boolean);
  const splitLines = (txt) => String(txt || "").split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
  const fmtWhen = (iso) => (iso ? String(iso).replace("T", " ").replace(/Z$/, "") : "—");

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

  // ---------------------------------------------------------------- application state
  // four tabs, each with its parts in the segmented control
  const TABS = { overview: ["summary", "requirements", "activity"], tasks: ["board", "table", "plan"], specs: ["specs"], execution: ["workflows", "prompts", "sessions"] };
  const tabOf = (view) => Object.keys(TABS).find((tab) => TABS[tab].includes(view)) || null;
  const FAMILIES = ["spec", "decision", "knowledge", "risk"];
  const COLUMNS = [["planned", ["backlog", "ready"]], ["doing", ["in_progress", "blocked"]], ["review", ["in_review", "verification"]], ["closed", ["done", "cancelled"]]];
  const GROUPS = [["status", "status"], ["priority", "priority"], ["milestone", "milestone"], ["role", "role"], ["verification", "colVerif"]];
  // a tone is a dot: ok settled, amber waits for someone, bad wrong, on active now, none nothing to say
  const STATUS_TONE = { done: "ok", in_progress: "on", blocked: "bad", in_review: "amber", verification: "amber" };
  const VERIF_TONE = { passed: "ok", failed: "bad", pending: "amber" };
  const ART_TONE = { approved: "ok", proposed: "amber", rejected: "bad" };
  const ARTIFACT_TRANSITIONS = {
    draft: ["proposed", "approved", "rejected"],
    proposed: ["draft", "approved", "rejected"],
    approved: ["proposed", "superseded"],
    rejected: ["draft"],
    superseded: [],
  };
  const PROJECT_STAGES = ["idea", "discovery", "requirements", "design", "implementation", "verification", "delivery", "maintenance", "closed"];
  const PROJECT_STATUSES = ["active", "paused", "completed", "archived"];
  const PROJECT_TYPES = ["software", "research", "academic", "infrastructure", "automation", "personal", "other"];
  const TASK_KINDS = ["feature", "bug", "chore", "research", "docs", "test", "spike", "design", "other"];
  const EVIDENCE_KINDS = ["test", "build", "lint", "typecheck", "scope", "review", "security", "performance", "manual", "other"];
  const EVIDENCE_STATUSES = ["passed", "failed", "skipped", "not_applicable", "needs_infra", "not_run"];
  const RIGORS = ["light", "standard", "rigorous"];
  const RISKS = ["low", "medium", "high"];
  const SIZES = ["small", "medium", "large"];
  const SESSION_KINDS = ["ideation", "implementation", "review"];
  const RUNTIMES = ["claude-code", "codex", "gemini", "opencode", "cursor", "orca", "manual", "other"];

  const BOARD_CHUNK = 60;
  const TABLE_CHUNK = 100;
  const ACT_CHUNK = 120;

  const st = {
    state: null,          // /api/state
    pid: session.get("nexo-work-pid") || null,
    proj: null,           // /api/project
    revision: null,
    view: tabOf(session.get("nexo-work-view")) || session.get("nexo-work-view") === "projects" ? session.get("nexo-work-view") : session.get("nexo-work-pid") ? "summary" : "projects",
    last: {},             // the part last seen of each tab
    pinOpen: {},
    side: false,
    // filters shared by Board & Table
    flt: { statuses: [], priorities: [], role: "", assignee: "", milestone: "", label: "", verifs: [] },
    query: "",
    colLimits: {},
    // table settings
    sortBy: "priority",
    sortDir: "asc",
    groupBy: "",
    showArchived: false,
    tableLimit: TABLE_CHUNK,
    // task side panel
    selTask: null,
    taskDetail: null,
    taskTrace: null,
    taskImpact: null,
    dragTaskId: null,
    // plan view
    planData: null,
    planRun: "",
    // specs view
    specFam: "",
    specStatus: "",
    specQuery: "",
    selSpec: null,
    specDetail: null,
    specImpact: null,
    // prompts view
    selPrompt: null,
    selPromptVer: null,
    promptData: null,
    promptDiffFrom: "",
    promptDiffData: null,
    promptFresh: null,
    // workflows view
    selRun: null,
    runDetail: null,
    // activity view
    activity: null,
    actQuery: "",
    actBy: "",
    actLimit: ACT_CHUNK,
  };

  const app = document.getElementById("app");
  const dialog = document.getElementById("dialog");
  const els = {};
  let loadSeq = 0;

  // ---------------------------------------------------------------- badges & helpers
  const taskStates = () => (st.state && st.state.task_states) || ["backlog", "ready", "in_progress", "blocked", "in_review", "verification", "done", "cancelled"];
  const priorities = () => (st.state && st.state.priorities) || ["urgent", "high", "medium", "low", "none"];
  const transitionsOf = (status) => ((st.state && st.state.transitions && st.state.transitions[status]) || []);
  const familyOf = (kind) => ((st.state && st.state.artifact_kinds && st.state.artifact_kinds[kind]) || "knowledge");
  const taskById = (id) => ((st.proj && st.proj.tasks) || []).find((x) => x.id === id) || null;


  let toastTimer = null;
  function toast(msg, kind, list) {
    document.querySelectorAll(".toast").forEach((n) => n.remove());
    const items = (list || []).filter(Boolean);
    const el = h("div", { class: "toast brk" + (kind ? " " + kind : ""), role: kind === "bad" ? "alert" : "status" },
      h("span", null, msg),
      items.length ? h("ul", null, items.map((w) => h("li", null, w))) : null);
    document.body.append(el);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.remove(), kind === "bad" || items.length ? 8000 : 2800);
  }

  function fatal(msg) {
    const el = document.getElementById("loading");
    el.hidden = false;
    el.textContent = `${t("noRes")}: ${msg}`;
  }

  const rowKV = (k, v, cls) => (v == null || v === "" ? null
    : h("div", null, h("span", { class: "k" }, k), h("span", { class: "v" + (cls ? " " + cls : "") }, v)));
  const field = (label, control) => h("label", { class: "fld" }, h("span", null, label), control);

  // ---------------------------------------------------------------- data loading
  async function loadAll(keepSub) {
    const my = ++loadSeq;
    const state = await call("/api/state");
    if (my !== loadSeq) return;
    if (state.ok === false) return fatal(state.error || t("noRes"));
    st.state = state;
    if (!state.set_up) {
      st.pid = null; st.proj = null; st.revision = null;
      renderAll();
      return;
    }
    const knownIds = (state.projects || []).filter((p) => !p.error).map((p) => p.id);
    if (st.pid && !knownIds.includes(st.pid)) {
      st.pid = null; st.proj = null; st.revision = null;
      session.set("nexo-work-pid", "");
    }
    if (!st.pid && st.view !== "projects" && knownIds.length === 1) {
      st.pid = knownIds[0];
      session.set("nexo-work-pid", st.pid);
    }
    if (!st.pid) {
      st.view = "projects";
      renderAll();
      return;
    }
    await reloadProject(keepSub);
  }

  async function reloadProject(keepSub) {
    if (!st.pid) { renderAll(); return; }
    const res = await call("/api/project", { op: { project: st.pid } });
    if (res.ok === false) {
      toast(res.error || t("noRes"), "bad");
      st.pid = null; st.proj = null; st.view = "projects";
      renderAll();
      return;
    }
    st.proj = res;
    st.revision = res.revision;
    if (!keepSub) {
      st.planData = null; st.activity = null;
    }
    const followups = [];
    if (st.selTask) {
      if ((res.tasks || []).some((x) => x.id === st.selTask)) followups.push(loadTaskDetail(st.selTask, true));
      else { st.selTask = null; st.taskDetail = null; }
    }
    if (st.view === "plan") followups.push(loadPlan(true));
    if (st.view === "activity") followups.push(loadActivity(true));
    if (st.view === "specs") {
      const arts = res.artifacts || [];
      if (st.selSpec && arts.some((a) => a.id === st.selSpec)) followups.push(loadSpecDetail(st.selSpec, true));
      else if (arts.length) { st.selSpec = arts[0].id; followups.push(loadSpecDetail(st.selSpec, true)); }
      else { st.selSpec = null; st.specDetail = null; }
    }
    if (st.view === "prompts") {
      const ps = res.prompts || [];
      const cur = ps.find((p) => p.id === st.selPrompt) || ps[0] || null;
      if (cur) {
        st.selPrompt = cur.id;
        const vers = cur.versions || [];
        if (!vers.some((v) => v.n === st.selPromptVer)) st.selPromptVer = vers.length ? vers[vers.length - 1].n : null;
        if (st.selPromptVer) followups.push(loadPromptVersion(cur.id, st.selPromptVer, true));
      } else {
        st.selPrompt = null; st.selPromptVer = null; st.promptData = null;
      }
    }
    if (st.view === "workflows") {
      const rs = res.run_details || [];
      const cur = rs.find((r) => r.id === st.selRun) || rs[0] || null;
      if (cur) { st.selRun = cur.id; followups.push(loadRunDetail(cur.id, true)); }
      else { st.selRun = null; st.runDetail = null; }
    }
    await Promise.all(followups);
    renderAll();
  }

  async function selectProject(pid, nextView) {
    if (!pid) {
      st.pid = null; st.proj = null; st.revision = null; st.selTask = null; st.taskDetail = null;
      st.view = "projects";
      session.set("nexo-work-pid", "");
      session.set("nexo-work-view", "projects");
      renderAll();
      return;
    }
    const changed = st.pid !== pid;
    st.pid = pid;
    session.set("nexo-work-pid", pid);
    if (changed) {
      st.selTask = null; st.taskDetail = null; st.selSpec = null; st.specDetail = null;
      st.selPrompt = null; st.promptData = null; st.selRun = null; st.runDetail = null;
      st.planData = null; st.activity = null; st.colLimits = {}; st.tableLimit = TABLE_CHUNK;
    }
    st.view = nextView || (st.view === "projects" ? "summary" : st.view);
    session.set("nexo-work-view", st.view);
    await reloadProject(false);
  }

  async function setView(v) {
    if (v !== "projects" && !st.pid) return;
    st.view = v;
    if (tabOf(v)) st.last[tabOf(v)] = v;
    session.set("nexo-work-view", v);
    if (v === "plan" && !st.planData) await loadPlan(true);
    if (v === "activity" && !st.activity) await loadActivity(true);
    if (v === "specs" && st.proj) {
      const arts = st.proj.artifacts || [];
      if (!st.selSpec && arts.length) st.selSpec = arts[0].id;
      if (st.selSpec && (!st.specDetail || st.specDetail.item.id !== st.selSpec)) await loadSpecDetail(st.selSpec, true);
    }
    if (v === "prompts" && st.proj) {
      const ps = st.proj.prompts || [];
      if (!st.selPrompt && ps.length) {
        st.selPrompt = ps[0].id;
        const vers = ps[0].versions || [];
        st.selPromptVer = vers.length ? vers[vers.length - 1].n : null;
      }
      if (st.selPrompt && st.selPromptVer && (!st.promptData || st.promptData.prompt !== st.selPrompt || st.promptData.version !== st.selPromptVer)) {
        await loadPromptVersion(st.selPrompt, st.selPromptVer, true);
      }
    }
    if (v === "workflows" && st.proj) {
      const rs = st.proj.run_details || [];
      if (!st.selRun && rs.length) st.selRun = rs[0].id;
      if (st.selRun && (!st.runDetail || st.runDetail.item.id !== st.selRun)) await loadRunDetail(st.selRun, true);
    }
    renderAll();
  }

  async function loadTaskDetail(tid, quiet) {
    const res = await call("/api/get", { op: { project: st.pid, id: tid } });
    if (res.ok === false) { if (!quiet) toast(res.error, "bad"); return; }
    st.selTask = tid;
    st.taskDetail = res;
    if (!quiet) { st.taskTrace = null; st.taskImpact = null; renderAll(); }
  }

  async function loadPlan(quiet) {
    const op = { project: st.pid };
    if (st.planRun) op.run = st.planRun;
    const res = await call("/api/plan", { op });
    if (res.ok === false) { if (!quiet) toast(res.error, "bad"); return; }
    st.planData = res;
    const split = await call("/api/lanes", { op });
    st.lanes = split.ok === false ? { error: split.error } : split;
    if (!quiet) renderAll();
  }

  async function loadSpecDetail(aid, quiet) {
    const res = await call("/api/get", { op: { project: st.pid, id: aid } });
    if (res.ok === false) { if (!quiet) toast(res.error, "bad"); return; }
    st.selSpec = aid;
    st.specDetail = res;
    st.specImpact = null;
    if (!quiet) renderAll();
  }

  async function loadPromptVersion(pid, ver, quiet) {
    const op = { project: st.pid, id: pid };
    if (ver != null) op.version = Number(ver);
    const res = await call("/api/prompt", { op });
    if (res.ok === false) { if (!quiet) toast(res.error, "bad"); return; }
    st.selPrompt = pid;
    st.selPromptVer = res.version;
    st.promptData = res;
    st.promptDiffData = null;
    st.promptFresh = null;
    if (!quiet) renderAll();
  }

  async function loadRunDetail(rid, quiet) {
    const res = await call("/api/get", { op: { project: st.pid, id: rid } });
    if (res.ok === false) { if (!quiet) toast(res.error, "bad"); return; }
    st.selRun = rid;
    st.runDetail = res;
    if (!quiet) renderAll();
  }

  async function loadActivity(quiet) {
    const res = await call("/api/activity", { op: { project: st.pid, limit: 500 } });
    if (res.ok === false) { if (!quiet) toast(res.error, "bad"); return; }
    st.activity = res.events || [];
    if (!quiet) renderAll();
  }

  // ---------------------------------------------------------------- unified Preview -> Apply Change Dialog
  function isConflict(msg) {
    return /changed since it was read/i.test(String(msg || ""));
  }

  function renderPreviewBox(box, res) {
    box.replaceChildren();
    box.hidden = false;
    if (res.ok === false) {
      box.append(h("div", { class: "msg err" }, h("b", null, t("previewRefused")), String(res.error || t("noRes"))));
      return false;
    }
    const runRes = (res.runs && res.runs[0]) || null;
    const gate = res.gate || (runRes && runRes.gate) || null;
    const unmet = res.status === "gate_unmet" || res.gate_unmet || (runRes && runRes.status === "gate_unmet");
    if (unmet) {
      const missing = (gate && gate.missing) || [];
      const sat = (gate && gate.satisfied) || [];
      box.append(
        h("div", { class: "msg err" },
          h("b", null, t("gateUnmetTitle")),
          h("div", null, (runRes && runRes.next) || res.next || ""),
          missing.length ? h("div", { class: "h3" }, t("gateMissing")) : null,
          missing.length ? h("ul", null, missing.map((m) => h("li", null, m))) : null,
          sat.length ? h("div", { class: "h3" }, t("gateSatisfied")) : null,
          sat.length ? h("ul", null, sat.map((m) => h("li", null, m))) : null));
      return false;
    }

    const details = [];
    if (res.action) details.push(`${res.action} · ${res.status || "planned"}`);
    if (res.created && res.created.length) details.push(`+ ${res.created.join(", ")}`);
    if (res.moved && res.moved.length) details.push(...res.moved.map((m) => `${m.task}: ${m.from} → ${m.to}`));
    if (res.unblocked && res.unblocked.length) details.push(`Unblocked: ${res.unblocked.join(", ")}`);
    if (res.changed && res.changed.length) details.push(`Fields: ${res.changed.join(", ")}`);
    if (runRes) {
      details.push(`Run ${runRes.run}: ${runRes.op} → ${runRes.status || ""}${runRes.next_stage ? " (next: " + runRes.next_stage + ")" : ""}`);
      if (runRes.next) details.push(runRes.next);
    }
    if (res.prompt) {
      details.push(`${res.prompt.id}@v${res.prompt.version} (${res.prompt.chars} chars, ${(res.prompt.gaps || []).length} gaps)`);
    }

    box.append(h("div", { class: "msg ok" },
      h("b", null, t("previewPlanned")),
      details.length ? h("ul", null, details.map((d) => h("li", null, d))) : null));

    if (gate && ((gate.satisfied && gate.satisfied.length) || (gate.missing && gate.missing.length))) {
      box.append(h("div", { class: "msg" },
        h("b", null, `${t("gateH")} (${gate.stage})`),
        gate.satisfied && gate.satisfied.length ? h("ul", null, gate.satisfied.map((x) => h("li", null, `✓ ${x}`))) : null,
        gate.missing && gate.missing.length ? h("ul", null, gate.missing.map((x) => h("li", null, `✗ ${x}`))) : null));
    }

    if (res.prompt && ((res.prompt.gaps && res.prompt.gaps.length) || (res.prompt.warnings && res.prompt.warnings.length))) {
      const p = res.prompt;
      if (p.gaps && p.gaps.length) {
        box.append(h("div", { class: "msg warn" },
          h("b", null, t("gapsH")),
          h("ul", null, p.gaps.map((g) => h("li", null, `${g.blocking ? "[" + t("blockingBadge") + "] " : ""}${g.text}`)))));
      }
      if (p.warnings && p.warnings.length) {
        box.append(h("div", { class: "msg warn" }, h("b", null, t("warningsH")), h("ul", null, p.warnings.map((w) => h("li", null, w)))));
      }
    }

    const warnings = res.warnings || [];
    if (warnings.length) {
      box.append(h("div", { class: "msg warn" }, h("b", null, t("warningsH")), h("ul", null, warnings.map((w) => h("li", null, w)))));
    }
    return true;
  }

  function openChangeDialog(cfg) {
    // cfg: { title, subtitle?, userApproval?, buildFields?: (invalidate) => Node, buildOp: () => object, autoPreview?, onApplied? }
    let previewedOp = null;
    let busy = false;
    const pvBox = h("div", { class: "pv-box", hidden: true });
    const previewBtn = h("button", { class: "act", type: "button" }, t("previewBtn"));
    const applyBtn = h("button", { class: "act primary", type: "button", disabled: true },
      cfg.userApproval ? t("confirmApproveBtn") : t("applyBtn"));
    const cancelBtn = h("button", { class: "act", type: "button", onclick: () => dialog.close() }, t("cancelBtn"));

    function syncButtons() {
      const ready = Boolean(previewedOp);
      applyBtn.disabled = !ready;
      previewBtn.className = ready ? "act" : "act primary";
      applyBtn.className = ready ? "act primary" : "act";
    }

    function invalidate() {
      if (previewedOp) {
        previewedOp = null;
        syncButtons();
      }
    }

    async function doPreview() {
      if (busy) return;
      let rawOp;
      try {
        rawOp = cfg.buildOp();
      } catch (err) {
        pvBox.hidden = false;
        pvBox.replaceChildren(h("div", { class: "msg err" }, String(err.message || err)));
        applyBtn.disabled = true;
        return;
      }
      const op = Object.assign({}, rawOp, { by: "user" });
      const isCreate = op.action === "project.create";
      const body = { op };
      if (!isCreate) {
        body.project = st.pid;
        body.expected = st.revision;
      }
      busy = true;
      previewBtn.disabled = true;
      applyBtn.disabled = true;
      const res = await call("/api/change", body);
      busy = false;
      previewBtn.disabled = false;
      if (res.ok === false && isConflict(res.error)) {
        await reloadProject(true);
        toast(t("conflict"), "bad");
      }
      const canApply = renderPreviewBox(pvBox, res);
      previewedOp = canApply ? op : null;
      syncButtons();
    }

    async function doApply() {
      if (busy || !previewedOp) return;
      const isCreate = previewedOp.action === "project.create";
      const body = { op: previewedOp, yes: true };
      if (!isCreate) {
        body.project = st.pid;
        body.expected = st.revision;
      }
      busy = true;
      previewBtn.disabled = true;
      applyBtn.disabled = true;
      const res = await call("/api/change", body);
      busy = false;
      previewBtn.disabled = false;
      if (res.ok === false) {
        if (isConflict(res.error)) {
          dialog.close();
          await reloadProject(true);
          toast(t("conflict"), "bad");
          return;
        }
        renderPreviewBox(pvBox, res);
        return;
      }
      dialog.close();
      toast(t("saved"), res.warnings && res.warnings.length ? "warn" : "", res.warnings);
      if (isCreate || previewedOp.action === "project.update") {
        if (isCreate && res.project) {
          st.pid = res.project;
          session.set("nexo-work-pid", st.pid);
          st.view = "overview";
          session.set("nexo-work-view", "overview");
        }
        await loadAll(true);
      } else {
        await reloadProject(true);
      }
      if (cfg.onApplied) await cfg.onApplied(res);
    }

    previewBtn.addEventListener("click", doPreview);
    applyBtn.addEventListener("click", doApply);

    const fieldsNode = cfg.buildFields ? cfg.buildFields(invalidate) : null;
    const form = h("form", {
      class: "form brk",
      oninput: invalidate,
      onchange: invalidate,
      onsubmit: (ev) => {
        ev.preventDefault();
        if (previewedOp && !applyBtn.disabled) doApply();
        else doPreview();
      },
    },
    h("h2", null, cfg.title),
    cfg.userApproval ? h("div", { class: "msg warn" }, h("b", null, t("userApprovalBanner")), t("userApprovalNote")) : null,
    cfg.subtitle ? h("p", { class: "text-2" }, cfg.subtitle) : null,
    fieldsNode,
    pvBox,
    h("div", { class: "acciones" }, cancelBtn, previewBtn, applyBtn));
    syncButtons();

    dialog.replaceChildren(form);
    dialog.showModal();
    const firstInput = form.querySelector("input, select, textarea");
    if (firstInput) firstInput.focus();
    else previewBtn.focus();
    if (cfg.autoPreview) doPreview();
  }
  dialog.addEventListener("close", () => dialog.replaceChildren());

  // ---------------------------------------------------------------- common action dialogs
  function openProjectForm(existing) {
    const isEdit = Boolean(existing);
    const idInp = h("input", { type: "text", required: true, placeholder: "notes-api", pattern: "[a-z0-9][a-z0-9-]{0,47}" });
    const nameInp = h("input", { type: "text", required: true, value: existing ? existing.name : "" });
    const typeSel = h("select", null, PROJECT_TYPES.map((x) => h("option", { value: x, selected: existing && existing.type === x }, x)));
    const stageSel = h("select", null, PROJECT_STAGES.map((x) => h("option", { value: x, selected: (existing ? existing.stage : "implementation") === x }, x)));
    const statusSel = h("select", null, PROJECT_STATUSES.map((x) => h("option", { value: x, selected: (existing ? existing.status : "active") === x }, x)));
    const prioSel = h("select", null, priorities().map((x) => h("option", { value: x, selected: (existing ? existing.priority : "medium") === x }, t("pr-" + x))));
    const rigorSel = h("select", null, RIGORS.map((x) => h("option", { value: x, selected: (existing ? existing.rigor : "standard") === x }, x)));
    const startInp = h("input", { type: "date", value: (existing && existing.start) || "" });
    const targetInp = h("input", { type: "date", value: (existing && existing.target) || "" });
    const repoInp = h("input", { type: "text", placeholder: "/abs/path/to/repo", value: (existing && existing.repository) || "" });
    const stackInp = h("input", { type: "text", placeholder: "python, sqlite", value: ((existing && existing.stack) || []).join(", ") });
    const purposeInp = h("textarea", null, (existing && existing.purpose) || "");
    const descInp = h("textarea", null, (existing && existing.description) || "");
    const objInp = h("textarea", { placeholder: "One objective per line" }, ((existing && existing.objectives) || []).join("\n"));
    const instrInp = h("textarea", null, (existing && existing.instructions) || "");

    openChangeDialog({
      title: isEdit ? t("editProject") : t("newProject"),
      buildFields: () => h("div", { class: "msgs" },
        !isEdit ? h("div", { class: "two" }, field("ID", idInp), field("Name", nameInp)) : field("Name", nameInp),
        h("div", { class: "three" }, field(t("type"), typeSel), field(t("stage"), stageSel), field(t("status"), statusSel)),
        h("div", { class: "two" }, field(t("priority"), prioSel), field(t("rigor"), rigorSel)),
        h("div", { class: "two" }, field(t("start"), startInp), field(t("target"), targetInp)),
        h("div", { class: "two" }, field(t("repository"), repoInp), field(t("stack"), stackInp)),
        field(t("purpose"), purposeInp),
        field(t("description"), descInp),
        field(t("objectives"), objInp),
        field(t("instructions"), instrInp)),
      buildOp: () => {
        const op = {
          action: isEdit ? "project.update" : "project.create",
          name: nameInp.value.trim(),
          type: typeSel.value,
          stage: stageSel.value,
          status: statusSel.value,
          priority: prioSel.value,
          rigor: rigorSel.value,
          start: startInp.value || null,
          target: targetInp.value || null,
          repository: repoInp.value.trim() || null,
          stack: splitList(stackInp.value),
          purpose: purposeInp.value.trim(),
          description: descInp.value.trim(),
          objectives: splitLines(objInp.value),
          instructions: instrInp.value.trim(),
        };
        if (!isEdit) op.id = idInp.value.trim();
        return op;
      },
    });
  }

  function openTaskForm(existing) {
    const isEdit = Boolean(existing);
    const roles = (st.state && st.state.roles) || [];
    const milestones = (st.proj && st.proj.milestones) || [];
    const titleInp = h("input", { type: "text", required: true, value: existing ? existing.title : "" });
    const descInp = h("textarea", null, (existing && existing.description) || "");
    const statusSel = h("select", null, ["backlog", "ready"].map((sKey) => h("option", { value: sKey, selected: sKey === "backlog" }, t("st-" + sKey))));
    const prioSel = h("select", null, priorities().map((p) => h("option", { value: p, selected: (existing ? existing.priority : "medium") === p }, t("pr-" + p))));
    const kindSel = h("select", null, TASK_KINDS.map((k) => h("option", { value: k, selected: (existing ? existing.kind : "feature") === k }, k)));
    const roleSel = h("select", null, h("option", { value: "" }, t("noneL")), roles.map((r) => h("option", { value: r.id, selected: existing && existing.role === r.id }, `${r.id} — ${r.name}`)));
    const assigneeInp = h("input", { type: "text", value: (existing && existing.assignee) || "" });
    const msSel = h("select", null, h("option", { value: "" }, t("noneL")), milestones.map((m) => h("option", { value: m.id, selected: existing && existing.milestone === m.id }, `${m.id} · ${m.title}`)));
    const dueInp = h("input", { type: "date", value: (existing && existing.due) || "" });
    const estInp = h("input", { type: "number", min: "0", step: "0.5", value: existing && existing.estimate != null ? existing.estimate : "" });
    const labelsInp = h("input", { type: "text", placeholder: "bug, api", value: ((existing && existing.labels) || []).join(", ") });
    const depsInp = h("input", { type: "text", placeholder: "T-1, T-2", value: ((existing && existing.depends_on) || []).join(", ") });
    const reqsInp = h("input", { type: "text", placeholder: "REQ-1", value: ((existing && existing.requirements) || []).join(", ") });
    const checksInp = h("input", { type: "text", placeholder: "test, scope", value: ((existing && existing.checks) || []).join(", ") });
    const pathsInp = h("textarea", { placeholder: "src/module.py\ntests/test_module.py" }, ((existing && existing.paths) || []).join("\n"));
    const accInp = h("textarea", { placeholder: "One acceptance criterion per line" }, ((existing && existing.acceptance) || []).map((c) => c.text).join("\n"));

    openChangeDialog({
      title: isEdit ? `${t("editTask")} · ${existing.id}` : t("newTask"),
      buildFields: () => h("div", { class: "msgs" },
        field(t("colTitle"), titleInp),
        field(t("description"), descInp),
        h("div", { class: isEdit ? "two" : "three" },
          !isEdit ? field(t("status"), statusSel) : null,
          field(t("priority"), prioSel),
          field(t("kind"), kindSel)),
        h("div", { class: "two" }, field(t("role"), roleSel), field(t("assignee"), assigneeInp)),
        h("div", { class: "three" }, field(t("milestone"), msSel), field(t("due"), dueInp), field(t("estimate"), estInp)),
        h("div", { class: "two" }, field(t("labels"), labelsInp), field(t("depsH"), depsInp)),
        h("div", { class: "two" }, field(t("requirements"), reqsInp), field(t("checks"), checksInp)),
        field(t("paths"), pathsInp),
        field(t("criteriaH"), accInp)),
      buildOp: () => {
        const op = {
          action: isEdit ? "task.update" : "task.add",
          title: titleInp.value.trim(),
          description: descInp.value.trim(),
          priority: prioSel.value,
          kind: kindSel.value,
          role: roleSel.value || null,
          assignee: assigneeInp.value.trim() || null,
          milestone: msSel.value || null,
          due: dueInp.value || null,
          estimate: estInp.value === "" ? null : Number(estInp.value),
          labels: splitList(labelsInp.value),
          depends_on: splitList(depsInp.value),
          requirements: splitList(reqsInp.value),
          checks: splitList(checksInp.value),
          paths: splitList(pathsInp.value),
          acceptance: splitLines(accInp.value),
        };
        if (isEdit) op.id = existing.id;
        else op.status = statusSel.value;
        return op;
      },
      onApplied: async (res) => {
        const created = !isEdit && res.created && res.created[0];
        if (created) await loadTaskDetail(created, false);
      },
    });
  }

  function openMoveTaskDialog(task, toStatus) {
    const needsReason = toStatus === "blocked" || task.status === "done" || task.status === "cancelled";
    const reasonInp = h("input", { type: "text", required: needsReason, placeholder: needsReason ? t("reasonReq") : t("noteL") });
    openChangeDialog({
      title: `${task.id} · ${t("st-" + task.status)} → ${t("st-" + toStatus)}`,
      subtitle: task.title,
      autoPreview: !needsReason,
      buildFields: () => field(needsReason ? t("reasonReq") : t("reasonL"), reasonInp),
      buildOp: () => {
        const op = { action: "task.move", id: task.id, to: toStatus };
        if (reasonInp.value.trim()) op.reason = reasonInp.value.trim();
        return op;
      },
    });
  }

  async function openContextPackDialog() {
    if (!st.pid) return;
    const res = await call("/api/context", { op: { project: st.pid } });
    if (res.ok === false) return toast(res.error || t("noRes"), "bad");
    const pre = h("pre", { class: "pre-body" }, res.text || "");
    const copyBtn = h("button", {
      class: "act primary",
      type: "button",
      onclick: () => copyText(res.text || ""),
    }, icon("copy"), t("copy"));
    const box = h("div", { class: "form brk" },
      h("h2", null, `${t("contextPack")} · ${st.pid}`),
      pre,
      h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: () => dialog.close() }, t("close")), copyBtn));
    dialog.replaceChildren(box);
    dialog.showModal();
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      toast(t("copied"));
    } catch (e) {
      const ta = h("textarea", { value: text });
      document.body.append(ta);
      ta.select();
      try { document.execCommand("copy"); toast(t("copied")); } catch (err) { toast(String(err), "bad"); }
      ta.remove();
    }
  }

  // ---------------------------------------------------------------- shell (rail + top bar + side + stage + pin)
  function buildShell() {
    app.replaceChildren();
    els.rail = h("nav", { class: "rail brk", "aria-label": t("tools") });
    els.top = h("header", { class: "top brk" });
    els.bar = h("div", { class: "scale", role: "group" });
    els.side = h("aside", { class: "side", "aria-label": t("filters"), hidden: true });
    els.stage = h("main", { class: "stage" });
    els.pin = h("aside", { class: "pin brk", "aria-live": "polite", hidden: true });
    app.append(els.stage, els.rail, els.top, els.bar, els.side, els.pin);
  }

  function railBtn(iconName, label, active, onclick, disabled, pip) {
    return h("button", {
      class: "ic" + (active ? " brk" : ""),
      type: "button",
      disabled: Boolean(disabled),
      "aria-label": label,
      "aria-pressed": String(Boolean(active)),
      onclick,
    }, railIcon(iconName), pip ? h("span", { class: "pip" }) : null, h("span", { class: "tip" }, label));
  }

  const canFilter = () => Boolean(st.pid && st.proj && (st.view === "board" || st.view === "table"));
  const toggleSide = () => { st.side = !st.side; renderAll(); };

  function renderChrome() {
    const hasProj = Boolean(st.pid && st.proj);
    const approvals = (hasProj && st.proj.approvals) || [];
    const waits = { overview: approvals.length > 0, specs: approvals.some((a) => a.artifact), execution: approvals.some((a) => a.prompt || a.run) };

    put(els.rail,
      railBtn("projects", t("projects"), st.view === "projects", () => setView("projects"), false, false),
      hasProj ? h("hr", { class: "s" }) : null,
      hasProj ? railBtn("filter", t("filters"), st.side && canFilter(), canFilter() ? toggleSide : () => { st.side = true; setView("board"); }, false, hasActiveFilters()) : null,
      hasProj ? h("hr", { class: "s" }) : null,
      hasProj ? railBtn("context", t("contextPack"), false, openContextPackDialog, false, false) : null,
      h("div", { class: "grow" }),
      h("hr"),
      railBtn("theme", t("theme"), false, toggleTheme, false, false));

    const projects = (st.state.projects || []).filter((p) => !p.error);
    const picker = h("select", {
      class: "proj-pick",
      "aria-label": t("pickProject"),
      onchange: (ev) => selectProject(ev.target.value || null),
    },
    h("option", { value: "", selected: !st.pid }, t("allProjects")),
    projects.map((p) => h("option", { value: p.id, selected: st.pid === p.id }, p.name)));

    const cur = tabOf(st.view);
    const tabs = hasProj ? Object.keys(TABS).map((tab) => h("button", {
      type: "button",
      "aria-current": cur === tab ? "page" : null,
      onclick: () => setView(st.last[tab] || TABS[tab][0]),
    }, t("tab-" + tab), waits[tab] ? h("span", { class: "dot amber", title: t("needsYou") }) : null)) : [];

    const sq = (name, label, onclick, cls) => h("button", { class: "sq" + (cls ? " " + cls : ""), type: "button", title: label, "aria-label": label, onclick }, icon(name));
    const reloadBtn = sq("reload", t("reload"), async () => { reloadBtn.classList.add("girando"); await loadAll(true); });

    put(els.top,
      h("button", { class: "brand", type: "button", "aria-label": t("projects"), onclick: () => setView("projects") }, mark(), t("brand")),
      h("nav", { class: "nav", "aria-label": t("projects") }, tabs),
      h("div", { class: "meta" },
        projects.length ? picker : null,
        canFilter() ? sq("filter", t("filters"), toggleSide, "only-narrow") : null,
        hasProj ? sq("copy", t("contextPack"), openContextPackDialog, "only-narrow") : null,
        sq("theme", t("theme"), toggleTheme, "only-narrow"),
        reloadBtn));
    renderBar(hasProj);
  }

  // the segmented control under the top bar: the parts of the current tab, and the one thing you can add there
  function renderBar(hasProj) {
    const seg = (label, on, onclick, n) => h("button", { type: "button", "aria-pressed": String(Boolean(on)), onclick }, label, n ? h("span", { class: "n" }, String(n)) : null);
    const adder = (label, onclick) => [h("span", { class: "sep" }), h("button", { type: "button", "aria-label": label, onclick }, icon("plus"), h("span", { class: "addl" }, label))];
    const d = st.proj || {};
    let parts = [];
    if (st.view === "projects" || !hasProj) {
      parts = [h("button", { type: "button", onclick: () => openProjectForm(null) }, icon("plus"), t("newProject"))];
    } else if (st.view === "specs") {
      const arts = d.artifacts || [];
      parts = ["", ...FAMILIES].map((fam) => seg(t(fam ? "fam-" + fam : "allL"), st.specFam === fam, () => { st.specFam = fam; pickSpec(); },
        fam ? arts.filter((a) => familyOf(a.kind) === fam).length : 0));
      parts.push(...adder(t("add"), () => openArtifactForm(null)));
    } else {
      const counts = { requirements: (d.coverage || {}).total, workflows: (d.runs || []).length, prompts: (d.prompts || []).length, sessions: (d.sessions || []).length };
      parts = TABS[tabOf(st.view)].map((v) => seg(t(v), st.view === v, () => setView(v), counts[v]));
      const add1 = {
        board: [t("newTask"), () => openTaskForm(null)], table: [t("newTask"), () => openTaskForm(null)],
        workflows: [t("startWorkflow"), openStartWorkflowDialog], prompts: [t("genPrompt"), () => openPromptGenerateDialog(null)],
        sessions: [t("startSession"), openSessionDialog],
      }[st.view];
      if (add1) parts.push(...adder(...add1));
    }
    put(els.bar, parts);
  }

  function renderAll() {
    document.getElementById("loading").hidden = true;
    app.hidden = false;
    if (!st.state || !st.state.set_up) {
      renderNotSetUp();
      return;
    }
    if (!els.stage || !els.stage.isConnected) buildShell();
    const showSide = st.side && canFilter();
    const showPin = Boolean(st.selTask && st.taskDetail && st.pid && st.view !== "projects");
    app.className = "app" + (showSide ? " side-open" : "") + (showPin ? " pin-open" : "");
    renderChrome();
    renderFiltersSide(showSide);
    renderTaskPin(showPin);
    renderStage();
  }

  function renderNotSetUp() {
    els.stage = null;
    app.className = "app solo";
    app.replaceChildren(
      h("div", { class: "welcome brk" },
        h("div", { class: "brand" }, mark(), t("brand")),
        h("h1", null, t("notSetUp")),
        h("p", null, t("notSetUpText")),
        h("div", { class: "acciones" },
          h("button", { class: "act", type: "button", onclick: () => loadAll(false) }, icon("reload"), t("reload")),
          h("button", { class: "act", type: "button", onclick: toggleTheme }, icon("theme"), t("theme")))));
  }

  const VIEWS = {
    summary: (v) => renderSummaryView(v), requirements: (v) => renderRequirementsView(v), activity: (v) => renderActivityView(v),
    board: (v) => renderBoardView(v), table: (v) => renderTableView(v), plan: (v) => renderPlanView(v), specs: (v) => renderSpecsView(v),
    workflows: (v) => renderWorkflowsView(v), prompts: (v) => renderPromptsView(v), sessions: (v) => renderSessionsView(v),
  };

  function renderStage() {
    const ae = document.activeElement;
    const skey = ae && els.stage && els.stage.contains(ae) && ae.dataset ? ae.dataset.searchKey : null;
    const s0 = skey ? ae.selectionStart : null;
    const s1 = skey ? ae.selectionEnd : null;
    const key = st.pid + "/" + st.view;
    const old = els.stage.dataset.key === key ? [...els.stage.querySelectorAll(".scroll, .in, .tbl-wrap, .bcol-body")].map((e) => e.scrollTop) : [];
    const view = h("div", { class: "view" });
    if (st.view === "projects" || !st.pid || !st.proj) renderProjectsView(view);
    else (VIEWS[st.view] || VIEWS.summary)(view);
    els.stage.replaceChildren(view);
    els.stage.dataset.key = key;
    if (old.length) els.stage.querySelectorAll(".scroll, .in, .tbl-wrap, .bcol-body").forEach((e, n) => { if (old[n]) e.scrollTop = old[n]; });
    if (skey) {
      const next = els.stage.querySelector(`[data-search-key="${skey}"]`);
      if (next) {
        next.focus();
        try { if (s0 != null) next.setSelectionRange(s0, s1); } catch (e) { /* ignore */ }
      }
    }
  }

  // ---------------------------------------------------------------- View 1: Projects
  function gauge(done, total) {
    const n = 24, on = total ? Math.round((done / total) * n) : 0;
    return h("div", { class: "gauge" },
      h("span", { class: "t", "aria-hidden": "true" }, Array.from({ length: n }, (_, k) => h("i", { class: k < on ? "" : "off" }))),
      h("span", null, `${total ? Math.round((done / total) * 100) : 0}%`));
  }
  function ticks(done, total) {
    if (!total) return null;
    const n = Math.min(total, 16), on = Math.round((done / total) * n);
    return h("span", { class: "ticks", "aria-hidden": "true" }, Array.from({ length: n }, (_, k) => h("i", { class: k < on ? "" : "off" })));
  }
  const projTone = (status) => ({ completed: "ok", active: "on" }[status || "active"] || "");

  function renderProjectsView(view) {
    const projects = st.state.projects || [];
    const scroll = h("div", { class: "scroll" });
    view.append(scroll);
    if (!projects.length) {
      scroll.append(h("div", { class: "empty" }, h("b", null, t("noProjects")), t("noProjectsText")));
      return;
    }
    scroll.append(h("div", { class: "grid-cards" }, projects.map((p) => {
      if (p.error) return h("div", { class: "pcard brk" }, h("b", null, p.id), h("div", { class: "msg err" }, p.error));
      const counts = p.tasks || {};
      const done = counts.done || 0;
      const total = Object.entries(counts).reduce((acc, [k, n]) => (k === "cancelled" ? acc : acc + n), 0);
      return h("button", { class: "pcard brk", type: "button", onclick: () => selectProject(p.id, "summary") },
        h("div", { class: "pcard-hd" },
          h("div", { class: "proj-nm" }, p.name),
          h("span", { class: "chip " + projTone(p.status) }, t("ps-" + (p.status || "active")))),
        gauge(done, total),
        h("div", { class: "rows" },
          rowKV(t("openTasks"), String(p.open ?? 0)),
          rowKV(t("target"), p.target)));
    })));
  }

  // ---------------------------------------------------------------- View 2: Overview
  function openApprovalDialog(appr) {
    if (appr.run) {
      openRunApprovalDialog(appr.run, appr.stage, "run.approve");
    } else if (appr.artifact) {
      openArtifactStatusDialog({ id: appr.artifact, kind: appr.kind, status: "proposed" }, "approved");
    } else if (appr.prompt) {
      const p = (st.proj.prompts || []).find((x) => x.id === appr.prompt);
      const v = p && (p.versions || []).find((x) => x.n === appr.version);
      openPromptApproveDialog(appr.prompt, appr.version, (v && v.gaps) || []);
    }
  }

  function taskLinkChip(tid) {
    const tk = taskById(tid);
    return h("button", {
      class: "tlink",
      type: "button",
      title: tk ? tk.title : tid,
      onclick: () => loadTaskDetail(tid, false),
    }, h("b", null, tid), tk ? tk.title.slice(0, 44) + (tk.title.length > 44 ? "…" : "") : null);
  }
  const dot = (tone) => h("span", { class: "dot" + (tone ? " " + tone : "") });
  const mark1 = (tone, label) => h("span", { class: "st" }, dot(tone), label);
  function taskItem(tid) {
    const tk = taskById(tid);
    if (!tk) return null;
    return h("button", { class: "item" + (st.selTask === tid ? " sel" : ""), type: "button", onclick: () => loadTaskDetail(tid, false) },
      dot(STATUS_TONE[tk.status]), h("span", { class: "id" }, tid), h("span", { class: "nm" }, tk.title), h("span", { class: "end" }, t("st-" + tk.status)));
  }

  function renderSummaryView(view) {
    const d = st.proj;
    const p = d.project;
    const prog = d.progress || { tasks: 0, done: 0, by_status: {} };
    const cov = d.coverage || { total: 0, counts: {} };
    const milestones = d.milestones || [];
    const live = (d.tasks || []).filter((x) => !x.archived);
    const doneWith = (v) => live.filter((x) => x.status === "done" && x.verification === v).length;

    // left: the project in six facts, its progress, and the rest of the record folded away
    const facts = h("div", null,
      h("div", { class: "card brk" },
        h("span", { class: "chip " + projTone(p.status) }, t("ps-" + (p.status || "active"))),
        h("h2", { class: "proj-nm" }, p.name),
        h("div", { class: "rows" },
          rowKV(t("stage"), t("sg-" + p.stage)),
          rowKV(t("requirements"), cov.total ? `${cov.counts.accepted || 0} / ${cov.total}` : null),
          rowKV(t("milestonesH"), milestones.length ? `${milestones.filter((m) => m.status === "closed").length} / ${milestones.length}` : null),
          rowKV(t("target"), p.target))),
      h("div", { class: "card brk" },
        gauge(prog.done, prog.tasks),
        h("div", { class: "rows" },
          rowKV(t("doneTasks"), `${prog.done} / ${prog.tasks}`),
          rowKV(t("checkedByNexo"), String(doneWith("passed"))),
          rowKV(t("acceptedByYou"), String(doneWith("waived"))))),
      h("details", { class: "card brk" },
        h("summary", { class: "h3" }, t("details")),
        p.description ? h("p", { class: "text-2" }, p.description) : null,
        h("div", { class: "rows" },
          rowKV(t("course"), p.course && p.course.split("/").pop()),
          rowKV(t("repository"), p.repository && p.repository.split("/").pop()),
          (p.stack && p.stack.length) ? rowKV(t("stack"), p.stack.join(", ")) : null,
          rowKV(t("type"), p.type),
          rowKV(t("rigor"), p.rigor),
          rowKV(t("priority"), t("pr-" + (p.priority || "medium"))),
          rowKV(t("start"), p.start)),
        p.purpose ? [h("div", { class: "h3" }, t("purpose")), h("p", { class: "text-2" }, p.purpose)] : null,
        (p.objectives && p.objectives.length) ? [h("div", { class: "h3" }, t("objectives")), h("ul", { class: "bul" }, p.objectives.map((o) => h("li", null, o)))] : null,
        (p.sources && p.sources.length) ? [h("div", { class: "h3" }, t("sourcesH")), h("ul", { class: "bul" }, p.sources.map((x) => h("li", null, `${t("src-" + x.role)}: ${x.path.split("/").pop()}`)))] : null,
        p.instructions ? [h("div", { class: "h3" }, t("instructions")), h("pre", { class: "pre-body" }, p.instructions)] : null,
        h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: () => openProjectForm(p) }, t("editProject")))));

    // right: what waits for the user, what is moving, the deliveries
    const row = (tone, id, title, sub, ...end) => h("div", { class: "item" }, dot(tone), id ? h("span", { class: "id" }, id) : null,
      h("span", { class: "nm" }, title, sub ? h("small", null, sub) : null), h("span", { class: "end" }, end));
    const btn = (label, onclick, primary) => h("button", { class: "act" + (primary ? " primary" : ""), type: "button", onclick }, label);
    const needs = (d.approvals || []).map((a) => {
      const approve = btn(t("approveBtn"), () => openApprovalDialog(a), true);
      if (a.run) return row("amber", a.run, `${t("workflow1")} · ${a.stage}`, null, btn(t("openBtn"), () => { st.selRun = a.run; st.runDetail = null; setView("workflows"); }), approve);
      if (a.artifact) {
        const art = (d.artifacts || []).find((x) => x.id === a.artifact);
        return row("amber", a.artifact, art ? art.title : a.kind, null, btn(t("openBtn"), () => { st.selSpec = a.artifact; st.specFam = ""; setView("specs"); }), approve);
      }
      const pr = (d.prompts || []).find((x) => x.id === a.prompt);
      return row("amber", a.prompt, pr ? pr.title : "", `v${a.version}`, btn(t("openBtn"), () => { st.selPrompt = a.prompt; st.selPromptVer = a.version; setView("prompts"); }), approve);
    });
    const ko = d.kickoff || { ready: true, items: [] };
    const missing = ko.items.filter((i) => i.state === "missing").length;
    if (!ko.ready && p.status === "active") needs.push(row("amber", null, t("kickoffLeft", { n: missing }), t("kickoffSub"), btn(t("openBtn"), () => setView("requirements"))));
    for (const tid of d.overdue || []) { const tk = taskById(tid); needs.push(row("bad", tid, tk ? tk.title : "", `${t("overdueH")} · ${tk ? tk.due || "" : ""}`, btn(t("openBtn"), () => loadTaskDetail(tid, false)))); }
    const claimed = [...new Set([...(d.unverified_claims || []), ...(d.awaiting_verification || [])])].filter(taskById);
    if (claimed.length) needs.push(row("amber", null, t("toVerify", { n: claimed.length }), t("toVerifySub"), btn(t("openBtn"), () => { clearFilterState(); st.flt.statuses = ["in_review", "verification"]; setView("table"); })));

    const inMotion = [...(d.runs || []).filter((r) => !["cancelled", "completed"].includes(r.state)).map((r) => h("button", {
      class: "item", type: "button", onclick: () => { st.selRun = r.id; st.runDetail = null; setView("workflows"); },
    }, dot("on"), h("span", { class: "id" }, r.id), h("span", { class: "nm" }, r.title), h("span", { class: "end" }, ticks(r.progress[0], r.progress[1]), r.stage || t("rst-" + r.state)))),
    ...live.filter((x) => ["in_progress", "blocked"].includes(x.status)).map((x) => taskItem(x.id)),
    ...(d.ready || []).filter((tid) => !["in_progress", "blocked"].includes((taskById(tid) || {}).status)).slice(0, 5).map(taskItem)].filter(Boolean);

    const toggle = (m, key, x, flag) => h("label", { class: "check" },
      h("input", {
        type: "checkbox", checked: Boolean(x[flag]),
        onchange: (ev) => {
          ev.target.checked = Boolean(x[flag]);
          openChangeDialog({ title: `${m.id} · ${m.title}`, subtitle: x.text, autoPreview: true, buildOp: () => ({ action: "milestone.update", id: m.id, [key]: x.id, [flag]: !x[flag] }) });
        },
      }), h("span", null, x.text));
    const delivery = (m) => {
      const mp = m.progress || { tasks: 0, done: 0, blocking: [], state: m.status };
      const closed = m.status === "closed";
      const state = closed ? "closed" : mp.state === "ready_to_close" ? "ready_to_close" : "open";
      return h("details", null,
        h("summary", { class: "item" }, dot({ closed: "ok", ready_to_close: "amber" }[state]),
          h("span", { class: "id" }, m.id), h("span", { class: "nm" }, m.title, h("small", null, [m.target, t("ms-" + state)].filter(Boolean).join(" · "))),
          h("span", { class: "end" }, ticks(mp.done, mp.tasks), mp.tasks ? `${mp.done}/${mp.tasks}` : null)),
        h("div", { class: "inside" },
          (m.deliverables || []).map((x) => toggle(m, "deliverable", x, "done")),
          (m.criteria || []).map((x) => toggle(m, "criterion", x, "met")),
          (!closed && mp.blocking && mp.blocking.length) ? h("div", { class: "muted" }, `${t("blockingReasons")}: ${mp.blocking.join("; ")}`) : null,
          h("div", { class: "acciones" }, closed
            ? h("button", { class: "act", type: "button", onclick: () => openMilestoneReopenDialog(m) }, t("reopenMilestone"))
            : h("button", { class: "act" + (state === "ready_to_close" ? " primary" : ""), type: "button", onclick: () => openMilestoneCloseDialog(m) }, t("closeMilestone")))));
    };
    const main = h("div", null,
      h("section", null, h("div", { class: "h2" }, t("needsYou")),
        needs.length ? h("div", { class: "list" }, needs) : h("div", { class: "quiet" }, dot("ok"), t("nothingWaits"))),
      inMotion.length ? h("section", null, h("div", { class: "h2" }, t("inMotion")), h("div", { class: "list" }, inMotion)) : null,
      h("section", null, h("div", { class: "h2" }, t("milestonesH"), h("button", { class: "mini", type: "button", onclick: openMilestoneAddDialog }, icon("plus"), t("add"))),
        milestones.length ? h("div", { class: "list" }, milestones.map(delivery)) : h("div", { class: "quiet" }, t("noMilestones"))));
    view.append(h("div", { class: "scroll" }, h("div", { class: "sum" }, facts, main)));
  }

  // what has to be delivered and what was settled before starting
  function renderRequirementsView(view) {
    const d = st.proj;
    const ko = d.kickoff || { ready: true, items: [] };
    const koTitle = (i) => (STR[LANG] && STR[LANG]["ko-" + i.id]) || i.title;
    const cov = d.coverage || { requirements: [], total: 0, counts: {} };
    const tone = { uncovered: "amber", implemented: "on", accepted: "ok" };
    const rank = { uncovered: 0, planned: 1, implemented: 2, accepted: 3 };
    const rows = cov.requirements.slice().sort((a, b) => rank[a.state] - rank[b.state]);
    const openSpec = (id) => { st.selSpec = id; st.specFam = ""; setView("specs"); };
    const body = h("div", { class: "scroll" });
    if (ko.items.length) body.append(h("details", { class: "list center", open: !ko.ready && d.project.status === "active" },
      h("summary", { class: "item" }, dot(ko.ready ? "ok" : "amber"), h("span", { class: "nm" }, t("kickoffH"), h("small", null, t("kickoffSub"))),
        h("span", { class: "end" }, ko.ready ? t("kickoffReady") : `${ko.items.filter((i) => i.state === "done").length} / ${ko.items.length}`)),
      ko.items.map((i) => h("div", { class: "item" }, dot(i.state === "done" ? "ok" : i.required ? "amber" : ""),
        h("span", { class: "nm" }, koTitle(i), i.state !== "done" && (i.ask || i.detail) ? h("small", null, [i.ask, i.detail].filter(Boolean).join(" ")) : null),
        i.state === "done" ? null : h("span", { class: "end" }, t(i.required ? "koMissing" : "koOptional"))))));
    body.append(rows.length ? h("div", { class: "list center" }, rows.map((r) => h("div", { class: "item" }, dot(tone[r.state]),
      h("span", { class: "id" }, r.id),
      h("button", { class: "nm item-link", type: "button", onclick: () => openSpec(r.id) }, r.title, r.source ? h("small", null, r.source) : null),
      h("span", { class: "end" },
        r.tasks.slice(0, 3).map((tid) => h("button", { class: "mini", type: "button", title: (taskById(tid) || {}).title, onclick: () => loadTaskDetail(tid, false) }, tid)),
        r.tasks.length > 3 ? `+${r.tasks.length - 3}` : null,
        h("span", { class: "hide-narrow" }, t("cov-" + r.state))))))
      : h("div", { class: "empty" }, t("noRequirements")));
    view.append(body);
  }

  function renderSessionsView(view) {
    const rows = (st.proj.sessions || []).slice().reverse();
    view.append(h("div", { class: "scroll" }, rows.length ? h("div", { class: "list center" }, rows.map((x) => h("div", { class: "item" },
      dot(x.state === "open" ? "on" : ""), h("span", { class: "id" }, x.id),
      h("span", { class: "nm" }, x.title, h("small", null, [x.kind, x.runtime, x.prompt && `${x.prompt}@v${x.version || "?"}`, x.summary].filter(Boolean).join(" · "))),
      h("span", { class: "end" }, x.task ? h("button", { class: "mini", type: "button", onclick: () => loadTaskDetail(x.task, false) }, x.task) : null, x.state))))
      : h("div", { class: "empty" }, h("b", null, t("noSessions")), t("noSessionsText"))));
  }

  function openMilestoneAddDialog() {
    const titleInp = h("input", { type: "text", required: true });
    const targetInp = h("input", { type: "date" });
    const descInp = h("textarea");
    const critInp = h("textarea", { placeholder: "One criterion per line" });
    const delivInp = h("textarea", { placeholder: "One deliverable per line" });
    openChangeDialog({
      title: t("newMilestone"),
      buildFields: () => h("div", { class: "msgs" },
        h("div", { class: "two" }, field(t("colTitle"), titleInp), field(t("target"), targetInp)),
        field(t("description"), descInp),
        field(t("criteriaH"), critInp),
        field("Deliverables", delivInp)),
      buildOp: () => ({
        action: "milestone.add",
        title: titleInp.value.trim(),
        target: targetInp.value || null,
        description: descInp.value.trim(),
        criteria: splitLines(critInp.value),
        deliverables: splitLines(delivInp.value),
      }),
    });
  }

  function openMilestoneCloseDialog(m) {
    openChangeDialog({
      title: `${t("closeMilestone")} · ${m.id}`,
      subtitle: m.title,
      userApproval: true,
      autoPreview: true,
      buildOp: () => ({ action: "milestone.update", id: m.id, close: true }),
    });
  }

  function openMilestoneReopenDialog(m) {
    const reasonInp = h("input", { type: "text", required: true });
    openChangeDialog({
      title: `${t("reopenMilestone")} · ${m.id}`,
      buildFields: () => field(t("reasonReq"), reasonInp),
      buildOp: () => ({ action: "milestone.update", id: m.id, reopen: true, reason: reasonInp.value.trim() }),
    });
  }

  function openSessionDialog() {
    const kindSel = h("select", null, SESSION_KINDS.map((k) => h("option", { value: k }, k)));
    const rtSel = h("select", null, RUNTIMES.map((r) => h("option", { value: r, selected: r === "orca" }, r)));
    const titleInp = h("input", { type: "text" });
    const tasks = (st.proj && st.proj.tasks) || [];
    const taskSel = h("select", null, h("option", { value: "" }, t("noneL")), tasks.map((tk) => h("option", { value: tk.id }, `${tk.id} · ${tk.title}`)));
    const prompts = (st.proj && st.proj.prompts) || [];
    const promptSel = h("select", null, h("option", { value: "" }, t("noneL")), prompts.map((pr) => h("option", { value: pr.id }, `${pr.id} · ${pr.title}${pr.approved ? " (approved v" + pr.approved + ")" : ""}`)));
    openChangeDialog({
      title: t("startSession"),
      buildFields: () => h("div", { class: "msgs" },
        h("div", { class: "two" }, field(t("kind"), kindSel), field("Runtime", rtSel)),
        field(t("colTitle"), titleInp),
        h("div", { class: "two" }, field(t("taskPanel"), taskSel), field(t("linkedPrompt"), promptSel))),
      buildOp: () => {
        const op = { action: "session.start", kind: kindSel.value, runtime: rtSel.value };
        if (titleInp.value.trim()) op.title = titleInp.value.trim();
        if (taskSel.value) op.task = taskSel.value;
        if (promptSel.value) op.prompt = promptSel.value;
        return op;
      },
    });
  }

  // ---------------------------------------------------------------- Filters (Board & Table)
  function toggleArr(arr, v) {
    const idx = arr.indexOf(v);
    if (idx >= 0) arr.splice(idx, 1);
    else arr.push(v);
  }
  function hasActiveFilters() {
    const f = st.flt;
    return Boolean(f.statuses.length || f.priorities.length || f.role || f.assignee || f.milestone || f.label || f.verifs.length || st.query);
  }
  function clearFilterState() {
    st.flt = { statuses: [], priorities: [], role: "", assignee: "", milestone: "", label: "", verifs: [] };
    st.query = "";
  }
  function clearAllFilters() {
    clearFilterState();
    renderAll();
  }
  function filteredTasks(includeArchived) {
    const rows = (st.proj && st.proj.tasks) || [];
    const f = st.flt;
    const q = fold(st.query);
    return rows.filter((r) => {
      if (!includeArchived && r.archived) return false;
      if (f.statuses.length && !f.statuses.includes(r.status)) return false;
      if (f.priorities.length && !f.priorities.includes(r.priority)) return false;
      if (f.role && (r.role || "") !== f.role) return false;
      if (f.assignee && (r.assignee || "") !== f.assignee) return false;
      if (f.milestone && (f.milestone === "__none__" ? Boolean(r.milestone) : r.milestone !== f.milestone)) return false;
      if (f.label && !(r.labels || []).includes(f.label)) return false;
      if (f.verifs.length && !f.verifs.includes(r.verification)) return false;
      if (q) {
        const hay = fold([r.id, r.title, r.role, r.assignee, r.milestone, (r.labels || []).join(" "), (r.paths || []).join(" ")].join(" "));
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function renderFiltersSide(show) {
    els.side.hidden = !show;
    if (!show || !st.proj) { els.side.replaceChildren(); return; }
    const tasks = st.proj.tasks || [];
    const uniq = (list) => Array.from(new Set(list.filter(Boolean))).sort();
    const f = st.flt;
    const had = document.activeElement === els.search;
    const at = had ? els.search.selectionStart : 0;
    const sInput = h("input", {
      type: "search", value: st.query, placeholder: t("searchPh"), "aria-label": t("search"),
      oninput: (ev) => { st.query = ev.target.value; renderStage(); },
    });
    els.search = sInput;
    const chips = (label, arr, keys, prefix) => [h("div", { class: "h3" }, label), h("div", { class: "chips" }, keys.map((k) => h("button", {
      class: "fchip", type: "button", "aria-pressed": String(arr.includes(k)), onclick: () => { toggleArr(arr, k); renderAll(); },
    }, t(prefix + k))))];
    const pick = (label, key, opts) => (opts.length ? field(label, h("select", { onchange: (ev) => { f[key] = ev.target.value; renderAll(); } },
      h("option", { value: "", selected: !f[key] }, t("allL")), opts.map(([v, l]) => h("option", { value: v, selected: f[key] === v }, l)))) : null);
    const same = (list) => list.map((x) => [x, x]);
    els.side.replaceChildren(h("div", { class: "card brk" },
      h("button", { class: "hide", type: "button", title: t("close"), "aria-label": t("close"), onclick: toggleSide }, icon("x")),
      h("div", { class: "search" }, icon("search"), sInput, h("kbd", null, "/")),
      chips(t("status"), f.statuses, taskStates(), "st-"),
      chips(t("priority"), f.priorities, priorities(), "pr-"),
      chips(t("colVerif"), f.verifs, ["none", "pending", "passed", "failed", "waived"], "vr-"),
      pick(t("milestone"), "milestone", (st.proj.milestones || []).map((m) => [m.id, `${m.id} · ${m.title}`]).concat((st.proj.milestones || []).length ? [["__none__", t("noneL")]] : [])),
      pick(t("role"), "role", same(uniq(tasks.map((x) => x.role)))),
      pick(t("assignee"), "assignee", same(uniq(tasks.map((x) => x.assignee)))),
      pick(t("labels"), "label", same(uniq(tasks.flatMap((x) => x.labels || [])))),
      st.view === "table" ? field(t("groupBy"), h("select", { onchange: (ev) => { st.groupBy = ev.target.value; renderStage(); } },
        h("option", { value: "", selected: !st.groupBy }, t("noGroup")),
        GROUPS.map(([g, label]) => h("option", { value: g, selected: st.groupBy === g }, t(label))))) : null,
      st.view === "table" ? h("label", { class: "check" },
        h("input", { type: "checkbox", checked: st.showArchived, onchange: (ev) => { st.showArchived = ev.target.checked; renderStage(); } }), t("showArchived")) : null,
      hasActiveFilters() ? h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: clearAllFilters }, t("clearFilters"))) : null));
    if (had) { sInput.focus(); sInput.setSelectionRange(at, at); }
  }


  // ---------------------------------------------------------------- View 3: Board (Kanban)
  function renderBoardCard(tk) {
    const late = ["urgent", "high"].includes(tk.priority) && !["done", "cancelled"].includes(tk.status);
    const waits = (tk.waiting_for || []).length && !["done", "cancelled"].includes(tk.status);
    const note = tk.status === "blocked" ? mark1("bad", t("st-blocked"))
      : tk.verification === "failed" ? mark1("bad", t("vr-failed"))
        : waits ? mark1("", `${t("waitsFor")} ${tk.waiting_for.join(", ")}`)
          : tk.verification === "passed" ? mark1("ok", t("vr-passed")) : null;
    const card = h("button", {
      class: `tcard${st.selTask === tk.id ? " sel" : ""}${tk.status === "cancelled" ? " off" : ""}`,
      type: "button",
      draggable: "true",
      onclick: () => loadTaskDetail(tk.id, false),
    },
    h("span", { class: "tt" }, tk.title),
    h("span", { class: "mt" }, tk.id, tk.milestone ? h("span", null, tk.milestone) : null,
      late ? h("span", { class: "text-2" }, t("pr-" + tk.priority)) : null,
      tk.due && tk.status !== "done" ? h("span", null, tk.due) : null, note));

    card.addEventListener("dragstart", (ev) => {
      st.dragTaskId = tk.id;
      ev.dataTransfer.setData("text/plain", tk.id);
      ev.dataTransfer.effectAllowed = "move";
      setTimeout(() => card.classList.add("dragging"), 0);
    });
    card.addEventListener("dragend", () => {
      st.dragTaskId = null;
      card.classList.remove("dragging");
      document.querySelectorAll(".bcol.over").forEach((c) => c.classList.remove("over"));
    });
    return card;
  }

  function renderBoardView(view) {
    const rows = filteredTasks(false);
    const board = h("div", { class: "board" });
    for (const [name, states] of COLUMNS) {
      const list = states.flatMap((sKey) => rows.filter((r) => r.status === sKey));
      const limit = st.colLimits[name] || BOARD_CHUNK;
      const col = h("section", { class: "bcol" + (list.length ? "" : " none"), "aria-label": t("col-" + name) },
        h("div", { class: "bcol-hd" }, t("col-" + name), h("span", null, String(list.length))),
        h("div", { class: "bcol-body" },
          list.slice(0, limit).map(renderBoardCard),
          list.length > limit ? h("button", { class: "act", type: "button", onclick: () => { st.colLimits[name] = limit + 100; renderStage(); } },
            t("showMore", { n: list.length - limit })) : null));

      col.addEventListener("dragover", (ev) => {
        if (!st.dragTaskId) return;
        ev.preventDefault();
        ev.dataTransfer.dropEffect = "move";
        col.classList.add("over");
      });
      col.addEventListener("dragleave", (ev) => {
        if (!col.contains(ev.relatedTarget)) col.classList.remove("over");
      });
      col.addEventListener("drop", (ev) => {
        if (!st.dragTaskId) return;
        ev.preventDefault();
        col.classList.remove("over");
        const tk = taskById(st.dragTaskId);
        st.dragTaskId = null;
        if (!tk || states.includes(tk.status)) return;
        // the first state of the column the task may move to; if none, the server explains why
        openMoveTaskDialog(tk, states.find((x) => transitionsOf(tk.status).includes(x)) || states[0]);
      });
      board.append(col);
    }
    view.append(board);
  }

  // ---------------------------------------------------------------- View 4: Table
  const PRIO_RANK = { urgent: 0, high: 1, medium: 2, low: 3, none: 4 };
  const VERIF_RANK = { failed: 0, pending: 1, none: 2, waived: 3, passed: 4 };

  function sortTasks(rows) {
    const states = taskStates();
    const dir = st.sortDir === "desc" ? -1 : 1;
    const key = st.sortBy;
    return rows.slice().sort((a, b) => {
      let cmp = 0;
      if (key === "id") cmp = numId(a.id) - numId(b.id);
      else if (key === "title") cmp = fold(a.title).localeCompare(fold(b.title));
      else if (key === "status") cmp = states.indexOf(a.status) - states.indexOf(b.status);
      else if (key === "priority") cmp = (PRIO_RANK[a.priority] ?? 9) - (PRIO_RANK[b.priority] ?? 9);
      else if (key === "due") cmp = (a.due || "9999").localeCompare(b.due || "9999");
      else if (key === "milestone") cmp = (a.milestone || "zzzz").localeCompare(b.milestone || "zzzz");
      else if (key === "role") cmp = (a.role || "zzzz").localeCompare(b.role || "zzzz");
      else if (key === "verification") cmp = (VERIF_RANK[a.verification] ?? 9) - (VERIF_RANK[b.verification] ?? 9);
      else if (key === "updated") cmp = (a.updated || "").localeCompare(b.updated || "");
      return (cmp || (numId(a.id) - numId(b.id))) * dir;
    });
  }

  function renderTableView(view) {
    const filtered = sortTasks(filteredTasks(st.showArchived));
    if (!filtered.length) {
      view.append(h("div", { class: "empty" }, t("noTasksMatch"),
        hasActiveFilters() ? h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: clearAllFilters }, t("clearFilters"))) : null));
      return;
    }
    const cols = [["id", t("colId")], ["title", t("colTitle")], ["status", t("colStatus")], ["priority", t("colPriority")],
      ["milestone", t("colMilestone")], ["due", t("colDue")], ["verification", t("colVerif")]];
    const thead = h("thead", null, h("tr", null, cols.map(([k, label]) => {
      const active = st.sortBy === k;
      return h("th", { "aria-sort": active ? (st.sortDir === "asc" ? "ascending" : "descending") : "none" },
        h("button", {
          type: "button",
          onclick: () => {
            if (active) st.sortDir = st.sortDir === "asc" ? "desc" : "asc";
            else { st.sortBy = k; st.sortDir = "asc"; }
            renderStage();
          },
        }, label + (active ? (st.sortDir === "asc" ? " ↑" : " ↓") : "")));
    })));
    const makeRow = (r) => h("tr", {
      class: "row-click" + (st.selTask === r.id ? " sel" : ""),
      tabindex: "0",
      onclick: () => loadTaskDetail(r.id, false),
      onkeydown: (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); loadTaskDetail(r.id, false); } },
    },
    h("td", { class: "muted nw" }, r.id),
    h("td", null, r.title, r.archived ? h("span", { class: "muted" }, ` · ${t("archivedBadge")}`) : null),
    h("td", null, mark1(STATUS_TONE[r.status], t("st-" + r.status))),
    h("td", { class: "muted" }, t("pr-" + (r.priority || "medium"))),
    h("td", { class: "muted nw" }, r.milestone || "—"),
    h("td", { class: "muted nw" }, r.due || "—"),
    h("td", null, mark1(VERIF_TONE[r.verification], t("vr-" + (r.verification || "none")))));

    const shown = filtered.slice(0, st.tableLimit);
    const tbody = h("tbody");
    if (!st.groupBy) add(tbody, shown.map(makeRow));
    else {
      const groups = new Map();
      for (const r of shown) {
        const gk = r[st.groupBy] || "";
        if (!groups.has(gk)) groups.set(gk, []);
        groups.get(gk).push(r);
      }
      const prefix = { status: "st-", priority: "pr-", verification: "vr-" }[st.groupBy];
      for (const [gk, list] of groups.entries()) {
        const m = st.groupBy === "milestone" && (st.proj.milestones || []).find((x) => x.id === gk);
        const label = !gk ? t("noneL") : m ? `${m.id} · ${m.title}` : prefix ? t(prefix + gk) : gk;
        add(tbody, h("tr", { class: "grp-hd" }, h("td", { colspan: "7" }, `${label} · ${list.length}`)), list.map(makeRow));
      }
    }
    view.append(h("div", { class: "tbl-wrap" }, h("table", { class: "tbl" }, thead, tbody)));
    if (filtered.length > st.tableLimit) {
      view.append(h("div", { class: "acciones" },
        h("button", { class: "act", type: "button", onclick: () => { st.tableLimit += 150; renderStage(); } }, t("showMore", { n: filtered.length - st.tableLimit }))));
    }
  }

  // ---------------------------------------------------------------- View 5: Task Side Panel (.pin)
  function closeTaskPin() {
    st.selTask = null;
    st.taskDetail = null;
    st.taskTrace = null;
    st.taskImpact = null;
    renderAll();
  }

  const FORWARD = { backlog: "ready", ready: "in_progress", in_progress: "in_review", blocked: "in_progress", in_review: "done", verification: "done", cancelled: "backlog" };

  function renderTaskPin(show) {
    els.pin.hidden = !show;
    if (!show || !st.taskDetail) { els.pin.replaceChildren(); return; }
    const det = st.taskDetail;
    const tk = det.item;
    const ver = det.verification || { state: "none" };
    const allowed = tk.archived ? [] : det.transitions || transitionsOf(tk.status);
    const next = allowed.includes(FORWARD[tk.status]) ? FORWARD[tk.status] : null;
    const others = allowed.filter((x) => x !== next);
    const act = (label, onclick, cls) => h("button", { class: "act" + (cls ? " " + cls : ""), type: "button", onclick }, label);

    const head = h("div", { class: "pin-hd" },
      h("div", null,
        h("div", { class: "pin-tipo" }, tk.id, h("span", { class: "chip " + (STATUS_TONE[tk.status] || "") }, t("st-" + tk.status)), tk.archived ? t("archivedBadge") : null),
        h("b", null, tk.title)),
      h("button", { class: "x", type: "button", title: `${t("close")} (Esc)`, "aria-label": t("close"), onclick: closeTaskPin }, icon("x")));

    const criteria = tk.acceptance || [];
    const deps = tk.depends_on || [];
    const waiting = det.waiting_for || [];
    const evList = ((st.proj && st.proj.evidence) || []).filter((e) => (e.tasks || []).includes(tk.id));
    const comments = tk.comments || [];
    const cmtTa = h("textarea", { placeholder: t("addCommentPh"), "aria-label": t("commentsH") });
    const trace = (key, impact) => async () => {
      if (st[key]) { st[key] = null; renderTaskPin(true); return; }
      const res = await call("/api/trace", { op: { project: st.pid, id: tk.id, ...(impact ? { impact: true } : {}) } });
      if (res.ok === false) return toast(res.error, "bad");
      st[key] = res;
      renderTaskPin(true);
    };
    // folded parts keep their state while the panel refreshes
    const fold1 = (key, label, ...kids) => h("details", { open: Boolean(st.pinOpen[key]), ontoggle: (ev) => { st.pinOpen[key] = ev.target.open; } }, h("summary", { class: "h3" }, label), kids);

    const body = h("div", { class: "pin-body" },
      h("div", { class: "acciones" },
        next ? act(`${t("moveNext")} ${t("st-" + next)}`, () => openMoveTaskDialog(tk, next), "primary") : null,
        others.length ? h("select", {
          "aria-label": t("moveTo"), class: "move",
          onchange: (ev) => { const to = ev.target.value; ev.target.value = ""; if (to) openMoveTaskDialog(tk, to); },
        }, h("option", { value: "" }, t("moveTo")), others.map((to) => h("option", { value: to }, t("st-" + to)))) : null,
        tk.archived ? act(t("restoreBtn"), () => openTaskArchiveDialog(tk, true), "primary") : act(t("editTask"), () => openTaskForm(tk))),
      tk.description ? h("p", { class: "prose text-2" }, tk.description) : null,
      h("div", null,
        h("div", { class: "h3" }, t("criteriaH"), criteria.length ? h("span", null, `${criteria.filter((c) => c.met).length} / ${criteria.length}`) : null),
        !criteria.length ? h("span", { class: "muted" }, t("noCriteria")) : h("div", { class: "crit-list" }, criteria.map((c) => h("label", { class: "check" },
          h("input", {
            type: "checkbox", checked: Boolean(c.met),
            onchange: (ev) => {
              const nextMet = ev.target.checked;
              ev.target.checked = Boolean(c.met);
              openChangeDialog({ title: `${tk.id} · ${c.id}`, subtitle: c.text, autoPreview: true, buildOp: () => ({ action: "task.criteria", id: tk.id, criterion: c.id, met: nextMet }) });
            },
          }), h("span", null, c.text))))),
      h("div", null,
        h("div", { class: "h3" }, t("evidenceH"), h("span", { class: "chip " + (VERIF_TONE[ver.state] || "") }, t("vr-" + (ver.state || "none")))),
        ver.reason ? h("p", { class: "text-2" }, `${t("waivedBy")}: ${ver.reason}`) : null,
        (ver.missing && ver.missing.length) ? h("div", { class: "muted" }, `${t("missingChecks")}: ${ver.missing.join(", ")}`) : null,
        evList.map((ev) => h("div", { class: "msg" },
          h("div", { class: "pcard-hd" }, h("b", null, `${ev.id} · ${ev.name || ev.kind}`), h("span", { class: "chip " + (ev.status === "passed" ? (ev.source === "captured" ? "ok" : "") : ev.status === "failed" ? "bad" : "") }, ev.status)),
          ev.summary ? h("div", { class: "text-2" }, ev.summary) : null,
          h("div", { class: "muted" }, [ev.source === "captured" ? t("badgeCaptured") : t("badgeClaim"), ev.command, fmtWhen(ev.at)].filter(Boolean).join(" · ")))),
        h("div", { class: "acciones" },
          h("button", { class: "mini", type: "button", onclick: () => openEvidenceAddDialog(tk.id) }, icon("plus"), t("addEvidence")),
          ver.state !== "passed" && ver.state !== "waived" ? h("button", { class: "mini", type: "button", onclick: () => openTaskWaiveDialog(tk) }, t("waiveBtn")) : null)),
      deps.length ? h("div", null, h("div", { class: "h3" }, t("depsH")),
        h("div", { class: "chips" }, deps.map((id) => h("button", { class: "tlink", type: "button", title: (taskById(id) || {}).title, onclick: () => loadTaskDetail(id, false) }, dot(waiting.includes(id) ? "amber" : "ok"), id)))) : null,
      fold1("details", t("details"), h("div", { class: "rows" },
        rowKV(t("priority"), t("pr-" + (tk.priority || "medium"))),
        rowKV(t("milestone"), tk.milestone),
        (tk.requirements && tk.requirements.length) ? rowKV(t("requirements"), tk.requirements.join(", ")) : null,
        rowKV(t("kind"), tk.kind),
        rowKV(t("role"), tk.role),
        rowKV(t("assignee"), tk.assignee),
        rowKV(t("parentL"), tk.parent),
        rowKV(t("due"), tk.due),
        rowKV(t("estimate"), tk.estimate != null ? String(tk.estimate) : null),
        rowKV(t("actual"), tk.actual != null ? String(tk.actual) : null),
        (tk.labels && tk.labels.length) ? rowKV(t("labels"), tk.labels.join(", ")) : null,
        (tk.paths && tk.paths.length) ? rowKV(t("paths"), tk.paths.join(", ")) : null,
        (tk.checks && tk.checks.length) ? rowKV(t("checks"), tk.checks.join(", ")) : null,
        rowKV(t("linkedRun"), tk.run),
        rowKV(t("linkedPrompt"), tk.prompt))),
      fold1("comments", `${t("commentsH")}${comments.length ? " · " + comments.length : ""}`, h("div", { class: "msgs" },
        comments.map((cm) => h("div", { class: "msg" }, h("div", { class: "muted" }, `${cm.by} · ${fmtWhen(cm.at)}`), cm.text)),
        cmtTa,
        h("div", { class: "acciones" }, act(t("addCommentBtn"), () => {
          const txt = cmtTa.value.trim();
          if (!txt) return cmtTa.focus();
          openChangeDialog({ title: `${t("addCommentBtn")} · ${tk.id}`, subtitle: txt, autoPreview: true, buildOp: () => ({ action: "task.comment", id: tk.id, text: txt }) });
        })))),
      fold1("history", t("historyH"),
        h("ul", { class: "bul" }, (tk.history || []).slice().reverse().map((x) => h("li", null, `${fmtWhen(x.at).slice(0, 16)} · ${t("st-" + x.to)} (${x.by})${x.reason ? ": " + x.reason : ""}`))),
        h("div", { class: "acciones" },
          h("button", { class: "mini", type: "button", "aria-pressed": String(Boolean(st.taskTrace)), onclick: trace("taskTrace", false) }, t("traceBtn")),
          h("button", { class: "mini", type: "button", "aria-pressed": String(Boolean(st.taskImpact)), onclick: trace("taskImpact", true) }, t("impactBtn")),
          !tk.archived ? h("button", { class: "mini", type: "button", onclick: () => openTaskArchiveDialog(tk, false) }, t("archiveBtn")) : null),
        st.taskTrace ? renderTraceBox(st.taskTrace) : null,
        st.taskImpact ? renderImpactBox(st.taskImpact) : null));

    const keep = els.pin.dataset.task === tk.id ? (els.pin.querySelector(".pin-body") || {}).scrollTop : 0;
    els.pin.replaceChildren(head, body);
    els.pin.dataset.task = tk.id;
    if (keep) body.scrollTop = keep;
  }

  function renderTraceBox(tr) {
    const reqs = (tr.why && tr.why.requirements) || [];
    return h("div", { class: "msg" },
      h("b", null, t("traceBtn")),
      h("div", { class: "rows" },
        rowKV(t("requirements"), reqs.map((r) => `${r.id} (${r.status} v${r.version})`).join(", ") || "—"),
        rowKV(t("fam-decision"), (tr.decisions || []).map((d) => `${d.id} (${d.status})`).join(", ") || "—"),
        rowKV(t("workflows"), tr.workflow ? `${tr.workflow.id} (${tr.workflow.state})` : "—"),
        rowKV(t("prompts"), (tr.prompts || []).map((p) => `${p.id} (approved: ${p.approved || "no"})`).join(", ") || "—"),
        rowKV("Sessions", (tr.sessions || []).map((ss) => `${ss.id} (${ss.kind})`).join(", ") || "—"),
        rowKV("Files", (tr.files || []).join(", ") || "—")));
  }

  function renderImpactBox(imp) {
    return h("div", { class: "msg" },
      h("b", null, t("impactBtn")),
      h("div", { class: "rows" },
        imp.children ? rowKV("Subtasks", imp.children.join(", ") || "—") : null,
        imp.artifacts ? rowKV("Linked artifacts", imp.artifacts.join(", ") || "—") : null,
        imp.tasks ? rowKV("Direct tasks", imp.tasks.join(", ") || "—") : null,
        rowKV("Downstream tasks", (imp.downstream || []).join(", ") || "—"),
        rowKV("Done tasks to re-verify", (imp.reverify || []).join(", ") || "—", (imp.reverify || []).length ? "amber" : "")));
  }

  function openTaskWaiveDialog(tk) {
    const reasonInp = h("input", { type: "text", required: true, placeholder: t("reasonReq") });
    openChangeDialog({
      title: `${t("waiveBtn")} · ${tk.id}`,
      subtitle: tk.title,
      userApproval: true,
      buildFields: () => field(t("reasonReq"), reasonInp),
      buildOp: () => ({ action: "task.waive", id: tk.id, reason: reasonInp.value.trim() }),
    });
  }

  function openTaskArchiveDialog(tk, restore) {
    const reasonInp = h("input", { type: "text", placeholder: t("noteL") });
    openChangeDialog({
      title: `${restore ? t("restoreBtn") : t("archiveBtn")} · ${tk.id}`,
      subtitle: tk.title,
      autoPreview: true,
      buildFields: () => (!restore ? field(t("reasonL"), reasonInp) : null),
      buildOp: () => {
        const op = { action: "task.archive", id: tk.id, restore: Boolean(restore) };
        if (!restore && reasonInp.value.trim()) op.reason = reasonInp.value.trim();
        return op;
      },
    });
  }

  function openEvidenceAddDialog(defaultTaskId) {
    const kindSel = h("select", null, EVIDENCE_KINDS.map((k) => h("option", { value: k, selected: k === "manual" }, k)));
    const statusSel = h("select", null, EVIDENCE_STATUSES.map((sKey) => h("option", { value: sKey }, sKey)));
    const nameInp = h("input", { type: "text", placeholder: "Manual verification / review check" });
    const tasksInp = h("input", { type: "text", value: defaultTaskId || "" });
    const runs = (st.proj && st.proj.runs) || [];
    const runSel = h("select", null, h("option", { value: "" }, t("noneL")), runs.map((r) => h("option", { value: r.id }, `${r.id} · ${r.title}`)));
    const sumInp = h("textarea");
    openChangeDialog({
      title: t("addEvidence"),
      buildFields: () => h("div", { class: "msgs" },
        h("div", { class: "two" }, field(t("kind"), kindSel), field(t("status"), statusSel)),
        field("Name", nameInp),
        h("div", { class: "two" }, field("Tasks (IDs)", tasksInp), field(t("linkedRun"), runSel)),
        field(t("colSummary"), sumInp)),
      buildOp: () => {
        const op = {
          action: "evidence.add",
          kind: kindSel.value,
          status: statusSel.value,
          tasks: splitList(tasksInp.value),
          summary: sumInp.value.trim(),
        };
        if (nameInp.value.trim()) op.name = nameInp.value.trim();
        if (runSel.value) op.run = runSel.value;
        return op;
      },
    });
  }

  // ---------------------------------------------------------------- View 6: Plan (/api/plan)
  function renderLanesCard(plan) {
    if (!plan) return null;
    const section = (...kids) => h("section", { class: "card brk" }, h("div", { class: "h3" }, t("lanesH")), h("p", { class: "muted" }, t("lanesSub")), kids);
    if (plan.error) return section(h("div", { class: "msg" }, plan.error));
    const lanes = plan.lanes || [];
    const kept = plan.lead.tasks || [];
    if (!lanes.length && !kept.length) return null;
    const box = (title, who, tasks, ...rest) => h("div", { class: "lane" },
      h("div", { class: "pcard-hd" }, h("span", null, title), h("span", { class: "muted" }, who)), h("div", { class: "chips" }, tasks.map(taskLinkChip)), rest);
    return section(h("div", { class: "msgs" },
      kept.length ? box(t("laneLead"), t("laneNoBranch"), kept.map((k) => k.task)) : null,
      (plan.rounds || []).map((ids, n) => h("div", { class: "msgs" }, plan.rounds.length > 1 ? h("div", { class: "h3" }, `${t("laneRound")} ${n + 1}`) : null,
        ids.map((id) => lanes.find((x) => x.id === id)).map((x) => box(x.title, (x.decision.worker && x.decision.worker.name) || x.decision.automation, x.tasks,
          h("div", { class: "muted" }, [x.name, ...x.paths].join(" · ")),
          x.warnings.length ? h("ul", { class: "bul" }, x.warnings.map((w) => h("li", null, w))) : null)))),
      (plan.notes || []).map((n) => h("div", { class: "muted" }, n))));
  }

  function renderPlanView(view) {
    const runs = (st.proj && st.proj.runs) || [];
    const pl = st.planData;
    const scroll = h("div", { class: "scroll" });
    view.append(scroll);
    if (!pl) { scroll.append(h("div", { class: "empty" }, t("loading"))); return; }
    if (runs.length) scroll.append(field(t("planScope"), h("select", { class: "scope", onchange: async (ev) => { st.planRun = ev.target.value; await loadPlan(false); } },
      h("option", { value: "", selected: !st.planRun }, t("wholeProject")),
      runs.map((r) => h("option", { value: r.id, selected: st.planRun === r.id }, `${r.id} · ${r.title}`)))));
    const waves = pl.waves || [];
    const ready = pl.ready || [];
    const blocked = pl.blocked || [];
    if (!waves.length && !ready.length && !blocked.length) {
      scroll.append(h("div", { class: "empty" }, h("b", null, t("noWaves")), t("noWavesText")));
      return;
    }
    const cp = pl.critical_path || [];
    const section = (label, ...kids) => h("section", { class: "card brk" }, h("div", { class: "h3" }, label), kids);
    add(scroll,
      h("div", { class: "grid-2" },
        section(t("readyH"), ready.length ? h("div", { class: "chips" }, ready.map(taskLinkChip)) : h("span", { class: "muted" }, "—")),
        section(t("blockedH"), blocked.length ? h("div", { class: "msgs" }, blocked.map((b) => h("div", null, taskLinkChip(b.task),
          h("div", { class: "muted" }, [(b.waiting_for || []).length ? `${t("waitsFor")} ${b.waiting_for.join(", ")}` : null, b.reason].filter(Boolean).join(" · "))))) : h("span", { class: "muted" }, "—"))),
      cp.length > 1 ? section(t("criticalPathH"), h("div", { class: "chips" }, cp.map((tid, n) => [n ? h("span", { class: "muted" }, "→") : null, taskLinkChip(tid)]))) : null,
      renderLanesCard(st.lanes),
      waves.length ? section(t("wavesH"), h("div", { class: "msgs" }, waves.map((w) => h("div", { class: "lane" },
        h("div", { class: "pcard-hd" }, h("span", null, `${t("laneRound")} ${w.wave}`), (w.parallel_groups || []).length ? h("span", { class: "muted" }, `${t("parallelSafe")}: ${w.parallel_groups.map((g) => g.join(" + ")).join(", ")}`) : null),
        h("div", { class: "chips" }, w.tasks.map(taskLinkChip)),
        (w.notes || []).length ? h("ul", { class: "bul" }, w.notes.map((n) => h("li", null, n))) : null)))) : null);
  }

  // ---------------------------------------------------------------- View 7: Specs (Artifacts)
  function openArtifactForm(existing) {
    const isEdit = Boolean(existing);
    const kinds = Object.keys((st.state && st.state.artifact_kinds) || { problem: "spec", requirement: "spec", decision: "decision", note: "knowledge", risk: "risk" });
    const kindSel = h("select", { disabled: isEdit }, kinds.map((k) => h("option", { value: k, selected: (existing ? existing.kind : "requirement") === k }, `${k} (${familyOf(k)})`)));
    const titleInp = h("input", { type: "text", required: true, value: existing ? existing.title : "" });
    const bodyInp = h("textarea", { class: "tall" }, (existing && existing.body) || "");
    const linksInp = h("input", { type: "text", placeholder: "SPEC-1, REQ-1", value: ((existing && existing.links) || []).join(", ") });
    const tagsInp = h("input", { type: "text", placeholder: "api, csv", value: ((existing && existing.tags) || []).join(", ") });
    const runs = (st.proj && st.proj.runs) || [];
    const runSel = h("select", null, h("option", { value: "" }, t("noneL")), runs.map((r) => h("option", { value: r.id, selected: existing && existing.run === r.id }, `${r.id} · ${r.title}`)));
    const tasks = (st.proj && st.proj.tasks) || [];
    const taskSel = h("select", null, h("option", { value: "" }, t("noneL")), tasks.map((tk) => h("option", { value: tk.id, selected: existing && existing.task === tk.id }, `${tk.id} · ${tk.title}`)));
    const privChk = h("input", { type: "checkbox", checked: Boolean(existing && existing.private) });
    const noteInp = h("input", { type: "text", placeholder: t("noteL") });

    openChangeDialog({
      title: isEdit ? `${t("editArtifact")} · ${existing.id}` : t("addArtifact"),
      buildFields: () => h("div", { class: "msgs" },
        h("div", { class: "two" }, field(t("kind"), kindSel), field(t("colTitle"), titleInp)),
        field(t("bodyH"), bodyInp),
        h("div", { class: "two" }, field(t("linksH"), linksInp), field("Tags", tagsInp)),
        h("div", { class: "two" }, field(t("linkedRun"), runSel), field(t("taskPanel"), taskSel)),
        h("label", { class: "check" }, privChk, h("span", null, t("privateL"))),
        isEdit ? field(t("noteL"), noteInp) : null),
      buildOp: () => {
        const op = {
          action: isEdit ? "artifact.update" : "artifact.add",
          title: titleInp.value.trim(),
          body: bodyInp.value,
          links: splitList(linksInp.value),
          tags: splitList(tagsInp.value),
          private: privChk.checked,
        };
        if (isEdit) {
          op.id = existing.id;
          op.run = runSel.value || null;
          op.task = taskSel.value || null;
          if (noteInp.value.trim()) op.note = noteInp.value.trim();
        } else {
          op.kind = kindSel.value;
          if (runSel.value) op.run = runSel.value;
          if (taskSel.value) op.task = taskSel.value;
        }
        return op;
      },
      onApplied: async (res) => {
        const created = !isEdit && res.created && res.created[0];
        if (created) await loadSpecDetail(created, false);
      },
    });
  }

  function openArtifactStatusDialog(art, toStatus) {
    const fam = familyOf(art.kind);
    const needsUser = ["approved", "rejected"].includes(toStatus) && ["spec", "decision"].includes(fam);
    const needsSucc = toStatus === "superseded";
    const others = ((st.proj && st.proj.artifacts) || []).filter((a) => a.id !== art.id);
    const succSel = h("select", null, others.map((a) => h("option", { value: a.id }, `${a.id} · ${a.title}`)));
    const reasonInp = h("input", { type: "text", placeholder: t("reasonL") });

    openChangeDialog({
      title: `${art.id} · ${art.status} → ${toStatus}`,
      subtitle: art.title || "",
      userApproval: needsUser,
      autoPreview: !needsSucc,
      buildFields: () => h("div", { class: "msgs" },
        needsSucc ? field(t("supersededByL"), succSel) : null,
        field(t("reasonL"), reasonInp)),
      buildOp: () => {
        const op = { action: "artifact.status", id: art.id, to: toStatus };
        if (needsSucc) op.superseded_by = succSel.value;
        if (reasonInp.value.trim()) op.reason = reasonInp.value.trim();
        return op;
      },
    });
  }

  function specRows() {
    const q = fold(st.specQuery);
    return ((st.proj && st.proj.artifacts) || []).filter((a) => (!st.specFam || familyOf(a.kind) === st.specFam)
      && (!st.specStatus || a.status === st.specStatus)
      && (!q || fold(`${a.id} ${a.kind} ${a.title} ${(a.tags || []).join(" ")}`).includes(q)));
  }
  async function pickSpec() {
    const rows = specRows();
    if (rows.length && !rows.some((a) => a.id === st.selSpec)) await loadSpecDetail(rows[0].id, true);
    renderAll();
  }

  function renderSpecsView(view) {
    const rows = specRows();
    const qInp = h("input", {
      type: "search", "data-search-key": "specs", value: st.specQuery, placeholder: t("specSearchPh"), "aria-label": t("specSearchPh"),
      oninput: (ev) => { st.specQuery = ev.target.value; renderStage(); },
    });
    els.search = qInp;
    const listEl = h("div", { class: "split-list" },
      h("div", { class: "find" }, h("div", { class: "search" }, icon("search"), qInp, h("kbd", null, "/")),
        h("select", { "aria-label": t("status"), onchange: (ev) => { st.specStatus = ev.target.value; pickSpec(); } },
          h("option", { value: "", selected: !st.specStatus }, t("anyStatus")),
          ["draft", "proposed", "approved", "superseded", "rejected"].map((k) => h("option", { value: k, selected: st.specStatus === k }, t("ast-" + k))))),
      h("div", { class: "in" }, rows.length ? rows.map((a) => h("button", {
        class: "item" + (st.selSpec === a.id ? " sel" : ""), type: "button", title: t("ast-" + a.status), onclick: () => loadSpecDetail(a.id, false),
      }, dot(ART_TONE[a.status]), h("span", { class: "nm" }, a.title, h("small", null, [a.id, a.kind].join(" · ")))))
        : h("div", { class: "empty" }, t("nothingHere"))));

    const mainEl = h("article", { class: "split-main" });
    const det = st.specDetail && st.specDetail.item;
    if (!det || !rows.length) mainEl.append(h("div", { class: "empty" }, t("nothingHere")));
    else {
      const allowed = ARTIFACT_TRANSITIONS[det.status] || [];
      const labels = { proposed: t("proposeBtn"), approved: t("approveBtn"), rejected: t("rejectBtn"), superseded: t("supersedeBtn"), draft: t("toDraftBtn") };
      const meta = det.meta || {};
      const revisions = det.revisions || [];
      add(mainEl,
        h("header", null,
          h("div", { class: "pin-tipo" }, det.id, h("span", { class: "chip " + (ART_TONE[det.status] || "") }, t("ast-" + det.status)), [det.kind, det.version > 1 && `v${det.version}`, det.private && t("privateShort")].filter(Boolean).join(" · ")),
          h("h2", { class: "pcard-title" }, det.title)),
        h("div", { class: "acciones" },
          allowed.includes("approved") ? h("button", { class: "act primary", type: "button", onclick: () => openArtifactStatusDialog(det, "approved") }, labels.approved) : null,
          det.status !== "superseded" ? h("button", { class: "act", type: "button", onclick: () => openArtifactForm(det) }, t("editArtifact")) : null,
          allowed.filter((x) => x !== "approved").map((to) => h("button", { class: "act", type: "button", onclick: () => openArtifactStatusDialog(det, to) }, labels[to]))),
        h("div", { class: "prose" }, det.body || "—"),
        h("div", { class: "rows" },
          Object.entries(meta).map(([k, v]) => rowKV({ source: t("sourceL"), milestone: t("milestone"), likelihood: t("likelihoodL"), impact: t("impactL"), mitigation: t("mitigationL") }[k] || k, String(v))),
          (det.tags && det.tags.length) ? rowKV(t("labels"), det.tags.join(", ")) : null,
          rowKV(t("linkedRun"), det.run),
          rowKV(t("taskPanel"), det.task),
          rowKV(t("supersededBy"), det.superseded_by),
          rowKV(t("colUpdated"), fmtWhen(det.updated).slice(0, 16))),
        (det.links && det.links.length) ? h("div", null, h("div", { class: "h3" }, t("linksH")), h("div", { class: "chips" }, det.links.map((lid) => {
          const art = (st.proj.artifacts || []).find((x) => x.id === lid);
          return h("button", { class: "tlink", type: "button", onclick: () => { st.specFam = ""; loadSpecDetail(lid, false); } }, h("b", null, lid), art ? art.title : null);
        }))) : null,
        h("div", { class: "acciones" }, h("button", {
          class: "mini", type: "button",
          onclick: async () => {
            const res = await call("/api/trace", { op: { project: st.pid, id: det.id, impact: true } });
            if (res.ok === false) return toast(res.error, "bad");
            st.specImpact = res; renderStage();
          },
        }, t("impactBtn"))),
        st.specImpact ? renderImpactBox(st.specImpact) : null,
        revisions.length ? h("details", null, h("summary", { class: "h3" }, `${t("revisionsH")} · ${revisions.length}`), h("div", { class: "msgs" }, revisions.slice().reverse().map((rv) => h("div", { class: "msg" },
          h("b", null, `v${rv.version} · ${t("ast-" + rv.status)} · ${fmtWhen(rv.at)}`),
          rv.note ? h("div", { class: "muted" }, rv.note) : null, h("div", { class: "prose" }, rv.body || ""))))) : null);
    }
    view.append(h("div", { class: "split" }, listEl, mainEl));
  }

  // ---------------------------------------------------------------- View 8: Prompts
  function openPromptGenerateDialog(existingPrompt) {
    const ptypes = (st.state && st.state.prompt_types) || [{ id: "feature", name: "Feature implementation" }];
    const tasks = (st.proj && st.proj.tasks) || [];
    const runs = (st.proj && st.proj.runs) || [];
    const typeSel = h("select", null, ptypes.map((pt) => h("option", { value: pt.id, selected: existingPrompt && existingPrompt.type === pt.id }, `${pt.id} — ${pt.name}`)));
    const taskSel = h("select", null, h("option", { value: "" }, t("noneL")), tasks.map((tk) => h("option", { value: tk.id, selected: existingPrompt && existingPrompt.task === tk.id }, `${tk.id} · ${tk.title}`)));
    const runSel = h("select", null, h("option", { value: "" }, t("noneL")), runs.map((r) => h("option", { value: r.id, selected: existingPrompt && existingPrompt.run === r.id }, `${r.id} · ${r.title}`)));
    const titleInp = h("input", { type: "text", value: existingPrompt ? existingPrompt.title : "" });
    const intentInp = h("textarea", { placeholder: t("intentL") });
    const repoChk = h("input", { type: "checkbox", checked: true });
    const privChk = h("input", { type: "checkbox", checked: false });

    openChangeDialog({
      title: existingPrompt ? `${t("regenBtn")} · ${existingPrompt.id}` : t("genPrompt"),
      buildFields: () => h("div", { class: "msgs" },
        h("div", { class: "two" }, field(t("type"), typeSel), field(t("taskPanel"), taskSel)),
        h("div", { class: "two" }, field(t("linkedRun"), runSel), field(t("colTitle"), titleInp)),
        field(t("intentL"), intentInp),
        h("label", { class: "check" }, repoChk, h("span", null, t("includeRepoL"))),
        h("label", { class: "check" }, privChk, h("span", null, "Include private artifacts"))),
      buildOp: () => {
        const op = {
          action: "prompt.generate",
          type: typeSel.value,
          include_repo: repoChk.checked,
          include_private: privChk.checked,
        };
        if (existingPrompt) op.id = existingPrompt.id;
        if (taskSel.value) op.task = taskSel.value;
        if (runSel.value) op.run = runSel.value;
        if (titleInp.value.trim()) op.title = titleInp.value.trim();
        if (intentInp.value.trim()) op.intent = intentInp.value.trim();
        return op;
      },
      onApplied: async (res) => {
        if (res.prompt) await loadPromptVersion(res.prompt.id, res.prompt.version, false);
      },
    });
  }

  function openPromptEditDialog(promptId, fromVersion, currentText) {
    const textTa = h("textarea", { class: "tall", required: true }, currentText || "");
    const noteInp = h("input", { type: "text", placeholder: t("noteL") });
    openChangeDialog({
      title: `${t("editVersionBtn")} · ${promptId} (from v${fromVersion})`,
      buildFields: () => h("div", { class: "msgs" },
        field(t("promptTextH"), textTa),
        field(t("noteL"), noteInp)),
      buildOp: () => {
        const op = { action: "prompt.edit", id: promptId, from: fromVersion, text: textTa.value };
        if (noteInp.value.trim()) op.note = noteInp.value.trim();
        return op;
      },
      onApplied: async () => {
        const pr = (st.proj.prompts || []).find((x) => x.id === promptId);
        const latest = pr && pr.versions && pr.versions[pr.versions.length - 1];
        if (latest) await loadPromptVersion(promptId, latest.n, false);
      },
    });
  }

  function openPromptApproveDialog(promptId, versionN, gaps) {
    const blocking = (gaps || []).filter((g) => g.blocking);
    const acceptChk = h("input", { type: "checkbox", checked: false });
    const noteInp = h("input", { type: "text", placeholder: t("noteL") });
    openChangeDialog({
      title: `${t("approveBtn")} · ${promptId}@v${versionN}`,
      userApproval: true,
      autoPreview: !blocking.length,
      buildFields: () => h("div", { class: "msgs" },
        blocking.length ? h("div", { class: "msg warn" },
          h("b", null, `${t("gapsH")} (${blocking.length} blocking)`),
          h("ul", null, blocking.map((g) => h("li", null, g.text)))) : null,
        blocking.length ? h("label", { class: "check" }, acceptChk, h("span", null, t("acceptGapsL"))) : null,
        field(t("noteL"), noteInp)),
      buildOp: () => {
        const op = { action: "prompt.approve", id: promptId, version: versionN };
        if (blocking.length && acceptChk.checked) op.accept_gaps = true;
        if (noteInp.value.trim()) op.note = noteInp.value.trim();
        return op;
      },
    });
  }

  function openPromptSupersedeDialog(promptId, versionN) {
    const reasonInp = h("input", { type: "text", required: true });
    openChangeDialog({
      title: `${t("supersedeVerBtn")} · ${promptId}@v${versionN}`,
      buildFields: () => field(t("reasonReq"), reasonInp),
      buildOp: () => ({ action: "prompt.supersede", id: promptId, version: versionN, reason: reasonInp.value.trim() }),
    });
  }

  function renderDiffPre(diffText) {
    const pre = h("pre", { class: "pre-body" });
    const lines = String(diffText || "").split("\n");
    if (!diffText) { pre.textContent = "(no differences)"; return pre; }
    for (const line of lines) {
      let cls = "";
      if (line.startsWith("+") && !line.startsWith("+++")) cls = "diff-add";
      else if (line.startsWith("-") && !line.startsWith("---")) cls = "diff-del";
      else if (line.startsWith("@@")) cls = "diff-hunk";
      pre.append(cls ? h("span", { class: cls }, line + "\n") : line + "\n");
    }
    return pre;
  }

  function renderPromptsView(view) {
    const prompts = (st.proj && st.proj.prompts) || [];
    if (!prompts.length) {
      view.append(h("div", { class: "empty" }, h("b", null, t("noPrompts")), t("noPromptsText")));
      return;
    }
    const listEl = h("div", { class: "split-list" }, h("div", { class: "in" }, prompts.map((pr) => {
      const vers = pr.versions || [];
      return h("button", { class: "item" + (st.selPrompt === pr.id ? " sel" : ""), type: "button", onclick: () => loadPromptVersion(pr.id, vers.length ? vers[vers.length - 1].n : null, false) },
        dot(pr.approved ? "ok" : "amber"), h("span", { class: "nm" }, pr.title, h("small", null, [pr.id, pr.type, pr.task, pr.approved ? t("approvedV", { n: pr.approved }) : t("unapproved")].filter(Boolean).join(" · "))));
    })));

    const mainEl = h("article", { class: "split-main" });
    const cur = prompts.find((x) => x.id === st.selPrompt);
    const pd = st.promptData;
    if (!cur || !pd) mainEl.append(h("div", { class: "empty" }, t("nothingHere")));
    else {
      const vers = cur.versions || [];
      const vMeta = vers.find((x) => x.n === pd.version) || {};
      const gaps = pd.gaps || vMeta.gaps || [];
      const assumptions = pd.assumptions || vMeta.assumptions || [];
      const warnings = vMeta.warnings || [];
      const context = pd.context || vMeta.context || [];
      const canApprove = ["draft", "generated", "edited"].includes(pd.state);
      const act = (label, onclick, cls) => h("button", { class: "act" + (cls ? " " + cls : ""), type: "button", onclick }, label);
      const notes = (label, rows) => (rows.length ? h("div", { class: "msg" }, h("b", null, label), h("ul", null, rows.map((x) => h("li", null, x)))) : null);
      add(mainEl,
        h("header", null,
          h("div", { class: "pin-tipo" }, cur.id, h("span", { class: "chip " + ({ approved: "ok", executed: "ok", superseded: "" }[pd.state] ?? "amber") }, t("pst-" + pd.state)), [cur.type, cur.task, cur.run].filter(Boolean).join(" · ")),
          h("h2", { class: "pcard-title" }, cur.title)),
        h("div", { class: "acciones" },
          canApprove ? act(t("approveBtn"), () => openPromptApproveDialog(cur.id, pd.version, gaps), "primary") : null,
          act(t("copy"), () => copyText(pd.text || "")),
          act(t("editVersionBtn"), () => openPromptEditDialog(cur.id, pd.version, pd.text)),
          act(t("regenBtn"), () => openPromptGenerateDialog(cur))),
        notes(t("gapsH"), gaps.map((g) => (g.blocking ? `${t("blockingBadge")}: ` : "") + g.text)),
        notes(t("assumptionsH"), assumptions),
        notes(t("warningsH"), warnings),
        h("details", { open: Boolean(st.promptDiffData || st.promptFresh || st.promptTools), ontoggle: (ev) => { st.promptTools = ev.target.open; } }, h("summary", { class: "h3" }, `${t("versionsH")} · ${vers.length}`),
          h("div", { class: "msgs" },
            h("div", { class: "two" },
              field(t("showVersion"), h("select", { onchange: (ev) => loadPromptVersion(cur.id, Number(ev.target.value), false) },
                vers.map((v) => h("option", { value: v.n, selected: v.n === pd.version }, `v${v.n} · ${t("pst-" + v.state)}`)))),
              vers.length > 1 ? field(t("diffWithL"), h("select", {
                onchange: async (ev) => {
                  st.promptDiffFrom = ev.target.value;
                  if (!st.promptDiffFrom) { st.promptDiffData = null; renderStage(); return; }
                  const res = await call("/api/prompt", { op: { project: st.pid, id: cur.id, diff: Number(st.promptDiffFrom), version: pd.version } });
                  if (res.ok === false) return toast(res.error, "bad");
                  st.promptDiffData = res;
                  renderStage();
                },
              }, h("option", { value: "", selected: !st.promptDiffData }, t("noDiff")),
              vers.filter((v) => v.n !== pd.version).map((v) => h("option", { value: v.n, selected: Boolean(st.promptDiffData) && Number(st.promptDiffFrom) === v.n }, `v${v.n}`)))) : null),
            h("div", { class: "acciones" },
              h("button", {
                class: "mini", type: "button",
                onclick: async () => {
                  const res = await call("/api/prompt", { op: { project: st.pid, id: cur.id, version: pd.version, check: true } });
                  if (res.ok === false) return toast(res.error, "bad");
                  st.promptFresh = res;
                  renderStage();
                },
              }, t("checkFreshBtn")),
              !["executed", "superseded"].includes(pd.state) ? h("button", { class: "mini", type: "button", onclick: () => openPromptSupersedeDialog(cur.id, pd.version) }, t("supersedeVerBtn")) : null),
            st.promptFresh ? h("div", { class: "msg" }, h("b", null, st.promptFresh.fresh ? t("freshOk") : t("freshStale")),
              (st.promptFresh.stale || []).length ? h("ul", null, st.promptFresh.stale.map((x) => h("li", null, `${x.ref}: ${x.why}`))) : null,
              st.promptFresh.next || null) : null)),
        st.promptDiffData ? renderDiffPre(st.promptDiffData.diff) : h("div", { class: "prose" }, pd.text || ""),
        context.length ? h("details", null, h("summary", { class: "h3" }, `${t("contextManifestH")} · ${context.length}`),
          h("div", { class: "rows" }, context.map((c) => rowKV(`${c.source}: ${c.ref}`, [c.version && `v${c.version}`, c.status, c.bytes != null && `${c.bytes} B`].filter(Boolean).join(" · ") || "—")))) : null);
    }
    view.append(h("div", { class: "split" }, listEl, mainEl));
  }

  // ---------------------------------------------------------------- View 9: Workflows
  function openStartWorkflowDialog() {
    const templates = (st.state && st.state.templates) || [];
    const tasks = (st.proj && st.proj.tasks) || [];
    const tplSel = h("select", null, templates.map((tp) => h("option", { value: tp.id, selected: tp.id === "feature" }, `${tp.id} — ${tp.name} (${tp.rigor})`)));
    const taskSel = h("select", null, h("option", { value: "" }, t("noneL")), tasks.map((tk) => h("option", { value: tk.id }, `${tk.id} · ${tk.title}`)));
    const titleInp = h("input", { type: "text" });
    const riskSel = h("select", null, RISKS.map((r) => h("option", { value: r, selected: r === "medium" }, r)));
    const sizeSel = h("select", null, SIZES.map((sz) => h("option", { value: sz, selected: sz === "medium" }, sz)));
    const defRigor = (st.proj && st.proj.project && st.proj.project.rigor) || "standard";
    const rigorSel = h("select", null, RIGORS.map((rg) => h("option", { value: rg, selected: rg === defRigor }, rg)));
    const stagesBox = h("div", { class: "msg" }, "Loading template stages…");

    async function refreshTemplateStages() {
      if (!tplSel.value) return;
      const res = await call("/api/templates", { op: { id: tplSel.value } });
      if (res.ok === false || !res.template) {
        stagesBox.replaceChildren(h("span", { class: "muted" }, (res && res.error) || "—"));
        return;
      }
      const stages = res.template.stages || [];
      stagesBox.replaceChildren(
        h("b", null, `${t("templateStagesH")} (${stages.length}) — ${res.template.summary || ""}`),
        h("ul", null, stages.map((sg) => h("li", null,
          `${sg.name} (${sg.id}) · role: ${sg.role}`,
          (sg.produces && sg.produces.length) ? ` · produces: ${sg.produces.join(", ")}` : "",
          (sg.evidence && sg.evidence.length) ? ` · evidence: ${sg.evidence.join(", ")}` : "",
          sg.approval ? " · [user approval]" : ""))));
    }
    tplSel.addEventListener("change", refreshTemplateStages);
    refreshTemplateStages();

    openChangeDialog({
      title: t("startWorkflow"),
      buildFields: () => h("div", { class: "msgs" },
        h("div", { class: "two" }, field("Template", tplSel), field(t("taskPanel"), taskSel)),
        field(t("colTitle"), titleInp),
        h("div", { class: "three" }, field("Risk", riskSel), field("Size", sizeSel), field(t("rigor"), rigorSel)),
        stagesBox),
      buildOp: () => {
        const op = {
          action: "run.start",
          template: tplSel.value,
          risk: riskSel.value,
          size: sizeSel.value,
          rigor: rigorSel.value,
        };
        if (taskSel.value) op.task = taskSel.value;
        if (titleInp.value.trim()) op.title = titleInp.value.trim();
        return op;
      },
      onApplied: async (res) => {
        if (res.run && res.run.id) await loadRunDetail(res.run.id, false);
      },
    });
  }

  function openRunCompleteDialog(run, stageDef) {
    const arts = ((st.proj && st.proj.artifacts) || []).filter((a) => a.status !== "rejected");
    const wantedKinds = new Set((stageDef && stageDef.produces) || []);
    const checks = new Map();
    const noteInp = h("input", { type: "text", placeholder: t("noteL") });

    openChangeDialog({
      title: `${t("completeStageBtn")} · ${run.id} (${stageDef ? stageDef.name : ""})`,
      autoPreview: true,
      buildFields: (invalidate) => h("div", { class: "msgs" },
        arts.length ? h("div", null,
          h("div", { class: "h3" }, t("outputsL")),
          h("div", { class: "crit-list" }, arts.map((a) => {
            const cb = h("input", { type: "checkbox", onchange: invalidate });
            checks.set(a.id, cb);
            const matches = wantedKinds.has(a.kind);
            return h("label", { class: "crit-item" + (matches ? " met" : "") },
              cb,
              h("span", null, `${a.id} (${a.kind}, ${a.status}) · ${a.title}`),
              matches ? h("span", { class: "chip ok" }, "produces") : null);
          }))) : null,
        field(t("noteL"), noteInp)),
      buildOp: () => {
        const outputs = [];
        for (const [aid, cb] of checks.entries()) if (cb.checked) outputs.push(aid);
        const op = { action: "run.complete", run: run.id };
        if (stageDef && stageDef.id) op.stage = stageDef.id;
        if (outputs.length) op.outputs = outputs;
        if (noteInp.value.trim()) op.note = noteInp.value.trim();
        return op;
      },
    });
  }

  function openRunApprovalDialog(runId, stageId, actionName) {
    const isReject = actionName === "run.reject";
    const noteInp = h("input", { type: "text", placeholder: isReject ? t("reasonL") : t("noteL") });
    openChangeDialog({
      title: `${isReject ? t("rejectBtn") : t("approveBtn")} · ${runId} (${stageId || ""})`,
      userApproval: true,
      autoPreview: true,
      buildFields: () => field(isReject ? t("reasonL") : t("noteL"), noteInp),
      buildOp: () => {
        const op = { action: actionName, run: runId };
        if (stageId) op.stage = stageId;
        if (noteInp.value.trim()) op.note = noteInp.value.trim();
        return op;
      },
    });
  }

  function openRunSimpleOpDialog(run, actionName, label, requireNote, pickStage) {
    const noteInp = h("input", { type: "text", required: Boolean(requireNote), placeholder: requireNote ? t("reasonReq") : t("noteL") });
    const stageSel = h("select", null, (run.stages || []).map((sg) => h("option", { value: sg.id }, `${sg.id} (${sg.state})`)));
    openChangeDialog({
      title: `${label} · ${run.id}`,
      autoPreview: !requireNote,
      buildFields: () => h("div", { class: "msgs" },
        pickStage ? field(t("stage"), stageSel) : null,
        field(requireNote ? t("reasonReq") : t("noteL"), noteInp)),
      buildOp: () => {
        const op = { action: actionName, run: run.id };
        if (pickStage) op.stage = stageSel.value;
        if (noteInp.value.trim()) op.note = noteInp.value.trim();
        return op;
      },
    });
  }

  function openAssignmentDialog(run, curStageId) {
    const stages = run.definition || [];
    const roles = (st.state && st.state.roles) || [];
    const tasks = (st.proj && st.proj.tasks) || [];
    const stageSel = h("select", null, stages.map((sg) => h("option", { value: sg.id, selected: sg.id === curStageId }, `${sg.id} — ${sg.name}`)));
    const roleSel = h("select", null, roles.map((r) => h("option", { value: r.id }, `${r.id} — ${r.name}`)));
    const taskSel = h("select", null, h("option", { value: "" }, t("noneL")), tasks.map((tk) => h("option", { value: tk.id, selected: tk.id === run.task }, `${tk.id} · ${tk.title}`)));
    const workerInp = h("input", { type: "text", placeholder: "worker name or primary" });
    const noteInp = h("input", { type: "text", placeholder: t("noteL") });
    openChangeDialog({
      title: `${t("addAssignBtn")} · ${run.id}`,
      buildFields: () => h("div", { class: "msgs" },
        h("div", { class: "two" }, field(t("stage"), stageSel), field(t("role"), roleSel)),
        h("div", { class: "two" }, field(t("taskPanel"), taskSel), field("Worker", workerInp)),
        field(t("noteL"), noteInp)),
      buildOp: () => {
        const op = { action: "assignment", run: run.id, stage: stageSel.value, role: roleSel.value };
        if (taskSel.value) op.task = taskSel.value;
        if (workerInp.value.trim()) op.worker = workerInp.value.trim();
        if (noteInp.value.trim()) op.note = noteInp.value.trim();
        return op;
      },
    });
  }

  const STAGE_TONE = { passed: "ok", active: "on", waiting_approval: "amber", failed: "bad" };
  const RUN_TONE = { completed: "ok", running: "on", waiting_approval: "amber", waiting_input: "amber", failed: "bad" };
  function renderPipeline(stages) {
    return h("div", { class: "pipeline" }, (stages || []).map((sg) => h("div", { class: `pstage s-${sg.state}` },
      h("span", null, sg.name || sg.id),
      h("span", { class: "st" }, dot(STAGE_TONE[sg.state]), t("sst-" + sg.state), sg.iterations > 1 ? ` ×${sg.iterations}` : null))));
  }

  function runActions(run, stageDef) {
    const s0 = run.state;
    const act = (label, onclick, cls) => h("button", { class: "act" + (cls ? " " + cls : ""), type: "button", onclick }, label);
    const op = (action, label, note, pick) => () => openRunSimpleOpDialog(run, action, label, note, pick);
    const any = (...states) => states.includes(s0);
    const main = [
      any("running") ? act(t("completeStageBtn"), () => openRunCompleteDialog(run, stageDef), "primary") : null,
      any("waiting_approval") ? act(t("approveBtn"), () => openRunApprovalDialog(run.id, stageDef && stageDef.id, "run.approve"), "primary") : null,
      any("waiting_approval") ? act(t("rejectBtn"), () => openRunApprovalDialog(run.id, stageDef && stageDef.id, "run.reject")) : null,
      any("paused", "waiting_input") ? act(t("resumeBtn"), op("run.resume", t("resumeBtn"), false, false), "primary") : null,
      any("failed", "waiting_input") ? act(t("retryBtn"), op("run.retry", t("retryBtn"), false, false), any("failed") ? "primary" : "") : null,
    ].filter(Boolean);
    const more = [
      any("running", "waiting_approval") ? ["run.fail", t("failStageBtn"), true, false] : null,
      any("running") && stageDef && stageDef.optional ? ["run.skip", t("skipStageBtn"), true, false] : null,
      any("running") ? ["run.input", t("reqInputBtn"), true, false] : null,
      any("running", "waiting_approval", "waiting_input") ? ["run.pause", t("pauseBtn"), false, false] : null,
      any("running", "waiting_input", "paused", "failed", "completed") ? ["run.rerun", t("rerunBtn"), true, true] : null,
      !any("cancelled", "completed") ? ["run.cancel", t("cancelRunBtn"), true, false] : null,
    ].filter(Boolean);
    return h("div", { class: "acciones" }, main, more.length ? h("select", {
      class: "move", "aria-label": t("moreActions"),
      onchange: (ev) => { const x = more[Number(ev.target.value)]; ev.target.value = ""; if (x) op(...x)(); },
    }, h("option", { value: "" }, t("moreActions")), more.map((x, n) => h("option", { value: String(n) }, x[1]))) : null);
  }

  function renderWorkflowsView(view) {
    const runs = (st.proj && st.proj.run_details) || [];
    if (!runs.length) {
      view.append(h("div", { class: "empty" }, h("b", null, t("noRuns")), t("noRunsText")));
      return;
    }
    const listEl = h("div", { class: "split-list" }, h("div", { class: "in" }, runs.map((r) => h("button", {
      class: "item" + (st.selRun === r.id ? " sel" : ""), type: "button", onclick: () => loadRunDetail(r.id, false),
    }, dot(RUN_TONE[r.state]), h("span", { class: "nm" }, r.title, h("small", null, `${r.id} · ${r.template} · ${t("rst-" + r.state)}`)), h("span", { class: "end" }, ticks(r.progress[0], r.progress[1]))))));

    const mainEl = h("article", { class: "split-main" });
    const rd = st.runDetail;
    if (!rd || !rd.item) mainEl.append(h("div", { class: "empty" }, t("nothingHere")));
    else {
      const run = rd.item;
      const row = runs.find((r) => r.id === run.id) || { stages: [], params: {} };
      const params = row.params || {};
      const stage = rd.stage || null;
      const gate = rd.gate || null;
      const assigns = run.assignments || [];
      const log = (run.log || []).slice().reverse();
      const list = (x) => (x && x.length ? x.join(", ") : null);
      add(mainEl,
        h("header", null,
          h("div", { class: "pin-tipo" }, run.id, h("span", { class: "chip " + (RUN_TONE[run.state] || "") }, t("rst-" + run.state)), row.template),
          h("h2", { class: "pcard-title" }, run.title)),
        renderPipeline(row.stages),
        runActions(run, stage),
        stage ? h("div", null, h("div", { class: "h3" }, `${t("contractH")}: ${stage.name}`),
          stage.purpose ? h("p", { class: "text-2" }, stage.purpose) : null) : null,
        gate ? h("div", { class: "list" },
          (rd.needs_missing || []).map((m) => h("div", { class: "item" }, dot("bad"), h("span", { class: "nm" }, m))),
          (gate.missing || []).map((m) => h("div", { class: "item" }, dot("amber"), h("span", { class: "nm" }, m))),
          (gate.satisfied || []).map((m) => h("div", { class: "item" }, dot("ok"), h("span", { class: "nm text-2" }, m))),
          gate.approval ? h("div", { class: "item" }, dot(gate.approved ? "ok" : "amber"), h("span", { class: "nm" }, t("approvalReqL"))) : null) : null,
        h("details", null, h("summary", { class: "h3" }, t("details")), h("div", { class: "rows" },
          rowKV(t("taskPanel"), row.task),
          params.risk ? rowKV(t("riskL"), t("lv-" + params.risk)) : null,
          params.size ? rowKV(t("sizeL"), t("lv-" + params.size)) : null,
          rowKV(t("rigor"), params.rigor),
          stage ? [rowKV(t("role"), stage.role), rowKV(t("needsL"), list(stage.needs)), rowKV(t("producesL"), list(stage.produces)), rowKV(t("evidenceReqL"), list(stage.evidence)),
            rowKV(t("forbiddenL"), list(stage.forbidden)), stage.on_fail ? rowKV(t("onFailL"), `${stage.on_fail} (max ${stage.max_iterations})`) : null] : null)),
        h("details", { open: assigns.some((x) => !["accepted", "rejected"].includes(x.status)) }, h("summary", { class: "h3" }, `${t("assignmentsH")} · ${assigns.length}`),
          h("div", { class: "msgs" }, assigns.map((as) => h("div", { class: "msg" },
            h("div", { class: "pcard-hd" }, h("span", null, `${as.id} · ${as.stage} (${as.role})`), h("span", { class: "chip" }, as.status)),
            h("div", { class: "muted" }, [as.worker, as.runtime, as.task].filter(Boolean).join(" · ")),
            !["accepted", "rejected"].includes(as.status) ? h("div", { class: "acciones" },
              ["started", "reported", "accepted", "rejected"].filter((x) => x !== as.status).map((x) => h("button", {
                class: "mini", type: "button",
                onclick: () => {
                  const needNote = x === "rejected";
                  const nInp = h("input", { type: "text", required: needNote });
                  openChangeDialog({
                    title: `${as.id} → ${x}`,
                    autoPreview: !needNote,
                    buildFields: () => field(needNote ? t("reasonReq") : t("noteL"), nInp),
                    buildOp: () => ({ action: "assignment", run: run.id, id: as.id, status: x, note: nInp.value.trim() || undefined }),
                  });
                },
              }, x))) : null)),
          h("div", { class: "acciones" }, h("button", { class: "mini", type: "button", onclick: () => openAssignmentDialog(run, stage && stage.id) }, icon("plus"), t("addAssignBtn"))))),
        h("details", null, h("summary", { class: "h3" }, t("runLogH")), h("ul", { class: "bul" }, log.slice(0, 40).map((x) => h("li", null,
          `${fmtWhen(x.at).slice(0, 16)} · ${x.event}${x.stage ? " (" + x.stage + ")" : ""}${x.note ? ": " + x.note : ""}`)))));
    }
    view.append(h("div", { class: "split" }, listEl, mainEl));
  }

  // ---------------------------------------------------------------- View 10: Activity (/api/activity)
  function jumpToTarget(target) {
    if (!target || !st.proj) return;
    if (/^T-\d+$/.test(target)) loadTaskDetail(target, false);
    else if (/^W-\d+$/.test(target)) { st.selRun = target; setView("workflows"); }
    else if (/^P-\d+$/.test(target)) { st.selPrompt = target; setView("prompts"); }
    else if (/^(SPEC|REQ|ADR|K|RISK)-\d+$/.test(target)) { st.selSpec = target; st.specFam = ""; setView("specs"); }
  }

  function renderActivityView(view) {
    const q = fold(st.actQuery);
    const rows = (st.activity || []).filter((ev) => (!st.actBy || ev.by === st.actBy)
      && (!q || fold(`${ev.action} ${ev.target} ${ev.by} ${ev.summary} ${ev.at}`).includes(q)));
    const qInp = h("input", {
      type: "search", "data-search-key": "activity", value: st.actQuery, placeholder: t("actSearchPh"), "aria-label": t("actSearchPh"),
      oninput: (ev) => { st.actQuery = ev.target.value; renderStage(); },
    });
    els.search = qInp;
    view.append(h("div", { class: "find-row center" },
      h("div", { class: "search" }, icon("search"), qInp, h("kbd", null, "/")),
      h("select", { "aria-label": t("colBy"), onchange: (ev) => { st.actBy = ev.target.value; renderStage(); } },
        ["", "user", "agent", "nexo"].map((x) => h("option", { value: x, selected: st.actBy === x }, t("by-" + (x || "all")))))));
    if (!rows.length) { view.append(h("div", { class: "empty" }, t("noActivity"))); return; }
    view.append(h("div", { class: "scroll" },
      h("div", { class: "list center" }, rows.slice(0, st.actLimit).map((ev) => {
        const known = /^(T|W|P|SPEC|REQ|ADR|K|RISK)-\d+$/.test(ev.target || "");
        return h(known ? "button" : "div", { class: "item", type: known ? "button" : null, onclick: known ? () => jumpToTarget(ev.target) : null },
          h("span", { class: "id when" }, fmtWhen(ev.at).slice(5, 16)),
          h("span", { class: "nm" }, ev.summary || ev.action, h("small", null, `${ev.action} · ${t("by-" + ev.by)}`)),
          h("span", { class: "end" }, ev.target));
      })),
      rows.length > st.actLimit ? h("div", { class: "acciones center" }, h("button", { class: "act", type: "button", onclick: () => { st.actLimit += 150; renderStage(); } },
        t("showMore", { n: rows.length - st.actLimit }))) : null));
  }

  // ---------------------------------------------------------------- keyboard shortcuts
  document.addEventListener("keydown", (ev) => {
    const tag = (ev.target && ev.target.tagName) || "";
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(tag);
    if (ev.key === "Escape") {
      if (dialog.open) return;
      if (typing) { ev.target.blur(); return; }
      if (st.selTask) { closeTaskPin(); ev.preventDefault(); return; }
      if (st.side) { st.side = false; renderAll(); ev.preventDefault(); }
      return;
    }
    if (typing || ev.ctrlKey || ev.metaKey || ev.altKey || dialog.open) return;
    if (ev.key === "/") {
      ev.preventDefault();
      if (["specs", "activity"].includes(st.view) && els.search) els.search.focus();
      else if (st.pid) {
        st.side = true;
        if (canFilter()) renderAll();
        else setView("board");
        if (els.search) els.search.focus();
      }
    }
  });

  // ---------------------------------------------------------------- boot
  if (HOST) HOST.reload = () => loadAll(true);
  loadAll(false);
})();
