/* Nexo City · Obsidian plugin (entry point). Bundled by scripts/build_city_plugin.py into one main.js.
   Builds the snapshot from Obsidian's API, keeps the memory of places in its own data.json, listens to vault changes and
   mounts the view with the engine (src/). It never writes to the vault's notes: only its own data.json and diagnostics.
   Keys that leave the code keep their Spanish names: the snapshot (see src/adapter.js), data.json (memoria, perfil,
   seguirNotaActiva and the settings in ui) and diagnostics.json. */
import { template } from "../src/template.js";
import { buildCity, emptyMemory, renameInMemory, reconcile } from "../src/city.js";
import { adapt, signature } from "../src/adapter.js";
import { PROFILE, mergeProfile } from "../src/profile.js";
import { createScene } from "../src/render.js";
import { startInteraction } from "../src/interaction.js";
import { t, setLanguage, detectLanguage } from "../src/i18n.js";

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const { Plugin, ItemView, Notice, PluginSettingTab, Setting, Platform, moment } = require("obsidian");
const VIEW_TYPE = "nexo-city";
const DEFAULT_DATA = { seguirNotaActiva: true, ui: {}, perfil: null };

class NexoView extends ItemView {
  constructor(leaf, plugin) { super(leaf); this.plugin = plugin; this.ui = null; this.scene = null; this.signature = null; this.mounting = null; }
  getViewType() { return VIEW_TYPE; }
  getDisplayText() { return "Nexo City"; }
  getIcon() { return "building-2"; }
  async onOpen() {
    this.plugin.view = this;
    try { this.parts = (await this.navigator()?.parts?.("city")) || []; } catch (_) { this.parts = []; }
    await this.mountCity();
  }
  /* Nexo Navigator knows which parts of Nexo this vault has; without it the rail only has City's own tools */
  navigator() { return this.app.plugins?.plugins?.["nexo-navigator"]; }
  async onClose() { this.unmountCity(); if (this.plugin.view === this) this.plugin.view = null; }

  async mountCity(previous = null) {
    const p = this.plugin, started = performance.now();
    const snap = p.snapshot();
    const recovered = reconcile(p.data.memoria, snap);
    const C = buildCity(snap, p.data.memoria, p.profile());
    p.data.memoria = C.memory; p.saveSoon();
    this.signature = C.signature;
    const cont = this.contentEl; cont.empty();
    const root = cont.createDiv({ cls: "nexo" }); root.tabIndex = 0; root.innerHTML = template(this.parts);
    try { this.scene = createScene(root.querySelector("#map"), C.plan, C.buildings, C.traffic, { minHeight: C.minHeight, ambient: C.ambient }); }
    catch (err) { this.scene = null; root.querySelector("#map").insertAdjacentHTML("afterbegin", `<div class="nogl">${esc(t("webglError", { error: String(err.message || err) }))}</div>`); }
    const app = this.app;
    const hostApi = {
      openNode: (n, { newTab }) => {
        // workshop components are folders: reveal them in the file explorer
        if (n.data?.external) { hostApi.reveal({ type: "nucleo", data: { path: n.data.external } }); return; }
        const path = n.type === "documento" ? (n.data?.path || n.id) : n.data.path; if (!path) return;
        app.workspace.openLinkText(path, "", newTab ? "tab" : false);
      },
      reveal: (n) => {
        const f = app.vault.getAbstractFileByPath(n.type === "documento" ? (n.data?.path || n.id) : n.data.path || n.data.folder); if (!f) return;
        const exp = app.workspace.getLeavesOfType("file-explorer")[0];
        if (exp) { app.workspace.revealLeaf(exp); exp.view.revealInFolder?.(f); }
      },
      settings: { read: () => p.data.ui, save: (v) => { p.data.ui = v; p.saveSoon(); }, savedIn: t("settingsSavedPlugin") },
      goTo: (part) => this.navigator()?.openApp?.(part, this.leaf),
      update: () => p.update(true),
      state: t("syncStatusUpToDate", { vault: snap.boveda.toUpperCase(), n: snap.archivos.length })
    };
    this.ui = startInteraction({ root, C, scene: this.scene, hostApi, previous });
    if (recovered) new Notice(t("noticeReconciled", { n: recovered }));
    const diag = { montado: true, ms: Math.round(performance.now() - started), generacionMs: C.timings.generationMs, archivos: snap.archivos.length, documentos: C.model.documents().length, edificios: C.buildings.length, vehiculos: C.traffic.length, webgl: !!this.scene, avisos: C.org.warnings, firma: C.signature };
    p.writeDiagnostics(diag);
    // after 6 s, the average time to draw a frame with the real GPU (also shown in Statistics)
    setTimeout(() => { if (this.ui) p.writeDiagnostics({ ...diag, cuadroMs: this.ui.frameMs() }); }, 6000);
  }
  unmountCity() {
    try { this.ui?.destroy(); } catch (_) {}
    try { this.scene?.destroy(); } catch (_) {}
    this.ui = null; this.scene = null; this.contentEl.empty();
  }
  /* Rebuilds the city only if the structure (signature) changed; keeps camera, selection and panels */
  async refreshIfChanged(force = false) {
    const p = this.plugin, snap = p.snapshot(), f = signature(adapt(snap, p.profile()));
    if (!force && f === this.signature) return false;
    const previous = this.ui?.state?.() || null;
    this.unmountCity(); await this.mountCity(previous);
    return true;
  }
}

