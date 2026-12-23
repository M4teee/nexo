/* Nexo navigator · Obsidian plugin entry point. Built into a single CommonJS main.js by scripts/build_obsidian_plugin.py.
   Registers the navigator view, the degree plan, study calendar and project workspace views, their commands, the "Focus in Nexo" entry of
   folder context menus and the settings tab. It only writes its own data.json: never a note (the degree plan and the
   calendar and the workspace write through nexo's CLI). */
import { NavigatorView, FocusPicker, VIEW_TYPE } from "./navigator.js";
import { PageView, DEGREE_VIEW, CALENDAR_VIEW, WORK_VIEW } from "./pages.js";
import { sanitize, remember, followRename, normalizePath, parent, parseNoteNames } from "./focus.js";
import { t, setLanguage } from "./i18n.js";

const { Plugin, Notice, PluginSettingTab, Setting, TFolder, TFile, FileSystemAdapter, moment } = require("obsidian");
const CITY_PLUGIN = "nexo-city";   // Nexo City, shipped with the template; only used when it is enabled

module.exports = class NexoNavigatorPlugin extends Plugin {
  async onload() {
    setLanguage(moment?.locale?.());
    this.settings = sanitize(await this.loadData());
    this.views = new Set();
    this.pageViews = new Set();
    this.registerView(VIEW_TYPE, (leaf) => new NavigatorView(leaf, this));
    this.registerView(DEGREE_VIEW, (leaf) => new PageView(leaf, this, DEGREE_VIEW));
    this.registerView(CALENDAR_VIEW, (leaf) => new PageView(leaf, this, CALENDAR_VIEW));
    this.registerView(WORK_VIEW, (leaf) => new PageView(leaf, this, WORK_VIEW));
    this.applyBodyClasses();
    this.addSettingTab(new NavigatorSettings(this.app, this));
    this.registerEvent(this.app.workspace.on("css-change", () => this.pageViews.forEach(v => v.syncTheme())));
    // Nexo updated while a page was open: the tab shows the new page when the user comes back to it
    const refreshPages = () => this.pageViews.forEach(v => v.refreshPage());
    this.registerEvent(this.app.workspace.on("active-leaf-change", refreshPages));
    this.registerDomEvent?.(window, "focus", refreshPages);

    // Every Nexo command reads "Nexo: …" in the command palette, whichever Nexo plugin adds it (Obsidian would prefix
    // the plugin's name, "Nexo Navigator: …"); the command id keeps the plugin's prefix, so hotkeys are unaffected.
    const cmd = (id, name, fn, when) => {
      const c = this.addCommand(when ? { id, name, checkCallback: (check) => { if (!when()) return false; if (!check) fn(); return true; } } : { id, name, callback: fn });
      if (c) c.name = "Nexo: " + name;
      return c;
    };
    cmd("open", t("cmdOpen"), () => this.openNavigator(true));
    cmd("degree", t("cmdDegree"), () => this.openPage(DEGREE_VIEW));
    this.addRibbonIcon("graduation-cap", "Nexo: " + t("cmdDegree"), () => this.openPage(DEGREE_VIEW));
    cmd("calendar", t("cmdCalendar"), () => this.openPage(CALENDAR_VIEW));
    this.addRibbonIcon("calendar-days", "Nexo: " + t("cmdCalendar"), () => this.openPage(CALENDAR_VIEW));
    cmd("work", t("cmdWork"), () => this.openPage(WORK_VIEW));
    this.addRibbonIcon("kanban-square", "Nexo: " + t("cmdWork"), () => this.openPage(WORK_VIEW));
    cmd("focus-choose", t("cmdChoose"), () => this.chooseFocus());
    cmd("focus-active-folder", t("cmdFocusActive"), () => this.setFocus(parent(this.app.workspace.getActiveFile().path)),
      () => { const f = this.app.workspace.getActiveFile?.(); return !!f && parent(f.path) !== ""; });
    cmd("focus-toggle", t("cmdToggle"), () => this.toggleFocus());
    cmd("focus-leave", t("cmdLeave"), () => this.leaveFocus(), () => !!this.focus());
    cmd("focus-widen", t("cmdWiden"), () => { const p = parent(this.focus()); p ? this.setFocus(p) : this.leaveFocus(); }, () => !!this.focus());
    cmd("reveal-active", t("cmdReveal"), async () => { const f = this.app.workspace.getActiveFile?.(); await this.openNavigator(true); this.views.forEach(v => v.reveal(f?.path, true)); });

    // folder context menus of the native explorer (and of any view that emits file-menu)
    this.registerEvent(this.app.workspace.on("file-menu", (menu, file, source) => {
      if (source === VIEW_TYPE || !(file instanceof TFolder) || file.isRoot?.()) return;
      menu.addItem(it => it.setTitle(t("menuFocusNexo")).setIcon("crosshair").setSection?.("view").onClick(() => this.setFocus(file.path)));
    }));
    this.registerEvent(this.app.workspace.on("file-open", (f) => this.views.forEach(v => v.markActive(f?.path))));
    // "Open at startup" acts only when Obsidian starts. When the plugin is enabled or reloaded in a running app, the layout
    // is already ready and Obsidian has not re-attached the existing navigator tab yet: creating one would duplicate it.
    const atStartup = this.app.workspace.layoutReady === false;
    // first run: the navigator becomes a tab of the left sidebar (afterwards Obsidian remembers where it is)
    this.app.workspace.onLayoutReady?.(async () => {
      // Vault events only after the layout is ready: while Obsidian loads, it emits "create" for every file.
      // vault changes: focus, recent focuses and open folders follow renames; anything else only re-renders
      const redraw = () => this.views.forEach(v => v.schedule());
      this.registerEvent(this.app.vault.on("create", redraw));
      this.registerEvent(this.app.vault.on("delete", redraw));
      // the degree plan and the calendar follow changes made outside them (an agent recorded a result)
      const pageChanged = (file, oldPath) => this.pageViews.forEach(v => { v.onVaultChange(file?.path); if (oldPath) v.onVaultChange(oldPath); });
      for (const ev of ["create", "modify", "delete", "rename"]) this.registerEvent(this.app.vault.on(ev, pageChanged));
      this.registerEvent(this.app.vault.on("rename", (file, oldPath) => {
        const changed = followRename(this.settings, null, oldPath, file.path);
        this.views.forEach(v => { if (followRename({ focus: null, recent: [] }, v.expanded, oldPath, file.path)) v.saveState(); });
        if (changed) this.save();
        redraw();
      }));
      if (!this.settings.installed) {
        this.settings.installed = true; this.save();
        if (!this.app.workspace.getLeavesOfType(VIEW_TYPE).length) await this.openNavigator(false);
      }
      // the navigator is the default explorer: the visible tab of its sidebar, without expanding a collapsed sidebar
      if (atStartup && this.settings.openOnStartup) await this.showOnStartup();
    });
  }
  onunload() {
    // a pending (debounced) save is written now, so disabling the plugin right after a change does not lose it
    if (this.saveTimer) { clearTimeout(this.saveTimer); this.saveTimer = null; this.saveData(this.settings); }
    document.body.classList.remove("nexo-explorer", "nexo-compact");
  }

  focus() { return this.settings.focus; }
  noteNames() { return parseNoteNames(this.settings.folderNotes); }
  /* the folder note of a folder ("" = vault root), or null */
  noteOf(folder) {
    for (const n of this.noteNames()) { const p = (folder ? folder + "/" : "") + n + ".md"; if (this.app.vault.getAbstractFileByPath(p) instanceof TFile) return p; }
    return null;
  }
  setFocus(path) {
    path = normalizePath(path);
    if (!path) return this.leaveFocus();
    if (!(this.app.vault.getAbstractFileByPath(path) instanceof TFolder)) { new Notice(t("notAFolder", { path })); return; }
    this.settings.focus = path; this.settings.recent = remember(this.settings.recent, path); this.save();
    return this.openNavigator(true).then(() => this.views.forEach(v => { v.onFocus(path); v.render(); }));
  }
  leaveFocus() { this.settings.focus = null; this.save(); this.views.forEach(v => { v.entering = true; v.render(); }); }
  toggleFocus() {
    if (this.focus()) return this.leaveFocus();
    const last = this.settings.recent.find(r => this.app.vault.getAbstractFileByPath(r) instanceof TFolder);
    last ? this.setFocus(last) : this.chooseFocus();
  }
  chooseFocus() { new FocusPicker(this.app, this).open(); }
  async openPage(type) {
    const ws = this.app.workspace;
    let leaf = ws.getLeavesOfType(type)[0];
    if (!leaf) { leaf = ws.getLeaf("tab"); await leaf.setViewState({ type, active: true }); }
    ws.revealLeaf(leaf);
  }
  async openNavigator(reveal) {
    const ws = this.app.workspace;
    let leaf = ws.getLeavesOfType(VIEW_TYPE)[0];
    if (!leaf) { leaf = ws.getLeftLeaf(false); await leaf.setViewState({ type: VIEW_TYPE, active: !!reveal }); }
    if (reveal) ws.revealLeaf(leaf);
  }
  async showOnStartup() {
    const ws = this.app.workspace;
    if (!ws.getLeavesOfType(VIEW_TYPE).length) await this.openNavigator(false);
    const leaf = ws.getLeavesOfType(VIEW_TYPE)[0];
    if (!leaf) return;
    const root = leaf.getRoot?.(), side = root === ws.leftSplit ? ws.leftSplit : root === ws.rightSplit ? ws.rightSplit : null;
    if (side?.collapsed) return;
    const editor = ws.getMostRecentLeaf?.();
    await ws.revealLeaf(leaf);
    // revealing a sidebar tab must not take the keyboard away from the note being edited
    if (editor && editor !== leaf) ws.setActiveLeaf(editor, { focus: true });
  }
  basePath() { const a = this.app.vault.adapter; return a instanceof FileSystemAdapter ? a.getBasePath() : ""; }
  /* Nexo City is an optional companion plugin; Obsidian has no public API to list enabled plugins, so this degrades to false. */
  cityAvailable() { try { return !!this.app.plugins?.enabledPlugins?.has?.(CITY_PLUGIN); } catch (_) { return false; } }
  showInCity(path) {
    const url = `obsidian://${CITY_PLUGIN}?vault=${encodeURIComponent(this.app.vault.getName())}&file=${encodeURIComponent(path)}`;
    try { require("electron").shell.openExternal(url); } catch (_) { window.open(url); }
  }
  applyBodyClasses() {
    document.body.classList.toggle("nexo-explorer", this.settings.restyleExplorer);
    document.body.classList.toggle("nexo-compact", this.settings.density === "compact");
  }
  set(key, value) { this.settings[key] = value; this.save(); this.applyBodyClasses(); this.views.forEach(v => v.render()); }
  save() { clearTimeout(this.saveTimer); this.saveTimer = setTimeout(() => { this.saveTimer = null; this.saveData(this.settings); }, 400); }
};

