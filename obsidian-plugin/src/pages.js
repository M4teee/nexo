/* Nexo's pages inside Obsidian: the degree plan (`nexo degree open`: graph, list, roadmap, history, plan editor), the
   study calendar (`nexo calendar open`: month, week and agenda views, the study plan and its history) and the project
   workspace (`nexo work open`: projects, tasks, documents), each shown in an Obsidian tab. There is no server: the page asks this view, and the view runs `nexo <command> api` for each
   request, so every read and write goes through Nexo's command line (same validation, same journaled writes). The
   page itself comes from the installed command line, so it always matches it. */
import { t } from "./i18n.js";

const { ItemView } = require("obsidian");
export const DEGREE_VIEW = "nexo-degree";
export const CALENDAR_VIEW = "nexo-calendar";
export const WORK_VIEW = "nexo-work";
/* view type -> the nexo command that answers it, its title, icon and the strings of its messages */
export const PAGES = {
  [DEGREE_VIEW]: { command: "degree", title: "degreeTitle", icon: "graduation-cap", failed: "degreeFailed", part: "degree" },
  [CALENDAR_VIEW]: { command: "calendar", title: "calendarTitle", icon: "calendar-days", failed: "calendarFailed", part: "calendar" },
  [WORK_VIEW]: { command: "work", title: "workTitle", icon: "kanban-square", failed: "workFailed", part: "work" },
};
const COMMANDS = ["degree", "calendar", "work"];   // the only commands this plugin ever runs
const QUIET_MS = 1500;   // vault events right after our own write are ours: no reload
const CHECK_MS = 15000;  // at most one check for a newer page in this time

/* The nexo launcher. Obsidian started from the desktop does not see the shell's PATH, so the installer's default
   location (~/.local/bin) and the usual package locations are tried too. */
export function findNexo(configured, env = process.env, exists = defaultExists) {
  const path = require("path"), os = require("os");
  if (configured) return exists(configured) ? configured : null;
  const names = process.platform === "win32" ? ["nexo.exe"] : ["nexo"];   // Node does not start .cmd or .bat files
  const dirs = [env.NEXO_BIN_DIR, path.join(os.homedir(), ".local", "bin"), ...String(env.PATH || "").split(path.delimiter),
    "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"].filter(Boolean);
  for (const dir of [...new Set(dirs)]) for (const name of names) { const p = path.join(dir, name); if (exists(p)) return p; }
  return null;
}
function defaultExists(p) { try { return require("fs").statSync(p).isFile(); } catch (_) { return false; } }

/* One request to `nexo <command> api`: JSON in on stdin, JSON out on stdout (also when the command reports an error). */
export function runApi(nexo, vault, request, command = "degree") {
  return new Promise((resolve, reject) => {
    if (!COMMANDS.includes(command)) { reject(new Error("unknown Nexo page: " + command)); return; }
    const child = require("child_process").spawn(nexo, [command, "api", "--vault", vault, "--json"], { windowsHide: true });
    let out = "", err = "";
    const timer = setTimeout(() => { child.kill(); reject(new Error(t("degreeTimeout"))); }, 60000);
    child.stdout.on("data", (d) => { out += d; });
    child.stderr.on("data", (d) => { err += d; });
    child.on("error", (e) => { clearTimeout(timer); reject(e); });
    child.on("close", () => {
      clearTimeout(timer);
      try { resolve(JSON.parse(out)); } catch (_) { reject(new Error((err || out || "no output").trim().split("\n").pop())); }
    });
    child.stdin.end(JSON.stringify(request));
  });
}

/* What runs inside the frame before the page's own script. The frame is sandboxed: it has no access to Obsidian, to the
   plugin or to storage, only to messages. This gives the page window.NEXO_HOST, and storage that the plugin keeps. */