module.exports = class NexoPlugin extends Plugin {
  async onload() {
    setLanguage(detectLanguage(moment?.locale?.()));
    this.data = Object.assign({}, DEFAULT_DATA, await this.loadData());
    this.data.memoria = this.data.memoria || emptyMemory();
    this.view = null;
    this.registerView(VIEW_TYPE, (leaf) => new NexoView(leaf, this));
    this.addRibbonIcon("building-2", "Nexo: " + t("cmdOpen"), () => this.activateView());
    // every Nexo command reads "Nexo: …" in the palette (Obsidian would prefix "Nexo City: "); ids and hotkeys do not change
    const command = (id, name, callback) => { const c = this.addCommand({ id, name: name, callback }); if (c) c.name = "Nexo: " + name; return c; };
    command("open", t("cmdOpen"), () => this.activateView());
    command("refresh", t("cmdRefresh"), () => this.update(true));
    command("rebuild", t("cmdRebuild"), () => { this.data.memoria = emptyMemory(); this.saveSoon(); this.update(true); new Notice(t("noticeRebuilt")); });
    command("show-note", t("cmdShowNote"), async () => { const f = this.app.workspace.getActiveFile(); await this.activateView(); if (f) this.view?.ui?.follow(f.path); });
    this.addSettingTab(new NexoSettingTab(this.app, this));
    // obsidian://nexo-city opens the city; obsidian://nexo-city?file=<path> opens it showing that file
    this.registerObsidianProtocolHandler("nexo-city", async (p) => { await this.activateView(); const f = p.file || p.archivo; if (f) setTimeout(() => this.view?.ui?.follow(f), 400); });

    // vault changes: they are grouped (750 ms) and only regenerate if the structure changes
    const schedule = () => { clearTimeout(this.refreshTimer); this.refreshTimer = setTimeout(() => this.update(false), 750); };
    this.registerEvent(this.app.vault.on("create", schedule));
    this.registerEvent(this.app.vault.on("delete", schedule));
    this.registerEvent(this.app.vault.on("rename", (file, oldPath) => { renameInMemory(this.data.memoria, oldPath, file.path); this.saveSoon(); schedule(); }));
    this.registerEvent(this.app.metadataCache.on("resolved", schedule));
    this.registerEvent(this.app.workspace.on("file-open", (f) => { if (f && this.data.seguirNotaActiva) this.view?.ui?.follow(f.path); }));
  }
  onunload() { clearTimeout(this.refreshTimer); clearTimeout(this.saveTimer); }
  snapshot() {
    const mc = this.app.metadataCache, links = mc.resolvedLinks || {};
    const files = this.app.vault.getFiles().map(f => ({ ruta: f.path, tam: f.stat?.size || 0, mtime: f.stat?.mtime || 0, props: f.extension === "md" ? cleanProps(mc.getFileCache(f)?.frontmatter) : {}, enlaces: Object.keys(links[f.path] || {}) }));
    return { boveda: this.app.vault.getName(), generada: new Date().toISOString(), archivos: files };
  }
  /* Default profile merged with the user's overrides (plugin settings); an invalid override is ignored and reported. */
  profile() {
    try { return mergeProfile(PROFILE, this.data.perfil); }
    catch (err) { console.warn("Nexo City: ignoring the custom profile", err); return PROFILE; }
  }
  async update(force) {
    if (!this.view) return;
    try { const changed = await this.view.refreshIfChanged(force); if (force) new Notice(changed ? t("noticeRefreshed") : t("noticeUpToDate")); }
    catch (err) { console.error("Nexo City: refresh failed", err); new Notice(t("noticeRefreshFailed")); this.writeDiagnostics({ error: String(err.stack || err) }); }
  }
  async activateView() {
    const ws = this.app.workspace;
    let leaf = ws.getLeavesOfType(VIEW_TYPE)[0];
    if (!leaf) { leaf = ws.getLeaf("tab"); await leaf.setViewState({ type: VIEW_TYPE, active: true }); }
    ws.setActiveLeaf(leaf, { focus: true });   // chosen first, so that Obsidian does not flash its tab
    ws.revealLeaf(leaf);
  }
  saveSoon() { clearTimeout(this.saveTimer); this.saveTimer = setTimeout(() => this.saveData(this.data), 600); }
  /* Local diagnostics (diagnostics.json, next to the plugin): lets one check that it works without opening the console */
  writeDiagnostics(d) { try { const path = `${this.app.vault.configDir}/plugins/${this.manifest.id}/diagnostics.json`; this.app.vault.adapter.write(path, JSON.stringify({ fecha: new Date().toISOString(), plataforma: Platform?.isMacOS ? "macOS" : "otra", ...d }, null, 2)); } catch (_) {} }
};