class NavigatorSettings extends PluginSettingTab {
  constructor(app, plugin) { super(app, plugin); this.plugin = plugin; }
  display() {
    const { containerEl } = this; containerEl.empty();
    const p = this.plugin, s = p.settings;
    new Setting(containerEl).setName(t("setFolderNotes")).setDesc(t("setFolderNotesDesc"))
      .addText(x => x.setPlaceholder("Home, README").setValue(s.folderNotes).onChange(v => p.set("folderNotes", parseNoteNames(v).join(", "))));
    new Setting(containerEl).setName(t("setDensity")).setDesc(t("setDensityDesc"))
      .addDropdown(d => d.addOption("comfortable", t("comfortable")).addOption("compact", t("compact")).setValue(s.density).onChange(v => p.set("density", v)));
    new Setting(containerEl).setName(t("setStartup")).setDesc(t("setStartupDesc"))
      .addToggle(x => x.setValue(s.openOnStartup).onChange(v => p.set("openOnStartup", v)));
    new Setting(containerEl).setName(t("setReveal")).setDesc(t("setRevealDesc"))
      .addToggle(x => x.setValue(s.revealActive).onChange(v => p.set("revealActive", v)));
    new Setting(containerEl).setName(t("setRestyle")).setDesc(t("setRestyleDesc"))
      .addToggle(x => x.setValue(s.restyleExplorer).onChange(v => p.set("restyleExplorer", v)));
    new Setting(containerEl).setName(t("setNexoPath")).setDesc(t("setNexoPathDesc"))
      .addText(x => x.setPlaceholder("~/.local/bin/nexo").setValue(s.nexoPath).onChange(v => { p.set("nexoPath", v.trim().replace(/^~(?=[\\/]|$)/, require("os").homedir())); }));
  }
}
