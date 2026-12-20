/* Nexo City · Obsidian plugin (entry point). Bundled by scripts/build_city_plugin.py into one main.js.
   Builds the snapshot from Obsidian's API, keeps the memory of places in its own data.json, listens to vault changes and
   mounts the view with the engine (src/). It never writes to the vault's notes: only its own data.json and diagnostics. */
import { PLANTILLA } from "../src/plantilla.js";
import { construir, memoriaVacia, renombrarEnMemoria, reconciliar } from "../src/ciudad.js";
import { adaptar, firma } from "../src/adaptador.js";
import { PERFIL, combinarPerfil } from "../src/perfil.js";
import { crearEscena } from "../src/render.js";
import { iniciarInteraccion } from "../src/interaccion.js";

const { Plugin, ItemView, Notice, PluginSettingTab, Setting, Platform } = require("obsidian");
const VISTA = "nexo-city";
const AJUSTES_POR_DEFECTO = { seguirNotaActiva: true, ui: {}, perfil: null };

class VistaNexo extends ItemView {
  constructor(hoja, plugin) { super(hoja); this.plugin = plugin; this.ui = null; this.escena = null; this.firma = null; this.montando = null; }
  getViewType() { return VISTA; }
  getDisplayText() { return "Nexo City"; }
  getIcon() { return "building-2"; }
  async onOpen() { this.plugin.vista = this; await this.montar(); }
  async onClose() { this.desmontar(); if (this.plugin.vista === this) this.plugin.vista = null; }

  async montar(previo = null) {
    const p = this.plugin, inicio = performance.now();
    const inst = p.instantanea();
    const rec = reconciliar(p.datos.memoria, inst);
    const C = construir(inst, p.datos.memoria, p.perfil());
    p.datos.memoria = C.memoria; p.guardarLuego();
    this.firma = C.firma;
    const cont = this.contentEl; cont.empty();
    const raiz = cont.createDiv({ cls: "nexo" }); raiz.tabIndex = 0; raiz.innerHTML = PLANTILLA;
    try { this.escena = crearEscena(raiz.querySelector("#map"), C.urb, C.edificios, C.trafico, { alturaMinima: C.alturaMinima, ambiental: C.ambiental }); }
    catch (err) { this.escena = null; raiz.querySelector("#map").insertAdjacentHTML("afterbegin", `<div class="nogl">No se pudo iniciar WebGL: ${String(err.message || err)}</div>`); }
    const app = this.app;
    const anfitrion = {
      abrir: (n, { nuevaPestaña }) => {
        // workshop components are folders: reveal them in the file explorer
        if (n.datos?.externo) { anfitrion.revelar({ tipo: "nucleo", datos: { ruta: n.datos.externo } }); return; }
        const ruta = n.tipo === "documento" ? (n.datos?.ruta || n.id) : n.datos.ruta; if (!ruta) return;
        app.workspace.openLinkText(ruta, "", nuevaPestaña ? "tab" : false);
      },
      revelar: (n) => {
        const f = app.vault.getAbstractFileByPath(n.tipo === "documento" ? (n.datos?.ruta || n.id) : n.datos.ruta || n.datos.carpeta); if (!f) return;
        const exp = app.workspace.getLeavesOfType("file-explorer")[0];
        if (exp) { app.workspace.revealLeaf(exp); exp.view.revealInFolder?.(f); }
      },
      ajustes: { leer: () => p.datos.ui, guardar: (v) => { p.datos.ui = v; p.guardarLuego(); }, donde: "Stored in the plugin settings (data.json) inside the vault." },
      actualizar: () => p.actualizar(true),
      estado: `${inst.boveda.toUpperCase()} · ${inst.archivos.length} FILES · UP TO DATE`
    };
    this.ui = iniciarInteraccion({ raiz, C, escena: this.escena, anfitrion, previo });
    if (rec) new Notice(`Nexo City: ${rec} file(s) moved outside Obsidian kept their place.`);
    const diag = { montado: true, ms: Math.round(performance.now() - inicio), generacionMs: C.tiempos.generacionMs, archivos: inst.archivos.length, documentos: C.modelo.documentos().length, edificios: C.edificios.length, vehiculos: C.trafico.length, webgl: !!this.escena, avisos: C.org.avisos, firma: C.firma };
    p.diagnostico(diag);
    // a los 6 s, el tiempo medio de dibujo de un cuadro con la GPU real (en Estadísticas también se ve)
    setTimeout(() => { if (this.ui) p.diagnostico({ ...diag, cuadroMs: this.ui.cuadroMs() }); }, 6000);
  }
  desmontar() {
    try { this.ui?.destruir(); } catch (_) {}
    try { this.escena?.destruir(); } catch (_) {}
    this.ui = null; this.escena = null; this.contentEl.empty();
  }
  /* Reconstruye la ciudad solo si cambió la estructura (firma); conserva cámara, selección y paneles */
  async refrescar(forzar = false) {
    const p = this.plugin, inst = p.instantanea(), f = firma(adaptar(inst, p.perfil()));
    if (!forzar && f === this.firma) return false;
    const previo = this.ui?.estado?.() || null;
    this.desmontar(); await this.montar(previo);
    return true;
  }
}

