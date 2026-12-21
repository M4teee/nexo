/* Interface strings. English by default; Spanish when Obsidian's language is Spanish. */
const STRINGS = {
  en: {
    focusRegion: "Current focus", scopeLabel: "Scope", vaultTabLabel: "Show the whole vault", focusTabSwitch: "Switch to another focus…", focusTabReturn: "Return to the last focus, or choose one",
    depth: "{n} levels deep", change: "Change", up: "Up", quickLabel: "Recent focuses", focusOn: "Focus on {path}",
    oneNote: "{n} note", nNotes: "{n} notes", oneFolder: "{n} folder", nFolders: "{n} folders", oneFile: "{n} file", nFiles: "{n} files",
    viewName: "Navigator", focusTitle: "Focus: {name}", treeLabel: "Vault navigator", vault: "VAULT", focus: "FOCUS",
    openVaultHome: "Open the home note of {vault}",
    chooseFocus: "Choose focus…", revealActive: "Reveal the active note", collapseAll: "Collapse all",
    openFolderNote: "Open the folder note", unavailable: "Unavailable", leaveFocus: "Leave focus", focusPath: "Focus path",
    backToVault: "Back to the whole vault", hiddenFolders: "Intermediate folders", widenTo: "Widen the focus to “{name}”", unavailableBadge: "UNAVAILABLE",
    missingTitle: "The focused folder is not available.", missingDetail: "It was moved or deleted outside the navigator. If it exists again, the focus comes back by itself.",
    emptyFolder: "This folder is empty.", emptyVault: "The vault is empty.", chooseOther: "Choose another focus", backButton: "Back to the vault",
    cannotOpen: "Nexo: Obsidian cannot open .{ext} files.", outsideFocus: "Nexo: “{name}” is outside the focus “{focus}”.", notAFolder: "Nexo: “{path}” is not a folder of the vault.",
    menuFocusFolder: "Focus this folder", menuOpenNoteTab: "Open its note in a new tab", menuOpenTab: "Open in new tab", menuFocusParent: "Focus its folder", menuShowInCity: "Show in Nexo City",
    menuFocusNexo: "Focus in Nexo", pickerPlaceholder: "Focus a folder…", pickerFocus: "focus", pickerCancel: "cancel", pickerWholeVault: "Whole vault", pickerLeave: "Leave focus",
    pickerRecent: "RECENT", pickerLeaveText: "Whole vault (leave focus)",
    cmdOpen: "Navigator", cmdDegree: "Degree plan", cmdCalendar: "Study calendar", cmdWork: "Projects", cmdChoose: "Choose focus…", cmdFocusActive: "Focus the folder of the active note", cmdToggle: "Toggle focus (leave, or return to the last one)",
    cmdLeave: "Leave focus", cmdWiden: "Widen the focus to the parent folder", cmdReveal: "Reveal the active note in the navigator",
    setFolderNotes: "Folder notes", setFolderNotesDesc: "Names of the note that represents a folder, in priority order and separated by commas (without “.md”). Clicking a folder's name opens it, and it is not listed separately. Empty: folders have no note.",
    setDensity: "Density", setDensityDesc: "Row height in the navigator and in the restyled native explorer.", comfortable: "Comfortable", compact: "Compact",
    setStartup: "Open at startup", setStartupDesc: "When Obsidian starts, the navigator is the visible tab of its sidebar (unless the sidebar is collapsed). The native file explorer stays one click away.",
    setReveal: "Reveal the active note", setRevealDesc: "When a note inside the scope opens, the navigator expands its folders and marks it.",
    setRestyle: "Restyle the native file explorer", setRestyleDesc: "Applies Nexo's visual language to Obsidian's file explorer: section labels, quieter states and buttons. Styles only: its contents and settings do not change.",
    setNexoPath: "Nexo command", setNexoPathDesc: "Where the nexo command is, for the degree plan, the study calendar and the projects. Empty: found by itself (the installer puts it in ~/.local/bin).",
    degreeTitle: "Degree plan", degreeNoCli: "Nexo's command line was not found.", degreeNoCliDetail: "The degree plan and the study calendar run through the nexo command. Install or repair Nexo (ask your agent), or set where it is in the settings of Nexo Navigator.",
    degreeFailed: "The degree plan could not be opened.", degreeOld: "The installed nexo is older than this plugin: update Nexo (ask your agent).", degreeRetry: "Try again", degreeTimeout: "nexo did not answer in time.",
    calendarTitle: "Study calendar", calendarFailed: "The study calendar could not be opened.",
    workTitle: "Projects", workFailed: "The project workspace could not be opened."
  },
  es: {
    focusRegion: "Foco actual", scopeLabel: "Alcance", vaultTabLabel: "Mostrar toda la bóveda", focusTabSwitch: "Cambiar a otro foco…", focusTabReturn: "Volver al último foco o elegir uno",
    depth: "{n} niveles de profundidad", change: "Cambiar", up: "Subir", quickLabel: "Focos recientes", focusOn: "Enfocar {path}",
    oneNote: "{n} nota", nNotes: "{n} notas", oneFolder: "{n} carpeta", nFolders: "{n} carpetas", oneFile: "{n} archivo", nFiles: "{n} archivos",
    viewName: "Navegador", focusTitle: "Foco: {name}", treeLabel: "Navegador de la bóveda", vault: "BÓVEDA", focus: "FOCO",
    openVaultHome: "Abrir la portada de {vault}",
    chooseFocus: "Elegir foco…", revealActive: "Revelar la nota activa", collapseAll: "Plegar todo",
    openFolderNote: "Abrir la nota de la carpeta", unavailable: "No disponible", leaveFocus: "Salir del foco", focusPath: "Ruta del foco",
    backToVault: "Volver a toda la bóveda", hiddenFolders: "Carpetas intermedias", widenTo: "Ampliar el foco a «{name}»", unavailableBadge: "NO DISPONIBLE",
    missingTitle: "La carpeta enfocada no está disponible.", missingDetail: "Se movió o se borró fuera del navegador. Si vuelve a existir, el foco se recupera solo.",
    emptyFolder: "Esta carpeta está vacía.", emptyVault: "La bóveda está vacía.", chooseOther: "Elegir otro foco", backButton: "Volver a la bóveda",
    cannotOpen: "Nexo: Obsidian no abre archivos .{ext}.", outsideFocus: "Nexo: «{name}» está fuera del foco «{focus}».", notAFolder: "Nexo: «{path}» no es una carpeta de la bóveda.",
    menuFocusFolder: "Enfocar esta carpeta", menuOpenNoteTab: "Abrir su nota en una pestaña nueva", menuOpenTab: "Abrir en una pestaña nueva", menuFocusParent: "Enfocar su carpeta", menuShowInCity: "Mostrar en la ciudad",
    menuFocusNexo: "Enfocar en Nexo", pickerPlaceholder: "Enfocar una carpeta…", pickerFocus: "enfocar", pickerCancel: "cancelar", pickerWholeVault: "Toda la bóveda", pickerLeave: "Salir del foco",
    pickerRecent: "RECIENTE", pickerLeaveText: "Toda la bóveda (salir del foco)",
    cmdOpen: "Navegador", cmdDegree: "Plan de estudios", cmdCalendar: "Calendario de estudio", cmdWork: "Proyectos", cmdChoose: "Elegir foco…", cmdFocusActive: "Enfocar la carpeta de la nota activa", cmdToggle: "Alternar el foco (salir o volver al último)",
    cmdLeave: "Salir del foco", cmdWiden: "Ampliar el foco a la carpeta superior", cmdReveal: "Revelar la nota activa en el navegador",
    setFolderNotes: "Notas de carpeta", setFolderNotesDesc: "Nombres de la nota que representa a una carpeta, por prioridad y separados por comas (sin «.md»). Un clic en el nombre de la carpeta la abre y no se lista aparte. Vacío: las carpetas no tienen nota.",
    setDensity: "Densidad", setDensityDesc: "Altura de las filas del navegador y del explorador nativo afinado.", comfortable: "Cómoda", compact: "Compacta",
    setStartup: "Abrir al iniciar", setStartupDesc: "Al iniciar Obsidian, el navegador queda como la pestaña visible de su panel lateral (salvo que el panel esté plegado). El explorador nativo sigue a un clic.",
    setReveal: "Revelar la nota activa", setRevealDesc: "Al abrir una nota dentro del alcance, el navegador despliega sus carpetas y la marca.",
    setRestyle: "Afinar el explorador nativo", setRestyleDesc: "Aplica el lenguaje visual de Nexo al explorador de archivos de Obsidian: secciones, estados y botones más sobrios. Solo estilos: no cambia su contenido ni su configuración.",
    setNexoPath: "Comando nexo", setNexoPathDesc: "Dónde está el comando nexo, para el plan de estudios, el calendario de estudio y los proyectos. Vacío: se busca solo (el instalador lo deja en ~/.local/bin).",
    degreeTitle: "Plan de estudios", degreeNoCli: "No se encontró la línea de comandos de Nexo.", degreeNoCliDetail: "El plan de estudios y el calendario funcionan con el comando nexo. Instalá o repará Nexo (pedíselo a tu agente) o indicá dónde está en los ajustes de Nexo Navigator.",
    degreeFailed: "No se pudo abrir el plan de estudios.", degreeOld: "El nexo instalado es anterior a este plugin: actualizá Nexo (pedíselo a tu agente).", degreeRetry: "Reintentar", degreeTimeout: "nexo no respondió a tiempo.",
    calendarTitle: "Calendario de estudio", calendarFailed: "No se pudo abrir el calendario de estudio.",
    workTitle: "Proyectos", workFailed: "No se pudo abrir el espacio de proyectos."
  }
};

let current = STRINGS.en;
export function setLanguage(code) { current = String(code || "").toLowerCase().startsWith("es") ? STRINGS.es : STRINGS.en; }
export function t(id, vars = {}) { return (current[id] ?? STRINGS.en[id] ?? id).replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? ""); }
export const LANGUAGES = Object.keys(STRINGS);
export function keysOf(code) { return Object.keys(STRINGS[code] || {}); }