function bridge(start) {
  const waiting = new Map(); let last = 0;
  const say = (message) => window.parent.postMessage(Object.assign({ nexo: true }, message), "*");
  const keep = (kind) => {
    const values = new Map(Object.entries(start[kind]));
    const box = {
      getItem: (k) => (values.has(k) ? values.get(k) : null),
      setItem: (k, v) => { values.set(k, String(v)); say({ keep: kind, key: k, value: String(v) }); },
      removeItem: (k) => { values.delete(k); say({ keep: kind, key: k, value: null }); },
    };
    Object.defineProperty(window, kind, { value: box });
  };
  keep("localStorage"); keep("sessionStorage");
  window.NEXO_HOST = {
    lang: start.lang, theme: start.theme, reload: null, told: null, parts: start.parts,
    go: (part, target) => say({ go: part, target: target || null }),
    api: (path, body) => new Promise((resolve, reject) => { waiting.set(++last, { resolve, reject }); say({ ask: last, path, body }); }),
    open: (path) => say({ open: path }),
  };
  window.addEventListener("message", (event) => {
    const m = event.data;
    if (event.source !== window.parent || !m || !m.nexo) return;
    if (waiting.has(m.answer)) {
      const { resolve, reject } = waiting.get(m.answer); waiting.delete(m.answer);
      if (m.error) reject(new Error(m.error)); else resolve(m.result);
    }
    if (m.theme) document.documentElement.dataset.theme = m.theme;
    if (m.told && window.NEXO_HOST.told) window.NEXO_HOST.told(m.told, m.value);
    if (m.reload && window.NEXO_HOST.reload) window.NEXO_HOST.reload();
    if (m.busy) {
      const el = document.activeElement;
      say({ busy: !!(document.querySelector("dialog[open]") || (el && ["INPUT", "TEXTAREA"].includes(el.tagName))) });
    }
  });
  document.documentElement.dataset.theme = start.theme;
}
/* The page with the bridge and its script, ready for a sandboxed frame */
export function framed(assets, start) {
  const inline = (js) => "<script>\n" + js.replace(/<\/(script)/gi, "<\\/$1").replace(/<!--/g, "<\\!--") + "\n</script>\n";
  const scripts = inline("(" + bridge.toString() + ")(" + JSON.stringify(start) + ");") + inline(assets.js);
  const at = assets.html.lastIndexOf("</body>");
  return assets.html.slice(0, at) + scripts + assets.html.slice(at);
}
const KEY = /^nexo-[a-z-]+$/;   // the only keys a page may keep in Obsidian's storage
const session = {};             // what the pages keep until Obsidian closes
export function keepForPage(key, value) { session[key] = value; }
function keptLocally() {
  const found = {};
  for (let n = 0; n < window.localStorage.length; n++) { const k = window.localStorage.key(n); if (KEY.test(k)) found[k] = window.localStorage.getItem(k); }
  return found;
}

/* What a page may set the timer to: short texts, nothing else */
function targetFrom(given) {
  const out = {};
  for (const key of ["session", "item", "subject", "project", "label"]) if (given && typeof given[key] === "string") out[key] = given[key].slice(0, 300);
  return Object.keys(out).length ? out : null;
}
export class PageView extends ItemView {
  constructor(leaf, plugin, type) { super(leaf); this.plugin = plugin; this.type = type; this.containerEl.dataset.type = type; this.page = PAGES[type]; this.frame = null; this.queue = Promise.resolve(); this.lastWrite = 0; this.version = null; this.checked = 0; this.folder = null; }
  getViewType() { return this.type; }
  getDisplayText() { return t(this.page.title); }
  getIcon() { return this.page.icon; }

  async onOpen() {
    this.plugin.pageViews.add(this);
    this.contentEl.addClass("nexo-page-view");
    await this.mount();
  }
  async onClose() { this.plugin.pageViews.delete(this); this.unmount(); }

  theme() { return document.body.classList.contains("theme-light") ? "light" : "dark"; }
  message(title, detail) {
    this.unmount();
    const box = this.contentEl.createDiv({ cls: "nexo-page-msg" });
    box.createDiv({ cls: "nexo-page-msg-title", text: title });
    if (detail) box.createDiv({ cls: "nexo-page-msg-detail", text: detail });
    const again = box.createEl("button", { text: t("degreeRetry") });
    again.onclick = () => this.mount();
  }
  /* Requests run one at a time, like the server's write lock. */
  call(request) {
    const vault = this.plugin.basePath(), nexo = findNexo(this.plugin.settings.nexoPath);
    if (!nexo) return Promise.reject(new Error(t("degreeNoCli")));
    const run = this.queue.then(() => runApi(nexo, vault, request, this.page.command));
    this.queue = run.catch(() => {});
    return run;
  }