module.exports = class NexoPlugin extends Plugin {
  async onload() {
    this.datos = Object.assign({}, AJUSTES_POR_DEFECTO, await this.loadData());
    this.datos.memoria = this.datos.memoria || memoriaVacia();
        this.vista = null;
    this.registerView(VISTA, (hoja) => new VistaNexo(hoja, this));
    this.addRibbonIcon("building-2", "Open Nexo City", () => this.activar());
    this.addCommand({ id: "open", name: "Open the city", callback: () => this.activar() });
    this.addCommand({ id: "refresh", name: "Refresh from the vault", callback: () => this.actualizar(true) });
    this.addCommand({ id: "rebuild", name: "Rebuild from scratch (forgets remembered places)", callback: () => { this.datos.memoria = memoriaVacia(); this.guardarLuego(); this.actualizar(true); new Notice("Nexo City: rebuilt from the vault."); } });
    this.addCommand({ id: "show-note", name: "Show the current note in the city", callback: async () => { const f = this.app.workspace.getActiveFile(); await this.activar(); if (f) this.vista?.ui?.seguir(f.path); } });
    this.addSettingTab(new AjustesNexo(this.app, this));
    // obsidian://nexo-city opens the city; obsidian://nexo-city?file=<path> opens it showing that file
    this.registerObsidianProtocolHandler("nexo-city", async (p) => { await this.activar(); const f = p.file || p.archivo; if (f) setTimeout(() => this.vista?.ui?.seguir(f), 400); });

    // cambios en la bóveda: se agrupan (750 ms) y solo regeneran si cambia la estructura
    const programar = () => { clearTimeout(this.espera); this.espera = setTimeout(() => this.actualizar(false), 750); };
    this.registerEvent(this.app.vault.on("create", programar));
    this.registerEvent(this.app.vault.on("delete", programar));
    this.registerEvent(this.app.vault.on("rename", (archivo, vieja) => { renombrarEnMemoria(this.datos.memoria, vieja, archivo.path); this.guardarLuego(); programar(); }));
    this.registerEvent(this.app.metadataCache.on("resolved", programar));
    this.registerEvent(this.app.workspace.on("file-open", (f) => { if (f && this.datos.seguirNotaActiva) this.vista?.ui?.seguir(f.path); }));
  }
  onunload() { clearTimeout(this.espera); clearTimeout(this.esperaGuardar); }
  instantanea() {
    const mc = this.app.metadataCache, links = mc.resolvedLinks || {};
    const archivos = this.app.vault.getFiles().map(f => ({ ruta: f.path, tam: f.stat?.size || 0, mtime: f.stat?.mtime || 0, props: f.extension === "md" ? limpiarProps(mc.getFileCache(f)?.frontmatter) : {}, enlaces: Object.keys(links[f.path] || {}) }));
    return { boveda: this.app.vault.getName(), generada: new Date().toISOString(), archivos };
  }
  /* Default profile merged with the user's overrides (plugin settings); an invalid override is ignored and reported. */
  perfil() {
    try { return combinarPerfil(PERFIL, this.datos.perfil); }
    catch (err) { console.warn("Nexo City: ignoring the custom profile", err); return PERFIL; }
  }
  async actualizar(forzar) {
    if (!this.vista) return;
    try { const hubo = await this.vista.refrescar(forzar); if (forzar) new Notice(hubo ? "Nexo City refreshed." : "Nexo City was already up to date."); }
    catch (err) { console.error("Nexo City: refresh failed", err); new Notice("Nexo City: could not refresh (details in the console)."); this.diagnostico({ error: String(err.stack || err) }); }
  }
  async activar() {
    const ws = this.app.workspace;
    let hoja = ws.getLeavesOfType(VISTA)[0];
    if (!hoja) { hoja = ws.getLeaf("tab"); await hoja.setViewState({ type: VISTA, active: true }); }
    ws.revealLeaf(hoja);
  }
  guardarLuego() { clearTimeout(this.esperaGuardar); this.esperaGuardar = setTimeout(() => this.saveData(this.datos), 600); }
  /* Diagnóstico local (diagnostico.json, junto al plugin): permite verificar el funcionamiento sin abrir la consola */
  diagnostico(d) { try { const ruta = `${this.app.vault.configDir}/plugins/${this.manifest.id}/diagnostics.json`; this.app.vault.adapter.write(ruta, JSON.stringify({ fecha: new Date().toISOString(), plataforma: Platform?.isMacOS ? "macOS" : "otra", ...d }, null, 2)); } catch (_) {} }
};