// Obsidian's frontmatter can contain objects (position, etc.): only simple values and lists are kept
function cleanProps(fm) {
  const out = {}; if (!fm) return out;
  for (const [k, v] of Object.entries(fm)) { if (k === "position") continue; if (v === null || ["string", "number", "boolean"].includes(typeof v)) out[k] = v; else if (Array.isArray(v)) out[k] = v.map(String); }
  return out;
}

class NexoSettingTab extends PluginSettingTab {
  constructor(app, plugin) { super(app, plugin); this.plugin = plugin; }
  display() {
    const { containerEl } = this; containerEl.empty();
    const p = this.plugin;
    new Setting(containerEl).setName(t("setFollowActive")).setDesc(t("setFollowActiveDesc"))
      .addToggle(tg => tg.setValue(p.data.seguirNotaActiva).onChange(v => { p.data.seguirNotaActiva = v; p.saveSoon(); }));
    new Setting(containerEl).setName(t("setRebuild")).setDesc(t("setRebuildDesc"))
      .addButton(b => b.setButtonText(t("setRebuildBtn")).onClick(() => { p.data.memoria = emptyMemory(); p.saveSoon(); p.update(true); }));
    const state = containerEl.createDiv({ cls: "setting-item-description" });
    new Setting(containerEl).setName(t("setProfile"))
      .setDesc(t("setProfileDesc"))
      .addTextArea(ta => {
        ta.inputEl.rows = 10; ta.inputEl.style.width = "100%"; ta.inputEl.style.fontFamily = "var(--font-monospace)";
        ta.setPlaceholder('{\n  "islands": { "Work": { "name": "Work", "kind": "focus", "children": "folders" } },\n  "workshop": { "folder": "System" }\n}');
        ta.setValue(p.data.perfil ? JSON.stringify(p.data.perfil, null, 2) : "");
        ta.onChange(v => {
          if (!v.trim()) { p.data.perfil = null; state.setText(t("profileUsingDefault")); p.saveSoon(); return; }
          try { const j = JSON.parse(v); if (!j || typeof j !== "object" || Array.isArray(j)) throw new Error(t("profileExpectedObj")); p.data.perfil = j; state.setText(t("profileSaved")); p.saveSoon(); }
          catch (err) { state.setText(t("profileNotSaved", { error: err.message })); }
        });
      });
    containerEl.appendChild(state);
  }
}
