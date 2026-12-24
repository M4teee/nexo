/* Nexo Projects · what the engine says, in the reader's words.
   The engine answers in English, for agents. A person reads its messages, the gates and the stages of the workflows through
   this file, in the language of the page. What is not here is shown as it came, saying that it is in English. */
"use strict";
function nexoEngine(LANG, known) {
  const ES = LANG === "es";
  const PLACEHOLDER = /\{(\d)(?::(\w+))?\}/g;
  const FIELDS = { title: "El título", name: "El nombre", purpose: "Para qué es", description: "La descripción", due: "La fecha", target: "La fecha objetivo", start: "La fecha de inicio",
    acceptance: "Lo que tiene que cumplirse", criteria: "Lo que tiene que cumplirse", deliverables: "Lo que se entrega", labels: "Las etiquetas", depends_on: "La lista de tareas que espera", tasks: "La lista de tareas",
    repository: "La carpeta del código", stack: "Las tecnologías", objectives: "Los objetivos", instructions: "Las instrucciones", text: "El texto", reason: "El motivo", body: "El texto", note: "La nota" };
  const CHECKS = ES ? { test: "las pruebas", build: "la compilación", lint: "el análisis de estilo", typecheck: "el control de tipos", scope: "el control de alcance", review: "la revisión", security: "el control de seguridad", performance: "la prueba de rendimiento", manual: "una comprobación tuya", other: "otro control" }
    : { test: "the tests", build: "the build", lint: "the style check", typecheck: "the type check", scope: "the scope check", review: "the review", security: "the security check", performance: "the performance test", manual: "a check by you", other: "another check" };
  const check = (kind) => CHECKS[kind] || kind;
  const WORDS = {
    st: (x) => known("st-" + x, x).toLowerCase(), doc: (x) => known("ast-" + x, x).toLowerCase(), kind: (x) => known("kd-" + x, x).toLowerCase(), run: (x) => known("rst-" + x, x).toLowerCase(),
    check, checks: (x) => x.split(", ").map(check).join(", "), field: (x) => FIELDS[x] || x, parts: (x) => replace(x, PARTS) || x,
    left: (x) => x.split(", ").map((k) => ({ tasks: "tareas", milestones: "entregas", artifacts: "documentos", evidence: "comprobaciones", prompts: "instrucciones", sessions: "sesiones", runs: "flujos" }[k] || k)).join(", "),
  };
  const fill = (text, found) => text.replace(PLACEHOLDER, (_, n, word) => (word ? WORDS[word](found[n] || "") : found[n] || ""));
  /* The first rule that fits the whole text */
  const match = (text, rules) => { for (const [test, words] of rules) { const found = test.exec(text); if (found) return fill(words, found); } return null; };
  /* Every rule, wherever it fits */
  const replace = (text, rules) => rules.reduce((out, [test, words]) => out.replace(test, (...found) => fill(words, found)), text);

  const PARTS = [
    [/acceptance criteria not met: /, "falta cumplir: "], [/it has no acceptance criteria \(the project's rigor is \w+\); add them/, "nadie escribió qué tiene que cumplirse"],
    [/verification has not passed: /, ""], [/no evidence recorded since it was reopened \((.+?) is from before\)/, "no hay ninguna comprobación desde que se reabrió"], [/no evidence recorded/, "no hay ninguna comprobación"],
    [/only an agent's review is on record.*?or waiver/, "solo la revisó un agente"], [/evidence missing for ([^;(]+)/, "falta comprobarla ({1})"], [/checks failed: ([\w, ]+)/, "falló {1:checks}"],
    [/ \(the code changed after .+? passed: run the check again\)/, " (el código cambió después: hay que repetir el control)"], [/ \(reported passes .+? are claims: .+?\)/, " (un agente dijo que pasó, pero Nexo no lo ejecutó)"],
    [/subtasks still open: /, "le quedan subtareas abiertas: "], [/dependencies not done: /, "espera a "],
    [/(\d+) of (\d+) tasks are not done/, "quedan {1} de {2} tareas"], [/criteria not met: /, "falta cumplir "], [/deliverables missing: /, "falta entregar "], [/it has no tasks and no criteria to check/, "no tiene tareas ni nada que cumplir"],
  ];
  const MESSAGES = [
    // a project
    [/^The repository folder does not exist on this machine: (.+)$/, "Esa carpeta no existe en esta computadora: {1}."],
    [/^Another project already uses this repository: (.+)$/, "Otro proyecto ya usa esa carpeta del código: {1}."],
    [/^The target date \((.+)\) is before the start \((.+)\)\.$/, "La fecha objetivo ({1}) es anterior al inicio ({2})."],
    [/^repository: must be an absolute path to the project's checkout$/, "La carpeta del código va con su ruta completa, por ejemplo ~/proyectos/app."],
    [/^The project still has open tasks \((.+)\); .+$/, "Todavía quedan tareas abiertas ({1}). Terminalas, cancelalas o archivalas antes de completar el proyecto."],
    [/^Project (\S+) is not empty \((.+)\): archive it instead\.$/, "El proyecto ya tiene contenido ({2:left}): archivalo en vez de eliminarlo."],
    [/^The notebook has something of yours \((.+)\): archive the project instead\.$/, "El cuaderno tiene algo tuyo ({1}): archivá el proyecto en vez de eliminarlo."],
    [/^No project '(.+)' in the workspace.*$/, "Ese proyecto ya no está."],
    [/^The project has no private notebook: (.+)$/, "El proyecto quedó sin cuaderno privado."],
    [/^The vault is inside the project's repository.*$/, "La bóveda está dentro de la carpeta del código, así que las notas privadas se publicarían con ella. Mové una de las dos."],
    // a task
    [/^Task (\S+) cannot be done yet: (.+)\.$/s, "{1} todavía no se puede terminar: {2:parts}."],
    [/^Task (\S+) waits for (.+) \(not done yet\).*$/, "{1} espera a {2}. Terminá eso primero."],
    [/^Task (\S+) cannot go from (\w+) to (\w+);.*$/, "{1} no puede pasar de «{2:st}» a «{3:st}»."],
    [/^Task (\S+) is already (\w+)\.$/, "{1} ya está así: {2:st}."],
    [/^Task (\S+) is archived\.$/, "{1} está archivada: restaurala para cambiarla."],
    [/^Task (\S+) depends on unknown task (.+)\.$/, "No hay ninguna tarea {2}."],
    [/^That would create a dependency cycle: (.+)$/, "Se estarían esperando entre sí: {1}."],
    [/^the project would be inconsistent: task (\S+) depends on itself.*$/, "{1} no puede esperarse a sí misma."],
    [/^Only done, cancelled or backlog tasks can be archived; task (\S+) is (\w+)\.$/, "Solo se archiva una tarea pendiente, hecha o cancelada, y {1} está «{2:st}»."],
    [/^Open tasks depend on (\S+): ([^;]+?)\.?(?:;.*)?$/, "Hay tareas abiertas que esperan a {1}: {2}."],
    [/^(\S+) was verified without running (.+), agreed for this project too:.*$/, "{1} se dio por comprobada sin ejecutar {2}. Si la tarea lo puede afectar, pedile a tu agente que lo ejecute."],
    [/^The waiver of (\S+) ended with its reopening:.*$/, "La aceptación de {1} terminó al reabrirla: hay que comprobarla de nuevo."],
    [/^Task (\S+) is done; its acceptance criteria or references changed.*$/, "{1} ya estaba hecha y cambió lo que tenía que cumplir. Si hay que comprobarlo, reabrila."],
    // deliveries, documents, instructions
    [/^Milestone (\S+) is closed: reopen it before you change its tasks\.$/, "La entrega está cerrada: reabrila antes de cambiar sus tareas."],
    [/^Task (\S+) was in (\S+): it is in (\S+) now\.$/, "{1} estaba en otra entrega ({2}) y pasó a esta."],
    [/^Milestone (\S+) cannot close: (.+)\.$/, "La entrega no se puede cerrar: {2:parts}."],
    [/^Milestone (\S+) is used by (.+): change it instead of deleting it\.$/, "Esta entrega se usa en {2}: cambiala en vez de eliminarla."],
    [/^(\S+) changed after approval: it is proposed again \(version (\d+)\).*$/, "Lo habías aprobado y cambió: queda otra vez por aprobar (versión {2})."],
    [/^Done tasks (.+) were verified against the previous version\.$/, "Ojo: {1} se comprobaron con la versión anterior."],
    [/^Artifact (\S+) cannot go from (\w+) to (\w+)\.$/, "{1} no puede pasar de «{2:doc}» a «{3:doc}»."],
    [/^Artifact (\S+) is superseded; change its successor (\S+)\.$/, "{1} fue reemplazado: cambiá {2}."],
    [/^Version (\d+) of (\S+) is (\w+); only a draft.*$/, "La versión {1} de {2} ya no se puede aprobar."],
    // workflows
    [/^Run (\S+) is (\w+): (\w+) is only possible when.*$/, "El flujo {1} está «{2:run}» y así no se puede hacer eso."],
    [/^Stage (\S+) is not the current stage of run (\S+).*$/, "El flujo {2} ya está en otra etapa."],
    // fields, files
    [/^(\w+): is required$/, "{1:field}: falta escribirlo."], [/^(\w+): is longer than (\d+) characters$/, "{1:field}: hasta {2} letras."], [/^(\w+): has more than (\d+) entries$/, "{1:field}: hasta {2} renglones."],
    [/^(\w+): has an entry longer than (\d+) characters$/, "{1:field}: cada renglón, hasta {2} letras."], [/^(\w+): (?:must be a date YYYY-MM-DD|is not a real date)$/, "{1:field}: no es una fecha válida."],
    [/^No (\w+) '(.+)'\.$/, "{2} ya no está."], [/^Nothing with id '(.+)' in project .+$/, "{1} ya no está."],
    [/^Nexo could not read or write a file of the vault \((.*)\)\. Nothing was changed\.$/, "Nexo no pudo leer o escribir un archivo de la bóveda ({1}). No se cambió nada: fijate si tenés permiso y espacio en el disco."],
    [/^Another Nexo process holds the lock.*$/, "Otro proceso de Nexo está escribiendo en la bóveda. Probá de nuevo en unos segundos."],
    [/^(.+) is not a Nexo vault \(.*$/s, "La bóveda ya no está en {1}. Si la moviste, pedile a tu agente que le diga a Nexo dónde quedó."],
    [/^(\S.*) is missing: restore it from a backup before you change the project\.$/, "Falta el archivo {1}. Recuperalo de una copia antes de cambiar el proyecto."],
    [/^(.+) (?:is not valid UTF-8 JSON|is not a Nexo work file|: ".+" ).*$/s, "El archivo {1} está dañado. Nexo no lo va a tocar: pedile a tu agente que lo revise."],
    [/^(\w+ \S+) refers to unknown (\w+) (\S+)$/, "{1} apunta a {3}, que no está."],
    [/^(Nexo no responde\..*)$/, "{1}"],
    // what a prompt lacks
    [/^No statement of intent:.*$/, "No dice para qué es."], [/^The project has no repository folder:.*$/, "El proyecto no tiene carpeta del código: el agente tendrá que buscarla."],
    [/^The repository folder (.+) does not exist on this machine\.$/, "La carpeta del código no existe en esta computadora: {1}."], [/^Requested file (.+) does not exist in the repository\.$/, "El archivo {1} no está en la carpeta del código."],
    [/^No architecture or decisions recorded:.*$/, "No hay arquitectura ni decisiones escritas: el agente seguirá lo que encuentre."], [/^No requirements are linked.*$/, "No tiene requisitos: no dice qué hay que lograr más allá de la idea."],
    [/^Task (\S+) declares no owned paths;.*$/, "{1} no dice qué archivos puede tocar."], [/^No acceptance criteria:.*$/, "No dice qué tiene que cumplirse: nadie va a poder comprobar el resultado."],
    [/^Requirements (.+) are not approved yet;.*$/, "Da por buenos requisitos que no aprobaste: {1}."],
    [/^Redacted (?:possible secrets|text that looks like secrets).*$/, "Se tapó algo que parecía una clave."], [/^(\d+) private artifact\(s\) left out.*$/, "Quedaron afuera {1} documentos privados."],
    [/^(?:Shortened section|The prompt was cut).*$/, "Se recortó una parte porque era muy largo."],
  ];
  const MESSAGES_EN = [
    [/^(.+) is not a Nexo vault \(.*$/s, "The vault is no longer in {1}. If you moved it, ask your agent to tell Nexo where it is."],
  ];
  /* A message of the engine for the person who reads the page */
  function tell(text) {
    text = String(text || "");
    const own = match(text, ES ? MESSAGES : MESSAGES_EN);
    if (own || !ES || !text) return own || text;
    const parts = text.split("; ").map((x) => match(x, MESSAGES));  // several fields of one change
    return parts.every(Boolean) ? parts.join(" ") : `Nexo respondió (en inglés): ${text}`;
  }

  const GATES = ES ? [
    [/^(?:needs )?an artifact of kind '(.+?)' (?:linked to the run|first)$/, "Falta escribir: {1:kind}"], [/^an approved prompt linked to the run$/, "Falta que apruebes las instrucciones"],
    [/^(\S+) evidence for the current code.*$/, "El código cambió: hay que repetir {1:check}"], [/^(\S+) evidence that passed after the latest failure.*$/, "Falló {1:check}: falta que salga bien"], [/^(\S+) evidence that passed.*$/, "Falta {1:check}"],
    [/^tasks linked to the run$/, "Falta escribir sus tareas"], [/^tasks still before review: (.+)$/, "Faltan tareas por terminar de hacer: {1}"], [/^tasks not done: (.+)$/, "Faltan tareas por terminar: {1}"],
    [/^requirements: record what must be delivered first$/, "Falta escribir qué hay que entregar"], [/^requirements without a task: (.+)$/, "Requisitos sin tarea: {1}"], [/^requirements whose tasks are not all done: (.+)$/, "Requisitos con tareas sin terminar: {1}"],
    [/^(\S+) evidence: (.+)$/, "Salió bien {1:check} ({2})"], [/^approved prompt$/, "Instrucciones aprobadas"], [/^tasks (?:implemented|done|planned): (\d+)$/, "Tareas listas: {1}"], [/^every requirement is \w+$/, "Cada requisito está cubierto"], [/^([\w-]+): (.+)$/, "{1:kind}: {2}"],
  ] : [
    [/^(?:needs )?an artifact of kind '(.+?)' (?:linked to the run|first)$/, "Not written yet: {1:kind}"], [/^an approved prompt linked to the run$/, "The instructions need your approval"],
    [/^(\S+) evidence for the current code.*$/, "The code changed: {1:check} must run again"], [/^(\S+) evidence that passed after the latest failure.*$/, "Failed and not fixed yet: {1:check}"], [/^(\S+) evidence that passed.*$/, "Still missing: {1:check}"],
    [/^tasks linked to the run$/, "Its tasks are not written yet"], [/^tasks still before review: (.+)$/, "Tasks still being done: {1}"], [/^tasks not done: (.+)$/, "Tasks not finished: {1}"],
    [/^requirements: record what must be delivered first$/, "What has to be delivered is not written yet"],
    [/^(\S+) evidence: (.+)$/, "Passed: {1:check} ({2})"], [/^approved prompt$/, "Instructions approved"], [/^tasks (?:implemented|done|planned): (\d+)$/, "Tasks ready: {1}"], [/^every requirement is \w+$/, "Every requirement is covered"], [/^([\w-]+): (.+)$/, "{1:kind}: {2}"],
  ];
  /* What a stage lacks, or already has. A bare word is a kind of document that has to exist first. */
  const gate = (text) => match(/^[\w-]+$/.test(text) ? `needs an artifact of kind '${text}' first` : text, GATES) || text;

  /* The names of the stages of the built-in workflows and what each one is for */
  const STAGES = !ES ? {} : {
    "Investigate": "Investigar", "Implement": "Implementar", "Test": "Probar", "Review": "Revisar", "Close": "Cerrar", "Reproduce": "Reproducir", "Diagnose": "Diagnosticar", "Fix": "Arreglar", "Verify": "Comprobar",
    "Discovery": "Exploración", "Requirements": "Requisitos", "Architecture and design": "Arquitectura y diseño", "Implementation plan": "Plan de implementación", "Implementation": "Implementación", "Integration": "Integración",
    "Testing and validation": "Pruebas y validación", "Review and remediation": "Revisión y correcciones", "Acceptance": "Aceptación", "Documentation and closure": "Documentación y cierre", "Research": "Investigación", "Threat model": "Modelo de amenazas",
    "Architecture": "Arquitectura", "Security testing": "Pruebas de seguridad", "Independent review": "Revisión independiente", "Baseline": "Punto de partida", "Plan": "Plan", "Refactor": "Reorganizar", "Regression": "Regresión", "Question": "Pregunta",
    "Compare and recommend": "Comparar y recomendar", "Decide": "Decidir", "Migration plan": "Plan de migración", "Rehearse": "Ensayar", "Apply": "Aplicar", "Audit": "Relevar", "Write": "Escribir", "Analyse the repository": "Analizar el código",
    "Baseline checks": "Controles iniciales", "Open questions": "Preguntas abiertas", "Release notes": "Novedades de la versión", "Release approval": "Aprobar la publicación", "Outline": "Esquema", "Draft": "Borrador", "Submit": "Entregar", "Design": "Diseño",
    "Testing": "Pruebas", "Security check": "Control de seguridad", "Review against the assignment": "Revisión contra la consigna", "Documentation": "Documentación", "Delivery": "Entrega",
    "Read the relevant code and confirm the task's scope before changing anything.": "Leer el código que importa y confirmar el alcance antes de cambiar nada.",
    "Make the change inside the task's scope.": "Hacer el cambio dentro del alcance de la tarea.",
    "Run the project's tests through Nexo so the result is evidence.": "Ejecutar las pruebas del proyecto con Nexo, para que el resultado quede comprobado.",
    "Read the diff against the acceptance criteria.": "Leer los cambios y compararlos con lo que tiene que cumplirse.",
    "Accept the result and record what changed.": "Aceptar el resultado y anotar qué cambió.",
    "Reproduce the bug and record the failing check before fixing it.": "Reproducir el error y dejar registrada la prueba que falla antes de arreglarlo.",
    "Find the root cause, not only the symptom.": "Encontrar la causa, no solo el síntoma.",
    "Fix the root cause and add a regression test.": "Arreglar la causa y agregar una prueba para que no vuelva.",
    "The regression test and the full suite pass, run by Nexo.": "La prueba nueva y todas las demás pasan, ejecutadas por Nexo.",
    "An independent review of the fix.": "Una revisión independiente del arreglo.",
    "Accept the fix.": "Aceptar el arreglo.",
    "Understand the problem, the users and the existing system.": "Entender el problema, a quién le pasa y lo que ya existe.",
    "Scoped requirements and acceptance criteria the user approves.": "Requisitos acotados y qué tiene que cumplirse, con tu aprobación.",
    "Decide the design and record decisions before implementation.": "Decidir el diseño y anotar las decisiones antes de implementar.",
    "Break the work into small tasks with dependencies, owned paths and completion criteria; approve the prompt.": "Dividir el trabajo en tareas chicas, con su orden, sus archivos y qué tiene que cumplirse; aprobar las instrucciones.",
    "Implement the tasks; independent tasks may run in parallel in separate worktrees.": "Implementar las tareas; las que no dependen entre sí pueden ir a la vez, cada una en su copia.",
    "Integrate parallel results one at a time and resolve conflicts.": "Integrar los resultados de a uno y resolver los conflictos.",
    "Tests, type checks and scope checks run by Nexo.": "Pruebas y controles ejecutados por Nexo.",
    "Independent review against the requirements; blocking findings go back to implementation.": "Revisión independiente contra los requisitos; lo grave vuelve a implementación.",
    "The user accepts the result against the acceptance criteria.": "Aceptás el resultado según lo que tenía que cumplirse.",
    "Update documentation and the project's knowledge (current state, decisions, limitations).": "Actualizar la documentación y lo que se sabe del proyecto (estado, decisiones, límites).",
    "Prior art, standards and the existing security model.": "Lo que ya existe, los estándares y la seguridad actual.",
    "Functional and security requirements with acceptance criteria.": "Requisitos de función y de seguridad, con qué tiene que cumplirse.",
    "Assets, entry points, trust boundaries and mitigations.": "Qué hay que proteger, por dónde se entra y cómo se evita.",
    "A design that implements the mitigations, recorded as decisions.": "Un diseño que aplica esas protecciones, anotado como decisiones.",
    "Implement inside the approved design.": "Implementar dentro del diseño aprobado.",
    "Tests for the threat model's cases and the project's analysers, run by Nexo.": "Pruebas de los casos de amenaza y los analizadores del proyecto, ejecutados por Nexo.",
    "A reviewer that did not write the change; blocking findings return to implementation.": "Revisa alguien que no escribió el cambio; lo grave vuelve a implementación.",
    "The user accepts the result and any residual risk.": "Aceptás el resultado y el riesgo que quede.",
    "The tests pass before anything changes.": "Las pruebas pasan antes de cambiar nada.",
    "Small steps, each keeping behaviour; record the target design.": "Pasos chicos que no cambian lo que hace; anotar el diseño buscado.",
    "Apply the steps without changing behaviour.": "Aplicar los pasos sin cambiar lo que hace.",
    "The same tests pass after the change.": "Las mismas pruebas pasan después del cambio.",
    "Check that behaviour is unchanged and the design improved.": "Revisar que haga lo mismo y que el diseño haya mejorado.",
    "What must be decided, by when, and what would change the answer.": "Qué hay que decidir, para cuándo y qué cambiaría la respuesta.",
    "Primary sources, real capabilities and limitations.": "Fuentes primarias, capacidades reales y límites.",
    "Compare the options against the question and try to refute the favourite.": "Comparar las opciones con la pregunta e intentar refutar la favorita.",
    "The user accepts, rejects or defers the recommendation.": "Aceptás, rechazás o postergás la recomendación.",
    "What changes, how it is reversed, and how success is checked.": "Qué cambia, cómo se vuelve atrás y cómo se sabe que salió bien.",
    "The migration and its rollback, both tested.": "La migración y su vuelta atrás, las dos probadas.",
    "Run the migration and the rollback on a copy.": "Ejecutar la migración y la vuelta atrás en una copia.",
    "Apply to the real data after explicit approval.": "Aplicarla a los datos reales, con tu aprobación.",
    "Check the migrated data against the plan's success criteria.": "Comparar los datos migrados con lo que decía el plan.",
    "What is missing, stale or duplicated.": "Qué falta, qué quedó viejo y qué está repetido.",
    "Update the affected documents only.": "Actualizar solo los documentos afectados.",
    "Check the text against the implemented behaviour.": "Comparar el texto con lo que el programa hace.",
    "Structure, architecture, conventions, build and test commands.": "Estructura, arquitectura, convenciones y comandos para compilar y probar.",
    "Run the existing tests through Nexo to know the starting state.": "Ejecutar las pruebas que ya hay para saber de dónde se parte.",
    "What remains unclear, for the user.": "Lo que sigue sin estar claro, para preguntarte.",
    "The full verification passes on the release candidate.": "Todos los controles pasan en la versión que se va a publicar.",
    "What changed, for users.": "Qué cambió, para quien lo usa.",
    "The user decides to publish; Nexo never publishes.": "Vos decidís publicar; Nexo nunca publica.",
    "The question, the argument and the structure.": "La pregunta, el argumento y la estructura.",
    "Sources read and noted, with references.": "Fuentes leídas y anotadas, con sus referencias.",
    "A complete draft following the outline.": "Un borrador completo que sigue el esquema.",
    "Argument, sources and requirements of the assignment.": "Argumento, fuentes y lo que pide la consigna.",
    "The user submits; Nexo records that it happened.": "Entregás vos; Nexo anota que pasó.",
    "Read the theory and practice the assignment relies on once, record what applies as notes, and decide the design with it.": "Leer una vez la teoría y la práctica que usa la consigna, anotar lo que sirve y decidir el diseño.",
    "Small tasks with owned paths, criteria and estimates that together cover every requirement; the user sees the lanes.": "Tareas chicas, con sus archivos y qué tiene que cumplirse, que cubran todos los requisitos; ves cómo se reparten.",
    "Each lane writes its feature and its tests; the lead integrates them one at a time.": "Cada rama escribe su parte y sus pruebas; se integran de a una.",
    "The full suite on the integrated result, run by Nexo.": "Todas las pruebas sobre el resultado integrado, ejecutadas por Nexo.",
    "Input handling, access, secrets and personal data on the integrated result; findings go back to implementation.": "Datos de entrada, accesos, claves y datos personales del resultado; lo que aparezca vuelve a implementación.",
    "Each requirement is checked in the result the way the course will grade it.": "Cada requisito se revisa como lo va a corregir la materia.",
    "The report, README or manual the assignment asks for, and the project's current state.": "El informe, README o manual que pide la consigna, y el estado del proyecto.",
    "The student goes through the whole result, can explain it, and submits it. Nexo submits nothing.": "Recorrés todo el resultado, lo podés explicar y lo entregás vos. Nexo no entrega nada.",
  };
  const stage = (text) => STAGES[text] || text;

  const EVENTS = !ES ? {} : { stage_started: "Empezó la etapa", run_completed: "Flujo completado", approval_requested: "Pidió tu aprobación", approved: "Etapa aprobada", approval_rejected: "Etapa rechazada", input_requested: "Pidió algo de vos", stage_skipped: "Etapa omitida",
    paused: "En pausa", resumed: "Retomado", cancelled: "Cancelado", retried: "Se intentó de nuevo", rerun: "Se repite la etapa", stage_passed: "Etapa hecha", stage_failed: "Falló la etapa", loop_limit: "Volvió demasiadas veces", returned: "Volvió a una etapa anterior" };
  const event = (name) => EVENTS[name] || name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
  /* What Nexo writes by itself beside an event; what a person or an agent wrote stays as it is */
  const note = (text, name) => {
    const back = /^from (\S+) \(iteration (\d+) of (\d+)\)$/.exec(text), limit = /^returned to (\S+) (\d+) times$/.exec(text);
    if (back) return ES ? `desde ${name(back[1])}, vuelta ${back[2]} de ${back[3]}` : `from ${name(back[1])}, ${back[2]} of ${back[3]}`;
    return limit && ES ? `a ${name(limit[1])}, ${limit[2]} veces` : text;
  };
  return { tell, gate, stage, event, note, check };
}