// el frontmatter de Obsidian puede traer objetos (posición, etc.): solo se conservan valores simples y listas
function limpiarProps(fm) {
  const out = {}; if (!fm) return out;
  for (const [k, v] of Object.entries(fm)) { if (k === "position") continue; if (v === null || ["string", "number", "boolean"].includes(typeof v)) out[k] = v; else if (Array.isArray(v)) out[k] = v.map(String); }
  return out;
}

class AjustesNexo extends PluginSettingTab {
  constructor(app, plugin) { super(app, plugin); this.plugin = plugin; }
  display() {
    const { containerEl } = this; containerEl.empty();
    const p = this.plugin;
    new Setting(containerEl).setName("Follow the active note").setDesc("When a note opens, Nexo City highlights its building.")
      .addToggle(t => t.setValue(p.datos.seguirNotaActiva).onChange(v => { p.datos.seguirNotaActiva = v; p.guardarLuego(); }));
    new Setting(containerEl).setName("Rebuild from scratch").setDesc("Forgets the remembered places and lays everything out again. No note is touched.")
      .addButton(b => b.setButtonText("Rebuild").onClick(() => { p.datos.memoria = memoriaVacia(); p.guardarLuego(); p.actualizar(true); }));
    const estado = containerEl.createDiv({ cls: "setting-item-description" });
    new Setting(containerEl).setName("Custom profile (JSON)")
      .setDesc("Optional. Names, kinds and styles of islands, the workshop folder and the skills folder. Stored only in this plugin's settings. See docs/city.md, “Customizing the city”.")
      .addTextArea(t => {
        t.inputEl.rows = 10; t.inputEl.style.width = "100%"; t.inputEl.style.fontFamily = "var(--font-monospace)";
        t.setPlaceholder('{\n  "islands": { "Work": { "name": "Work", "kind": "focus", "children": "folders" } },\n  "workshop": { "folder": "System" }\n}');
        t.setValue(p.datos.perfil ? JSON.stringify(p.datos.perfil, null, 2) : "");
        t.onChange(v => {
          if (!v.trim()) { p.datos.perfil = null; estado.setText("Using the default profile."); p.guardarLuego(); return; }
          try { const j = JSON.parse(v); if (!j || typeof j !== "object" || Array.isArray(j)) throw new Error("expected a JSON object"); p.datos.perfil = j; estado.setText("Saved. Run “Nexo City: Refresh” to apply it."); p.guardarLuego(); }
          catch (err) { estado.setText("Not saved: " + err.message); }
        });
      });
    containerEl.appendChild(estado);
  }
}
