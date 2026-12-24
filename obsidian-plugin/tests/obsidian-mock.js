/* A simulated Obsidian for rendering the built plugin in a browser: the element helpers Obsidian adds, a synthetic vault,
   and only the API the navigator uses. Shared by layout.html (layout and theme checks) and preview.html (screenshots).
   navigator.html keeps its own, richer mock, which records every call for the behavior tests. */

/* Icons drawn by setIcon(): the Lucide icons Obsidian uses (Lucide, ISC license, https://lucide.dev). */
const ICONS = {
  crosshair: '<circle cx="12" cy="12" r="10"/><line x1="22" x2="18" y1="12" y2="12"/><line x1="6" x2="2" y1="12" y2="12"/><line x1="12" x2="12" y1="6" y2="2"/><line x1="12" x2="12" y1="22" y2="18"/>',
  locate: '<line x1="2" x2="5" y1="12" y2="12"/><line x1="19" x2="22" y1="12" y2="12"/><line x1="12" x2="12" y1="2" y2="5"/><line x1="12" x2="12" y1="19" y2="22"/><circle cx="12" cy="12" r="7"/>',
  "chevrons-down-up": '<path d="m7 20 5-5 5 5"/><path d="m7 4 5 5 5-5"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  "chevron-right": '<path d="m9 18 6-6-6-6"/>',
  "arrow-up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
  "arrow-left": '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>'
};

export function installElementHelpers() {
  const P = HTMLElement.prototype;
  P.empty = function () { this.innerHTML = ""; };
  P.setText = function (x) { this.textContent = x; };
  P.addClass = function (...c) { this.classList.add(...c); };
  P.removeClass = function (...c) { this.classList.remove(...c); };
  P.toggleClass = function (c, v) { this.classList.toggle(c, v); };
  P.setAttr = function (k, v) { this.setAttribute(k, v); };
  P.createEl = function (tag, o = {}) { const e = document.createElement(tag); if (o.cls) e.className = o.cls; if (o.text != null) e.textContent = o.text; for (const [k, v] of Object.entries(o.attr || {})) e.setAttribute(k, v); this.appendChild(e); return e; };
  P.createDiv = function (o = {}) { return this.createEl("div", o); };
  P.createSpan = function (o = {}) { return this.createEl("span", o); };
}

/* Load the built main.js against a synthetic vault made of `paths` (files; folders are implied, or end with "/"). */
export async function loadNavigator({ paths, vaultName = "Demo vault", active = null, locale = "en", bundle = "../../src/nexo/data/vault-template/.obsidian/plugins/nexo-navigator/main.js" }) {
  installElementHelpers();
  class TFolder { constructor(path) { this.path = path; this.name = path === "/" ? "" : path.split("/").pop(); this.children = []; } isRoot() { return this.path === "/"; } }
  class TFile { constructor(path) { this.path = path; this.name = path.split("/").pop(); this.extension = this.name.includes(".") ? this.name.split(".").pop() : ""; this.basename = this.name.replace(/\.[^.]+$/, ""); } }
  const root = new TFolder("/"), index = new Map([["/", root]]);
  const folder = (p) => { if (index.has(p)) return index.get(p); const up = p.includes("/") ? folder(p.slice(0, p.lastIndexOf("/"))) : root; const f = new TFolder(p); up.children.push(f); index.set(p, f); return f; };
  const file = (p) => { const up = p.includes("/") ? folder(p.slice(0, p.lastIndexOf("/"))) : root; const f = new TFile(p); up.children.push(f); index.set(p, f); return f; };
  for (const p of paths) p.endsWith("/") ? folder(p.slice(0, -1)) : file(p);

  class FileSystemAdapter {}
  const factories = {};
  const state = { active: active && index.get(active) };
  const app = {
    vault: { getName: () => vaultName, configDir: ".obsidian", getRoot: () => root, getAbstractFileByPath: (p) => index.get(p) || null, on: () => ({}), adapter: Object.assign(new FileSystemAdapter(), { getBasePath: () => "/tmp/vault" }) },
    fileManager: { generateMarkdownLink: (f) => `[[${f.basename}]]` },
    plugins: { enabledPlugins: new Set() },
    workspace: { getLeavesOfType: () => [{}], getLeftLeaf: () => null, getLeaf: () => ({ openFile() {} }), revealLeaf() {}, on: () => ({}), trigger() {}, onLayoutReady: (f) => f(), requestSaveLayout() {}, getActiveFile: () => state.active }
  };
  class Menu { addItem() { return this; } addSeparator() { return this; } showAtMouseEvent() {} showAtPosition() {} }
  const obsidian = {
    Plugin: class { constructor() { this.app = app; } async loadData() { return this.preset; } async saveData() {} registerView(t, f) { factories[t] = f; } addCommand() {} addRibbonIcon() { return document.createElement("div"); } addSettingTab() {} registerEvent() {} registerInterval() {} addStatusBarItem() { return document.createElement("div"); } },
    ItemView: class { constructor(leaf) { this.leaf = leaf; this.app = app; this.contentEl = leaf.contentEl; this.containerEl = leaf.containerEl || { dataset: {} }; } async open() { await this.onOpen(); } getState() { return {}; } async setState() {} },
    FileSystemAdapter, Notice: class {}, PluginSettingTab: class {}, Setting: class {}, TFolder, TFile, Menu,
    FuzzySuggestModal: class { constructor(a) { this.app = a; } setPlaceholder() {} setInstructions() {} open() {} },
    Platform: { isDesktopApp: true }, moment: { locale: () => locale }, Keymap: { isModEvent: () => false },
    setIcon: (el, name) => { el.innerHTML = `<svg class="svg-icon lucide-${name}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ICONS.crosshair}</svg>`; }
  };
  const requireStub = (m) => { if (m === "obsidian") return obsidian; if (m === "electron") return { shell: {} }; if (m === "path") return { join: (...a) => a.join("/") }; throw new Error("require not simulated: " + m); };
  const code = await fetch(bundle, { cache: "no-store" }).then(r => r.text());
  const module = { exports: {} };
  new Function("require", "module", "exports", code)(requireStub, module, module.exports);
  const Plugin = module.exports;

  /* one plugin instance per state (focus, recent focuses…); each can open several views */
  async function plugin(preset) { const p = new Plugin(); p.preset = { installed: true, ...preset }; await p.onload(); return { plugin: p, factory: factories["nexo-navigator"] }; }
  async function view(factory, host, open = []) {
    const leaf = { contentEl: host.querySelector(".view-content"), updateHeader() {} };
    const v = factory(leaf); await v.open(leaf.contentEl); await v.setState({ open }, {}); return v;
  }
  return { index, state, plugin, view };
}

export const chain = (p) => { const out = []; let acc = ""; for (const s of p.split("/")) { acc = acc ? acc + "/" + s : s; out.push(acc); } return out; };
