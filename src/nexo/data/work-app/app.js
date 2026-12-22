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
      brand: "Nexo",
      projects: "Projects", overview: "Overview", board: "Board", table: "Table", plan: "Plan",
      specs: "Specs", prompts: "Prompts", workflows: "Workflows", activity: "Activity",
      filters: "Filters", theme: "Theme", reload: "Reload", close: "Close", search: "Search",
      searchPh: "Filter tasks (/ to focus)", actSearchPh: "Filter activity by action, target, actor or text",
      specSearchPh: "Filter artifacts", allProjects: "All projects", pickProject: "Select project",
      newProject: "New project", editProject: "Edit project", newTask: "New task", editTask: "Edit task",
      newMilestone: "New milestone", addArtifact: "Add artifact", editArtifact: "Edit artifact",
      genPrompt: "Generate prompt", startWorkflow: "Start workflow", startSession: "New session",
      contextPack: "Context", copy: "Copy", copied: "Copied to clipboard",
      notSetUp: "Project workspace not set up",
      notSetUpText: "This vault has no project workspace yet. Ask your agent: \"set up a project for this repository\" (or run nexo work init).",
      noProjects: "No projects yet",
      noProjectsText: "Ask your agent: \"set up a project for this repository\", or create one below.",
      agentHint: "Tip: ask your agent \"set up a project for this repository\" to inspect a checkout and populate tasks and specs.",
      noRes: "Could not load", saved: "Change applied",
      conflict: "The project changed since it was read. Reloaded latest data; please review and try again.",
      previewBtn: "Preview change", applyBtn: "Apply change", confirmApproveBtn: "Confirm approval",
      cancelBtn: "Cancel", previewTitle: "Server preview", previewPlanned: "Ready to apply (preview passed)",
      previewRefused: "Refused by server", gateUnmetTitle: "Stage gate not met",
      gateMissing: "Missing to complete stage", gateSatisfied: "Satisfied",
      warningsH: "Warnings", userApprovalBanner: "User approval required",
      userApprovalNote: "Only the user may perform this action. Clicking Confirm sends this decision with \"by\": \"user\".",
      // Epistemic / lifecycle layers (Deliverable 11)
      lyDiscuss: "1 · Discussion", lyDiscussSub: "Sessions & ideation (exploratory)",
      lySpec: "2 · Approved spec", lySpecSub: "Binding requirements & decisions",
      lyPrompt: "3 · Instructions", lyPromptSub: "Composed implementation prompts",
      lyExec: "4 · Active execution", lyExecSub: "Workflow runs & in-progress work",
      lyValid: "5 · Validation", lyValidSub: "Captured checks vs reported claims",
      lyAccept: "6 · Accepted results", lyAcceptSub: "Verified done tasks",
      badgeDiscuss: "Discussion", badgeApprovedSpec: "Approved spec", badgeUnapprovedSpec: "Unapproved draft/proposal",
      badgeKnowledge: "Project knowledge", badgeRisk: "Risk", badgePrompt: "Prompt instructions",
      badgeExec: "Active execution", badgeCaptured: "Captured by Nexo", badgeClaim: "Reported claim",
      badgeAccepted: "Accepted result",
      // Task states & phases
      "st-backlog": "Backlog", "st-ready": "Ready", "st-in_progress": "In progress", "st-blocked": "Blocked",
      "st-in_review": "In review", "st-verification": "Verification", "st-done": "Done", "st-cancelled": "Cancelled",
      "ph-planned": "Planned", "ph-executing": "Executing", "ph-blocked": "Blocked",
      "ph-implemented": "Implemented", "ph-accepted": "Accepted", "ph-cancelled": "Cancelled",
      // Priorities & verification
      "pr-urgent": "Urgent", "pr-high": "High", "pr-medium": "Medium", "pr-low": "Low", "pr-none": "None",
      "vr-none": "unverified", "vr-pending": "verif: pending", "vr-passed": "verified", "vr-failed": "verif: failed", "vr-waived": "waived",
      // Artifact families & states
      "fam-spec": "Specifications & requirements", "fam-decision": "Decisions (ADR)",
      "fam-knowledge": "Project knowledge", "fam-risk": "Risks",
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
      openTasks: "Open tasks", activeRuns: "Active runs", doneTasks: "Done", verifiedTasks: "Verified",
      totalTasks: "Total", stage: "Stage", status: "Status", priority: "Priority", rigor: "Rigor",
      type: "Type", target: "Target", start: "Start", repository: "Repository", stack: "Stack",
      purpose: "Purpose", description: "Description", objectives: "Objectives", instructions: "Instructions",
      approvalsH: "Pending user approvals", noApprovals: "No items waiting for your approval.",
      milestonesH: "Milestones", noMilestones: "No milestones recorded.", blockingReasons: "Blocking close",
      closeMilestone: "Close milestone", reopenMilestone: "Reopen", readyH: "Ready to start",
      blockedH: "Blocked", waitingH: "Waiting on dependencies", overdueH: "Overdue",
      awaitVerifH: "Awaiting verification", claimsH: "Unverified reported claims",
      risksH: "Risks", noRisks: "No active risks.", sessionsH: "Sessions (discussion & implementation)",
      recentH: "Recent activity", allActivity: "View all",
      // Board & Table
      moveTo: "Move to…", waitsFor: "Waits:", criteriaShort: "Crit", showMore: "Show more ({n} remaining)",
      showArchived: "Show archived", archivedBadge: "Archived", groupBy: "Group:", noGroup: "No grouping",
      clearFilters: "Clear filters", allL: "All", noneL: "(none)", noTasksMatch: "No tasks match the current filters.",
      colId: "ID", colTitle: "Title", colStatus: "Status", colPriority: "Priority", colDue: "Due",
      colMilestone: "Milestone", colRole: "Role", colVerif: "Verification", colUpdated: "Updated",
      // Task panel
      taskPanel: "Task", kind: "Kind", role: "Role", assignee: "Assignee", milestone: "Milestone",
      due: "Due date", estimate: "Estimate", actual: "Actual", labels: "Labels", paths: "Owned paths",
      requirements: "Requirements", checks: "Required checks", linkedRun: "Workflow run", linkedPrompt: "Prompt",
      transitionsH: "Move status", criteriaH: "Acceptance criteria", noCriteria: "No acceptance criteria defined.",
      depsH: "Dependencies", noDeps: "No dependencies.", evidenceH: "Verification & evidence",
      noEvidence: "No evidence recorded.", addEvidence: "Record evidence", waiveBtn: "Waive verification",
      archiveBtn: "Archive", restoreBtn: "Restore", commentsH: "Comments", noComments: "No comments yet.",
      addCommentPh: "Write a comment…", addCommentBtn: "Add comment", historyH: "History",
      traceBtn: "Traceability", impactBtn: "Impact analysis", reasonL: "Reason", noteL: "Note (optional)",
      reasonReq: "Reason (required)",
      // Plan
      planScope: "Scope:", wholeProject: "Whole project", criticalPathH: "Critical path",
      noCriticalPath: "No open dependency chain.", wavesH: "Parallel execution waves",
      parallelSafe: "Parallel-safe groups", waveNotes: "Scope & path notes", noWaves: "No open tasks to schedule.",
      kickoffH: "Kickoff", kickoffSub: "What you settle with your agent before anyone writes code.", kickoffReady: "ready",
      koMissing: "missing", koOptional: "optional", coverageH: "Requirement coverage",
      coverageSub: "Every item that must be delivered, and the tasks that fulfil it.", noRequirements: "No requirements yet.",
      "cov-uncovered": "no task", "cov-planned": "planned", "cov-implemented": "implemented", "cov-accepted": "accepted",
      course: "Course", "src-assignment": "Assignment", "src-rubric": "Rubric", "src-theory": "Theory",
      "src-practice": "Practice", "src-reference": "Reference",
      lanesH: "Work lanes", lanesSub: "How the open work splits into branches and agents under your orchestration profile. Nexo starts nothing.",
      laneLead: "Lead: your chat", laneNoBranch: "no branch", laneRound: "Round", noLanes: "Nothing big enough to delegate: the lead does it.",
      laneLeadSub: "Kickoff, plan, prompts, design, security, integration and acceptance, plus the tasks kept here:",
      // Specs
      allFamilies: "All families", bodyH: "Content", linksH: "Linked artifacts", revisionsH: "Revisions",
      proposeBtn: "Propose", approveBtn: "Approve", rejectBtn: "Reject", supersedeBtn: "Supersede",
      toDraftBtn: "Back to draft", supersededByL: "Superseded by (artifact ID)", privateL: "Private (exclude from default prompts)",
      // Prompts
      versionsH: "Versions", checkFreshBtn: "Check freshness", diffWithL: "Diff against:", noDiff: "Text view",
      editVersionBtn: "Edit as new version", regenBtn: "New generated version", supersedeVerBtn: "Supersede",
      freshOk: "Fresh: prompt context matches current project state.",
      freshStale: "Stale context detected:", gapsH: "Gaps", blockingBadge: "Blocking",
      assumptionsH: "Assumptions", contextManifestH: "Context manifest", promptTextH: "Prompt text",
      acceptGapsL: "Accept unresolved blocking gaps (approve anyway)", intentL: "Intent / extra instructions",
      includeRepoL: "Inspect repository files",
      // Workflows
      contractH: "Current stage contract", gateH: "Stage gate", stageActionsH: "Stage & run actions",
      completeStageBtn: "Complete stage", failStageBtn: "Fail stage", reqInputBtn: "Request input",
      pauseBtn: "Pause", resumeBtn: "Resume", retryBtn: "Retry stage", rerunBtn: "Re-run stage…",
      skipStageBtn: "Skip stage", cancelRunBtn: "Cancel run", outputsL: "Link output artifacts to this stage",
      assignmentsH: "Worker assignments", addAssignBtn: "Add assignment", runLogH: "Run log",
      templateStagesH: "Template stages", needsL: "Needs", producesL: "Produces", evidenceReqL: "Evidence",
      approvalReqL: "User approval", forbiddenL: "Forbidden", onFailL: "On fail →", attemptsL: "att", iterL: "iter",
      // Activity
      colWhen: "When", colBy: "By", colAction: "Action", colTarget: "Target", colSummary: "Summary",
      noActivity: "No activity recorded yet.",
    },
    es: {
      brand: "Nexo",
      projects: "Proyectos", overview: "Resumen", board: "Tablero", table: "Tabla", plan: "Plan",
      specs: "Especificación", prompts: "Prompts", workflows: "Flujos", activity: "Actividad",
      filters: "Filtros", theme: "Tema", reload: "Recargar", close: "Cerrar", search: "Buscar",
      searchPh: "Filtrar tareas (/ para buscar)", actSearchPh: "Filtrar actividad por acción, destino, autor o texto",
      specSearchPh: "Filtrar artefactos", allProjects: "Todos los proyectos", pickProject: "Elegir proyecto",
      newProject: "Nuevo proyecto", editProject: "Editar proyecto", newTask: "Nueva tarea", editTask: "Editar tarea",
      newMilestone: "Nuevo hito", addArtifact: "Agregar artefacto", editArtifact: "Editar artefacto",
      genPrompt: "Generar prompt", startWorkflow: "Iniciar flujo", startSession: "Nueva sesión",
      contextPack: "Contexto", copy: "Copiar", copied: "Copiado al portapapeles",
      notSetUp: "Espacio de proyectos no configurado",
      notSetUpText: "Esta bóveda todavía no tiene espacio de proyectos. Pedile a tu agente: \"configurá un proyecto para este repositorio\" (o ejecutá nexo work init).",
      noProjects: "Todavía no hay proyectos",
      noProjectsText: "Pedile a tu agente: \"configurá un proyecto para este repositorio\", o creá uno abajo.",
      agentHint: "Consejo: pedile a tu agente \"configurá un proyecto para este repositorio\" para inspeccionar el código y cargar tareas y especificaciones.",
      noRes: "No se pudo cargar", saved: "Cambio aplicado",
      conflict: "El proyecto cambió desde que fue leído. Se recargaron los datos actuales; revisá e intentá de nuevo.",
      previewBtn: "Previsualizar", applyBtn: "Aplicar cambio", confirmApproveBtn: "Confirmar aprobación",
      cancelBtn: "Cancelar", previewTitle: "Vista previa del servidor", previewPlanned: "Listo para aplicar (validación correcta)",
      previewRefused: "Rechazado por el servidor", gateUnmetTitle: "Compuerta de etapa no cumplida",
      gateMissing: "Falta para completar la etapa", gateSatisfied: "Cumplido",
      warningsH: "Avisos", userApprovalBanner: "Requiere aprobación del usuario",
      userApprovalNote: "Solo el usuario puede realizar esta acción. Confirmar envía la decisión con \"by\": \"user\".",
      lyDiscuss: "1 · Discusión", lyDiscussSub: "Sesiones e ideación (exploratorio)",
      lySpec: "2 · Especif. aprobada", lySpecSub: "Requisitos y decisiones vigentes",
      lyPrompt: "3 · Instrucciones", lyPromptSub: "Prompts de implementación compuestos",
      lyExec: "4 · Ejecución activa", lyExecSub: "Flujos activos y tareas en curso",
      lyValid: "5 · Validación", lyValidSub: "Evidencia capturada vs declarada",
      lyAccept: "6 · Resultados aceptados", lyAcceptSub: "Tareas terminadas y verificadas",
      badgeDiscuss: "Discusión", badgeApprovedSpec: "Especificación aprobada", badgeUnapprovedSpec: "Borrador/propuesta sin aprobar",
      badgeKnowledge: "Conocimiento", badgeRisk: "Riesgo", badgePrompt: "Instrucciones (prompt)",
      badgeExec: "Ejecución activa", badgeCaptured: "Capturada por Nexo", badgeClaim: "Declaración sin captura",
      badgeAccepted: "Resultado aceptado",
      "st-backlog": "Backlog", "st-ready": "Lista", "st-in_progress": "En curso", "st-blocked": "Bloqueada",
      "st-in_review": "En revisión", "st-verification": "Verificación", "st-done": "Hecha", "st-cancelled": "Cancelada",
      "ph-planned": "Planificada", "ph-executing": "Ejecutando", "ph-blocked": "Bloqueada",
      "ph-implemented": "Implementada", "ph-accepted": "Aceptada", "ph-cancelled": "Cancelada",
      "pr-urgent": "Urgente", "pr-high": "Alta", "pr-medium": "Media", "pr-low": "Baja", "pr-none": "Sin prio",
      "vr-none": "sin verif.", "vr-pending": "verif: pend.", "vr-passed": "verificada", "vr-failed": "verif: falló", "vr-waived": "eximida",
      "fam-spec": "Especificaciones y requisitos", "fam-decision": "Decisiones (ADR)",
      "fam-knowledge": "Conocimiento del proyecto", "fam-risk": "Riesgos",
      "ast-draft": "Borrador", "ast-proposed": "Propuesto", "ast-approved": "Aprobado",
      "ast-superseded": "Reemplazado", "ast-rejected": "Rechazado",
      "pst-draft": "Borrador", "pst-generated": "Generado", "pst-edited": "Editado",
      "pst-approved": "Aprobado", "pst-executed": "Ejecutado", "pst-superseded": "Reemplazado",
      "rst-running": "En curso", "rst-waiting_approval": "Esperando aprobación", "rst-waiting_input": "Esperando datos",
      "rst-paused": "Pausado", "rst-failed": "Fallido", "rst-cancelled": "Cancelado", "rst-completed": "Completado",
      "sst-pending": "Pendiente", "sst-active": "Activa", "sst-waiting_approval": "Esp. aprobación",
      "sst-passed": "Aprobada", "sst-failed": "Fallida", "sst-skipped": "Omitida",
      openTasks: "Tareas abiertas", activeRuns: "Flujos activos", doneTasks: "Hechas", verifiedTasks: "Verificadas",
      totalTasks: "Total", stage: "Etapa", status: "Estado", priority: "Prioridad", rigor: "Rigor",
      type: "Tipo", target: "Objetivo", start: "Inicio", repository: "Repositorio", stack: "Stack",
      purpose: "Propósito", description: "Descripción", objectives: "Objetivos", instructions: "Instrucciones",
      approvalsH: "Aprobaciones pendientes del usuario", noApprovals: "No hay elementos esperando tu aprobación.",
      milestonesH: "Hitos", noMilestones: "No hay hitos registrados.", blockingReasons: "Impide cerrar",
      closeMilestone: "Cerrar hito", reopenMilestone: "Reabrir", readyH: "Listas para empezar",
      blockedH: "Bloqueadas", waitingH: "Esperando dependencias", overdueH: "Vencidas",
      awaitVerifH: "Esperando verificación", claimsH: "Declaraciones no verificadas",
      risksH: "Riesgos", noRisks: "Sin riesgos activos.", sessionsH: "Sesiones (discusión e implementación)",
      recentH: "Actividad reciente", allActivity: "Ver toda",
      moveTo: "Mover a…", waitsFor: "Espera:", criteriaShort: "Crit", showMore: "Mostrar más ({n} restantes)",
      showArchived: "Mostrar archivadas", archivedBadge: "Archivada", groupBy: "Agrupar:", noGroup: "Sin agrupar",
      clearFilters: "Limpiar filtros", allL: "Todos", noneL: "(ninguno)", noTasksMatch: "Ninguna tarea coincide con los filtros.",
      colId: "ID", colTitle: "Título", colStatus: "Estado", colPriority: "Prioridad", colDue: "Vence",
      colMilestone: "Hito", colRole: "Rol", colVerif: "Verificación", colUpdated: "Actualizada",
      taskPanel: "Tarea", kind: "Clase", role: "Rol", assignee: "Asignado", milestone: "Hito",
      due: "Fecha límite", estimate: "Estimación", actual: "Real", labels: "Etiquetas", paths: "Rutas propias",
      requirements: "Requisitos", checks: "Chequeos requeridos", linkedRun: "Flujo", linkedPrompt: "Prompt",
      transitionsH: "Cambiar estado", criteriaH: "Criterios de aceptación", noCriteria: "Sin criterios de aceptación.",
      depsH: "Dependencias", noDeps: "Sin dependencias.", evidenceH: "Verificación y evidencia",
      noEvidence: "Sin evidencia registrada.", addEvidence: "Registrar evidencia", waiveBtn: "Eximir verificación",
      archiveBtn: "Archivar", restoreBtn: "Restaurar", commentsH: "Comentarios", noComments: "Sin comentarios.",
      addCommentPh: "Escribí un comentario…", addCommentBtn: "Comentar", historyH: "Historial",
      traceBtn: "Trazabilidad", impactBtn: "Impacto", reasonL: "Motivo", noteL: "Nota (opcional)",
      reasonReq: "Motivo (obligatorio)",
      planScope: "Alcance:", wholeProject: "Todo el proyecto", criticalPathH: "Camino crítico",
      noCriticalPath: "Sin cadena de dependencias abiertas.", wavesH: "Olas de ejecución en paralelo",
      parallelSafe: "Grupos seguros en paralelo", waveNotes: "Notas de alcance y rutas", noWaves: "No hay tareas abiertas para planificar.",
      kickoffH: "Arranque", kickoffSub: "Lo que definís con tu agente antes de que alguien escriba código.", kickoffReady: "listo",
      "ko-assignment": "La consigna está identificada", "ko-course-rules": "Las reglas de la materia están registradas",
      "ko-brief": "El resumen del proyecto está aprobado", "ko-requirements": "Cada ítem de la consigna es un requisito aprobado",
      "ko-deliveries": "Las entregas tienen contenido", "ko-dod": "La definición de terminado está aprobada",
      "ko-test-strategy": "Cómo se prueba está aprobado", "ko-repository": "El código tiene su repositorio Git, fuera de la bóveda",
      "ko-questions": "No hay preguntas bloqueantes abiertas", "ko-worker-commits": "Está decidido si los workers pueden hacer commits en su rama",
      koMissing: "falta", koOptional: "opcional", coverageH: "Cobertura de requisitos",
      coverageSub: "Cada ítem que hay que entregar y las tareas que lo cumplen.", noRequirements: "Todavía no hay requisitos.",
      "cov-uncovered": "sin tarea", "cov-planned": "planificado", "cov-implemented": "implementado", "cov-accepted": "aceptado",
      course: "Materia", "src-assignment": "Consigna", "src-rubric": "Rúbrica", "src-theory": "Teoría",
      "src-practice": "Práctica", "src-reference": "Referencia",
      lanesH: "Ramas de trabajo", lanesSub: "Cómo se reparte el trabajo abierto en ramas y agentes según tu perfil de orquestación. Nexo no inicia nada.",
      laneLead: "Principal: tu chat", laneNoBranch: "sin rama", laneRound: "Ronda", noLanes: "Nada alcanza el tamaño para delegarse: lo hace el agente principal.",
      laneLeadSub: "Arranque, plan, prompts, diseño, seguridad, integración y aceptación, más las tareas que quedan acá:",
      allFamilies: "Todas las familias", bodyH: "Contenido", linksH: "Artefactos vinculados", revisionsH: "Revisiones",
      proposeBtn: "Proponer", approveBtn: "Aprobar", rejectBtn: "Rechazar", supersedeBtn: "Reemplazar",
      toDraftBtn: "Volver a borrador", supersededByL: "Reemplazado por (ID de artefacto)", privateL: "Privado (excluir de prompts por defecto)",
      versionsH: "Versiones", checkFreshBtn: "Verificar vigencia", diffWithL: "Comparar con:", noDiff: "Ver texto",
      editVersionBtn: "Editar como nueva versión", regenBtn: "Generar nueva versión", supersedeVerBtn: "Reemplazar",
      freshOk: "Vigente: el contexto del prompt coincide con el proyecto actual.",
      freshStale: "Contexto desactualizado:", gapsH: "Vacíos (gaps)", blockingBadge: "Bloqueante",
      assumptionsH: "Supuestos", contextManifestH: "Manifiesto de contexto", promptTextH: "Texto del prompt",
      acceptGapsL: "Aceptar vacíos bloqueantes sin resolver (aprobar igual)", intentL: "Intención / instrucciones extra",
      includeRepoL: "Inspeccionar archivos del repositorio",
      contractH: "Contrato de la etapa actual", gateH: "Compuerta de etapa", stageActionsH: "Acciones de etapa y flujo",
      completeStageBtn: "Completar etapa", failStageBtn: "Fallar etapa", reqInputBtn: "Pedir datos",
      pauseBtn: "Pausar", resumeBtn: "Reanudar", retryBtn: "Reintentar etapa", rerunBtn: "Re-ejecutar etapa…",
      skipStageBtn: "Omitir etapa", cancelRunBtn: "Cancelar flujo", outputsL: "Vincular artefactos producidos a esta etapa",
      assignmentsH: "Asignaciones de trabajadores", addAssignBtn: "Agregar asignación", runLogH: "Registro del flujo",
      templateStagesH: "Etapas de la plantilla", needsL: "Requiere", producesL: "Produce", evidenceReqL: "Evidencia",
      approvalReqL: "Aprobación del usuario", forbiddenL: "Prohibido", onFailL: "Si falla →", attemptsL: "int", iterL: "iter",
      colWhen: "Cuándo", colBy: "Por", colAction: "Acción", colTarget: "Destino", colSummary: "Resumen",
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
    reload: "M20 11a8 8 0 1 1-2.3-5.7M20 4v5h-5",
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
  const PROJECT_VIEWS = ["overview", "board", "table", "plan", "specs", "prompts", "workflows", "activity"];
  const TASK_PHASES = {
    backlog: "planned", ready: "planned", in_progress: "executing", blocked: "blocked",
    in_review: "implemented", verification: "implemented", done: "accepted", cancelled: "cancelled",
  };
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
    view: session.get("nexo-work-view") || "projects",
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

  function statusChip(status) {
    const cls = { done: "ok", in_progress: "amber", blocked: "bad", in_review: "blue", verification: "blue" }[status] || "";
    return h("span", { class: "chip" + (cls ? " " + cls : "") }, t("st-" + status));
  }
  function phaseChip(phase) {
    const cls = { accepted: "ok", executing: "amber", blocked: "bad", implemented: "blue" }[phase] || "";
    return h("span", { class: "chip" + (cls ? " " + cls : "") }, t("ph-" + phase));
  }
  function prioChip(p) {
    const cls = { urgent: "bad", high: "amber", medium: "blue" }[p] || "";
    return h("span", { class: "chip" + (cls ? " " + cls : "") }, t("pr-" + (p || "medium")));
  }
  function verifChip(v) {
    const state = v || "none";
    const cls = { passed: "ok", waived: "ok", failed: "bad", pending: "amber" }[state] || "";
    return h("span", { class: "chip" + (cls ? " " + cls : "") }, t("vr-" + state));
  }
  function artStatusChip(status, kind) {
    const fam = kind ? familyOf(kind) : "spec";
    if (status === "approved" && (fam === "spec" || fam === "decision")) {
      return h("span", { class: "chip strong" }, t("badgeApprovedSpec"));
    }
    const cls = { approved: "ok", proposed: "amber", rejected: "bad" }[status] || "dashed";
    return h("span", { class: "chip " + cls }, t("ast-" + status));
  }
  function promptStateChip(state) {
    const cls = { approved: "ok", executed: "blue", generated: "amber", edited: "amber" }[state] || "";
    return h("span", { class: "chip" + (cls ? " " + cls : "") }, t("pst-" + state));
  }
  function runStateChip(state) {
    const cls = { completed: "ok", running: "amber", waiting_approval: "amber", waiting_input: "amber", failed: "bad" }[state] || "";
    return h("span", { class: "chip" + (cls ? " " + cls : "") }, t("rst-" + state));
  }
  function stageStateChip(state) {
    const cls = { passed: "ok", active: "blue", waiting_approval: "amber", failed: "bad" }[state] || "";
    return h("span", { class: "chip" + (cls ? " " + cls : "") }, t("sst-" + state));
  }
  function evidenceSourceChip(ev) {
    if (ev.source === "captured") return h("span", { class: "chip ok" }, t("badgeCaptured"));
    return h("span", { class: "chip amber dashed" }, t("badgeClaim"));
  }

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
    st.view = nextView || (st.view === "projects" ? "overview" : st.view);
    session.set("nexo-work-view", st.view);
    await reloadProject(false);
  }

  async function setView(v) {
    if (v !== "projects" && !st.pid) return;
    st.view = v;
    session.set("nexo-work-view", v);
    if (v !== "board" && v !== "table") st.side = false;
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
    els.rail = h("nav", { class: "rail brk", "aria-label": "Views" });
    els.top = h("header", { class: "top brk" });
    els.side = h("aside", { class: "side", "aria-label": t("filters"), hidden: true });
    els.stage = h("main", { class: "stage" });
    els.pin = h("aside", { class: "pin brk", "aria-live": "polite", hidden: true });
    app.append(els.stage, els.rail, els.top, els.side, els.pin);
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

  function renderChrome() {
    const hasProj = Boolean(st.pid && st.proj);
    const approvals = (hasProj && st.proj.approvals) || [];
    const hasSpecAppr = approvals.some((a) => a.artifact);
    const hasPromptAppr = approvals.some((a) => a.prompt);
    const hasRunAppr = approvals.some((a) => a.run);
    const canFilter = hasProj && (st.view === "board" || st.view === "table");

    put(els.rail,
      railBtn("projects", t("projects"), st.view === "projects", () => setView("projects"), false, false),
      h("hr", { class: "s" }),
      railBtn("overview", t("overview"), st.view === "overview", () => setView("overview"), !hasProj, approvals.length > 0),
      railBtn("board", t("board"), st.view === "board", () => setView("board"), !hasProj, false),
      railBtn("table", t("table"), st.view === "table", () => setView("table"), !hasProj, false),
      railBtn("plan", t("plan"), st.view === "plan", () => setView("plan"), !hasProj, false),
      railBtn("specs", t("specs"), st.view === "specs", () => setView("specs"), !hasProj, hasSpecAppr),
      railBtn("prompts", t("prompts"), st.view === "prompts", () => setView("prompts"), !hasProj, hasPromptAppr),
      railBtn("workflows", t("workflows"), st.view === "workflows", () => setView("workflows"), !hasProj, hasRunAppr),
      railBtn("activity", t("activity"), st.view === "activity", () => setView("activity"), !hasProj, false),
      canFilter ? h("hr", { class: "s" }) : null,
      canFilter ? railBtn("filter", t("filters"), st.side, () => { st.side = !st.side; renderAll(); }, false, hasActiveFilters()) : null,
      h("div", { class: "grow" }),
      h("hr"),
      railBtn("theme", t("theme"), false, toggleTheme, false, false));

    const projects = (st.state.projects || []).filter((p) => !p.error);
    const picker = h("select", {
      class: "proj-pick",
      "aria-label": t("pickProject"),
      onchange: (ev) => selectProject(ev.target.value || null),
    },
    h("option", { value: "", selected: !st.pid }, `— ${t("allProjects")} (${projects.length}) —`),
    projects.map((p) => h("option", { value: p.id, selected: st.pid === p.id }, `${p.name} (${p.id})`)));

    const navViews = hasProj ? ["projects", ...PROJECT_VIEWS] : ["projects"];
    const tabs = navViews.map((v) => {
      const pip = (v === "overview" && approvals.length) || (v === "specs" && hasSpecAppr)
        || (v === "prompts" && hasPromptAppr) || (v === "workflows" && hasRunAppr);
      return h("button", {
        type: "button",
        "aria-current": st.view === v ? "page" : null,
        onclick: () => setView(v),
      }, t(v), pip ? h("span", { class: "dot amber" }) : null);
    });

    const reloadBtn = h("button", {
      class: "sq",
      type: "button",
      title: t("reload"),
      "aria-label": t("reload"),
      onclick: async () => { reloadBtn.classList.add("girando"); await loadAll(true); },
    }, icon("reload"));

    const themeBtn = h("button", {
      class: "sq",
      type: "button",
      title: t("theme"),
      "aria-label": t("theme"),
      onclick: toggleTheme,
    }, icon("theme"));

    put(els.top,
      h("div", { class: "brand-box" },
        h("button", { class: "brand", type: "button", onclick: () => setView("projects") }, mark(), t("brand")),
        picker,
        hasProj ? h("span", { class: "chip" }, st.proj.project.stage) : null),
      h("nav", { class: "nav", "aria-label": "Workspace sections" }, tabs),
      h("div", { class: "meta" },
        hasProj ? h("button", { class: "act", type: "button", onclick: () => openTaskForm(null) }, icon("plus"), t("newTask")) : null,
        hasProj ? h("button", { class: "act", type: "button", onclick: openContextPackDialog }, t("contextPack")) : null,
        canFilter ? h("button", { class: "sq", type: "button", title: t("filters"), "aria-label": t("filters"), onclick: () => { st.side = !st.side; renderAll(); } }, icon("filter")) : null,
        themeBtn,
        reloadBtn));
  }

  function renderAll() {
    document.getElementById("loading").hidden = true;
    app.hidden = false;
    if (!st.state || !st.state.set_up) {
      renderNotSetUp();
      return;
    }
    if (!els.stage || !els.stage.isConnected) buildShell();
    const showSide = st.side && st.pid && (st.view === "board" || st.view === "table");
    const showPin = Boolean(st.selTask && st.taskDetail && st.pid);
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

  function renderStage() {
    const ae = document.activeElement;
    const skey = ae && els.stage && els.stage.contains(ae) && ae.dataset ? ae.dataset.searchKey : null;
    const s0 = skey ? ae.selectionStart : null;
    const s1 = skey ? ae.selectionEnd : null;
    const view = h("div", { class: "view" });
    if (st.view === "projects" || !st.pid || !st.proj) renderProjectsView(view);
    else if (st.view === "overview") renderOverviewView(view);
    else if (st.view === "board") renderBoardView(view);
    else if (st.view === "table") renderTableView(view);
    else if (st.view === "plan") renderPlanView(view);
    else if (st.view === "specs") renderSpecsView(view);
    else if (st.view === "prompts") renderPromptsView(view);
    else if (st.view === "workflows") renderWorkflowsView(view);
    else if (st.view === "activity") renderActivityView(view);
    els.stage.replaceChildren(view);
    if (skey) {
      const next = els.stage.querySelector(`[data-search-key="${skey}"]`);
      if (next) {
        next.focus();
        try { if (s0 != null) next.setSelectionRange(s0, s1); } catch (e) { /* ignore */ }
      }
    }
  }

  // ---------------------------------------------------------------- View 1: Projects
  function renderProjectsView(view) {
    const projects = st.state.projects || [];
    const bar = h("div", { class: "toolbar" },
      h("div", { class: "toolbar-grp" },
        h("span", { class: "h2" }, `${t("projects")} (${projects.length})`),
        st.state.folder ? h("code", { class: "k" }, st.state.folder) : null),
      h("div", { class: "toolbar-grp" },
        h("button", { class: "act primary", type: "button", onclick: () => openProjectForm(null) }, icon("plus"), t("newProject"))));
    view.append(bar);

    const scroll = h("div", { class: "scroll" });
    if (!projects.length) {
      scroll.append(
        h("div", { class: "empty" },
          h("b", null, t("noProjects")),
          h("div", null, t("noProjectsText")),
          h("div", { class: "acciones" },
            h("button", { class: "act primary", type: "button", onclick: () => openProjectForm(null) }, icon("plus"), t("newProject")))));
      view.append(scroll);
      return;
    }

    const grid = h("div", { class: "grid-cards" });
    for (const p of projects) {
      if (p.error) {
        grid.append(h("div", { class: "pcard brk" }, h("b", null, p.id), h("div", { class: "msg err" }, p.error)));
        continue;
      }
      const counts = p.tasks || {};
      const done = counts.done || 0;
      const total = Object.entries(counts).reduce((acc, [k, n]) => (k === "cancelled" ? acc : acc + n), 0);
      const pct = total ? Math.round((done / total) * 100) : 0;
      const barEl = h("div", { class: "bar" }, h("i"));
      barEl.firstChild.style.width = pct + "%";

      grid.append(
        h("div", {
          class: "pcard brk clickable",
          tabindex: "0",
          role: "button",
          "aria-label": `${p.name} (${p.id})`,
          onclick: () => selectProject(p.id, "overview"),
          onkeydown: (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); selectProject(p.id, "overview"); } },
        },
        h("div", { class: "pcard-hd" },
          h("div", null, h("div", { class: "pcard-title" }, p.name), h("div", { class: "muted" }, p.id)),
          prioChip(p.priority || "medium")),
        h("div", { class: "chips" },
          h("span", { class: "chip" }, p.stage || "—"),
          h("span", { class: "chip " + (p.status === "completed" ? "ok" : "blue") }, p.status || "active"),
          p.type ? h("span", { class: "chip" }, p.type) : null),
        barEl,
        h("div", { class: "rows" },
          rowKV(t("openTasks"), String(p.open ?? 0)),
          rowKV(t("doneTasks"), `${done} / ${total}`),
          rowKV(t("activeRuns"), (p.active_runs || []).length ? p.active_runs.join(", ") : "0"),
          p.target ? rowKV(t("target"), p.target) : null)));
    }
    scroll.append(grid, h("div", { class: "notice brk" }, h("b", null, "NEXO"), h("span", { class: "tx" }, t("agentHint"))));
    view.append(scroll);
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
      title: tk ? `${tk.id} · ${tk.title}` : tid,
      onclick: () => loadTaskDetail(tid, false),
    }, h("b", null, tid), tk ? h("span", { class: "text-2" }, tk.title.slice(0, 38) + (tk.title.length > 38 ? "…" : "")) : null);
  }

  function renderOverviewView(view) {
    const d = st.proj;
    const p = d.project;
    const prog = d.progress || { tasks: 0, done: 0, verified: 0, by_status: {} };
    const scroll = h("div", { class: "scroll" });

    // 1. Six epistemic / lifecycle layers strip (Deliverable 11)
    const sessions = d.sessions || [];
    const arts = d.artifacts || [];
    const approvedSpecs = arts.filter((a) => a.status === "approved" && ["spec", "decision"].includes(familyOf(a.kind)));
    const prompts = d.prompts || [];
    const approvedPrompts = prompts.filter((x) => x.approved != null);
    const activeRuns = (d.runs || []).filter((r) => !["cancelled", "completed"].includes(r.state));
    const execTasks = (prog.by_status && prog.by_status.in_progress) || 0;
    const capturedEv = (d.evidence || []).filter((e) => e.source === "captured" && e.status === "passed");
    const claimsEv = (d.evidence || []).filter((e) => e.source !== "captured");

    scroll.append(
      h("div", { class: "layers" },
        h("button", { class: "layer-box layer-discuss", type: "button", onclick: () => openSessionDialog() },
          h("span", { class: "lk" }, t("lyDiscuss")),
          h("span", { class: "ln" }, `${sessions.length}`),
          h("span", { class: "ld" }, t("lyDiscussSub"))),
        h("button", { class: "layer-box layer-spec", type: "button", onclick: () => setView("specs") },
          h("span", { class: "lk" }, t("lySpec")),
          h("span", { class: "ln" }, `${approvedSpecs.length} / ${arts.length}`),
          h("span", { class: "ld" }, t("lySpecSub"))),
        h("button", { class: "layer-box layer-prompt", type: "button", onclick: () => setView("prompts") },
          h("span", { class: "lk" }, t("lyPrompt")),
          h("span", { class: "ln" }, `${approvedPrompts.length} / ${prompts.length}`),
          h("span", { class: "ld" }, t("lyPromptSub"))),
        h("button", { class: "layer-box layer-exec", type: "button", onclick: () => setView("workflows") },
          h("span", { class: "lk" }, t("lyExec")),
          h("span", { class: "ln" }, `${activeRuns.length} · ${execTasks}T`),
          h("span", { class: "ld" }, t("lyExecSub"))),
        h("button", { class: "layer-box layer-valid", type: "button", onclick: () => setView("table") },
          h("span", { class: "lk" }, t("lyValid")),
          h("span", { class: "ln" }, `${capturedEv.length} (${claimsEv.length} claims)`),
          h("span", { class: "ld" }, t("lyValidSub"))),
        h("button", { class: "layer-box layer-accepted", type: "button", onclick: () => setView("board") },
          h("span", { class: "lk" }, t("lyAccept")),
          h("span", { class: "ln" }, `${prog.done} / ${prog.tasks}`),
          h("span", { class: "ld" }, t("lyAcceptSub")))));

    // 2. Pending approvals (if any, prominent at top!)
    const approvals = d.approvals || [];
    const apprCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("approvalsH"), h("span", { class: "chip " + (approvals.length ? "amber" : "ok") }, String(approvals.length))),
      !approvals.length ? h("p", { class: "muted" }, t("noApprovals")) : h("div", { class: "msgs" },
        approvals.map((a) => {
          if (a.run) {
            return h("div", { class: "msg warn" },
              h("div", { class: "pcard-hd" },
                h("span", null, `Workflow ${a.run} · stage `, h("b", null, a.stage)),
                h("div", { class: "acciones" },
                  h("button", { class: "act primary", type: "button", onclick: () => openApprovalDialog(a) }, t("approveBtn")),
                  h("button", { class: "act danger", type: "button", onclick: () => openRunApprovalDialog(a.run, a.stage, "run.reject") }, t("rejectBtn")),
                  h("button", { class: "act", type: "button", onclick: () => { st.selRun = a.run; setView("workflows"); } }, t("workflows")))));
          }
          if (a.artifact) {
            const art = arts.find((x) => x.id === a.artifact);
            return h("div", { class: "msg warn" },
              h("div", { class: "pcard-hd" },
                h("span", null, `${a.artifact} (${a.kind}) · `, h("b", null, art ? art.title : "")),
                h("div", { class: "acciones" },
                  h("button", { class: "act primary", type: "button", onclick: () => openApprovalDialog(a) }, t("approveBtn")),
                  h("button", { class: "act danger", type: "button", onclick: () => openArtifactStatusDialog({ id: a.artifact, kind: a.kind, status: "proposed" }, "rejected") }, t("rejectBtn")),
                  h("button", { class: "act", type: "button", onclick: () => { st.selSpec = a.artifact; setView("specs"); } }, t("specs")))));
          }
          const pr = prompts.find((x) => x.id === a.prompt);
          return h("div", { class: "msg warn" },
            h("div", { class: "pcard-hd" },
              h("span", null, `Prompt ${a.prompt}@v${a.version} · `, h("b", null, pr ? pr.title : "")),
              h("div", { class: "acciones" },
                h("button", { class: "act primary", type: "button", onclick: () => openApprovalDialog(a) }, t("approveBtn")),
                h("button", { class: "act", type: "button", onclick: () => { st.selPrompt = a.prompt; st.selPromptVer = a.version; setView("prompts"); } }, t("prompts")))));
        })));

    // 3. Project metadata & Progress side by side
    const pct = prog.tasks ? Math.round((prog.done / prog.tasks) * 100) : 0;
    const progBar = h("div", { class: "bar" }, h("i"));
    progBar.firstChild.style.width = pct + "%";

    // Kickoff (what must be settled before work starts) and coverage of the requirements
    const ko = d.kickoff || { ready: true, items: [] };
    const koTitle = (i) => (STR[LANG] && STR[LANG]["ko-" + i.id]) || i.title;
    const koDone = ko.items.filter((i) => i.state === "done").length;
    const kickoffCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("kickoffH"),
        h("span", { class: "chip " + (ko.ready ? "ok" : "amber") }, ko.ready ? t("kickoffReady") : `${koDone} / ${ko.items.length}`)),
      h("p", { class: "muted" }, t("kickoffSub")),
      h("div", { class: "msgs" }, ko.items.filter((i) => i.state !== "done").map((i) => h("div", { class: "msg" + (i.required ? " warn" : "") },
        h("div", { class: "pcard-hd" }, h("b", null, koTitle(i)), h("span", { class: "chip" }, t(i.required ? "koMissing" : "koOptional"))),
        i.ask ? h("div", { class: "text-2" }, i.ask) : null,
        i.detail ? h("div", { class: "muted" }, i.detail) : null))),
      h("div", { class: "chips kickoff-done" }, ko.items.filter((i) => i.state === "done").map((i) => h("span", { class: "chip ok" }, "✓ " + koTitle(i)))));
    const cov = d.coverage || { requirements: [], total: 0, counts: {} };
    const covTone = { uncovered: "bad", planned: "", implemented: "blue", accepted: "ok" };
    const coverageCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("coverageH"),
        h("span", { class: "chip " + (cov.counts.uncovered ? "amber" : "ok") }, `${cov.total - (cov.counts.uncovered || 0)} / ${cov.total}`)),
      h("p", { class: "muted" }, t("coverageSub")),
      !cov.total ? h("span", { class: "muted" }, t("noRequirements")) : h("div", { class: "msgs" },
        cov.requirements.map((r) => h("div", { class: "msg" + (r.state === "uncovered" ? " warn" : "") },
          h("div", { class: "pcard-hd" }, h("span", null, h("b", null, r.id), " " + r.title),
            h("span", { class: "chip " + covTone[r.state] }, t("cov-" + r.state))),
          h("div", { class: "chips" }, r.source ? h("span", { class: "muted" }, r.source) : null, r.tasks.map(taskLinkChip))))));

    const metaCard = h("div", { class: "card brk" },
      h("div", { class: "h2" },
        h("span", null, `${p.name} (${p.id})`),
        h("button", { class: "act", type: "button", onclick: () => openProjectForm(p) }, t("editProject"))),
      p.description ? h("p", { class: "text-2" }, p.description) : null,
      h("div", { class: "rows" },
        rowKV(t("type"), p.type),
        rowKV(t("stage"), p.stage),
        rowKV(t("status"), p.status),
        rowKV(t("priority"), t("pr-" + (p.priority || "medium"))),
        rowKV(t("rigor"), p.rigor),
        rowKV(t("start"), p.start),
        rowKV(t("target"), p.target),
        rowKV(t("repository"), p.repository),
        p.course ? rowKV(t("course"), p.course) : null,
        ...(p.sources || []).map((x) => rowKV(t("src-" + x.role), x.path.split("/").pop())),
        (p.stack && p.stack.length) ? rowKV(t("stack"), p.stack.join(", ")) : null,
        p.purpose ? rowKV(t("purpose"), p.purpose) : null),
      (p.objectives && p.objectives.length) ? h("div", null, h("div", { class: "h3" }, t("objectives")), h("ul", { class: "bul" }, p.objectives.map((o) => h("li", null, o)))) : null,
      p.instructions ? h("div", null, h("div", { class: "h3" }, t("instructions")), h("pre", { class: "pre-body" }, p.instructions)) : null);

    const progCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, "Progress", h("span", { class: "chip ok" }, `${pct}%`)),
      progBar,
      h("div", { class: "stats" },
        h("div", null, h("b", null, prog.done), h("span", null, t("doneTasks"))),
        h("div", null, h("b", null, prog.verified), h("span", null, t("verifiedTasks"))),
        h("div", null, h("b", null, prog.tasks), h("span", null, t("totalTasks")))),
      h("div", { class: "h3" }, "By status"),
      h("div", { class: "stats" },
        taskStates().map((sKey) => h("div", null,
          h("b", null, (prog.by_status && prog.by_status[sKey]) || 0),
          h("span", null, t("st-" + sKey))))));

    scroll.append(apprCard, h("div", { class: "grid-2" }, kickoffCard, coverageCard), h("div", { class: "grid-2" }, metaCard, progCard));

    // 4. Task queues (Ready, Blocked, Waiting, Overdue, Awaiting verification, Claims)
    const queues = [
      [t("readyH"), d.ready || [], "ok"],
      [t("blockedH"), d.blocked || [], "bad"],
      [t("waitingH"), d.waiting || [], "amber"],
      [t("overdueH"), d.overdue || [], "bad"],
      [t("awaitVerifH"), d.awaiting_verification || [], "blue"],
      [t("claimsH"), d.unverified_claims || [], "amber"],
    ];
    scroll.append(
      h("div", { class: "grid-cards" },
        queues.map(([label, ids, cls]) => h("div", { class: "card brk" },
          h("div", { class: "h3" }, label, h("span", { class: "chip " + (ids.length ? cls : "") }, String(ids.length))),
          ids.length ? h("div", { class: "chips" }, ids.map(taskLinkChip)) : h("span", { class: "muted" }, "—")))));

    // 5. Milestones
    const msCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("milestonesH"),
        h("button", { class: "act", type: "button", onclick: openMilestoneAddDialog }, icon("plus"), t("newMilestone"))),
      !(d.milestones || []).length ? h("p", { class: "muted" }, t("noMilestones")) : h("div", { class: "grid-cards" },
        d.milestones.map((m) => {
          const mp = m.progress || { tasks: 0, done: 0, blocking: [], state: m.status };
          const mpct = mp.tasks ? Math.round((mp.done / mp.tasks) * 100) : 0;
          const mb = h("div", { class: "bar" }, h("i"));
          mb.firstChild.style.width = mpct + "%";
          return h("div", { class: "pcard brk" },
            h("div", { class: "pcard-hd" },
              h("div", null, h("b", null, `${m.id} · ${m.title}`), m.target ? h("div", { class: "muted" }, `${t("target")}: ${m.target}`) : null),
              h("span", { class: "chip " + (mp.state === "closed" ? "ok" : mp.state === "ready_to_close" ? "blue" : "amber") }, mp.state)),
            mb,
            h("div", { class: "text-2" }, `${mp.done} / ${mp.tasks} tasks done`),
            (m.criteria || []).length ? h("div", { class: "crit-list" }, m.criteria.map((c) => h("label", { class: "check" },
              h("input", {
                type: "checkbox",
                checked: Boolean(c.met),
                onchange: (ev) => {
                  ev.target.checked = Boolean(c.met);
                  openChangeDialog({
                    title: `${m.id} · criterion ${c.id}`,
                    subtitle: c.text,
                    autoPreview: true,
                    buildOp: () => ({ action: "milestone.update", id: m.id, criterion: c.id, met: !c.met }),
                  });
                },
              }),
              h("span", null, `${c.id}: ${c.text}`)))) : null,
            (m.deliverables || []).length ? h("div", { class: "crit-list" }, m.deliverables.map((dl) => h("label", { class: "check" },
              h("input", {
                type: "checkbox",
                checked: Boolean(dl.done),
                onchange: (ev) => {
                  ev.target.checked = Boolean(dl.done);
                  openChangeDialog({
                    title: `${m.id} · deliverable ${dl.id}`,
                    subtitle: dl.text,
                    autoPreview: true,
                    buildOp: () => ({ action: "milestone.update", id: m.id, deliverable: dl.id, done: !dl.done }),
                  });
                },
              }),
              h("span", null, `${dl.id}: ${dl.text}`)))) : null,
            (mp.blocking && mp.blocking.length && m.status !== "closed") ? h("div", { class: "msg warn" },
              h("b", null, t("blockingReasons")),
              h("ul", null, mp.blocking.map((b) => h("li", null, b)))) : null,
            h("div", { class: "acciones" },
              m.status !== "closed"
                ? h("button", { class: "act primary", type: "button", onclick: () => openMilestoneCloseDialog(m) }, t("closeMilestone"))
                : h("button", { class: "act", type: "button", onclick: () => openMilestoneReopenDialog(m) }, t("reopenMilestone"))));
        })));
    scroll.append(msCard);

    // 6. Active runs & Risks & Sessions & Recent Activity
    const runsCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("activeRuns"),
        h("button", { class: "act", type: "button", onclick: () => setView("workflows") }, t("workflows"))),
      !activeRuns.length ? h("p", { class: "muted" }, "0") : h("div", { class: "msgs" },
        activeRuns.map((r) => h("button", {
          class: "litem",
          type: "button",
          onclick: () => { st.selRun = r.id; setView("workflows"); },
        },
        h("div", { class: "pcard-hd" }, h("b", null, `${r.id} · ${r.title}`), runStateChip(r.state)),
        h("div", { class: "muted" }, `${r.template} v${r.version} · stage: ${r.stage || "—"} (${r.progress[0]}/${r.progress[1]})`)))));

    const risksCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("risksH"),
        h("button", { class: "act", type: "button", onclick: () => { st.specFam = "risk"; setView("specs"); } }, t("specs"))),
      !(d.risks || []).length ? h("p", { class: "muted" }, t("noRisks")) : h("div", { class: "msgs" },
        d.risks.map((rk) => {
          const meta = rk.meta || {};
          return h("button", {
            class: "litem",
            type: "button",
            onclick: () => { st.selSpec = rk.id; setView("specs"); },
          },
          h("div", { class: "pcard-hd" }, h("b", null, `${rk.id} · ${rk.title}`), h("span", { class: "chip bad" }, t("badgeRisk"))),
          (meta.likelihood || meta.impact || meta.mitigation)
            ? h("div", { class: "muted" }, [meta.likelihood && `likelihood: ${meta.likelihood}`, meta.impact && `impact: ${meta.impact}`, meta.mitigation && `mitigation: ${meta.mitigation}`].filter(Boolean).join(" · "))
            : null);
        })));

    const sessCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("sessionsH"),
        h("button", { class: "act", type: "button", onclick: openSessionDialog }, icon("plus"), t("startSession"))),
      !sessions.length ? h("p", { class: "muted" }, "0") : h("div", { class: "msgs" },
        sessions.slice(-8).reverse().map((ss) => h("div", { class: "msg" },
          h("div", { class: "pcard-hd" },
            h("b", null, `${ss.id} · ${ss.title}`),
            h("div", { class: "chips" },
              h("span", { class: "chip " + (ss.kind === "ideation" ? "violet dashed" : "blue") }, ss.kind === "ideation" ? t("badgeDiscuss") : ss.kind),
              h("span", { class: "chip" }, ss.state))),
          h("div", { class: "muted" }, [ss.runtime, ss.task, ss.prompt && `${ss.prompt}@v${ss.version || "?"}`].filter(Boolean).join(" · "))))));

    const recentCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("recentH"),
        h("button", { class: "act", type: "button", onclick: () => setView("activity") }, t("allActivity"))),
      !(d.recent || []).length ? h("p", { class: "muted" }, t("noActivity")) : h("div", { class: "msgs" },
        d.recent.slice(0, 10).map((ev) => h("div", { class: "rows" },
          h("div", null,
            h("span", { class: "k" }, `${ev.action} · ${ev.target}`),
            h("span", { class: "v text-2" }, `${ev.summary || ""} (${ev.by})`))))));

    scroll.append(h("div", { class: "grid-2" }, runsCard, risksCard), h("div", { class: "grid-2" }, sessCard, recentCard));
    view.append(scroll);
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
  function clearAllFilters() {
    st.flt = { statuses: [], priorities: [], role: "", assignee: "", milestone: "", label: "", verifs: [] };
    st.query = "";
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
    const roles = Array.from(new Set(tasks.map((x) => x.role).filter(Boolean))).sort();
    const assignees = Array.from(new Set(tasks.map((x) => x.assignee).filter(Boolean))).sort();
    const labels = Array.from(new Set(tasks.flatMap((x) => x.labels || []))).sort();
    const milestones = st.proj.milestones || [];
    const f = st.flt;

    const sInput = h("input", {
      type: "search",
      value: st.query,
      placeholder: t("searchPh"),
      "aria-label": t("search"),
      oninput: (ev) => { st.query = ev.target.value; renderStage(); },
    });
    els.search = sInput;

    const verifStates = ["none", "pending", "passed", "failed", "waived"];
    const card = h("div", { class: "card brk" },
      h("button", { class: "hide", type: "button", title: t("close"), "aria-label": t("close"), onclick: () => { st.side = false; renderAll(); } }, icon("x")),
      h("div", { class: "search" }, icon("search"), sInput, h("kbd", null, "/")),
      h("div", { class: "h3" }, t("status")),
      h("div", { class: "chips" }, taskStates().map((sKey) => h("button", {
        class: "fchip", type: "button", "aria-pressed": String(f.statuses.includes(sKey)),
        onclick: () => { toggleArr(f.statuses, sKey); renderAll(); },
      }, t("st-" + sKey)))),
      h("div", { class: "h3" }, t("priority")),
      h("div", { class: "chips" }, priorities().map((p) => h("button", {
        class: "fchip", type: "button", "aria-pressed": String(f.priorities.includes(p)),
        onclick: () => { toggleArr(f.priorities, p); renderAll(); },
      }, t("pr-" + p)))),
      h("div", { class: "h3" }, t("colVerif")),
      h("div", { class: "chips" }, verifStates.map((v) => h("button", {
        class: "fchip", type: "button", "aria-pressed": String(f.verifs.includes(v)),
        onclick: () => { toggleArr(f.verifs, v); renderAll(); },
      }, t("vr-" + v)))),
      h("div", { class: "two" },
        field(t("role"), h("select", { onchange: (ev) => { f.role = ev.target.value; renderAll(); } },
          h("option", { value: "", selected: !f.role }, t("allL")),
          roles.map((r) => h("option", { value: r, selected: f.role === r }, r)))),
        field(t("milestone"), h("select", { onchange: (ev) => { f.milestone = ev.target.value; renderAll(); } },
          h("option", { value: "", selected: !f.milestone }, t("allL")),
          h("option", { value: "__none__", selected: f.milestone === "__none__" }, t("noneL")),
          milestones.map((m) => h("option", { value: m.id, selected: f.milestone === m.id }, m.id))))),
      h("div", { class: "two" },
        field(t("assignee"), h("select", { onchange: (ev) => { f.assignee = ev.target.value; renderAll(); } },
          h("option", { value: "", selected: !f.assignee }, t("allL")),
          assignees.map((a) => h("option", { value: a, selected: f.assignee === a }, a)))),
        field(t("labels"), h("select", { onchange: (ev) => { f.label = ev.target.value; renderAll(); } },
          h("option", { value: "", selected: !f.label }, t("allL")),
          labels.map((l) => h("option", { value: l, selected: f.label === l }, l))))),
      hasActiveFilters() ? h("div", { class: "acciones" }, h("button", { class: "act", type: "button", onclick: clearAllFilters }, t("clearFilters"))) : null);
    els.side.replaceChildren(card);
  }

  function buildFilterToolbar(extraRight) {
    const qInp = h("input", {
      type: "search",
      "data-search-key": "tasks",
      value: st.query,
      placeholder: t("searchPh"),
      "aria-label": t("search"),
      oninput: (ev) => { st.query = ev.target.value; renderStage(); },
    });
    if (!st.side) els.search = qInp;
    return h("div", { class: "toolbar" },
      h("div", { class: "toolbar-grp" },
        h("button", { class: "act", type: "button", "aria-pressed": String(st.side), onclick: () => { st.side = !st.side; renderAll(); } }, icon("filter"), t("filters")),
        h("div", { class: "search" }, icon("search"), qInp, h("kbd", null, "/")),
        hasActiveFilters() ? h("button", { class: "act", type: "button", onclick: clearAllFilters }, t("clearFilters")) : null),
      h("div", { class: "toolbar-grp" }, extraRight));
  }

  // ---------------------------------------------------------------- View 3: Board (Kanban)
  function renderBoardCard(tk) {
    const allowed = transitionsOf(tk.status);
    const mvSelect = h("select", {
      class: "mv-sel",
      "aria-label": `${t("moveTo")} ${tk.id}`,
      onclick: (ev) => ev.stopPropagation(),
      onchange: (ev) => {
        const target = ev.target.value;
        ev.target.value = "";
        if (target) openMoveTaskDialog(tk, target);
      },
    },
    h("option", { value: "" }, t("moveTo")),
    allowed.map((to) => h("option", { value: to }, t("st-" + to))));

    const card = h("div", {
      class: `tcard p-${tk.priority || "medium"}${st.selTask === tk.id ? " sel" : ""}`,
      draggable: "true",
      tabindex: "0",
      role: "button",
      "aria-label": `${tk.id}: ${tk.title}`,
      onclick: () => loadTaskDetail(tk.id, false),
      onkeydown: (ev) => { if (ev.target === card && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); loadTaskDetail(tk.id, false); } },
    },
    h("div", { class: "tcard-top" },
      h("span", { class: "tcard-id" }, tk.id),
      prioChip(tk.priority)),
    h("div", { class: "tcard-tt" }, tk.title),
    h("div", { class: "tcard-meta" },
      verifChip(tk.verification),
      tk.role ? h("span", { class: "chip" }, tk.role) : null,
      tk.milestone ? h("span", { class: "chip" }, tk.milestone) : null,
      (tk.criteria && tk.criteria[1] > 0) ? h("span", { class: "chip " + (tk.criteria[0] === tk.criteria[1] ? "ok" : "") }, `${t("criteriaShort")} ${tk.criteria[0]}/${tk.criteria[1]}`) : null),
    (tk.waiting_for && tk.waiting_for.length) ? h("div", { class: "muted" }, `${t("waitsFor")} ${tk.waiting_for.join(", ")}`) : null,
    h("div", { class: "tcard-foot" },
      tk.due ? h("span", { class: "muted" }, tk.due) : h("span"),
      allowed.length ? mvSelect : null));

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
    view.append(buildFilterToolbar([
      h("span", { class: "muted" }, `${rows.length} tasks`),
      h("button", { class: "act primary", type: "button", onclick: () => openTaskForm(null) }, icon("plus"), t("newTask")),
    ]));

    const byStatus = {};
    for (const sKey of taskStates()) byStatus[sKey] = [];
    for (const r of rows) {
      if (!byStatus[r.status]) byStatus[r.status] = [];
      byStatus[r.status].push(r);
    }

    const board = h("div", { class: "board" });
    for (const sKey of taskStates()) {
      const list = byStatus[sKey] || [];
      const limit = st.colLimits[sKey] || BOARD_CHUNK;
      const shown = list.slice(0, limit);
      const phase = TASK_PHASES[sKey] || "planned";

      const colBody = h("div", { class: "bcol-body" },
        shown.map(renderBoardCard),
        list.length > limit ? h("button", {
          class: "act",
          type: "button",
          onclick: () => { st.colLimits[sKey] = limit + 100; renderStage(); },
        }, t("showMore", { n: list.length - limit })) : null);

      const col = h("section", { class: "bcol", "data-status": sKey, "aria-label": t("st-" + sKey) },
        h("div", { class: "bcol-hd" },
          h("div", null,
            h("div", { class: "st-name" }, t("st-" + sKey)),
            h("div", { class: "ph-lbl" }, t("ph-" + phase))),
          h("span", { class: "chip" }, String(list.length))),
        colBody);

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
        const tid = st.dragTaskId;
        st.dragTaskId = null;
        const tk = taskById(tid);
        if (tk && tk.status !== sKey) openMoveTaskDialog(tk, sKey);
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
    const groupSel = h("select", {
      "aria-label": t("groupBy"),
      onchange: (ev) => { st.groupBy = ev.target.value; renderStage(); },
    },
    h("option", { value: "", selected: !st.groupBy }, t("noGroup")),
    ["status", "priority", "milestone", "role", "verification"].map((g) => h("option", { value: g, selected: st.groupBy === g }, `${t("groupBy")} ${g}`)));

    const archCheck = h("label", { class: "check" },
      h("input", { type: "checkbox", checked: st.showArchived, onchange: (ev) => { st.showArchived = ev.target.checked; renderStage(); } }),
      h("span", null, t("showArchived")));

    view.append(buildFilterToolbar([
      groupSel,
      archCheck,
      h("span", { class: "muted" }, `${filtered.length} tasks`),
      h("button", { class: "act primary", type: "button", onclick: () => openTaskForm(null) }, icon("plus"), t("newTask")),
    ]));

    if (!filtered.length) {
      view.append(h("div", { class: "empty" }, h("b", null, t("table")), t("noTasksMatch")));
      return;
    }

    const cols = [
      ["id", t("colId")], ["title", t("colTitle")], ["status", t("colStatus")], ["priority", t("colPriority")],
      ["due", t("colDue")], ["milestone", t("colMilestone")], ["role", t("colRole")],
      ["verification", t("colVerif")], ["updated", t("colUpdated")],
    ];
    const thead = h("thead", null, h("tr", null, cols.map(([k, label]) => {
      const active = st.sortBy === k;
      const arrow = active ? (st.sortDir === "asc" ? " ▲" : " ▼") : "";
      return h("th", { "aria-sort": active ? (st.sortDir === "asc" ? "ascending" : "descending") : "none" },
        h("button", {
          type: "button",
          onclick: () => {
            if (st.sortBy === k) st.sortDir = st.sortDir === "asc" ? "desc" : "asc";
            else { st.sortBy = k; st.sortDir = k === "updated" ? "desc" : "asc"; }
            renderStage();
          },
        }, label + arrow));
    })));

    const shown = filtered.slice(0, st.tableLimit);
    const tbody = h("tbody");
    const makeRow = (r) => h("tr", {
      class: "row-click" + (st.selTask === r.id ? " sel" : ""),
      tabindex: "0",
      onclick: () => loadTaskDetail(r.id, false),
      onkeydown: (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); loadTaskDetail(r.id, false); } },
    },
    h("td", null, h("b", null, r.id), r.archived ? h("span", { class: "chip dashed" }, t("archivedBadge")) : null),
    h("td", null, r.title),
    h("td", null, statusChip(r.status)),
    h("td", null, prioChip(r.priority)),
    h("td", { class: "muted" }, r.due || "—"),
    h("td", { class: "muted" }, r.milestone || "—"),
    h("td", { class: "muted" }, r.role || "—"),
    h("td", null, verifChip(r.verification)),
    h("td", { class: "muted" }, fmtWhen(r.updated).slice(0, 16)));

    if (!st.groupBy) {
      for (const r of shown) tbody.append(makeRow(r));
    } else {
      const groups = new Map();
      for (const r of shown) {
        const gk = r[st.groupBy] || t("noneL");
        if (!groups.has(gk)) groups.set(gk, []);
        groups.get(gk).push(r);
      }
      for (const [gk, list] of groups.entries()) {
        tbody.append(h("tr", { class: "grp-hd" }, h("td", { colspan: "9" }, `${st.groupBy}: ${gk} (${list.length})`)));
        for (const r of list) tbody.append(makeRow(r));
      }
    }

    const wrap = h("div", { class: "tbl-wrap" }, h("table", { class: "tbl" }, thead, tbody));
    view.append(wrap);
    if (filtered.length > st.tableLimit) {
      view.append(h("div", { class: "acciones" },
        h("button", { class: "act", type: "button", onclick: () => { st.tableLimit += 150; renderStage(); } },
          t("showMore", { n: filtered.length - st.tableLimit })),
        h("button", { class: "act", type: "button", onclick: () => { st.tableLimit = filtered.length; renderStage(); } }, t("allL"))));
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

  function renderTaskPin(show) {
    els.pin.hidden = !show;
    if (!show || !st.taskDetail) { els.pin.replaceChildren(); return; }
    const det = st.taskDetail;
    const tk = det.item;
    const ver = det.verification || { state: "none" };
    const phase = TASK_PHASES[tk.status] || "planned";
    const allowed = det.transitions || transitionsOf(tk.status);

    const head = h("div", { class: "pin-hd" },
      h("div", null,
        h("div", { class: "pin-tipo" },
          h("b", null, tk.id),
          statusChip(tk.status),
          phaseChip(phase),
          tk.status === "done" ? h("span", { class: "chip ok" }, t("badgeAccepted")) : null,
          tk.archived ? h("span", { class: "chip dashed" }, t("archivedBadge")) : null),
        h("b", null, tk.title)),
      h("button", { class: "x", type: "button", title: `${t("close")} (Esc)`, "aria-label": t("close"), onclick: closeTaskPin }, icon("x")));

    const body = h("div", { class: "pin-body" });

    // Top actions & transitions
    body.append(
      h("section", null,
        h("div", { class: "acciones" },
          !tk.archived ? h("button", { class: "act", type: "button", onclick: () => openTaskForm(tk) }, t("editTask")) : null,
          h("button", { class: "act", type: "button", onclick: () => openTaskForm(null) }, icon("plus"), t("newTask")),
          !tk.archived
            ? h("button", { class: "act", type: "button", onclick: () => openTaskArchiveDialog(tk, false) }, t("archiveBtn"))
            : h("button", { class: "act primary", type: "button", onclick: () => openTaskArchiveDialog(tk, true) }, t("restoreBtn"))),
        !tk.archived && allowed.length ? h("div", { class: "h3" }, t("transitionsH")) : null,
        !tk.archived && allowed.length ? h("div", { class: "acciones" },
          allowed.map((to) => h("button", {
            class: "act" + (to === "done" ? " ok" : to === "cancelled" ? " danger" : ""),
            type: "button",
            onclick: () => openMoveTaskDialog(tk, to),
          }, `→ ${t("st-" + to)}`))) : null));

    // Metadata fields
    body.append(
      h("section", null,
        tk.description ? h("pre", { class: "pre-body" }, tk.description) : null,
        h("div", { class: "rows" },
          rowKV(t("priority"), t("pr-" + (tk.priority || "medium"))),
          rowKV(t("kind"), tk.kind),
          rowKV(t("role"), tk.role),
          rowKV(t("assignee"), tk.assignee),
          rowKV(t("milestone"), tk.milestone),
          rowKV("Parent", tk.parent),
          rowKV(t("due"), tk.due),
          rowKV(t("estimate"), tk.estimate != null ? String(tk.estimate) : null),
          rowKV(t("actual"), tk.actual != null ? String(tk.actual) : null),
          (tk.labels && tk.labels.length) ? rowKV(t("labels"), tk.labels.join(", ")) : null,
          (tk.paths && tk.paths.length) ? rowKV(t("paths"), tk.paths.join(", ")) : null,
          (tk.requirements && tk.requirements.length) ? rowKV(t("requirements"), tk.requirements.join(", ")) : null,
          (tk.checks && tk.checks.length) ? rowKV(t("checks"), tk.checks.join(", ")) : null,
          rowKV(t("linkedRun"), tk.run),
          rowKV(t("linkedPrompt"), tk.prompt),
          rowKV(t("colUpdated"), fmtWhen(tk.updated)))));

    // Acceptance criteria with checkboxes (`task.criteria`)
    const criteria = tk.acceptance || [];
    body.append(
      h("section", null,
        h("div", { class: "h3" }, `${t("criteriaH")} (${criteria.filter((c) => c.met).length}/${criteria.length})`),
        !criteria.length ? h("span", { class: "muted" }, t("noCriteria")) : h("div", { class: "crit-list" },
          criteria.map((c) => h("label", { class: "crit-item" + (c.met ? " met" : "") },
            h("input", {
              type: "checkbox",
              checked: Boolean(c.met),
              onchange: (ev) => {
                const nextMet = ev.target.checked;
                ev.target.checked = Boolean(c.met);
                openChangeDialog({
                  title: `${tk.id} · ${c.id} → ${nextMet ? "met" : "not met"}`,
                  subtitle: c.text,
                  autoPreview: true,
                  buildOp: () => ({ action: "task.criteria", id: tk.id, criterion: c.id, met: nextMet }),
                });
              },
            }),
            h("div", null, h("b", null, `${c.id}: `), c.text))))));

    // Dependencies
    const deps = tk.depends_on || [];
    const waiting = det.waiting_for || [];
    body.append(
      h("section", null,
        h("div", { class: "h3" }, t("depsH")),
        !deps.length ? h("span", { class: "muted" }, t("noDeps")) : h("div", { class: "chips" },
          deps.map((dId) => h("button", {
            class: "tlink",
            type: "button",
            onclick: () => loadTaskDetail(dId, false),
          }, dId, h("span", { class: "chip " + (waiting.includes(dId) ? "amber" : "ok") }, waiting.includes(dId) ? "open" : "done"))))));

    // Verification & Evidence list (distinguishing captured vs reported claims!)
    const evList = ((st.proj && st.proj.evidence) || []).filter((e) => (e.tasks || []).includes(tk.id));
    body.append(
      h("section", null,
        h("div", { class: "h3" }, t("evidenceH"), verifChip(ver.state)),
        ver.reason ? h("div", { class: "msg ok" }, `Waived by ${ver.by}: ${ver.reason}`) : null,
        (ver.missing && ver.missing.length) ? h("div", { class: "muted" }, `Missing checks: ${ver.missing.join(", ")}`) : null,
        (ver.unverified_claims && ver.unverified_claims.length) ? h("div", { class: "msg warn" }, `${t("claimsH")}: ${ver.unverified_claims.join(", ")}`) : null,
        !evList.length ? h("span", { class: "muted" }, t("noEvidence")) : h("div", { class: "msgs" },
          evList.map((ev) => h("div", { class: "msg" },
            h("div", { class: "pcard-hd" },
              h("b", null, `${ev.id} · ${ev.kind}: ${ev.name || ""}`),
              h("div", { class: "chips" },
                evidenceSourceChip(ev),
                h("span", { class: "chip " + (ev.status === "passed" ? "ok" : ev.status === "failed" ? "bad" : "") }, ev.status))),
            ev.summary ? h("div", { class: "text-2" }, ev.summary) : null,
            h("div", { class: "muted" }, [ev.command && `cmd: ${ev.command}`, ev.exit_code != null && `exit ${ev.exit_code}`, ev.by, fmtWhen(ev.at)].filter(Boolean).join(" · "))))),
        h("div", { class: "acciones" },
          h("button", { class: "act", type: "button", onclick: () => openEvidenceAddDialog(tk.id) }, icon("plus"), t("addEvidence")),
          ver.state !== "passed" && ver.state !== "waived"
            ? h("button", { class: "act", type: "button", onclick: () => openTaskWaiveDialog(tk) }, t("waiveBtn"))
            : null)));

    // Comments + Add comment
    const comments = tk.comments || [];
    const cmtTa = h("textarea", { placeholder: t("addCommentPh"), "aria-label": t("commentsH") });
    body.append(
      h("section", null,
        h("div", { class: "h3" }, `${t("commentsH")} (${comments.length})`),
        !comments.length ? h("span", { class: "muted" }, t("noComments")) : h("div", { class: "msgs" },
          comments.map((cm) => h("div", { class: "msg" },
            h("div", { class: "muted" }, `${cm.by} · ${fmtWhen(cm.at)}`),
            h("div", null, cm.text)))),
        cmtTa,
        h("div", { class: "acciones" },
          h("button", {
            class: "act primary",
            type: "button",
            onclick: () => {
              const txt = cmtTa.value.trim();
              if (!txt) return cmtTa.focus();
              openChangeDialog({
                title: `${t("addCommentBtn")} · ${tk.id}`,
                subtitle: txt,
                autoPreview: true,
                buildOp: () => ({ action: "task.comment", id: tk.id, text: txt }),
              });
            },
          }, t("addCommentBtn")))));

    // Traceability & Impact (/api/trace)
    body.append(
      h("section", null,
        h("div", { class: "h3" }, "Trace & Impact"),
        h("div", { class: "acciones" },
          h("button", {
            class: "act",
            type: "button",
            "aria-pressed": String(Boolean(st.taskTrace)),
            onclick: async () => {
              if (st.taskTrace) { st.taskTrace = null; renderTaskPin(true); return; }
              const res = await call("/api/trace", { op: { project: st.pid, id: tk.id } });
              if (res.ok === false) return toast(res.error, "bad");
              st.taskTrace = res;
              renderTaskPin(true);
            },
          }, t("traceBtn")),
          h("button", {
            class: "act",
            type: "button",
            "aria-pressed": String(Boolean(st.taskImpact)),
            onclick: async () => {
              if (st.taskImpact) { st.taskImpact = null; renderTaskPin(true); return; }
              const res = await call("/api/trace", { op: { project: st.pid, id: tk.id, impact: true } });
              if (res.ok === false) return toast(res.error, "bad");
              st.taskImpact = res;
              renderTaskPin(true);
            },
          }, t("impactBtn"))),
        st.taskTrace ? renderTraceBox(st.taskTrace) : null,
        st.taskImpact ? renderImpactBox(st.taskImpact) : null));

    // History
    const hist = (tk.history || []).slice().reverse();
    body.append(
      h("section", null,
        h("div", { class: "h3" }, t("historyH")),
        h("ul", { class: "bul" }, hist.map((hi) => h("li", null,
          `${fmtWhen(hi.at)} · ${hi.from ? hi.from + " → " : ""}${hi.to} (${hi.by})${hi.reason ? ": " + hi.reason : ""}`)))));

    els.pin.replaceChildren(head, body);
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
    const card = h("div", { class: "card brk" }, h("div", { class: "h2" }, t("lanesH")), h("p", { class: "text-2" }, t("lanesSub")));
    if (!plan) return card;
    if (plan.error) return add(card, h("div", { class: "msg warn" }, plan.error));
    const box = (title, chip, tone, body, child) => h("div", { class: "pcard brk" + (child ? " lane-child" : "") },
      h("div", { class: "pcard-hd" }, h("b", null, title), h("span", { class: "chip " + tone }, chip)), body);
    const lanes = plan.lanes || [];
    const lane = (x) => box(x.title, (x.decision.worker && x.decision.worker.name) || x.decision.automation, "blue", [
      h("div", { class: "chips" }, h("code", { class: "k" }, x.name), x.tasks.map(taskLinkChip)),
      x.paths.length ? h("div", { class: "muted" }, x.paths.join(", ")) : null,
      x.warnings.length ? h("div", { class: "msg warn" }, h("ul", null, x.warnings.map((w) => h("li", null, w)))) : null], x.kind === "checks");
    const kept = plan.lead.tasks || [];
    add(card, h("div", { class: "msgs" },
      box(t("laneLead"), t("laneNoBranch"), "", [h("div", { class: "muted" }, t("laneLeadSub")),
        h("div", { class: "chips" }, kept.map((k) => taskLinkChip(k.task)))]),
      (plan.rounds || []).map((ids, n) => h("div", null, h("div", { class: "h3" }, `${t("laneRound")} ${n + 1}`),
        h("div", { class: "msgs" }, ids.map((id) => lane(lanes.find((x) => x.id === id)))))),
      !lanes.length ? h("span", { class: "muted" }, t("noLanes")) : null,
      (plan.notes || []).map((n) => h("div", { class: "muted" }, n))));
    return card;
  }

  function renderPlanView(view) {
    const runs = (st.proj && st.proj.runs) || [];
    const runSel = h("select", {
      "aria-label": t("planScope"),
      onchange: async (ev) => { st.planRun = ev.target.value; await loadPlan(false); },
    },
    h("option", { value: "", selected: !st.planRun }, t("wholeProject")),
    runs.map((r) => h("option", { value: r.id, selected: st.planRun === r.id }, `${r.id} · ${r.title}`)));

    view.append(h("div", { class: "toolbar" },
      h("div", { class: "toolbar-grp" }, h("span", { class: "h2" }, t("plan")), h("span", { class: "muted" }, t("planScope")), runSel),
      h("div", { class: "toolbar-grp" }, h("button", { class: "act", type: "button", onclick: () => loadPlan(false) }, icon("reload"), t("reload")))));

    const pl = st.planData;
    const scroll = h("div", { class: "scroll" });
    if (!pl) {
      scroll.append(h("div", { class: "empty" }, "Loading…"));
      view.append(scroll);
      return;
    }

    // Critical path
    const cp = pl.critical_path || [];
    const cpChain = h("div", { class: "chips" });
    cp.forEach((tid, idx) => {
      if (idx > 0) cpChain.append(h("span", { class: "parrow" }, "→"));
      cpChain.append(taskLinkChip(tid));
    });
    scroll.append(
      h("div", { class: "card brk" },
        h("div", { class: "h2" }, t("criticalPathH"), h("span", { class: "chip blue" }, `${cp.length} tasks`)),
        cp.length ? cpChain : h("span", { class: "muted" }, t("noCriticalPath"))));

    // Ready & Blocked
    const readyCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("readyH"), h("span", { class: "chip ok" }, String((pl.ready || []).length))),
      (pl.ready || []).length ? h("div", { class: "chips" }, pl.ready.map(taskLinkChip)) : h("span", { class: "muted" }, "—"));

    const blockedCard = h("div", { class: "card brk" },
      h("div", { class: "h2" }, t("blockedH"), h("span", { class: "chip amber" }, String((pl.blocked || []).length))),
      !(pl.blocked || []).length ? h("span", { class: "muted" }, "—") : h("div", { class: "msgs" },
        pl.blocked.map((b) => h("div", { class: "msg" },
          h("div", { class: "pcard-hd" }, taskLinkChip(b.task), statusChip(b.status)),
          (b.waiting_for && b.waiting_for.length) ? h("div", { class: "text-2" }, `${t("waitsFor")} ${b.waiting_for.join(", ")}`) : null,
          b.reason ? h("div", { class: "muted" }, b.reason) : null))));

    scroll.append(h("div", { class: "grid-2" }, readyCard, blockedCard));

    scroll.append(renderLanesCard(st.lanes));

    // Parallel waves
    const waves = pl.waves || [];
    scroll.append(
      h("div", { class: "card brk" },
        h("div", { class: "h2" }, t("wavesH")),
        pl.advice ? h("p", { class: "text-2" }, pl.advice) : null,
        !waves.length ? h("span", { class: "muted" }, t("noWaves")) : h("div", { class: "msgs" },
          waves.map((w) => h("div", { class: "pcard brk" },
            h("div", { class: "pcard-hd" }, h("b", null, `Wave ${w.wave}`), h("span", { class: "chip" }, `${w.tasks.length} tasks`)),
            h("div", { class: "chips" }, w.tasks.map((tid) => {
              const tk = taskById(tid);
              return h("span", { class: "chips" },
                taskLinkChip(tid),
                (tk && tk.paths && tk.paths.length) ? h("code", { class: "k" }, tk.paths.join(", ")) : null);
            })),
            (w.parallel_groups && w.parallel_groups.length) ? h("div", null,
              h("div", { class: "h3" }, t("parallelSafe")),
              h("div", { class: "chips" }, w.parallel_groups.map((g) => h("span", { class: "chip ok" }, g.join(" + "))))) : null,
            (w.notes && w.notes.length) ? h("div", { class: "msg warn" },
              h("b", null, t("waveNotes")),
              h("ul", null, w.notes.map((n) => h("li", null, n)))) : null)))));

    view.append(scroll);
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

  function renderSpecsView(view) {
    const allArts = (st.proj && st.proj.artifacts) || [];
    const families = ["spec", "decision", "knowledge", "risk"];
    const q = fold(st.specQuery);
    const filtered = allArts.filter((a) => {
      if (st.specFam && familyOf(a.kind) !== st.specFam) return false;
      if (st.specStatus && a.status !== st.specStatus) return false;
      if (q && !fold(`${a.id} ${a.kind} ${a.title} ${(a.tags || []).join(" ")}`).includes(q)) return false;
      return true;
    });

    const qInp = h("input", {
      type: "search",
      "data-search-key": "specs",
      value: st.specQuery,
      placeholder: t("specSearchPh"),
      "aria-label": t("specSearchPh"),
      oninput: (ev) => { st.specQuery = ev.target.value; renderStage(); },
    });

    view.append(h("div", { class: "toolbar" },
      h("div", { class: "toolbar-grp" },
        h("div", { class: "chips" },
          h("button", { class: "fchip", type: "button", "aria-pressed": String(!st.specFam), onclick: () => { st.specFam = ""; renderStage(); } }, t("allFamilies")),
          families.map((fam) => h("button", {
            class: "fchip", type: "button", "aria-pressed": String(st.specFam === fam),
            onclick: () => { st.specFam = st.specFam === fam ? "" : fam; renderStage(); },
          }, t("fam-" + fam)))),
        h("select", { "aria-label": t("status"), onchange: (ev) => { st.specStatus = ev.target.value; renderStage(); } },
          h("option", { value: "", selected: !st.specStatus }, `${t("status")}: ${t("allL")}`),
          ["draft", "proposed", "approved", "superseded", "rejected"].map((stKey) => h("option", { value: stKey, selected: st.specStatus === stKey }, t("ast-" + stKey)))),
        h("div", { class: "search" }, icon("search"), qInp)),
      h("div", { class: "toolbar-grp" },
        h("button", { class: "act primary", type: "button", onclick: () => openArtifactForm(null) }, icon("plus"), t("addArtifact")))));

    const listEl = h("div", { class: "split-list" });
    for (const fam of families) {
      const group = filtered.filter((a) => familyOf(a.kind) === fam);
      if (!group.length) continue;
      listEl.append(h("div", { class: "h3" }, `${t("fam-" + fam)} (${group.length})`));
      for (const a of group) {
        listEl.append(
          h("button", {
            class: "litem" + (st.selSpec === a.id ? " sel" : ""),
            type: "button",
            onclick: () => loadSpecDetail(a.id, false),
          },
          h("div", { class: "pcard-hd" }, h("b", null, `${a.id} · v${a.version}`), artStatusChip(a.status, a.kind)),
          h("div", null, a.title),
          h("div", { class: "muted" }, [a.kind, a.run, a.task, a.private ? "private" : ""].filter(Boolean).join(" · "))));
      }
    }
    if (!filtered.length) listEl.append(h("div", { class: "empty" }, "0 artifacts"));

    const mainEl = h("div", { class: "split-main" });
    const det = st.specDetail && st.specDetail.item;
    if (!det) {
      mainEl.append(h("div", { class: "empty" }, h("b", null, t("specs")), "Select or add an artifact."));
    } else {
      const fam = familyOf(det.kind);
      const allowed = ARTIFACT_TRANSITIONS[det.status] || [];
      const btnLabels = { proposed: t("proposeBtn"), approved: t("approveBtn"), rejected: t("rejectBtn"), superseded: t("supersedeBtn"), draft: t("toDraftBtn") };
      add(mainEl,
        h("div", { class: "pcard-hd" },
          h("div", null,
            h("div", { class: "chips" },
              h("b", null, det.id),
              h("span", { class: "chip" }, det.kind),
              artStatusChip(det.status, det.kind),
              h("span", { class: "chip" }, `v${det.version}`),
              det.private ? h("span", { class: "chip amber" }, "private") : null),
            h("h2", { class: "pcard-title" }, det.title)),
          h("div", { class: "acciones" },
            det.status !== "superseded" ? h("button", { class: "act", type: "button", onclick: () => openArtifactForm(det) }, t("editArtifact")) : null,
            allowed.map((to) => h("button", {
              class: "act" + (to === "approved" ? " primary" : to === "rejected" ? " danger" : ""),
              type: "button",
              onclick: () => openArtifactStatusDialog(det, to),
            }, btnLabels[to] || to)))),
        h("div", { class: "rows" },
          rowKV("Family", t("fam-" + fam)),
          rowKV(t("linkedRun"), det.run),
          rowKV(t("taskPanel"), det.task),
          rowKV("Superseded by", det.superseded_by),
          (det.tags && det.tags.length) ? rowKV("Tags", det.tags.join(", ")) : null,
          rowKV(t("colUpdated"), `${fmtWhen(det.updated)} (${det.by || ""})`)),
        det.meta && Object.keys(det.meta).length ? h("div", { class: "rows" },
          Object.entries(det.meta).map(([mk, mv]) => rowKV(mk, String(mv)))) : null,
        h("div", { class: "h3" }, t("bodyH")),
        h("pre", { class: "pre-body" }, det.body || "(empty)"),
        (det.links && det.links.length) ? h("div", null,
          h("div", { class: "h3" }, t("linksH")),
          h("div", { class: "chips" }, det.links.map((lid) => h("button", {
            class: "tlink", type: "button", onclick: () => loadSpecDetail(lid, false),
          }, lid)))) : null,
        h("div", { class: "acciones" },
          h("button", {
            class: "act", type: "button",
            onclick: async () => {
              const res = await call("/api/trace", { op: { project: st.pid, id: det.id, impact: true } });
              if (res.ok === false) return toast(res.error, "bad");
              st.specImpact = res; renderStage();
            },
          }, t("impactBtn"))),
        st.specImpact ? renderImpactBox(st.specImpact) : null,
        (det.revisions && det.revisions.length) ? h("div", null,
          h("div", { class: "h3" }, `${t("revisionsH")} (${det.revisions.length})`),
          h("div", { class: "msgs" }, det.revisions.slice().reverse().map((rv) => h("div", { class: "msg" },
            h("b", null, `v${rv.version} · ${rv.status} · ${fmtWhen(rv.at)}`),
            rv.note ? h("div", { class: "muted" }, rv.note) : null,
            h("pre", { class: "pre-body" }, rv.body || ""))))) : null);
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
    view.append(h("div", { class: "toolbar" },
      h("div", { class: "toolbar-grp" },
        h("span", { class: "h2" }, `${t("prompts")} (${prompts.length})`),
        h("span", { class: "chip blue" }, t("badgePrompt"))),
      h("div", { class: "toolbar-grp" },
        h("button", { class: "act primary", type: "button", onclick: () => openPromptGenerateDialog(null) }, icon("plus"), t("genPrompt")))));

    const listEl = h("div", { class: "split-list" });
    if (!prompts.length) listEl.append(h("div", { class: "empty" }, "No prompts yet."));
    for (const pr of prompts) {
      const vers = pr.versions || [];
      listEl.append(
        h("div", { class: "litem" + (st.selPrompt === pr.id ? " sel" : "") },
          h("button", {
            type: "button",
            onclick: () => {
              const v = vers.length ? vers[vers.length - 1].n : null;
              loadPromptVersion(pr.id, v, false);
            },
          },
          h("div", { class: "pcard-hd" },
            h("b", null, `${pr.id} · ${pr.type}`),
            pr.approved ? h("span", { class: "chip ok" }, `approved v${pr.approved}`) : h("span", { class: "chip dashed" }, "unapproved")),
          h("div", null, pr.title),
          h("div", { class: "muted" }, [pr.task, pr.run].filter(Boolean).join(" · "))),
          h("div", { class: "chips" }, vers.map((v) => h("button", {
            class: "fchip",
            type: "button",
            "aria-pressed": String(st.selPrompt === pr.id && st.selPromptVer === v.n),
            onclick: () => loadPromptVersion(pr.id, v.n, false),
          }, `v${v.n} · ${v.state}`)))));
    }

    const mainEl = h("div", { class: "split-main" });
    const curPrompt = prompts.find((x) => x.id === st.selPrompt);
    const pd = st.promptData;
    if (!curPrompt || !pd) {
      mainEl.append(h("div", { class: "empty" }, h("b", null, t("prompts")), "Generate or select a prompt version."));
    } else {
      const vers = curPrompt.versions || [];
      const vMeta = vers.find((x) => x.n === pd.version) || {};
      const gaps = pd.gaps || vMeta.gaps || [];
      const assumptions = pd.assumptions || vMeta.assumptions || [];
      const warnings = vMeta.warnings || [];
      const context = pd.context || vMeta.context || [];
      const canApprove = ["draft", "generated", "edited"].includes(pd.state);
      const canSupersede = !["executed", "superseded"].includes(pd.state);

      const diffSel = h("select", {
        "aria-label": t("diffWithL"),
        onchange: async (ev) => {
          st.promptDiffFrom = ev.target.value;
          if (!st.promptDiffFrom) { st.promptDiffData = null; renderStage(); return; }
          const res = await call("/api/prompt", { op: { project: st.pid, id: curPrompt.id, diff: Number(st.promptDiffFrom), version: pd.version } });
          if (res.ok === false) return toast(res.error, "bad");
          st.promptDiffData = res;
          renderStage();
        },
      },
      h("option", { value: "", selected: !st.promptDiffFrom }, t("noDiff")),
      vers.filter((v) => v.n !== pd.version).map((v) => h("option", { value: v.n, selected: Number(st.promptDiffFrom) === v.n }, `${t("diffWithL")} v${v.n} (${v.state})`)));

      add(mainEl,
        h("div", { class: "pcard-hd" },
          h("div", null,
            h("div", { class: "chips" },
              h("b", null, `${curPrompt.id}@v${pd.version}`),
              promptStateChip(pd.state),
              h("span", { class: "chip" }, curPrompt.type),
              curPrompt.task ? h("span", { class: "chip" }, curPrompt.task) : null,
              curPrompt.run ? h("span", { class: "chip" }, curPrompt.run) : null),
            h("h2", { class: "pcard-title" }, curPrompt.title)),
          h("div", { class: "acciones" },
            h("button", { class: "act", type: "button", onclick: () => copyText(pd.text || "") }, icon("copy"), t("copy")),
            h("button", {
              class: "act", type: "button",
              onclick: async () => {
                const res = await call("/api/prompt", { op: { project: st.pid, id: curPrompt.id, version: pd.version, check: true } });
                if (res.ok === false) return toast(res.error, "bad");
                st.promptFresh = res;
                renderStage();
              },
            }, t("checkFreshBtn")),
            vers.length > 1 ? diffSel : null,
            h("button", { class: "act", type: "button", onclick: () => openPromptEditDialog(curPrompt.id, pd.version, pd.text) }, t("editVersionBtn")),
            h("button", { class: "act", type: "button", onclick: () => openPromptGenerateDialog(curPrompt) }, t("regenBtn")),
            canApprove ? h("button", { class: "act primary", type: "button", onclick: () => openPromptApproveDialog(curPrompt.id, pd.version, gaps) }, t("approveBtn")) : null,
            canSupersede ? h("button", { class: "act danger", type: "button", onclick: () => openPromptSupersedeDialog(curPrompt.id, pd.version) }, t("supersedeVerBtn")) : null)),
        st.promptFresh ? h("div", { class: "msg " + (st.promptFresh.fresh ? "ok" : "warn") },
          h("b", null, st.promptFresh.fresh ? t("freshOk") : t("freshStale")),
          (st.promptFresh.stale || []).length ? h("ul", null, st.promptFresh.stale.map((sItem) => h("li", null, `${sItem.ref}: ${sItem.why}`))) : null,
          st.promptFresh.next ? h("div", null, st.promptFresh.next) : null) : null,
        gaps.length ? h("div", { class: "msg warn" },
          h("b", null, `${t("gapsH")} (${gaps.length})`),
          h("ul", null, gaps.map((g) => h("li", null,
            g.blocking ? h("span", { class: "chip bad" }, t("blockingBadge")) : null,
            g.blocking ? " " : "",
            g.text)))) : null,
        assumptions.length ? h("div", { class: "msg" },
          h("b", null, t("assumptionsH")),
          h("ul", null, assumptions.map((a) => h("li", null, a)))) : null,
        warnings.length ? h("div", { class: "msg warn" },
          h("b", null, t("warningsH")),
          h("ul", null, warnings.map((w) => h("li", null, w)))) : null,
        st.promptDiffData ? h("div", null,
          h("div", { class: "h3" }, `Diff v${st.promptDiffData.from} → v${st.promptDiffData.to}`),
          renderDiffPre(st.promptDiffData.diff)) : h("div", null,
          h("div", { class: "h3" }, t("promptTextH")),
          h("pre", { class: "pre-body" }, pd.text || "")),
        context.length ? h("div", null,
          h("div", { class: "h3" }, `${t("contextManifestH")} (${context.length})`),
          h("div", { class: "msgs" }, context.map((c) => h("div", { class: "rows" },
            h("div", null,
              h("span", { class: "k" }, `${c.source}: ${c.ref}`),
              h("span", { class: "v muted" }, [c.version && `v${c.version}`, c.status, c.head, c.bytes != null && `${c.bytes} B`].filter(Boolean).join(" · "))))))) : null);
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

  function renderPipeline(stages) {
    const pipe = h("div", { class: "pipeline" });
    (stages || []).forEach((sg, idx) => {
      if (idx > 0) pipe.append(h("span", { class: "parrow" }, "→"));
      pipe.append(
        h("div", { class: `pstage s-${sg.state}` },
          h("div", { class: "pcard-hd" },
            h("span", { class: "pstage-nm" }, sg.name || sg.id),
            stageStateChip(sg.state)),
          h("div", { class: "pstage-sub" },
            h("span", null, sg.id),
            h("span", null, `${t("attemptsL")}:${sg.attempts ?? 0} · ${t("iterL")}:${sg.iterations ?? 0}`))));
    });
    return pipe;
  }

  function renderWorkflowsView(view) {
    const runs = (st.proj && st.proj.run_details) || [];
    view.append(h("div", { class: "toolbar" },
      h("div", { class: "toolbar-grp" },
        h("span", { class: "h2" }, `${t("workflows")} (${runs.length})`),
        h("span", { class: "chip amber" }, t("badgeExec"))),
      h("div", { class: "toolbar-grp" },
        h("button", { class: "act primary", type: "button", onclick: openStartWorkflowDialog }, icon("plus"), t("startWorkflow")))));

    const scroll = h("div", { class: "scroll" });
    if (!runs.length) {
      scroll.append(h("div", { class: "empty" }, h("b", null, t("workflows")), "No workflow runs yet."));
      view.append(scroll);
      return;
    }

    // Run cards with horizontal stage pipeline
    for (const r of runs) {
      const selected = st.selRun === r.id;
      const params = r.params || {};
      scroll.append(
        h("div", {
          class: "card brk" + (selected ? "" : " clickable"),
          onclick: () => { if (!selected) loadRunDetail(r.id, false); },
        },
        h("div", { class: "pcard-hd" },
          h("div", { class: "chips" },
            h("b", null, `${r.id} · ${r.title}`),
            runStateChip(r.state),
            h("span", { class: "chip" }, `${r.template} v${r.version}`),
            r.task ? taskLinkChip(r.task) : null,
            h("span", { class: "chip" }, `${r.progress[0]}/${r.progress[1]} stages`),
            params.risk ? h("span", { class: "chip" }, `risk:${params.risk} · size:${params.size} · ${params.rigor}`) : null),
          !selected ? h("button", { class: "act", type: "button", onclick: (ev) => { ev.stopPropagation(); loadRunDetail(r.id, false); } }, "Inspect") : null),
        renderPipeline(r.stages)));
    }

    // Selected Run detail (from /api/get)
    const rd = st.runDetail;
    if (rd && rd.item) {
      const run = rd.item;
      const stageDef = rd.stage || null;
      const gate = rd.gate || null;
      const rState = run.state;

      const actions = [];
      if (rState === "running") {
        actions.push(h("button", { class: "act primary", type: "button", onclick: () => openRunCompleteDialog(run, stageDef) }, icon("check"), t("completeStageBtn")));
      }
      if (rState === "waiting_approval") {
        actions.push(h("button", { class: "act primary", type: "button", onclick: () => openRunApprovalDialog(run.id, stageDef && stageDef.id, "run.approve") }, icon("check"), t("approveBtn")));
        actions.push(h("button", { class: "act danger", type: "button", onclick: () => openRunApprovalDialog(run.id, stageDef && stageDef.id, "run.reject") }, t("rejectBtn")));
      }
      if (["running", "waiting_approval"].includes(rState)) {
        actions.push(h("button", { class: "act danger", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.fail", t("failStageBtn"), true, false) }, t("failStageBtn")));
      }
      if (rState === "running" && stageDef && stageDef.optional) {
        actions.push(h("button", { class: "act", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.skip", t("skipStageBtn"), true, false) }, t("skipStageBtn")));
      }
      if (rState === "running") {
        actions.push(h("button", { class: "act", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.input", t("reqInputBtn"), true, false) }, t("reqInputBtn")));
      }
      if (["running", "waiting_approval", "waiting_input"].includes(rState)) {
        actions.push(h("button", { class: "act", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.pause", t("pauseBtn"), false, false) }, t("pauseBtn")));
      }
      if (["paused", "waiting_input"].includes(rState)) {
        actions.push(h("button", { class: "act primary", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.resume", t("resumeBtn"), false, false) }, t("resumeBtn")));
      }
      if (["failed", "waiting_input"].includes(rState)) {
        actions.push(h("button", { class: "act primary", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.retry", t("retryBtn"), false, false) }, t("retryBtn")));
      }
      if (["running", "waiting_input", "paused", "failed", "completed"].includes(rState)) {
        actions.push(h("button", { class: "act", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.rerun", t("rerunBtn"), true, true) }, t("rerunBtn")));
      }
      if (!["cancelled", "completed"].includes(rState)) {
        actions.push(h("button", { class: "act danger", type: "button", onclick: () => openRunSimpleOpDialog(run, "run.cancel", t("cancelRunBtn"), true, false) }, t("cancelRunBtn")));
      }

      const contractCard = h("div", { class: "card brk" },
        h("div", { class: "h2" }, `${run.id} · ${t("contractH")}`, stageDef ? h("span", { class: "chip blue" }, `${stageDef.name} (${stageDef.id})`) : null),
        !stageDef ? h("p", { class: "muted" }, `Run state: ${rState}`) : h("div", { class: "rows" },
          stageDef.purpose ? rowKV(t("purpose"), stageDef.purpose) : null,
          rowKV(t("role"), stageDef.role),
          (stageDef.needs && stageDef.needs.length) ? rowKV(t("needsL"), stageDef.needs.join(", ")) : null,
          (stageDef.produces && stageDef.produces.length) ? rowKV(t("producesL"), stageDef.produces.join(", ")) : null,
          (stageDef.evidence && stageDef.evidence.length) ? rowKV(t("evidenceReqL"), stageDef.evidence.join(", ")) : null,
          stageDef.tasks ? rowKV("Tasks gate", stageDef.tasks) : null,
          rowKV(t("approvalReqL"), stageDef.approval ? "Yes (user)" : "No"),
          (stageDef.forbidden && stageDef.forbidden.length) ? rowKV(t("forbiddenL"), stageDef.forbidden.join("; ")) : null,
          stageDef.on_fail ? rowKV(t("onFailL"), `${stageDef.on_fail} (max ${stageDef.max_iterations})`) : null),
        h("div", { class: "h3" }, t("stageActionsH")),
        h("div", { class: "acciones" }, actions));

      const gateCard = h("div", { class: "card brk" },
        h("div", { class: "h2" }, t("gateH"),
          gate ? h("span", { class: "chip " + ((gate.missing || []).length ? "amber" : "ok") }, (gate.missing || []).length ? `${gate.missing.length} missing` : "ready") : null),
        !gate ? h("p", { class: "muted" }, "No active stage gate.") : h("div", { class: "msgs" },
          (rd.needs_missing && rd.needs_missing.length) ? h("div", { class: "msg err" },
            h("b", null, "Missing input prerequisites (needs)"),
            h("ul", null, rd.needs_missing.map((n) => h("li", null, n)))) : null,
          (gate.missing && gate.missing.length) ? h("div", { class: "msg warn" },
            h("b", null, t("gateMissing")),
            h("ul", null, gate.missing.map((m) => h("li", null, m)))) : h("div", { class: "msg ok" }, h("b", null, "All stage outputs & evidence satisfied")),
          (gate.satisfied && gate.satisfied.length) ? h("div", { class: "msg ok" },
            h("b", null, t("gateSatisfied")),
            h("ul", null, gate.satisfied.map((m) => h("li", null, m)))) : null,
          gate.approval ? h("div", { class: "msg " + (gate.approved ? "ok" : "warn") },
            `User approval: ${gate.approved ? "Approved" : "Required before stage passes"}`) : null));

      scroll.append(h("div", { class: "grid-2" }, contractCard, gateCard));

      // Assignments & Run log
      const assigns = run.assignments || [];
      const assignCard = h("div", { class: "card brk" },
        h("div", { class: "h2" }, `${t("assignmentsH")} (${assigns.length})`,
          h("button", { class: "act", type: "button", onclick: () => openAssignmentDialog(run, stageDef && stageDef.id) }, icon("plus"), t("addAssignBtn"))),
        !assigns.length ? h("p", { class: "muted" }, "No worker assignments recorded.") : h("div", { class: "msgs" },
          assigns.map((as) => h("div", { class: "msg" },
            h("div", { class: "pcard-hd" },
              h("b", null, `${as.id} · ${as.stage} (${as.role})`),
              h("span", { class: "chip" }, as.status)),
            h("div", { class: "muted" }, [as.worker && `worker: ${as.worker}`, as.runtime, as.task, as.writes ? "writes" : "read-only"].filter(Boolean).join(" · ")),
            !["accepted", "rejected"].includes(as.status) ? h("div", { class: "acciones" },
              ["started", "reported", "accepted", "rejected"].filter((stOpt) => stOpt !== as.status).map((stOpt) => h("button", {
                class: "mini",
                type: "button",
                onclick: () => {
                  const needNote = stOpt === "rejected";
                  const nInp = h("input", { type: "text", required: needNote });
                  openChangeDialog({
                    title: `${as.id} → ${stOpt}`,
                    autoPreview: !needNote,
                    buildFields: () => field(needNote ? t("reasonReq") : t("noteL"), nInp),
                    buildOp: () => ({ action: "assignment", run: run.id, id: as.id, status: stOpt, note: nInp.value.trim() || undefined }),
                  });
                },
              }, `→ ${stOpt}`))) : null))));

      const logEvents = (run.log || []).slice().reverse();
      const logCard = h("div", { class: "card brk" },
        h("div", { class: "h2" }, t("runLogH")),
        !logEvents.length ? h("p", { class: "muted" }, "—") : h("ul", { class: "bul" },
          logEvents.slice(0, 25).map((lg) => h("li", null,
            `${fmtWhen(lg.at)} · ${lg.event}${lg.stage ? " (" + lg.stage + ")" : ""}${lg.by ? " [" + lg.by + "]" : ""}${lg.note ? ": " + lg.note : ""}`))));

      scroll.append(h("div", { class: "grid-2" }, assignCard, logCard));
    }

    view.append(scroll);
  }

  // ---------------------------------------------------------------- View 10: Activity (/api/activity)
  function jumpToTarget(target) {
    if (!target || !st.proj) return;
    if (/^T-\d+$/.test(target)) loadTaskDetail(target, false);
    else if (/^W-\d+$/.test(target)) { st.selRun = target; setView("workflows"); }
    else if (/^P-\d+$/.test(target)) { st.selPrompt = target; setView("prompts"); }
    else if (/^(SPEC|REQ|ADR|K|RISK)-\d+$/.test(target)) { st.selSpec = target; setView("specs"); }
  }

  function renderActivityView(view) {
    const events = st.activity || [];
    const q = fold(st.actQuery);
    const filtered = events.filter((ev) => {
      if (st.actBy && ev.by !== st.actBy) return false;
      if (q && !fold(`${ev.action} ${ev.target} ${ev.by} ${ev.summary} ${ev.at}`).includes(q)) return false;
      return true;
    });

    const qInp = h("input", {
      type: "search",
      "data-search-key": "activity",
      value: st.actQuery,
      placeholder: t("actSearchPh"),
      "aria-label": t("actSearchPh"),
      oninput: (ev) => { st.actQuery = ev.target.value; renderStage(); },
    });
    els.search = qInp;

    view.append(h("div", { class: "toolbar" },
      h("div", { class: "toolbar-grp" },
        h("span", { class: "h2" }, `${t("activity")} (${filtered.length})`),
        h("div", { class: "search" }, icon("search"), qInp, h("kbd", null, "/")),
        h("div", { class: "chips" },
          ["", "user", "agent", "nexo"].map((actor) => h("button", {
            class: "fchip", type: "button", "aria-pressed": String(st.actBy === actor),
            onclick: () => { st.actBy = actor; renderStage(); },
          }, actor || t("allL"))))),
      h("div", { class: "toolbar-grp" },
        h("button", { class: "act", type: "button", onclick: () => loadActivity(false) }, icon("reload"), t("reload")))));

    if (!filtered.length) {
      view.append(h("div", { class: "empty" }, h("b", null, t("activity")), t("noActivity")));
      return;
    }

    const shown = filtered.slice(0, st.actLimit);
    const tbody = h("tbody", null, shown.map((ev) => h("tr", null,
      h("td", { class: "muted" }, `#${ev.n}`),
      h("td", { class: "muted" }, fmtWhen(ev.at)),
      h("td", null, h("span", { class: "chip " + (ev.by === "user" ? "ok" : ev.by === "nexo" ? "blue" : "") }, ev.by)),
      h("td", null, h("code", { class: "k" }, ev.action)),
      h("td", null, /^(T|W|P|SPEC|REQ|ADR|K|RISK)-\d+$/.test(ev.target || "")
        ? h("button", { class: "tlink", type: "button", onclick: () => jumpToTarget(ev.target) }, ev.target)
        : (ev.target || "—")),
      h("td", null, ev.summary || ""))));

    view.append(
      h("div", { class: "tbl-wrap" },
        h("table", { class: "tbl" },
          h("thead", null, h("tr", null,
            h("th", null, "#"),
            h("th", null, t("colWhen")),
            h("th", null, t("colBy")),
            h("th", null, t("colAction")),
            h("th", null, t("colTarget")),
            h("th", null, t("colSummary")))),
          tbody)));

    if (filtered.length > st.actLimit) {
      view.append(h("div", { class: "acciones" },
        h("button", { class: "act", type: "button", onclick: () => { st.actLimit += 150; renderStage(); } },
          t("showMore", { n: filtered.length - st.actLimit }))));
    }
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
      if ((st.view === "board" || st.view === "table") && els.search) {
        els.search.focus();
      } else if (st.view === "activity" && els.search) {
        els.search.focus();
      } else if (st.pid) {
        st.side = true;
        if (st.view !== "board" && st.view !== "table") setView("board");
        else renderAll();
        if (els.search) els.search.focus();
      }
    }
  });

  // ---------------------------------------------------------------- boot
  if (HOST) HOST.reload = () => loadAll(true);
  loadAll(false);
})();
