/* The degree plan inside Obsidian: the same page as `nexo degree open` (the graph, the list, the roadmap, the history and
   the plan editor), shown in an Obsidian tab. There is no server: the page asks this view, and the view runs
   `nexo degree api` for each request, so every read and write goes through Nexo's command line (same validation,
   same journaled writes). The page itself comes from the installed command line, so it always matches it. */
import { t } from "./i18n.js";

const { ItemView } = require("obsidian");
export const DEGREE_VIEW = "nexo-degree";
const QUIET_MS = 1500;   // vault events right after our own write are ours: no reload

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

/* One request to `nexo degree api`: JSON in on stdin, JSON out on stdout (also when the command reports an error). */
export function runApi(nexo, vault, request) {
  return new Promise((resolve, reject) => {
    const child = require("child_process").spawn(nexo, ["degree", "api", "--vault", vault, "--json"], { windowsHide: true });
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

export class DegreeView extends ItemView {
  constructor(leaf, plugin) { super(leaf); this.plugin = plugin; this.frame = null; this.host = null; this.queue = Promise.resolve(); this.lastWrite = 0; this.folder = null; }
  getViewType() { return DEGREE_VIEW; }
  getDisplayText() { return t("degreeTitle"); }
  getIcon() { return "graduation-cap"; }

  async onOpen() {
    this.plugin.degreeViews.add(this);
    this.contentEl.addClass("nexo-degree-view");
    await this.mount();
  }
  async onClose() { this.plugin.degreeViews.delete(this); this.unmount(); }

  theme() { return document.body.classList.contains("theme-light") ? "light" : "dark"; }
  message(title, detail) {
    this.unmount();
    const box = this.contentEl.createDiv({ cls: "nexo-degree-msg" });
    box.createDiv({ cls: "nexo-degree-msg-title", text: title });
    if (detail) box.createDiv({ cls: "nexo-degree-msg-detail", text: detail });
    const again = box.createEl("button", { text: t("degreeRetry") });
    again.onclick = () => this.mount();
  }
  /* Requests run one at a time, like the server's write lock. */
  call(request) {
    const vault = this.plugin.basePath(), nexo = findNexo(this.plugin.settings.nexoPath);
    if (!nexo) return Promise.reject(new Error(t("degreeNoCli")));
    const run = this.queue.then(() => runApi(nexo, vault, request));
    this.queue = run.catch(() => {});
    return run;
  }

  async mount() {
    this.unmount();
    this.contentEl.empty();
    if (!findNexo(this.plugin.settings.nexoPath)) return this.message(t("degreeNoCli"), t("degreeNoCliDetail"));
    let assets;
    try { assets = await this.call({ path: "/assets" }); }
    catch (e) { return this.message(t("degreeFailed"), String(e.message || e)); }
    if (!assets || assets.ok === false || !assets.html) return this.message(t("degreeFailed"), (assets && assets.error) || t("degreeOld"));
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
    const frame = this.contentEl.createEl("iframe", { cls: "nexo-degree-frame" });
    frame.setAttribute("title", t("degreeTitle"));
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
  /* A file of the degree folder changed outside the page (an agent recorded a result): show it */
  onVaultChange(path) {
    if (!this.host || !this.folder || !path || !(path === this.folder || path.startsWith(this.folder + "/"))) return;
    if (Date.now() - this.lastWrite < QUIET_MS) return;
    clearTimeout(this.reloadTimer);
    this.reloadTimer = setTimeout(() => this.host && this.host.reload && this.host.reload(), 300);
  }
}