  async mount() {
    this.unmount();
    this.contentEl.empty();
    if (!findNexo(this.plugin.settings.nexoPath)) return this.message(t("degreeNoCli"), t("degreeNoCliDetail"));
    let assets;
    try { assets = await this.call({ path: "/assets" }); }
    catch (e) { return this.message(t(this.page.failed), String(e.message || e)); }
    if (!assets || assets.ok === false || !assets.html) return this.message(t(this.page.failed), (assets && assets.error) || t("degreeOld"));
    this.version = assets.version || null;
    this.checked = Date.now();
    const lang = (window.moment && window.moment.locale && window.moment.locale()) || "en";
    const parts = await this.plugin.parts(this.page.part);
    const frame = this.contentEl.createEl("iframe", { cls: "nexo-page-frame" });
    frame.setAttribute("title", t(this.page.title));
    // No allow-same-origin: whatever a note could inject in the page stays without Obsidian's or Node's powers.
    frame.setAttribute("sandbox", "allow-scripts allow-forms");
    frame.setAttribute("allow", "clipboard-write");   // "Copy context" in the project page
    this.listener = (event) => { if (this.frame && event.source === this.frame.contentWindow && event.data && event.data.nexo) this.hear(event.data); };
    this.listening = frame.ownerDocument.defaultView || window;
    this.listening.addEventListener("message", this.listener);
    frame.srcdoc = framed(assets, { lang, theme: this.theme(), parts, localStorage: keptLocally(), sessionStorage: Object.assign({}, session) });
    this.frame = frame;
  }
  unmount() {
    if (this.listener) { this.listening.removeEventListener("message", this.listener); this.listener = null; }
    if (this.frame) { this.frame.remove(); this.frame = null; }
  }
  tell(message) { if (this.frame && this.frame.contentWindow) this.frame.contentWindow.postMessage(Object.assign({ nexo: true }, message), "*"); }
  /* A message from the page: a request for nexo, something to keep, or the answer to "are you busy?" */
  hear(m) {
    if (m.ask) this.answer(m);
    else if (m.open) this.openNote(m.open);
    else if (m.go) this.plugin.openApp(m.go, this.leaf, targetFrom(m.target));
    else if (m.keep && KEY.test(m.key)) {
      if (m.keep === "sessionStorage") { if (m.value === null) delete session[m.key]; else session[m.key] = m.value; }
      else if (m.value === null) window.localStorage.removeItem(m.key);
      else window.localStorage.setItem(m.key, m.value);
    } else if ("busy" in m && this.whenBusy) { this.whenBusy(m.busy); this.whenBusy = null; }
  }
  told(key, value) { this.tell({ told: key, value }); }
  /* A note of a project's notebook, to edit it: only a Markdown file that is already in this vault */
  openNote(path) {
    const file = typeof path === "string" ? this.app.vault.getAbstractFileByPath(path) : null;
    if (file && file.extension === "md") this.app.workspace.getLeaf("tab").openFile(file);
  }
  async answer(m) {
    const request = Object.assign({}, m.body || {}, { path: m.path });
    if (m.body) this.lastWrite = Date.now();
    try {
      const result = await this.call(request);
      if (m.body) this.lastWrite = Date.now();
      if (m.path === "/api/state" && result && result.folder) this.folder = result.folder;
      this.tell({ answer: m.ask, result });
    } catch (e) { this.tell({ answer: m.ask, error: String(e.message || e) }); }
  }
  /* Whether something is being written in the page; a page that does not answer counts as busy */
  busy() {
    return new Promise((resolve) => { this.whenBusy = resolve; setTimeout(() => resolve(true), 1000); this.tell({ busy: true }); });
  }

  /* Obsidian switched between light and dark */
  syncTheme() { this.tell({ theme: this.theme() }); }
  /* The user came back to the tab: if Nexo was updated meanwhile, show its new page instead of the old one. Never while
     something is being written in the page. */
  async refreshPage() {
    if (!this.version || !this.contentEl.isShown?.() || Date.now() - this.checked < CHECK_MS) return;
    this.checked = Date.now();
    let now;
    try { now = await this.call({ path: "/version" }); } catch (_) { return; }
    if (!now || !now.version || now.version === this.version || !this.frame) return;
    if (await this.busy()) return;
    await this.mount();
  }
  /* A file of the page's folder changed outside the page (an agent recorded a result or moved a session): show it */
  onVaultChange(path) {
    if (!this.frame || !this.folder || !path || !(path === this.folder || path.startsWith(this.folder + "/"))) return;
    if (Date.now() - this.lastWrite < QUIET_MS) return;
    clearTimeout(this.reloadTimer);
    this.reloadTimer = setTimeout(() => this.tell({ reload: true }), 300);
  }
}
