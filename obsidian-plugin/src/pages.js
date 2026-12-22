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
  [DEGREE_VIEW]: { command: "degree", title: "degreeTitle", icon: "graduation-cap", failed: "degreeFailed" },
  [CALENDAR_VIEW]: { command: "calendar", title: "calendarTitle", icon: "calendar-days", failed: "calendarFailed" },
  [WORK_VIEW]: { command: "work", title: "workTitle", icon: "kanban-square", failed: "workFailed" },
};
const COMMANDS = ["degree", "calendar", "work"];   // the only commands this plugin ever runs
const QUIET_MS = 1500;   // vault events right after our own write are ours: no reload
const CHECK_MS = 15000;  // at most one check for a newer page in this time

/* The nexo launcher. Obsidian started from the desktop does not see the shell's PATH, so the installer's default
   location (~/.local/bin) and the usual package locations are tried too. */
export function findNexo(configured, env = process.env, exists = defaultExists) {
  const path = require("path"), os = require("os");
  if (configured) return exists(configured) ? configured : null;
  const win = process.platform === "win32";
  const names = win ? ["nexo.exe", "nexo.cmd", "nexo.bat", "nexo"] : ["nexo"];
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

export class PageView extends ItemView {
  constructor(leaf, plugin, type) { super(leaf); this.plugin = plugin; this.type = type; this.page = PAGES[type]; this.frame = null; this.host = null; this.queue = Promise.resolve(); this.lastWrite = 0; this.version = null; this.checked = 0; this.folder = null; }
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
    const view = this;
    this.host = {
      lang: (window.moment && window.moment.locale && window.moment.locale()) || "en",
      theme: this.theme(),
      api: async (path, body) => {
        const request = Object.assign({ path }, body || {});
        if (body) view.lastWrite = Date.now();
        const res = await view.call(request);
        if (body) view.lastWrite = Date.now();
        if (path === "/api/state" && res && res.folder) view.folder = res.folder;
        return res;
      },
      reload: null,   // set by the page
    };
    const frame = this.contentEl.createEl("iframe", { cls: "nexo-page-frame" });
    frame.setAttribute("title", t(this.page.title));
    frame.addEventListener("load", () => {
      const win = frame.contentWindow, doc = frame.contentDocument;
      if (!win || !doc || doc.getElementById("app") == null) return;
      win.NEXO_HOST = this.host;
      doc.documentElement.dataset.theme = this.host.theme;
      const script = doc.createElement("script");
      script.textContent = assets.js;
      doc.body.appendChild(script);
    }, { once: true });
    frame.srcdoc = assets.html;
    this.frame = frame;
  }
  unmount() { if (this.frame) { this.frame.remove(); this.frame = null; } this.host = null; }

  /* Obsidian switched between light and dark */
  syncTheme() {
    const doc = this.frame && this.frame.contentDocument;
    if (doc && doc.documentElement) doc.documentElement.dataset.theme = this.theme();
  }
  /* The user came back to the tab: if Nexo was updated meanwhile, show its new page instead of the old one. Never while
     something is being written in the page. */
  async refreshPage() {
    if (!this.version || !this.contentEl.isShown?.() || Date.now() - this.checked < CHECK_MS) return;
    this.checked = Date.now();
    let now;
    try { now = await this.call({ path: "/version" }); } catch (_) { return; }
    if (!now || !now.version || now.version === this.version || !this.frame) return;
    const doc = this.frame.contentDocument, el = doc && doc.activeElement;
    if (doc && (doc.querySelector("dialog[open]") || (el && ["INPUT", "TEXTAREA"].includes(el.tagName)))) return;
    await this.mount();
  }
  /* A file of the page's folder changed outside the page (an agent recorded a result or moved a session): show it */
  onVaultChange(path) {
    if (!this.host || !this.folder || !path || !(path === this.folder || path.startsWith(this.folder + "/"))) return;
    if (Date.now() - this.lastWrite < QUIET_MS) return;
    clearTimeout(this.reloadTimer);
    this.reloadTimer = setTimeout(() => this.host && this.host.reload && this.host.reload(), 300);
  }
}
