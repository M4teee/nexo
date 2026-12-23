/* Nexo navigator: a vault explorer for the sidebar, with focus mode.
   Public Obsidian API only (ItemView, TFolder, Menu, FuzzySuggestModal, vault events). It never creates, moves or deletes
   files: navigating does not change the vault. File actions (rename, delete…) come only from Obsidian's standard context
   menu ("file-menu" event), as in any other view.
   State: focus and recent focuses live in the plugin's data.json; open folders live in the view state (workspace.json),
   so that every click does not change a file the user may keep under version control. */
import { rows, situation, compactCrumbs, splitIndex, ancestorsToReveal, key, typeahead, within, baseName, parent, countScope, quickFocuses, crumbs } from "./focus.js";
import { t } from "./i18n.js";

const { ItemView, Menu, FuzzySuggestModal, TFolder, TFile, Keymap, setIcon, Notice, Platform } = require("obsidian");
export const VIEW_TYPE = "nexo-navigator";

/* File types Obsidian opens in a tab; anything else goes to the system's default app, like the native explorer. */
const OPENS_IN_OBSIDIAN = new Set(["md", "canvas", "base", "pdf", "png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "avif", "mp3", "wav", "m4a", "ogg", "flac", "3gp", "webm", "mp4", "mov", "ogv", "mkv"]);

function toNode(f) {
  const folder = f instanceof TFolder || Array.isArray(f?.children);
  return { path: f.path === "/" ? "" : f.path, name: folder || !f.extension ? f.name : f.basename, folder, ext: f.extension || "", f };
}
const childrenOf = (n) => (n.f?.children || []).map(toNode);

/* The Nexo mark (nine rotated squares), as drawn in Nexo City's top bar. Drawn with currentColor. */
const MARK = [[10.2, 1.2, 3.6, 12, 3], [5.7, 5.7, 3.6, 7.5, 7.5], [14.7, 5.7, 3.6, 16.5, 7.5], [1.2, 10.2, 3.6, 3, 12], [10.2, 10.2, 3.6, 12, 12], [19.2, 10.2, 3.6, 21, 12], [5.7, 14.7, 3.6, 7.5, 16.5], [14.7, 14.7, 3.6, 16.5, 16.5], [10.2, 19.2, 3.6, 12, 21]];
function drawMark(parent) {
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true"); svg.setAttribute("class", "nexo-nav-mark");
  for (const [x, y, w, cx, cy] of MARK) {
    const r = document.createElementNS(NS, "rect");
    r.setAttribute("x", x); r.setAttribute("y", y); r.setAttribute("width", w); r.setAttribute("height", w);
    r.setAttribute("transform", `rotate(45 ${cx} ${cy})`); svg.appendChild(r);
  }
  parent.appendChild(svg);
}

export class NavigatorView extends ItemView {
  constructor(leaf, plugin) {
    super(leaf); this.plugin = plugin;
    // `expanded`, not `open`: a field with that name would hide View.open(), and the view would stay blank
    this.expanded = new Set(); this.list = []; this.cursor = 0; this.active = null;
    this.typed = ""; this.typedUntil = 0; this.frame = 0; this.entering = false;
  }
  getViewType() { return VIEW_TYPE; }
  getDisplayText() { const f = this.plugin.focus(); return f ? t("focusTitle", { name: baseName(f) }) : t("viewName"); }
  getIcon() { return "compass"; }

  /* view state, saved by Obsidian in workspace.json */
  getState() { return { ...super.getState?.(), open: [...this.expanded].slice(0, 500) }; }
  async setState(state, result) {
    if (Array.isArray(state?.open)) this.expanded = new Set(state.open.filter(x => typeof x === "string"));
    await super.setState?.(state, result); this.render();
  }
  saveState() { this.app.workspace.requestSaveLayout?.(); }

  async onOpen() {
    this.plugin.views.add(this);
    const root = this.contentEl; root.empty(); root.addClass("nexo-nav");
    this.header = root.createDiv({ cls: "nexo-nav-header" });
    this.card = root.createDiv({ cls: "nexo-nav-focus", attr: { role: "region", "aria-label": t("focusRegion") } });
    this.quick = root.createDiv({ cls: "nexo-nav-quick" });
    this.tree = root.createDiv({ cls: "nexo-nav-tree", attr: { role: "tree", "aria-label": t("treeLabel"), tabindex: "-1" } });
    this.footer = root.createDiv({ cls: "nexo-nav-footer", attr: { "aria-live": "polite" } });
    this.tree.addEventListener("keydown", (e) => this.onKey(e));
    this.tree.addEventListener("click", (e) => this.onClick(e));
    this.tree.addEventListener("auxclick", (e) => { if (e.button === 1) this.onClick(e, "tab"); });
    this.tree.addEventListener("contextmenu", (e) => this.showMenu(e));
    this.tree.addEventListener("dragstart", (e) => this.onDrag(e));
    this.tree.addEventListener("mouseover", (e) => { const n = e.target.closest?.(".nexo-nav-name"); if (n) n.title = n.scrollWidth > n.clientWidth ? n.textContent : ""; });
    this.active = this.app.workspace.getActiveFile?.()?.path || null;
    this.buildHeader();
    this.app.workspace.onLayoutReady ? this.app.workspace.onLayoutReady(() => this.render()) : this.render();
  }
  async onClose() { this.plugin.views.delete(this); cancelAnimationFrame(this.frame); }

  /* coalesce vault changes into one render per frame */
  schedule() { cancelAnimationFrame(this.frame); this.frame = requestAnimationFrame(() => this.render()); }

  /* Header: Nexo City's top bar in miniature. Brand, scope tabs (VAULT · FOCUS) and a boxed group of tools. */
  buildHeader() {
    const h = this.header; h.empty();
    const brand = h.createEl("button", { cls: "nexo-nav-brand", attr: { "aria-label": t("openVaultHome", { vault: this.app.vault.getName() }), "data-tooltip-position": "bottom" } });
    drawMark(brand); brand.createSpan({ cls: "nexo-nav-wordmark", text: "Nexo" });
    brand.addEventListener("click", () => this.openNoteOf(""));
    const tabs = h.createDiv({ cls: "nexo-nav-tabs", attr: { role: "group", "aria-label": t("scopeLabel") } });
    this.vaultTab = tabs.createEl("button", { cls: "nexo-nav-tab", text: t("vault"), attr: { "aria-label": t("vaultTabLabel"), "data-tooltip-position": "bottom" } });
    this.vaultTab.addEventListener("click", () => { if (this.plugin.focus()) this.plugin.leaveFocus(); });
    this.focusTab = tabs.createEl("button", { cls: "nexo-nav-tab", text: t("focus"), attr: { "data-tooltip-position": "bottom" } });
    this.focusTab.addEventListener("click", () => this.plugin.focus() ? this.plugin.chooseFocus() : this.plugin.toggleFocus());
    const tools = h.createDiv({ cls: "nexo-nav-tools" });
    const tool = (icon, label, fn) => {
      const b = tools.createEl("button", { cls: "nexo-nav-tool", attr: { "aria-label": label, "data-tooltip-position": "bottom" } });
      setIcon(b, icon); b.addEventListener("click", fn); return b;
    };
    this.focusButton = tool("crosshair", t("chooseFocus"), () => this.plugin.chooseFocus());
    tool("locate", t("revealActive"), () => this.reveal(this.app.workspace.getActiveFile?.()?.path, true));
    tool("chevrons-down-up", t("collapseAll"), () => this.collapseAll());
  }
  /* collapse the folders of the current scope only: folders open outside a focus stay as they were */
  collapseAll() {
    const scope = this.plugin.focus() || "";
    for (const o of [...this.expanded]) if (within(o, scope)) this.expanded.delete(o);
    this.saveState(); this.render();
  }

  /* ---------- rendering ---------- */
  render() {
    if (!this.tree) return;
    const p = this.plugin, s = p.settings, vault = this.app.vault;
    const isFolder = (path) => vault.getAbstractFileByPath(path) instanceof TFolder;
    const sit = situation(p.focus(), isFolder);
    this.contentEl.toggleClass("is-compact", s.density === "compact");
    this.contentEl.toggleClass("is-focused", sit.state !== "inactive");
    this.leaf.updateHeader?.();
    const focused = sit.state !== "inactive";
    this.vaultTab.setAttr("aria-pressed", String(!focused)); this.focusTab.setAttr("aria-pressed", String(focused));
    this.focusTab.setAttr("aria-label", focused ? t("focusTabSwitch") : t("focusTabReturn"));
    this.focusButton.toggleClass("is-active", focused);
    this.renderCard(sit);
    this.renderQuick(isFolder);
    const previous = this.list[this.cursor]?.path, scroll = this.tree.scrollTop;
    this.tree.empty();
    if (sit.state === "missing") { this.empty(t("missingTitle"), t("missingDetail"), true); this.list = []; this.renderFooter(sit, null); return; }
    const scope = toNode(sit.scope === "" ? vault.getRoot() : vault.getAbstractFileByPath(sit.scope));
    this.list = rows(scope, { open: this.expanded, childrenOf, noteNames: p.noteNames() });
    this.renderFooter(sit, countScope(scope, childrenOf));
    if (!this.list.length) { this.empty(sit.state === "active" ? t("emptyFolder") : t("emptyVault"), "", false); return; }
    const i = this.list.findIndex(r => r.path === previous); this.cursor = i >= 0 ? i : Math.min(this.cursor, this.list.length - 1);
    const fragment = document.createDocumentFragment();
    this.list.forEach((r, k) => fragment.appendChild(this.row(r, k)));
    this.tree.appendChild(fragment);
    if (this.entering) { this.tree.addClass("is-entering"); setTimeout(() => this.tree?.removeClass("is-entering"), 220); this.entering = false; this.tree.scrollTop = 0; }
    else this.tree.scrollTop = scroll;
  }

  row(r, k) {
    const el = document.createElement("div");
    el.className = "nexo-nav-row" + (r.folder ? " is-folder" : " is-file") + (r.section ? " is-section" : "") + (r.open ? " is-open" : "") + (r.empty ? " is-empty" : "");
    el.dataset.index = String(k); el.dataset.path = r.path;
    el.setAttribute("role", "treeitem"); el.setAttribute("aria-level", String(r.level + 1));
    el.tabIndex = k === this.cursor ? 0 : -1;
    el.style.setProperty("--level", String(r.level));
    if (r.folder && !r.empty) el.setAttribute("aria-expanded", String(r.open));
    const active = this.active && (r.path === this.active || r.note === this.active);
    if (active) { el.classList.add("is-active"); el.setAttribute("aria-current", "page"); }
    el.setAttribute("aria-selected", String(!!active));
    if (!r.folder) el.draggable = true;
    const chevron = el.appendChild(document.createElement("span")); chevron.className = "nexo-nav-chevron";
    if (r.folder && !r.empty) setIcon(chevron, "chevron-right");
    const span = (cls, text) => { const s = el.appendChild(document.createElement("span")); s.className = cls; s.textContent = text; return s; };
    if (r.section) {
      const { index, text } = splitIndex(r.name);
      if (index) span("nexo-nav-index", index);
      span("nexo-nav-name", text);
      span("nexo-nav-rule", "");
    } else {
      span("nexo-nav-name", r.name);
      if (!r.folder && r.ext && r.ext !== "md") span("nexo-nav-ext", r.ext);
    }
    return el;
  }

  /* Focus card: Nexo City's unit card. Status chip, name, path and the two actions that matter (change, widen). */
  renderCard(sit) {
    const c = this.card; c.empty();
    c.toggleClass("is-visible", sit.state !== "inactive"); c.toggleClass("is-missing", sit.state === "missing");
    if (sit.state === "inactive") return;
    const focus = this.plugin.focus(), missing = sit.state === "missing";
    const head = c.createDiv({ cls: "nexo-nav-focus-head" });
    const chip = head.createSpan({ cls: "nexo-nav-chip" });
    chip.createSpan({ cls: "nexo-nav-dot " + (missing ? "is-bad" : "is-ok") });
    chip.createSpan({ text: missing ? t("unavailableBadge") : t("focus") });
    const depth = head.createSpan({ cls: "nexo-nav-depth", attr: { "aria-hidden": "true", title: t("depth", { n: String(crumbs(focus).length) }) } });
    for (let i = 0; i < Math.min(crumbs(focus).length, 6); i++) depth.createEl("i");
    const close = head.createEl("button", { cls: "nexo-nav-close", attr: { "aria-label": t("leaveFocus"), "data-tooltip-position": "bottom" } });
    setIcon(close, "x"); close.addEventListener("click", () => this.plugin.leaveFocus());
    const name = c.createEl("button", { cls: "nexo-nav-focus-name", text: baseName(focus) });
    name.setAttr("aria-label", missing ? t("unavailable") : t("openFolderNote"));
    name.addEventListener("click", () => this.openNoteOf(focus));
    const trail = c.createDiv({ cls: "nexo-nav-crumbs", attr: { role: "navigation", "aria-label": t("focusPath") } });
    const root = trail.createEl("button", { cls: "nexo-nav-crumb is-root", text: this.app.vault.getName(), attr: { "aria-label": t("backToVault") } });
    root.addEventListener("click", () => this.plugin.leaveFocus());
    const { visible, hidden } = compactCrumbs(focus);
    for (const g of visible) {
      trail.createSpan({ cls: "nexo-nav-sep", text: "/" });
      const b = trail.createEl("button", { cls: "nexo-nav-crumb", text: g.name });
      if (g.path === null) {
        b.setAttr("aria-label", t("hiddenFolders"));
        b.addEventListener("click", (e) => { const m = new Menu(); for (const o of hidden) m.addItem(it => it.setTitle(o.name).setIcon("folder").onClick(() => this.plugin.setFocus(o.path))); m.showAtMouseEvent(e); });
      } else {
        b.setAttr("aria-label", t("widenTo", { name: g.name }));
        b.addEventListener("click", () => this.plugin.setFocus(g.path));
      }
    }
    const actions = c.createDiv({ cls: "nexo-nav-focus-actions" });
    this.action(actions, "crosshair", t("change"), t("chooseFocus"), () => this.plugin.chooseFocus(), true);
    this.action(actions, "arrow-up", t("up"), t("cmdWiden"), () => { const up = parent(focus); up ? this.plugin.setFocus(up) : this.plugin.leaveFocus(); });
  }
  /* a Nexo City action button: white (primary) or outlined; the label hides when the sidebar is narrow */
  action(parentEl, icon, label, aria, fn, primary = false) {
    const b = parentEl.createEl("button", { cls: "nexo-nav-action" + (primary ? " is-primary" : ""), attr: { "aria-label": aria, "data-tooltip-position": "bottom" } });
    const i = b.createSpan({ cls: "nexo-nav-action-icon" }); setIcon(i, icon);
    b.createSpan({ cls: "nexo-nav-action-label", text: label });
    b.addEventListener("click", fn); return b;
  }
  /* Quick switch: recent focuses as Nexo City's segmented control; the pressed one is the current focus. */
  renderQuick(isFolder) {
    const q = this.quick; q.empty();
    const focus = this.plugin.focus();
    const list = quickFocuses(this.plugin.settings.recent, focus, isFolder);
    const show = list.some(x => x !== focus);
    q.toggleClass("is-visible", show); if (!show) return;
    q.createSpan({ cls: "nexo-nav-quick-label", text: t("pickerRecent") });
    const seg = q.createDiv({ cls: "nexo-nav-seg", attr: { role: "group", "aria-label": t("quickLabel") } });
    for (const path of list) {
      const b = seg.createEl("button", { cls: "nexo-nav-seg-item", text: baseName(path), attr: { "aria-pressed": String(path === focus), "aria-label": t("focusOn", { path }), "data-tooltip-position": "bottom" } });
      b.addEventListener("click", () => path === focus ? this.plugin.leaveFocus() : this.plugin.setFocus(path));
    }
  }
  /* Status line, as in Nexo City's metadata: scope and its size. */
  renderFooter(sit, count) {
    const f = this.footer; f.empty();
    f.createSpan({ cls: "nexo-nav-marker" + (sit.state === "missing" ? " is-bad" : "") });
    f.createSpan({ cls: "nexo-nav-footer-scope", text: sit.state === "inactive" ? t("vault") : t("focus") });
    if (!count) return;
    const n = (k, one, many) => t(k === 1 ? one : many, { n: String(k) });
    const parts = [n(count.notes, "oneNote", "nNotes"), n(count.folders, "oneFolder", "nFolders")];
    if (count.files) parts.push(n(count.files, "oneFile", "nFiles"));
    f.createSpan({ cls: "nexo-nav-footer-count", text: parts.join(" · ") });
  }

  empty(title, detail, withActions) {
    const v = this.tree.createDiv({ cls: "nexo-nav-empty" });
    v.createDiv({ cls: "nexo-nav-empty-title", text: title });
    if (detail) v.createDiv({ cls: "nexo-nav-empty-detail", text: detail });
    if (withActions) {
      const a = v.createDiv({ cls: "nexo-nav-empty-actions" });
      this.action(a, "crosshair", t("chooseOther"), t("chooseOther"), () => this.plugin.chooseFocus(), true);
      this.action(a, "arrow-left", t("backButton"), t("backButton"), () => this.plugin.leaveFocus());
    }
  }

  /* ---------- actions ---------- */
  file(path) { return this.app.vault.getAbstractFileByPath(path); }
  openFile(path, where = false) {
    const f = this.file(path); if (!(f instanceof TFile)) return;
    if (!OPENS_IN_OBSIDIAN.has((f.extension || "").toLowerCase())) {
      const base = this.plugin.basePath();
      if (base && Platform?.isDesktopApp !== false) require("electron").shell.openPath(require("path").join(base, f.path));
      else new Notice(t("cannotOpen", { ext: f.extension }));
      return;
    }
    this.app.workspace.getLeaf(where || false).openFile(f);
  }
  openNoteOf(folder, where = false) {
    const note = this.plugin.noteOf(folder);
    if (note) this.openFile(note, where);
  }
  toggle(path, wantOpen) {
    const open = wantOpen ?? !this.expanded.has(path);
    open ? this.expanded.add(path) : this.expanded.delete(path);
    this.saveState(); this.render();
  }
  focusRow(i) {
    if (i < 0 || i >= this.list.length) return;
    this.cursor = i;
    const els = this.tree.querySelectorAll(".nexo-nav-row");
    els.forEach((el, k) => { el.tabIndex = k === i ? 0 : -1; });
    els[i]?.focus({ preventScroll: true }); this.scrollTo(els[i], "nearest");
  }
  /* Scroll the tree only. scrollIntoView() and focus() would also scroll the view itself (overflow: hidden is still
     scrollable from code), pushing the header and the focus card out of sight. */
  scrollTo(el, block) {
    if (!el) return;
    const tree = this.tree, top = el.offsetParent === tree ? el.offsetTop : el.offsetTop - tree.offsetTop, h = el.offsetHeight, view = tree.clientHeight;
    if (block === "center") tree.scrollTop = Math.max(0, top - (view - h) / 2);
    else if (top < tree.scrollTop) tree.scrollTop = top;
    else if (top + h > tree.scrollTop + view) tree.scrollTop = top + h - view;
  }
  perform(r, action, where = false) {
    if (action === "open") { if (r.folder) { this.openNoteOf(r.path, where); if (!r.open && !r.empty) this.toggle(r.path, true); } else this.openFile(r.path, where); }
    else if (action === "toggle") { if (!r.empty) this.toggle(r.path); }
    else if (action === "expand") this.toggle(r.path, true);
    else if (action === "collapse") this.toggle(r.path, false);
  }
  onClick(e, forced) {
    const el = e.target.closest?.(".nexo-nav-row"); if (!el) return;
    const i = Number(el.dataset.index), r = this.list[i]; if (!r) return;
    this.cursor = i;
    const where = forced || (Keymap?.isModEvent ? Keymap.isModEvent(e) : (e.metaKey || e.ctrlKey ? "tab" : false));
    // folder: the chevron toggles; the name opens its note (if any) and expands it
    if (r.folder && (e.target.closest(".nexo-nav-chevron") || !r.note)) this.perform(r, "toggle");
    else this.perform(r, "open", where);
    this.focusRow(this.list.findIndex(x => x.path === r.path));
  }
  onKey(e) {
    if (e.target.closest?.(".nexo-nav-row") == null) return;
    if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) { e.preventDefault(); return this.showMenu(e, this.cursor); }
    const res = key(this.list, this.cursor, e.key);
    if (["ArrowDown", "ArrowUp", "Home", "End", "ArrowRight", "ArrowLeft", "Enter", " "].includes(e.key)) {
      e.preventDefault();
      const r = this.list[res.index];
      if (res.action) this.perform(r, res.action, e.key === "Enter" && (e.metaKey || e.ctrlKey) ? "tab" : false);
      this.focusRow(this.list.findIndex(x => x.path === r?.path));
      return;
    }
    if (e.key.length === 1 && !e.metaKey && !e.ctrlKey && !e.altKey) {
      const now = Date.now(); this.typed = now < this.typedUntil ? this.typed + e.key : e.key; this.typedUntil = now + 700;
      const j = typeahead(this.list, this.typed.length > 1 ? this.cursor - 1 : this.cursor, this.typed);
      if (j >= 0) { e.preventDefault(); this.focusRow(j); }
    }
  }
  onDrag(e) {
    const el = e.target.closest?.(".nexo-nav-row"); const r = el && this.list[Number(el.dataset.index)];
    const f = r && this.file(r.path);
    if (!(f instanceof TFile)) { e.preventDefault(); return; }
    // dropping into a note inserts a link as text (Obsidian's internal drag manager is not public)
    const link = this.app.fileManager?.generateMarkdownLink?.(f, this.app.workspace.getActiveFile?.()?.path || "") || `[[${f.path}]]`;
    e.dataTransfer.setData("text/plain", link); e.dataTransfer.effectAllowed = "copy";
  }
  showMenu(e, index) {
    const el = index == null ? e.target.closest?.(".nexo-nav-row") : null;
    const i = index ?? (el ? Number(el.dataset.index) : -1), r = this.list[i]; if (!r) return;
    e.preventDefault?.();
    const f = this.file(r.path), p = this.plugin, m = new Menu();
    if (r.folder) {
      m.addItem(it => it.setTitle(t("menuFocusFolder")).setIcon("crosshair").onClick(() => p.setFocus(r.path)));
      if (r.note) m.addItem(it => it.setTitle(t("menuOpenNoteTab")).setIcon("file-plus").onClick(() => this.openFile(r.note, "tab")));
    } else {
      m.addItem(it => it.setTitle(t("menuOpenTab")).setIcon("file-plus").onClick(() => this.openFile(r.path, "tab")));
      m.addItem(it => it.setTitle(t("menuFocusParent")).setIcon("crosshair").onClick(() => p.setFocus(parent(r.path))));
      if (p.cityAvailable()) m.addItem(it => it.setTitle(t("menuShowInCity")).setIcon("building-2").onClick(() => p.showInCity(r.path)));
    }
    m.addSeparator();
    // Obsidian and other plugins add their usual actions (bookmark, copy path, rename, delete…)
    if (f) this.app.workspace.trigger("file-menu", m, f, VIEW_TYPE, this.leaf);
    if (e instanceof MouseEvent && e.clientX) m.showAtMouseEvent(e);
    else { const rect = this.tree.querySelectorAll(".nexo-nav-row")[i]?.getBoundingClientRect(); m.showAtPosition({ x: (rect?.left || 0) + 24, y: rect?.bottom || 0 }); }
  }

  /* Open the folders needed to see `path` and mark it; warn when it is outside the focus. */
  reveal(path, warn = false) {
    if (!path) return;
    const focus = this.plugin.focus() || "";
    const toOpen = ancestorsToReveal(path, focus);
    if (!toOpen) { if (warn) new Notice(t("outsideFocus", { name: baseName(path), focus: baseName(focus) })); return; }
    toOpen.forEach(a => this.expanded.add(a)); this.saveState(); this.render();
    const i = this.list.findIndex(r => r.path === path || r.note === path);
    if (i >= 0) { this.cursor = i; this.scrollTo(this.tree.querySelectorAll(".nexo-nav-row")[i], "center"); }
  }
  markActive(path) {
    this.active = path || null;
    if (path && this.plugin.settings.revealActive && within(path, this.plugin.focus() || "")) this.reveal(path);
    else this.render();
  }
  /* entering a focus expands its first-level folders when there are few of them */
  onFocus(path) {
    this.entering = true; this.cursor = 0;
    const f = this.file(path);
    const sub = (f?.children || []).filter(c => c instanceof TFolder);
    if (sub.length && sub.length <= 6) sub.forEach(c => this.expanded.add(c.path));
    this.saveState();
  }
}

/* Focus picker: recent focuses first, then every folder (fuzzy search). */
export class FocusPicker extends FuzzySuggestModal {
  constructor(app, plugin) {
    super(app); this.plugin = plugin;
    this.setPlaceholder(t("pickerPlaceholder"));
    this.setInstructions?.([{ command: "↵", purpose: t("pickerFocus") }, { command: "esc", purpose: t("pickerCancel") }]);
  }
  getItems() {
    const all = [], focus = this.plugin.focus();
    const visit = (folder) => { for (const c of folder.children || []) if (c instanceof TFolder) { all.push(c.path); visit(c); } };
    visit(this.app.vault.getRoot());
    const exists = new Set(all);
    const recent = this.plugin.settings.recent.filter(r => exists.has(r) && r !== focus);
    const items = [...recent.map(r => ({ path: r, recent: true })), ...all.filter(r => !recent.includes(r) && r !== focus).map(r => ({ path: r }))];
    return focus ? [{ path: "", leave: true }, ...items] : items;
  }
  getItemText(it) { return it.leave ? t("pickerLeaveText") : it.path; }
  renderSuggestion(match, el) {
    const it = match.item; el.addClass("nexo-nav-suggestion");
    el.createDiv({ cls: "nexo-nav-suggestion-name", text: it.leave ? t("pickerWholeVault") : baseName(it.path) });
    const d = el.createDiv({ cls: "nexo-nav-suggestion-path", text: it.leave ? t("pickerLeave") : parent(it.path) || "/" });
    if (it.recent) d.createSpan({ cls: "nexo-nav-suggestion-tag", text: t("pickerRecent") });
  }
  onChooseItem(it) { it.leave ? this.plugin.leaveFocus() : this.plugin.setFocus(it.path); }
}
