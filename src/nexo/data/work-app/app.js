/* Nexo Projects · the project workspace page.
   It answers three questions: what waits for me, what is being done, and what was agreed. The rules live on the server
   (`work.py`, `workflows.py`). A click does what it says and can be undone; a dialog opens only when something has to be
   written. What an agent does better from the conversation (prompts, workflows, delegation) is only read and approved here. */
"use strict";
(() => {
  // ---------------------------------------------------------------- i18n
  const STR = {
    en: {
      brand: "Nexo", projects: "Projects", overview: "Overview", tasks: "Tasks", documents: "Documents", agent: "Agent",
      summary: "Now", activity: "History", board: "Board", list: "List", plan: "Plan", docs: "Agreed", requirements: "Requirements",
      notes: "Notebook", runs: "Workflows", prompts: "Prompts", sessions: "Sessions",
      "hint-projects": "Everything you are working on. Open one to see what it needs from you.",
      "hint-activity": "Who changed what, and when. Filter by agent to review its work.",
      "hint-board": "Drag a card to move it, or open it to work on it.",
      "hint-list": "The same tasks as the board, to sort and find. Choose several to group them in a delivery.",
      "hint-plan": "What can start, what waits, and how the work could be split between agents.",
      "hint-docs": "What you and your agent agreed. Approving a document tells the agent it can build on it.",
      "hint-requirements": "What has to be delivered. The ones without a task come first.",
      "hint-notes": "Your private notes: what you think, plan and might do. An idea becomes a task when you decide to do it.",
      "hint-runs": "The stages your agent is following. It stops at the ones that need your approval.",
      "hint-prompts": "The instructions an agent receives before it writes code. Read them and approve them.",
      "hint-sessions": "Which conversation produced what.",
      theme: "Theme", tools: "Tools", reload: "Reload", close: "Close", search: "Search", searchKey: "Search ( / )", allProjects: "All projects", "only-all": "All", "only-active": "Active", "only-completed": "Finished", "only-archived": "Archived", showWhich: "Which projects to show", allArchived: "Everything is archived.", searchTasks: "Search tasks", workNow: "Work on this now", noDelivery: "Without a delivery", building: "The building of the project: a group of floors for each delivery, lit as far as its tasks got", wholeBuilding: "Whole building", noDate: "No date", openDelivery: "Open {x}", waitsForYou: "waits for you",
      pickProject: "Choose project", contextPack: "Copy context for another AI", copied: "Copied", copy: "Copy", cancel: "Cancel", save: "Save",
      undo: "Undo", undone: "Undone", saved: "Saved", noRes: "Could not load", add: "Add", more: "More fields",
      conflict: "The project changed meanwhile. It is up to date now: try again.",
      notSetUp: "Project workspace not set up", notSetUpText: "This vault has no project workspace yet. Ask your agent: \"set up a project for this repository\".",
      noProjects: "No projects yet", noProjectsText: "Create one here, or ask your agent: \"set up a project for this repository\".",
      newProject: "New project", editProject: "Edit project", newTask: "New task", editTask: "Edit",
      quickTask: "New task, then Enter", quickIdea: "Note an idea, then Enter", addDoc: "Add document", editDoc: "Edit",
      needsYou: "Waiting for you", nothingWaits: "Nothing waits for you.", inMotion: "In progress", canStart: "Can start",
      nothingMoves: "Nothing in progress. Start one of these, or write a new task.", nothingToStart: "Nothing in progress. Write a task below.",
      deliveries: "Deliveries", noDeliveries: "No deliveries. Group tasks under a name, such as \"Version 0.6.0\" or \"Bug fixes\".", seeAll: "See all",
      read: "Read", approve: "Approve", reject: "Reject", approved: "Approved", rejected: "Rejected", nextPending: "Next one waiting ({n})",
      draftWaits: "written, waits for your approval", promptWaits: "instructions for an agent", stageWaits: "stage that needs your approval",
      mustSettle: "to settle before starting", repoGone: "The code folder is not there", filesWrong: "Something is wrong in this project's files", basics: "Settle the basics with your agent", askAgent: "Copy the request", askAgentText: "In the project {p}, help me settle this: {x}.", copyForAgent: "Copy for my agent", askTask: "In the project {p}, work on the task {id}: \"{x}\". Read it first: nexo work get {id} --project {pid}", askDelivery: "In the project {p}, work on the delivery {id}: \"{x}\". Read it first, with its tasks: nexo work get {id} --project {pid}",
      overdue: "overdue since {d}", deliveryOverdue: "Delivery · was due on {d}", projectOverdue: "The project's target date was {d}", changeDate: "Change the date", toFinish: "Finished? It only needs your check", finish: "Finish", start: "Start", resume: "Resume", open: "Open",
      details: "Details", tasksDone: "Tasks done", checkedAs: "How they were checked", by_nexo: "{n} by Nexo", by_user: "{n} by you", by_agent: "{n} by an agent", nextDate: "Next date",
      noNotebook: "This project has no private notebook.", inFolders: "In folders, only in Obsidian: {x}", createNotebook: "Create notebook", notebookReady: "Notebook created",
      emptyNote: "empty", openInObsidian: "Edit in Obsidian", ideaSaved: "Idea noted", toTask: "Make it a task", taskCreated: "{id} created",
      name: "Name", purpose: "What it is for", target: "Target date", start_: "Start", repository: "Code folder", stage: "Stage", status: "Status", priority: "Priority",
      rigor: "Rigor", type: "Type", stack: "Technologies", description: "Description", objectives: "Objectives (one per line)", instructions: "Instructions for agents",
      title: "Title", criteria: "What must be true to finish it", criteriaPh: "One per line", delivery: "Delivery", due: "Due", kind: "Kind", labels: "Labels", deps: "Waits for",
      none: "(none)", anyDelivery: "Any delivery", anyStatus: "Open and done", archivedOnly: "Archived", clear: "Clear", noMatch: "No task matches.",
      showMore: "Show more ({n})", moveTo: "Move to…", waitsFor: "waits for {x}", noCriteria: "Nobody wrote what must be true to finish it.",
      verification: "Check", comments: "Comments", comment: "Comment", commentPh: "Write a comment", history: "History", archive: "Archive", restore: "Restore", archived: "Archived",
      finishTitle: "Finish {id}", finishCriteria: "Tick what is true", finishAsAsked: "It does what was asked: {x}", finishAll: "Tick everything to finish it, or leave the task open.",
      finishHow: "How did you check it?", finishHowPh: "For example: I opened it and tried it with two files", finishChecked: "Its checks passed: nothing else is needed.", checkedBefore: "It was reopened, so what was checked before does not count.",
      finishWaive: "Nexo did not see it pass ({x}). If you go on, it stays as accepted by you.", finished: "{id} finished", unblocked: "Can start now: {x}",
      waitsFirst: "{id} waits for {x}. Finish that first.", needReason: "Write a reason.", needText: "Write something.", saveAnyway: "Press Save again to keep it like this.", reason: "Reason", whyBlocked: "What blocks it?", whyReopen: "Why is it reopened?", whyReject: "What has to change?", note: "Note (optional)",
      sum: "{a} of {b}", deliverables: "What is delivered", deliveryCriteria: "What must be true", closeDelivery: "Close delivery", reopen: "Reopen", closed: "closed", readyToClose: "ready to close", newDelivery: "New delivery", deliveryPh: "For example: Version 0.6.0", pickTasks: "Which tasks does it group?", noTasksToGroup: "There are no open tasks. You can add them later.", minimize: "Minimize", chosen: "{n} chosen", choose: "Choose {id}", groupNew: "Group in a new delivery", addTo: "Add to…", grouped: "{x}: {n} added", editDelivery: "Edit delivery", deleteIt: "Delete", deleteDelivery: "Delete the delivery \"{x}\"? Its tasks ({n}) stay, without a delivery.", deleteProject: "Delete project", deleteProjectText: "Only a project without anything in it can be deleted. Its notebook goes with it if you never wrote in it. Your code folder is not touched.", deleted: "Deleted", deliveryTasks: "Its tasks", quickDeliveryTask: "New task for this delivery, and Enter",
      deliveryLeft: "To close it: finish its tasks and tick what it lists.",
      noDocs: "Nothing agreed yet", noDocsText: "Discuss it with your agent; what you agree on is kept here.", anyFamily: "All", private: "Private (never goes into an agent's instructions)", privateDoc: "Private",
      previous: "Previous versions", source: "Source", toDraft: "Back to draft", withdraw: "Withdraw approval", text: "Text", nothingHere: "Nothing here.",
      versions: "Version", gaps: "What it lacks", blocking: "Important", assumptions: "What it assumes", warnings: "Warnings", acceptGaps: "Approve it although something important is missing",
      runNow: "Current stage", whatIsMissing: "What is missing", askRun: "In the project {p}, the workflow \"{r}\" is at the stage \"{s}\" and still lacks: {x}. Go on with that.", needsApproval: "Needs your approval", pause: "Pause", cancelRun: "Cancel workflow", retry: "Try again", log: "Log", workers: "Who does what",
      ready: "Can start", blocked: "Waiting or blocked", rounds: "Rounds", round: "Round", critical: "What decides the end date", lanes: "Branches", lanesSub: "A proposal from your orchestration profile. Nothing is started from here.", laneLead: "Your chat", laneNoBranch: "no branch",
      noActivity: "No changes yet.", everyone: "Everyone", "by-user": "You", "by-agent": "Agent", "by-nexo": "Nexo",
      captured: "run by Nexo", claimed: "reported, not run by Nexo",
      "st-backlog": "Pending", "st-ready": "Ready", "st-in_progress": "In progress", "st-blocked": "Blocked", "st-in_review": "In review", "st-verification": "Checking", "st-done": "Done", "st-cancelled": "Cancelled",
      "col-planned": "Pending", "col-doing": "In progress", "col-review": "In review", "col-closed": "Finished",
      "pr-urgent": "Urgent", "pr-high": "High", "pr-medium": "Medium", "pr-low": "Low", "pr-none": "None",
      "vr-none": "not checked", "vr-pending": "to check", "vr-passed": "checked", "vr-reviewed": "reviewed by an agent", "vr-failed": "check failed", "vr-waived": "accepted by you",
      "ps-active": "Active", "ps-paused": "Paused", "ps-completed": "Completed", "ps-archived": "Archived",
      "sg-idea": "Idea", "sg-discovery": "Exploration", "sg-requirements": "Requirements", "sg-design": "Design", "sg-implementation": "Implementation", "sg-verification": "Verification", "sg-delivery": "Delivery", "sg-maintenance": "Maintenance", "sg-closed": "Closed",
      "rg-light": "Light", "rg-standard": "Standard", "rg-rigorous": "Rigorous",
      "ty-software": "Software", "ty-research": "Research", "ty-academic": "Academic", "ty-infrastructure": "Infrastructure", "ty-automation": "Automation", "ty-personal": "Personal", "ty-other": "Other",
      "tk-feature": "Feature", "tk-bug": "Bug", "tk-chore": "Chore", "tk-research": "Research", "tk-docs": "Documentation", "tk-test": "Tests", "tk-spike": "Trial", "tk-design": "Design", "tk-other": "Other",
      "fam-spec": "Requirements and definitions", "fam-decision": "Decisions", "fam-knowledge": "Knowledge", "fam-risk": "Risks",
      "ast-draft": "Draft", "ast-proposed": "Proposed", "ast-approved": "Approved", "ast-superseded": "Replaced", "ast-rejected": "Rejected",
      "pst-draft": "Draft", "pst-generated": "To approve", "pst-edited": "To approve", "pst-approved": "Approved", "pst-executed": "Used", "pst-superseded": "Replaced",
      "rst-running": "Running", "rst-waiting_approval": "Waits for your approval", "rst-waiting_input": "Waits for you", "rst-paused": "Paused", "rst-failed": "Failed", "rst-cancelled": "Cancelled", "rst-completed": "Completed",
      "sst-pending": "pending", "sst-active": "now", "sst-waiting_approval": "approval", "sst-passed": "done", "sst-failed": "failed", "sst-skipped": "skipped",
      "as-planned": "to start", "as-started": "working", "as-reported": "reported, not reviewed", "as-accepted": "accepted", "as-rejected": "rejected",
      "cov-uncovered": "no task", "cov-planned": "planned", "cov-implemented": "implemented", "cov-accepted": "done",
      "kd-brief": "Brief", "kd-dod": "Definition of done", "kd-test-strategy": "How it is tested", "kd-requirement": "Requirement", "kd-decision": "Decision", "kd-risk": "Risk", "kd-open-question": "Open question", "kd-constraint": "Constraint", "kd-problem": "Problem", "kd-architecture": "Architecture", "kd-conventions": "Conventions", "kd-vision": "Vision", "kd-story": "User story", "kd-nfr": "Quality requirement", "kd-use-case": "Use case", "kd-assumption": "Assumption", "kd-acceptance": "Acceptance", "kd-api": "API", "kd-data-model": "Data model", "kd-security": "Security", "kd-threat-model": "Threat model", "kd-overview": "Overview", "kd-environment": "Environment", "kd-current-state": "Current state", "kd-limitation": "Limitation", "kd-tech-debt": "Technical debt", "kd-integration": "Integration", "kd-research": "Research", "kd-review": "Review", "kd-note": "Note", "kd-changelog": "Changes", "kd-plan": "Plan",
      "ko-assignment": "Which file is the assignment", "ko-course-rules": "The rules of the course", "ko-brief": "What the project is and what stays out", "ko-requirements": "The requirements of the assignment",
      "ko-deliveries": "What is delivered", "ko-dod": "When a task is finished", "ko-test-strategy": "How it is tested", "ko-repository": "The folder of the code", "ko-questions": "The open questions",
      "act-task.add": "Task created", "act-task.update": "Task edited", "act-task.move": "Task moved", "act-task.criteria": "Criterion ticked", "act-task.waive": "Accepted without checks", "act-task.archive": "Task archived or restored", "act-task.comment": "Comment",
      "act-artifact.add": "Document written", "act-artifact.update": "Document edited", "act-artifact.status": "Document", "act-milestone.add": "Delivery created", "act-milestone.delete": "Delivery deleted", "act-milestone.update": "Delivery updated",
      "act-project.create": "Project created", "act-project.update": "Project edited", "act-evidence.add": "Check recorded", "act-prompt.generate": "Prompt written", "act-prompt.edit": "Prompt edited", "act-prompt.approve": "Prompt approved", "act-prompt.supersede": "Prompt replaced",
      "act-run.start": "Workflow started", "act-run.complete": "Stage completed", "act-run.approve": "Stage approved", "act-run.reject": "Stage rejected", "act-run.fail": "Stage failed", "act-session.start": "Session started", "act-session.report": "Session finished", "act-assignment": "Work assigned", "act-notebook": "Notebook created",
    },
    es: {
      brand: "Nexo", projects: "Proyectos", overview: "Resumen", tasks: "Tareas", documents: "Documentos", agent: "Agente",
      summary: "Ahora", activity: "Historial", board: "Tablero", list: "Lista", plan: "Plan", docs: "Acordado", requirements: "Requisitos",
      notes: "Cuaderno", runs: "Flujos", prompts: "Consignas", sessions: "Sesiones",
      "hint-projects": "Todo en lo que estás trabajando. Abrí uno para ver qué necesita de vos.",
      "hint-activity": "Quién cambió qué y cuándo. Filtrá por agente para revisar su trabajo.",
      "hint-board": "Arrastrá una tarjeta para moverla, o abrila para trabajar en ella.",
      "hint-list": "Las mismas tareas del tablero, para ordenar y buscar. Elegí varias para agruparlas en una entrega.",
      "hint-plan": "Qué puede empezar, qué espera y cómo se podría repartir entre agentes.",
      "hint-docs": "Lo que acordaste con tu agente. Aprobar un documento le dice que puede trabajar sobre eso.",
      "hint-requirements": "Lo que hay que entregar. Primero, lo que todavía no tiene tarea.",
      "hint-notes": "Tus notas privadas: lo que pensás, planeás o quizás hagas. Una idea pasa a ser tarea cuando decidís hacerla.",
      "hint-runs": "Las etapas que sigue tu agente. Se detiene en las que necesitan tu aprobación.",
      "hint-prompts": "Las instrucciones que recibe un agente antes de programar. Leelas y aprobalas.",
      "hint-sessions": "Qué conversación produjo qué.",
      theme: "Tema", tools: "Herramientas", reload: "Recargar", close: "Cerrar", search: "Buscar", searchKey: "Buscar ( / )", allProjects: "Todos los proyectos", "only-all": "Todos", "only-active": "Activos", "only-completed": "Terminados", "only-archived": "Archivados", showWhich: "Qué proyectos mostrar", allArchived: "Está todo archivado.", searchTasks: "Buscar tareas", workNow: "Trabajar en esto ahora", noDelivery: "Sin entrega", building: "El edificio del proyecto: un conjunto de pisos por entrega, encendido hasta donde llegaron sus tareas", wholeBuilding: "Ver el edificio", noDate: "Sin fecha", openDelivery: "Abrir {x}", waitsForYou: "te espera",
      pickProject: "Elegir proyecto", contextPack: "Copiar contexto para otra IA", copied: "Copiado", copy: "Copiar", cancel: "Cancelar", save: "Guardar",
      undo: "Deshacer", undone: "Deshecho", saved: "Guardado", noRes: "No se pudo cargar", add: "Agregar", more: "Más campos",
      conflict: "El proyecto cambió mientras tanto. Ya está actualizado: probá de nuevo.",
      notSetUp: "Espacio de proyectos no configurado", notSetUpText: "Esta bóveda todavía no tiene espacio de proyectos. Pedile a tu agente: «configurá un proyecto para este repositorio».",
      noProjects: "Todavía no hay proyectos", noProjectsText: "Creá uno acá, o pedile a tu agente: «configurá un proyecto para este repositorio».",
      newProject: "Nuevo proyecto", editProject: "Editar proyecto", newTask: "Nueva tarea", editTask: "Editar",
      quickTask: "Nueva tarea y Enter", quickIdea: "Anotá una idea y Enter", addDoc: "Agregar documento", editDoc: "Editar",
      needsYou: "Te espera a vos", nothingWaits: "No hay nada esperándote.", inMotion: "En curso", canStart: "Se puede empezar",
      nothingMoves: "No hay nada en curso. Empezá una de estas o escribí una tarea nueva.", nothingToStart: "No hay nada en curso. Escribí una tarea acá abajo.",
      deliveries: "Entregas", noDeliveries: "No hay entregas. Juntá tareas bajo un nombre, como «Versión 0.6.0» o «Corrección de errores».", seeAll: "Ver todo",
      read: "Leer", approve: "Aprobar", reject: "Rechazar", approved: "Aprobado", rejected: "Rechazado", nextPending: "Siguiente en espera ({n})",
      draftWaits: "está escrito, falta que lo apruebes", promptWaits: "instrucciones para un agente", stageWaits: "etapa que necesita tu aprobación",
      mustSettle: "hay que definirlo antes de empezar", repoGone: "La carpeta del código no está", filesWrong: "Algo está mal en los archivos de este proyecto", basics: "Definir lo básico con tu agente", askAgent: "Copiar el pedido", askAgentText: "En el proyecto {p}, ayudame a definir esto: {x}.", copyForAgent: "Copiar para mi agente", askTask: "En el proyecto {p}, trabajá en la tarea {id}: «{x}». Leela primero: nexo work get {id} --project {pid}", askDelivery: "En el proyecto {p}, trabajá en la entrega {id}: «{x}». Leela primero, con sus tareas: nexo work get {id} --project {pid}",
      overdue: "venció el {d}", deliveryOverdue: "Entrega · venció el {d}", projectOverdue: "La fecha objetivo del proyecto era el {d}", changeDate: "Cambiar la fecha", toFinish: "¿Ya está? Solo falta que la compruebes", finish: "Terminar", start: "Empezar", resume: "Retomar", open: "Abrir",
      details: "Detalles", tasksDone: "Tareas hechas", checkedAs: "Cómo se comprobaron", by_nexo: "{n} por Nexo", by_user: "{n} por vos", by_agent: "{n} por un agente", nextDate: "Próxima fecha",
      noNotebook: "Este proyecto no tiene cuaderno privado.", inFolders: "En carpetas, solo desde Obsidian: {x}", createNotebook: "Crear cuaderno", notebookReady: "Cuaderno creado",
      emptyNote: "vacía", openInObsidian: "Editar en Obsidian", ideaSaved: "Idea anotada", toTask: "Convertir en tarea", taskCreated: "{id} creada",
      name: "Nombre", purpose: "Para qué es", target: "Fecha objetivo", start_: "Inicio", repository: "Carpeta del código", stage: "Etapa", status: "Estado", priority: "Prioridad",
      rigor: "Rigor", type: "Tipo", stack: "Tecnologías", description: "Descripción", objectives: "Objetivos (uno por línea)", instructions: "Instrucciones para agentes",
      title: "Título", criteria: "Qué tiene que cumplirse para terminarla", criteriaPh: "Uno por línea", delivery: "Entrega", due: "Vence", kind: "Clase", labels: "Etiquetas", deps: "Espera a",
      none: "(ninguna)", anyDelivery: "Cualquier entrega", anyStatus: "Abiertas y hechas", archivedOnly: "Archivadas", clear: "Limpiar", noMatch: "Ninguna tarea coincide.",
      showMore: "Mostrar más ({n})", moveTo: "Mover a…", waitsFor: "espera a {x}", noCriteria: "Nadie escribió qué tiene que cumplirse para terminarla.",
      verification: "Comprobación", comments: "Comentarios", comment: "Comentar", commentPh: "Escribí un comentario", history: "Historial", archive: "Archivar", restore: "Restaurar", archived: "Archivada",
      finishTitle: "Terminar {id}", finishCriteria: "Marcá lo que se cumple", finishAsAsked: "Hace lo que se pedía: {x}", finishAll: "Marcá todo para terminarla, o dejala abierta.",
      finishHow: "¿Cómo lo comprobaste?", finishHowPh: "Por ejemplo: la abrí y la probé con dos archivos", finishChecked: "Sus chequeos pasaron: no hace falta nada más.", checkedBefore: "Se reabrió: lo que se había comprobado antes no cuenta.",
      finishWaive: "Nexo no vio que saliera bien ({x}). Si seguís, queda como aceptada por vos.", finished: "{id} terminada", unblocked: "Ya se puede empezar: {x}",
      waitsFirst: "{id} espera a {x}. Terminá eso primero.", needReason: "Escribí un motivo.", needText: "Escribí algo.", saveAnyway: "Apretá Guardar otra vez para dejarlo así.", reason: "Motivo", whyBlocked: "¿Qué la traba?", whyReopen: "¿Por qué se reabre?", whyReject: "¿Qué hay que cambiar?", note: "Nota (opcional)",
      sum: "{a} de {b}", deliverables: "Qué se entrega", deliveryCriteria: "Qué tiene que cumplirse", closeDelivery: "Cerrar entrega", reopen: "Reabrir", closed: "cerrada", readyToClose: "lista para cerrar", newDelivery: "Nueva entrega", deliveryPh: "Por ejemplo: Versión 0.6.0", pickTasks: "¿Qué tareas agrupa?", noTasksToGroup: "No hay tareas abiertas. Podés sumarlas después.", minimize: "Minimizar", chosen: "{n} elegidas", choose: "Elegir {id}", groupNew: "Agrupar en una entrega nueva", addTo: "Sumar a…", grouped: "{x}: {n} sumadas", editDelivery: "Editar entrega", deleteIt: "Eliminar", deleteDelivery: "¿Eliminar la entrega «{x}»? Sus tareas ({n}) quedan, sin entrega.", deleteProject: "Eliminar proyecto", deleteProjectText: "Solo se puede eliminar un proyecto sin nada adentro. Su cuaderno se va con él si nunca escribiste ahí. Tu carpeta de código no se toca.", deleted: "Eliminado", deliveryTasks: "Sus tareas", quickDeliveryTask: "Nueva tarea para esta entrega y Enter",
      deliveryLeft: "Para cerrarla: terminá sus tareas y marcá lo que pide.",
      noDocs: "Todavía no hay nada acordado", noDocsText: "Conversalo con tu agente; lo que acuerden queda acá.", anyFamily: "Todo", private: "Privado (nunca va a las instrucciones de un agente)", privateDoc: "Privado",
      previous: "Versiones anteriores", source: "Fuente", toDraft: "Volver a borrador", withdraw: "Retirar aprobación", text: "Texto", nothingHere: "No hay nada acá.",
      versions: "Versión", gaps: "Qué le falta", blocking: "Importante", assumptions: "Qué da por supuesto", warnings: "Avisos", acceptGaps: "Aprobarla aunque falte algo importante",
      runNow: "Etapa actual", whatIsMissing: "Qué falta", askRun: "En el proyecto {p}, el flujo «{r}» está en la etapa «{s}» y le falta: {x}. Seguí con eso.", needsApproval: "Necesita tu aprobación", pause: "Pausar", cancelRun: "Cancelar flujo", retry: "Reintentar", log: "Registro", workers: "Quién hace qué",
      ready: "Puede empezar", blocked: "Espera o está trabada", rounds: "Rondas", round: "Ronda", critical: "Lo que define la fecha final", lanes: "Ramas", lanesSub: "Propuesta según tu perfil de orquestación. Desde acá no se inicia nada.", laneLead: "Tu chat", laneNoBranch: "sin rama",
      noActivity: "Todavía no hay cambios.", everyone: "Todos", "by-user": "Vos", "by-agent": "Agente", "by-nexo": "Nexo",
      captured: "lo ejecutó Nexo", claimed: "informado, no lo ejecutó Nexo",
      "st-backlog": "Pendiente", "st-ready": "Lista", "st-in_progress": "En curso", "st-blocked": "Trabada", "st-in_review": "En revisión", "st-verification": "Comprobando", "st-done": "Hecha", "st-cancelled": "Cancelada",
      "col-planned": "Pendientes", "col-doing": "En curso", "col-review": "En revisión", "col-closed": "Terminadas",
      "pr-urgent": "Urgente", "pr-high": "Alta", "pr-medium": "Media", "pr-low": "Baja", "pr-none": "Ninguna",
      "vr-none": "sin comprobar", "vr-pending": "por comprobar", "vr-passed": "comprobada", "vr-reviewed": "revisada por un agente", "vr-failed": "falló un chequeo", "vr-waived": "aceptada por vos",
      "ps-active": "Activo", "ps-paused": "En pausa", "ps-completed": "Completado", "ps-archived": "Archivado",
      "sg-idea": "Idea", "sg-discovery": "Exploración", "sg-requirements": "Requisitos", "sg-design": "Diseño", "sg-implementation": "Implementación", "sg-verification": "Verificación", "sg-delivery": "Entrega", "sg-maintenance": "Mantenimiento", "sg-closed": "Cerrado",
      "rg-light": "Liviano", "rg-standard": "Normal", "rg-rigorous": "Riguroso",
      "ty-software": "Software", "ty-research": "Investigación", "ty-academic": "Académico", "ty-infrastructure": "Infraestructura", "ty-automation": "Automatización", "ty-personal": "Personal", "ty-other": "Otro",
      "tk-feature": "Función nueva", "tk-bug": "Error", "tk-chore": "Mantenimiento", "tk-research": "Investigación", "tk-docs": "Documentación", "tk-test": "Pruebas", "tk-spike": "Ensayo", "tk-design": "Diseño", "tk-other": "Otra",
      "fam-spec": "Requisitos y definiciones", "fam-decision": "Decisiones", "fam-knowledge": "Conocimiento", "fam-risk": "Riesgos",
      "ast-draft": "Borrador", "ast-proposed": "Propuesto", "ast-approved": "Aprobado", "ast-superseded": "Reemplazado", "ast-rejected": "Rechazado",
      "pst-draft": "Borrador", "pst-generated": "Por aprobar", "pst-edited": "Por aprobar", "pst-approved": "Aprobada", "pst-executed": "Usada", "pst-superseded": "Reemplazada",
      "rst-running": "En curso", "rst-waiting_approval": "Espera tu aprobación", "rst-waiting_input": "Te espera a vos", "rst-paused": "En pausa", "rst-failed": "Falló", "rst-cancelled": "Cancelado", "rst-completed": "Completado",
      "sst-pending": "pendiente", "sst-active": "ahora", "sst-waiting_approval": "aprobación", "sst-passed": "hecha", "sst-failed": "falló", "sst-skipped": "omitida",
      "as-planned": "por empezar", "as-started": "trabajando", "as-reported": "informado, sin revisar", "as-accepted": "aceptado", "as-rejected": "rechazado",
      "cov-uncovered": "sin tarea", "cov-planned": "planificado", "cov-implemented": "implementado", "cov-accepted": "hecho",
      "kd-brief": "Resumen del proyecto", "kd-dod": "Definición de terminado", "kd-test-strategy": "Cómo se prueba", "kd-requirement": "Requisito", "kd-decision": "Decisión", "kd-risk": "Riesgo", "kd-open-question": "Pregunta abierta", "kd-constraint": "Restricción", "kd-problem": "Problema", "kd-architecture": "Arquitectura", "kd-conventions": "Convenciones", "kd-vision": "Visión", "kd-story": "Historia de usuario", "kd-nfr": "Requisito de calidad", "kd-use-case": "Caso de uso", "kd-assumption": "Supuesto", "kd-acceptance": "Aceptación", "kd-api": "API", "kd-data-model": "Modelo de datos", "kd-security": "Seguridad", "kd-threat-model": "Modelo de amenazas", "kd-overview": "Panorama", "kd-environment": "Entorno", "kd-current-state": "Estado actual", "kd-limitation": "Limitación", "kd-tech-debt": "Deuda técnica", "kd-integration": "Integración", "kd-research": "Investigación", "kd-review": "Revisión", "kd-note": "Nota", "kd-changelog": "Cambios", "kd-plan": "Plan",
      "ko-assignment": "Cuál es la consigna", "ko-course-rules": "Las reglas de la materia", "ko-brief": "Qué es el proyecto y qué queda afuera", "ko-requirements": "Los requisitos de la consigna",
      "ko-deliveries": "Qué se entrega", "ko-dod": "Cuándo una tarea está terminada", "ko-test-strategy": "Cómo se prueba", "ko-repository": "La carpeta del código", "ko-questions": "Las preguntas abiertas",
      "act-task.add": "Tarea creada", "act-task.update": "Tarea editada", "act-task.move": "Tarea movida", "act-task.criteria": "Criterio marcado", "act-task.waive": "Aceptada sin chequeos", "act-task.archive": "Tarea archivada o restaurada", "act-task.comment": "Comentario",
      "act-artifact.add": "Documento escrito", "act-artifact.update": "Documento editado", "act-artifact.status": "Documento", "act-milestone.add": "Entrega creada", "act-milestone.delete": "Entrega eliminada", "act-milestone.update": "Entrega actualizada",
      "act-project.create": "Proyecto creado", "act-project.update": "Proyecto editado", "act-evidence.add": "Comprobación registrada", "act-prompt.generate": "Consigna escrita", "act-prompt.edit": "Consigna editada", "act-prompt.approve": "Consigna aprobada", "act-prompt.supersede": "Consigna reemplazada",
      "act-run.start": "Flujo iniciado", "act-run.complete": "Etapa completada", "act-run.approve": "Etapa aprobada", "act-run.reject": "Etapa rechazada", "act-run.fail": "Etapa fallida", "act-session.start": "Sesión iniciada", "act-session.report": "Sesión terminada", "act-assignment": "Trabajo asignado", "act-notebook": "Cuaderno creado",
    },
  };

  const { HOST, LANG, t, h, s, add, put, shape, mark, showDialog, say, fold, localDate, store, session, toggleTheme, railButton, railOf, hasPart, call } = nexoPage("work", STR);
  const known = (key, fallback) => (key in STR.en ? t(key) : fallback);
  const engine = nexoEngine(LANG, known);

  const ICONS = {
    plus: "M12 5v14M5 12h14", x: "M6 6l12 12M18 6L6 18", reload: "M20.5 12a8.5 8.5 0 1 1-2.6-6.1M20.5 3.4v5.2h-5.2",
    search: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M20 20l-4-4", copy: "M9 9h10v11H9zM5 15H4V4h11v1",
    theme: "M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4M12 7.5a4.5 4.5 0 1 0 0 9a4.5 4.5 0 1 0 0-9",
  };
  const RAIL = {
    projects: "M3 4h7v6H3zM12 4h5v6h-5zM3 12h5v5H3zM10 12h7v5h-7z", add: "M10 4v12M4 10h12", search: "M9 3.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11M13 13l4 4", context: "M7 3h9v11H7zM7 6H4v11h9v-3M9.5 6.5h4M9.5 9.5h4",
  };
  const icon = (name) => shape(24, ICONS[name]);

  // ---------------------------------------------------------------- state
  const COLUMNS = [["planned", ["backlog", "ready"]], ["doing", ["in_progress", "blocked"]], ["review", ["in_review", "verification"]], ["closed", ["done", "cancelled"]]];
  const CLOSED = ["done", "cancelled"];
  // a tone is a dot: ok settled, amber waits for someone, bad wrong, on active now, none nothing to say
  const TASK_TONE = { done: "ok", in_progress: "on", blocked: "bad", in_review: "amber", verification: "amber" };
  const CHECK_TONE = { passed: "ok", waived: "ok", failed: "bad", pending: "amber", reviewed: "amber" };
  const DOC_TONE = { approved: "ok", draft: "amber", proposed: "amber", rejected: "bad" };
  const RUN_TONE = { running: "on", waiting_approval: "amber", waiting_input: "amber", failed: "bad", completed: "ok" };
  const STAGE_TONE = { active: "on", waiting_approval: "amber", failed: "bad", passed: "ok" };
  const LOTS = 60;

  const st = {
    state: null, pid: session.get("nexo-work-pid") || null, proj: null, view: session.get("nexo-work-view") || "summary",
    last: {}, task: null, spot: null, picked: new Set(), doc: null, note: null, prompt: null, run: null, plan: null, lanes: null, activity: null,
    query: "", delivery: "", status: "", sort: ["status", 1], limits: {}, family: "", docQuery: "", by: "", open: {}, dock: null, at: null, shown: store.get("nexo-work-shown") || "all",
  };
  const app = document.getElementById("app"), dialog = document.getElementById("dialog"), els = {};
  dialog.addEventListener("close", () => { if (!dialog.open) dialog.replaceChildren(); });  // the event may come after another form opened
  const list = (key) => (st.proj && st.proj[key]) || [];
  const byId = (key, id) => list(key).find((x) => x.id === id) || null;
  const familyOf = (kind) => ((st.state && st.state.artifact_kinds) || {})[kind] || "knowledge";
  const kindName = (kind) => known("kd-" + kind, kind);
  const canGo = (from, to) => (((st.state && st.state.transitions) || {})[from] || []).includes(to);
  const pending = (doc) => ["spec", "decision"].includes(familyOf(doc.kind)) && ["draft", "proposed"].includes(doc.status);

  /* The parts of each tab. One without anything to show is not offered. */
  function tabs() {
    const live = list("tasks").filter((x) => !x.archived && !CLOSED.includes(x.status));
    const found = {
      overview: ["summary", "activity"],
      tasks: ["board", "list", live.some((x) => (x.depends_on || []).length || (x.paths || []).length) && "plan"],
      documents: ["docs", (((st.proj || {}).coverage || {}).total || 0) > 0 && "requirements", "notes"],
      agent: [list("runs").length && "runs", list("prompts").length && "prompts", list("sessions").length && "sessions"],
    };
    return Object.entries(found).map(([tab, views]) => [tab, views.filter(Boolean)]).filter(([, views]) => views.length);
  }
  const tabOf = (view) => (tabs().find(([, views]) => views.includes(view)) || [null])[0];

  // ---------------------------------------------------------------- small pieces
  const dot = (tone) => h("span", { class: "dot" + (tone ? " " + tone : "") });
  const chip = (tone, label) => h("span", { class: "chip " + (tone || "") }, label);
  const btn = (label, onclick, primary) => h("button", { class: "act" + (primary ? " primary" : ""), type: "button", onclick }, label);
  const mini = (label, onclick) => h("button", { class: "mini", type: "button", onclick }, label);
  const kv = (k, v) => (v == null || v === "" ? null : h("div", null, h("span", { class: "k" }, k), h("span", { class: "v" }, v)));
  const field = (label, control) => h("label", { class: "fld" }, h("span", null, label), control);
  const empty = (title, text, ...actions) => h("div", { class: "empty" }, title ? h("b", null, title) : null, text, actions.length ? h("div", { class: "acciones" }, actions) : null);
  const options = (pairs, now) => pairs.map(([value, label]) => h("option", { value, selected: value === (now || "") }, label));
  const lines = (text) => String(text || "").split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
  const words = (text) => String(text || "").split(",").map((x) => x.trim()).filter(Boolean);
  const day = (iso) => (iso ? new Date(iso.length === 10 ? iso + "T12:00:00" : iso).toLocaleDateString(LANG, { day: "numeric", month: "short", year: "numeric" }) : "");
  const moment = (iso) => (iso ? new Date(iso).toLocaleString(LANG, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");
  function gauge(done, total) {
    const n = 24, on = total ? Math.round((done / total) * n) : 0;
    return h("div", { class: "gauge" }, h("span", { class: "t", "aria-hidden": "true" }, Array.from({ length: n }, (_, k) => h("i", { class: k < on ? "" : "off" }))),
      h("span", null, `${total ? Math.round((done / total) * 100) : 0}%`));
  }
  function ticks(done, total) {
    const n = Math.min(total, 16), on = total ? Math.round((done / total) * n) : 0;
    return n ? h("span", { class: "ticks", "aria-hidden": "true" }, Array.from({ length: n }, (_, k) => h("i", { class: k < on ? "" : "off" }))) : null;
  }
  /* A part that stays open or closed while the page refreshes */
  const folded = (key, label, ...kids) => h("details", { open: Boolean(st.open[key]), ontoggle: (ev) => { st.open[key] = ev.target.open; } }, h("summary", { class: "h3" }, label), kids);
  /* One line that is written and sent with Enter. Its key keeps the focus after the page refreshes. */
  const quick = (key, label, send) => h("form", { class: "quick", onsubmit: async (ev) => {
    ev.preventDefault();
    const input = ev.target.querySelector("input"), value = input.value.trim();
    if (value && await send(value)) { const next = els.stage.querySelector(`[data-key="${key}"]`); if (next) { next.value = ""; next.focus(); } }
  } }, icon("plus"), h("input", { type: "text", maxlength: 200, "data-key": key, placeholder: label, "aria-label": label }));

  let toastTimer = null;
  function toast(text, { bad, action, lines: more } = {}) {
    document.querySelectorAll(".toast").forEach((n) => n.remove());
    const el = h("div", { class: "toast brk" + (bad ? " bad" : ""), role: bad ? "alert" : "status" },
      h("div", { class: "toast-row" }, h("span", null, text), action ? h("button", { class: "mini", type: "button", onclick: () => { el.remove(); action[1](); } }, action[0]) : null),
      more && more.length ? h("ul", null, more.map((x) => h("li", null, x))) : null);
    document.body.append(el);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.remove(), bad || action || (more && more.length) ? 8000 : 2600);
  }
  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); } catch (e) {
      const area = h("textarea", { value: text });
      document.body.append(area); area.select(); document.execCommand("copy"); area.remove();
    }
    toast(t("copied"));
  }

  // ---------------------------------------------------------------- the little Markdown that notes and documents use
  function inline(text) {
    return String(text).split(/(\*\*[^*\n]+\*\*|`[^`\n]+`|(?<!\w)_[^_\n]+_(?!\w)|\[\[[^\]\n]+\]\]|\[[^\]\n]+\]\([^)\n]+\))/).map((x) => {
      if (/^\*\*.+\*\*$/.test(x)) return h("strong", null, inline(x.slice(2, -2)));
      if (/^_.+_$/.test(x)) return h("em", null, inline(x.slice(1, -1)));
      if (/^`.+`$/.test(x)) return h("code", null, x.slice(1, -1));
      const wiki = /^\[\[([^\]|]+)(?:\|([^\]]+))?\]\]$/.exec(x), link = wiki || /^\[([^\]]+)\]\(([^)]+)\)$/.exec(x);
      if (!link) return x;
      const [label, target] = wiki ? [wiki[2] || wiki[1], wiki[1]] : [link[1], link[2]];
      const note = noteCalled(target);
      return note ? h("button", { class: "link", type: "button", onclick: () => openNote(note) }, label) : h("span", { class: "text-2", title: target }, label);
    });
  }
  const noteCalled = (target) => {
    const name = decodeURIComponent(String(target).split("#")[0].replace(/%(?![0-9a-f]{2})/gi, "%25")).replace(/^\.\//, "");
    const found = ((st.proj && st.proj.notebook) || { notes: [] }).notes.find((n) => n.note === name || n.note === name + ".md");
    return found ? found.note : null;
  };
  /* onItem(li, text, section) may add something to each first-level item; sections are counted by their "##" */
  function prose(text, onItem) {
    const out = h("div", { class: "prose" });
    let para = [], items = null, code = null, table = null, section = 0;
    const flush = () => {
      if (para.length) out.append(h("p", null, inline(para.join("\n"))));
      if (items) out.append(h(items.tag, null, items.rows.map((row) => { const li = h("li", null, inline(row.text)); if (onItem && !row.deep) onItem(li, row.text, section); return li; })));
      if (table) {
        const [head, ...rows] = table.filter((r) => !/^[\s|:-]+$/.test(r)).map((r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
        out.append(h("div", { class: "tbl-in" }, h("table", null, h("thead", null, h("tr", null, (head || []).map((c) => h("th", null, inline(c))))), h("tbody", null, rows.map((r) => h("tr", null, r.map((c) => h("td", null, inline(c)))))))));
      }
      para = []; items = null; table = null;
    };
    for (const line of String(text || "—").split(/\r?\n/)) {
      if (/^\s*```/.test(line)) { if (code) { out.append(h("pre", null, code.join("\n"))); code = null; } else { flush(); code = []; } continue; }
      if (code) { code.push(line); continue; }
      const head = /^(#{1,6})\s+(.+)$/.exec(line), item = /^(\s*)([-*]|\d+[.)])\s+(.+)$/.exec(line);
      if (head) { flush(); if (head[1] === "##") section++; out.append(h(head[1].length < 3 ? "h3" : "h4", null, inline(head[2]))); }
      else if (item) {
        const tag = /\d/.test(item[2]) ? "ol" : "ul";
        if (!items || (!item[1] && items.tag !== tag)) { flush(); items = { tag, rows: [] }; }
        items.rows.push({ text: item[3], deep: Boolean(item[1]) });
      } else if (/^\s*\|/.test(line)) { if (!table) { flush(); table = []; } table.push(line); }
      else if (!line.trim()) flush();
      else if (items && /^\s/.test(line)) items.rows[items.rows.length - 1].text += " " + line.trim();
      else { if (items || table) flush(); para.push(line); }
    }
    if (code) out.append(h("pre", null, code.join("\n")));
    flush();
    return out;
  }

  // ---------------------------------------------------------------- reading
  const read = (path, op) => call(path, { op: Object.assign({ project: st.pid }, op) });
  let seq = 0;
  async function load() {
    const my = ++seq;
    const state = await call("/api/state");
    if (my !== seq) return;
    if (state.ok === false) {
      if (st.state) return void toast(engine.tell(state.error) || t("noRes"), { bad: true });
      const el = document.getElementById("loading");
      el.hidden = false; el.textContent = `${t("noRes")}: ${engine.tell(state.error)}`;
      return;
    }
    st.state = state;
    const ids = (state.projects || []).filter((p) => !p.error).map((p) => p.id);
    if (!ids.includes(st.pid)) st.pid = st.view !== "projects" && ids.length === 1 ? ids[0] : null;
    if (!st.pid || st.view === "projects") { st.view = "projects"; return renderAll(); }
    const proj = await read("/api/project");
    if (my !== seq) return;
    if (proj.ok === false) { st.pid = null; st.proj = null; st.view = "projects"; renderAll(); return void toast(engine.tell(proj.error) || t("noRes"), { bad: true }); }
    st.proj = proj; st.plan = null; st.activity = null;
    if (st.task) { const now = byId("tasks", st.task.item.id) ? await read("/api/get", { id: st.task.item.id }) : null; st.task = now && now.ok !== false ? now : null; }
    await ready();
    if (my === seq) renderAll();
  }
  /* What the current view needs besides the project */
  async function ready() {
    const keep = (value) => (value.ok === false ? (toast(engine.tell(value.error) || t("noRes"), { bad: true }), null) : value);
    const pick = (rows, now) => rows.find((x) => x.id === now) || rows[0];
    if (!tabOf(st.view)) st.view = "summary";
    if (st.view === "docs") { const d = pick(docRows(), st.doc && st.doc.item.id); st.doc = d ? keep(await read("/api/get", { id: d.id })) : null; }
    if (st.view === "notes" && st.proj.notebook) {
      const names = st.proj.notebook.notes.map((n) => n.note), now = st.note && st.note.note;
      const name = [now, "IDEAS.md", names[0]].find((n) => names.includes(n));
      st.note = name ? keep(await read("/api/note", { note: name })) : null;
    }
    if (st.view === "prompts") {
      const p = pick(list("prompts"), st.prompt && st.prompt.prompt), same = p && st.prompt && st.prompt.prompt === p.id;
      st.prompt = p ? keep(await read("/api/prompt", { id: p.id, version: same ? st.prompt.version : p.versions[p.versions.length - 1].n })) : null;
    }
    if (st.view === "runs") { const r = pick(list("run_details"), st.run && st.run.item.id); st.run = r ? keep(await read("/api/get", { id: r.id })) : null; }
    if (st.view === "plan" && !st.plan) { st.plan = keep(await read("/api/plan")); st.lanes = await read("/api/lanes"); }
    if (st.view === "activity" && !st.activity) st.activity = (keep(await read("/api/activity", { limit: 500 })) || { events: [] }).events;
  }
  async function setView(view) {
    document.querySelectorAll(".toast").forEach((n) => n.remove());
    if (view === "projects") { st.view = view; session.set("nexo-work-view", view); st.task = st.at = null; return load(); }
    if (tabOf(view) !== tabOf(st.view)) st.task = st.at = null;  // what is open belongs to where it was opened
    st.view = view;
    st.last[tabOf(view)] = view;
    session.set("nexo-work-view", view);
    await ready();
    renderAll();
  }
  async function openProject(pid) {
    if (!pid) return setView("projects");
    Object.assign(st, { pid, proj: null, view: "summary", task: null, doc: null, note: null, prompt: null, run: null, plan: null, activity: null, query: "", delivery: "", status: "", limits: {}, last: {}, picked: new Set(), dock: null, at: null });
    session.set("nexo-work-pid", pid); session.set("nexo-work-view", "summary");
    await load();
  }
  /* A task opens under its own row. `spot` says which one, because the same task may also be listed in a delivery. A link
     from somewhere without a row for it goes to the list. */
  async function openTask(id, spot) {
    const found = await read("/api/get", { id });
    if (found.ok === false) return void toast(engine.tell(found.error), { bad: true });
    if (!spot && !rowsOf(els.stage, id).length) {
      Object.assign(st, { query: "", delivery: "", status: found.item.archived ? "archived" : "" });
      if (st.view !== "list") await setView("list");
    }
    Object.assign(st, { task: found, spot: spot || null });
    renderAll();
    const row = rowsOf(els.stage, id).find((x) => x.dataset.spot === st.spot), detail = els.stage.querySelector(".detail.of-task");
    if (row) { row.focus({ preventScroll: true }); if (detail) detail.scrollIntoView({ block: "nearest" }); row.scrollIntoView({ block: "nearest" }); }
    say(`${id} ${found.item.title}`);
  }
  const rowsOf = (where, id) => [...where.querySelectorAll(`[data-task="${id}"]`)].filter((x) => x.dataset.spot);
  const isOpen = (id, spot) => Boolean(st.task && st.task.item.id === id && st.spot === spot);
  const toggleTask = (id, spot) => (isOpen(id, spot) ? closeTask() : openTask(id, spot));
  function closeTask() {
    const id = st.task && st.task.item.id, spot = st.spot;
    st.task = null;
    renderAll();
    const from = id && rowsOf(els.stage, id).find((x) => x.dataset.spot === spot);
    if (from) from.focus();
  }
  async function openDoc(id) {
    const found = await read("/api/get", { id });
    if (found.ok === false) return void toast(engine.tell(found.error), { bad: true });
    Object.assign(st, { doc: found, view: "docs", family: "", docQuery: "", task: null });
    session.set("nexo-work-view", "docs");
    renderAll();
  }
  async function openNote(note) { st.note = { note }; await setView("notes"); }

  // ---------------------------------------------------------------- changing
  let busy = false;
  /* Send one change, or several that go together, and show the project as it stayed. Answers with the result, or null when
     nothing was written. */
  async function apply(ops, { done, undo, project = st.pid, show = true, quiet, more } = {}) {
    if (busy) return null;
    busy = true;
    app.setAttribute("aria-busy", "true");
    const many = Array.isArray(ops), user = (op) => Object.assign({}, op, { by: "user" });
    const body = { op: many ? ops.map(user) : user(ops), yes: true, show: st.task && show === true ? st.task.item.id : show };
    if (project) Object.assign(body, { project, expected: st.proj.revision });
    const res = await call("/api/change", body);
    busy = false;
    app.removeAttribute("aria-busy");
    if (res.ok === false) {
      const changed = /changed since it was read/i.test(res.error || "");
      if (changed) await load(); else renderAll();
      const text = changed ? t("conflict") : (res.errors && res.errors.length ? res.errors.map((x) => engine.tell(x.replace(/^change \d+: /, ""))).join(" ") : engine.tell(res.error) || t("noRes"));
      if (quiet) quiet(text); else toast(text, { bad: true });
      return null;
    }
    if (res.now && project) {
      st.proj = res.now; st.plan = null; st.activity = null;
      if (res.item) st.task = res.item;
      const card = (st.state.projects || []).find((p) => p.id === project);
      if (card) Object.assign(card, { name: res.now.project.name, status: res.now.project.status });
      await ready();
      renderAll();
    }
    const back = typeof undo === "function" ? undo(res) : undo;
    toast(done || t("saved"), { action: back ? [t("undo"), () => apply(back, { done: t("undone") })] : null, lines: [...(more ? more(res) : []), ...(res.warnings || (res.changes || []).flatMap((x) => x.warnings || [])).map(engine.tell)] });
    return res;
  }

  /* A small form. `send(problem)` returns whether it can close; problem(text) says what is missing without closing it. */
  function ask({ title, text, body, button, send }) {
    const problem = h("div", { class: "msg err", role: "alert", hidden: true });
    const say1 = (words1) => { problem.hidden = false; problem.textContent = words1; };
    const form = h("form", { class: "form brk", onsubmit: async (ev) => { ev.preventDefault(); problem.hidden = true; if (await send(say1)) dialog.close(); } },
      h("h2", null, title), text ? h("p", { class: "text-2" }, text) : null, body, problem,
      h("div", { class: "acciones" }, btn(t("cancel"), () => dialog.close()), h("button", { class: "act primary", type: "submit" }, button || t("save"))));
    if (dialog.open) dialog.close();  // one form may open another
    showDialog(dialog, form);
    const first = form.querySelector("input, textarea, select");
    if (first) first.focus();
  }
  function askReason(title, label, button, required, send) {
    const area = h("textarea", { name: "reason" });
    ask({ title, button, body: field(label, area), send: async (problem) => {
      const reason = area.value.trim();
      if (required && !reason) return problem(t("needReason"));
      return Boolean(await send(reason, problem));
    } });
  }

  function moveTask(task, to) {
    if (task.status === to) return;
    const doing = { action: "task.move", id: task.id, to };
    const waits = (task.waiting_for || []).join(", ");
    if (to === "in_progress" && waits) return void toast(t("waitsFirst", { id: task.id, x: waits }), { bad: true });
    if (to === "blocked") return askReason(`${task.id} · ${t("st-blocked")}`, t("whyBlocked"), t("save"), true, (reason, quiet) => apply(Object.assign(doing, { reason }), { quiet }));
    if (CLOSED.includes(task.status)) return askReason(`${task.id} · ${t("reopen")}`, t("whyReopen"), t("reopen"), true, (reason, quiet) => apply(Object.assign(doing, { reason }), { quiet }));
    return apply(doing, { done: `${task.id}: ${t("st-" + to)}`, undo: wayBack(task, to) });
  }
  /* Taking back a task that was finished: its checks still hold, what was ticked to finish it does not */
  const unfinish = (task, ticked) => [{ action: "task.move", id: task.id, to: "in_progress", reason: t("undo"), mistake: true }, ...(wayBack(task, "in_progress") || []),
    ...ticked.map((c) => ({ action: "task.criteria", id: task.id, criterion: c.id, met: false }))];
  /* The moves that take a task back to where it was, by the shortest way; none if it needs a reason or a check */
  function wayBack(task, from) {
    if (task.status === "blocked" || CLOSED.includes(task.status)) return null;
    if (task.status === from) return [];
    let ways = [[from]];
    for (let n = 0; n < 3; n++) {
      ways = ways.flatMap((way) => ["backlog", "ready", "in_progress", "in_review"].filter((to) => canGo(way[way.length - 1], to) && !way.includes(to)).map((to) => [...way, to]));
      const found = ways.find((way) => way[way.length - 1] === task.status);
      if (found) return found.slice(1).map((to) => ({ action: "task.move", id: task.id, to, reason: t("undo") }));
    }
    return null;
  }

  /* The steps between where a task is and "done", and what the user has to say on the way */
  async function finishTask(id) {
    const found = await read("/api/get", { id });
    if (found.ok === false) return void toast(engine.tell(found.error), { bad: true });
    const task = found.item, check = found.verification || { state: "none" }, waits = (found.waiting_for || []).join(", ");
    if (waits) return void toast(t("waitsFirst", { id, x: waits }), { bad: true });
    const criteria = task.acceptance || [];
    const boxes = (criteria.length ? criteria : [{ id: "c1", text: t("finishAsAsked", { x: task.title }), met: false }]).map((c) => ({ c, box: h("input", { type: "checkbox", checked: Boolean(c.met) }) }));
    const passed = ["passed", "waived"].includes(check.state), waive = !passed && !(["none", "reviewed"].includes(check.state) && !(check.missing || []).length);
    const how = h("textarea", { name: "how", placeholder: t("finishHowPh") });
    ask({
      title: t("finishTitle", { id }), text: task.title, button: t("finish"),
      body: h("div", { class: "msgs" }, h("div", { class: "h3" }, t("finishCriteria")), boxes.map(({ c, box }) => h("label", { class: "check" }, box, h("span", null, c.text))),
        passed ? h("p", { class: "text-2" }, t("finishChecked")) : [check.earlier ? h("p", { class: "text-2" }, t("checkedBefore")) : null, waive ? h("div", { class: "msg warn" }, t("finishWaive", { x: [...new Set([...(check.missing || []), ...(check.failed || [])])].map(engine.check).join(", ") || t("vr-" + check.state) })) : null, field(t("finishHow"), how)]),
      send: async (problem) => {
        if (boxes.some(({ box }) => !box.checked)) return problem(t("finishAll"));
        const words1 = how.value.trim();
        if (!passed && !words1) return problem(t("finishHow"));
        const ops = criteria.length ? [] : [{ action: "task.update", id, acceptance: [boxes[0].c.text] }];
        ops.push(...boxes.filter(({ c }) => !c.met).map(({ c }) => ({ action: "task.criteria", id, criterion: c.id, met: true })));
        if (!passed) ops.push(waive ? { action: "task.waive", id, reason: words1 } : { action: "evidence.add", kind: "manual", status: "passed", tasks: [id], summary: words1 });
        const path = { backlog: ["in_progress", "in_review"], ready: ["in_progress", "in_review"], blocked: ["in_progress", "in_review"], in_progress: ["in_review"] }[task.status] || [];
        ops.push(...[...path, "done"].map((to) => ({ action: "task.move", id, to })));
        const free = (res) => (res.changes || []).flatMap((x) => x.unblocked || []);
        return Boolean(await apply(ops, { done: t("finished", { id }), quiet: problem, undo: unfinish(task, boxes.filter(({ c }) => !c.met).map(({ c }) => c)),
          more: (res) => (free(res).length ? [t("unblocked", { x: free(res).join(", ") })] : []) }));
      },
    });
  }

  function taskForm(task) {
    const f = {
      title: h("input", { type: "text", name: "title", value: task ? task.title : "" }), description: h("textarea", { name: "description" }, (task && task.description) || ""),
      acceptance: h("textarea", { name: "acceptance", placeholder: t("criteriaPh") }, ((task && task.acceptance) || []).map((c) => c.text).join("\n")),
      milestone: h("select", { name: "milestone" }, options([["", t("none")], ...list("milestones").map((m) => [m.id, m.title])], task ? task.milestone : st.delivery)),
      due: h("input", { type: "date", name: "due", value: (task && task.due) || "" }),
      priority: h("select", { name: "priority" }, options(["urgent", "high", "medium", "low", "none"].map((p) => [p, t("pr-" + p)]), (task && task.priority) || "medium")),
      kind: h("select", { name: "kind" }, options(["feature", "bug", "chore", "research", "docs", "test", "spike", "design", "other"].map((k) => [k, t("tk-" + k)]), (task && task.kind) || "feature")),
      depends_on: h("input", { type: "text", name: "deps", placeholder: "T-1, T-2", value: ((task && task.depends_on) || []).join(", ") }),
      labels: h("input", { type: "text", name: "labels", value: ((task && task.labels) || []).join(", ") }),
    };
    const values = () => ({ title: f.title.value.trim(), description: f.description.value.trim(), acceptance: lines(f.acceptance.value), milestone: f.milestone.value || null, due: f.due.value || null,
      priority: f.priority.value, kind: f.kind.value, depends_on: words(f.depends_on.value), labels: words(f.labels.value) });
    const before = JSON.parse(JSON.stringify(values()));
    ask({
      title: task ? `${t("editTask")} · ${task.id}` : t("newTask"),
      body: h("div", { class: "msgs" }, field(t("title"), f.title), field(t("description"), f.description), field(t("criteria"), f.acceptance),
        h("div", { class: "three" }, field(t("delivery"), f.milestone), field(t("due"), f.due), field(t("priority"), f.priority)),
        h("details", null, h("summary", { class: "h3" }, t("more")), h("div", { class: "three" }, field(t("kind"), f.kind), field(t("deps"), f.depends_on), field(t("labels"), f.labels)))),
      send: async (problem) => {
        const now = values();
        if (!now.title) return problem(t("needText"));
        // only what changed: the rest may hold something that this form does not show
        const changed = Object.fromEntries(Object.entries(now).filter(([k, v]) => !task || JSON.stringify(v) !== JSON.stringify(before[k])));
        if (task && !Object.keys(changed).length) return true;
        return Boolean(await apply(Object.assign({ action: task ? "task.update" : "task.add" }, task ? { id: task.id } : {}, changed), { quiet: problem }));
      },
    });
  }
  async function quickTask(title, extra) {
    const res = await apply(Object.assign({ action: "task.add", title }, st.delivery ? { milestone: st.delivery } : {}, extra), {});
    if (res) toast(t("taskCreated", { id: res.created[0] }), { action: [t("open"), () => openTask(res.created[0])] });
    return res;
  }

  function projectForm(p) {
    const area = (name, value) => h("textarea", { name }, value || ""), pick = (name, prefix, values, now) => h("select", { name }, options(values.map((x) => [x, t(prefix + x)]), now));
    const f = {
      name: h("input", { type: "text", name: "name", value: p ? p.name : "" }), purpose: area("purpose", p && p.purpose),
      target: h("input", { type: "date", name: "target", value: (p && p.target) || "" }), start: h("input", { type: "date", name: "start", value: (p && p.start) || "" }),
      repository: h("input", { type: "text", name: "repository", value: (p && p.repository) || "" }),
      type: pick("type", "ty-", ["software", "research", "academic", "infrastructure", "automation", "personal", "other"], (p && p.type) || "software"),
      status: pick("status", "ps-", ["active", "paused", "completed", "archived"], (p && p.status) || "active"),
      stage: pick("stage", "sg-", ["idea", "discovery", "requirements", "design", "implementation", "verification", "delivery", "maintenance", "closed"], (p && p.stage) || "idea"),
      priority: pick("priority", "pr-", ["urgent", "high", "medium", "low", "none"], (p && p.priority) || "medium"),
      rigor: pick("rigor", "rg-", ["light", "standard", "rigorous"], (p && p.rigor) || "standard"),
      stack: h("input", { type: "text", name: "stack", value: ((p && p.stack) || []).join(", ") }), description: area("description", p && p.description),
      objectives: area("objectives", ((p && p.objectives) || []).join("\n")), instructions: area("instructions", p && p.instructions),
    };
    const values = () => Object.fromEntries(Object.entries(f).map(([k, el]) => [k, k === "stack" ? words(el.value) : k === "objectives" ? lines(el.value) : el.value.trim() || (["target", "start", "repository"].includes(k) ? null : "")]));
    const before = JSON.parse(JSON.stringify(values()));
    let chosen = false, doubts = "";
    f.rigor.addEventListener("change", () => { chosen = true; });
    f.type.addEventListener("change", () => { if (!p && !chosen) f.rigor.value = f.type.value === "personal" ? "light" : "standard"; });
    const isEmpty = p && !["tasks", "milestones", "artifacts", "evidence", "prompts", "sessions", "runs"].some((k) => list(k).length);
    ask({
      title: p ? t("editProject") : t("newProject"),
      body: h("div", { class: "msgs" }, field(t("name"), f.name), field(t("purpose"), f.purpose),
        h("div", { class: "two" }, p ? field(t("status"), f.status) : field(t("type"), f.type), field(t("target"), f.target)), field(t("repository"), f.repository),
        h("details", null, h("summary", { class: "h3" }, t("more")), h("div", { class: "msgs" },
          h("div", { class: "three" }, field(t("stage"), f.stage), field(t("priority"), f.priority), field(t("rigor"), f.rigor)),
          h("div", { class: "two" }, field(t("start_"), f.start), field(t("stack"), f.stack)), p ? field(t("type"), f.type) : null,
          field(t("description"), f.description), field(t("objectives"), f.objectives), field(t("instructions"), f.instructions))),
        isEmpty ? h("div", { class: "acciones" }, mini(t("deleteProject"), deleteProject)) : null),
      send: async (problem) => {
        const now = values();
        if (!now.name) return problem(t("needText"));
        const changed = Object.fromEntries(Object.entries(now).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(before[k]) || (!p && ["type", "stage", "rigor"].includes(k))));
        // a folder that is not there or dates the wrong way round are asked about once, before anything is written
        const doubt = async (op) => {
          if (!["repository", "start", "target"].some((k) => k in changed)) return false;
          const seen = await call("/api/change", { op: Object.assign({ by: "user" }, op), project: p ? st.pid : null, yes: false });
          const text = (seen.warnings || []).filter((x) => /repository|target date/.test(x)).map(engine.tell).join(" "), again = text === doubts;
          doubts = text;
          if (text && !again) problem(`${text} ${t("saveAnyway")}`);
          return Boolean(text) && !again;
        };
        if (p) {
          if (!Object.keys(changed).length) return true;
          const op = Object.assign({ action: "project.update" }, changed);
          return !(await doubt(op)) && Boolean(await apply(op, { quiet: problem }));
        }
        const taken = (st.state.projects || []).map((x) => x.id), base = fold(now.name).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40).replace(/-+$/, "") || "project";
        let id = base;
        for (let n = 2; taken.includes(id); n++) id = `${base}-${n}`;
        const op = Object.assign({ action: "project.create", id }, changed);
        if (await doubt(op)) return false;
        const res = await apply(op, { project: null, quiet: problem });
        if (res) { dialog.close(); await openProject(id); }
        return Boolean(res);
      },
    });
  }

  function deleteProject() {
    ask({ title: `${t("deleteProject")} · ${st.proj.project.name}`, text: t("deleteProjectText"), button: t("deleteIt"), send: async (problem) => {
      const res = await apply({ action: "project.delete" }, { done: t("deleted"), quiet: problem, show: false });
      if (res) { Object.assign(st, { pid: null, proj: null }); await setView("projects"); toast(t("deleted")); }
      return Boolean(res);
    } });
  }

  /* A delivery is a name for some tasks. What it includes and what it has to meet are only for those that need it. */
  function deliveryForm(m, chosen = []) {
    const texts = (rows) => (rows || []).map((x) => x.text).join("\n"), mine = (x) => (m ? x.milestone === m.id : chosen.includes(x.id));
    const title = h("input", { type: "text", name: "title", placeholder: t("deliveryPh"), value: m ? m.title : "" }), target = h("input", { type: "date", name: "target", value: (m && m.target) || "" });
    const what = h("textarea", { name: "deliverables", placeholder: t("criteriaPh") }, texts(m && m.deliverables)), must = h("textarea", { name: "criteria", placeholder: t("criteriaPh") }, texts(m && m.criteria));
    const boxes = list("tasks").filter((x) => !x.archived && (mine(x) || !CLOSED.includes(x.status))).map((x) => ({ x, box: h("input", { type: "checkbox", value: x.id, checked: mine(x) }) }));
    const now = () => ({ title: title.value.trim(), target: target.value || null, tasks: boxes.filter(({ box }) => box.checked).map(({ x }) => x.id), deliverables: lines(what.value), criteria: lines(must.value) });
    const before = JSON.parse(JSON.stringify(now())), had = m ? null : Object.fromEntries(list("tasks").map((x) => [x.id, x.milestone]));
    ask({ title: m ? t("editDelivery") : t("newDelivery"), body: h("div", { class: "msgs" }, h("div", { class: "two" }, field(t("title"), title), field(t("target"), target)),
      h("div", { class: "fld" }, h("span", null, t("pickTasks")), boxes.length ? h("div", { class: "pick", role: "group", "aria-label": t("pickTasks") }, boxes.map(({ x, box }) => h("label", { class: "check" }, box, h("span", null, x.title, h("small", null, [x.id, x.milestone && !mine(x) && deliveryName(x)].filter(Boolean).join(" · ")))))) : h("p", { class: "muted" }, t("noTasksToGroup"))),
      h("details", { open: Boolean(m && (what.value || must.value)) }, h("summary", { class: "h3" }, t("more")), h("div", { class: "msgs" }, field(t("deliverables"), what), field(t("deliveryCriteria"), must))),
      m ? h("div", { class: "acciones" }, mini(t("deleteIt"), () => ask({ title: t("deleteIt"), text: t("deleteDelivery", { x: m.title, n: list("tasks").filter((x) => x.milestone === m.id).length }), button: t("deleteIt"),
        send: async (problem) => { if (st.delivery === m.id) st.delivery = ""; return Boolean(await apply({ action: "milestone.delete", id: m.id }, { done: t("deleted"), quiet: problem })); } }))) : null),
      send: async (problem) => {
        const next = now(), changed = Object.fromEntries(Object.entries(next).filter(([k, v]) => (m ? JSON.stringify(v) !== JSON.stringify(before[k]) : v && v.length)));
        if (!next.title) return problem(t("needText"));
        if (!Object.keys(changed).length) return true;
        const undo = m ? null : (res) => [{ action: "milestone.delete", id: res.created[0] }, ...next.tasks.filter((id) => had[id]).map((id) => ({ action: "task.update", id, milestone: had[id] }))];
        const res = await apply(Object.assign({ action: m ? "milestone.update" : "milestone.add" }, m ? { id: m.id } : {}, changed), { quiet: problem, undo });
        if (res && !m) { st.picked.clear(); if (st.view === "summary") goTo(res.created[0]); else renderStage(); }
        return Boolean(res);
      } });
  }
  /* Put the chosen tasks in a delivery that exists */
  async function addToDelivery(id) {
    const tasks = list("tasks").filter((x) => st.picked.has(x.id) && x.milestone !== id), to = (x, milestone) => ({ action: "task.update", id: x.id, milestone });
    st.picked.clear();
    if (!tasks.length) return renderStage();
    await apply(tasks.map((x) => to(x, id)), { done: t("grouped", { x: byId("milestones", id).title, n: tasks.length }), undo: tasks.map((x) => to(x, x.milestone || null)) });
  }

  function docForm(doc) {
    const usual = ["requirement", "decision", "risk", "open-question", "constraint", "brief", "dod", "test-strategy"].filter((k) => k in st.state.artifact_kinds);
    const kind = h("select", { name: "kind" }, options(usual.map((k) => [k, kindName(k)]), "requirement"));
    const title = h("input", { type: "text", name: "title", value: doc ? doc.title : "" }), body = h("textarea", { class: "tall", name: "body" }, (doc && doc.body) || "");
    const secret = h("input", { type: "checkbox", checked: Boolean(doc && doc.private) });
    ask({ title: doc ? `${t("editDoc")} · ${doc.id}` : t("addDoc"),
      body: h("div", { class: "msgs" }, doc ? null : field(t("kind"), kind), field(t("title"), title), field(t("text"), body), h("label", { class: "check" }, secret, h("span", null, t("private")))),
      send: async (problem) => {
        if (!title.value.trim()) return problem(t("needText"));
        const op = { title: title.value.trim(), body: body.value, private: secret.checked };
        const res = await apply(Object.assign(op, doc ? { action: "artifact.update", id: doc.id } : { action: "artifact.add", kind: kind.value }), { quiet: problem });
        if (res && !doc) { dialog.close(); await openDoc(res.created[0]); }
        return Boolean(res);
      } });
  }
  const docStatus = (doc, to, reason) => Object.assign({ action: "artifact.status", id: doc.id, to }, reason ? { reason } : {});
  const approveDoc = (doc) => apply(docStatus(doc, "approved"), { done: `${doc.title}: ${t("approved")}`,
    undo: [docStatus(doc, "proposed"), ...(doc.status === "draft" ? [docStatus(doc, "draft")] : [])] });
  const rejectDoc = (doc) => askReason(`${t("reject")} · ${doc.title}`, t("whyReject"), t("reject"), false, (reason, quiet) => apply(docStatus(doc, "rejected", reason), { done: t("rejected"), quiet }));

  function approvePrompt(p, version) {
    const missing = ((p.versions.find((v) => v.n === version) || {}).gaps || []).filter((g) => g.blocking);
    const op = { action: "prompt.approve", id: p.id, version };
    if (!missing.length) return apply(op, { done: `${p.title}: ${t("approved")}` });
    const box = h("input", { type: "checkbox" });
    return ask({ title: `${t("approve")} · ${p.id}`, button: t("approve"), body: h("div", { class: "msgs" }, h("div", { class: "msg warn" }, h("b", null, t("gaps")), h("ul", null, missing.map((g) => h("li", null, engine.tell(g.text))))), h("label", { class: "check" }, box, h("span", null, t("acceptGaps")))),
      send: async (problem) => (box.checked ? Boolean(await apply(Object.assign(op, { accept_gaps: true }), { quiet: problem })) : problem(t("acceptGaps"))) });
  }
  const approveRun = (run, stage) => apply({ action: "run.approve", run, stage }, { done: t("approved") });
  const rejectRun = (run, stage) => askReason(`${t("reject")} · ${stage}`, t("whyReject"), t("reject"), true, (note, quiet) => apply({ action: "run.reject", run, stage, note }, { done: t("rejected"), quiet }));

  async function saveIdea(text) {
    const res = await read("/api/idea", { text });
    if (res.ok === false) { toast(engine.tell(res.error), { bad: true }); return false; }
    if (st.view === "notes") { await ready(); renderAll(); }
    toast(t("ideaSaved"), { action: st.view === "notes" ? null : [t("open"), () => openNote("IDEAS.md")] });
    return true;
  }
  async function createNotebook() {
    const res = await read("/api/notebook");
    if (res.ok === false) return void toast(engine.tell(res.error), { bad: true });
    await load();
    toast(t("notebookReady"));
  }
  /* "**Title** (date). The rest" -> a title and a description */
  function ideaParts(text) {
    const plain = (x) => x.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/[*`]/g, "").trim();
    const date = /\s*\(\d{1,4}[-/]\d{1,2}[-/]\d{1,4}\)/, bold = /^\*\*(.+?)\*\*(.*)$/s.exec(text);
    const [head, rest] = bold ? [bold[1], bold[2]] : [text.replace(date, ""), ""];
    let title = plain(head).replace(/[.:]$/, ""), description = plain(rest.replace(date, "")).replace(/^[.:,;\s–—-]+/, "");
    if (title.length > 150) { description = title; title = title.slice(0, 147).trimEnd() + "…"; }
    return { title, description };
  }

  // ---------------------------------------------------------------- shell
  function buildShell() {
    app.replaceChildren();
    els.rail = h("nav", { class: "rail brk", "aria-label": t("tools") });
    els.top = h("header", { class: "top brk" });
    els.bar = h("div", { class: "scale", role: "group" });
    els.stage = h("main", { class: "stage", tabindex: "-1" });
    app.append(els.stage, els.rail, els.top, els.bar);
    if (window.ResizeObserver) new ResizeObserver(() => { drawTowers(); building.fit(); }).observe(els.stage);
  }
  const copyContext = async () => { const res = await read("/api/context"); if (res.ok === false) toast(engine.tell(res.error), { bad: true }); else await copyText(res.text || ""); };

  function searchTasks() {
    const go = () => { const x = els.stage.querySelector(".search input"); if (x) x.focus(); };
    if (["board", "list", "docs"].includes(st.view)) go(); else setView("board").then(go);
  }

  function renderChrome() {
    const inside = st.view !== "projects" && Boolean(st.proj);
    put(els.rail, railOf(railButton(RAIL.projects, t("allProjects"), () => setView("projects"), !inside), railButton(RAIL.add, t(inside ? "newTask" : "newProject"), () => (inside ? taskForm(null) : projectForm(null))),
      inside ? [railButton(RAIL.search, t("searchTasks"), searchTasks), railButton(RAIL.context, t("contextPack"), copyContext)] : null));
    const now = inside ? tabOf(st.view) : null;
    const waits = { overview: inside && waiting().length, agent: inside && list("approvals").some((a) => a.run || a.prompt) };
    const projects = (st.state.projects || []).filter((p) => !p.error);
    const again = h("button", { class: "sq", type: "button", title: t("reload"), "aria-label": t("reload"), onclick: () => { again.classList.add("girando"); load(); } }, icon("reload"));
    put(els.top, h("button", { class: "brand", type: "button", "aria-label": t("projects"), onclick: () => setView("projects") }, mark(), t("brand")),
      h("nav", { class: "nav", "aria-label": t("projects") }, inside ? tabs().map(([tab, views]) => h("button", { type: "button", "aria-current": now === tab ? "page" : null, onclick: () => setView(views.includes(st.last[tab]) ? st.last[tab] : views[0]) }, t(tab), waits[tab] ? h("span", { class: "dot amber", title: t("needsYou") }) : null)) : null),
      h("div", { class: "meta" }, projects.length ? h("select", { class: "proj-pick", "aria-label": t("pickProject"), onchange: (ev) => openProject(ev.target.value) }, options([["", t("allProjects")], ...projects.map((p) => [p.id, p.name])], inside ? st.pid : "")) : null, again));
    const views = inside ? (tabs().find(([tab]) => tab === now) || [null, []])[1] : [];
    els.bar.hidden = inside && views.length < 2;
    put(els.bar, inside ? views.map((v) => h("button", { type: "button", "aria-pressed": String(v === st.view), onclick: () => setView(v) }, t(v))) : h("button", { type: "button", onclick: () => projectForm(null) }, icon("plus"), t("newProject")));
  }

  function renderAll() {
    document.getElementById("loading").hidden = true;
    app.hidden = false;
    if (!st.state.set_up) {
      els.stage = null;
      app.className = "app solo";
      app.replaceChildren(h("div", { class: "welcome brk" }, h("div", { class: "brand" }, mark(), t("brand")), h("h1", null, t("notSetUp")), h("p", null, t("notSetUpText")),
        h("div", { class: "acciones" }, btn(t("reload"), load), btn(t("theme"), toggleTheme))));
      return;
    }
    if (!els.stage || !els.stage.isConnected) buildShell();
    app.className = "app";
    renderChrome();
    renderStage();
    remember();
  }
  /* "Back" and "Forward" of a browser walk through the places where the reader was. Obsidian has its own. */
  let place = null;
  function remember() {
    if (HOST) return;
    const id = (key, name) => (st[key] && (name ? st[key].item && st[key].item.id : st[key])) || null;
    const now = { pid: st.pid, view: st.view, task: id("task", true), doc: st.view === "docs" ? id("doc", true) : null, run: st.view === "runs" ? id("run", true) : null, note: st.view === "notes" && st.note ? st.note.note : null, at: st.view === "summary" ? st.at : null };
    if (JSON.stringify(now) === JSON.stringify(place)) return;
    history[place ? "pushState" : "replaceState"](now, "");
    place = now;
  }
  window.addEventListener("popstate", async (ev) => {
    if (!ev.state || HOST) return;
    if (dialog.open) dialog.close();
    const { pid, view, task, doc, run, note, at } = place = ev.state, item = (id) => (id ? { item: { id } } : null);
    if (pid !== st.pid) st.proj = null;
    Object.assign(st, { pid, view, task: item(task), doc: item(doc), run: item(run), note: note ? { note } : null, at: at || null, dock: at ? "deliveries" : st.dock });
    await load();
  });
  const VIEWS = { projects: viewProjects, summary: viewSummary, activity: viewActivity, board: viewBoard, list: viewList, plan: viewPlan, docs: viewDocs, requirements: viewRequirements, notes: viewNotes, runs: viewRuns, prompts: viewPrompts, sessions: viewSessions };
  const HALF = "input[data-key], textarea[data-key]", CONTROLS = "button, input, select, textarea, summary";
  const SCROLLS = ".home, .scroll, .in, .tbl-wrap, .bcol-body, .split-main";
  /* Draw the view again where the reader was: same scroll, same field, same words half written */
  function renderStage() {
    const active = document.activeElement, field1 = active && els.stage.contains(active) ? active : null, key = field1 && field1.dataset.key;
    const at = key ? [field1.selectionStart, field1.selectionEnd] : null, half = {};
    els.stage.querySelectorAll(HALF).forEach((x) => { half[x.dataset.key] = x.value; });
    const where = `${st.pid}/${st.view}/${{ docs: st.doc && st.doc.item && st.doc.item.id, notes: st.note && st.note.note }[st.view] || ""}`, same = els.stage.dataset.where === where;
    const old = same ? [...els.stage.querySelectorAll(SCROLLS)].map((e) => e.scrollTop) : [];
    const view = h("div", { class: "view" }, "hint-" + st.view in STR.en ? h("p", { class: "hint" }, t("hint-" + st.view)) : null);
    // a control of an open task has no key: its place among the others says which one it was
    const detail = field1 && !key && field1.closest(".of-task"), nth = detail && st.task && detail.dataset.of === st.task.item.id ? [...detail.querySelectorAll(CONTROLS)].indexOf(field1) : -1;
    const spot = field1 && field1.dataset.spot;
    VIEWS[st.view](view);
    if (st.task && st.view !== "projects") unfold(view);
    els.stage.replaceChildren(view);
    const home = view.querySelector(".home");
    if (home) { if (same) void home.offsetHeight; home.classList.toggle("near", els.near = Boolean(st.at)); building.fit(); }  // from how it was to how it is, so that it moves
    drawTowers();
    els.stage.dataset.where = where;
    els.stage.querySelectorAll(SCROLLS).forEach((e, n) => { if (old[n]) e.scrollTop = old[n]; });
    els.stage.querySelectorAll(HALF).forEach((x) => { if (same && half[x.dataset.key]) x.value = half[x.dataset.key]; });
    const next = key && els.stage.querySelector(`[data-key="${key}"]`);
    const task = field1 && !key && field1.dataset.task, rows = task ? rowsOf(els.stage, task) : [], now = nth >= 0 && els.stage.querySelector(".of-task");
    const same1 = now ? now.querySelectorAll(CONTROLS)[nth] || rowsOf(els.stage, st.task.item.id)[0] : rows.find((x) => x.dataset.spot === spot) || rows[0];
    if (same1) same1.focus(); else if (field1 && !next) els.stage.focus({ preventScroll: true });  // the button that was pressed is gone: Tab goes on from here
    if (next) { next.focus(); try { next.setSelectionRange(...at); } catch (e) { /* a field without a cursor */ } }
  }

  // ---------------------------------------------------------------- projects
  function viewProjects(view) {
    const projects = st.state.projects || [], shut = (p) => ["completed", "archived"].includes(p.status);
    if (!projects.length) return void view.append(empty(t("noProjects"), t("noProjectsText"), btn(t("newProject"), () => projectForm(null), true)));
    // from here no project is open, so the change names its own
    const file = async (p, status) => {
      const res = await call("/api/change", { op: { action: "project.update", status, by: "user" }, project: p.id, yes: true });
      if (res.ok === false) return void toast(engine.tell(res.error), { bad: true });
      await load();
      toast(`${p.name}: ${t("ps-" + status)}`, { action: [t("undo"), () => file({ ...p, status }, p.status)] });
    };
    const card = (p) => {
      if (p.error) return h("div", { class: "pcard brk" }, h("b", null, p.id), h("div", { class: "msg err" }, engine.tell(p.error)));
      const counts = p.tasks || {}, total = Object.entries(counts).reduce((n, [k, v]) => (k === "cancelled" ? n : n + v), 0), next = (p.next_due || [])[0];
      const main = h("button", { class: "pcard has-tower brk", type: "button", onclick: () => openProject(p.id) }, towerOf(p), h("div", { class: "pcard-in" },
        h("div", { class: "pcard-hd" }, h("div", { class: "proj-nm" }, p.name), p.waits ? chip("amber", t("waitsForYou")) : chip({ active: "on", completed: "ok" }[p.status], t("ps-" + (p.status || "active")))),
        gauge(counts.done || 0, total), h("div", { class: "rows" }, kv(t("tasksDone"), t("sum", { a: counts.done || 0, b: total })), p.status === "active" && next ? kv(t("nextDate"), [day(next.due), next.due < localDate() ? h("span", { class: "late" }, dot("bad")) : null]) : null)));
      return h("div", { class: "pcard-box" }, main, shut(p) ? mini(t(p.status === "archived" ? "restore" : "archive"), () => file(p, p.status === "archived" ? "completed" : "archived")) : null);
    };
    const towerOf = (p) => towerView(specOf(p, (p.deliveries || []).map((x) => x.tasks), p.loose || []));
    const rank = (p) => (p.waits ? 0 : p.status === "active" ? 1 : p.status === "completed" ? 3 : p.status === "archived" ? 4 : 2);
    // what is archived is out of sight until it is asked for; what is finished can be hidden with "Active"
    const FILTERS = { all: (p) => p.status !== "archived", active: (p) => !shut(p), completed: (p) => p.status === "completed", archived: (p) => p.status === "archived" };
    const found = (key) => projects.filter((p) => p.error || FILTERS[key](p)), offered = Object.keys(FILTERS).filter((key) => key === "all" || found(key).some((p) => !p.error)), now = offered.includes(st.shown) ? st.shown : "all";
    const chips = offered.map((key) => h("button", { class: "fchip", type: "button", "aria-pressed": String(key === now), onclick: () => { st.shown = key; store.set("nexo-work-shown", key); renderStage(); } }, t("only-" + key), h("span", { class: "muted" }, String(found(key).length))));
    const rows = found(now).sort((a, b) => rank(a) - rank(b));
    if (offered.length > 1) view.append(h("div", { class: "tools", role: "group", "aria-label": t("showWhich") }, chips));
    view.append(h("div", { class: "scroll" }, rows.length ? h("div", { class: "grid-cards" }, rows.map(card)) : empty(null, t("allArchived"))));
  }

  // ---------------------------------------------------------------- overview
  const itemRow = (tone, title, sub, ...end) => h("div", { class: "item" }, dot(tone), h("span", { class: "nm" }, title, sub ? h("small", null, sub) : null), h("span", { class: "end" }, end));
  /* Everything that needs the user, each with what settles it */
  function waiting() {
    const late = [], rows = [], open = [], seen = new Set(), today = localDate(), p = (st.proj || {}).project || {}, active = (p.status || "active") === "active";
    const stageOf = (id, sid) => engine.stage((((byId("run_details", id) || {}).stages || []).find((x) => x.id === sid) || {}).name || sid);
    const addDoc = (id) => { const d = byId("artifacts", id); if (d && !seen.has(id)) { seen.add(id); rows.push(() => itemRow("amber", d.title, t("draftWaits"), btn(t("read"), () => openDoc(id)), btn(t("approve"), () => approveDoc(d)))); } };
    for (const a of list("approvals")) {
      if (a.run) { const r = byId("runs", a.run); rows.push(() => itemRow("amber", r ? r.title : a.run, `${stageOf(a.run, a.stage)} · ${t("stageWaits")}`, btn(t("open"), () => { st.run = { item: { id: a.run } }; setView("runs"); }), btn(t("approve"), () => approveRun(a.run, a.stage)))); }
      else if (a.artifact) addDoc(a.artifact);
      else { const p = byId("prompts", a.prompt); if (p) rows.push(() => itemRow("amber", p.title, t("promptWaits"), btn(t("read"), () => { st.prompt = { prompt: a.prompt, version: a.version }; setView("prompts"); }), btn(t("approve"), () => approvePrompt(p, a.version)))); }
    }
    const start = (st.proj && st.proj.kickoff) || { items: [] };
    const lost = active && start.repository === "missing";
    if (lost) late.push(() => itemRow("bad", t("repoGone"), p.repository, btn(t("editProject"), () => projectForm(p))));
    if (active) for (const i of start.items) {
      if (i.state !== "missing" || (lost && i.id === "repository")) continue;
      const waits = (i.waiting || []).filter((id) => byId("artifacts", id));
      if (waits.length) waits.forEach(addDoc);
      else open.push(known("ko-" + i.id, i.title));
    }
    // what nobody has written yet is one conversation with the agent, so it is one row
    if (open.length) {
      const all = open.map((x) => x.charAt(0).toLowerCase() + x.slice(1)).join("; ");
      rows.push(() => itemRow("amber", open.length > 1 ? t("basics") : open[0], open.length > 1 ? all : t("mustSettle"), btn(t("askAgent"), () => copyText(t("askAgentText", { p: st.proj.project.name, x: all })))));
    }
    if (active && p.target && p.target < today) late.push(() => itemRow("bad", p.name, t("projectOverdue", { d: day(p.target) }), btn(t("changeDate"), () => projectForm(p))));
    for (const m of deliveries()) if (m.status !== "closed" && m.target && m.target < today) late.push(() => itemRow("bad", m.title, t("deliveryOverdue", { d: day(m.target) }), btn(t("changeDate"), () => deliveryForm(m)), (m.progress || {}).state === "ready_to_close" ? closeButton(m) : null));
    for (const task of list("tasks")) {
      if (task.archived || CLOSED.includes(task.status)) continue;
      const review = ["in_review", "verification"].includes(task.status);
      if (task.due && task.due < today) late.push(() => taskLine("needs", task, "bad", [task.id, deliveryName(task), t("overdue", { d: day(task.due) })], review ? btn(t("finish"), () => finishTask(task.id)) : null));
      else if (review) rows.push(() => taskLine("needs", task, "amber", [task.id, deliveryName(task), t("toFinish")], btn(t("finish"), () => finishTask(task.id))));
    }
    return [...late, ...rows];
  }
  /* The next one first, those without a date after, and what is closed at the end */
  const deliveries = () => list("milestones").slice().sort((a, b) => { const key = (m) => (m.status === "closed" ? "2" : "1") + (m.target || "9999"); return key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0; });
  const deliveryName = (task) => (byId("milestones", task.milestone) || {}).title || null;
  const closeButton = (m) => btn(t("closeDelivery"), () => apply({ action: "milestone.update", id: m.id, close: true }, { done: `${m.title}: ${t("closed")}`, undo: { action: "milestone.update", id: m.id, reopen: true, reason: t("undo") } }), true);
  /* A row that opens under itself, the same for a task and for a delivery. The one of a task is filled in by unfold(). */
  const openRow = (id, spot, open, toggle, tone, title, sub, ...end) => h("div", { class: "item opens" + (open ? " sel" : "") }, dot(tone),
    h("button", { class: "nm item-link", type: "button", "data-task": id, "data-spot": spot, "aria-expanded": String(open), onclick: toggle }, title, h("small", null, sub.filter(Boolean).join(" · "))),
    h("span", { class: "end" }, end), h("button", { class: "tg", type: "button", tabindex: "-1", "aria-hidden": "true", title: t(open ? "minimize" : "open"), onclick: toggle }, h("span")));
  const taskLine = (place, task, tone, sub, ...end) => openRow(task.id, place, isOpen(task.id, place), () => toggleTask(task.id, place), tone, task.title, sub, end);
  const taskRow = (place, task, button) => taskLine(place, task, task.status === "done" ? "ok" : TASK_TONE[task.status], [task.id, !place.startsWith("m-") && deliveryName(task), task.status === "blocked" && t("st-blocked"), ["urgent", "high"].includes(task.priority) && t("pr-" + task.priority), task.due && day(task.due)], button);
  /* The step that comes next for a task */
  const nextStep = (x) => (CLOSED.includes(x.status) || (x.ready === false && ["backlog", "ready"].includes(x.status)) ? null : ["backlog", "ready"].includes(x.status) ? btn(t("start"), () => moveTask(x, "in_progress")) : x.status === "blocked" ? btn(t("resume"), () => moveTask(x, "in_progress")) : btn(t("finish"), () => finishTask(x.id)));
  const toAgent = (text, item) => btn(t("copyForAgent"), () => copyText(t(text, { p: st.proj.project.name, pid: st.pid, id: item.id, x: item.title })));
  function deliveryRow(m) {
    const now = m.progress || { tasks: 0, done: 0 }, closed = m.status === "closed", can = now.state === "ready_to_close", key = "m-" + m.id, late = !closed && m.target && m.target < localDate();
    const mine = list("tasks").filter((x) => x.milestone === m.id && !x.archived && x.status !== "cancelled");
    const tick = (x, part, flag) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: Boolean(x[flag]), disabled: closed, onchange: (ev) => {
      const op = (value) => ({ action: "milestone.update", id: m.id, [part]: x.id, [flag]: value });
      apply(op(ev.target.checked), { undo: op(!ev.target.checked) });
    } }), h("span", null, x.text));
    const part = (label, rows, name, flag) => (rows && rows.length ? h("div", { class: "crit-list" }, h("div", { class: "h3" }, label), rows.map((x) => tick(x, name, flag))) : null);
    const open = st.at === m.id, toggle = () => goTo(open ? null : m.id);
    const row = openRow(m.id, key, open, toggle, closed ? "ok" : late ? "bad" : can ? "amber" : "", m.title, [m.id, m.target && (late ? t("overdue", { d: day(m.target) }) : day(m.target)), closed ? t("closed") : can && t("readyToClose")], ticks(now.done, now.tasks), now.tasks ? `${now.done}/${now.tasks}` : null);
    if (!open) return row;
    return [row, h("div", { class: "detail" },
      h("div", { class: "acciones" }, closed ? btn(t("reopen"), () => askReason(`${t("reopen")} · ${m.title}`, t("whyReopen"), t("reopen"), true, (reason, quiet) => apply({ action: "milestone.update", id: m.id, reopen: true, reason }, { quiet })))
        : [can ? closeButton(m) : null, btn(t("editTask"), () => deliveryForm(m)), toAgent("askDelivery", m)]),
      m.description ? prose(m.description) : null,
      mine.length ? h("div", null, h("div", { class: "h3" }, t("deliveryTasks")), h("div", { class: "list" }, mine.map((x) => taskRow(key, x, nextStep(x))))) : null,
      closed ? null : quick("task-" + m.id, t("quickDeliveryTask"), (title) => quickTask(title, { milestone: m.id })),
      part(t("deliverables"), m.deliverables, "deliverable", "done"), part(t("deliveryCriteria"), m.criteria, "criterion", "met"),
      closed || can || ![...(m.deliverables || []), ...(m.criteria || [])].length ? null : h("p", { class: "muted" }, t("deliveryLeft")))];
  }
  const stageName = (r) => (r.stage ? engine.stage((((byId("run_details", r.id) || {}).stages || []).find((x) => x.id === r.stage) || {}).name || r.stage) : null);
  function viewSummary(view) {
    const d = st.proj, p = d.project, prog = d.progress || { tasks: 0, done: 0 }, live = list("tasks").filter((x) => !x.archived);
    // who says that the finished tasks are right: a command that Nexo ran, the user, or only an agent
    const by = { nexo: 0, user: 0, agent: 0 };
    for (const x of live) if (x.status === "done") { if (x.verification === "waived") by.user++; else if (x.verification === "passed") by[x.checked_by || "user"]++; else if (x.verification === "reviewed") by.agent++; }
    const checked = Object.entries(by).filter(([, n]) => n).map(([who, n]) => t("by_" + who, { n })).join(" · ");
    const doing = live.filter((x) => ["in_progress", "blocked"].includes(x.status)), can = live.filter((x) => x.ready), some = st.limits.can || 5;
    const flows = list("runs").filter((r) => !["cancelled", "completed"].includes(r.state));
    const needs = waiting(), book = d.notebook;
    const rows = [...doing.map((x) => taskRow("doing", x, nextStep(x))),
      ...flows.map((r) => h("button", { class: "item", type: "button", onclick: () => { st.run = { item: { id: r.id } }; setView("runs"); } }, dot(RUN_TONE[r.state]), h("span", { class: "nm" }, r.title, h("small", null, `${t("runs")} · ${stageName(r) || t("rst-" + r.state)}`)), h("span", { class: "end" }, ticks(r.progress[0], r.progress[1]))))];
    const wrong = (d.problems || []).map(engine.tell);
    // the parts of the dock: each with how many it holds and what it shows
    const PARTS = {
      needs: [t("needsYou"), needs.length, () => (needs.length ? h("div", { class: "list" }, needs.map((make) => make())) : h("div", { class: "quiet" }, dot("ok"), t("nothingWaits")))],
      doing: [t("inMotion"), rows.length, () => (rows.length ? h("div", { class: "list" }, rows) : h("div", { class: "quiet" }, t(can.length ? "nothingMoves" : "nothingToStart")))],
      can: [t("canStart"), can.length, () => h("div", { class: "list" }, can.slice(0, some).map((x) => taskRow("can", x, nextStep(x))), can.length > some ? h("button", { class: "item more", type: "button", onclick: () => { st.limits.can = some + 20; renderStage(); } }, t("showMore", { n: can.length - some })) : null, quick("task", t("quickTask"), quickTask))],
      deliveries: [t("deliveries"), list("milestones").length, () => [list("milestones").length ? h("div", { class: "list" }, deliveries().map(deliveryRow)) : h("div", { class: "quiet" }, t("noDeliveries")), h("div", { class: "acciones" }, h("button", { class: "mini", type: "button", onclick: () => deliveryForm(null) }, icon("plus"), t("newDelivery")))]],
      book: [t("notes"), 0, () => (book ? h("div", { class: "list" }, quick("idea", t("quickIdea"), saveIdea), ["IDEAS.md", "ROADMAP.md", "STATUS.md", "DECISIONS.md"].map((n) => book.notes.find((x) => x.note === n)).filter(Boolean).map((n) => h("button", { class: "item", type: "button", onclick: () => openNote(n.note) }, dot(""), h("span", { class: "nm" }, n.title), n.empty ? h("span", { class: "end" }, t("emptyNote")) : null)), h("button", { class: "item more", type: "button", onclick: () => setView("notes") }, t("seeAll")))
        : h("div", { class: "quiet" }, t("noNotebook"), btn(t("createNotebook"), createNotebook)))],
    };
    // an open task that moved to another part takes the dock with it
    if (st.task && st.dock) { const now = byId("tasks", st.task.item.id), home = now && homeOf(now); if (home && st.spot === st.dock && home !== st.dock && ["needs", "doing", "can"].includes(st.dock)) { st.dock = home.startsWith("m-") ? "deliveries" : home; st.spot = home; if (home.startsWith("m-")) st.at = home.slice(2); } }
    if (st.at && !byId("milestones", st.at)) st.at = null;
    const shown = st.at ? "deliveries" : st.dock || ["deliveries", "needs", "doing", "can"].find((k) => PARTS[k][1]) || "can";
    const tabsOf = Object.entries(PARTS).map(([key, [label, n]]) => h("button", { type: "button", role: "tab", "data-tab": key, "aria-selected": String(key === shown), onclick: () => { st.dock = key; st.task = st.at = null; renderStage(); remember(); const again = els.stage.querySelector(`[data-tab="${key}"]`); if (again) again.focus(); } }, key === "needs" && n ? dot("amber") : null, label, n ? h("span", { class: "n" }, String(n)) : null));
    const more = [kv(t("type"), known("ty-" + p.type, p.type)), kv(t("start_"), p.start && day(p.start)), kv(t("repository"), p.repository && p.repository.split(/[\\/]/).pop()), kv(t("stack"), (p.stack || []).join(", "))];
    const unit = h("div", { class: "unit card brk" }, h("div", { class: "pcard-hd" }, h("h2", { class: "proj-title" }, p.name), chip({ active: "on", completed: "ok" }[p.status], t("ps-" + (p.status || "active")))), p.purpose ? h("p", { class: "text-2 purpose" }, p.purpose) : null,
      gauge(prog.done, prog.tasks), h("div", { class: "facts" }, kv(t("tasksDone"), t("sum", { a: prog.done, b: prog.tasks })), kv(t("target"), p.target && day(p.target)), kv(t("checkedAs"), checked)),
      folded("project", t("details"), h("div", { class: "facts" }, more), p.description ? h("p", { class: "text-2" }, p.description) : null, (p.objectives || []).length ? h("ul", { class: "bul" }, p.objectives.map((o) => h("li", null, o))) : null, h("div", { class: "acciones" }, btn(t("editProject"), () => projectForm(p)))),
      hasPart("timer") && (p.status || "active") === "active" ? h("div", { class: "acciones" }, btn(t("workNow"), () => HOST.go("timer", { project: st.pid, label: p.name }))) : null);
    view.append(h("div", { class: "home" + (els.near ? " near" : "") }, building.show(p, live), h("div", { class: "side" }, h("div", { class: "hero" }, h("div", null, unit)),
      h("div", { class: "dock" }, wrong.length ? h("div", { class: "msg err", role: "alert" }, h("b", null, t("filesWrong")), h("ul", null, wrong.slice(0, 6).map((x) => h("li", null, x)))) : null,
        h("div", { class: "dtabs", role: "tablist", "aria-label": t("overview") }, tabsOf), h("div", { class: "dbody scroll", role: "tabpanel" }, PARTS[shown][2]())))));
  }
  /* The part of the dock where a task is listed; one that is nowhere there is in the list of tasks */
  function homeOf(x) {
    const late = x.due && x.due < localDate();
    if (["in_review", "verification"].includes(x.status) || (late && !CLOSED.includes(x.status))) return "needs";
    if (["in_progress", "blocked"].includes(x.status)) return "doing";
    if (x.ready) return "can";
    return x.milestone && byId("milestones", x.milestone) ? "m-" + x.milestone : null;
  }
  // ---------------------------------------------------------------- towers
  /* The building of a project is a central tower of Nexo City, drawn by the city's own code (towers.js), with a group of
     floors for each delivery. What belongs to no delivery is in the podium, or is the whole tower if there is none. */
  const STEP = { done: "done", in_progress: "doing", blocked: "doing", in_review: "doing", verification: "doing" };
  const drawn = new Map(), STILL = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function specOf(p, deliveries, loose) {
    const states = (tasks) => ({ tasks: tasks.map((x) => STEP[x] || "todo").sort() });
    return { shape: [...p.id].reduce((n, c) => n + c.charCodeAt(0), 0), name: p.name, sections: (deliveries.length ? deliveries : [loose]).map(states), base: deliveries.length ? states(loose).tasks : [] };
  }
  /* A building that stays still, in the list of projects: drawn once it has a size, and kept for the next time */
  function towerView(spec) {
    const el = h("canvas", { class: "tower-view", "aria-hidden": "true" });
    el.spec = spec;
    return el;
  }
  const sizeOf = (el) => { const box = el.getBoundingClientRect(), k = Math.min(window.devicePixelRatio || 1, 2); return [Math.round(box.width * k), Math.round(box.height * k)]; };
  function drawTowers() {
    for (const el of els.stage ? els.stage.querySelectorAll(".tower-view") : []) {
      const [w, hi] = sizeOf(el), key = JSON.stringify([el.spec, w, hi]);
      if (w < 8 || hi < 8 || el.shown === key) continue;
      let ready = drawn.get(key);
      if (!ready) {
        const tower = nexoTowers.openTower(el.spec);
        if (!tower) return;                                  // no WebGL: the names and the numbers say it all
        ready = document.createElement("canvas");
        tower.draw(ready, w, hi); tower.close();
        if (drawn.size > 40) drawn.delete(drawn.keys().next().value);
        drawn.set(key, ready);
      }
      el.width = w; el.height = hi;
      el.getContext("2d").drawImage(ready, 0, 0);
      el.shown = key;
    }
  }

  /* The building of the open project. It is the same element while the page refreshes, so it can move from what it showed to
     what it has to show: the camera and the lights go to their place with a spring, which can change its mind half way. */
  const building = (() => {
    const canvas = h("canvas", { "aria-hidden": "true" }), floors = h("div", { class: "floors" }), cap = h("div", { class: "build-cap" });
    const el = h("div", { class: "build night", role: "group", "aria-label": t("building") }, canvas, floors, cap);
    const view = { y: null, zoom: 0, theta: 0, shift: 0, near: 0 }, speed = {}, EDGE = 27;
    let tower = null, made = null, key = "", pid = null, rows = [], goal = [], levels = [], shades = [], wake = [], over = null, turn = 0, frame = 0, last = 0;
    /* Where everything has to be */
    function aim() {
      const n = rows.findIndex((x) => x.m && x.m.id === st.at), whole = made.top + 36;
      if (n < 0) return { y: made.top / 2 - 11, zoom: Math.log(whole), theta: .42 + turn * .5, shift: .15, near: 0 };
      const [low, high] = made.ranges[n], span = Math.max(80, (high - low) * 1.7);
      return { y: (low + high) / 2 - span * .05, zoom: Math.log(Math.min(whole, span)), theta: (n % 2 ? -.5 : .66) + turn * .35, shift: 0, near: 1 };
    }
    const shadeOf = (section) => { const chosen = st.at ? rows.findIndex((x) => x.m && x.m.id === st.at) : over; return chosen === null || chosen < 0 || section === chosen || section === null && !st.at ? 1 : st.at ? .38 : .5; };
    function step() {
      const now = performance.now(), still = STILL || !tower;   // without WebGL there is nothing to move
      frame = 0;
      if (!el.isConnected || !made) { last = 0; return; }
      const dt = last ? Math.min(.05, (now - last) / 1000) : 1 / 60, to = aim();
      let moves = false;
      last = now;
      for (const k in to) {
        if (view.y === null || still) continue;
        // a critically damped spring: it leaves slowly, arrives slowly and never goes past its place
        const w = k === "theta" && !st.at ? 5 : 5.6, x = view[k] - to[k], v = speed[k] || 0, e = Math.exp(-w * dt), c = v + w * x;
        view[k] = to[k] + (x + c * dt) * e; speed[k] = (v - w * c * dt) * e;
        if (Math.abs(view[k] - to[k]) > .0008 * (k === "y" ? 60 : 1) || Math.abs(speed[k]) > .002 * (k === "y" ? 60 : 1)) moves = true;
      }
      if (view.y === null || still || !moves) { Object.assign(view, to); for (const k in speed) speed[k] = 0; }
      const ease = 1 - Math.exp(-dt / .22);
      made.buildings.forEach((e, k) => {
        const f = shadeOf(e.section), waits = now < wake[k];
        for (const [of, target] of [[levels, waits ? levels[k] : goal[k]], [shades, f]]) { const d = target - of[k]; if (still || Math.abs(d) < .004) of[k] = target; else { of[k] += d * ease; moves = true; } }
        if (waits && !still) moves = true;
      });
      paint();
      if (moves) again(); else last = 0;
    }
    const again = () => { if (!frame) frame = requestAnimationFrame(step); };
    function paint() {
      const [w, hi] = sizeOf(canvas), box = el.getBoundingClientRect(), span = Math.exp(view.zoom);
      if (tower) { tower.light(levels, shades); tower.draw(canvas, w, hi, { ...view, span }); }
      const at = (y) => (tower ? tower.project(y) : .5 - (y - view.y) / span) * box.height;
      el.style.setProperty("--near", view.near.toFixed(3));
      el.style.setProperty("--edge", `${Math.round(box.width * (.5 - view.shift) + EDGE * box.height / span)}px`);
      rows.forEach((x, n) => {
        const [low, high] = x.base ? made.base : made.ranges[n], top = at(high), size = at(low) - top;
        x.el.style.transform = `translateY(${top.toFixed(1)}px)`; x.el.style.height = `${size.toFixed(1)}px`;
        x.el.classList.toggle("low", size < 78); x.el.classList.toggle("small", size < 60); x.el.classList.toggle("tiny", size < 20);
      });
    }
    /* The groups of floors with what each one says */
    function show(p, live) {
      const tasks = live.filter((x) => x.status !== "cancelled"), of = (m) => tasks.filter((x) => (m ? x.milestone === m.id : !byId("milestones", x.milestone)));
      const order = list("milestones").slice().sort((a, b) => { const by = (m) => (m.status === "closed" ? "0" : "1") + (m.target || "9999"); return by(a) < by(b) ? -1 : by(a) > by(b) ? 1 : 0; });
      const states = (m) => of(m).map((x) => (m && m.status === "closed" ? "done" : x.status)), spec = specOf(p, order.map(states), states(null));
      const shape1 = JSON.stringify([spec.name, spec.shape, spec.sections.map((x) => x.tasks.length), spec.base.length]), fresh = pid !== p.id;
      if (fresh || shape1 !== key) {
        if (tower) tower.close();
        tower = nexoTowers.openTower(spec);
        made = nexoTowers.towerBuildings(spec);
        goal = made.buildings.map((e) => e.level);
        // the lights of a project that has just been opened go on from the ground up
        levels = fresh && !STILL ? goal.map((x, k) => (made.buildings[k].section === null ? x : 0)) : goal.slice();
        wake = goal.map((_, k) => (fresh ? performance.now() + 250 + made.buildings[k].top * 5 : 0));
        shades = goal.map(() => 1);
        if (fresh) { view.y = null; turn = 0; over = null; for (const k in speed) speed[k] = 0; }
        key = shape1; pid = p.id;
      } else goal = nexoTowers.towerBuildings(spec).buildings.map((e) => e.level);
      const row = (m, own, base) => {
        const done = own.filter((x) => x.status === "done").length, closed = m && m.status === "closed", late = m && !closed && m.target && m.target < localDate(), stuck = own.some((x) => x.status === "blocked"), n = rows.length;
        const when = m && (closed ? t("closed") : m.target ? day(m.target) : t("noDate")), title = m ? m.title : order.length ? t("noDelivery") : t("tasks"), hover = (on) => () => { over = on ? n : null; again(); };
        rows.push({ m, base, title, done, total: own.length, when, el: h(m ? "button" : "div", { class: "floor", type: m ? "button" : null, "data-delivery": m ? m.id : null, "aria-pressed": m ? String(st.at === m.id) : null, title: m ? t("openDelivery", { x: title }) : null, onclick: m ? () => goTo(st.at === m.id ? null : m.id) : null, onpointerenter: m ? hover(true) : null, onpointerleave: m ? hover(false) : null, onfocus: m ? hover(true) : null, onblur: m ? hover(false) : null },
          h("span", { class: "floor-in" }, h("b", null, title), h("span", { class: "floor-n" }, late ? dot("bad") : closed ? dot("ok") : null, ticks(done, own.length), `${done}/${own.length}`, stuck ? h("span", { class: "late" }, dot("bad"), t("st-blocked")) : null), when ? h("small", null, when) : null)) });
      };
      rows = []; over = null;
      order.forEach((m) => row(m, of(m)));
      if (!order.length) row(null, of(null)); else if (of(null).length) row(null, of(null), true);
      floors.replaceChildren(...[...rows.filter((x) => !x.base).reverse(), ...rows.filter((x) => x.base)].map((x) => x.el));   // from the top down, as they are read
      const open = rows.find((x) => x.m && x.m.id === st.at);
      if (open) cap.replaceChildren(h("div", null, h("b", null, open.title), h("span", { class: "floor-n" }, ticks(open.done, open.total), `${open.done}/${open.total}`, h("small", null, open.when))), h("button", { class: "act", type: "button", onclick: () => goTo(null) }, t("wholeBuilding")));
      el.classList.toggle("close", Boolean(open));
      return el;
    }
    el.addEventListener("pointermove", (ev) => { if (STILL || ev.pointerType === "touch") return; const box = el.getBoundingClientRect(); turn = (ev.clientX - box.left) / box.width - .5; again(); });
    el.addEventListener("pointerleave", () => { turn = 0; again(); });
    return {
      show,
      /* After it is in the page: draw it at once as it was, and move from there */
      fit() { if (!made || !el.isConnected) return; if (view.y === null || STILL || !tower) Object.assign(view, aim()); paint(); again(); },
    };
  })();

  /* Open a delivery, or none: the building goes to its floors, the card of the project makes room and the rows slide */
  const SLIDE = { duration: 620, easing: "cubic-bezier(.22, .8, .24, 1)" };
  function goTo(id) {
    const from = st.at, places = () => new Map([...els.stage.querySelectorAll(".dock .item-link")].filter((x) => x.dataset.spot === "m-" + x.dataset.task).map((x) => [x.dataset.spot, x.closest(".item")]));
    const dock = () => els.stage.querySelector(".dock").getBoundingClientRect().top, was = new Map();
    if (els.stage.querySelector(".dock")) places().forEach((row, spot) => was.set(spot, row.getBoundingClientRect().top - dock()));
    Object.assign(st, { at: id, dock: "deliveries", task: null });
    renderStage();
    remember();
    const now = places(), row = now.get("m-" + (id || from)), body = els.stage.querySelector(".dbody");
    if (!row) return;
    row.querySelector(".item-link").focus({ preventScroll: true });
    body.scrollTop = id ? row.getBoundingClientRect().top - body.getBoundingClientRect().top + body.scrollTop - 1 : 0;
    if (STILL || !row.animate) return;
    now.forEach((x, spot) => { const by = was.has(spot) ? was.get(spot) - (x.getBoundingClientRect().top - dock()) : 0; if (by) x.animate([{ transform: `translateY(${by}px)` }, { transform: "none" }], SLIDE); });
    const detail = id && row.nextElementSibling;
    if (detail) detail.animate([{ opacity: 0, transform: "translateY(-14px)" }, { opacity: 0, transform: "translateY(-10px)", offset: .2 }, { opacity: 1, transform: "none" }], SLIDE);
  }

  /* An entry of the history in the reader's language */
  function event(ev) {
    const task = byId("tasks", ev.target), other = byId("artifacts", ev.target) || byId("milestones", ev.target) || byId("prompts", ev.target) || byId("runs", ev.target) || byId("sessions", ev.target);
    let did = known("act-" + ev.action, ev.action);
    const move = ev.action === "task.move" && /^(\w+) -> (\w+)(?:: (.*))?$/s.exec(ev.summary || ""), status = ev.action === "artifact.status" && /^-> (\w+)(?:: (.*))?$/s.exec(ev.summary || "");
    if (move) did = `${known("st-" + move[1], move[1])} → ${known("st-" + move[2], move[2])}${move[3] ? ": " + move[3] : ""}`;
    if (status) did = `${known("ast-" + status[1], status[1])}${status[2] ? ": " + status[2] : ""}`;
    if (["task.comment", "task.waive"].includes(ev.action)) did += ": " + ev.summary;
    return { what: (task || other || {}).title || (ev.target === st.pid ? st.proj.project.name : ev.summary), did, when: moment(ev.at), who: known("by-" + ev.by, ev.by) };
  }
  function viewActivity(view) {
    const rows = (st.activity || []).filter((ev) => !st.by || ev.by === st.by), max = st.limits.activity || LOTS * 2;
    const go = (id) => (byId("tasks", id) ? () => openTask(id) : byId("artifacts", id) ? () => openDoc(id) : null);
    view.append(h("div", { class: "tools" }, ["", "user", "agent"].map((who) => h("button", { class: "fchip", type: "button", "aria-pressed": String(st.by === who), onclick: () => { st.by = who; renderAll(); } }, who ? t("by-" + who) : t("everyone")))));
    view.append(h("div", { class: "scroll" }, rows.length ? h("div", { class: "list" }, rows.slice(0, max).map((ev) => { const x = event(ev), open = go(ev.target); return h(open ? "button" : "div", { class: "item", type: open ? "button" : null, onclick: open }, h("span", { class: "id when" }, x.when), h("span", { class: "nm" }, x.what, h("small", null, x.did)), h("span", { class: "end" }, x.who)); })) : empty(null, t("noActivity")),
      rows.length > max ? h("div", { class: "acciones" }, btn(t("showMore", { n: rows.length - max }), () => { st.limits.activity = max + 200; renderAll(); })) : null));
  }

  // ---------------------------------------------------------------- tasks
  function taskRows() {
    const q = fold(st.query);
    return list("tasks").filter((x) => (st.status === "archived" ? x.archived : !x.archived) && (!st.delivery || x.milestone === st.delivery) && (!st.status || st.status === "archived" || (COLUMNS.find(([n]) => n === st.status) || [0, []])[1].includes(x.status))
      && (!q || fold([x.id, x.title, x.description, x.role, x.assignee, ...(x.labels || [])].join(" ")).includes(q)));
  }
  function taskTools(view, status) {
    const some = st.query || st.delivery || (status && st.status);
    view.append(h("div", { class: "tools" }, quick("task", t("quickTask"), quickTask),
      h("div", { class: "search" }, icon("search"), h("input", { type: "search", "data-key": "find", value: st.query, placeholder: t("searchKey"), "aria-label": t("search"), oninput: (ev) => { st.query = ev.target.value; renderStage(); } })),
      list("milestones").length ? h("select", { "aria-label": t("delivery"), onchange: (ev) => { st.delivery = ev.target.value; renderStage(); } }, options([["", t("anyDelivery")], ...list("milestones").map((m) => [m.id, m.title])], st.delivery)) : null,
      status ? h("select", { "aria-label": t("status"), onchange: (ev) => { st.status = ev.target.value; renderStage(); } }, options([["", t("anyStatus")], ...COLUMNS.map(([n]) => [n, t("col-" + n)]), ["archived", t("archivedOnly")]], st.status)) : null,
      some ? mini(t("clear"), () => { Object.assign(st, { query: "", delivery: "", status: "" }); els.stage.dataset.where = ""; renderStage(); }) : null));
  }
  function dropOn(task, column) {
    const states = COLUMNS.find(([n]) => n === column)[1];
    if (states.includes(task.status)) return;
    if (column === "closed") return finishTask(task.id);
    const to = states.find((s) => canGo(task.status, s));
    if (to) return moveTask(task, to);
    // two steps apart: from pending to review it goes through "in progress"
    if (column === "review" && canGo(task.status, "in_progress") && !(task.waiting_for || []).length && !CLOSED.includes(task.status)) return apply(["in_progress", "in_review"].map((s) => ({ action: "task.move", id: task.id, to: s })), { done: `${task.id}: ${t("st-in_review")}`, undo: wayBack(task, "in_review") });
    if (CLOSED.includes(task.status)) return moveTask(task, (st.state.transitions[task.status] || [])[0]);
    return apply(["in_progress", "ready"].filter((s) => s !== task.status).map((s) => ({ action: "task.move", id: task.id, to: s })), { done: `${task.id}: ${t("st-ready")}` });
  }
  function viewBoard(view) {
    st.status = "";
    taskTools(view, false);
    const rows = taskRows();
    if (!rows.length && (st.query || st.delivery)) return void view.append(empty(null, t("noMatch")));
    view.append(h("div", { class: "board" }, COLUMNS.map(([name, states]) => {
      const mine = states.flatMap((s) => rows.filter((x) => x.status === s)), max = st.limits[name] || LOTS;
      const col = h("section", { class: "bcol" + (mine.length ? "" : " none"), "aria-label": t("col-" + name) }, h("div", { class: "bcol-hd" }, t("col-" + name), h("span", null, String(mine.length))),
        h("div", { class: "bcol-body" }, mine.slice(0, max).map((task) => {
          const waits = (task.waiting_for || []).length && !CLOSED.includes(task.status);
          const note = task.status === "blocked" ? [dot("bad"), t("st-blocked")] : task.verification === "failed" ? [dot("bad"), t("vr-failed")] : waits ? [t("waitsFor", { x: task.waiting_for.join(", ") })] : task.criteria[1] && !CLOSED.includes(task.status) ? [`${task.criteria[0]}/${task.criteria[1]}`] : null;
          const card = h("button", { class: `tcard${st.task && st.task.item.id === task.id ? " sel" : ""}${task.status === "cancelled" ? " off" : ""}`, type: "button", draggable: "true", "data-task": task.id, "data-spot": "board", "aria-expanded": String(isOpen(task.id, "board")), onclick: () => toggleTask(task.id, "board"),
            ondragstart: (ev) => { st.drag = task.id; ev.dataTransfer.setData("text/plain", task.id); ev.dataTransfer.effectAllowed = "move"; card.classList.add("dragging"); }, ondragend: () => { st.drag = null; card.classList.remove("dragging"); } },
          h("span", { class: "tt" }, task.title), !st.delivery && deliveryName(task) ? h("span", { class: "of" }, deliveryName(task)) : null, h("span", { class: "mt" }, h("span", null, task.id), ["urgent", "high"].includes(task.priority) && !CLOSED.includes(task.status) ? h("span", { class: "text-2" }, t("pr-" + task.priority)) : null, task.due && !CLOSED.includes(task.status) ? h("span", { class: "due" }, task.due < localDate() ? dot("bad") : null, day(task.due)) : null, note ? h("span", { class: "st" }, note) : null));
          return card;
        }), mine.length > max ? btn(t("showMore", { n: mine.length - max }), () => { st.limits[name] = max + 100; renderStage(); }) : null));
      col.addEventListener("dragover", (ev) => { if (st.drag) { ev.preventDefault(); col.classList.add("over"); } });
      col.addEventListener("dragleave", (ev) => { if (!col.contains(ev.relatedTarget)) col.classList.remove("over"); });
      col.addEventListener("drop", (ev) => { ev.preventDefault(); col.classList.remove("over"); const task = byId("tasks", st.drag); st.drag = null; if (task) dropOn(task, name); });
      return col;
    })));
  }
  function viewList(view) {
    taskTools(view, true);
    const [by, way] = st.sort, rank = { status: Object.keys(st.state.transitions || {}), priority: ["urgent", "high", "medium", "low", "none"] }, title = (id) => (byId("milestones", id) || {}).title || "";
    const value = (x) => (rank[by] ? rank[by].indexOf(x[by]) : by === "id" ? Number(x.id.split("-")[1]) : by === "milestone" ? title(x.milestone) || "zzz" : by === "due" ? x.due || "9999" : fold(x[by]));
    const rows1 = (id) => rows.findIndex((x) => x.id === id) + 1;  // the open one is always listed
    const rows = taskRows().sort((a, b) => { const x = value(a), y = value(b); return (x < y ? -1 : x > y ? 1 : 0) * way; }), max = Math.max(st.limits.list || LOTS * 2, st.task ? rows1(st.task.item.id) : 0);
    if (!rows.length) return void view.append(empty(null, t("noMatch")));
    const shown = new Set(rows.map((x) => x.id)), open = list("milestones").filter((m) => m.status !== "closed");
    for (const id of st.picked) if (!shown.has(id)) st.picked.delete(id);  // nothing that is not in sight is changed
    if (st.picked.size) view.append(h("div", { class: "picked", role: "status" }, h("span", null, t("chosen", { n: st.picked.size })), btn(t("groupNew"), () => deliveryForm(null, [...st.picked]), true),
      open.length ? h("select", { class: "move", "aria-label": t("addTo"), onchange: (ev) => { if (ev.target.value) addToDelivery(ev.target.value); } }, options([["", t("addTo")], ...open.map((m) => [m.id, m.title])], "")) : null, btn(t("clear"), () => { st.picked.clear(); renderStage(); })));
    const pick = (x) => h("td", { class: "pk", onclick: (ev) => ev.stopPropagation() }, x.archived ? null : h("input", { type: "checkbox", "data-key": "pick-" + x.id, "aria-label": t("choose", { id: x.id }), checked: st.picked.has(x.id), onkeydown: (ev) => ev.stopPropagation(), onchange: (ev) => { if (ev.target.checked) st.picked.add(x.id); else st.picked.delete(x.id); renderStage(); } }));
    add(view, h("div", { class: "tbl-wrap" }, h("table", { class: "tbl" },
      h("thead", null, h("tr", null, h("th", { class: "pk" }), [["id", "ID"], ["title", t("title")], ["status", t("status")], ["priority", t("priority")], ["milestone", t("delivery")], ["due", t("due")]].map(([k, label]) => h("th", { "aria-sort": by === k ? (way > 0 ? "ascending" : "descending") : "none" }, h("button", { type: "button", onclick: () => { st.sort = [k, by === k ? -way : 1]; renderStage(); } }, label + (by === k ? (way > 0 ? " ↑" : " ↓") : "")))))),
      h("tbody", null, rows.slice(0, max).map((x) => h("tr", { class: "row-click" + (st.task && st.task.item.id === x.id ? " sel" : ""), tabindex: "0", "data-task": x.id, "data-spot": "list", "aria-expanded": String(isOpen(x.id, "list")), onclick: () => toggleTask(x.id, "list"), onkeydown: (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggleTask(x.id, "list"); } } },
        pick(x), h("td", { class: "muted nw" }, x.id), h("td", null, x.title), h("td", null, h("span", { class: "st" }, dot(TASK_TONE[x.status]), t("st-" + x.status))), h("td", { class: "muted" }, t("pr-" + (x.priority || "medium"))), h("td", { class: "muted" }, title(x.milestone) || "—"), h("td", { class: "muted nw" }, x.due ? day(x.due) : "—")))))),
    rows.length > max ? h("div", { class: "acciones" }, btn(t("showMore", { n: rows.length - max }), () => { st.limits.list = max + 200; renderStage(); })) : null);
  }
  const taskLink = (id) => h("button", { class: "tlink", type: "button", "data-task": id, onclick: () => openTask(id) }, h("b", null, id), (byId("tasks", id) || {}).title);
  function viewPlan(view) {
    const pl = st.plan;
    if (!pl) return void view.append(empty(null, t("nothingHere")));
    const card = (label, ...kids) => h("section", { class: "card brk" }, h("div", { class: "h3" }, label), kids), links = (ids) => h("div", { class: "chips" }, ids.length ? ids.map(taskLink) : h("span", { class: "muted" }, "—"));
    const waits = list("tasks").filter((x) => !x.archived && (x.status === "blocked" || ((x.waiting_for || []).length && !CLOSED.includes(x.status))));
    const lanes = st.lanes && st.lanes.ok !== false ? st.lanes : null, kept = lanes ? (lanes.lead.tasks || []).map((k) => k.task) : [], path = pl.critical_path || [];
    const box = (title, who, ids) => h("div", { class: "lane" }, h("div", { class: "pcard-hd" }, h("span", null, title), h("span", { class: "muted" }, who)), links(ids));
    view.append(h("div", { class: "scroll" }, h("div", { class: "grid-2" }, card(t("ready"), links(pl.ready || [])), card(t("blocked"), waits.length ? h("div", { class: "msgs" }, waits.map((x) => h("div", null, taskLink(x.id), h("div", { class: "muted" }, x.status === "blocked" ? t("st-blocked") : t("waitsFor", { x: x.waiting_for.join(", ") }))))) : h("span", { class: "muted" }, "—"))),
      path.length > 1 ? card(t("critical"), links(path)) : null,
      lanes && (lanes.lanes.length || kept.length) ? card(t("lanes"), h("p", { class: "muted" }, t("lanesSub")), h("div", { class: "msgs" }, kept.length ? box(t("laneLead"), t("laneNoBranch"), kept) : null, (lanes.rounds || []).map((ids, n) => [lanes.rounds.length > 1 ? h("div", { class: "h3" }, `${t("round")} ${n + 1}`) : null, ids.map((id) => lanes.lanes.find((x) => x.id === id)).map((x) => box(x.title, (x.decision.worker && x.decision.worker.name) || "", x.tasks))]))) : null,
      !lanes && (pl.waves || []).length ? card(t("rounds"), h("div", { class: "msgs" }, pl.waves.map((w) => box(`${t("round")} ${w.wave}`, "", w.tasks)))) : null));
  }

  // ---------------------------------------------------------------- one task
  /* Open the task under its row: the one that was pressed or, if the task moved to another part of the view, the first */
  function unfold(view) {
    const rows = rowsOf(view, st.task.item.id), row = rows.find((x) => x.dataset.spot === st.spot) || rows[0];
    if (!row) { st.task = null; return; }  // it is not in this view any more
    st.spot = row.dataset.spot;
    const box = row.closest(".item") || row, detail = taskDetail(st.task, !row.closest(".item"));
    row.setAttribute("aria-expanded", "true");
    box.classList.add("sel");
    if (box.classList.contains("item")) box.querySelectorAll(".act").forEach((x) => x.remove());  // the open task has its own
    box.after(box.localName === "tr" ? h("tr", { class: "open-row" }, h("td", { colspan: 7 }, detail)) : detail);
  }
  /* A row has its own button to minimize; a card and a line of the table do not, so the detail brings it */
  function taskDetail(det, closes) {
    const task = Object.assign({ waiting_for: det.waiting_for }, det.item), check = det.verification || { state: "none" }, criteria = task.acceptance || [], waits = det.waiting_for || [];
    const others = (task.archived ? [] : det.transitions || []).filter((to) => !["done", "verification"].includes(to) && !(to === "in_progress" && ["backlog", "ready", "blocked", "done"].includes(task.status)));
    const main = task.archived ? btn(t("restore"), () => apply({ action: "task.archive", id: task.id, restore: true }), true) : ["backlog", "ready"].includes(task.status) ? waits.length ? null : btn(t("start"), () => moveTask(task, "in_progress"), true) : task.status === "blocked" ? btn(t("resume"), () => moveTask(task, "in_progress"), true) : task.status === "done" ? btn(t("reopen"), () => moveTask(task, "in_progress")) : task.status === "cancelled" ? null : btn(t("finish"), () => finishTask(task.id), true);
    const proofs = list("evidence").filter((e) => (e.tasks || []).includes(task.id)), comments = task.comments || [], reqs = task.requirements || [];
    const area = h("textarea", { "data-key": "comment-" + task.id, placeholder: t("commentPh"), "aria-label": t("comment") });
    return h("div", { class: "detail of-task", "data-of": task.id, role: "group", "aria-label": `${task.id} ${task.title}` },
      h("div", { class: "acciones" }, main, task.archived ? null : btn(t("editTask"), () => taskForm(det.item)), others.length ? h("select", { class: "move", "aria-label": t("moveTo"), onchange: (ev) => { const to = ev.target.value; ev.target.value = ""; if (to) moveTask(task, to); } }, options([["", t("moveTo")], ...others.map((to) => [to, t("st-" + to)])], "")) : null, task.archived || CLOSED.includes(task.status) ? null : toAgent("askTask", task), closes ? h("button", { class: "act min", type: "button", onclick: closeTask }, "−", h("span", null, t("minimize"))) : null),
      h("div", { class: "facts" }, kv(t("status"), t(task.archived ? "archived" : "st-" + task.status)), kv(t("delivery"), deliveryName(task)), kv(t("due"), task.due && day(task.due)), kv(t("priority"), t("pr-" + (task.priority || "medium"))), kv(t("kind"), known("tk-" + task.kind, task.kind)), kv(t("labels"), (task.labels || []).join(", "))),
      task.description ? prose(task.description) : null,
      h("div", null, h("div", { class: "h3" }, t("criteria"), criteria.length ? h("span", null, `${criteria.filter((c) => c.met).length}/${criteria.length}`) : null),
        criteria.length ? h("div", { class: "crit-list" }, criteria.map((c) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: Boolean(c.met), disabled: Boolean(task.archived), onchange: (ev) => {
          const op = (met) => ({ action: "task.criteria", id: task.id, criterion: c.id, met });
          apply(op(ev.target.checked), { undo: op(!ev.target.checked) });
        } }), h("span", null, c.text)))) : h("p", { class: "muted" }, t("noCriteria"))),
      waits.length ? h("div", null, h("div", { class: "h3" }, t("deps")), h("div", { class: "chips" }, waits.map(taskLink))) : null,
      reqs.length ? h("div", null, h("div", { class: "h3" }, t("requirements")), h("div", { class: "chips" }, reqs.map((id) => h("button", { class: "tlink", type: "button", onclick: () => openDoc(id) }, h("b", null, id), (byId("artifacts", id) || {}).title)))) : null,
      proofs.length || check.state !== "none" || check.earlier ? h("div", null, h("div", { class: "h3" }, t("verification"), chip(CHECK_TONE[check.state], t("vr-" + check.state))), check.reason ? h("p", { class: "text-2" }, check.reason) : null, check.earlier ? h("p", { class: "text-2" }, t("checkedBefore")) : null,
        proofs.map((e) => h("div", { class: "proof" }, dot(e.status === "passed" ? "ok" : e.status === "failed" ? "bad" : ""), h("span", null, e.summary || e.name || engine.check(e.kind), h("small", null, [e.source === "captured" ? t("captured") : e.by === "user" ? t("by-user") : t("claimed"), moment(e.at)].join(" · ")))))) : null,
      folded("comments", `${t("comments")}${comments.length ? " · " + comments.length : ""}`, h("div", { class: "msgs" }, comments.map((c) => h("div", { class: "msg" }, h("div", { class: "muted" }, `${known("by-" + c.by, c.by)} · ${moment(c.at)}`), c.text)), area, h("div", { class: "acciones" }, btn(t("comment"), () => { const text = area.value.trim(); if (!text) return area.focus(); area.value = ""; apply({ action: "task.comment", id: task.id, text }).then((res) => { if (!res) els.stage.querySelectorAll(HALF).forEach((x) => { if (x.dataset.key === "comment-" + task.id) x.value = text; }); }); })))),
      folded("history", t("history"), h("ul", { class: "bul" }, (task.history || []).slice().reverse().map((x) => h("li", null, `${moment(x.at)} · ${t("st-" + x.to)} (${known("by-" + x.by, x.by)})${x.reason ? ": " + x.reason : ""}`))), task.archived ? null : h("div", { class: "acciones" }, mini(t("archive"), () => apply({ action: "task.archive", id: task.id }, { undo: { action: "task.archive", id: task.id, restore: true } })))));
  }

  // ---------------------------------------------------------------- documents: a list and what it says
  const split = (view, find, rows, ...main) => view.append(h("div", { class: "split" }, h("div", { class: "split-list" }, find ? h("div", { class: "find" }, find) : null, h("div", { class: "in" }, rows.length ? rows : h("div", { class: "empty" }, t("nothingHere")))), h("article", { class: "split-main" }, main)));
  const entry = (on, tone, title, sub, onclick) => h("button", { class: "item" + (on ? " sel" : ""), type: "button", "aria-pressed": String(on), onclick }, tone === null ? null : dot(tone), h("span", { class: "nm" }, title, sub ? h("small", null, sub) : null));
  const heading = (title, ...over) => h("header", null, h("div", { class: "pin-tipo" }, over), h("h2", { class: "pcard-title" }, title));
  function docRows() {
    const q = fold(st.docQuery), order = { draft: 0, proposed: 0, approved: 1, rejected: 2, superseded: 3 };
    return list("artifacts").filter((a) => (!st.family || familyOf(a.kind) === st.family) && (!q || fold(`${a.id} ${a.title} ${kindName(a.kind)}`).includes(q))).sort((a, b) => (pending(b) - pending(a)) || (order[a.status] - order[b.status]));
  }
  function viewDocs(view) {
    if (!list("artifacts").length) return void view.append(empty(t("noDocs"), t("noDocsText"), btn(t("addDoc"), () => docForm(null))));
    const rows = docRows(), d = st.doc && st.doc.item, waits = list("artifacts").filter((a) => pending(a) && (!d || a.id !== d.id)), fams = ["spec", "decision", "knowledge", "risk"].filter((f) => list("artifacts").some((a) => familyOf(a.kind) === f));
    const find = [h("div", { class: "search" }, icon("search"), h("input", { type: "search", "data-key": "docs", value: st.docQuery, placeholder: t("searchKey"), "aria-label": t("search"), oninput: (ev) => { st.docQuery = ev.target.value; renderStage(); } })),
      h("div", { class: "find-2" }, h("select", { "aria-label": t("kind"), onchange: (ev) => { st.family = ev.target.value; renderStage(); } }, options([["", t("anyFamily")], ...fams.map((f) => [f, t("fam-" + f)])], st.family)), h("button", { class: "mini", type: "button", "aria-label": t("addDoc"), onclick: () => docForm(null) }, icon("plus"), t("add")))];
    const asks = d && ["spec", "decision"].includes(familyOf(d.kind)), old = d ? (d.revisions || []).slice().reverse() : [], more = !d ? [] : [d.status === "approved" && asks && ["proposed", t("withdraw")], d.status === "rejected" && ["draft", t("toDraft")]].filter(Boolean);
    split(view, find, rows.map((a) => entry(Boolean(d && d.id === a.id), DOC_TONE[pending(a) || a.status !== "draft" ? a.status : ""], a.title, [kindName(a.kind), t("ast-" + a.status), a.private && t("privateDoc")].filter(Boolean).join(" · "), () => openDocHere(a.id))),
      !d ? empty(null, t("nothingHere")) : [heading(d.title, d.id, chip(DOC_TONE[d.status], t("ast-" + d.status)), d.private ? chip("", t("privateDoc")) : null, kindName(d.kind)),
        h("div", { class: "acciones" }, asks && pending(d) ? [btn(t("approve"), () => approveDoc(d), true), btn(t("reject"), () => rejectDoc(d))] : null, d.status !== "superseded" ? btn(t("editDoc"), () => docForm(d)) : null, more.map(([to, label]) => btn(label, () => apply(docStatus(d, to)))), waits.length && !pending(d) ? btn(t("nextPending", { n: waits.length }), () => openDocHere(waits[0].id), true) : null),
        prose(d.body), h("div", { class: "rows" }, kv(t("source"), (d.meta || {}).source)), old.length ? folded("doc-old", `${t("previous")} · ${old.length}`, h("div", { class: "msgs" }, old.map((r) => h("div", { class: "msg" }, h("b", null, `${t("versions")} ${r.version} · ${day(r.at)}`), prose(r.body))))) : null]);
  }
  async function openDocHere(id) { st.doc = { item: { id } }; await ready(); renderAll(); }
  function viewRequirements(view) {
    const cov = st.proj.coverage, rank = ["uncovered", "planned", "implemented", "accepted"], tone = { uncovered: "amber", implemented: "on", accepted: "ok" };
    view.append(h("div", { class: "scroll" }, h("div", { class: "list" }, cov.requirements.slice().sort((a, b) => rank.indexOf(a.state) - rank.indexOf(b.state)).map((r) => h("div", { class: "item" }, dot(tone[r.state]), h("button", { class: "nm item-link", type: "button", onclick: () => openDoc(r.id) }, r.title, h("small", null, [t("cov-" + r.state), r.source].filter(Boolean).join(" · "))),
      h("span", { class: "end" }, r.tasks.slice(0, 4).map((id) => h("button", { class: "mini", type: "button", title: (byId("tasks", id) || {}).title, onclick: () => openTask(id) }, id)), r.state === "uncovered" ? mini(t("toTask"), () => quickTask(r.title, { requirements: [r.id] })) : null))))));
  }
  function viewNotes(view) {
    const book = st.proj.notebook, n = st.note;
    if (!book) return void view.append(empty(t("noNotebook"), null, btn(t("createNotebook"), createNotebook, true)));
    const inside = Object.entries(book.folders || {}).map(([name, many]) => `${name} (${many})`).join(", ");
    const about = n && book.notes.find((x) => x.note === n.note), ideas = n && n.note === "IDEAS.md";
    const tail = (li, text, section) => {
      if (section !== 1) return;
      const idea = ideaParts(text), task = list("tasks").find((x) => fold(x.title) === fold(idea.title));
      li.append(" ", task ? taskLink(task.id) : mini(t("toTask"), () => quickTask(idea.title, idea.description ? { description: idea.description } : {})));
    };
    split(view, null, book.notes.map((x) => entry(Boolean(n && n.note === x.note), null, x.title, x.empty ? t("emptyNote") : null, () => openNote(x.note))).concat(inside ? h("p", { class: "muted folders" }, t("inFolders", { x: inside })) : []),
      !n || n.text == null ? empty(null, t("nothingHere")) : [h("div", { class: "acciones note-bar" }, h("span", { class: "muted" }, n.path), HOST && HOST.open ? btn(t("openInObsidian"), () => HOST.open(n.path)) : null), add(h("div", { class: "note" }), h("h2", { class: "pcard-title" }, about ? about.title : n.note), ideas ? quick("idea", t("quickIdea"), saveIdea) : null, prose(n.text.replace(/^# .*\r?\n?/, ""), ideas ? tail : null))]);
  }

  // ---------------------------------------------------------------- the agent's work: read it, approve it
  function viewPrompts(view) {
    const now = st.prompt, p = now && byId("prompts", now.prompt), meta = p ? p.versions.find((v) => v.n === now.version) || {} : {};
    const notes = (label, rows) => (rows && rows.length ? h("div", { class: "msg" }, h("b", null, label), h("ul", null, rows.map((x) => h("li", null, x)))) : null);
    split(view, null, list("prompts").map((x) => entry(Boolean(p && p.id === x.id), x.approved ? "ok" : "amber", x.title, x.task, () => { st.prompt = { prompt: x.id, version: x.versions[x.versions.length - 1].n }; setView("prompts"); })),
      !p || now.text == null ? empty(null, t("nothingHere")) : [heading(p.title, p.id, chip({ approved: "ok", executed: "ok", superseded: "" }[now.state] ?? "amber", t("pst-" + now.state)), p.task),
        h("div", { class: "acciones" }, ["draft", "generated", "edited"].includes(now.state) ? btn(t("approve"), () => approvePrompt(p, now.version), true) : null, btn(t("copy"), () => copyText(now.text)), p.versions.length > 1 ? h("select", { class: "move", "aria-label": t("versions"), onchange: (ev) => { st.prompt = { prompt: p.id, version: Number(ev.target.value) }; setView("prompts"); } }, options(p.versions.map((v) => [String(v.n), `${t("versions")} ${v.n}`]), String(now.version))) : null),
        notes(t("gaps"), (meta.gaps || []).map((g) => (g.blocking ? t("blocking") + ": " : "") + engine.tell(g.text))), notes(t("assumptions"), (meta.assumptions || []).map((x) => (/^[A-Z]+-\d+: /.test(x) ? x : engine.tell(x)))), notes(t("warnings"), (meta.warnings || []).map(engine.tell)), prose(now.text)]);
  }
  function viewRuns(view) {
    const rd = st.run, run = rd && rd.item, row = run && byId("run_details", run.id), stage = rd && rd.stage, gate = rd && rd.gate;
    const go = (action, need) => () => (need ? askReason(`${t("cancelRun")} · ${run.title}`, t("reason"), t("cancelRun"), true, (note, quiet) => apply({ action, run: run.id, note }, { quiet })) : apply({ action, run: run.id }));
    const nameOf = (sid) => engine.stage(((row && row.stages.find((s) => s.id === sid)) || {}).name || sid);
    const open = run && !["completed", "cancelled"].includes(run.state), work = (run && run.assignments) || [], lacks = gate ? [...new Set([...(rd.needs_missing || []), ...(gate.missing || [])].map(engine.gate))] : [];
    split(view, null, list("run_details").map((r) => entry(Boolean(run && run.id === r.id), RUN_TONE[r.state], r.title, t("rst-" + r.state), () => { st.run = { item: { id: r.id } }; setView("runs"); })),
      !row || !run.log ? empty(null, t("nothingHere")) : [heading(run.title, run.id, chip(RUN_TONE[run.state], t("rst-" + run.state))),
        h("div", { class: "pipeline" }, row.stages.map((s) => h("div", { class: `pstage s-${s.state}` }, h("span", null, engine.stage(s.name || s.id)), h("span", { class: "st" }, dot(STAGE_TONE[s.state]), t("sst-" + s.state), s.iterations > 1 ? ` ×${s.iterations}` : null)))),
        open ? h("div", { class: "acciones" }, run.state === "waiting_approval" ? [btn(t("approve"), () => approveRun(run.id, stage && stage.id), true), btn(t("reject"), () => rejectRun(run.id, stage && stage.id))] : null, run.state === "paused" ? btn(t("resume"), go("run.resume"), true) : null, ["failed", "waiting_input"].includes(run.state) ? btn(t("retry"), go("run.retry"), true) : null, run.state === "running" ? btn(t("pause"), go("run.pause")) : null, btn(t("cancelRun"), go("run.cancel", true))) : null,
        stage ? h("div", null, h("div", { class: "h3" }, `${t("runNow")}: ${engine.stage(stage.name)}`), stage.purpose ? h("p", { class: "text-2" }, engine.stage(stage.purpose)) : null) : null,
        gate && open ? h("div", { class: "list" }, lacks.map((x) => itemRow("amber", x)), (gate.satisfied || []).map((x) => itemRow("ok", engine.gate(x))), gate.approval ? itemRow(gate.approved ? "ok" : "amber", t("needsApproval")) : null) : null,
        lacks.length && open && run.state !== "paused" ? h("div", { class: "acciones" }, btn(t("askAgent"), () => copyText(t("askRun", { p: st.proj.project.name, r: run.title, s: engine.stage(stage.name), x: lacks.join("; ") })))) : null,
        work.length ? h("div", null, h("div", { class: "h3" }, t("workers")), h("div", { class: "rows" }, work.map((a) => kv([a.worker || a.role, a.task].filter(Boolean).join(" · "), `${nameOf(a.stage)} · ${t("as-" + a.status)}`)))) : null,
        folded("run-log", t("log"), h("ul", { class: "bul" }, run.log.slice().reverse().slice(0, 40).map((x) => h("li", null, `${moment(x.at)} · ${engine.event(x.event)}${x.stage ? " (" + nameOf(x.stage) + ")" : ""}${x.note ? ": " + engine.note(x.note, nameOf) : ""}`))))]);
    requestAnimationFrame(() => { const el = els.stage && els.stage.querySelector(".pipeline"), now = el && el.querySelector(".s-active, .s-waiting_approval, .s-failed"); if (now) el.scrollLeft = now.offsetLeft - el.offsetLeft - 20; });
  }
  function viewSessions(view) {
    view.append(h("div", { class: "scroll" }, h("div", { class: "list" }, list("sessions").slice().reverse().map((x) => itemRow(x.state === "open" ? "on" : "", x.title, [x.runtime, x.summary].filter(Boolean).join(" · "), x.task ? mini(x.task, () => openTask(x.task)) : null)))));
  }

  document.addEventListener("keydown", (ev) => {
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes((ev.target && ev.target.tagName) || "");
    if (dialog.open || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    if (ev.key === "Escape") { if (typing) ev.target.blur(); else if (st.task) { ev.preventDefault(); closeTask(); } else if (st.at && st.view === "summary") { ev.preventDefault(); goTo(null); } }
    else if (ev.key === "/" && !typing && st.proj && st.view !== "projects") {
      ev.preventDefault();
      searchTasks();
    }
  });

  if (HOST) HOST.reload = load;
  load();
})();
